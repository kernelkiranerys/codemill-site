#!/usr/bin/env bash
# ============================================================
# run_off_import.sh — Run the Open Food Facts import on the VPS.
#
# Streams the ~0.9 GB OFF CSV dump into off.sqlite3 on the VPS.
# Safe to re-run; each run atomically replaces the data.
#
# Usage:
#   ./run_off_import.sh root@YOUR.VPS.IP
#
# Or set DEPLOY_USER/DEPLOY_HOST in .env and run with no args:
#   ./run_off_import.sh
# ============================================================
set -euo pipefail

# Resolve target host (mirrors deploy.sh convention)
if [[ $# -ge 1 ]]; then
    TARGET="$1"
else
    SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
    if [[ -f "$SCRIPT_DIR/.env" ]]; then
        set -a; . "$SCRIPT_DIR/.env"; set +a
    fi
    if [[ -z "${DEPLOY_USER:-}" || -z "${DEPLOY_HOST:-}" ]]; then
        echo "ERROR: pass target as arg (root@1.2.3.4) or set DEPLOY_USER/DEPLOY_HOST in .env" >&2
        exit 1
    fi
    TARGET="${DEPLOY_USER}@${DEPLOY_HOST}"
fi

APP_DIR=/opt/codemill
VENV=$APP_DIR/.venv
PYTHON=$VENV/bin/python
MANAGE="$PYTHON $APP_DIR/manage.py"

echo "=== Running OFF import on $TARGET ==="
echo "  This downloads ~0.9 GB if not cached, then streams ~3M rows into off.sqlite3."
echo "  Expect 10-30 minutes. Progress is printed to the VPS stdout."
echo ""

ssh "$TARGET" "sudo -u codemill $MANAGE import_off --vacuum"

echo ""
echo "=== Done. Verify with: ==="
echo "  curl -s 'https://thecodemill.dev/api/off/search/?q=oats&limit=5' | jq"
