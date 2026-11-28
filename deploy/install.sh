#!/usr/bin/env bash
# ============================================================
# The Code Mill — remote installer
# Idempotent: safe to re-run on every deploy.
#
# Result on the VPS:
#   /opt/codemill/               app directory (synced each deploy)
#   /opt/codemill/.venv/         python venv (rebuilt each deploy)
#   /opt/codemill/.env           env file (PRESERVED across deploys)
#   /opt/codemill/db.sqlite3     site database (PRESERVED)
#   /opt/codemill/off.sqlite3    Open Food Facts mirror DB (PRESERVED)
#   /opt/codemill/datasets/      cached OFF CSV dumps (PRESERVED)
#   /opt/codemill/cache/         file-based cache for rate limiting
#   /etc/systemd/system/codemill.service
#   /etc/caddy/sites/codemill.caddy     (admin IP-allowlisted + basic auth)
#   postfi/opendkim             (not installed; mail is via Signal)
#   ufw + fail2ban + unattended-upgrades + 2 GB swap
# ============================================================

set -euo pipefail

APP_DIR=/opt/codemill
VENV=$APP_DIR/.venv
PKG_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SERVICE_USER=codemill
DOMAIN="${CODEMILL_DOMAIN:-thecodemill.dev}"

if [[ $EUID -ne 0 ]]; then
    echo "Run as root (or with sudo)." >&2
    exit 1
fi

echo "=== Code Mill installer ==="
echo "  pkg dir : $PKG_DIR"
echo "  app dir : $APP_DIR"
echo "  domain  : $DOMAIN"

# ----------------------------------------------------------------
# 1. System packages (app + mail + hardening)
# ----------------------------------------------------------------
echo "=== Installing system packages ==="
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
apt-get -qq install -y --no-install-recommends \
    python3 python3-venv python3-dev python3-pip \
    gunicorn \
    caddy \
    ca-certificates curl rsync \
    ufw fail2ban unattended-upgrades \
    sqlite3

# ----------------------------------------------------------------
# 2. VPS hardening: swap, firewall, fail2ban, auto-updates
# ----------------------------------------------------------------
echo "=== Hardening VPS ==="

# 2 GB swap (1.5 GB RAM is tight for Django + postfix + caddy)
if [[ ! -f /swapfile ]]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
    echo "  created 2 GB swap"
else
    echo "  swap already present"
fi

# Firewall: allow SSH, HTTP, HTTPS only
if ! ufw status | grep -q 'Status: active'; then
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow 22/tcp
    ufw allow 80/tcp
    ufw allow 443/tcp
    ufw --force enable
    echo "  ufw enabled (22, 80, 443)"
else
    echo "  ufw already active"
fi

# fail2ban (SSH brute-force protection — default config is fine)
systemctl enable fail2ban >/dev/null 2>&1 || true
systemctl restart fail2ban || true
echo "  fail2ban started"

# Automatic security updates
dpkg-reconfigure -f noninteractive unattended-upgrades >/dev/null 2>&1 || true
echo "  unattended-upgrades enabled"

# ----------------------------------------------------------------
# 3. Service user + app directory
# ----------------------------------------------------------------
echo "=== Ensuring service user '$SERVICE_USER' ==="
if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
    useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
fi

echo "=== Setting up $APP_DIR ==="
mkdir -p "$APP_DIR" "$APP_DIR/static_collected" "$APP_DIR/cache"

# .env: create from example on first install only
if [[ ! -f "$APP_DIR/.env" ]]; then
    if [[ -f "$PKG_DIR/deploy/.env.example" ]]; then
        cp "$PKG_DIR/deploy/.env.example" "$APP_DIR/.env"
        echo "  created $APP_DIR/.env from .env.example"
        echo "  >>> EDIT $APP_DIR/.env before going live"
    else
        echo "ERROR: $PKG_DIR/deploy/.env.example not found" >&2
        exit 1
    fi
else
    echo "  existing $APP_DIR/.env preserved"
fi

# Auto-generate a strong SECRET_KEY if the .env still has the placeholder
if grep -q '^DJANGO_SECRET_KEY=replace-me-with-a-long-random-string$' "$APP_DIR/.env"; then
    NEW_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')"
    sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$NEW_KEY|" "$APP_DIR/.env"
    echo "  generated a fresh DJANGO_SECRET_KEY"
fi

