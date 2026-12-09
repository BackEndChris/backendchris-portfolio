# Integration contract with backendchris-infra

Status: **proposed by the portfolio side, pending confirmation by the infra conversation.** The owner relays this; this repo never edits the infra repo.

| Topic | Portfolio side | Infra side |
|---|---|---|
| Routing | Container `portfolio-app`, port `8000` | Caddy `reverse_proxy portfolio-app:8000` for `backendchris.dev` |
| Network | `networks: web: external: true`; no `ports:`; DB on private network only | Creates `web` (`172.30.0.0/24`, Caddy `172.30.0.2`) |
| Client IP | Uvicorn `--proxy-headers --forwarded-allow-ips 172.30.0.2` | Caddy fixed at `.2` |
| Secrets | `.env.example` in this repo; real file `/srv/portfolio/.env`, mode 600 | `env-examples/portfolio.env.example`, DR runbook entry |
| Image | `ghcr.io/backendchris/backendchris-portfolio:<sha>`, never `latest`; package public so pulls need no auth (unless this proves impossible) | Nothing to configure for pulls if public |
| Deploy | `scripts/deploy.sh` + workflow live in this repo (D6) | SSH deploy user/key, `/srv/portfolio` directory layout |
| Backups | Documents what to back up: `portfolio_db`; uploads volume from Phase 3 | Backup scripts and schedule |
| Health | `/health`, `/ready` | Uptime checks |
| Logs and privacy | App access logs contain client IP, request and status | Decide and enforce a retention period for app and Caddy logs; say whether Cloudflare proxies traffic; the privacy page needs both |

Open for infra to confirm: deploy user and key mechanism; how `deploy.sh` is invoked (SSH from CI vs. on-server); `portfolio.env.example` contents (added when the app defines its variables, from M1.1).

## Environment variables (from M1.1; draft for `portfolio.env.example`)
| Variable | Meaning | Production value |
|---|---|---|
| `APP_ENV` | `development`, `production` or `test` | `production` |
| `DATABASE_URL` | SQLAlchemy URL, `postgresql+psycopg://user:password@host:5432/db` | real credentials, server-side only |
| `DB_CONNECT_TIMEOUT_SECONDS` | optional, default 2 | default |
| `SITE_URL` | public origin for canonical, Open Graph and sitemap URLs; required in production | `https://backendchris.dev` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | used by the Postgres container (M1.5 compose) | real credentials, server-side only |
`TEST_DATABASE_URL` is development/CI only and must never be set on the server.
