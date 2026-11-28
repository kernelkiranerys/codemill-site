#!/usr/bin/env bash
# One-shot fix for the malformed Caddyfile on the VPS (2026-08-22).
# Rewrites /etc/caddy/sites/codemill.caddy with proper newlines in the
# basic_auth block, then validates and starts Caddy.
#
# Run from your local machine:
#   bash deploy/fix_caddy_auth_v2.sh [user@host]

set -euo pipefail
TARGET="${1:-user@YOUR.VPS.IP}"

ssh "$TARGET" 'bash -s' <<'REMOTE'
set -euo pipefail

# Extract the bcrypt hash and admin user from the existing (malformed) Caddyfile
# so we can rewrite the block with proper newlines.
SITE=/etc/caddy/sites/codemill.caddy
LINE=$(grep -m1 'basic_auth' "$SITE" || true)
if [ -z "$LINE" ]; then
    echo "No basic_auth line found in $SITE — already fixed?"
else
    # Line looks like:  basic_auth {    jcb $2a$14$.../e}
    # Strip the wrapper to get "jcb $hash"
    STRIPPED=$(echo "$LINE" | sed -E 's/.*basic_auth[[:space:]]*\{[[:space:]]*//; s/\}[[:space:]]*$//')
    ADMIN_USER=$(echo "$STRIPPED" | awk '{print $1}')
    ADMIN_HASH=$(echo "$STRIPPED" | awk '{print $2}')
    echo "Found admin user: $ADMIN_USER"
    echo "Found hash: $ADMIN_HASH"

    # Replace the malformed one-liner with a properly-formatted 3-line block.
    python3 - "$SITE" "$ADMIN_USER" "$ADMIN_HASH" <<'PY'
import re, sys
site, user, h = sys.argv[1], sys.argv[2], sys.argv[3]
src = open(site).read()
# Match the entire malformed line:  basic_auth {    user hash}
pat = re.compile(r'basic_auth\s*\{\s+\S+\s+\S+\s*\}')
replacement = f'basic_auth {{\n        {user} {h}\n    }}'
new = pat.sub(replacement, src)
open(site, 'w').write(new)
print(f'Wrote fixed block to {site}')
PY
fi

echo '--- validating ---'
caddy validate --config /etc/caddy/Caddyfile

echo '--- starting caddy ---'
systemctl start caddy
sleep 1
systemctl is-active caddy

echo '--- smoke test ---'
curl -sI 'https://thecodemill.dev/api/off/search/?q=oats' | head -1
REMOTE
