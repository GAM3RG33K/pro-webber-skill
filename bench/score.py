#!/usr/bin/env python3
"""Score a Pro Webber benchmark run and write a comparison report.

Reads bench/tasks.json and bench/runs/<agent>/<condition>/<task>/ produced by
run.py, then writes:
  bench/runs/results.json   machine-readable scores + metrics
  bench/runs/results.md     human-readable table
  bench/runs/results.csv    one row per run

Scoring is deterministic. A run succeeds only if every required file exists,
every required fact appears, no forbidden boilerplate appears, and every
structural check passes.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

BENCH = Path(__file__).resolve().parent
RUNS = BENCH / "runs"
SKILL_NAME = "pro-webber-skill"


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def parse_pi(events: list[dict]) -> dict:
    tools: list[dict] = []
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    models = set()
    for event in events:
        etype = event.get("type")
        if etype == "tool_execution_start":
            tools.append({"name": event.get("toolName"), "input": event.get("args") or {}})
        elif etype == "turn_end":
            message = event.get("message") or {}
            usage = message.get("usage") or {}
            input_tokens = max(input_tokens, int(usage.get("input") or 0))
            output_tokens += int(usage.get("output") or 0)
            total_tokens += int(usage.get("totalTokens") or 0)
            if message.get("model"):
                models.add(f"{message.get('provider')}/{message.get('model')}")
    return {
        "tools": tools,
        "tool_calls": len(tools),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cost_usd": 0.0,
        "models": sorted(models),
    }


def parse_claude(events: list[dict]) -> dict:
    tools: list[dict] = []
    input_tokens = 0
    output_tokens = 0
    cache_read = 0
    total_tokens = 0
    cost = 0.0
    models = set()
    for event in events:
        etype = event.get("type")
        if etype == "assistant":
            message = event.get("message") or {}
            if message.get("model"):
                models.add(message["model"])
            usage = message.get("usage") or {}
            input_tokens = max(input_tokens, int(usage.get("input_tokens") or 0))
            output_tokens += int(usage.get("output_tokens") or 0)
            cache_read = max(cache_read, int(usage.get("cache_read_input_tokens") or 0))
            for block in message.get("content") or []:
                if block.get("type") == "tool_use":
                    tools.append({"name": block.get("name"), "input": block.get("input") or {}})
        elif etype == "result":
            usage = event.get("usage") or {}
            input_tokens = max(input_tokens, int(usage.get("input_tokens") or 0))
            output_tokens = max(output_tokens, int(usage.get("output_tokens") or 0))
            cache_read = max(cache_read, int(usage.get("cache_read_input_tokens") or 0))
            total_tokens = int(
                usage.get("input_tokens", 0)
                + usage.get("output_tokens", 0)
                + usage.get("cache_read_input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0)
            )
            cost = float(event.get("total_cost_usd") or 0.0)
    return {
        "tools": tools,
        "tool_calls": len(tools),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens or input_tokens + output_tokens + cache_read,
        "cost_usd": cost,
        "models": sorted(models),
    }


def command_text(tools: list[dict]) -> str:
    """Only commands/paths, never file contents the agent wrote."""
    parts: list[str] = []
    for tool in tools:
        name = str(tool.get("name") or "").lower()
        data = tool.get("input") or {}
        if name in {"bash", "shell", "interactive_shell"}:
            parts.append(str(data.get("command") or ""))
        elif name in {"read", "glob", "grep", "ls", "find"}:
            parts.append(json.dumps(data, ensure_ascii=False))
    return "\n".join(parts).lower()


def classify_tools(tools: list[dict]) -> dict:
    blob = command_text(tools)
    names = [str(t.get("name") or "").lower() for t in tools]
    commands = [
        str((tool.get("input") or {}).get("command") or "")
        for tool in tools
        if str(tool.get("name") or "").lower() in {"bash", "shell", "interactive_shell"}
    ]
    browser_markers = (
        "playwright",
        "puppeteer",
        "remote-debugging-port",
        "chromium.launch",
        "webSocketDebuggerUrl",
    )
    browser_commands = [
        command for command in commands if any(marker.lower() in command.lower() for marker in browser_markers)
    ]
    bespoke_commands = [
        command
        for command in commands
        if "<<'EOF'" in command or "<<EOF" in command or "node -e" in command
    ]
    return {
        "used_crawl4ai": (
            ("crawl.py" in blob)
            or bool(re.search(r"\bcrwl\b", blob))
            or ("from crawl4ai" in blob)
            or ("import crawl4ai" in blob)
        ),
        "used_browse": bool(re.search(r"\bbrowse\b", blob)),
        "used_curl": "curl" in blob,
        "used_webfetch": any(n in {"webfetch", "web_fetch"} for n in names),
        "used_skill_read": ("skill.md" in blob and "pro-webber" in blob)
        or any(
            name == "skill"
            and SKILL_NAME in json.dumps(t.get("input") or {}).lower()
            for name, t in zip(names, tools)
        ),
        "browser_script_calls": len(browser_commands),
        "browser_script_chars": sum(len(command) for command in browser_commands),
        "bespoke_code_calls": len(bespoke_commands),
    }


def structure_checks(outputs: dict[str, str], kind: str) -> bool:
    text = "\n".join(outputs.values())
    if kind == "heading":
        return bool(re.search(r"^#\s+\S", text, re.MULTILINE))
    if kind == "code_fence":
        return text.count("```") >= 2
    if kind == "table":
        lines = text.splitlines()
        return any(
            re.match(r"^\|.+\|$", line.strip()) for line in lines
        ) and any(re.match(r"^\|[\s:|-]+\|$", line.strip()) for line in lines)
    if kind == "heading_each":
        return all(re.search(r"^#\s+\S", t, re.MULTILINE) for t in outputs.values())
    return False


def score_run(agent: str, condition: str, task: dict) -> dict:
    run_dir = RUNS / agent / condition / task["id"]
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    events = read_jsonl(run_dir / "agent.jsonl")
    parsed = parse_pi(events) if agent == "pi" else parse_claude(events)

    files = task.get("files", [])
    outputs: dict[str, str] = {}
    missing: list[str] = []
    for rel in files:
        path = run_dir / rel
        if path.exists() and path.is_file():
            outputs[rel] = path.read_text(encoding="utf-8", errors="replace")
        else:
            missing.append(rel)

    combined = "\n".join(outputs.values())
    required = task.get("required", [])
    required_found = [token for token in required if token in combined]
    required_by_file = task.get("required_by_file", {})
    per_file_missing: dict[str, list[str]] = {}
    for rel, tokens in required_by_file.items():
        text = outputs.get(rel, "")
        absent = [token for token in tokens if token not in text]
        if absent:
            per_file_missing[rel] = absent

    forbidden = task.get("forbidden", [])
    forbidden_found = [token for token in forbidden if token in combined]

    structure = {}
    for kind in task.get("structure", []):
        structure[kind] = structure_checks(outputs, kind)

    fact_total = len(required) + sum(len(v) for v in required_by_file.values())
    fact_hits = len(required_found) + sum(
        len(v) - len(per_file_missing.get(f, [])) for f, v in required_by_file.items()
    )
    facts_ok = fact_total == 0 or fact_hits == fact_total
    structure_ok = all(structure.values())
    files_ok = not missing
    clean = not forbidden_found
    success = bool(files_ok and facts_ok and structure_ok and clean and not meta.get("timed_out"))

    return {
        "agent": agent,
        "condition": condition,
        "task": task["id"],
        "title": task["title"],
        "success": success,
        "files_ok": files_ok,
        "missing_files": missing,
        "facts_ok": facts_ok,
        "facts_hit": fact_hits,
        "facts_total": fact_total,
        "missing_facts": [
            token for token in required if token not in required_found
        ]
        + [f"{rel}:{token}" for rel, tokens in per_file_missing.items() for token in tokens],
        "clean": clean,
        "forbidden_found": forbidden_found,
        "structure_ok": structure_ok,
        "structure": structure,
        "output_files": {rel: len(text) for rel, text in outputs.items()},
        "output_bytes": sum(len(text.encode("utf-8")) for text in outputs.values()),
        "elapsed_s": meta.get("elapsed_s"),
        "exit_code": meta.get("exit_code"),
        "timed_out": meta.get("timed_out"),
        "tool_calls": parsed["tool_calls"],
        "tools": [t.get("name") for t in parsed["tools"]],
        "input_tokens": parsed["input_tokens"],
        "output_tokens": parsed["output_tokens"],
        "total_tokens": parsed["total_tokens"],
        "cost_usd": round(parsed["cost_usd"], 6),
        "models": parsed["models"],
        **classify_tools(parsed["tools"]),
    }


def main() -> int:
    tasks = json.loads((BENCH / "tasks.json").read_text(encoding="utf-8"))
    agents = ["pi", "claude"]
    conditions = ["with", "without"]
    rows = []
    for task in tasks:
        for agent in agents:
            for condition in conditions:
                if (RUNS / agent / condition / task["id"]).exists():
                    rows.append(score_run(agent, condition, task))

    (RUNS / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    with (RUNS / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "agent", "condition", "task", "success", "facts_hit", "facts_total",
                "structure_ok", "clean", "elapsed_s", "tool_calls", "output_bytes",
                "total_tokens", "cost_usd", "used_skill_read", "used_crawl4ai",
                "used_browse", "used_curl", "used_webfetch", "browser_script_calls",
                "browser_script_chars", "bespoke_code_calls",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)

    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["agent"], row["condition"]), []).append(row)

    lines = [
        "# Pro Webber A/B benchmark",
        "",
        "## Summary",
        "",
        "| Agent | Condition | Passed | Facts | Structure | Time (s) | Tool calls | Browser scripts | Bespoke cmds | Tokens | Cost (USD) | Read skill | Crawl4AI | Browse |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (agent, condition), group in sorted(groups.items()):
        passed = sum(1 for row in group if row["success"])
        facts_hit = sum(row["facts_hit"] for row in group)
        facts_total = sum(row["facts_total"] for row in group)
        structure_ok = sum(1 for row in group if row["structure_ok"])
        elapsed = round(sum(row["elapsed_s"] or 0 for row in group), 2)
        tools = sum(row["tool_calls"] for row in group)
        tokens = sum(row["total_tokens"] for row in group)
        cost = round(sum(row["cost_usd"] for row in group), 4)
        skill_read = sum(1 for row in group if row["used_skill_read"])
        crawl = sum(1 for row in group if row["used_crawl4ai"])
        browse = sum(1 for row in group if row["used_browse"])
        browser_scripts = sum(row["browser_script_calls"] for row in group)
        bespoke = sum(row["bespoke_code_calls"] for row in group)
        lines.append(
            f"| {agent} | {condition} | {passed}/{len(group)} | {facts_hit}/{facts_total} | "
            f"{structure_ok}/{len(group)} | {elapsed} | {tools} | {browser_scripts} | {bespoke} | "
            f"{tokens} | {cost} | {skill_read}/{len(group)} | {crawl}/{len(group)} | {browse}/{len(group)} |"
        )

    lines += [
        "",
        "## Per-task results",
        "",
        "| Agent | Condition | Task | Success | Facts | Structure | Time (s) | Tools | Output B | Tokens | Crawl4AI | Browse |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {agent} | {condition} | {task} | {success} | {facts_hit}/{facts_total} | "
            "{structure_ok} | {elapsed_s} | {tool_calls} | {output_bytes} | {total_tokens} | "
            "{used_crawl4ai} | {used_browse} |".format(
                **{**row, "success": "PASS" if row["success"] else "FAIL"}
            )
        )
    (RUNS / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nWROTE {RUNS / 'results.json'}")
    print(f"WROTE {RUNS / 'results.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
