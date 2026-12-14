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
7. Backups: the database **and the media volume** `portfolio_media`, run as root and copied off the server; commands under "Milestone L3" below. Restore with `scripts/deploy.sh --restore <dump>`, then unpack the media; a restore needs free disk for a second copy of the database. The dumps `deploy.sh` writes to `/srv/portfolio/backups/` stay on the same disk and are not backups, and do not include pictures.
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
| `ADMIN_SECRET_KEY` | new with milestone L1. 32 characters or more (`openssl rand -hex 32`). Empty or unset: `/admin` answers 404 |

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
1. **Legal pages:** decided 2026-12-12 (`decisions/0006`) and implemented; see "Legal pages" below. It needs the route check behind real Caddy and the real files before launch.
2. Infra's free-space check before a restore is now also inside `deploy.sh`, for deploys and restores (above).
3. Nothing else in the application or its scripts depends on public DNS or a publicly trusted certificate.

## Admin panel: what Infra provides (accelerated launch, `docs/launch-plan.md`)
Agreed with Infra on 2026-12-14: an admin panel with two-factor authentication is part of the first release.

**With milestone L1 (login only)**
- Add `ADMIN_SECRET_KEY` to `/srv/portfolio/.env` (mode 600). Treat it like the database passwords, and keep a copy where the owner keeps the recovery keys: after a restore onto a new server the same key is needed, otherwise the account must be set up again.
- The owner creates the account on the server: `sudo docker exec -it portfolio-app python -m app.admin setup`. It prints the authenticator key and the recovery codes once, so it must be run by the owner, in a terminal that is not logged.
- Caddy passes `/admin*` to the app unchanged (cookies, `Origin`, `Sec-Fetch-Site`, `Cache-Control: no-store`, `X-Robots-Tag`). HTTPS is required: the cookie is `Secure`. The app trusts the visitor address only from `172.30.0.2`; login throttling depends on it.
- Optional extra protection, Infra's choice: allow `/admin*` only from the owner's address.
- Server clock synchronised (NTP): one-time codes allow 30 seconds of drift.

**Milestone L3 (uploaded images): final storage, permissions, backup and restore** (`decisions/0008`)
- Volume `portfolio_media`, external, mounted read-write into `portfolio-app` at `/srv/app/media`. It is the only place the app writes; the rest of the container stays read-only. `scripts/deploy.sh` creates it when missing (any mode) and logs that it did.
- Owner of the files: uid/gid `10001` (the app), files `0644`. Docker gives a new volume that owner from the image. Root reads it for backups.
- Size: two pictures, normally under 1 MB together.
- Request size at Caddy for `/admin*`: allow at least 10 MB (the app refuses more than 8 MB plus the form). Public paths need no upload.
- **Backup** (root): the database dump first, then the volume, in the same run:
  ```bash
  docker exec portfolio-portfolio-db-1 pg_dump -U postgres -Fc --exclude-table-data=login_attempt portfolio_db > portfolio.dump
  tar -C "$(docker volume inspect -f '{{.Mountpoint}}' portfolio_media)" -cf media.tar .
  ```
- **Restore** (root): `scripts/deploy.sh --restore <dump>` restores the database only. Then:
  ```bash
  m="$(docker volume inspect -f '{{.Mountpoint}}' portfolio_media)"
  tar -C "$m" -xpf media.tar && chown -R 10001:10001 "$m"
  ```
  Files already in the volume may stay; only referenced ones are shown.
- The restore check must show that the address in the `photo` and `seo_image` rows (when present) has a file.
- **Change to Infra's backup job:** add the media volume, and add `--exclude-table-data=login_attempt` to its `pg_dump` so visitor addresses are not kept with backups. No scheduled cleanup is needed from Infra: the app deletes expired attempts itself.
- Nothing from the earlier qualification needs migrating: no release before this one wrote pictures.

**Before public activation:** Infra's Caddyfile has no public portfolio front yet, by design. Adding it is the launch and waits for the release blockers.

## Legal pages
Owner decision of 2026-12-12 (`decisions/0006`). The pages belong to Infra's Caddy; the app holds no legal text.

| Request | Answered by | Result |
|---|---|---|
| `GET`/`HEAD /impressum`, `/datenschutz` | Caddy, before `reverse_proxy` | `200` HTML, same `security_headers`, no cookies, no third-party files |
| `GET`/`HEAD /privacy` | the app | `308`, relative `Location: /datenschutz`; Caddy passes it through unchanged |
| the footer of every app page | the app | links `/impressum` ("Impressum") and `/datenschutz` ("Datenschutz") |
| `/sitemap.xml` | the app | lists neither legal page nor `/privacy` |

Without Caddy's pages all three end in a 404 from the app. That is expected in development and in the image smoke tests.

**Keep fictional and real content apart.** Private qualification serves fictional files that contain `[PLACEHOLDER]`. Public mode must read different, real files and must never serve a file containing the marker; Infra's activation check should fail on it. Nothing real is ever committed to this repository.

