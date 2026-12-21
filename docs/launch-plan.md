# Accelerated launch plan

**Outcome:** the first release went public on 2026-12-21. The text below is the plan and milestone record as written.

Owner decision, 2026-12-14: the site must be public much earlier than planned, so the admin panel starts now (the earlier "do not start the admin panel" instruction is superseded). Work runs independently of Infra's backup qualification. No live-server change and no public activation from this repository.

This plan reorders the PRD roadmap for the first release. It does not change the architecture, the security model or the release gate (`decisions/0004`): nothing is public before the admin panel works.

## What already exists (not rebuilt)
Home, About, Projects, case-study and Contact pages in the approved white-and-grey design (M1.3); SEO, sitemap, security headers, Lighthouse 100 locally (M1.4); production image, Compose file, deploy, rollback and restore (M1.5); legal-page routing (`decisions/0006`); release check `python -m app.release`.

## Launch scope (agreed with Infra, 2026-12-14)

**Mandatory for the first release**
- Admin panel with two-factor authentication.
- Editable profile, profile image, project descriptions and website content.
- The minimal white-and-grey design and a professional backend-developer presentation.
- Projects shown with description, GitHub repository link and technology stack.
- Responsive layout, accessibility and release validation.

**Deferred until after launch**
- CV requests (form, email, approval inbox, links, CSV export, settings page) and CV file upload.
- ~~Interactive project demos, Pokémon API and RouteWise integration.~~ **Cancelled, not deferred (2026-12-17, `decisions/0010`).** The Pokémon API and RouteWise **entries stay** as showcases: description, stack, a concise project page and the GitHub link; visitors are pointed to the repository for installation. LARP Finance is shown the same way: no project demonstration is hosted (2026-12-17, `decisions/0011`). Each project has an optional YouTube walkthrough link (migration `0006`, `video_url`, exact YouTube hosts, ordinary outbound link, hidden when empty, never required for launch or translated; `decisions/0011`). Verified locally: 460 tests, ruff clean.

**Also after launch** (not named in the agreement, proposed here): project screenshots, analytics, error tracking, CI deploy, publishing images to GHCR (needs separate approval).

**Unfinished features are hidden, not shown disabled.** The "Request my CV" button and section are removed until the flow works; `demo_path` and `docs_url` are not displayed.

## Milestones

One branch and pull request each. Merging needs owner approval.

### L1: Admin security foundation (branch `feat/admin-auth`)
Acceptance criteria:
1. `/admin` answers 404 unless `ADMIN_SECRET_KEY` is set and an account has been set up and confirmed with a code.
2. The account is created only by a command run on the machine (`python -m app.admin setup`); no web registration or password reset.
3. Login needs email, password and a TOTP or unused recovery code. A code works once. Failures give one message.
4. More than 5 attempts from one address within 15 minutes are refused (429).
5. Every admin page except the login page redirects to login without a valid session. A test walks all `/admin` routes, so later ones cannot be forgotten.
6. State-changing requests are refused from another origin, and, when logged in, without the session's CSRF token.
7. Session cookie: HttpOnly, Secure, SameSite=Strict, path `/admin`; ends after 1 hour idle or 12 hours. Logout ends it on the server.
8. Admin responses are not cached or indexed. Public pages still set no cookie.
9. Migration only adds tables; the previous image runs on the new schema.

### L2: Content management
Every text slot (from one list of keys, labels and required flags), skills with category order, experience, education, certifications, projects with case studies and ordering, contact links, SEO titles and descriptions. Validation with readable errors. Saved edits show on the public page at once.

Owner approval: L1–L4 roadmap and the deferrals, 2026-12-14; `python-multipart` and `Pillow` preapproved for L3, with dependency hygiene and security testing. The live drill is consolidated on the final launch candidate.

L2 notes: one generic validated form for all content; entries are ordered by a number (no drag and drop); a project's address cannot be changed after creation; `demo_path`, `docs_url` and `image` are kept but not offered. The legal privacy slots are no longer seeded, and the release check skips stored slots that no page reads.

L4 must re-verify authentication, session expiry, logout, recovery-code use, CSRF protection and rate limiting on the launch candidate, and upload validation.

### L3: Images
Upload, replace and remove the profile photo and share image: size limit, content check, re-encoding (strips metadata), a persistent media volume. Needs from Infra: the volume in backups, the request size limit, and requalification. 

L3 notes: `decisions/0008`. Also in this milestone, from Infra's review (2026-12-14): expired login attempts are deleted by the app itself (at start and hourly) and left out of dumps, and the handoff no longer says Caddy keeps an access log.

