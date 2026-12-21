# 0006: Legal pages are served in front of the app

**Status:** accepted 2026-12-12 (owner decision); extended by 0012 (English legal pages and language-dependent footer links)

## Context
Infra's Caddy serves `/impressum` and `/datenschutz` itself, from files that differ between private qualification (fictional) and public mode (real). Until now the app also rendered its own `/privacy` from content slots, so two places could describe the same processing.

## Decision
- `/impressum` and `/datenschutz`, served by Caddy, are the canonical legal pages.
- Every page's footer links to both (`LEGAL_IMPRINT_PATH`, `LEGAL_PRIVACY_PATH` in `app/web.py`).
- `/privacy` stays as a permanent redirect (308, relative `Location: /datenschutz`) for old links. The app keeps no privacy notice, and the legal content slots (`legal_*`, `privacy_*`) no longer exist in the app or in the release gate.
- Fictional qualification text and real legal text live in different files on the server. The app holds neither.
- The route contract and the facts the notice must state about this app are in `docs/infra-handoff.md`, "Legal pages".

## Why
One owner of each legal fact removes the chance of contradictory notices. The notice describes server logs, retention and hosting, which are Infra's facts, not the app's. Keeping the text out of this repository also keeps real personal details out of Git.

## Alternatives considered
The app renders the pages and Caddy proxies them (keeps two code paths and still needs private and real data apart); keep `/privacy` as a second notice (two texts to keep identical).

## Consequences
- The app alone does not show the legal pages: `/impressum`, `/datenschutz` and, via the redirect, `/privacy` end in 404 in development and in the container smoke tests. They only work behind Caddy.
- `python -m app.release` can no longer see legal completeness. The release blockers in `docs/phase-1.md` and Infra's public-mode checks cover it.
- When the app starts processing data differently (forms, cookies, third parties, new logging), the facts list in `docs/infra-handoff.md` changes in the same PR and Infra must update the notice before that release goes live.
