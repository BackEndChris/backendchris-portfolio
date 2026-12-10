# 0004: Public release gate and project addresses

**Status:** accepted, 2026-12-10 (owner decisions after the M1.0–M1.4 review)

## Decision
- **No public release until the authenticated admin panel and its content management work.** M1.5 may prepare and verify deployment and rollback tooling, without launching the site.
- Personal content is entered through the admin panel. Until then the repository and the database hold marked placeholders only. No interim CMS, and no private content file.
- Case studies stay at `/projects/{slug}`. `/projects/{slug}/demo` is reserved for interactive demos; the `demo_path` column only accepts that form.
- Release readiness is checked by rendering every public page as production would (`python -m app.release`).
- The shipped image runs as `APP_ENV=production` unless told otherwise.

## Why
- The only content route before the admin panel is the seed file in a public repository, which must not receive a real postal address or email.
- The PRD had demos at the same addresses as the case studies; search engines would have indexed one before it moved.
- Templates can print placeholders that no database row contains.

## Alternatives considered
A private seed file on the server (rejected: a temporary CMS); demos on `/projects/{slug}` with case studies moved (rejected: breaks existing addresses).

## Consequences
The first public launch moves after the admin panel phase. Checks that need the real server can still be rehearsed there without public access.
