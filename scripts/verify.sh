#!/usr/bin/env bash
# Pro Webber verification. Exit 0 only when every required check passes.
# Usage: bash scripts/verify.sh [--venv PATH] [--url URL] [--skip-crawl]
set -u

ROOT="${PRO_WEBBER_HOME:-$HOME/.pro-webber}"
VENV="${PRO_WEBBER_VENV:-$ROOT/venv}"
URL="https://example.com"
SKIP_CRAWL=0
FAILED=0
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

export CRAWL4AI_NO_CLOUD_NOTICE=1

usage() {
  cat <<'EOF'
Pro Webber verify

  bash scripts/verify.sh [options]

Options:
  --venv PATH   Virtualenv location (default: ~/.pro-webber/venv)
  --url URL     Smoke-test URL (default: https://example.com)
  --skip-crawl  Skip the live crawl
  -h, --help    Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --venv)      [ $# -ge 2 ] || { echo "FAIL --venv needs a path" >&2; exit 2; }; VENV="$2"; shift 2 ;;
    --url)       [ $# -ge 2 ] || { echo "FAIL --url needs a value" >&2; exit 2; }; URL="$2"; shift 2 ;;
    --skip-crawl) SKIP_CRAWL=1; shift ;;
    -h|--help)   usage; exit 0 ;;
    *)           echo "FAIL unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*" >&2; FAILED=1; }
info() { printf '\n-- %s\n' "$*"; }

info "Python"
if [ -x "$VENV/bin/python" ]; then
  "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' \
    && pass "python $("$VENV/bin/python" -V 2>&1)" \
    || fail "python in $VENV is older than 3.10"
else
  fail "no virtualenv at $VENV (run scripts/setup.sh)"
fi

info "Crawl4AI package"
if [ -x "$VENV/bin/python" ]; then
  VERSION="$("$VENV/bin/python" - <<'PY' 2>/dev/null
import importlib.metadata as m
try:
    print(m.version("crawl4ai"))
except Exception:
    raise SystemExit(1)
PY
)"
  if [ -n "${VERSION:-}" ]; then pass "crawl4ai $VERSION"; else fail "crawl4ai not importable"; fi
fi

info "crawl4ai-doctor"
if [ -x "$VENV/bin/crawl4ai-doctor" ]; then
  if "$VENV/bin/crawl4ai-doctor"; then pass "crawl4ai-doctor"; else fail "crawl4ai-doctor"; fi
else
  fail "crawl4ai-doctor not found in $VENV/bin"
fi

info "browse CLI"
if command -v browse >/dev/null 2>&1; then
  pass "browse at $(command -v browse)"
  if browse --help >/dev/null 2>&1; then pass "browse --help"; else fail "browse --help"; fi
else
  fail "browse not on PATH (run: npm install -g browse)"
fi

info "browse skills"
if command -v browse >/dev/null 2>&1; then
  if browse skills show >/dev/null 2>&1; then pass "browse skills show"; else fail "browse skills show (run: browse skills install)"; fi
else
  fail "skipped: browse missing"
fi

info "browse doctor"
if command -v browse >/dev/null 2>&1; then
  if OUT="$(browse doctor 2>&1)"; then
    pass "browse doctor"
  else
    fail "browse doctor"
    printf '%s\n' "$OUT" >&2
  fi
else
  fail "skipped: browse missing"
fi

info "Live crawl"
if [ "$SKIP_CRAWL" -eq 1 ]; then
  pass "skipped by request"
elif [ -x "$VENV/bin/python" ]; then
  OUT="$(mktemp -d 2>/dev/null || echo "/tmp/pro-webber-verify-$$")"
  mkdir -p "$OUT"
  if "$VENV/bin/python" "$SKILL_DIR/scripts/crawl.py" "$URL" --out "$OUT" --quiet; then
    FILE="$(find "$OUT" -type f -name '*.md' | head -1)"
    if [ -n "$FILE" ] && [ -s "$FILE" ]; then
      pass "crawl wrote $(wc -c < "$FILE" | tr -d ' ') bytes to $FILE"
    else
      fail "crawl produced no Markdown"
    fi
  else
    fail "live crawl failed for $URL"
  fi
  rm -rf "$OUT"
else
  fail "skipped: python missing"
fi

printf '\n'
if [ "$FAILED" -ne 0 ]; then
  echo "RESULT: FAILED — fix the items above. See references/troubleshooting.md" >&2
  exit 1
fi
echo "RESULT: PASSED — Crawl4AI and Browse.sh are ready."
