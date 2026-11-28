#!/usr/bin/env bash
# ============================================================
# The Code Mill — local deploy script
#
# Pushes the project to a Njalla VPS and runs the remote installer.
#
# Usage:
#   ./deploy/deploy.sh                                  # uses deploy/.env or defaults
#   ./deploy/deploy.sh root@1.2.3.4                     # explicit target
#   ./deploy/deploy.sh root@1.2.3.4 --reinstall-env     # wipes server .env too
#
# Reads DEPLOY_USER + DEPLOY_HOST from .env (or deploy/.env) if not given.
# The remote install.sh is idempotent — safe to re-run on every change.
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PKG_DIR=/tmp/codemill-pkg

# --- resolve target ---------------------------------------------------------
TARGET="${1:-}"
REINSTALL_ENV="${2:-}"

if [[ -z "$TARGET" ]]; then
    # Try .env in the project root, then deploy/.env
    ENV_FILE="$PROJECT_DIR/.env"
    [[ -f "$ENV_FILE" ]] || ENV_FILE="$SCRIPT_DIR/.env"
    if [[ -f "$ENV_FILE" ]]; then
        USER_PART=$(grep -E '^DEPLOY_USER=' "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '[:space:]"' || true)
        HOST_PART=$(grep -E '^DEPLOY_HOST=' "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '[:space:]"' || true)
        if [[ -n "$USER_PART" && -n "$HOST_PART" ]]; then
            TARGET="${USER_PART}@${HOST_PART}"
        fi
    fi
fi

if [[ -z "$TARGET" ]]; then
    cat >&2 <<EOF
Usage: $0 [user@host]
  Set DEPLOY_USER and DEPLOY_HOST in deploy/.env, or pass target as arg.
EOF
    exit 1
fi

echo "=== Code Mill deploy ==="
echo "  project: $PROJECT_DIR"
echo "  target : $TARGET"
echo "  remote : $PKG_DIR/"

# --- sanity: never push the local venv / db / caches ------------------------
EXCLUDES=(
    --exclude='.venv/'
    --exclude='db.sqlite3'
    --exclude='__pycache__/'
    --exclude='*.pyc'
    --exclude='static_collected/'
    --exclude='.git/'
    --exclude='.env'
)

# --- 0. ensure rsync is installed on the VPS (chicken-and-egg) --------------
echo "=== Ensuring rsync on $TARGET ==="
ssh "$TARGET" 'which rsync >/dev/null 2>&1 || sudo apt-get install -y -qq rsync' || {
    echo "ERROR: could not install rsync on $TARGET. Is sudo passwordless?" >&2
    exit 1
}

# --- 1. sync project tree to /tmp/codemill-pkg on the server -----------------
echo "=== rsync to $TARGET:$PKG_DIR ==="
ssh "$TARGET" "rm -rf $PKG_DIR && mkdir -p $PKG_DIR"
rsync -a --delete "${EXCLUDES[@]}" "$PROJECT_DIR/" "$TARGET:$PKG_DIR/"

# optional: also push the .env so it lands fresh (only when --reinstall-env)
if [[ "$REINSTALL_ENV" == "--reinstall-env" ]]; then
    if [[ -f "$PROJECT_DIR/.env" ]]; then
        echo "  pushing .env (will overwrite server .env)"
        rsync -a "$PROJECT_DIR/.env" "$TARGET:$PKG_DIR/deploy/.env.example"
    else
        echo "  WARNING: --reinstall-env given but no local .env to push" >&2
    fi
fi

# --- 2. run the remote installer --------------------------------------------
echo "=== Running remote install.sh ==="
ssh "$TARGET" "sudo bash $PKG_DIR/deploy/install.sh"

echo ""
echo "=== Deploy complete ==="
echo "Visit https://thecodemill.dev once DNS is pointing here."
