# Troubleshooting matrix

Run `bash scripts/verify.sh` first; it checks the local tools and does a live crawl. Run `python3 scripts/search.py --check` to inspect the optional search providers.

## Install-time

| Error | Cause | Fix |
|---|---|---|
| `Python 3.10+ not found` | Old system Python | Install 3.12+, ensure `python3` points to it |
| `No module named venv` | Distro splits venv | Debian/Ubuntu: `sudo apt install python3-venv` |
| `pip: command not found` | Venv not active / wrong path | Use `~/.pro-webber/venv/bin/pip` directly |
| `npm: command not found` | Node missing | Install Node 20 LTS from nodejs.org |
| `EACCES` on `npm install -g` | Global prefix not writable | `npm config set prefix "$HOME/.npm-global"`; add `$HOME/.npm-global/bin` to PATH |
| `browse: command not found` after install | npm global bin not on PATH | `npm prefix -g`, add `<prefix>/bin`, reopen shell |
| `crawl4ai-setup: command not found` | Package not installed in the active venv | `~/.pro-webber/venv/bin/pip install -U crawl4ai` |
| `No matching distribution found for crawl4ai-setup` | Not a PyPI package | It is a console script; install `crawl4ai` only |
| `Unsupported Python version` | < 3.10 | Upgrade Python; do not force-install |

## Crawl4AI

| Error | Cause | Fix |
|---|---|---|
| `Executable doesn't exist ... chromium` | `crawl4ai-setup` skipped or interrupted | `~/.pro-webber/venv/bin/crawl4ai-setup` |
| `Host system is missing dependencies` (Linux) | OS libs absent | `~/.pro-webber/venv/bin/python -m playwright install --with-deps chromium` (sudo may be needed) |
| First crawl hangs | Browser download or page timeout | Re-run setup; raise `--timeout`; check network |
| Empty Markdown | JS-rendered page or wrong selector | `crawl.py` waits 1.2 s by default; add `--wait-for "main"`, try `--fit`, or use browse first |
| `net::ERR_...` / DNS | URL or network issue | Verify the URL in a normal browser |
| `403` / CAPTCHA | Bot protection | Use browse `--remote`; do not build evasion |
| `ModuleNotFoundError: crawl4ai` | Wrong interpreter | Use `~/.pro-webber/venv/bin/python`, not system `python3` |
| `--fit` warning | API renamed between versions | Script falls back to raw Markdown; upgrade or drop `--fit` |
| Cache returns stale page | Cache enabled | Add `--no-cache` or set `CacheMode.BYPASS` |
| `table crawled_data has no column named etag` | DB deleted but `~/.crawl4ai/version.txt` still says current, so migrations skip | `rm ~/.crawl4ai/crawl4ai.db ~/.crawl4ai/version.txt`; rerun the crawl |
| Disk full during setup | Chromium + Patchright ~1.5 GB | Free space; `playwright uninstall` old browsers |

## Browse CLI

| Error | Cause | Fix |
|---|---|---|
| `No active page` | No tab in the session | `browse open <url> --session <name>` or `browse tab new <url> --session <name>` |
| `Driver daemon ... is not running` | Daemon not started | Run the exact `browse open` command the error prints |
| `No Chrome or Chromium found` | No local browser | Install Chrome, or use `--remote` with a key |
| `401 Unauthorized` | Invalid `BROWSERBASE_API_KEY` forces remote | Fix/unset the key, or add `--local` |
| `Ref not found` / stale ref | DOM changed since snapshot | `browse snapshot` again, use a fresh ref |
| Session mode conflict | Passing `--headed` to a headless session | `browse stop --session <name>` and restart |
| Remote fails | Key, plan, or network | `browse doctor --json`; `browse cloud projects list` |
| Skill install fails on `npx` | Old Node | Install Node 20 LTS |
| New skill not available | Loaded at session start | Start a new agent session |
| Port/daemon stuck | Stale process | `browse stop --force`, retry once |

## Search providers (Tavily / Exa)

| Error | Cause | Fix |
|---|---|---|
| `search.py` exits 2 with `no_search_provider` | Neither `TAVILY_API_KEY` nor `EXA_API_KEY` is set | Run the printed browse fallback, or export a key |
| `--provider tavily` exits 2 | Tavily key missing while Exa is present | Export `TAVILY_API_KEY`, use `--provider auto`, or use Exa |
| `HTTP 401` / `HTTP 403` | Invalid, expired, or revoked key | Replace the env var; do not retry unchanged |
| `HTTP 429` | Rate limit or plan quota | Wait, retry once, lower `--max-results`, reduce parallel lanes |
| `HTTP 400` with `country` | Provider rejects the country for that topic | Drop `--country` or use `--topic general` |
| Exa answer endpoint fails | `/answer` unavailable on the plan | Search results still return; synthesize from the pages |
| Results are all derivative | The query is too broad or SEO-heavy | Add `--include-domain` for primary sources or search `site:<domain>` |
| No results after `--freshness` | Window too narrow | Widen the window or drop the flag |
| Scores look incomparable | Tavily and Exa score differently | Do not rank across providers; dedupe by URL and read the sources |
| Key appears in a report or log | Secret was inlined on a command line | Move it to the environment and rotate the key |

## Integration

| Symptom | Fix |
|---|---|
| Agent ignores the tools | Add the routing block from SKILL.md §3 Step 4 to `AGENTS.md`/`CLAUDE.md` |
| Agent uses browse for 30 static pages | Route known URLs to `scripts/crawl.py`; reserve browse for interaction |
| Agent pastes raw HTML | Require Markdown output; store files, not context |
| Duplicate work | Cache Markdown by URL + date; check `crawl-output/` before recrawling |
| Inconsistent results | Pin versions in `~/.pro-webber/versions.txt`; record URL, timestamp, and hash |
| Agent states undated live facts | Require an event date + source URL per claim; a search answer summary is not evidence |
| Agent stops because no search key | Follow the fallback printed by `search.py`; AI search is optional |
| Secrets leaked | Move keys to env vars; rotate the exposed key immediately |

## Upgrade

| Symptom | Fix |
|---|---|
| Upgrade broke extraction | Roll back: `pip install crawl4ai==<old>` then `crawl4ai-setup` |
| Upgrade broke browse | `npm install -g browse@<old>` then `browse skills install` |
| `verify.sh` fails after upgrade | Read release notes; upgrade one tool at a time; roll back the failing one |
| Browser mismatch after Crawl4AI upgrade | Re-run `crawl4ai-setup`; it re-downloads the matching Chromium |

## Recovery

1. Stop: `browse stop --force`.
2. Re-run: `bash scripts/verify.sh`.
3. Read the first FAIL line, not the last.
4. Apply one fix from this file.
5. Re-run verify. Never stack fixes blindly.
6. If still broken, capture: OS, `python3 -V`, `node -v`, Crawl4AI version,
   browse version, exact command, full error.
