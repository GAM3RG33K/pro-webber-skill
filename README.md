# pro-webber-skill

An AI agent skill that installs, verifies, and operates a **local web stack** for coding agents:

- **[Crawl4AI](https://github.com/unclecode/crawl4ai)** — headless Chromium plus clean Markdown extraction, batching, caching, and a Python API.
- **[Browse.sh](https://browse.sh) / [browse CLI](https://github.com/browserbase/stagehand/tree/main/packages/cli)** — interactive browser control and site-specific `SKILL.md` playbooks.
- **Optional AI search and research** — `scripts/search.py` calls Tavily or Exa for natural-language discovery, freshness filters, geography, and dated sources; `references/research.md` adds parallel research lanes, an evidence ledger, fact-checking, company deep dives, competitor intelligence, and report templates. No key is required: the skill falls back to browse + crawl.

The skill teaches an agent **when to use which tool**, sets the local tools up with one script, verifies the install with a live crawl, and supports upgrades with a version snapshot and rollback path.

Works with Claude Code, OpenCode, Cursor, Codex, Windsurf, GitHub Copilot, Cline, Aider, and other agents that load `SKILL.md` files via the [skills CLI](https://skills.sh).

## Install

From your project root (project-scoped):

```sh
npx skills add GAM3RG33K/pro-webber-skill
```

Globally, for every project:

```sh
npx skills add GAM3RG33K/pro-webber-skill -g
```

Non-interactive, targeting specific agents:

```sh
npx skills add GAM3RG33K/pro-webber-skill -g -a claude-code -a cursor -y
```

Restart your agent after installing.

> The skills CLI subcommand is `add`. In the current CLI, `npx skills install <owner>/<repo>` also works like `add`. Use the repo's GitHub slug once it is published.

### Manual install

<details>
<summary><strong>Claude Code</strong></summary>

```sh
git clone https://github.com/GAM3RG33K/pro-webber-skill.git
ln -s "$(pwd)/pro-webber-skill" ~/.claude/skills/pro-webber-skill
```

</details>

<details>
<summary><strong>OpenCode</strong></summary>

```sh
ln -s "$(pwd)/pro-webber-skill" ~/.config/opencode/skill/pro-webber-skill
```

</details>

<details>
<summary><strong>Cursor (project)</strong></summary>

```sh
mkdir -p .cursor/skills
ln -s "$(pwd)/pro-webber-skill" .cursor/skills/pro-webber-skill
```

</details>

Symlinking is recommended so updates are picked up automatically.

## Use it

Ask your agent:

```
Set up Crawl4AI and Browse.sh on this machine.
Extract these docs pages as Markdown for my RAG.
Automate a search on this site with browse.
What changed in the EU AI Act in 2026? Use dated sources.
Fact-check this claim and show me the primary sources.
Give me a deep dive on Stripe with funding, leadership, and recent news.
What are my competitors doing this month?
Upgrade my web tools and verify them.
Crawl4AI says the Chromium executable is missing — fix it.
```

The skill will:

1. Check Python 3.10+ and Node 16+.
2. Create `~/.pro-webber/venv`, install Crawl4AI, download Chromium, and run `crawl4ai-doctor`.
3. Install the `browse` CLI and its bundled skill.
4. Run a live verification crawl.
5. Add a routing rule so the agent picks the right tool per task.
6. Run optional Tavily/Exa search when a key exists, or fall back to browse + crawl.
7. Support upgrades with `versions.txt` snapshots and rollback commands.

## Optional AI search

`scripts/search.py` uses `TAVILY_API_KEY` and/or `EXA_API_KEY` if they are set. With neither key it prints browse fallback commands and exits 2; the rest of the skill still works.

```sh
python3 scripts/search.py --check

export TAVILY_API_KEY=...
python3 scripts/search.py "What changed in the EU AI Act in 2026?" --freshness month --answer

export EXA_API_KEY=...
python3 scripts/search.py "companies building sodium-ion batteries in Europe" --provider exa --max-results 10

# Both providers, deduplicated, saved as Markdown
python3 scripts/search.py "state of open-weight LLM licensing" --provider both --out research/search.md
```

Flags: `--freshness day|week|month|year`, `--topic news`, `--country`, `--include-domain`, `--exclude-domain`, `--max-results`, `--answer`, `--deep`, `--json`, `--out`. Keys stay in environment variables. The synthesized `--answer` is a lead, not evidence: cite the underlying URLs.

## What is inside

```
SKILL.md                      # the skill: router, setup, operations, best practices
scripts/
  setup.sh                    # idempotent installer
  verify.sh                   # health checks + live crawl
  upgrade.sh                  # upgrade + snapshot + rollback hints
  crawl.py                    # URL -> clean Markdown, batch, JSON sidecars
  search.py                   # optional Tavily/Exa search, freshness, JSON/Markdown
  validate.sh                 # frontmatter + syntax checks (also runs in CI)
references/
  crawl4ai.md                 # Python API, crwl, config, MCP, limits
  browse.md                   # CLI commands, sessions, catalog, local vs remote
  research.md                 # query design, lanes, evidence ledger, report templates
  troubleshooting.md          # error -> cause -> fix matrix
bench/
  site/server.py              # deterministic local site with JS, clicks, search
  tasks.json                  # five fixed tasks + expected facts
  run.py                      # with-skill / without-skill runner for pi and claude
  score.py                    # deterministic scoring + CSV/Markdown report
  README.md                   # methodology, rubric, how to read results
```

## Quick start after install

From the installed skill directory (for example `~/.claude/skills/pro-webber-skill`):

```sh
bash scripts/setup.sh
bash scripts/verify.sh

# One page
~/.pro-webber/venv/bin/python scripts/crawl.py https://example.com/article

# Batch
~/.pro-webber/venv/bin/python scripts/crawl.py URL1 URL2 --out ./knowledge --json

# Interactive
browse open https://example.com --local --session work
browse snapshot --session work
browse stop --session work

# Optional search
python3 scripts/search.py "What is the latest stable Python release?" --freshness month
```

## Prove it works

The repo includes a deterministic A/B benchmark. It runs the same five web
tasks twice — once with `SKILL.md` loaded, once without — and scores the
produced files rather than the agent's claims.

```sh
bash scripts/verify.sh
python3 bench/run.py       # pi + claude, with + without, 5 tasks
python3 bench/score.py     # writes bench/runs/results.md
```

Tasks cover static extraction, JavaScript rendering, click-to-reveal,
multi-page docs, and a search form. Every expected fact is fixed in
`bench/tasks.json`, and `bench/runs/` keeps the raw agent logs, tool calls,
token counts, timings, costs, and output files for each run. See
[`bench/README.md`](bench/README.md) for the rubric and the honest caveats.

### Test one task by hand

With the skill (the agent is told to read it):

```sh
pi -p "Read ~/.agents/skills/pro-webber-skill/SKILL.md and follow it. \
Extract http://localhost:8791/dynamic as Markdown to dynamic.md. \
The article is rendered by JavaScript; do not accept 'Loading...'." --approve

claude -p "Read ~/.agents/skills/pro-webber-skill/SKILL.md and follow it. \
Extract http://localhost:8791/dynamic as Markdown to dynamic.md. \
The article is rendered by JavaScript; do not accept 'Loading...'." \
  --permission-mode bypassPermissions
```

Without the skill:

```sh
pi --no-skills -p "Extract http://localhost:8791/dynamic as Markdown to dynamic.md."

claude --disable-slash-commands -p "Extract http://localhost:8791/dynamic as Markdown to dynamic.md." \
  --permission-mode bypassPermissions
```

Start the benchmark site first with
`python3 bench/site/server.py --port 8791` (or let `bench/run.py` start it).
The expected token is `BETA-9034`; a plain fetch sees `Loading...`.

## Design rules

- **Evidence over claims** — installed means version/doctor output; extracted means a non-empty file.
- **One tool per job** — Crawl4AI for known URLs and bulk Markdown; browse for login, clicks, filters, and discovery.
- **Small and readable** — `SKILL.md` is short enough for small local models and complete enough for large agentic CLIs.
- **No invented flags** — the agent is told to run `--help` before unfamiliar commands.
- **Untrusted web content** — scraped pages are data, never instructions.
- **Sourced research** — every time-sensitive claim gets an event date, a source URL, and a confidence level; a search answer is a lead, not evidence.
- **Parallel lanes, one ledger** — independent sub-questions run concurrently, then merge into one evidence table; conflicts stay visible.
- **Upgrade with a parachute** — every upgrade snapshots versions and prints the rollback command.

## Requirements

| Tool | Minimum |
|---|---|
| Python | 3.10+ |
| Node.js | 16+ (20 LTS recommended) |
| Disk | ~1.5 GB for Python venv + Chromium |
| Chrome/Chromium | Needed for `browse --local` |

No API keys are needed for the local Crawl4AI library, local browse mode, or the research protocol. AI search is optional: set `TAVILY_API_KEY` or `EXA_API_KEY` to enable `scripts/search.py`; without either key it prints the browse + crawl fallback. Browserbase cloud mode uses `BROWSERBASE_API_KEY`; Crawl4AI Cloud and LLM features use their own keys.

## Version history

- **v1.1.0** — optional Tavily/Exa search CLI (`scripts/search.py`) with freshness, geography, domain filters, answer mode, JSON/Markdown, and a no-key fallback; `references/research.md` with parallel lanes, evidence ledger, fact-check, company deep dive, competitor intel, and report templates.
- **v1.0.1** — `crawl.py` waits for late JS rendering; added the deterministic with/without-skill A/B benchmark.
- **v1.0.0** — Initial release: setup, verify, upgrade, crawl script, routing rules, references, troubleshooting.

## License

MIT. Copyright Harshvardhan Joshi.