# ----------------------------------------------------------------
# 4. Sync application code
# ----------------------------------------------------------------
echo "=== Syncing application code ==="
rsync -a --delete \
    --exclude='.venv/' \
    --exclude='.env' \
    --exclude='static_collected/' \
    --exclude='cache/' \
    --exclude='datasets/' \
    --exclude='db.sqlite3' \
    --exclude='off.sqlite3' \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    --exclude='.git/' \
    "$PKG_DIR/" "$APP_DIR/"

chown -R "$SERVICE_USER":"$SERVICE_USER" "$APP_DIR"
chmod 600 "$APP_DIR/.env"

# ----------------------------------------------------------------
# 5. Python virtualenv + dependencies
# ----------------------------------------------------------------
echo "=== Building virtualenv ==="
if [[ ! -d "$VENV" ]]; then
    python3 -m venv "$VENV"
fi

# Use local wheels if available (VPS has slow PyPI connectivity),
# otherwise fall back to PyPI.
if [[ -d "$PKG_DIR/wheels" && -n "$(ls -A $PKG_DIR/wheels 2>/dev/null)" ]]; then
    echo "  installing from local wheels"
    "$VENV/bin/pip" install --quiet --no-index --find-links="$PKG_DIR/wheels" \
        Django gunicorn qrcode 2>&1 || {
        echo "  local wheels incomplete, falling back to PyPI" >&2
        "$VENV/bin/pip" install --quiet --upgrade pip
        "$VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
    }
else
    "$VENV/bin/pip" install --quiet --upgrade pip
    "$VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
fi
"$VENV/bin/pip" install --quiet --upgrade pip

# Use local wheels if available (VPS has slow PyPI connectivity),
# otherwise fall back to PyPI.
if [[ -d "$PKG_DIR/wheels" && -n "$(ls -A $PKG_DIR/wheels 2>/dev/null)" ]]; then
    echo "  installing from local wheels"
    "$VENV/bin/pip" install --quiet --no-index --find-links="$PKG_DIR/wheels" \
        Django gunicorn qrcode 2>&1 || {
        echo "  local wheels incomplete, falling back to PyPI" >&2
        "$VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
    }
else
    "$VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
fi

# ----------------------------------------------------------------
# 6. Django housekeeping
# ----------------------------------------------------------------
echo "=== Django setup ==="
set -a
. "$APP_DIR/.env"
set +a
export DJANGO_SETTINGS_MODULE=codemill.settings

"$VENV/bin/python" "$APP_DIR/manage.py" migrate --no-input
"$VENV/bin/python" "$APP_DIR/manage.py" migrate --no-input --database=off
"$VENV/bin/python" "$APP_DIR/manage.py" collectstatic --noinput --clear

# Migrations can create new DB files (e.g. off.sqlite3) owned by root
# since this script runs as root. Re-chown so the codemill service user
# can read/write them at runtime.
chown -R "$SERVICE_USER":"$SERVICE_USER" "$APP_DIR"

# ----------------------------------------------------------------
# 7. systemd unit
# ----------------------------------------------------------------
echo "=== Writing systemd unit ==="
cat > /etc/systemd/system/codemill.service <<EOF
[Unit]
Description=The Code Mill (Django + gunicorn)
After=network.target

[Service]
Type=notify
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
Environment=DJANGO_SETTINGS_MODULE=codemill.settings
ExecStart=$VENV/bin/gunicorn \\
    --bind 127.0.0.1:8765 \\
    --workers 2 \\
    --timeout 30 \\
    --access-logfile - \\
    --error-logfile - \\
    codemill.wsgi:application
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable codemill >/dev/null 2>&1 || true

# ----------------------------------------------------------------
# 8. Caddy site (auto-HTTPS + admin protection)
# ----------------------------------------------------------------
echo "=== Writing Caddy site ==="
mkdir -p /etc/caddy/sites /var/log/caddy

# Read admin protection settings from env (loaded above via .env)
ADMIN_URL="${DJANGO_ADMIN_URL:-staff-control}"
ADMIN_IPS="${ADMIN_ALLOWED_IPS:-}"
ADMIN_AUTH_USER="${ADMIN_BASIC_AUTH_USER:-admin}"
ADMIN_AUTH_PASS="${ADMIN_BASIC_AUTH_PASS:-}"

