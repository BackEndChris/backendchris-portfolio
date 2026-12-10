# Integration contract with backendchris-infra

Status (2026-12-10): **application side merged and verified locally and in CI (M1.5, `main` at `ec2f1f3`); the items under "Infra must provide" await confirmation by the infra conversation.** Nothing has run on the server, no image is published and DNS is untouched by this repo. `backendchris-prod-01` is acquired but not yet qualified for production. The owner relays this; this repo never edits the infra repo.

**Start here, Infra:** the checklist under "Infra must provide", then "Server acceptance run". Operating details: `../ROLLBACK.md`.

| Name on the server | Value |
|---|---|
| Deploy directory | `/srv/portfolio` (clone of `https://github.com/BackEndChris/backendchris-portfolio`) |
| Compose project | `portfolio` |
| Containers | `portfolio-app`, `portfolio-portfolio-db-1` |
| Volume (create only through `deploy.sh --init`) | `portfolio_db` |
| Networks | `web` (Infra's, external), `portfolio_backend` (internal, created by Compose) |

| Topic | Portfolio side (implemented) | Infra side |
|---|---|---|
| Routing | Container `portfolio-app`, port `8000`, plain HTTP | Caddy `reverse_proxy portfolio-app:8000` for `backendchris.dev` (only at launch, see below) |
| Network | Joins external `web`; no `ports:`; database only on the stack's internal network | Creates `web` (`172.30.0.0/24`, Caddy `172.30.0.2`); the Caddy stack starts first |
| Client IP | Uvicorn trusts forwarded headers from `172.30.0.2` only | Caddy stays at `.2` |
| Secrets | Template `deploy/portfolio.env.example`; real file `/srv/portfolio/.env`, mode 600 | Copy of the template in `env-examples/`, off-server copy of the real file, DR runbook entry |
| Image | `ghcr.io/backendchris/backendchris-portfolio:<commit sha>`; **not published** (needs owner approval) | Until published: build on the server (below) |
| Deploy and rollback | `scripts/deploy.sh`, `ROLLBACK.md` | Directory, user and Docker access |
| Data | Volume `portfolio_db`, database `portfolio_db` | Nightly backup off the server; restore test |
| Health | `/health` (process; container health check), `/ready` (database and schema; deploy gate) | Uptime check on `/ready` once public |

## Infra must provide
1. Docker Engine with the Compose plugin (v2.20 or newer), `git`, `bash`.
2. The `web` network (Infra's `caddy/compose.yml` creates it).
3. `/srv/portfolio`, owned by the deploy user: a clone of this public repository, kept at the newest release. The deploy user needs Docker access (root-equivalent, see Infra's `server/SETUP.md` step 7). Clone with the default `umask 022`: the database container's own user must be able to read `deploy/db-init.sh`.
4. `/srv/portfolio/.env` from the template, `chmod 600`. Generate passwords on the server (`openssl rand -hex 32`); letters and digits only.
5. Free resources: app 256 MB / 0.5 CPU, database 512 MB / 1 CPU (limits set in `compose.yml`; short-lived migration and check containers add up to another 256 MB during a deploy). Disk: each app image is about 275 MB (two must be kept), plus the Postgres image, build cache, up to five pre-deploy dumps and any database kept by a restore.
6. Log rotation (Infra's `server/docker-daemon.json` covers size). A retention **period** for app and Caddy logs, which size-based rotation does not enforce; the privacy page needs it.
7. Backups: `docker exec portfolio-portfolio-db-1 pg_dump -U postgres -Fc portfolio_db`, copied off the server. Restore with `scripts/deploy.sh --restore <dump>`; it needs free disk for a second copy of the database. The dumps `deploy.sh` writes to `/srv/portfolio/backups/` stay on the same disk and are not backups.
8. Whether Cloudflare only resolves DNS or proxies traffic (affects client IPs and the privacy page). Infra's setup guide says "DNS only".

## Getting an image onto the server before publication
From `/srv/portfolio`, with the wanted commit fetched: `scripts/build_image.sh <sha>`. It builds from the committed files under the registry name, so `deploy.sh` finds it locally. This needs outbound access to Docker Hub, GHCR (the `uv` image), PyPI and GitHub (Tailwind binary). Images built on the server are the only copy there: do not prune the running and previous ones.

## Environment variables (`/srv/portfolio/.env`)
| Variable | Meaning |
|---|---|
| `SITE_URL` | `https://backendchris.dev` |
| `POSTGRES_PASSWORD` | database superuser: initialisation, backups, restores. Not given to the app |
| `APP_DB_PASSWORD` | the app's role `portfolio_app` |
| `DB_CONNECT_TIMEOUT_SECONDS` | optional, default 2 |

`compose.yml` builds `DATABASE_URL` from these; the image sets `APP_ENV=production`. `TEST_DATABASE_URL` is development/CI only and must never be set on the server. Both passwords take effect when the database volume is first created; changing them later also needs `ALTER ROLE ... PASSWORD` in the database. Anyone with Docker access can read container environments.

## Response headers and caching: who owns what
| Header | Set by | Value |
|---|---|---|
| `Strict-Transport-Security`, `X-Frame-Options`, removal of `Server`, TLS, redirect, compression | Caddy only | Infra's `security_headers` snippet |
| `X-Content-Type-Options`, `Referrer-Policy` | both, same values; Caddy's replaces the app's | `nosniff`, `strict-origin-when-cross-origin` |
| `Content-Security-Policy` (incl. `frame-ancestors 'none'`), `Permissions-Policy` | app only | `app/headers.py` |
| `Cache-Control` | app only | pages `no-cache`; current versioned stylesheet one year; `/static/` one day; errors and probes `no-store` |

Rehearsed locally behind Caddy 2.10.2 with a copy of Infra's snippet (`deploy/rehearsal.Caddyfile`): each header arrives exactly once. Caddy must not add a second CSP or `Cache-Control`. The admin panel and the demos will need a revised policy.

## Compatibility checks against Infra (read at `392f916`)
Infra's `main` was still `392f916` on 2026-12-10. Network name and subnet, Caddy's address, the reserved address range, `.env` mode and location, IPv4-only and the header snippet match. Infra's `Caddyfile` still serves the placeholder page; `env-examples/portfolio.env.example` does not exist yet.

## Do not expose the app publicly yet
**No public launch** until the admin panel works (`decisions/0004`). Deploying on the VPS does not publish anything while Caddy keeps serving the placeholder: `deploy.sh` verifies the app from inside its container. Checking HTTPS and the visitor IP through Caddy needs a route that only the owner can reach (for example a temporary site block with an IP allow-list); Infra decides how, and removes it afterwards.

## Server acceptance run
Run once on the server, after the checklist, with Caddy still serving the placeholder. It uses the release before M1.5 (`8018c1a`) as the "previous version"; that image has no response headers and is only for this drill. `scripts/rehearse_deploy.sh` is **not** for the server: it needs the `172.30.0.0/24` range for itself.
```bash
cd /srv/portfolio
new=$(git rev-parse origin/main)                  # ec2f1f3 or later
old=8018c1a3d32e42a29fcf74e5c819b4391e2f31ff
git checkout "$new"
scripts/build_image.sh "$old" && scripts/build_image.sh "$new"
scripts/deploy.sh "$old" --init                   # first deployment
scripts/deploy.sh "$new"                          # upgrade
scripts/deploy.sh --rollback                      # back to $old
scripts/deploy.sh "$new"
scripts/deploy.sh --restore backups/<newest>.dump
```
Then record, in `docs/phase-1.md` of this repo through the portfolio conversation:
- every command's exit code and the last lines of `state/history.log`;
- `docker ps` shows no published ports for either portfolio container, and `docker stats` stays within the limits;
- after `sudo reboot`, both containers return and `docker exec portfolio-app python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/ready').status)"` prints `200`;
- through the owner-only Caddy route: HTTPS works over IPv4, each security header appears once, and `docker logs portfolio-app` shows the visitor's own address;
- an off-server backup is taken and restored with `--restore`.

## Not built yet
A CI workflow that publishes images or deploys over SSH. Both need owner approval (publication, server credentials); until then deployment is run on the server by hand.
