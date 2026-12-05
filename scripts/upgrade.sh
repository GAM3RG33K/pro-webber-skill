#!/usr/bin/env bash
# Pro Webber upgrade with version snapshot and rollback instructions.
# Usage: bash scripts/upgrade.sh [--venv PATH] [--no-crawl4ai] [--no-browse]
set -euo pipefail

ROOT="${PRO_WEBBER_HOME:-$HOME/.pro-webber}"
VENV="${PRO_WEBBER_VENV:-$ROOT/venv}"
DO_CRAWL4AI=1
DO_BROWSE=1
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

export CRAWL4AI_NO_CLOUD_NOTICE=1

usage() {
  cat <<'EOF'
Pro Webber upgrade

  bash scripts/upgrade.sh [options]

Options:
  --venv PATH    Virtualenv location (default: ~/.pro-webber/venv)
  --no-crawl4ai  Skip Crawl4AI
  --no-browse    Skip browse CLI
  -h, --help     Show this help
EOF
}

log()  { printf '\n==> %s\n' "$*"; }
ok()   { printf 'OK   %s\n' "$*"; }
warn() { printf 'WARN %s\n' "$*" >&2; }
die()  { printf 'FAIL %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --venv)        [ $# -ge 2 ] || die "--venv needs a path"; VENV="$2"; shift 2 ;;
    --no-crawl4ai) DO_CRAWL4AI=0; shift ;;
    --no-browse)   DO_BROWSE=0; shift ;;
    -h|--help)     usage; exit 0 ;;
    *)             warn "Unknown option: $1"; usage; exit 2 ;;
  esac
done

mkdir -p "$ROOT"
BEFORE="$ROOT/versions.before-upgrade.txt"
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if [ -x "$VENV/bin/python" ]; then
    "$VENV/bin/python" - <<'PY' 2>/dev/null || true
import importlib.metadata as m
print("crawl4ai=" + m.version("crawl4ai"))
PY
  fi
  if command -v browse >/dev/null 2>&1; then
    BROWSE_VER="$(browse --version 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    printf 'browse=%s\n' "${BROWSE_VER:-unknown}"
  fi
} > "$BEFORE"
log "Snapshot before upgrade"
cat "$BEFORE"

OLD_CRAWL4AI="$(awk -F= '/^crawl4ai=/{print $2}' "$BEFORE" | tail -1)"
OLD_BROWSE="$(awk -F= '/^browse=/{print $2}' "$BEFORE" | tail -1)"

if [ "$DO_CRAWL4AI" -eq 1 ]; then
  [ -x "$VENV/bin/python" ] || die "no virtualenv at $VENV"
  log "Upgrading Crawl4AI"
  "$VENV/bin/python" -m pip install -U crawl4ai || die "pip upgrade failed"
  NEW_CRAWL4AI="$("$VENV/bin/python" - <<'PY' 2>/dev/null || true
import importlib.metadata as m
print(m.version("crawl4ai"))
PY
)"
  if [ "$NEW_CRAWL4AI" != "$OLD_CRAWL4AI" ]; then
    "$VENV/bin/crawl4ai-setup" || warn "crawl4ai-setup reported errors"
  else
    ok "Crawl4AI unchanged ($NEW_CRAWL4AI); skipping browser re-download"
  fi
  "$VENV/bin/crawl4ai-doctor" || warn "crawl4ai-doctor reported errors"
fi

if [ "$DO_BROWSE" -eq 1 ]; then
  command -v npm >/dev/null 2>&1 || die "npm not found"
  log "Upgrading browse CLI"
  npm install -g browse@latest || die "npm upgrade failed"
  if [ -t 0 ]; then
    browse skills install || warn "browse skills install reported errors"
  else
    warn "Non-interactive: run 'browse skills install' manually to refresh the browse skill."
  fi
fi

log "Verifying"
if bash "$SKILL_DIR/scripts/verify.sh" --venv "$VENV"; then
  ok "upgrade verified"
else
  warn "verification failed. Roll back with:"
  if [ -n "$OLD_CRAWL4AI" ]; then
    warn "  $VENV/bin/pip install crawl4ai==$OLD_CRAWL4AI && $VENV/bin/crawl4ai-setup"
  fi
  if [ -n "$OLD_BROWSE" ]; then
    warn "  npm install -g browse@$OLD_BROWSE"
  fi
  exit 1
fi

log "Snapshot after upgrade"
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  "$VENV/bin/python" - <<'PY' 2>/dev/null || true
import importlib.metadata as m
print("crawl4ai=" + m.version("crawl4ai"))
PY
  if command -v browse >/dev/null 2>&1; then
    BROWSE_VER="$(browse --version 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    printf 'browse=%s\n' "${BROWSE_VER:-unknown}"
  fi
} | tee "$ROOT/versions.txt"

ok "Upgrade complete. Previous versions are in $BEFORE"
