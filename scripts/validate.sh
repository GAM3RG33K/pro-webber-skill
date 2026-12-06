#!/usr/bin/env bash
# Local + CI validation for this skill repo.
set -euo pipefail
cd "$(dirname "$0")/.."
FAILED=0

pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*" >&2; FAILED=1; }

[ "$(head -1 SKILL.md)" = "---" ] && pass "frontmatter starts at line 1" || fail "SKILL.md must start with ---"

NAME="$(sed -n 's/^name:[[:space:]]*//p' SKILL.md | head -1)"
[ "$NAME" = "$(basename "$PWD")" ] && pass "name matches directory ($NAME)" || fail "name '$NAME' != directory '$(basename "$PWD")'"

grep -q '^description:[[:space:]]*[^[:space:]]' SKILL.md && pass "description present" || fail "description missing"

DESC_LINE="$(grep -m1 '^description:' SKILL.md || true)"
case "$DESC_LINE" in
  description:\ \"*\"|description:\ \'*\') pass "description is quoted" ;;
  *) fail "quote the description (a colon+space breaks unquoted YAML)" ;;
esac

if python3 -c 'import yaml' 2>/dev/null; then
  if python3 - <<'PY'
import sys
import yaml

text = open("SKILL.md", encoding="utf-8").read()
if not text.startswith("---\n"):
    sys.exit("frontmatter must start at line 1")
try:
    frontmatter = text.split("---", 2)[1]
except IndexError:
    sys.exit("unterminated frontmatter")
data = yaml.safe_load(frontmatter)
if not isinstance(data, dict):
    sys.exit("frontmatter is not a mapping")
for key in ("name", "description"):
    if not isinstance(data.get(key), str) or not data[key].strip():
        sys.exit(f"missing string field: {key}")
PY
  then
    pass "YAML frontmatter parses"
  else
    fail "YAML frontmatter is invalid"
  fi
else
  echo "SKIP YAML parse (install PyYAML to enable)"
fi

for script in scripts/*.sh; do
  if bash -n "$script"; then pass "bash -n $script"; else fail "bash -n $script"; fi
done

if command -v python3 >/dev/null 2>&1; then
  for script in scripts/*.py; do
    if python3 -m py_compile "$script"; then pass "python compile $script"; else fail "python compile $script"; fi
  done
  rm -rf scripts/__pycache__

  if python3 scripts/search.py --help >/dev/null 2>&1; then
    pass "search.py --help"
  else
    fail "search.py --help"
  fi

  code=0
  env -u TAVILY_API_KEY -u EXA_API_KEY python3 scripts/search.py --check >/dev/null 2>&1 || code=$?
  if [ "$code" -eq 2 ]; then pass "search.py no-key fallback"; else fail "search.py --check should exit 2 without keys (got $code)"; fi
else
  fail "python3 not found"
fi

for ref in references/*.md; do
  [ -s "$ref" ] && pass "non-empty $ref" || fail "empty $ref"
done

if [ "$FAILED" -ne 0 ]; then
  echo "RESULT: FAILED" >&2
  exit 1
fi
echo "RESULT: PASSED"
