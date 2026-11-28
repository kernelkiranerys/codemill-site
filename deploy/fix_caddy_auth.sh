#!/usr/bin/env bash
# One-shot fix for the malformed Caddyfile on the VPS (2026-08-22).
# Inserts newlines into the basic_auth block and reloads Caddy.
#
# Run from your local machine:
#   bash fix_caddy_auth.sh

set -euo pipefail
TARGET="${1:-user@YOUR.VPS.IP}"

ssh "$TARGET" 'sudo sed -i "s|basic_auth {    \([^ ]*\) \([^}]*\)}|basic_auth {\n        \1 \2\n    }|" /etc/caddy/sites/codemill.caddy && sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl start caddy && sleep 1 && curl -sI "https://thecodemill.dev/api/off/search/?q=oats" | head -1'
