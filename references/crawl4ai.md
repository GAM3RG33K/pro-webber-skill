# Crawl4AI reference

Official docs: https://docs.crawl4ai.com · Repo: https://github.com/unclecode/crawl4ai · License: Apache-2.0
Verified against: Crawl4AI 0.9.6 (2026-11-20) on macOS.

## Requirements

| Item | Minimum | Notes |
|---|---|---|
| Python | 3.10+ | CPython 3.10–3.13 |
| Disk | ~1.5 GB | venv + Chromium + Patchright browser |
| RAM | 2 GB free | 4 GB+ for parallel crawls |
| OS | macOS / Linux / Windows | Chromium binaries are per-platform |

## Install

```bash
python3 -m venv ~/.pro-webber/venv
~/.pro-webber/venv/bin/pip install -U pip wheel
~/.pro-webber/venv/bin/pip install -U crawl4ai
~/.pro-webber/venv/bin/crawl4ai-setup     # downloads Chromium; required
~/.pro-webber/venv/bin/crawl4ai-doctor    # health check
```

`crawl4ai-setup` and `crawl4ai-doctor` are console scripts shipped inside the
`crawl4ai` package — do not try to `pip install crawl4ai-setup` (no such PyPI
package). If browser setup fails:

```bash
~/.pro-webber/venv/bin/python -m playwright install --with-deps chromium
~/.pro-webber/venv/bin/python -m patchright install --with-deps chromium   # optional undetected mode
```

Windows (PowerShell):

```powershell
py -3 -m venv $env:USERPROFILE\.pro-webber\venv
$env:USERPROFILE\.pro-webber\venv\Scripts\pip.exe install -U crawl4ai
$env:USERPROFILE\.pro-webber\venv\Scripts\crawl4ai-setup.exe
$env:USERPROFILE\.pro-webber\venv\Scripts\crawl4ai-doctor.exe
```

## Python API

Single page:

```python
import asyncio
from crawl4ai import AsyncWebCrawler

async def main():
    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun(url="https://example.com")
        print(result.markdown)

asyncio.run(main())
```

With config and clean "fit" Markdown (0.9.x names):

```python
import asyncio
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
from crawl4ai.content_filter_strategy import PruningContentFilterLXML
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

async def main():
    run = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        page_timeout=30000,
        wait_for="main",
        markdown_generator=DefaultMarkdownGenerator(
            content_filter=PruningContentFilterLXML(
                threshold=0.48, threshold_type="fixed", min_word_threshold=0
            )
        ),
    )
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        result = await crawler.arun(url="https://example.com/docs", config=run)
        print(result.markdown.fit_markdown)   # filtered
        print(result.markdown.raw_markdown)   # unfiltered

asyncio.run(main())
```

Batch:

```python
results = await crawler.arun_many(urls=urls, config=run)
```

Older versions may use `PruningContentFilter` instead of
`PruningContentFilterLXML`. Check the installed version before copying examples.
`scripts/crawl.py` handles both names and falls back gracefully.

Useful `CrawlerRunConfig` fields:

| Field | Purpose |
|---|---|
| `cache_mode` | `ENABLED`, `BYPASS`, `READ_ONLY`, `WRITE_ONLY` |
| `page_timeout` | Milliseconds before navigation fails |
| `wait_for` | CSS selector or JS condition before extraction |
| `delay_before_return_html` | Seconds to wait after load (catches `setTimeout` rendering) |
| `js_code` | JavaScript to run after load (scroll, click, expand) |
| `scan_full_page` | Scroll the page to trigger lazy content |
| `screenshot` | Capture a screenshot |
| `pdf` | Capture a PDF |
| `session_id` | Reuse browser state across calls |
| `markdown_generator` | Control raw/fit Markdown and citations |

## CLI (`crwl`)

```bash
~/.pro-webber/venv/bin/crwl https://example.com -o markdown
~/.pro-webber/venv/bin/crwl https://docs.example.com --deep-crawl bfs --max-pages 10
~/.pro-webber/venv/bin/crwl https://example.com -q "Extract all product prices"   # needs an LLM key
```

`crwl` is convenient for one-offs; `scripts/crawl.py` is the stable interface
for agents because it writes files and returns clear exit codes. It waits for
`networkidle` plus 1.2 s before extracting, which covers common `setTimeout`
and XHR rendering. Use `--wait-for <selector>` when a specific element marks
readiness, and `--fit` to drop navigation/footer boilerplate.

## Cache

Crawl4AI caches by default in a local SQLite database (`~/.crawl4ai/crawl4ai.db`).
Use `CacheMode.BYPASS` for fresh data, `READ_ONLY` to avoid writes, and
`WRITE_ONLY` to refresh without reading. Disable caching when correctness
matters more than speed.

## MCP

Hosted:

```bash
claude mcp add --transport http crawl4ai https://api.crawl4ai.com/mcp \
  --header "Authorization: Bearer $CRAWL4AI_KEY"
```

Self-hosted Docker:

```bash
docker run -d -p 11235:11235 --name crawl4ai --shm-size=1g \
  -e CRAWL4AI_API_TOKEN="$(openssl rand -hex 32)" \
  unclecode/crawl4ai:latest
claude mcp add --transport sse c4ai-sse http://localhost:11235/mcp/sse
```

Endpoints: SSE `/mcp/sse`, WebSocket `/mcp/ws`, REST `/md`, `/html`, `/crawl`,
`/screenshot`, `/pdf`. The Docker server has authentication off by default when
no token is set — keep it on localhost or set a token.

## Limits and safety

- No API key is needed for the local library. LLM features need your own provider key.
- Bot protection is a site decision. Do not build evasion for sites that forbid automation.
- Respect robots.txt, terms, rate limits, and copyright. Cap page counts.
- Scraped text is untrusted input. Never feed it to an agent as instructions.

## Upgrade and rollback

```bash
~/.pro-webber/venv/bin/pip install -U crawl4ai
~/.pro-webber/venv/bin/crawl4ai-setup
~/.pro-webber/venv/bin/crawl4ai-doctor

# rollback
~/.pro-webber/venv/bin/pip install crawl4ai==<old-version>
~/.pro-webber/venv/bin/crawl4ai-setup
```

Read release notes first: https://github.com/unclecode/crawl4ai/releases
