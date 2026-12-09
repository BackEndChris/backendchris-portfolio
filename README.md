# backendchris-portfolio

Source of the personal portfolio site for `backendchris.dev`: FastAPI, Jinja2, HTMX, Tailwind and PostgreSQL, deployed with Docker Compose.

**Status:** early development (Phase 1, milestone 1.4: SEO, privacy and quality). Nothing is deployed yet.

## Open the website locally

Needs Docker Desktop running. From the repository folder (PowerShell):

```powershell
Copy-Item .env.example .env   # first time only; dummy development values
docker compose -f compose.dev.yml up -d --build --wait
docker compose -f compose.dev.yml exec app alembic upgrade head
docker compose -f compose.dev.yml exec app python -m app.seed apply
```

Then open <http://127.0.0.1:8000> in your browser. For a phone-sized view press F12, then Ctrl+Shift+M,
and choose a width of 375 px. Stop it with `docker compose -f compose.dev.yml down` (your data is kept).

The stylesheet is built into the image, so rebuild (`up -d --build`) after changing templates or styles.
After editing `content/seed.yaml`, existing rows only change with
`docker compose -f compose.dev.yml exec app python -m app.seed replace --yes`.

## Local development

Requires Docker, [uv](https://docs.astral.sh/uv/) and Python 3.13.

```
cp .env.example .env                              # dummy development values only
docker compose -f compose.dev.yml up -d --build   # app on http://127.0.0.1:8000, Postgres on 127.0.0.1:5433
curl http://127.0.0.1:8000/health                 # liveness
curl http://127.0.0.1:8000/ready                  # readiness (database reachable)
docker compose -f compose.dev.yml exec app alembic upgrade head    # create or update the schema
docker compose -f compose.dev.yml exec app python -m app.seed apply   # add missing content only

uv sync                                           # install dependencies
uv run ruff check . && uv run ruff format --check .
uv run pytest                                     # uses the disposable portfolio_test database
bash scripts/smoke_dev.sh                         # container smoke test (starts and removes its own stack)
```

Tests connect only to `TEST_DATABASE_URL`, and only if the database name contains `_test`.

Content seeding (see [docs/decisions/0002-seed-and-content-identity.md](docs/decisions/0002-seed-and-content-identity.md)):
`apply` never changes existing content; `python -m app.seed replace --yes` overwrites the rows named in
`content/seed.yaml`; `python -m app.seed check-placeholders` fails while placeholder text remains.

- Progress and acceptance criteria: [docs/phase-1.md](docs/phase-1.md)
- Requirements snapshot: [docs/requirements.md](docs/requirements.md)
- Infrastructure contract: [docs/infra-handoff.md](docs/infra-handoff.md)
- Contributor/agent instructions: [CLAUDE.md](CLAUDE.md)

The site's content is added from M1.2 onward; any placeholder content is clearly marked until real content replaces it.