### L4: Launch readiness (branch `chore/launch-readiness`)
Acceptance criteria (the owner's list of 2026-12-14):
1. Authentication and authorization verified against the shipped image, including login with a TOTP code generated from the `otpauth` link the setup prints.
2. Every editable field reaches the public site; add, edit and delete work.
3. Picture upload, rejection, replacement, removal and persistence.
4. Login-attempt retention documented with its downtime limits.
5. Public and admin pages checked in a real browser at phone, tablet and desktop width; keyboard and contrast checks.
6. The release check covers the admin account; it fails on the seed and passes on complete made-up content.
7. README with screenshots, admin runbook, consolidated Infra handoff.
8. **Application readiness (made-up content) is reported separately from public-release readiness (real content).**

Results (verified locally; CI in the pull request):
- `scripts/acceptance.py` (new, also in CI): all 13 cases pass, 71 field values traced to public pages. Its TOTP codes come from its own RFC 6238 code reading the `otpauth` link, not from a phone app; **a login with a real authenticator app is part of the server qualification**.
- Headless Chrome 375/768/1280 px: 7 public and 14 admin pages, 63 page/width checks. No horizontal scroll, contrast below WCAG AA, missing label or name, heading skip, broken image or third-party request. Keyboard reaches every control with visible focus. Some text links are 21 px high; they are spaced apart, which WCAG 2.2 criterion 2.5.8 allows.
- Fixed: the release check did not require an admin account; a failed cleanup of login attempts waited an hour to retry; the two file inputs had the same label.
- Not done: screen-reader testing, other browser engines, real phones, Lighthouse on the new pages or over HTTPS.

### L5: English and German (branch `feat/i18n`; approved 2026-12-15, decision `decisions/0009`)

Acceptance criteria (written before implementing):
1. English addresses and pages are unchanged apart from the language switch and language metadata (diff of rendered English pages against `main`).
2. German pages exist at `/de`, `/de/about`, `/de/projects`, `/de/projects/<slug>`, `/de/contact`; `/de/` redirects to `/de`; `/de/impressum` and `/de/datenschutz` redirect to the unchanged German-only legal pages.
3. Every visitor-visible text (navigation, buttons, headings, labels, accessibility labels, empty states, error pages, dates, default titles and descriptions) is localised; the admin panel stays English.
4. Switching language keeps the page; a project without a German page leads to the German project list.
5. `lang`, `Content-Language`, canonical, reciprocal `hreflang` (with `x-default`) and `og:locale` are correct; the sitemap lists both languages with alternates.
6. Missing German: a text with English but no German is shown in English, marked `lang="en"`, and its German page is `noindex` and out of hreflang and sitemap. An entry with no German text at all is left out of the German site (a project page is a 404). Adding English content therefore never changes a published German page. Empty optional English fields need no German; a project or certificate title and search texts are optional German overrides.
7. Editing one language never changes or clears the other, in the panel or by the seed; German-only text is never shown.
8. Migration `0005` only adds NOT NULL columns with an empty default: the previous image runs on the new schema, all content, the admin account, sessions, media and identifiers are kept, rollback needs no downgrade.
9. The release check requires complete German (every gap listed by name) and renders every English and German page.
10. No cookies, language detection, third-party requests or new dependencies; same headers on `/de`.
11. Verified on isolated data only: upgrade from `8936d89` with edited content, rollback to it, redeploy, restore. The live database is not touched.

Results of L5 (verified locally; CI in pull request 13):
- Tests: 418 pass. `scripts/acceptance.py`: 15 cases, 122 field values (German ones included) traced to public pages; a new English-only project leaves every German page byte-identical until translated. `scripts/smoke_image.sh`: 9 PASS. gitleaks, `uv lock --check`, ruff clean.
- English pages compared with `main`: only the language switch, `og:locale`, a wrapping class on the navigation and the sitemap namespace differ.
- No false missing-translation warnings: the same text in both languages, shared fields (skill names, organisations, schools, links, email), empty optional fields and German overrides never produce a gap (`tests/test_bilingual.py`). Only blank German counts as missing.
- Partial pages: German page `noindex`, no hreflang on either language, absent from the sitemap, English parts marked `lang="en"`; pending entries are a German 404 and absent from German lists and sitemap (tests and the browser run on the kept acceptance stack).
- Headless Chrome 375/768/1280 px, 57 page/width checks plus keyboard walks on 19 pages: public German pages (home with 60-letter German words, about, projects, case study, partly translated case study, contact, 404), an English-only project, and the bilingual admin forms. No horizontal scroll, contrast failure, missing label, alt text or heading skip, broken image, or third-party request. The language switcher wraps to its own line at 375 px. Only finding: text links 21 px high, spaced apart, as in L4 (WCAG 2.2 criterion 2.5.8 allows). The keyboard walk reports fewer stops on the date forms because a date field takes several Tab presses, as in L4.
- Rollback: `scripts/rehearse_deploy.sh` now writes German text after the upgrade, rolls back to the previous release (the 8936d89 image in CI), checks it serves every English page and that German text and an English edit made meanwhile are intact, then redeploys the L5 release and checks both again (Needs remote CI; the local run is blocked while a Docker network named `web` holds 172.30.0.0/24).
- Not done: screen-reader testing, other browser engines, real phones.

### Base image digest refresh (branch `chore/refresh-base-image-digests`; approved 2026-12-20)
Acceptance criteria: only the two pinned digests change, keeping `python:3.13.18-slim-bookworm` and `postgres:18.7-bookworm`. Python `sha256:e7eb637a…` in `Dockerfile`; PostgreSQL `sha256:d010eedf…` in `compose.yml`. No application, schema, dependency or other configuration change. Infra scanned both digests and found the previously reported fixable Debian findings gone. Provenance: both tags on Docker Hub (`docker.io/library`) resolve to exactly these index digests; the images carry build provenance attestations. Verification (full suite, image and container smoke, existing-data and migration 0006 check on PostgreSQL, CI) is recorded in the pull request.

### Localized legal footer (branch `feat/localized-legal-links`; approved 2026-12-21, decision `decisions/0012`)
Acceptance criteria: the footer links `/legal-notice` and `/privacy-policy` with English labels on English pages and `/impressum` and `/datenschutz` with German labels on every `/de` page (also the German 404); `/privacy` redirects to `/privacy-policy`; `/de/impressum` and `/de/datenschutz` still redirect to the German pages; the app serves none of the four pages and lists none in the sitemap; no legal text, name or address in Git; no other behaviour change.

## Decisions and escalations
- Admin authentication: `decisions/0007`.
- New dependencies: `argon2-cffi` (L1, named by the PRD). L3 will need `python-multipart` (file uploads) and `Pillow` (re-encoding); approval is asked then.
- Owner inputs for release, unchanged: real content and the legal-page facts.

## Results
Recorded per milestone in its pull request and here when merged.
