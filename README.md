# backendchris-portfolio

The personal portfolio site for `backendchris.dev`: a server-rendered FastAPI application with PostgreSQL and its own small admin panel, deployed with Docker Compose.

**Status:** live at [backendchris.dev](https://backendchris.dev) since 21 December 2026. CI tests the application and rehearses deployment, but does not deploy: each release is started by hand on the server with the deploy script ([launch checklist](docs/phase-1.md#public-release-blockers)).

![Home page with sample text](docs/screenshots/home.png)

*The live home page, December 2026.*

## What it does
- Public pages: home, about, projects with case studies, contact. No JavaScript, no visitor cookies, no third-party requests.
- English and German (`/de/...`): the language switch keeps the page; German text is written in the panel, never machine-translated ([decision](docs/decisions/0009-bilingual-site.md)).
- Admin panel (English): every text, skill, position, course, certificate and project is editable, plus profile photo and link preview image.
- Login with password and authenticator or recovery code; rate limiting, CSRF and same-origin checks, server-side sessions.
- Uploaded pictures are checked by content, size-limited and re-encoded without metadata.
- Manually started, scripted deployment with backup, migration, verification and automatic return to the previous release.

**Stack:** Python 3.13, FastAPI, Jinja2, SQLAlchemy 2, Alembic, PostgreSQL 18, Tailwind CSS, Pillow, argon2, pytest, ruff, Docker, GitHub Actions.

![Admin panel overview](docs/screenshots/admin.png)

Deferred until after launch: CV requests, interactive project demos, project screenshots, analytics ([launch plan](docs/launch-plan.md)).

## Run it locally

Needs Docker Desktop. From the repository folder (PowerShell):

```powershell
Copy-Item .env.example .env   # first time only; dummy development values
docker compose -f compose.dev.yml up -d --build --wait
docker compose -f compose.dev.yml exec app alembic upgrade head
docker compose -f compose.dev.yml exec app python -m app.seed apply
```

Open <http://127.0.0.1:8000>. Stop with `docker compose -f compose.dev.yml down` (your data is kept). The stylesheet is built into the image, so rebuild after changing templates or styles.

For the admin panel, create the local account (you need an authenticator app), then open <http://localhost:8000/admin>:

```powershell
docker compose -f compose.dev.yml exec app python -m app.admin setup
```

## Develop and check

Needs [uv](https://docs.astral.sh/uv/) and Python 3.13. CI runs all of this.

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest                      # disposable portfolio_test database from compose.dev.yml
bash scripts/smoke_dev.sh          # dev stack smoke test (stop your own dev stack first)
bash scripts/smoke_image.sh        # the image as shipped
python scripts/acceptance.py       # account setup, login, every editable field, pictures, retention
bash scripts/rehearse_deploy.sh    # deploy, rollback, restore (committed code only, about 10 minutes)
```

Tests connect only to `TEST_DATABASE_URL`, and only if the database name contains `_test`.

Content seeding ([decision 0002](docs/decisions/0002-seed-and-content-identity.md)): `python -m app.seed apply` never changes existing content; `python -m app.seed replace --yes` overwrites the fields `content/seed.yaml` states. `python -m app.release` fails while the site is not fit for a public release.

## Documentation
- [Admin runbook](docs/admin-runbook.md): setup, first content, recovery
- [Infrastructure contract](docs/infra-handoff.md): server requirements, backup, qualification
- [Deploying and rolling back](ROLLBACK.md)
- [Launch plan](docs/launch-plan.md), [progress and release blockers](docs/phase-1.md), [requirements](docs/requirements.md)
- [Decisions](docs/decisions/), [review findings](docs/reviews/m1.4-remediation.md), [contributor and agent instructions](CLAUDE.md)