# Build the admin protection block if basic auth password is set.
# Uses real newlines (via $'...') — Caddy's parser rejects `basicauth { user hash }` on one line.
# Note: the Caddyfile directive is `basicauth` (no underscore) — `basic_auth` is the JSON module name.
AUTH_BLOCK=""
if [[ -n "$ADMIN_AUTH_PASS" ]]; then
    HASH=$(caddy hash-password --plaintext "$ADMIN_AUTH_PASS")
    AUTH_BLOCK=$'basicauth {\n        '"$ADMIN_AUTH_USER $HASH"$'\n    }'
    echo "  admin basic auth enabled for user '$ADMIN_AUTH_USER'"
fi

# Build the IP allowlist matcher if IPs are set
IP_MATCHER=""
if [[ -n "$ADMIN_IPS" ]]; then
    # Convert comma-separated to space-separated for Caddy client_ip
    IPS_SPACED=$(echo "$ADMIN_IPS" | tr ',' ' ')
    IP_MATCHER="@admin_ip remote_ip $IPS_SPACED"
    echo "  admin IP allowlist: $IPS_SPACED"
fi

# Generate the Caddy site file
cat > /etc/caddy/sites/codemill.caddy <<EOF
# Managed by codemill install.sh — regenerate on deploy.
$DOMAIN, www.$DOMAIN {
    encode zstd gzip

    # Admin panel: IP allowlist + basic auth (belt and braces)
    @admin path /$ADMIN_URL /$ADMIN_URL/*
    handle @admin {
$(if [[ -n "$IP_MATCHER" ]]; then
    echo "        $IP_MATCHER"
    echo "        handle @admin_ip {"
    if [[ -n "$AUTH_BLOCK" ]]; then
        echo "            $AUTH_BLOCK"
    fi
    echo "            reverse_proxy 127.0.0.1:8765"
    echo "        }"
    echo "        respond 403"
else
    if [[ -n "$AUTH_BLOCK" ]]; then
        echo "        $AUTH_BLOCK"
    fi
    echo "        reverse_proxy 127.0.0.1:8765"
fi
)
    }

    # Everything else
    handle {
        reverse_proxy 127.0.0.1:8765
    }

    handle /static/* {
        root * $APP_DIR
        file_server
    }

    log {
        output file /var/log/caddy/codemill.log
    }
}
EOF

# Initialise main Caddyfile to import sites if not already
if [[ ! -f /etc/caddy/Caddyfile ]] || ! grep -q 'sites/\*.caddy' /etc/caddy/Caddyfile; then
    cat > /etc/caddy/Caddyfile <<EOF
# Managed Caddyfile — import individual site configs.
import sites/*.caddy
EOF
fi

chown -R caddy:caddy /var/log/caddy 2>/dev/null || true
systemctl enable caddy >/dev/null 2>&1 || true
systemctl reload caddy 2>/dev/null || systemctl restart caddy || true

# ----------------------------------------------------------------
# 10. Restart the app
# ----------------------------------------------------------------
echo "=== Restarting services ==="
systemctl restart codemill
sleep 2
systemctl --no-pager --full status codemill | head -15 || true

# ----------------------------------------------------------------
# Done — print next steps
# ----------------------------------------------------------------
VPS_IP=$(curl -s ifconfig.me 2>/dev/null || echo "<your-vps-ip>")

echo ""
echo "============================================================"
echo "  INSTALL COMPLETE"
echo "============================================================"
echo "  site : https://$DOMAIN"
echo "  app  : systemctl status codemill"
echo "  proxy: systemctl status caddy"
echo ""
echo "--- DNS RECORDS TO ADD (at your registrar) ---"
echo ""
echo "  A     $DOMAIN.           -> $VPS_IP"
echo "  A     www.$DOMAIN.       -> $VPS_IP"
echo ""
echo "  (No mail records needed. Contact is via Signal, not email.)"
echo ""
echo "--- NEXT STEPS ---"
echo "  1. Edit $APP_DIR/.env:"
echo "     - CODEMILL_GITHUB_URL, CODEMILL_BMC_URL, CODEMILL_BTC_ADDRESS"
echo "     - CODEMILL_SIGNAL_USERNAME + CODEMILL_SIGNAL_URL (your real Signal handle + link)"
echo "     - ADMIN_ALLOWED_IPS=your.home.ip (comma-separated)"
echo "     - ADMIN_BASIC_AUTH_USER=admin"
echo "     - ADMIN_BASIC_AUTH_PASS=a-strong-password"
echo "     - DJANGO_ADMIN_URL=choose-a-secret-path (no slashes)"
echo "  2. systemctl restart codemill && bash $PKG_DIR/deploy/install.sh"
echo "  3. Add the DNS records above."
echo "  4. Visit https://$DOMAIN — Caddy auto-fetches the cert."
