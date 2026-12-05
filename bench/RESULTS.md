# Pro Webber A/B benchmark — run 2026-12-05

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

Command:

```sh
python3 bench/run.py --timeout 300
python3 bench/score.py
```

Five tasks, two conditions, two agents, one run per cell. Raw logs and every
output file are in `bench/runs/` (gitignored).

## Summary

| Agent | Condition | Passed | Facts | Structure | Time (s) | Tool calls | Browser scripts | Bespoke cmds | Tokens | Cost (USD) | Read skill | Crawl4AI | Browse |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude | with | 5/5 | 10/10 | 5/5 | 105.17 | 21 | 0 | 1 | 1,053,867 | 0.7083 | 5/5 | 3/5 | 3/5 |
| claude | without | 5/5 | 10/10 | 5/5 | 78.29 | 24 | 10 | 2 | 933,223 | 0.4079 | 0/5 | 1/5 | 1/5 |
| pi | with | 5/5 | 10/10 | 5/5 | 230.67 | 31 | 0 | 1 | 859,821 | 0.0 | 5/5 | 3/5 | 5/5 |
| pi | without | 5/5 | 10/10 | 5/5 | 203.92 | 32 | 13 | 9 | 396,658 | 0.0 | 0/5 | 0/5 | 0/5 |

## Per-task

| Agent | Condition | Task | Result | Time (s) | Tools | Browser scripts |
|---|---|---|---|---|---|---|
| pi | with | static-extract | PASS | 40.53 | 5 | 0 |
| pi | without | static-extract | PASS | 8.33 | 3 | 0 |
| claude | with | static-extract | PASS | 15.03 | 4 | 0 |
| claude | without | static-extract | PASS | 7.53 | 2 | 0 |
| pi | with | dynamic-render | PASS | 54.38 | 8 | 0 |
| pi | without | dynamic-render | PASS | 30.36 | 9 | 2 |
| claude | with | dynamic-render | PASS | 24.36 | 5 | 0 |
| claude | without | dynamic-render | PASS | 24.31 | 7 | 3 |
| pi | with | click-reveal | PASS | 47.77 | 6 | 0 |
| pi | without | click-reveal | PASS | 121.00 | 8 | 5 |
| claude | with | click-reveal | PASS | 17.44 | 4 | 0 |
| claude | without | click-reveal | PASS | 19.24 | 5 | 0 |
| pi | with | docs-batch | PASS | 52.68 | 7 | 0 |
| pi | without | docs-batch | PASS | 13.55 | 4 | 0 |
| claude | with | docs-batch | PASS | 30.47 | 4 | 0 |
| claude | without | docs-batch | PASS | 10.44 | 3 | 0 |
| pi | with | catalog-search | PASS | 35.31 | 5 | 0 |
| pi | without | catalog-search | PASS | 30.68 | 8 | 0 |
| claude | with | catalog-search | PASS | 17.87 | 4 | 0 |
| claude | without | catalog-search | PASS | 16.77 | 7 | 0 |

## What the numbers say

**Correctness did not differ on these five tasks.** Both strong agents solved
all of them with and without the skill: 10/10 facts, 5/5 structure, no
boilerplate, no timeouts.

**The skill changed how the work was done.**

- `pi` without the skill wrote 13 bespoke browser scripts and 9 heredoc-style
  scripts; with the skill it wrote none. It used `crawl.py` and `browse`
  instead.
- `claude` without the skill wrote 10 browser scripts; with the skill it wrote
  none.
- On the click task, `pi` took 121s and 5 browser scripts without the skill vs
  48s with `browse`.
- On static and docs tasks, the skill was slower and used more tokens because
  it loaded `SKILL.md` and waited for Crawl4AI rendering. The skill is not a
  speed win on trivial pages.

**Cost:** the with-skill Claude runs cost about 1.7× more (mostly from loading
the skill and using the crawler). `pi` runs used a free hosted model, so cost
is zero.

## What this does and does not prove

It proves the skill is installable, reproducible, and capable of completing
static extraction, delayed JavaScript rendering, click-to-reveal, multi-page
docs, and a JS search form. It also found a real defect: before this run,
`crawl.py` returned `Loading...` on pages that render after a `setTimeout`.
The script now waits for `networkidle` plus 1.2s, and the dynamic task passes.

It does **not** prove that answers are more accurate for a strong agent on
easy pages. They were not. A capable model can `curl`, drive Playwright, or
discover `browse` on its own. The skill's measurable value here is less
bespoke code, a shorter interaction path, and a consistent tool choice.

To measure accuracy gains, use tasks where the baseline actually fails:
login-gated pages, bot-protected sites, site-specific browse.sh catalog
workflows, large batches with rate limits, or weaker/local models. Run each
cell at least three times and compare medians; one run is a smoke test, not a
statistical claim.
