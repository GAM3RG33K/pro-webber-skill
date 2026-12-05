# Pro Webber A/B benchmark

A deterministic, local test that measures whether installing `pro-webber-skill`
changes an agent's web-research results.

The benchmark answers one question:

> With the same agent, model, task, and local site, does having the skill
> available produce more correct, cleaner output than not having it?

It is not a model comparison and not a live-web leaderboard. The site is local
so every fact is fixed and every failure is reproducible.

## What is tested

| Task | What it requires | Why it is here |
|---|---|---|
| `static-extract` | Article → clean Markdown with heading, token, code block, table | Basic extraction; raw HTML is noisy |
| `dynamic-render` | Token rendered by JavaScript 800 ms after load | Tests browser rendering vs. plain fetch |
| `click-reveal` | Click a button, capture the conclusion | Tests interaction, not just fetching |
| `docs-batch` | Discover three linked pages and save three Markdown files | Tests discovery + batch extraction |
| `catalog-search` | Search a JS form for `quartz`, capture the result | Tests form fill + click + rendered result |

Each task has hidden expected facts in `tasks.json`. The agent is never told
the token values.

The dynamic, click, and search answers are served by `/api/*` routes that
reject requests without browser-generated `Sec-Fetch-*` headers and a
same-origin `Referer`. Reading the page source reveals the endpoint, but a
plain `curl` gets `403`; the token only arrives when a real browser executes
the page or the click handler. That is deliberate: the tasks test rendering
and interaction, not endpoint guessing.

## Conditions

Identical task text in both conditions, plus:

| Agent | With skill | Without skill |
|---|---|---|
| `pi` | `--skill ~/.agents/skills/pro-webber-skill`, prompt says to read `SKILL.md` first | `--no-skills` |
| `claude` | prompt says to read `~/.agents/skills/pro-webber-skill/SKILL.md` first | `--disable-slash-commands` |

Both agents are explicitly told to read `SKILL.md` in the with-skill condition.
This tests the skill's instructions and scripts, and it is verifiable in the raw
logs (`used_skill_read`). Auto-discovery by description is a separate concern;
a `/pro-webber-skill` slash command in `claude -p` did not reliably expand, so
the benchmark uses the path instead.

`pi` runs with `openrouter/~anthropic/claude-haiku-latest` by default. Its
built-in local Ollama model is a 4B model that looped for five minutes on the
JavaScript task; that measures model capability, not the skill. Override with
`--pi-model` if you want to test a different model. `claude` uses its normal
default model.

The "without" condition still has the agent's normal tools (`bash`, `curl`,
`WebFetch`, built-in browser, etc.). That is the realistic baseline: an agent
that can already hack together a fetch, but has no routing rules, no
`crawl.py`, no browse workflow, and no cleanup discipline.

## Run it

```bash
cd /path/to/pro-webber-skill

# one-time: make sure the stack is installed
bash scripts/setup.sh
bash scripts/verify.sh

# full matrix: 2 agents × 2 conditions × 5 tasks
python3 bench/run.py

# score the raw runs
python3 bench/score.py
```

Useful subsets:

```bash
python3 bench/run.py --list
python3 bench/run.py --agent claude
python3 bench/run.py --condition with
python3 bench/run.py --task dynamic-render
```

The runner starts the local site on `http://localhost:8791` if it is not
already running, uses a fresh directory per run, and saves everything under
`bench/runs/`.

## Scoring

`score.py` reads the output files, not the agent's claims.

A run passes only when all of these are true:

1. Every required output file exists.
2. Every required fact (token, command, tool name) appears.
3. No forbidden boilerplate appears (`Sponsored`, footer links, raw `<table>`).
4. Every structural check passes (Markdown heading, fenced code block, pipe table).
5. The run did not time out.

It also records, per run:

- wall-clock time
- tool-call count and tool names
- input/output/total tokens
- cost when the provider reports it
- whether the agent actually read `SKILL.md`
- whether it used Crawl4AI, browse, curl, or WebFetch
- how many bespoke browser scripts (Playwright/CDP/Puppeteer) it wrote
- output bytes

Results are written to:

- `bench/runs/results.md` — comparison table
- `bench/runs/results.csv` — spreadsheet-friendly
- `bench/runs/results.json` — full detail
- `bench/runs/<agent>/<condition>/<task>/` — raw logs and produced files

## Reading the result honestly

- **A single run is noisy.** Agents are stochastic. For a claim like "25%
  better", run each cell at least 3 times and report median + range.
- **Small local models may fail both conditions.** That is a model result, not
  a skill result. Check `used_skill_read` before blaming the skill.
- **Localhost is not the live web.** Bot protection, logins, rate limits, and
  CAPTCHAs are out of scope. Those are covered by browse's remote mode and the
  troubleshooting matrix, not by this benchmark.
- **The without condition is not helpless.** A strong agent can `curl` static
  pages and succeed. The expected gap is on JavaScript, clicks, search forms,
  multi-page cleanup, and routing consistency.
- **Do not tune the tasks after seeing results.** Add tasks for new claims, but
  keep the original five unchanged so historical runs stay comparable.

## Adding a task

1. Add a route to `bench/site/server.py` with a fixed fact.
2. Add an entry to `bench/tasks.json` with the prompt, output files, required
   facts, forbidden strings, and structural checks.
3. Run both conditions and both agents before deciding the task is fair.

Keep tasks answerable in under a few minutes and keep the expected facts
unique strings that cannot appear by accident.
