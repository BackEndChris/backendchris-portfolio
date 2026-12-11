# Integration contract with backendchris-infra

Status (2026-12-11): **application side merged and verified locally and in CI (M1.5, `main` at `f869a9f`).** Reconciled with Infra's working model (`backendchris-infra` decision 0006 and `server/portfolio-qualify.sh`, read at `f8d4317`): `/srv/portfolio` is root-owned, `deploy` has no Docker access, and the scripts run as root through `sudo -H`. No image is published and DNS is untouched by this repo. The server is in private qualification only, with fictional data. The owner relays this; this repo never edits the infra repo.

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
| Deploy and rollback | `scripts/deploy.sh`, `ROLLBACK.md` | Root-owned directory; scripts run as root with `sudo -H` |
| Data | Volume `portfolio_db`, database `portfolio_db` | Nightly backup off the server; restore test |
| Health | `/health` (process; container health check), `/ready` (database and schema; deploy gate) | Uptime check on `/ready` once public |

## Infra must provide
1. Docker Engine with the Compose plugin (v2.20 or newer), `git`, `bash`.
2. The `web` network (Infra's `caddy/compose.yml` creates it).
3. `/srv/portfolio`, owned by root together with its `.env`, `state/` and `backups/`, and not writable by anyone else: a clone of this public repository, kept at the newest release with `sudo -H git -C /srv/portfolio ...`. The `deploy` account has no Docker access. Use `umask 022` for the clone: the database container's own user must be able to read `deploy/db-init.sh`.
4. `/srv/portfolio/.env` from the template, `chmod 600`. Generate passwords on the server (`openssl rand -hex 32`); letters and digits only.
5. Free resources: app 256 MB / 0.5 CPU, database 512 MB / 1 CPU (limits set in `compose.yml`; short-lived migration and check containers add up to another 256 MB during a deploy). Disk: each app image is about 275 MB (two must be kept: the ones named in `state/current` and `state/previous`), plus the Postgres image, build cache, up to five pre-deploy dumps and any database kept by a restore. `deploy.sh` refuses a deploy or restore unless the backup folder's and Docker's filesystems have three times the database plus 500 MB free (`MIN_FREE_MB`). Never run `docker image prune -a` or `docker system prune -a`: they delete the rollback image.
6. Logs: the app writes to stdout and stderr only. Infra sends container logs to journald and keeps them 14 days (decision 0006), so nothing in this repository needs rotating. The privacy page's `privacy_log_retention` content must say the same period; it is owner-supplied content entered through the admin panel.
7. Backups: `docker exec portfolio-portfolio-db-1 pg_dump -U postgres -Fc portfolio_db`, run as root (the backup job must be root, decision 0006) and copied off the server. Restore with `scripts/deploy.sh --restore <dump>`; it needs free disk for a second copy of the database. The dumps `deploy.sh` writes to `/srv/portfolio/backups/` stay on the same disk and are not backups.
8. Whether Cloudflare only resolves DNS or proxies traffic (affects client IPs and the privacy page). Infra's setup guide says "DNS only".

## Running the scripts as root
Everything below is meant for a root shell (`sudo -i`) or `sudo -H` before each command. Reviewed against Infra's model (2026-12-11):
- The scripts need nothing from a non-root user or the Docker group, and read `.env` only as root (mode 600). They create `state/` and `backups/` as mode 700 when missing, and dumps as mode 600.
- Files the scripts create are not writable by others, which Infra's permission check requires.
- `git` must run as the owner of the checkout, so use `sudo -H git`; a root git on a user-owned clone would refuse it.
- Docker's compose plugin is found under `sudo` because `sudo` sets `HOME` (decision 0006); no change is needed here.
- Container logs in journald do not affect `docker logs` or `docker compose logs`, which the scripts use on failures.
- `portfolio_backend` takes an address from Infra's `10.200.0.0/16` pool; the app never depends on it. `web` and Caddy's `172.30.0.2` are unchanged.
- Infra's wrapper starts `scripts/deploy.sh` in the background and stops it with `SIGTERM` when memory or disk run low: the script treats that like any interruption and restores the previous image.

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

## Compatibility checks against Infra (read at `f8d4317`, 2026-12-11)
Match: network name and subnet, Caddy's address, `.env` location and mode, IPv4-only, the `security_headers` snippet (still exactly as rehearsed), `portfolio-app:8000`, `portfolio_backend` and the container names that `server/portfolio-qualify.sh` expects, `env-examples/portfolio.env.example` (a copy of `deploy/portfolio.env.example`). The rehearsal now runs against Caddy 2.11.9, the version Infra pins, with Infra's route structure.

Conflicts and open items:
1. **Legal pages.** Infra's Caddy serves `/impressum` and `/datenschutz` itself and says the Portfolio footer links to them. It does not: the footer links `/privacy`, which the app renders from its own content. Before launch the owner decides the final set of pages; then the footer and `/privacy` change (an application change, not made here). Until then the private qualification shows the existing `/privacy`.
2. Infra's free-space check before a restore is now also inside `deploy.sh`, for deploys and restores (above).
3. Nothing else in the application or its scripts depends on public DNS or a publicly trusted certificate.

## Do not expose the app publicly yet
**No public launch** until the admin panel works (`decisions/0004`). Deploying on the VPS does not publish anything while Caddy keeps serving the placeholder: `deploy.sh` verifies the app from inside its container. Checking HTTPS and the visitor IP through Caddy needs a route that only the owner can reach (for example a temporary site block with an IP allow-list); Infra decides how, and removes it afterwards.

## Server acceptance run
Infra implements this run as `server/portfolio-qualify.sh` (stages `provision`, `drill`, `route`, `check`, `measure`). What follows is the manual equivalent, in a root shell. Run once on the server, after the checklist, with Caddy still serving the placeholder. It uses the release before M1.5 (`8018c1a`) as the "previous version"; that image has no response headers and is only for this drill. `scripts/rehearse_deploy.sh` is **not** for the server: it needs the `172.30.0.0/24` range for itself.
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

## Reset after private qualification
Before anything real is stored, remove the fictional data and database. In a root shell:
```bash
cd /srv/portfolio
docker compose --env-file .env --env-file state/release.env down
docker volume rm portfolio_db
rm -f backups/*.dump state/current state/previous state/release.env
```
This removes both containers, the private network and the volume with every database in it, including any kept by a restore. Images, `.env` and `state/history.log` stay. The next `scripts/deploy.sh <sha> --init` starts with an empty database and the seed. Rehearsed by `scripts/rehearse_deploy.sh`. If the qualification passwords may have been seen, replace them in `.env` before that deploy: they take effect when the new volume is created.

## Not built yet
A CI workflow that publishes images or deploys over SSH. Both need owner approval (publication, server credentials); until then deployment is run on the server by hand.
