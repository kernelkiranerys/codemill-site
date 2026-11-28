#!/usr/bin/env bash
# Add OFF_API_KEY to the VPS .env, redeploy, and verify auth works.
set -euo pipefail

API_KEY="${OFF_API_KEY:?set OFF_API_KEY env var}"
TARGET="${DEPLOY_TARGET:?set DEPLOY_TARGET=user@YOUR.VPS.IP env var}"

echo "=== 1. Adding OFF_API_KEY to VPS .env ==="
ssh "$TARGET" "grep -q OFF_API_KEY /opt/codemill/.env || echo 'OFF_API_KEY=$API_KEY' | sudo tee -a /opt/codemill/.env"

echo "=== 2. Redeploying site_software ==="
cd ~/Scripts/site_software
./deploy/deploy.sh "$TARGET"

echo "=== 3. Testing unauthenticated request (expect 401) ==="
curl -s 'https://thecodemill.dev/api/off/search/?q=oats' | python3 -m json.tool

echo ""
echo "=== 4. Testing authenticated request (expect 200 + results) ==="
curl -s -H "X-Api-Key: $API_KEY" 'https://thecodemill.dev/api/off/search/?q=oats&limit=2' | python3 -m json.tool
