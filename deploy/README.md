# Server setup (RackNerd VPS)

Everything runs on one Debian/Ubuntu VPS behind Cloudflare: the static site and plugin zips (Caddy), the API (uvicorn, port 8081, localhost only) and the jobs (cron). Everything lives in `/opt/koplugins`, owned by the user `koplugins`.

## Before you start (owner)

- [ ] The server's address and a root login.
- [ ] koplugins.com on Cloudflare: `A` records for `koplugins.com` and `www` pointing to the VPS, **proxied** (orange cloud).
- [ ] Cloudflare → SSL/TLS → Origin Server → create an **Origin Certificate** for `koplugins.com, *.koplugins.com`; keep the certificate and key for step 5. Set SSL mode to **Full (strict)**.
- [ ] Google OAuth client (Google Cloud console → Credentials → OAuth client ID, type Web) with redirect URI `https://koplugins.com/api/v1/auth/callback/google`.
- [ ] GA4 Measurement ID; a GitHub token (classic, no scopes needed for public data); a healthchecks.io check for the daily backup (period 1 day, grace 2 hours). Crawl and update run by hand for now, so their checks (`HC_CRAWL`, `HC_RELEASES`, `HC_UPDATE`) can stay empty.
- [ ] For off-server backups: an rclone remote (for example Backblaze B2 or a second server); its name goes in `BACKUP_REMOTE`.

## Steps

1. **Install packages**

   ```sh
   apt update && apt install -y python3 python3-venv git sqlite3 caddy ufw rclone logrotate
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. **User and folders**

   ```sh
   useradd -r -m -d /opt/koplugins -s /bin/bash koplugins
   sudo -u koplugins mkdir -p /opt/koplugins/var /opt/koplugins/logs
   ```

3. **Code** (as `koplugins`): clone the public repo into `/opt/koplugins` with a deploy key that can push (the crawl commits `data/` weekly).

   ```sh
   cd /opt/koplugins && git clone git@github.com:koplugins/koplugins.git . && git config user.name koplugins-bot && git config user.email bot@koplugins.com
   uv venv .venv && uv pip install --python .venv/bin/python -e .
   ```

4. **Settings**: `cp .env.example .env && chmod 600 .env`, then fill in:
   - `REPO_DIR=/opt/koplugins`, `VAR_DIR=/opt/koplugins/var`
   - `SECRET_KEY` and `IP_SALT`: each `python3 -c 'import secrets; print(secrets.token_hex(32))'`
   - `GITHUB_TOKEN`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GA_MEASUREMENT_ID`
   - `INDEXNOW_KEY`: `python3 -c 'import secrets; print(secrets.token_hex(16))'`
   - `HC_CRAWL`, `HC_RELEASES`, `HC_UPDATE`, `HC_BACKUP`, `BACKUP_REMOTE`

5. **HTTPS and web server** (as root): save the Cloudflare origin certificate and key as `/etc/caddy/cf-origin.pem` and `/etc/caddy/cf-origin.key` (`chmod 600`, owner `caddy`), then

   ```sh
   cp deploy/Caddyfile /etc/caddy/Caddyfile
   caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
   ```

6. **API service**

   ```sh
   cp deploy/koplugins-api.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now koplugins-api
   ```

7. **Firewall** (SSH from anywhere, web only from Cloudflare): `sh deploy/firewall.sh`

8. **Backup job and log rotation** (only the backup is scheduled; crawling and rebuilding are manual for now)

   ```sh
   crontab -u koplugins deploy/crontab.txt
   cp deploy/logrotate.conf /etc/logrotate.d/koplugins
   ```

9. **First run** (as `koplugins`, in `/opt/koplugins`):

   ```sh
   set -a && . ./.env && set +a
   .venv/bin/python -m kop crawl      # about 5 minutes; writes and pushes data/catalog.json
   .venv/bin/python -m kop releases   # packages the featured plugins
   .venv/bin/python -m kop update     # builds, checks and switches the site live
   ```

10. **Smoke tests** (from anywhere):

    ```sh
    curl -sI https://koplugins.com/ | head -1                                        # HTTP/2 200
    curl -sI https://koplugins.com/download/omer-faruq/appstore/latest | grep -iE '^HTTP|cf-mitigated'
                                                                                     # 403, cf-mitigated: challenge (the Cloudflare rule in step 11)
    # on the server, straight to the API (skips Cloudflare); GET only, and a "bot" user agent so it isn't counted:
    curl -s -o /dev/null -D - -A smoke-test-bot http://127.0.0.1:8081/download/omer-faruq/appstore/latest | grep -iE '^HTTP|cache-control|location'
                                                                                     # 302, cache-control: no-store, location: /files/...
    curl -s https://koplugins.com/api/v1/me                                           # {"signed_in":false,...}
    curl -s https://koplugins.com/api/v1/catalog.json | head -c 200
    ```

11. **Cloudflare settings**
    - Caching → Cache Rules: **bypass** cache for `/api/*` and `/download/*` (except `/api/v1/catalog.json` and `/api/v1/known.json`, which may be cached); **cache everything** for `/files/*` (edge TTL: respect origin).
    - Security → WAF → Custom rules: **Managed Challenge** when `starts_with(http.request.uri.path, "/download/")` (rule name "Challenge downloads"). Since 2026-12-19 a scraper on rotating residential IPs, with full Chrome headers, has been requesting `/download/` links without opening any page; the challenge keeps it out, and people pass it once and keep a `cf_clearance` cookie (Challenge Passage, default 30 minutes). It also blocks `curl`/`wget` on `/download/`; no app or KOReader client uses those links (checked in the access logs on 2026-12-21). Disclosed on the Privacy page.
    - Email → Email Routing: forward `support@koplugins.com` to your inbox.
    - After launch: verify the site in Google Search Console and Bing Webmaster Tools and submit `https://koplugins.com/sitemap.xml`.

## Everyday commands (as `koplugins`, after `set -a && . ./.env && set +a`)

| Task | Command |
|---|---|
| **Refresh from GitHub** (new plugins and releases), then rebuild | `kop crawl && kop releases && kop update` |
| Rebuild the site only (after pushing content) | `.venv/bin/python -m kop update` |
| New reviews from the last week | `.venv/bin/python -m kop reviews new` |
| Hide a review / reply to one | `kop reviews hide ID` · `kop reviews reply ID "text"` |
| An author asks us to stop hosting | `kop hosting stop owner/name` (deletes our zips at once), then `kop update`, then in Cloudflare: Caching → Configuration → Custom purge → prefix `https://koplugins.com/files/owner/name/` |
| Pin a plugin to its previous version | `kop hosting pin owner/name v1.3` |
| Hide a plugin completely | `kop hosting hide owner/name` then `kop update`, then the same Cloudflare purge |

A failed job is harmless: the data is a day older and the previous site stays live. No job deletes pages, reviews or accounts.
