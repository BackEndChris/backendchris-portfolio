# Application requirements (sanitized snapshot)

Snapshot of the approved v1 requirements relevant to this repository, taken 2026-12-09, so the repo is understandable on its own. The authoritative document is the owner's external "Personal Portfolio Website — PRD & Roadmap"; where they differ, that PRD wins and this file is corrected. Account details, secrets and server specifics are deliberately omitted.

## Purpose and audience
Public personal website for recruiters, hiring managers and technical interviewers for **backend** roles. Visitors spend 1–3 minutes, often on a phone. The site leads with backend work; the frontend only presents it clearly.

## v1 goals
1. Findable: own domain (`backendchris.dev`), HTTPS, indexable, proper link-preview cards.
2. Get CV requests: visible "Request my CV" on every page; requests are approved manually.
3. Showcase projects: Pokémon API and RouteWise demos inside the portfolio (server-side calls to independent services); LARP Finance is an external card only.
4. Self-serve content via a private admin panel.

## Scope
- **Public pages:** Home, About, Projects (engineering case studies: problem, architecture, decisions, challenges, trade-offs, testing, lessons, stack, links), project demo pages, Contact, Privacy.
- **v1 overall:** CV request flow with email + manual approval + 7-day expiring link; admin panel with mandatory TOTP 2FA, content slot editors, CV upload, request inbox; demos with rate limits and fallbacks; versioned images, health checks, verified deploys, documented rollback.
- **Not in v1:** blog/CMS, multiple admins, public accounts, hosting LARP Finance, multi-language.

## Requirements that bind this repo
- **FR4 discoverability:** title, meta description and Open Graph image per page; `sitemap.xml`, `robots.txt`; server-rendered content.
- **FR5 operations:** images tagged by commit SHA (plus release tags), never `latest`; `GET /health` (process up) and `GET /ready` (DB reachable); deploy pulls the tag, restarts only this stack, waits for `/ready`, smoke-tests, and auto-rolls back on failure; `ROLLBACK.md`; backward-compatible migrations; Postgres data on named volumes.
- **Privacy:** privacy page; no tracking cookies; CV request data deleted after 12 months (later phase).
- **Launch checklist (FR6) items touching the app:** trusted-proxy handling (forwarded headers trusted only from the reverse proxy), persistent volumes, no secrets in repo/image, resource limits, admin TOTP.

## Stack (decided)
Python, FastAPI, Jinja2, HTMX, plain Tailwind, PostgreSQL, SQLAlchemy 2.0 + Alembic, Pydantic, uv, pytest, ruff, Docker Compose, GitHub Actions. No React/Next.js/Kubernetes.

## Frontend style
Single ~720 px column, whitespace, one typeface in two weights, near-black on white, one accent colour; no gradients, glows, glassmorphism, emoji headings, blobs or stock illustrations; real content over decoration. Lighthouse 90+.

## Data model (portfolio DB)
`admin_user`, `content_slot`, `skill`, `experience`, `education`, `project`, `cv_file`, `cv_request`, `setting`. Phase 1 needs only the content tables; admin/CV tables arrive with their phases.

## Roadmap (PRD numbering)
1 Server (infra repo) · 2 Portfolio public pages + deploy (this phase) · 3 Admin panel · 4 CV requests · 5 Project APIs and demos · 6 Demos live + launch readiness.
Parallel-development amendment (2026-12-09): the VPS is not available, so Phase 2 (portfolio) is built locally; criteria requiring the real server stay open until run on it.

## Integration boundaries
Pokémon API and RouteWise are separate repos/services reached via server-side HTTP; LARP Finance is a separate product. `backendchris-infra` owns server, Caddy/HTTPS, shared network, monitoring, backups and recovery.
