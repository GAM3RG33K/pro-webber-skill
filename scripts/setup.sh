#!/usr/bin/env bash
# Pro Webber setup: Crawl4AI + Browse.sh (browse CLI)
# Usage: bash scripts/setup.sh [--venv PATH] [--no-crawl4ai] [--no-browse] [-y]
set -euo pipefail

ROOT="${PRO_WEBBER_HOME:-$HOME/.pro-webber}"
VENV="${PRO_WEBBER_VENV:-$ROOT/venv}"
DO_CRAWL4AI=1
DO_BROWSE=1
SKIP_BROWSER=0
ASSUME_YES=0
FAILED=0

export CRAWL4AI_NO_CLOUD_NOTICE=1

usage() {
  cat <<'EOF'
Pro Webber setup

  bash scripts/setup.sh [options]

Options:
  --venv PATH      Virtualenv location (default: ~/.pro-webber/venv)
  --no-crawl4ai    Skip the Crawl4AI install
  --no-browse      Skip the browse CLI install
  --skip-browser   Skip the Chromium download (already installed)
  -y, --yes        Do not ask for confirmation
  -h, --help       Show this help

Environment:
  PRO_WEBBER_HOME  Base directory (default: ~/.pro-webber)
  PRO_WEBBER_VENV  Virtualenv location (overrides --venv)
EOF
}

log()  { printf '\n==> %s\n' "$*"; }
ok()   { printf 'OK   %s\n' "$*"; }
warn() { printf 'WARN %s\n' "$*" >&2; }
die()  { printf 'FAIL %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --venv)       [ $# -ge 2 ] || die "--venv needs a path"; VENV="$2"; shift 2 ;;
    --no-crawl4ai) DO_CRAWL4AI=0; shift ;;
    --no-browse)  DO_BROWSE=0; shift ;;
    --skip-browser) SKIP_BROWSER=1; shift ;;
    -y|--yes)     ASSUME_YES=1; shift ;;
    -h|--help)    usage; exit 0 ;;
    *)            warn "Unknown option: $1"; usage; exit 2 ;;
  esac
done

if [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ]; then
  printf 'Install into %s and %s? [Y/n] ' "$VENV" "global npm"
  read -r reply
  case "$reply" in [nN]*) die "Cancelled by user" ;; esac
fi

log "Preflight: Python 3.10+"
PY=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 \
     && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || die "Python 3.10+ not found. Install it from https://www.python.org/downloads/ and rerun."
ok "$($PY --version 2>&1) at $(command -v "$PY")"

if [ "$DO_CRAWL4AI" -eq 1 ]; then
  log "Creating virtualenv: $VENV"
  mkdir -p "$(dirname "$VENV")"
  if [ ! -x "$VENV/bin/python" ]; then
    "$PY" -m venv "$VENV" || die "venv creation failed. On Debian/Ubuntu install python3-venv."
  fi
  ok "virtualenv ready"

  log "Installing Crawl4AI"
  "$VENV/bin/python" -m pip install --upgrade pip wheel >/dev/null
  "$VENV/bin/python" -m pip install -U crawl4ai || die "pip install crawl4ai failed"

  log "Installing Playwright Chromium (crawl4ai-setup)"
  if [ "$SKIP_BROWSER" -eq 1 ]; then
    ok "browser setup skipped by request"
  elif ! "$VENV/bin/crawl4ai-setup"; then
    warn "crawl4ai-setup failed. Retry manually:"
    warn "  $VENV/bin/python -m playwright install --with-deps chromium"
    FAILED=1
  fi

  log "Running crawl4ai-doctor"
  if ! "$VENV/bin/crawl4ai-doctor"; then
    warn "crawl4ai-doctor reported problems. See references/troubleshooting.md"
    FAILED=1
  fi
fi

if [ "$DO_BROWSE" -eq 1 ]; then
  log "Preflight: Node.js 16+"
  if ! command -v node >/dev/null 2>&1; then
    warn "Node.js not found. Install Node 20 LTS from https://nodejs.org and rerun with --no-crawl4ai."
    FAILED=1
  else
    NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
    if [ "$NODE_MAJOR" -lt 16 ]; then
      warn "Node $NODE_MAJOR is too old; need 16+. Install Node 20 LTS."
      FAILED=1
    else
      ok "Node $(node --version)"
      log "Installing browse CLI (global)"
      if ! npm install -g browse; then
        warn "npm install -g browse failed."
        warn "If this is EACCES, set a user prefix:"
        warn "  npm config set prefix \"\$HOME/.npm-global\""
        warn "  export PATH=\"\$HOME/.npm-global/bin:\$PATH\""
        FAILED=1
      fi

      log "Installing the browse agent skill"
      if [ -t 0 ]; then
        browse skills install || warn "browse skills install failed; rerun it manually."
      else
        warn "Non-interactive shell: run 'browse skills install' manually,"
        warn "or: npx skills add browserbase/skills --skill browser -g"
      fi
    fi
  fi
fi

log "Recording versions"
mkdir -p "$ROOT"
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if [ "$DO_CRAWL4AI" -eq 1 ] && [ -x "$VENV/bin/python" ]; then
    "$VENV/bin/python" - <<'PY' 2>/dev/null || true
import importlib.metadata as m
print("crawl4ai=" + m.version("crawl4ai"))
PY
  fi
  if command -v browse >/dev/null 2>&1; then
    BROWSE_VER="$(browse --version 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    printf 'browse=%s\n' "${BROWSE_VER:-unknown}"
  fi
  printf 'node=%s\n' "$(node --version 2>/dev/null || echo missing)"
} > "$ROOT/versions.txt"
ok "versions written to $ROOT/versions.txt"

log "Next"
printf '  bash scripts/verify.sh\n'
printf '  %s/bin/python scripts/crawl.py https://example.com --out /tmp/pro-webber-smoke\n' "$VENV"

if [ "$FAILED" -ne 0 ]; then
  die "Setup finished with errors. Fix the warnings above, then rerun."
fi
ok "Setup complete"
