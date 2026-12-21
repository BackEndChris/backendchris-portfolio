# Integration contract with backendchris-infra

Consolidated for the launch candidate (milestone L4, 2026-12-14). The owner relays this file; this repository never edits the infra repository, and nothing here has changed the live server.

**Where things stand:** Infra qualified commit `f869a9f` on the real server (70 PASS). Everything added since then is **not** qualified live. No image is published, the server holds fictional data only, and Caddy has no public portfolio site.

| Start here | Section |
|---|---|
| What the server must provide or change | "What Infra provides" |
| The one qualification to run | "Qualification of the launch candidate" |
| Backups and restores | "Backup and restore" |
| What the privacy notice must say | "Legal pages" |

## Names on the server

| Name | Value |
|---|---|
| Deploy directory | `/srv/portfolio` (clone of `https://github.com/BackEndChris/backendchris-portfolio`) |
| Compose project | `portfolio` |
| Containers | `portfolio-app`, `portfolio-portfolio-db-1` |
| Volumes | `portfolio_db` (create only through `deploy.sh --init`), `portfolio_media` (created by `deploy.sh` when missing) |
| Networks | `web` (Infra's, external), `portfolio_backend` (internal, created by Compose) |

| Topic | Portfolio side (implemented) | Infra side |
|---|---|---|
| Routing | `portfolio-app`, port `8000`, plain HTTP, no `ports:` | Caddy `reverse_proxy portfolio-app:8000` for `backendchris.dev` (only at launch) |
| Network | Joins external `web`; database only on the internal network | `web` is `172.30.0.0/24`, Caddy `172.30.0.2`; the Caddy stack starts first |
| Client address | Uvicorn trusts forwarded headers from `172.30.0.2` only | Caddy stays at `.2` |
| Secrets | Template `deploy/portfolio.env.example` | `/srv/portfolio/.env`, mode 600, with an off-server copy |
| Image | `ghcr.io/backendchris/backendchris-portfolio:<commit sha>`, **not published** (needs owner approval) | Build on the server (below) |
| Deploy and rollback | `scripts/deploy.sh`, `ROLLBACK.md` | Root-owned directory; scripts run as root with `sudo -H` |
| Health | `/health` (process), `/ready` (database and schema; deploy gate) | Uptime check on `/ready` once public |

## What Infra provides

1. Docker Engine with the Compose plugin (v2.20 or newer), `git`, `bash`, and the `web` network.
2. `/srv/portfolio`, owned by root with `.env`, `state/` and `backups/`, not writable by others; kept at the release with `sudo -H git -C /srv/portfolio ...`. Clone with `umask 022` (the database container must read `deploy/db-init.sh`). The `deploy` account has no Docker access.
3. `.env` from the template (variables below), `chmod 600`. Generate every secret on the server with `openssl rand -hex 32`.
4. Resources: app 256 MB / 0.5 CPU, database 512 MB / 1 CPU (limits in `compose.yml`; migration and check containers add up to 256 MB during a deploy). Images are about 275 MB each and two must be kept (`state/current`, `state/previous`), plus Postgres, build cache, five pre-deploy dumps and any database kept by a restore. `deploy.sh` refuses to deploy or restore without three times the database plus 500 MB free (`MIN_FREE_MB`). Never run `docker image prune -a` or `docker system prune -a`.
5. Logs: the app writes to stdout and stderr only. journald keeps them 14 days (Infra decision 0006). Caddy writes no access log.
6. Server clock synchronised (NTP): one-time codes tolerate 30 seconds of drift.
7. **Caddy:** pass `/admin*` to the app unchanged (cookies, `Origin`, `Sec-Fetch-Site`, `Cache-Control`, `X-Robots-Tag`); allow request bodies of at least 10 MB there (the app refuses pictures over 8 MB). HTTPS is required: the session cookie is `Secure`. Serve `/impressum`, `/datenschutz` (German) and `/legal-notice`, `/privacy-policy` (English) ("Legal pages"). Do not add a second `Content-Security-Policy` or `Cache-Control`. Optionally restrict `/admin*` to the owner's address.
8. **Backup job:** include the media volume and leave login attempts out of the dump ("Backup and restore").
9. Whether Cloudflare only resolves DNS or proxies traffic (affects client addresses and the privacy notice). Infra's setup guide says "DNS only".

## Environment variables (`/srv/portfolio/.env`)

| Variable | Meaning |
|---|---|
| `SITE_URL` | `https://backendchris.dev` |
| `POSTGRES_PASSWORD` | database superuser: initialisation, backups, restores. Not given to the app |
| `APP_DB_PASSWORD` | the app's role `portfolio_app` |
| `ADMIN_SECRET_KEY` | 32 characters or more. Empty or unset: `/admin` answers 404. Keep an off-server copy with the recovery codes: after a restore onto a new server the same key is needed, or the owner sets the account up again |
| `DB_CONNECT_TIMEOUT_SECONDS` | optional, default 2 |

`compose.yml` builds `DATABASE_URL` from these; the image sets `APP_ENV=production`. `TEST_DATABASE_URL` must never be set on the server. The database passwords take effect when the volume is first created; changing them later also needs `ALTER ROLE ... PASSWORD`. Anyone with Docker access can read container environments.

## Running the scripts

As root (`sudo -i`, or `sudo -H` before each command). The scripts read `.env` as root, create `state/` and `backups/` as mode 700 and dumps as mode 600, and write nothing others can write to. `git` runs as the owner of the checkout. Container logs in journald do not affect `docker logs`. A `SIGTERM` to `deploy.sh` (Infra's memory and disk guard) is handled like any interruption: the previous image is restored.

**Getting an image onto the server:** with the wanted commit fetched, `scripts/build_image.sh <sha>` builds from the committed files under the registry name. It needs outbound access to Docker Hub, GHCR (the `uv` image), PyPI and GitHub (Tailwind). These are the only copies: do not prune the running and previous ones.

## Response headers and caching

| Header | Set by | Value |
|---|---|---|
| `Strict-Transport-Security`, `X-Frame-Options`, removal of `Server`, TLS, redirect, compression | Caddy only | Infra's `security_headers` snippet |
| `X-Content-Type-Options`, `Referrer-Policy` | both, same values | `nosniff`, `strict-origin-when-cross-origin` |
| `Content-Security-Policy`, `Permissions-Policy` | app only | `app/headers.py` |
| `Cache-Control` | app only | pages `no-cache`; versioned stylesheet one year; `/static/` and `/media/` one day; `/admin*`, errors and probes `no-store` |

The policy has no scripts at all; the admin panel is plain forms. Rehearsed behind Caddy 2.11.9 with a copy of Infra's snippet (`deploy/rehearsal.Caddyfile`).

## The admin panel on the server

- Off (404) until `ADMIN_SECRET_KEY` is set **and** the owner has run the setup: `sudo docker exec -it portfolio-app python -m app.admin setup`. It prints the authenticator key and the recovery codes once, so the owner runs it, in a terminal that is not recorded. Day-to-day use: `admin-runbook.md`.
- Login throttling counts per visitor address, which the app takes only from Caddy at `172.30.0.2`. Behind any other proxy layer every visitor would share one address.

## Backup and restore

**What to keep:** the database dump, the media volume `portfolio_media` (at most two pictures, normally under 1 MB) and the `.env` secrets, all off the server. The dumps `deploy.sh` writes to `/srv/portfolio/backups/` stay on the same disk and are not backups, and hold no pictures.

**Backup** (root), database first, then the volume, in the same run:
```bash
docker exec portfolio-portfolio-db-1 pg_dump -U postgres -Fc --exclude-table-data=login_attempt portfolio_db > portfolio.dump
tar -C "$(docker volume inspect -f '{{.Mountpoint}}' portfolio_media)" -cf media.tar .
```
Change to Infra's job: add the `tar` line and the `--exclude-table-data` option, so visitor addresses are not kept with backups.

**Restore** (root): the database, then the files.
```bash
cd /srv/portfolio
scripts/deploy.sh --restore /path/to/portfolio.dump
m="$(docker volume inspect -f '{{.Mountpoint}}' portfolio_media)"
tar -C "$m" -xpf /path/to/media.tar && chown -R 10001:10001 "$m"
```
Files belong to uid/gid `10001` (the app), mode `0644`. Extra files in the volume are harmless. A restore needs free disk for a second copy of the database.

**A restore test passes when** `/ready` is 200, the edited text is on the site, and each picture address in the `content_slot` rows `photo` and `seo_image` answers 200. A missing file does not break the site (the picture is hidden), and `python -m app.release` reports it.

## Login-attempt retention

The app stores the address of each admin login attempt for the rate limit. It deletes attempts older than 15 minutes at start, then hourly (retrying every minute after a failure), and at each new attempt. So an address is kept **at most 75 minutes while the app and database are running**. While the app is stopped, or the database is unreachable, nothing is deleted; the rows go at the next start or within a minute of the database returning. A successful login deletes its address's rows at once. Deleted rows can remain in PostgreSQL's files until the space is reused. No cleanup job is needed from Infra, only the dump option above. A long outage is worth noting if the notice states a fixed period.

## Legal pages

Owner decision of 2026-12-12 (`decisions/0006`). The pages belong to Infra's Caddy; the app holds no legal text.

| Request | Answered by | Result |
|---|---|---|
| `GET`/`HEAD /impressum`, `/datenschutz` (German), `/legal-notice`, `/privacy-policy` (English) | Caddy, before `reverse_proxy` | `200` HTML, same `security_headers`, no cookies, no third-party files (decision 0012) |
| `GET`/`HEAD /privacy` | the app | `308`, relative `Location: /privacy-policy` |
| `GET`/`HEAD /de/impressum`, `/de/datenschutz` | the app | `308`, relative `Location: /impressum`, `/datenschutz` |
| the footer of every public page | the app | English pages link `/legal-notice` ("Legal notice") and `/privacy-policy` ("Privacy policy"); German pages, including the German 404, link `/impressum` and `/datenschutz` ("Impressum", "Datenschutz") |
| `/sitemap.xml` | the app | lists neither |

**Keep fictional and real content apart.** Private qualification serves fictional files containing `[PLACEHOLDER]`. Public mode reads different, real files and must never serve a file with the marker; Infra's activation check should fail on it. Nothing real is committed to this repository.

**Facts the real `/datenschutz` must state about this app:**
- It sets no cookie for visitors and uses no analytics, tracking or advertising. It loads no fonts, scripts or other files from third parties. Visitors have no accounts, forms or uploads, and there is no CV request. The contact address is shown as text.
- The server processes the visitor's IP address to answer a request. The app records it, with the time, the address requested and the result, in its request log; a failed admin login is logged with the address too. Caddy writes no access log. Purpose: delivering the site, finding faults, protecting it against misuse (Art. 6(1)(f) GDPR). The log goes to journald and is kept 14 days. The notice must name the hosting provider and the server location.
- Only the owner has an account. Logging in sets a strictly necessary session cookie, and the address of each login attempt (including a stranger's) is stored for the rate limit, at most 75 minutes while the service is running ("Login-attempt retention").
- Links to GitHub, LinkedIn and other sites send the visitor away only when followed.
- Controller, contact for privacy requests, recipients, whether providing data is required, rights (Arts. 15-21, 77) and the date are the owner's facts.

When the app starts processing data differently, this list changes in the same pull request and Infra updates the notice before that release goes live.

## German site (milestone L5)

Owner decision of 2026-12-15 (`decisions/0009`). Everything below is for the release that contains migration `0005`; it is deployed like any other release (`scripts/deploy.sh <sha>`, with the usual backup first).

**Routing.** No Caddy change is needed: `/de` and everything under it go to the app like any other path. The app answers these new addresses (all `GET`/`HEAD`):

| Request | Result |
|---|---|
| `/de`, `/de/about`, `/de/projects`, `/de/projects/<slug>`, `/de/contact` | `200` HTML in German, `Content-Language: de`, same headers and no cookies as the English pages; a project that is not translated yet is `404` |
| `/de/` (trailing slash) | `308` to `/de` |
| `/de/impressum`, `/de/datenschutz` | `308` to `/impressum`, `/datenschutz`, Caddy's German pages (English pages: decision 0012) |
| `/sitemap.xml` | lists English pages and the German pages that are complete, with `xhtml:link` alternates |

**Not changed:** the privacy-notice facts (no cookie, no language detection, no new data, no third parties), environment variables, volumes, ports, image build, the old English addresses.

**Video link (milestone after L5, migration `0006`).** One nullable `project.video_url` column plus a check constraint; additive, instant, previous image runs on the new schema (no downgrade for a rollback). Nothing changes for Caddy, headers, backups or the privacy notice: the YouTube link is an ordinary outbound link, nothing is loaded from YouTube. Targeted post-deploy check: `/projects` and a project page return 200 in both languages, and `/admin/projects/<slug>` shows the new field.

**Database.** Migration `0005` adds NOT NULL columns with an empty default to five tables and rewrites nothing; it is quick and backward compatible: the previous image runs on the new schema, so a rollback needs no downgrade. German single texts are new `content_slot` rows. Existing rows, the admin account, sessions, login attempts and the media volume are untouched. The first deployment shows no German content; German is written in the panel afterwards.

**Do not run on the live server** (they are for disposable data only): `python -m app.seed replace`, any reset or `--init` of the database or volumes, `scripts/rehearse_deploy.sh`, `scripts/acceptance.py`.

**Targeted checks after the deployment** (no new full qualification): `/ready` is 200; the English pages and addresses answer as before; `/de` answers 200 with `<html lang="de">` once German content exists (before that it shows English text marked `lang="en"` and `noindex`); `/de/` is 308; `/de/impressum` is 308 to `/impressum`; the admin login and a saved edit still work; `python -m app.release` lists the German texts still missing (that list is the owner's to-do until the public launch).

## Qualification of the launch candidate

Owner decision, 2026-12-14: one consolidated qualification, on the final launch candidate (the merged L4 commit; the owner relays its SHA with its CI result), instead of one per milestone. It is the **full drill**, because since `f869a9f` there are new dependencies, migrations `0003` and `0004`, a new volume, a new variable, changes to `compose.yml`, `Dockerfile` and `deploy.sh`, new routes and new logging.

Run with Caddy still serving the placeholder, reached through an owner-only route, with fictional data. In a root shell, after the items under "What Infra provides":
```bash
cd /srv/portfolio
new=<launch candidate SHA>
old=f869a9f972e7c77906d833b8b4f9db812fa33434   # the qualified release
git fetch && git checkout "$new"
scripts/build_image.sh "$old" && scripts/build_image.sh "$new"
scripts/deploy.sh "$old" --init      # only on an empty server ("Reset after private qualification" first)
scripts/deploy.sh "$new"             # upgrade: migrations on existing data
scripts/deploy.sh --rollback         # old image on the newer schema
scripts/deploy.sh "$new"
```
Then check and record the results:

| # | Check | Expected |
|---|---|---|
| 1 | `docker ps`, `docker stats` | no published ports; within limits |
| 2 | `/admin` before setup | 404 |
| 3 | Owner runs the setup, then logs in over HTTPS **with a real authenticator app** | the dashboard; the log shows the visitor's own address |
| 4 | Six wrong logins | the sixth is refused (429) |
| 5 | Edit a text, upload a photo of several megabytes | both public at once; the app is not restarted or OOM-killed |
| 6 | Log out, then use "Back" and reload | the login page |
| 7 | Public pages and headers through Caddy | each security header once; no `Set-Cookie`; `/impressum` and `/datenschutz` 200 with the fictional marker; `/privacy` 308 to `/datenschutz` |
| 8 | Back up (commands above), change the text and remove the photo, restore | the earlier text and photo are back |
| 9 | `sudo reboot` | both containers return, `/ready` 200, photo still served |
| 10 | Copy a backup off the server and restore it | as the restore test above |

`scripts/rehearse_deploy.sh` and `scripts/acceptance.py` are for development machines and CI, **not** the server.

A later commit needs: the full drill for changes to deploy, Compose, Dockerfile, volumes, variables, migrations or backup behaviour; deploy and route checks for dependencies, proxy settings, logging, headers or routes; nothing beyond CI for text, templates, styles, tests or documentation.

## Reset after private qualification

Before anything real is stored, remove the fictional data. In a root shell:
```bash
cd /srv/portfolio
docker compose --env-file .env --env-file state/release.env down
docker volume rm portfolio_db portfolio_media
rm -f backups/*.dump state/current state/previous state/release.env
```
This removes both containers, the private network and both volumes. Images, `.env` and `state/history.log` stay. The next `scripts/deploy.sh <sha> --init` starts with an empty database and the seed, and the owner sets up the account again. If qualification secrets may have been seen, replace them in `.env` first.

## Not built yet, and no public launch yet

No CI publishing or SSH deploy (both need owner approval); releases are deployed by hand on the server. Adding the public Caddy site is the launch, and waits for the release blockers in `phase-1.md`.