**Facts the real `/datenschutz` must state about this app** (re-read the code when one changes; the current release):
- It sets no cookies and uses no analytics, tracking or advertising. It loads no fonts, scripts or other files from third parties. Visitors have no accounts, forms or uploads, and there is no CV request. Only the owner has an account: logging in at `/admin` sets a strictly necessary session cookie, and the address of each login attempt is stored in the database for the rate limit and deleted within 75 minutes (at once after a successful login). Dumps must not contain it (below). The contact address is shown as text.
- The server processes the visitor's IP address to answer a request. The app records it, with the time, the address requested and the result, in its request log; a failed admin login is logged with the address too. Caddy writes no access log (Infra, 2026-12-14). Purpose: delivering the site, finding faults, protecting it against misuse (Art. 6(1)(f) GDPR). The log goes to journald and is kept 14 days (Infra decision 0006). The notice must name the hosting provider and the server location (Infra's facts).
- Links to GitHub, LinkedIn and other sites send the visitor away only when followed.
- Controller, contact for privacy requests, recipients, whether providing data is required, rights (Arts. 15-21, 77) and the date are the owner's facts.

Whenever the app starts processing data differently (a form, a cookie, a third party, other logging), this list changes in the same pull request and Infra updates the notice before that release goes live.

**Checks behind real Caddy (private qualification, route stage):** `/impressum` and `/datenschutz` return 200 with the headers once each; `curl -sI /privacy` shows `308` and `location: /datenschutz`; following it ends in 200; a footer link on `/` resolves; the fictional marker is present in private mode.

## Renewed live qualification
Infra qualified commit `f869a9f` on the real server (deployment, upgrade, rollback, redeployment, database restore; 70 PASS, no failures). A later Portfolio commit needs the stages below again, by what it changes. Take the highest row that applies.

| What changed | Stages to run again |
|---|---|
| `scripts/deploy.sh`, `build_image.sh`, `compose.yml`, `Dockerfile`, `deploy/db-init.sh`, base-image or Postgres pins, `.env` variables, container, network or volume names, restore or backup behaviour | The full drill: provision, deploy, upgrade, rollback, redeploy, restore, check |
| A migration or a change to the schema or database role | Full drill, with the restore and the rollback onto the newer schema |
| `uv.lock` or runtime dependencies, Python or Uvicorn version or flags, proxy-header settings, anything that changes what the app logs | Deploy and upgrade, route and check, plus the visitor-IP check |
| `app/headers.py` or any header, cache, redirect, sitemap or robots behaviour, new or removed public routes, the footer links, the legal route contract | Route and check stages through real Caddy |
| Page text, templates without new routes, styles, seed or content, tests, documentation, `scripts/rehearse_deploy.sh`, smoke scripts, CI | None; CI is enough. Say so in the handover |

Changes since `f869a9f`, not yet qualified live:
1. PR #7: `deploy.sh` creates `state/` and `backups/` private and refuses a deploy or restore without free disk (three times the database plus `MIN_FREE_MB`, default 500, checked on `backups/` and Docker's root directory). Full drill, including a refused restore on a nearly full disk if Infra wants it. Infra's own folders already exist with mode 700, so the creation branch will not run there.
2. The legal pages change: footer links, `/privacy` redirect, no more `/privacy` page, `deploy.sh` verifies without `/privacy` (a redirect would end in 404 inside the container). Full drill because `deploy.sh` changed, plus the route checks above.

3. L1, admin login: new runtime dependency (`argon2-cffi`), migration `0003` (adds four tables), new variable in `compose.yml`, new cookie and routes. Full drill, then the route stage: `/admin` is 404 before setup, login works over HTTPS with the real visitor address in the log, and the sixth attempt is refused.

4. L2, content editing: migration `0004` (adds the `certification` table), new admin routes, a new section on `/about`.
5. L3, images: new dependencies (`Pillow`, `python-multipart`), the media volume, `compose.yml`, `Dockerfile` and `deploy.sh` changes, the hourly deletion of login attempts and dumps without them.

**Owner decision, 2026-12-14:** no full drill per milestone. Run one consolidated qualification on the final launch candidate (the merged L4 commit): full drill including restore of database and media, then the route checks, admin login and the legal pages. Record its SHA here.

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
docker volume rm portfolio_db portfolio_media
rm -f backups/*.dump state/current state/previous state/release.env
```
This removes both containers, the private network and both volumes (uploaded test pictures too) with every database in them, including any kept by a restore. Images, `.env` and `state/history.log` stay. The next `scripts/deploy.sh <sha> --init` starts with an empty database and the seed. Rehearsed by `scripts/rehearse_deploy.sh`. If the qualification passwords may have been seen, replace them in `.env` before that deploy: they take effect when the new volume is created.

## Not built yet
A CI workflow that publishes images or deploys over SSH. Both need owner approval (publication, server credentials); until then deployment is run on the server by hand.
