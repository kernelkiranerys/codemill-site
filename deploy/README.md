# The Code Mill — deployment

Fully automated, idempotent. Push from your machine; the script SSHes in,
syncs the project, and runs the installer on the VPS.

## Scripts

| Script | Where it runs | What it does |
|---|---|---|
| `deploy/deploy.sh` | **local** | rsync project to VPS, SSH in, run install.sh |
| `deploy/install.sh` | **VPS** (as root) | Install everything, configure services |
| `deploy/backup.sh` | **local** | Pull a DB dump from the VPS |

## One-time setup

1. **Provision a Debian VPS.** Note the IP.
2. **Point DNS** at that IP (A records for the apex + www).
3. **SSH key access** to root on the VPS.

## First deploy

```bash
cd ~/Scripts/site_software
./deploy/deploy.sh root@YOUR.VPS.IP
```

The installer:
- installs Python, gunicorn, Caddy, ufw, fail2ban
- creates 2 GB swap, enables firewall (22/80/443 only), auto security updates
- creates a `codemill` system user + `/opt/codemill/` app dir
- copies `.env.example` → `.env` **on first install only** (preserved across deploys)
- auto-generates a strong `DJANGO_SECRET_KEY`
- builds venv, runs migrations + collectstatic
- writes systemd unit (gunicorn on 127.0.0.1:8765)
- writes Caddy site (auto-HTTPS, admin protected by IP allowlist + basic auth)
- prints DNS records to add

After the first deploy, **edit `/opt/codemill/.env`** on the VPS:
```bash
ssh root@YOUR.VPS.IP
nano /opt/codemill/.env
```
Set at least:
- `ADMIN_ALLOWED_IPS` — your home IP (find at https://ifconfig.me)
- `ADMIN_BASIC_AUTH_PASS` — a strong password for the admin panel
- `CODEMILL_GITHUB_URL`, `CODEMILL_BMC_URL`, `CODEMILL_BTC_ADDRESS`
- `CODEMILL_SIGNAL_USERNAME` + `CODEMILL_SIGNAL_URL` — your real Signal contact info
  (Signal app → Settings → Privacy → Phone Number → Username → QR code → Link)

Then re-run the installer to apply the new env values:
```bash
bash /tmp/codemill-pkg/deploy/install.sh
```

## DNS records (add at your registrar)

```
A     thecodemill.dev.        -> YOUR.VPS.IP
A     www.thecodemill.dev.    -> YOUR.VPS.IP
```

That's it. No mail records needed — the contact page uses Signal, not email.

## Subsequent deploys

```bash
./deploy/deploy.sh root@YOUR.VPS.IP
```
Same command. `.env` and DB on the server are preserved.

## Backups (run from your local machine)

```bash
./deploy/backup.sh root@YOUR.VPS.IP
```
Downloads a SQLite dump to `backups/codemill-YYYYMMDD-HHMMSS.db`.
Prunes backups older than 30 days.

Cron example (nightly at 3am):
```
0 3 * * * ./deploy/backup.sh root@YOUR.VPS.IP
```

## Security posture

| Layer | Protection |
|---|---|
| Network | ufw firewall (22/80/443 only), fail2ban for SSH |
| OS | unattended-upgrades (auto security patches), 2 GB swap |
| TLS | Caddy auto-HTTPS via Let's Encrypt, auto-renewed |
| Django | `DEBUG=False`, HSTS, secure cookies, SSL redirect, CSRF scoping |
| Admin | Non-obvious URL, IP allowlist + basic auth (Caddy-level) |
| Contact | Signal QR code + handle — no form, no spam, no email infrastructure |
| App | Runs as unprivileged `codemill` user, not root |
| Secrets | `.env` chmod 600, gitignored, auto-generated secret key |

## Contact page

The contact page is **not a form**. It displays your Signal username and a QR
code that visitors scan with their phone camera to start a Signal chat.

To get your Signal URL:
1. Open Signal on your phone.
2. Settings → Privacy → Phone Number → Username.
3. Generate a username if you don't have one.
4. Open the QR code view → "Link" → copy the `https://signal.me/#...` URL.
5. Put that URL in `CODEMILL_SIGNAL_URL` and the username in `CODEMILL_SIGNAL_USERNAME`.

The QR code is generated at request time from `SIGNAL_URL` via the `qrcode`
Python library, so updating `.env` updates the QR code on the next page load.

## Local development

```bash
cd ~/Scripts/site_software
.venv/bin/python manage.py runserver 127.0.0.1:8001
```
Open http://127.0.0.1:8001/

## Layout on the VPS

```
/opt/codemill/                  app directory (synced on each deploy)
/opt/codemill/.venv/            virtualenv (rebuilt on each deploy)
/opt/codemill/.env              env file (PRESERVED across deploys)
/opt/codemill/db.sqlite3        site database (PRESERVED)
/opt/codemill/off.sqlite3       Open Food Facts mirror DB (PRESERVED)
/opt/codemill/datasets/         cached OFF CSV dumps (PRESERVED)
/opt/codemill/cache/            file-based cache (sessions, admin)
/opt/codemill/static_collected/  collected static files
/etc/systemd/system/codemill.service
/etc/caddy/sites/codemill.caddy
/var/log/caddy/codemill.log
```

## Operational commands (on the VPS)

```bash
systemctl status codemill          # app status
journalctl -u codemill -f          # app logs (live)
systemctl status caddy             # proxy status
journalctl -u caddy -f             # proxy logs (live)
tail -f /var/log/caddy/codemill.log
sudo -u codemill /opt/codemill/.venv/bin/python /opt/codemill/manage.py createsuperuser
```

## Open Food Facts mirror

The `off` app hosts a read-only mirror of the Open Food Facts CSV dump in a
separate `off.sqlite3` DB. Search and barcode-lookup endpoints are exposed
under `https://thecodemill.dev/api/off/`.

### Endpoints

| Method | URL | Returns |
|---|---|---|
| GET | `/api/off/search/?q=oats&limit=20` | Up to `limit` (max 50) products matching the query (OFF products via FTS5 + generic foods via ILIKE). |
| GET | `/api/off/product/<barcode>/` | Full record for a single OFF product by barcode. |

Field documentation: see `off/views.py` module docstring.

### Populating / refreshing the OFF database

Run from the VPS (as the codemill user or root):

```bash
sudo -u codemill /opt/codemill/.venv/bin/python /opt/codemill/manage.py import_off
```

This will:
1. Download `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` (~0.9 GB) if not already cached in `/opt/codemill/datasets/`.
2. Stream-parse the TSV, skipping rows that lack a name, barcode, or any nutrition data.
3. Atomic-replace the contents of `off_product` within a single transaction.
4. Drop the FTS5 triggers for the bulk load, then rebuild the index in one pass and restore the triggers.

Flags:
- `--csv path/to/dump.csv.gz` — use a local file instead of downloading.
- `--skip-download` — reuse the previously-downloaded dump at `datasets/openfoodfacts.csv.gz`.
- `--vacuum` — VACUUM the DB after import (slower, compacts the file).
- `--limit N` — stop after N rows (testing only).

Re-run the command any time you want to refresh the data. The OFF dump is
generated nightly on their side, so refreshing weekly or monthly is generally
enough.

### Generic foods (operator-curated)

Generic foods live in the main `db.sqlite3` and are editable via Django admin
at `https://thecodemill.dev/<ADMIN_URL>/off/genericfood/`. They appear in
search results alongside OFF products (with `"type": "generic"`).
