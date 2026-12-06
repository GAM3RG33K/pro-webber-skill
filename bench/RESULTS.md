# Pro Webber A/B benchmark — run 2026-12-06

## Environment

| Item | Value |
|---|---|
| OS | Darwin 25.6.0 arm64 |
| pi | 1.8.0 |
| pi model | `openrouter/~anthropic/claude-haiku-latest` |
| claude | 2.1.336 (Claude Code) |
| claude model | default (Sonnet 5.5) |
| Node | v26.13.0 |
| Python (Crawl4AI venv) | 3.13.12 |
| Crawl4AI | 0.9.6 |
| browse | 0.12.0 |
| Skill | 1.1.0 |

Command:

```sh
python3 bench/run.py --timeout 300
python3 bench/score.py
```

Five tasks, two conditions, two agents, one run per cell. Raw logs and every
output file are in `bench/runs/` (gitignored).

The two `pi` + `catalog-search` cells were retried after a network/power
interruption (`getaddrinfo ENOTFOUND openrouter.ai`). The retry completed with
exit 0:

```sh
python3 bench/run.py --agent pi --task catalog-search --timeout 300
```

## Summary

| Agent | Condition | Passed | Facts | Structure | Time (s) | Tool calls | Browser scripts | Bespoke cmds | Tokens | Cost (USD) | Read skill | Crawl4AI | Browse |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude | with | 5/5 | 10/10 | 5/5 | 152.24 | 21 | 0 | 1 | 1,099,275 | 0.7549 | 5/5 | 3/5 | 3/5 |
| claude | without | 5/5 | 10/10 | 5/5 | 74.12 | 19 | 4 | 0 | 749,260 | 0.3614 | 0/5 | 0/5 | 1/5 |
| pi | with | 5/5 | 10/10 | 5/5 | 214.44 | 31 | 0 | 0 | 914,514 | 0.0 | 5/5 | 3/5 | 2/5 |
| pi | without | 5/5 | 10/10 | 5/5 | 113.60 | 28 | 11 | 7 | 320,335 | 0.0 | 0/5 | 0/5 | 0/5 |

## Per-task

| Agent | Condition | Task | Result | Time (s) | Tools | Browser scripts |
|---|---|---|---|---|---|---|
| pi | with | static-extract | PASS | 33.84 | 6 | 0 |
| pi | without | static-extract | PASS | 5.95 | 3 | 0 |
| claude | with | static-extract | PASS | 16.69 | 4 | 0 |
| claude | without | static-extract | PASS | 9.69 | 2 | 0 |
| pi | with | dynamic-render | PASS | 51.71 | 7 | 0 |
| pi | without | dynamic-render | PASS | 28.67 | 6 | 2 |
| claude | with | dynamic-render | PASS | 18.54 | 4 | 0 |
| claude | without | dynamic-render | PASS | 17.72 | 5 | 2 |
| pi | with | click-reveal | PASS | 42.69 | 6 | 0 |
| pi | without | click-reveal | PASS | 29.13 | 7 | 0 |
| claude | with | click-reveal | PASS | 16.99 | 4 | 0 |
| claude | without | click-reveal | PASS | 21.92 | 5 | 0 |
| pi | with | docs-batch | PASS | 48.56 | 7 | 0 |
| pi | without | docs-batch | PASS | 13.24 | 6 | 0 |
| claude | with | docs-batch | PASS | 22.06 | 5 | 0 |
| claude | without | docs-batch | PASS | 10.09 | 3 | 0 |
| pi | with | catalog-search | PASS | 37.64 | 5 | 0 |
| pi | without | catalog-search | PASS | 36.61 | 6 | 0 |
| claude | with | catalog-search | PASS | 77.96 | 4 | 0 |
| claude | without | catalog-search | PASS | 14.70 | 4 | 0 |

## What the numbers say

**Correctness is unchanged on these tasks.** All 20 cells passed: 10/10 facts,
5/5 structure, no boilerplate, no timeouts.

**The skill still changes how the work is done.**

- `pi` without the skill wrote 11 bespoke browser scripts and 7 heredoc-style
  commands; with the skill it wrote none.
- `claude` without the skill wrote 4 browser scripts; with the skill it wrote
  none.
- `pi` with the skill finished the full matrix in 214.4s vs 113.6s without, but
  spent that time in the skill's crawl/browse path instead of writing custom
  Playwright/CDP code.
- On static and docs tasks, the skill remains slower and more token-heavy
  because it loads `SKILL.md` and waits for Crawl4AI rendering. The skill is not
  a speed win on trivial pages.

**Search/research is not measured by these five tasks.** They exercise static
extraction, delayed JavaScript rendering, click-to-reveal, multi-page docs, and
a search form. The 1.1.0 Tavily/Exa layer and research protocol are covered
separately by mocked provider tests in `scripts/validate.sh` and the search CLI
checks; a live search benchmark needs API keys and dated web content.

## What this does and does not prove

It proves the skill is installable, reproducible, and capable of completing
static extraction, delayed JavaScript rendering, click-to-reveal, multi-page
docs, and a JS search form. It also shows the 1.1.0 router did not regress the
original extraction behavior.

It does **not** prove that answers are more accurate for a strong agent on easy
pages. They were not. A capable model can `curl`, drive Playwright, or discover
`browse` on its own. The skill's measurable value here is less bespoke code, a
shorter interaction path, and a consistent tool choice.

To measure accuracy gains, use tasks where the baseline actually fails:
login-gated pages, bot-protected sites, browse.sh catalog workflows, large
batches with rate limits, or weaker/local models. Run each cell at least three
times and compare medians; one run is a smoke test, not a statistical claim.
