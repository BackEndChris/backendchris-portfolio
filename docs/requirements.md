# Application requirements (sanitized snapshot)

Snapshot of the approved v1 requirements relevant to this repository, taken 2026-12-09, so the repo is understandable on its own. The authoritative document is the owner's external "Personal Portfolio Website — PRD & Roadmap"; where they differ, that PRD wins and this file is corrected. Account details, secrets and server specifics are deliberately omitted.

## Superseded since this snapshot
The sections below are kept as approved on 2026-12-09. Later decisions replace these points:

| Point | Now |
|---|---|
| Project demo pages, project APIs and demos | Cancelled: all projects are repository showcases (`decisions/0010`, `0011`) |
| "Not in v1: multi-language" | The site is English and German (`decisions/0009`) |
| CV requests, request inbox, CV upload | Deferred until after launch (`launch-plan.md`) |
| Privacy page | Legal pages in both languages, served by the reverse proxy (`decisions/0006`, `0012`) |
| HTMX in the stack | Never added: pages and admin forms are plain server-rendered HTML |

## Purpose and audience
Public personal website for recruiters, hiring managers and technical interviewers for **backend** roles. Visitors spend 1–3 minutes, often on a phone. The site leads with backend work; the frontend only presents it clearly.

## v1 goals
1. Findable: own domain (`backendchris.dev`), HTTPS, indexable, proper link-preview cards.
2. Get CV requests: visible "Request my CV" on every page; requests are approved manually.
3. Showcase projects: Pokémon API and RouteWise as concise showcases (description, stack, GitHub link; visitors are directed to the repository for documentation, installation and local testing). Their hosted demos are cancelled (2026-12-17). LARP Finance is shown the same way. No project demo is hosted; each project has an editable GitHub link and an optional YouTube walkthrough link (an ordinary outbound link, not an embedded player).
4. Self-serve content via a private admin panel.

## Scope
- **Public pages:** Home, About, Projects (engineering case studies: problem, architecture, decisions, challenges, trade-offs, testing, lessons, stack, links), project demo pages (`/projects/{slug}/demo`; case studies stay at `/projects/{slug}`), Contact, Privacy.
- **Release gate:** no public launch before the authenticated admin panel and its content management work; real personal content is entered there, never committed.
- **v1 overall:** CV request flow with email + manual approval + 7-day expiring link; admin panel with mandatory TOTP 2FA, content slot editors, CV upload, request inbox; demos with rate limits and fallbacks; versioned images, health checks, verified deploys, documented rollback.
- **Not in v1:** blog/CMS, multiple admins, public accounts, hosting LARP Finance, multi-language.

## Requirements that bind this repo
- **FR4 discoverability:** title, meta description and Open Graph image per page; `sitemap.xml`, `robots.txt`; server-rendered content.
- **FR5 operations:** images tagged by commit SHA (plus release tags), never `latest`; `GET /health` (process up) and `GET /ready` (DB reachable and schema compatible); deploy pulls the tag, restarts only this stack, waits for `/ready`, smoke-tests, and auto-rolls back on failure; `ROLLBACK.md`; backward-compatible migrations; Postgres data on named volumes.
- **Privacy:** Impressum and Datenschutz pages served by the reverse proxy (`decisions/0006`), `/privacy` redirects; no tracking cookies; CV request data deleted after 12 months (later phase).
- **Launch checklist (FR6) items touching the app:** trusted-proxy handling (forwarded headers trusted only from the reverse proxy), persistent volumes, no secrets in repo/image, resource limits, admin TOTP.

## Stack (decided)
Python, FastAPI, Jinja2, plain Tailwind, PostgreSQL, SQLAlchemy 2.0 + Alembic, Pydantic, uv, pytest, ruff, Docker Compose, GitHub Actions. No React/Next.js/Kubernetes.

## Frontend style
Owner-approved reference image (2026-12-09, see `decisions/0003-visual-design.md`): white header; two-column desktop hero with a large square profile photo; light-grey projects band with three separated columns; responsive; one typeface in two weights, near-black text, one accent; no gradients, glows, glassmorphism, unnecessary shadows, animations, emoji headings or decorative illustrations; real content over decoration. Lighthouse 90+.

## Content management (Phase 3 admin panel)
Without a source change, commit or redeployment: profile picture (upload, replace, remove), display name, role label, headline, introduction, section introductions, biography, skills, projects, case studies, experience, education, certifications, contact details, social links, CV replacement, SEO titles, descriptions and share image, privacy-page owner details. Uploaded media persists across container recreation and deployments. The seed file only fills an empty site.

## Data model (portfolio DB)
`admin_user`, `content_slot`, `skill`, `experience`, `education`, `certification`, `project`, `media_file`, `cv_file`, `cv_request`, `setting`. Phase 1 needs only the content tables; admin/CV tables arrive with their phases.

## Roadmap (PRD numbering)
1 Server (infra repo) · 2 Portfolio public pages + deploy (this phase) · 3 Admin panel · 4 CV requests · 5 Project APIs and demos · 6 Demos live + launch readiness.
Parallel-development amendment (2026-12-09): the VPS is not available, so Phase 2 (portfolio) is built locally; criteria requiring the real server stay open until run on it.

## Integration boundaries
Pokémon API and RouteWise are separate repos, not hosted and not called by the portfolio; LARP Finance is a separate product, shown only as a repository-based showcase. `backendchris-infra` owns server, Caddy/HTTPS, shared network, monitoring, backups and recovery.
