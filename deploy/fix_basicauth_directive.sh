#!/usr/bin/env bash
# One-shot fix: rename basic_auth → basicauth in the Caddyfile on the VPS.
# Caddy v2.6.2 expects 'basicauth' (no underscore) as the Caddyfile directive.

ssh user@YOUR.VPS.IP 'sudo sed -i "s/basic_auth/basicauth/g" /etc/caddy/sites/codemill.caddy && sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl start caddy && sleep 1 && curl -sI "https://thecodemill.dev/api/off/search/?q=oats" | head -1'
