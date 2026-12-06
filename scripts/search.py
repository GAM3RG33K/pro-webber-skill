#!/usr/bin/env python3
"""AI web search through Tavily or Exa, with a no-key fallback path.

Ask a complete natural-language question, not a keyword fragment:

    python scripts/search.py "What changed in the EU AI Act in 2026?" --freshness month
    python scripts/search.py "Stripe latest funding round" --provider exa --answer --json
    python scripts/search.py "best vector database for RAG" --max-results 10 --markdown

Keys are optional and read from the environment:

    TAVILY_API_KEY   enables Tavily
    EXA_API_KEY      enables Exa

With both keys, --provider auto prefers Tavily; --provider both queries both and
deduplicates by canonical URL. With no key the script prints the browse/crawl
fallback and exits 2. Exit codes: 0 success, 1 provider error, 2 no provider.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

FRESHNESS_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
PROVIDERS = ("auto", "tavily", "exa", "both", "none")
TRACKING_PARAM = re.compile(
    r"^(utm_|fbclid$|gclid$|dclid$|msclkid$|mc_cid$|mc_eid$|ref$|ref_|source$)",
    re.IGNORECASE,
)


class SearchError(RuntimeError):
    """A provider or transport error with a user-readable message."""


def env(name: str) -> str:
    return os.environ.get(name, "").strip()


def have_tavily() -> bool:
    return bool(env("TAVILY_API_KEY"))


def have_exa() -> bool:
    return bool(env("EXA_API_KEY"))


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def cutoff(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")


def canonical_url(url: str) -> str:
    """Normalize a URL for deduplication without changing its destination."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return url.strip()
    query = [
        (key, value)
        for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not TRACKING_PARAM.match(key)
    ]
    query.sort()
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), path, urllib.parse.urlencode(query), "")
    )


def post_json(url: str, payload: dict, headers: dict, timeout: int, retries: int = 2) -> dict:
    """POST JSON with a short retry on rate limits and transient server errors."""
    body = json.dumps(payload).encode("utf-8")
    request_headers = {"Content-Type": "application/json", "Accept": "application/json", **headers}
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=body, headers=request_headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                try:
                    return json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise SearchError(f"provider returned non-JSON: {raw[:300]}") from exc
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            last_error = SearchError(f"HTTP {exc.code}: {detail}")
            if exc.code in {429, 500, 502, 503, 504} and attempt < retries:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise last_error from exc
        except urllib.error.URLError as exc:
            last_error = SearchError(f"network error: {exc.reason}")
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise last_error from exc
    raise last_error or SearchError("request failed")


