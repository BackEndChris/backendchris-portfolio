# 0002: Content identity and non-destructive seeding

**Status:** accepted for M1.2 (owner review at the milestone gate), 2026-12-09

## Context
Content is seeded from YAML until the admin panel exists, and later edits must survive re-seeding.

## Decision
- Slots, projects and settings have natural keys; skills, experience and education carry a nullable unique `seed_key` (NULL for rows not from the seed).
- `seed_record` remembers every item the seed has handled. `apply` inserts only items that are neither recorded nor present, so edits are kept and deletions stay deleted.
- `replace --yes` is the only operation that overwrites. It affects only rows named in the file and never deletes.
- One transaction per run, guarded by a PostgreSQL advisory lock.

## Why
Matching on editable text (title, name) would duplicate a row after a rename; matching on "row is missing" would resurrect deleted content.

## Alternatives considered
Seeding inside an Alembic data migration (runs once, mixes content with schema); "insert if table empty" (cannot add new items later).

## Consequences
Removing an item from the YAML does not remove it from the database. A slug (project primary key) should be treated as permanent.

## Amendment, 2026-12-10
`replace --yes` writes only the fields an item states in the file; omitted fields keep their value. `--only entity:key` limits a run to chosen items. Duplicate keys in the YAML are rejected. `replace` still restores a listed item that was deleted. The placeholder check moved to `python -m app.release` (decision 0004).
