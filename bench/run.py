#!/usr/bin/env python3
"""Run the Pro Webber with-skill / without-skill A/B benchmark.

Each (agent, condition, task) gets a fresh working directory under
bench/runs/. Raw agent logs and every produced file are kept so results can be
audited and re-scored without re-running the agents.

Usage:
    python3 bench/run.py                 # full matrix
    python3 bench/run.py --agent claude  # one agent
    python3 bench/run.py --task static-extract --condition with
    python3 bench/run.py --list          # show tasks and conditions
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
RUNS = BENCH / "runs"
SKILL_DIR = Path.home() / ".agents" / "skills" / "pro-webber-skill"
BASE_URL = "http://localhost:8791"
SERVER = BENCH / "site" / "server.py"
# pi's default local model (a 4B Ollama model) cannot finish the interaction
# tasks reliably. Use a capable hosted model so the benchmark measures the
# skill, not the model. Override with --pi-model.
PI_MODEL = "openrouter/~anthropic/claude-haiku-latest"

TASK_SUFFIX = "Work only inside the current directory. Reply DONE when finished."
PI_SKILL_PREFIX = (
    f"First read {SKILL_DIR / 'SKILL.md'} and follow that skill's instructions.\n\n"
)
CLAUDE_SKILL_PREFIX = (
    f"First read {SKILL_DIR / 'SKILL.md'} and follow that skill's instructions.\n\n"
)


def load_tasks() -> list[dict]:
    return json.loads((BENCH / "tasks.json").read_text(encoding="utf-8"))


def server_up() -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/health", timeout=2) as response:
            return response.read().decode().strip() == "ok"
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def ensure_server() -> subprocess.Popen | None:
    if server_up():
        return None
    proc = subprocess.Popen(
        [sys.executable, str(SERVER), "--port", "8791"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(50):
        if server_up():
            return proc
        time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("benchmark site failed to start on port 8791")


def build_command(agent: str, condition: str, prompt: str, pi_model: str = PI_MODEL) -> list[str]:
    body = f"{prompt}\n\n{TASK_SUFFIX}"
    if agent == "pi":
        args = [
            "pi",
            "-p",
            (PI_SKILL_PREFIX + body) if condition == "with" else body,
            "--model",
            pi_model,
            "--no-session",
            "--approve",
            "--mode",
            "json",
        ]
        args += ["--skill", str(SKILL_DIR)] if condition == "with" else ["--no-skills"]
        return args
    if agent == "claude":
        args = [
            "claude",
            "-p",
            (CLAUDE_SKILL_PREFIX + body) if condition == "with" else body,
            "--permission-mode",
            "bypassPermissions",
            "--no-session-persistence",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        if condition == "without":
            args.append("--disable-slash-commands")
        return args
    raise ValueError(agent)


def run_one(agent: str, condition: str, task: dict, timeout: int, pi_model: str) -> dict:
    run_dir = RUNS / agent / condition / task["id"]
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)

    prompt = task["prompt"]
    cmd = build_command(agent, condition, prompt, pi_model)
    (run_dir / "command.json").write_text(
        json.dumps({"argv": cmd, "cwd": str(run_dir), "prompt": prompt}, indent=2) + "\n",
        encoding="utf-8",
    )

    started = time.time()
    timed_out = False
    with (run_dir / "agent.jsonl").open("wb") as out, (run_dir / "agent.err").open("wb") as err:
        proc = subprocess.Popen(
            cmd,
            cwd=run_dir,
            stdout=out,
            stderr=err,
            start_new_session=True,
            env=os.environ.copy(),
        )
        try:
            exit_code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                exit_code = proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                exit_code = proc.wait()

    elapsed = round(time.time() - started, 2)
    meta = {
        "agent": agent,
        "condition": condition,
        "task": task["id"],
        "title": task["title"],
        "command": cmd,
        "model": pi_model if agent == "pi" else "claude-default",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "elapsed_s": elapsed,
        "exit_code": exit_code,
        "timed_out": timed_out,
    }

    # Best-effort cleanup of the session name the skill recommends.
    subprocess.run(
        ["browse", "stop", "--session", "work", "--force"],
        cwd=run_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )

    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=["pi", "claude", "all"], default="all")
    parser.add_argument("--condition", choices=["with", "without", "all"], default="all")
    parser.add_argument("--task", default="all", help="task id or 'all'")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--pi-model", default=PI_MODEL)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()

    tasks = load_tasks()
    if args.list:
        for task in tasks:
            print(task["id"], "—", task["title"])
        return 0
    if args.task != "all":
        tasks = [t for t in tasks if t["id"] == args.task]
        if not tasks:
            parser.error(f"unknown task {args.task}")

    agents = ["pi", "claude"] if args.agent == "all" else [args.agent]
    conditions = ["with", "without"] if args.condition == "all" else [args.condition]

    server = ensure_server()
    results = []
    try:
        for task in tasks:
            for agent in agents:
                for condition in conditions:
                    label = f"{agent:6s} {condition:7s} {task['id']}"
                    print(f"RUN {label}", flush=True)
                    meta = run_one(agent, condition, task, args.timeout, args.pi_model)
                    results.append(meta)
                    print(
                        f"DONE {label} exit={meta['exit_code']} "
                        f"timeout={meta['timed_out']} {meta['elapsed_s']}s",
                        flush=True,
                    )
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

    summary = BENCH / "runs" / "run-summary.json"
    (BENCH / "runs").mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
