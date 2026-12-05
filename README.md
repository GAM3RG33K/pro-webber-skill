# pro-webber-skill

An AI agent skill that installs, verifies, and operates a **local web stack** for coding agents:

- **[Crawl4AI](https://github.com/unclecode/crawl4ai)** — headless Chromium plus clean Markdown extraction, batching, caching, and a Python API.
- **[Browse.sh](https://browse.sh) / [browse CLI](https://github.com/browserbase/stagehand/tree/main/packages/cli)** — interactive browser control and site-specific `SKILL.md` playbooks.

The skill teaches an agent **when to use which tool**, sets both up with one script, verifies the install with a live crawl, and supports upgrades with a version snapshot and rollback path.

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
Upgrade my web tools and verify them.
Crawl4AI says the Chromium executable is missing — fix it.
```

The skill will:

1. Check Python 3.10+ and Node 16+.
2. Create `~/.pro-webber/venv`, install Crawl4AI, download Chromium, and run `crawl4ai-doctor`.
3. Install the `browse` CLI and its bundled skill.
4. Run a live verification crawl.
5. Add a routing rule so the agent picks the right tool per task.
6. Support upgrades with `versions.txt` snapshots and rollback commands.

## What is inside

```
SKILL.md                      # the skill: router, setup, operations, best practices
scripts/
  setup.sh                    # idempotent installer
  verify.sh                   # health checks + live crawl
  upgrade.sh                  # upgrade + snapshot + rollback hints
  crawl.py                    # URL -> clean Markdown, batch, JSON sidecars
  validate.sh                 # frontmatter + syntax checks (also runs in CI)
references/
  crawl4ai.md                 # Python API, crwl, config, MCP, limits
  browse.md                   # CLI commands, sessions, catalog, local vs remote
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
- **Upgrade with a parachute** — every upgrade snapshots versions and prints the rollback command.

## Requirements

| Tool | Minimum |
|---|---|
| Python | 3.10+ |
| Node.js | 16+ (20 LTS recommended) |
| Disk | ~1.5 GB for Python venv + Chromium |
| Chrome/Chromium | Needed for `browse --local` |

No API keys are needed for the local Crawl4AI library or local browse mode. Browserbase cloud mode uses `BROWSERBASE_API_KEY`; Crawl4AI Cloud and LLM features use their own keys.

## Version history

- **v1.0.1** — `crawl.py` waits for late JS rendering; added the deterministic with/without-skill A/B benchmark.
- **v1.0.0** — Initial release: setup, verify, upgrade, crawl script, routing rules, references, troubleshooting.

## License

MIT. Copyright Harshvardhan Joshi.
