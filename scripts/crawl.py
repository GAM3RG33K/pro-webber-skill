#!/usr/bin/env python3
"""Crawl URLs to clean Markdown with Crawl4AI.

Usage:
    python scripts/crawl.py URL [URL ...] [options]

Examples:
    python scripts/crawl.py https://example.com/article
    python scripts/crawl.py https://docs.example.com/a https://docs.example.com/b --out ./knowledge
    python scripts/crawl.py https://example.com --fit --wait-for "main" --json

Exit codes: 0 = all URLs succeeded, 1 = at least one failed.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Keep Crawl4AI's startup banner out of agent-facing output.
os.environ.setdefault("CRAWL4AI_NO_CLOUD_NOTICE", "1")


def slugify(url: str) -> str:
    raw = re.sub(r"^[a-z]+://", "", url, flags=re.IGNORECASE)
    raw = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-")
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return f"{(raw[:100] or 'page')}-{digest}"


def extract_markdown(result, prefer_fit: bool) -> str:
    md = getattr(result, "markdown", None)
    if md is None:
        return ""
    if prefer_fit:
        fit = getattr(md, "fit_markdown", None)
        if fit:
            return str(fit)
    raw = getattr(md, "raw_markdown", None)
    if raw:
        return str(raw)
    return str(md)


def build_markdown_generator():
    """Return a pruning Markdown generator, or None if the installed API differs."""
    try:
        from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

        try:
            from crawl4ai.content_filter_strategy import PruningContentFilterLXML as Filter
        except ImportError:  # older Crawl4AI
            from crawl4ai.content_filter_strategy import PruningContentFilter as Filter

        try:
            content_filter = Filter(threshold=0.48, threshold_type="fixed", min_word_threshold=0)
        except TypeError:  # older constructor signature
            content_filter = Filter(threshold=0.48)
        return DefaultMarkdownGenerator(content_filter=content_filter)
    except Exception as exc:  # pragma: no cover - depends on installed version
        print(f"WARN --fit unavailable on this Crawl4AI version: {exc}", file=sys.stderr)
        return None


def make_run_config(args):
    from crawl4ai import CacheMode, CrawlerRunConfig

    kwargs = {
        "cache_mode": CacheMode.BYPASS if args.no_cache else CacheMode.ENABLED,
        "page_timeout": args.timeout,
        # Wait for late timers/XHR/fetch rendering instead of stopping at
        # DOMContentLoaded. networkidle alone can fire before a setTimeout.
        "wait_until": "networkidle",
        "delay_before_return_html": 1.2,
        "verbose": False,
    }
    if args.wait_for:
        kwargs["wait_for"] = args.wait_for
    if args.fit:
        generator = build_markdown_generator()
        if generator is not None:
            kwargs["markdown_generator"] = generator
    return CrawlerRunConfig(**kwargs)


async def crawl_all(args) -> int:
    from crawl4ai import AsyncWebCrawler, BrowserConfig

    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    run_config = make_run_config(args)
    failures = 0

    async with AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False)) as crawler:
        for url in args.urls:
            try:
                result = await crawler.arun(url=url, config=run_config)
                if not getattr(result, "success", False):
                    raise RuntimeError(getattr(result, "error_message", "crawl failed"))

                text = extract_markdown(result, args.fit).strip()
                if not text:
                    raise RuntimeError("empty Markdown (page may need JS rendering or a wait selector)")

                stem = slugify(url)
                md_path = out_dir / f"{stem}.md"
                md_path.write_text(text + "\n", encoding="utf-8")

                if args.json:
                    meta = {
                        "url": url,
                        "status_code": getattr(result, "status_code", None),
                        "markdown_chars": len(text),
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "file": md_path.name,
                    }
                    (out_dir / f"{stem}.json").write_text(
                        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
                    )

                if not args.quiet:
                    print(f"OK {md_path} {len(text)} chars")
            except Exception as exc:
                failures += 1
                print(f"FAIL {url} {exc}", file=sys.stderr)

    return 1 if failures else 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Crawl URLs to clean Markdown with Crawl4AI.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("urls", nargs="+", help="One or more http(s) URLs")
    parser.add_argument("--out", default="./crawl-output", help="Output directory")
    parser.add_argument("--fit", action="store_true", help="Prefer boilerplate-filtered Markdown")
    parser.add_argument("--wait-for", default=None, help="CSS selector to wait for before extracting")
    parser.add_argument("--timeout", type=int, default=30000, help="Page timeout in milliseconds")
    parser.add_argument("--no-cache", action="store_true", help="Bypass the Crawl4AI cache")
    parser.add_argument("--json", action="store_true", help="Write a metadata sidecar per URL")
    parser.add_argument("--quiet", action="store_true", help="Only print errors")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        return asyncio.run(crawl_all(args))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except ImportError:
        print(
            "FAIL Crawl4AI is not installed for this Python. Run scripts/setup.sh, "
            "then use ~/.pro-webber/venv/bin/python.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"FAIL unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
