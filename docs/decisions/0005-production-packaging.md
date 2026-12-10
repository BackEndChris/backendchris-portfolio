# 0005: Production packaging, deployment and rollback

**Status:** accepted with M1.5, 2026-12-10

## Decision
- Images are built from `git archive` of one commit, tagged and labelled with its full SHA, with base images pinned by digest. A tag is never rebuilt.
- Reproducibility means: two builds of one commit contain byte-identical application and dependency files (`/srv/app`, `/opt/venv`, without `.pyc`). It does not mean identical image digests (timestamps and metadata differ). A rebuilt image is equivalent, not the same artefact; rollback therefore reuses the kept image.
- A script on the server (`scripts/deploy.sh`) backs up, migrates, switches, verifies and restores. No orchestrator and no push-based CD yet.
- Rollback switches images only. Migrations may only add or widen.
- A restore never drops the live database: the dump is loaded beside it and the two are renamed in one transaction.
- The database volume is created outside Compose. The app uses its own non-superuser role, which owns the database.
- The app container is read-only without capabilities.
- The app sets CSP and cache headers; Caddy sets TLS and HSTS.

## Why
One server and one app do not justify more machinery; a script can be read and rehearsed. An automatic downgrade could destroy content edited since the release.

## Alternatives considered
Alembic downgrade on rollback (data loss); a second container for zero-downtime switching (needs proxy changes in Infra for a few seconds' benefit); one database user (the superuser password would be in the app).

## Consequences
A few seconds of unavailability per switch. The app role can still alter its own schema, because it runs the migrations. Changing the base images or the Postgres major version is a deliberate edit.