def trim(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if limit > 0 and len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def base_url(provider: str) -> str:
    default = "https://api.tavily.com" if provider == "tavily" else "https://api.exa.ai"
    return env(f"{provider.upper()}_BASE_URL").rstrip("/") or default


def search_tavily(query: str, args) -> dict:
    key = env("TAVILY_API_KEY")
    if not key:
        raise SearchError("TAVILY_API_KEY is not set")
    payload = {
        "query": query,
        "search_depth": "advanced" if args.deep else "basic",
        "max_results": args.max_results,
        "include_answer": bool(args.answer),
        "include_raw_content": False,
        "include_domains": args.include_domain,
        "exclude_domains": args.exclude_domain,
    }
    if args.topic:
        payload["topic"] = args.topic
    if args.country and args.topic != "news":
        payload["country"] = args.country
    days = FRESHNESS_DAYS.get(args.freshness or "")
    if days:
        payload["start_date"] = cutoff(days)
        if args.topic == "news":
            payload["days"] = days

    body = post_json(
        base_url("tavily") + "/search",
        payload,
        {"Authorization": f"Bearer {key}"},
        args.timeout,
    )
    results = []
    for item in body.get("results", []) or []:
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        results.append(
            {
                "title": trim(str(item.get("title") or url), 200),
                "url": url,
                "snippet": trim(str(item.get("content") or ""), args.snippet_chars),
                "published": item.get("published_date") or None,
                "score": item.get("score"),
                "provider": "tavily",
            }
        )
    return {"provider": "tavily", "answer": str(body.get("answer") or ""), "results": results}


def search_exa(query: str, args) -> dict:
    key = env("EXA_API_KEY")
    if not key:
        raise SearchError("EXA_API_KEY is not set")
    payload = {
        "query": query,
        "type": "auto",
        "numResults": args.max_results,
        "contents": {
            "text": {"maxCharacters": max(args.snippet_chars * 3, 1200)},
            "highlights": True,
        },
    }
    if args.topic == "news":
        payload["category"] = "news"
    if args.include_domain:
        payload["includeDomains"] = args.include_domain
    if args.exclude_domain:
        payload["excludeDomains"] = args.exclude_domain
    days = FRESHNESS_DAYS.get(args.freshness or "")
    if days:
        payload["startPublishedDate"] = cutoff(days) + "T00:00:00.000Z"

    body = post_json(
        base_url("exa") + "/search",
        payload,
        {"x-api-key": key},
        args.timeout,
    )
    results = []
    for item in body.get("results", []) or []:
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        highlights = item.get("highlights") or []
        snippet = item.get("text") or " ".join(str(part) for part in highlights)
        results.append(
            {
                "title": trim(str(item.get("title") or url), 200),
                "url": url,
                "snippet": trim(str(snippet), args.snippet_chars),
                "published": item.get("publishedDate") or None,
                "score": item.get("score"),
                "provider": "exa",
            }
        )

    answer = ""
    if args.answer:
        try:
            answer_body = post_json(
                base_url("exa") + "/answer",
                {"query": query, "text": False},
                {"x-api-key": key},
                args.timeout,
            )
            answer = str(answer_body.get("answer") or "")
        except SearchError as exc:
            print(f"WARN Exa answer endpoint failed: {exc}", file=sys.stderr)

    return {"provider": "exa", "answer": answer, "results": results}


def selected_providers(requested: str) -> list[str]:
    available = []
    if have_tavily():
        available.append("tavily")
    if have_exa():
        available.append("exa")
    if requested == "none":
        return []
    if requested == "auto":
        return available[:1]
    if requested == "both":
        return available
    if requested in available:
        return [requested]
    return []


def dedupe(results: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    ordered: list[dict] = []
    for item in results:
        key = canonical_url(item["url"])
        if key not in seen:
            seen[key] = item
            ordered.append(item)
            continue
        existing = seen[key]
        if len(item.get("snippet", "")) > len(existing.get("snippet", "")):
            existing["snippet"] = item["snippet"]
        if item.get("published") and not existing.get("published"):
            existing["published"] = item["published"]
        if item.get("score") is not None and (
            existing.get("score") is None or item["score"] > existing["score"]
        ):
            existing["score"] = item["score"]
    return ordered


def run_search(query: str, args) -> tuple[dict, int]:
    providers = selected_providers(args.provider)
    if not providers:
        return no_provider(query, args.provider), 2

    collected: list[dict] = []
    answers: list[str] = []
    used: list[str] = []
    failures: list[str] = []

    for provider in providers:
        try:
            if provider == "tavily":
                response = search_tavily(query, args)
            else:
                response = search_exa(query, args)
        except SearchError as exc:
            failures.append(f"{provider}: {exc}")
            print(f"WARN {provider} search failed: {exc}", file=sys.stderr)
            continue
        used.append(provider)
        collected.extend(response["results"])
        if response.get("answer"):
            answers.append(response["answer"].strip())

    if not used:
        detail = "; ".join(failures) or "no provider ran"
        return {
            "query": query,
            "providers": [],
            "results": [],
            "answer": "",
            "error": "search_failed",
            "detail": detail,
        }, 1

    days = FRESHNESS_DAYS.get(args.freshness or "")
    data = {
        "query": query,
        "providers": used,
        "freshness": args.freshness,
        "since": cutoff(days) if days else None,
        "country": args.country,
        "topic": args.topic,
        "retrieved_at": iso_now(),
        "answer": "\n\n".join(answers),
        "results": dedupe(collected)[: args.max_results],
    }
    if failures:
        data["warnings"] = failures
    return data, 0


def no_provider(query: str, requested: str) -> dict:
    encoded = urllib.parse.quote_plus(query)
    return {
        "query": query,
        "providers": [],
        "results": [],
        "answer": "",
        "error": "no_search_provider",
        "detail": (
            f"--provider {requested} requested, but the matching API key is not set."
            if requested not in {"auto", "none"}
            else "Neither TAVILY_API_KEY nor EXA_API_KEY is set."
        ),
        "fallback": [
            f'browse open "https://duckduckgo.com/?q={encoded}" --local --session research',
            "browse get markdown body --session research",
            "python scripts/crawl.py <result-url> --out ./research",
        ],
        "fallback_note": "Set TAVILY_API_KEY or EXA_API_KEY to enable AI search.",
    }


def render_markdown(data: dict) -> str:
    lines = ["# Search results", ""]
    lines.append(f"**Query:** {data['query']}")
    if data.get("providers"):
        lines.append(f"**Providers:** {', '.join(data['providers'])}")
    if data.get("freshness"):
        since = f" (since {data['since']})" if data.get("since") else ""
        lines.append(f"**Freshness:** {data['freshness']}{since}")
    if data.get("country"):
        lines.append(f"**Country:** {data['country']}")
    if data.get("topic"):
        lines.append(f"**Topic:** {data['topic']}")
    lines.append(f"**Retrieved:** {data.get('retrieved_at') or iso_now()}")
    lines.append(f"**Results:** {len(data.get('results', []))}")
    lines.append("")

    if data.get("answer"):
        lines.extend(["## Answer", "", data["answer"].strip(), ""])

    if data.get("error"):
        lines.extend(["## Error", "", f"`{data['error']}` — {data.get('detail', '')}", ""])
        if data.get("fallback"):
            lines.extend(["## No-key fallback", ""])
            for command in data["fallback"]:
                lines.append(f"```bash\n{command}\n```")
            if data.get("fallback_note"):
                lines.extend(["", data["fallback_note"]])
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    if not data.get("results"):
        lines.extend(
            [
                "## No results",
                "",
                "Broaden the query, drop `--freshness` or domain filters, or use the "
                "browse/crawl fallback.",
                "",
            ]
        )
        return "\n".join(lines).rstrip() + "\n"

    lines.extend(["## Results", ""])
    for index, item in enumerate(data["results"], start=1):
        host = urllib.parse.urlsplit(item["url"]).netloc
        lines.append(f"{index}. **[{item['title']}]({item['url']})**")
        details = [f"source: `{host}`"]
        if item.get("published"):
            details.append(f"published: {item['published']}")
        if item.get("score") is not None:
            details.append(f"score: {item['score']}")
        if item.get("provider"):
            details.append(f"via: {item['provider']}")
        lines.append("   - " + " · ".join(details))
        if item.get("snippet"):
            lines.append("   > " + item["snippet"].replace("\n", " "))
        lines.append("")

    lines.extend(["## Cited sources", ""])
    for index, item in enumerate(data["results"], start=1):
        lines.append(f"{index}. {item['url']}")
    lines.append("")
    if data.get("warnings"):
        lines.extend(["## Warnings", ""])
        for warning in data["warnings"]:
            lines.append(f"- {warning}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def check_providers(as_json: bool) -> int:
    status = {
        "tavily": {"key_set": have_tavily(), "base_url": base_url("tavily")},
        "exa": {"key_set": have_exa(), "base_url": base_url("exa")},
        "fallback": "browse + crawl.py",
    }
    if as_json:
        print(json.dumps(status, indent=2))
    else:
        for name in ("tavily", "exa"):
            state = "ready" if status[name]["key_set"] else "no key"
            print(f"{name}: {state}")
        print("fallback: browse + crawl.py (always available)")
    return 0 if have_tavily() or have_exa() else 2


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="AI web search via Tavily or Exa, with a no-key fallback.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("query", nargs="*", help="Complete natural-language question")
    parser.add_argument("-q", "--query-opt", dest="query_opt", default=None, help="Query (alternative to positional)")
    parser.add_argument("--provider", choices=PROVIDERS, default="auto", help="Search provider")
    parser.add_argument("--max-results", type=int, default=8, help="Maximum results to keep")
    parser.add_argument("--freshness", choices=tuple(FRESHNESS_DAYS), default=None, help="Only recent results")
    parser.add_argument("--country", default=None, help="Country code or name (Tavily)")
    parser.add_argument("--topic", choices=("general", "news"), default=None, help="Result focus")
    parser.add_argument("--include-domain", action="append", default=[], metavar="DOMAIN", help="Restrict to a domain; repeatable")
    parser.add_argument("--exclude-domain", action="append", default=[], metavar="DOMAIN", help="Exclude a domain; repeatable")
    parser.add_argument("--answer", action="store_true", help="Ask the provider for a synthesized answer")
    parser.add_argument("--deep", action="store_true", help="Use Tavily advanced search depth")
    parser.add_argument("--snippet-chars", type=int, default=600, help="Snippet length in output")
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of Markdown")
    parser.add_argument("--out", default=None, help="Write output to this file")
    parser.add_argument("--check", action="store_true", help="Report provider/key availability and exit")
    args = parser.parse_args(argv)
    if not args.check:
        args.query_text = " ".join(args.query).strip() or (args.query_opt or "").strip()
        if not args.query_text:
            parser.error("provide a natural-language question")
        if args.max_results < 1:
            parser.error("--max-results must be at least 1")
        if args.snippet_chars < 0:
            parser.error("--snippet-chars cannot be negative")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.check:
        return check_providers(args.json)

    data, code = run_search(args.query_text, args)
    output = json.dumps(data, indent=2, ensure_ascii=False) + "\n" if args.json else render_markdown(data)

    if args.out:
        path = os.path.abspath(os.path.expanduser(args.out))
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(output)
        print(f"Wrote {path}", file=sys.stderr)
    else:
        sys.stdout.write(output)

    return code


if __name__ == "__main__":
    raise SystemExit(main())
