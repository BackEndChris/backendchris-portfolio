# 0001: Phase 1 technical choices

**Status:** accepted, 2026-12-09 (owner decisions D3–D5)

## Decision
- Synchronous SQLAlchemy 2.0 with psycopg 3 and plain `def` routes.
- Tailwind via the official standalone CLI, pinned and checksum-verified; no Node toolchain.
- System font stack; no font files or third-party requests.
- Dependencies are added in the milestone that first uses them.

## Why
- Server-rendered pages gain nothing from async; sync is simpler to write, test and debug.
- A JS toolchain (node_modules, second lockfile) is unnecessary when Tailwind is only a build-time CSS generator; a checksum guards the downloaded binary.
- System fonts are fastest and need no third-party requests, which keeps the site cookie- and tracker-free.

## Alternatives considered
Async SQLAlchemy (revisit for Phase 5 demo HTTP clients, which use httpx); Tailwind via npm; self-hosted web font (Inter).

## Consequences
Blocking DB calls run in FastAPI's threadpool; acceptable at this traffic. If async is needed later, amend this record.
