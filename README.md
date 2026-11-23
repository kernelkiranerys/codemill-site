# The Code Mill — software portfolio site

A Django site for a small software studio: project portfolio, blog (FoodPal
build logs, GrapheneOS privacy pieces, age-verification Linux distros, etc.),
a self-hosted [Open Food Facts](https://world.openfoodfacts.org/) mirror +
authenticated JSON API consumed by the FoodPal Android app, and a Signal
contact page that renders a real-time Signal QR code so visitors can reach
out without exposing an email address.

## Features

### Site
- Portfolio / about / contact pages + a Markdown-in-code blog.
- Blog index + per-post pages (FoodPal build logs, age-verification Linux
  distros, GrapheneOS airport duress-wipe, Revolut vs GrapheneOS, Play
  Integrity age signals).
- A Signal contact page with a live QR code ( visitors scan, they're
  messaging you on Signal — no email harvested, no third-party widget).
- Signal-messenger QR code is rendered via a reusable Django template tag
  (`signal_qr.py`) — the same tag is reused across all sibling portfolio
  Django sites.

### Open Food Facts mirror (`off/` app)
- Read-only mirror of Open Food Facts product + search data.
- Authenticated JSON API: `/api/off/search/?q=...` and
  `/api/off/product/<barcode>/` (gated by an `X-Api-Key` header; rate-limited
  via HMAC). Consumed by the FoodPal Android app as its barcode lookup.
- Full-text search via a custom FTS5 migration.
- A `db_router` keeps the OFF metadata in a separate SQLite file so it can
  be re-imported from upstream without touching the Django app DB.
- `import_off` management command pulls the upstream dataset.

### Engineering
- Deploy scripts (idempotent VPS installer + rsync deploy + DB backup) —
  Caddy + gunicorn + ufw + fail2ban + 2 GB swap.
- 28-test HTTP/OWASP security audit suite
  (`deploy/security_audit_http.sh`) — runs against the live site and
  reports per-test PASS/FAIL/INFO + summary.
- `.env.example` documents every tunable; production secrets are read
  from env vars.

## Tech stack

- Django 5 + gunicorn behind Caddy (Let's Encrypt)
- SQLite for the app DB; separate SQLite for the OFF mirror
- FTS5 (SQLite full-text search) for product search
- ufw + fail2ban + per-path basic-auth backstops on the admin panel
- ntfy push notifications for new contact form submissions

## Layout

```
codemill/                 # Django project (settings, urls, wsgi, asgi)
website/                  # main app — views, blog_posts, models, templates
off/                      # Open Food Facts mirror app
deploy/                   # install.sh, deploy.sh, backup.sh, security_audit_*
templates/                # base + page templates
```

## Deploy

```
deploy/install.sh   # idempotent remote installer (systemd unit, Caddyfile, swap, etc.)
deploy/deploy.sh    # local rsync push to the VPS
deploy/backup.sh    # SSH DB dump pull with 30-day pruning
```

See `deploy/README.md` for the full deployment guide.

## License

MIT — see [LICENSE](LICENSE).
