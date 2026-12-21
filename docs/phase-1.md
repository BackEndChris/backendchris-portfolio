# Phase 1: Portfolio application (local development)

Status: **M1.0–M1.5 closed for their locally and CI-verified scope (2026-12-10). Criteria that need the server are open.** Summary: `phase-1-handover.md`. Work moves to infrastructure next; the admin panel has not been started. The VPS `backendchris-prod-01` is acquired but not qualified for production; nothing is deployed.

**No public release before the admin panel works** (owner decision 2026-12-10, `decisions/0004`).

PRD exit criterion for this phase (amended 2026-12-10): deployment from `main` as SHA-tagged images is prepared and verified; `/health` and `/ready` pass; a failing deploy rolls back automatically; trusted-proxy settings, named volumes and resource limits are in place. The site is **not** launched publicly in this phase. Requirements snapshot: `requirements.md`.

Out of Phase 1: admin + TOTP, CV request flow, project demos, analytics, backups/monitoring (infra).

## Approved decisions (2026-12-09)
D1 temporary CV button links to `/contact` · D2 YAML seed, public info only · D3 sync SQLAlchemy + psycopg 3 · D4 pinned, checksum-verified standalone Tailwind CLI · D5 system fonts · D6 app-owned deploy/rollback tooling, infra owns server prerequisites (contract in `infra-handoff.md`, pending infra confirmation) · D7 milestone branches + PRs after bootstrap · D8 separate approval gates for GitHub push and GHCR publication · D9 repo-local noreply Git identity · D10 no LICENSE for now · D11 placeholders first; accurate case studies prepared in M1.3 with targeted repo inspection only when needed.

Amendments: milestone-aware checks (no vacuous checks as evidence); isolated disposable test databases; idempotent non-destructive seed; backward-compatible migrations verified by old-image rollback at M1.5; browser tests only when interactivity ships; sanitized requirements snapshot; no-cookie rule applies to Phase 1 public pages only; placeholders excluded from public production release; no GHCR auth for pulls unless necessary.

## Verification vocabulary
- **Verified locally**: command run, output observed.
- **Needs remote CI**: requires the repo to be published; mandatory before formal milestone closure.
- **Needs the VPS**: cannot be satisfied by local work.

## Milestones

| # | Milestone | Mandatory checks at this milestone |
|---|---|---|
| 1.0 | Repo bootstrap | Gitleaks full history; `uv lock --check`; CI workflow present |
| 1.1 | App skeleton + Docker | + ruff, pytest (collected > 0), `docker compose -f compose.dev.yml config -q`, container healthy, `/ready` 503 when DB down |
| 1.2 | Data model, migrations, seed | + Alembic upgrade/downgrade/no-drift test, seed idempotence tests (second run changes nothing; edited rows preserved), test-DB isolation guard test |
| 1.3 | Public pages + design | + route tests asserting real content, 375 px layout check, Tailwind build with checksum verification; accurate case-study content |
| 1.4 | SEO, privacy, quality | + meta/OG/sitemap/robots tests, no `Set-Cookie` and no third-party requests on public pages, Lighthouse mobile ≥ 90 recorded |
| 1.5 | Production-shaped packaging, deploy/rollback (no public launch) | + `docker compose config -q` (prod), no published ports, resource limits via `docker inspect`, volume survives `down`/`up`, SHA-tagged build (no push), `deploy.sh` auto-rollback rehearsal, **rollback to previous image verified against migrated schema**, `ROLLBACK.md` with limits and recovery |

### M1.0 acceptance criteria
1. `backendchris-portfolio` is an independent Git repo (branch `main`), separate from `backendchris-infra`; repo-local noreply identity set; global config untouched.
2. `.gitignore`/`.gitattributes` exclude secrets, env files, caches, built CSS; no secrets in history.
3. `CLAUDE.md`, `README.md`, `docs/phase-1.md`, `docs/requirements.md`, `docs/infra-handoff.md`, `docs/decisions/` exist.
4. `uv` project (Python 3.13) with committed lockfile; `uv lock --check` passes. No runtime dependencies yet.
5. CI workflow runs Gitleaks (full history) and `uv lock --check` only; it adds no checks for components that don't exist yet.
6. Gitleaks passes locally on the full history.
7. Focused local commits; nothing pushed.

### M1.0 results
See bottom section "Results log".

## Public release blockers
Every item blocks a public release. `python -m app.release` covers only the first.

### Content and function
- [ ] `python -m app.release` exits 0 on the production database (pages rendered as production would, mandatory content present, no placeholder values)
- [ ] The authenticated admin panel and content management work **on the server** (`decisions/0004`; verified on development machines and CI at L4)
- [x] Unfinished features hidden or removed (L1: the CV button and section are gone)
- [ ] Remote CI green on the release commit
- [ ] The consolidated qualification of the launch candidate passes on the VPS (`infra-handoff.md`), including a login with a real authenticator app, and a restore of database and media
- [ ] Qualification data removed ("Reset after private qualification") and the real account set up
- [ ] Real content entered and read through by the owner; challenges and lessons in the owner's words (`admin-runbook.md`)
- [ ] Infra's backup covers database and media, and its restore test has passed
- [ ] Owner approval for public deploy

### Facts only the owner can supply
Entered through the admin panel, never committed. The legal facts below are not held by the app (`decisions/0006`): Infra's Caddy serves the real `/impressum` and `/datenschutz` from files outside this repository. Only the contact address is a content slot.
- [ ] Public contact address (`contact_email`) and the provider of that mailbox.
- [ ] For the real Impressum and Datenschutz files on the server (Infra): controller name and postal address (a username alone is unlikely to be enough, which conflicts with the wish to publish only `BackEndChris`), privacy contact, hosting provider and server location, other processors, how long contact messages are kept, who receives them, whether providing data is required, publication date. Log retention is 14 days (Infra's journald setting).

### Legal and production verification (Germany)
Not legal advice; the owner decides, preferably with a legal check.
- [ ] The real `/datenschutz` checked for completeness against Art. 13 GDPR, including legal bases and the retention, recipient and provision statements, and against the facts list in `infra-handoff.md` ("Legal pages").
- [ ] Impressum: whether § 5 DDG or § 18(1) MStV apply to a job-search portfolio (both would mean publishing name and address). No Impressum page exists yet.
- [ ] Legal pages: decided 2026-12-12 (`decisions/0006`): Caddy serves `/impressum` and `/datenschutz`, the footer links to both, `/privacy` redirects. Still open: the real files exist on the server, public mode never serves the fictional ones, and the route contract is verified behind real Caddy (`infra-handoff.md`, "Legal pages").
- [ ] Data processing agreement with the host and any other processor (Art. 28 GDPR).
- [ ] Cloudflare's role (DNS only, or proxying visitor traffic) and any transfer outside the EU.
- [ ] Retention actually enforced on the server: Infra's journald setting keeps the app's log 14 days (their decision 0006); Caddy writes no access log. Verify both there and state the period in the real `/datenschutz`.
- [x] The language of the legal pages: German and English pages (decision 0012). German footer labels "Impressum" and "Datenschutz" on `/de` pages, "Legal notice" and "Privacy policy" on English pages.
- [ ] `/datenschutz` re-read against what production really does, and updated before CV requests go live.

## Future requirements (recorded, not built)
| Requirement | Where |
|---|---|
| Media persistence: upload volume and serving route; photo and share image currently accept only `/static/` paths | Admin panel (PRD phase 3), media upload |
| Photo and share-image file existence: reject or report a stored path with no file, on upload and in `python -m app.release` | Admin panel (3), media upload |
| Automated browser layout regression tests (hero with and without photo, project grid at 1–7 projects, phone to desktop widths). Not before then: `CLAUDE.md` adds browser tests with the first interactive behaviour | Admin panel (3), the first interactive milestone |
| Content-slot definitions: one list of keys, labels, types and which are mandatory (starts from `REQUIRED_SLOTS`) | Admin panel (3) |
| Certification table and its management | Admin panel (3) |
| Skill category ordering (now alphabetical) | Admin panel (3) |
| Project screenshots (`project.image` is stored, not shown) | Admin panel (3) |
| API documentation links (`project.docs_url` is stored, not shown) | Cancelled 2026-12-17 (no hosted project APIs); the unused column is proposed for the optional video link (decision 0011) |
| Demos at `/projects/{slug}/demo` and their links (`project.demo_path`) | Cancelled 2026-12-17 for the Pokémon API and RouteWise; the unused `demo_path` column stays (removing it would break rollback compatibility) |
| Verify the combined response headers over HTTPS on the real server (app side done in M1.5) | VPS; revise the policy before the admin panel |
| Image publication and a CI deploy workflow | Needs owner approval; before or with the first VPS deployment |

## Publication requirements (outstanding)
- GitHub push to `https://github.com/BackEndChris/backendchris-portfolio` requires owner approval. Remote CI result must then be read and recorded before M1.0 is formally closed.
- GHCR publication: separate approval; not before the first deploy. Package visibility to be public so pulls need no auth.
- No LICENSE (D10) means default copyright applies although the repo will be public; revisit before launch.

## Deviations and notes
- 2026-12-09: ruff/pytest are not installed in M1.0 (no Python code yet); added in M1.1 with their first use.

## Results log

### M1.0 (2026-12-09) — verified locally
- Repo initialised independently at `backendchris-portfolio/`, branch `main`; `git remote -v` empty (nothing published).
- Repo-local identity `BackEndChris <304614883+BackEndChris@users.noreply.github.com>` on all 3 commits (`git log`); global config not modified.
- `uv lock --check`: exit 0.
- Gitleaks v8.28.0, full history via Docker: "3 commits scanned, no leaks found" (exit 0; scanned before this results commit).
- Files present: CLAUDE.md, README.md, docs/{phase-1,requirements,infra-handoff}.md, docs/decisions/0001, pyproject.toml, uv.lock, .gitignore, .gitattributes, .github/workflows/ci.yml.

### M1.0 — NOT verified
- CI workflow has never run (needs publication). Its YAML is unvalidated beyond being written; pinned action versions `checkout@v4` and `setup-uv@v6` are unconfirmed until the first remote run.
- Formal closure of M1.0 requires publication approval, then reading the remote CI result.

### M1.0 — remote CI (2026-12-09)
- Pushed `main` (4 commits) to GitHub after owner approval. Workflow run on `85803bc` (rewritten to `ce72db2` on 2026-12-09 when automatic AI attribution was removed from history; identical tree, run is evidence for the original commit): **completed, success** (secret scan + lockfile check), https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48321479928. Action versions `checkout@v4` and `setup-uv@v6` resolved and ran.
- M1.0 formally closed. GHCR remains unpublished.

## M1.1 — Application skeleton and Docker (branch `m1.1-app-skeleton`)

### Acceptance criteria
1. Typed settings from the environment; `DATABASE_URL` has no default; invalid `APP_ENV` rejected.
2. `GET /health` is 200 without touching the database; `GET /ready` is 200 when the database answers `SELECT 1` and 503 (no error details) otherwise.
3. No public API docs/OpenAPI exposed by the portfolio.
4. Image builds, runs as non-root, contains no dev tools, reports Docker-healthy; dev stack starts with `compose.dev.yml`.
5. Database tests use only a disposable database whose name contains `_test`; the guard is itself tested.
6. ruff, pytest (15 collected, none skipped), `compose config -q`, container smoke test, Gitleaks all pass locally.
7. CI covers lint, tests (Postgres service) and container smoke.

### Results — verified locally (2026-12-09)
- Pre-checks: `main` = `origin/main` = `77055d7`, CI run on `77055d7` completed/success, 0 attribution lines in history, global hooks and attribution settings present.
- `uv lock --check`: rc 0. `ruff check`: "All checks passed!". `ruff format --check`: "16 files already formatted".
- `uv run pytest`: **15 passed**, 1 warning (Starlette deprecation about `httpx`; see notes). Covers settings, the `_test` guard (6 refusal cases + 1 accept), `/health`, `/ready` up and down, no docs endpoints. Run against the dev Postgres container; the tests created and used only `portfolio_test` (`portfolio_dev` and `portfolio_test` both exist; the tests never connect to `portfolio_dev`).
- `docker compose -f compose.dev.yml config -q`: rc 0.
- `bash scripts/smoke_dev.sh` (clean throwaway project): PASS healthy stack (/health 200, /ready 200); PASS non-root uid 10001; PASS DB stopped (/health 200, /ready 503); PASS DB restarted (/ready 200); rc 0.
- Production default `CMD` (with `--proxy-headers --forwarded-allow-ips 172.30.0.2`) starts and serves `/health` 200 (and `/ready` 503 with an unreachable DB) when run standalone; runtime image has no `uv` and no `pytest`.
- Gitleaks v8.28.0, 10 commits: no leaks.
- New commits (`77055d7..HEAD`): 0 attribution lines; identity `BackEndChris <304614883+…@users.noreply.github.com>`.

### Needs remote CI (not verified)
- The extended `ci.yml` (jobs `repo-hygiene`, `lint-and-test`, `container-smoke`) has never run. The `container-smoke` job relies on `docker compose up --wait` and ports 8000/5433 being free on the GitHub runner; unconfirmed. Branch is **not pushed**; publication needs owner approval, then CI must be read before M1.1 is formally closed.

### Needs the VPS
- Nothing in M1.1 depends on it. Trusted-proxy behaviour is only configured (CMD flags), not verified; that stays open for M1.5/VPS.

### Notes and deviations
- `--factory app.main:create_app` is used instead of a module-level `app`, so importing the app never requires environment variables.
- Dev Postgres is published on host port 5433 (not 5432) to avoid clashing with a local Postgres; both ports bind to 127.0.0.1 only.
- Postgres 18 images keep data under `/var/lib/postgresql`; the named volume mounts there.
- Pins chosen after checking Docker Hub: `python:3.13.18-slim-bookworm`, `postgres:18.7-bookworm`, `uv 0.13.6`. Digest pinning not used.
- Starlette warns that `httpx` in `TestClient` is deprecated in favour of `httpx2`. Left as is (not approved dependency change); revisit if it becomes an error.
- The `tests/` and docs are excluded from the image via `.dockerignore`.
- Jinja2 was not added: first used in M1.3.

### M1.1 — remote CI (2026-12-09)
- PR #1 (`m1.1-app-skeleton` → `main`). Workflow run [48367582864](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48367582864) on `d9ebde3`: `repo-hygiene`, `lint-and-test`, `container-smoke` all **success**. The container-smoke job's `--wait` and port assumptions held on the GitHub runner.
- No automatic attribution in the PR's commits, title or description (checked after the run).
- Merge awaits owner approval; M1.1 closes formally after the merge commit's CI on `main` is read.

### M1.1 — closed (2026-12-09)
- PR #1 merged into `main` with owner approval: merge commit `fcfcc59`.
- CI on `main` for `fcfcc59`: [run 48373495132](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48373495132), `repo-hygiene`, `lint-and-test`, `container-smoke` all success.
- No automatic attribution in the merge commit or `main` history.

## M1.2 — Data model, migrations and seed (branch `m1.2-data-model`)

### Acceptance criteria (defined before implementation)
1. SQLAlchemy 2.0 models for `content_slot`, `skill`, `experience`, `education`, `project`, `setting`, plus `seed_record` (seed bookkeeping). Admin and CV tables stay deferred.
2. The database itself enforces integrity: not-blank text, key/slug formats, non-negative sort order, end date not before start date, `https://` external links, uniqueness. Each constraint has a test that violates it.
3. Alembic initial migration: applies to an empty database, downgrades to empty, re-applies; no drift between models and migrated schema; constraint names match.
4. Seed is atomic, validated and idempotent: a second run changes nothing; edited rows are preserved; deleted seeded rows are not resurrected; admin-created rows are never touched. Replacing content needs the separate `replace --yes` operation.
5. Test isolation: tests run only against a `_test` database, verified both on the URL (no overriding query parameters) and by the connected server's `current_database()` before any destructive statement; the dev database is never touched.
6. Placeholders are marked `[PLACEHOLDER]` and a command detects them (release gate).
7. Image includes migrations and seed content; migrate and seed work inside the container; ruff, pytest, compose config, smoke test, Gitleaks and CI pass.

### Results — verified locally (2026-12-09)
- `uv lock --check` rc 0; `ruff check` "All checks passed!"; `ruff format --check` "24 files already formatted".
- `uv run pytest`: **66 passed**, none skipped, 1 warning (Starlette/`httpx`, unchanged from M1.1). Includes: migration upgrade/downgrade/upgrade, model-migration drift (types and server defaults), constraint-name parity, one violation test per check/unique constraint (26, plus a completeness test), seed idempotence/edit/deletion/atomicity/CLI tests, both test-database guards.
- After the test runs the dev database `portfolio_dev` still had 0 tables (never touched).
- `docker compose -f compose.dev.yml config -q` rc 0.
- `bash scripts/smoke_dev.sh` rc 0: migrations applied in the container; seed first run inserted 8, second run inserted 0 / replaced 0 / unchanged 8; health, readiness, non-root and DB outage/recovery checks as in M1.1.

### Needs remote CI (not verified)
- Branch not pushed; CI has not run on M1.2.

### Needs the VPS
- Running migrations as part of a deploy, and old-image rollback against a migrated schema, are M1.5 work.

### Notes and deviations
- `seed_key` columns and a `seed_record` table are additions to the PRD data model (decision 0002).
- Experience and education seed lists are empty rather than containing invented dates and employers.
- No `check-placeholders` gate in CI: placeholders are expected during Phase 1; the command is for the release checklist.
- `/ready` still checks database reachability only, not the migration revision.
- Migrations are run explicitly (`alembic upgrade head`), never automatically at app start.

### M1.2 — remote CI (2026-12-09)
- PR #2 (`m1.2-data-model` → `main`). [Run 48376850135](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48376850135) on `a982066`: `repo-hygiene` (19 commits scanned, no leaks), `lint-and-test` (66 passed), `container-smoke` (all PASS lines, seed second run inserted 0) — success.
- Supersedes "not pushed / CI has not run" above. Merge awaits owner approval.

### M1.2 — closed (2026-12-09)
- PR #2 merged into `main` with owner approval: merge commit `b4035ab`.
- CI on `main` for `b4035ab`: [run 48377323691](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48377323691), `repo-hygiene`, `lint-and-test`, `container-smoke` all success.
- No automatic attribution in the merge commit or `main` history.

## M1.3 — Public pages and design (branch `m1.3-public-pages`)

### Acceptance criteria (defined before implementation)
1. `/`, `/about`, `/projects`, `/projects/{slug}`, `/contact` are server-rendered from the database; editing a row changes the page without a rebuild. Friendly 404, 500 and 503 (database down) pages.
2. "Request my CV" is visible on every page, including error pages, and links to `/contact`, which says requests open soon. No unfinished feature is presented as working (no "Try it live").
3. A project with case-study content has a detail page with all PRD sections; a card-only project (LARP Finance) has none and links out only when `external_url` is set.
4. Tailwind is built by a pinned standalone CLI whose SHA-256 is verified before use, locally and in the image. No Node, no third-party requests, no cookies; text is HTML-escaped; stored URLs are only linked when `https://`.
5. Design follows the owner's reference image as described in `decisions/0003-visual-design.md` (revised 2026-12-09; replaces the 720 px single column). No horizontal scroll at 375, 768 or 1280 px on any page.
6. Pokemon API and RouteWise case studies state only what their repositories show; experience-based sections stay marked `[PLACEHOLDER]` for the owner.
7. Route tests assert real content; ruff, pytest, compose config, container smoke (pages and CSS), Gitleaks and CI pass.

### Results — verified locally (2026-12-09)
- `uv lock --check` rc 0; ruff check and format clean; `uv run pytest`: **89 passed**, 1 warning (Starlette/`httpx`). On this Windows machine pytest's default temp folder is not accessible, so `--basetemp` pointed at a scratch folder; no project setting changed.
- `compose config -q` rc 0; `scripts/smoke_dev.sh` rc 0, including public pages 200, seeded content shown and the built stylesheet served.
- Headless Chrome, 7 pages at 1280 px and 375 px (mobile emulation): `scrollWidth` equals the viewport on all 14 views; content column 720 px on desktop; computed body font `system-ui`; no request left `127.0.0.1`. Screenshots reviewed by eye.
- Case-study text for Pokémon API and RouteWise was written from a read-only, shallow clone of both repositories; neither was modified and no code was run.

### Needs the owner
- Visual and usability review (required before merge).
- Real text for headline, intro, bio, email, LinkedIn, skills, experience, education, photo; "Challenges" and "Lessons learned" for both case studies.
- RouteWise is a private repository: no source link is shown, and its case study describes its design publicly. Confirm that is acceptable.

### Notes and deviations
- Added dependency: `jinja2` (approved stack). HTMX is still not included: nothing is interactive yet.
- No photo yet; the home page shows one when the `photo` slot is set to a `/static/` path.
- Meta description, Open Graph, sitemap, robots and the privacy page are M1.4.

### M1.3 — remote CI (2026-12-09)
- PR #3 (`m1.3-public-pages` → `main`), [run 48378922012](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48378922012): `repo-hygiene`, `lint-and-test`, `container-smoke` success.
- Merge awaits the owner's visual review and approval.

### M1.3 — design revision (2026-12-09)
The owner set a reference image as the official visual target (`decisions/0003-visual-design.md`), replacing the 720 px column. The PRD, `CLAUDE.md` and `requirements.md` were updated; the PRD now lists every item the Phase 3 admin panel must manage, including certifications and media persistence.

**Verified locally:** ruff clean; `uv run pytest` **92 passed**, 1 warning; `uv lock --check` and `compose config -q` rc 0; `scripts/smoke_dev.sh` rc 0 (the dev stack must be stopped first, as both use ports 8000 and 5433). Headless Chrome, 7 pages at 1280, 768 and 375 px: no horizontal scroll on any of 21 views, no external requests.

**Reference comparison:** the image arrived after the first pass. The home page was rebuilt to match it (role label, headline as the main heading, photo caption, plain project columns, wider container, footer) and compared at 1448 px; differences are listed in decision 0003. New content slots: `role`, `projects_intro`. Verified after the rebuild: `uv run pytest` **93 passed**; `smoke_dev.sh` rc 0; 28 views (1448, 1280, 768, 375 px) without horizontal scroll or external requests.

**Open:** owner visual approval is still required before merge. A certifications section on About arrives with its table (Phase 3).

### M1.3 — closed (2026-12-09)
- Owner reviewed the site and approved the merge. PR #3 merged into `main`: merge commit `2d3def1`.
- CI on `main` for `2d3def1`: [run 48409725694](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48409725694), `repo-hygiene`, `lint-and-test`, `container-smoke` all success.
- No automatic attribution in the merge commit or `main` history.
- Still placeholders (release checklist): photo, headline, introduction, projects introduction, biography, email, LinkedIn, skills, experience, education, case-study challenges and lessons.

## M1.4 — SEO, privacy, quality (branch `m1.4-seo-privacy`)

### Acceptance criteria (defined before implementation)
1. Every public page has a title, meta description, canonical URL and Open Graph tags (type, site name, title, description, URL, image with size and alt). Absolute URLs come from the `SITE_URL` setting, never from the request's `Host` header. Production refuses to start without an `https://` `SITE_URL`.
2. SEO text and the share image can be overridden by data (content slots), so the Phase 3 admin panel can manage them without a code change; defaults are built from existing content. Error pages are `noindex`.
3. `/sitemap.xml` lists exactly the public pages and case studies; `/robots.txt` points to it.
4. `/privacy` describes only what is implemented; owner- and production-specific facts are marked `[PLACEHOLDER]` data. It is linked from every page.
5. No cookies, analytics, external fonts or third-party requests; the approved design is unchanged apart from a footer link.
6. Lighthouse mobile: performance, accessibility, best practices and SEO each at least 90, recorded with the test conditions.
7. Tests, ruff, lockfile, compose config, container smoke, layout check, Gitleaks and CI pass.

### Results — verified locally (2026-12-09)
- `uv run pytest`: **113 passed**, 1 warning (Starlette/`httpx`). ruff, `uv lock --check`, `compose config -q` clean; `scripts/smoke_dev.sh` rc 0, including `/privacy`, `/robots.txt`, `/sitemap.xml` and the share image.
- Headless Chrome, 8 pages at 375, 768, 1280 and 1448 px: no horizontal scroll on any of 32 views, no external requests.

**Lighthouse 13.7.0**, mobile preset (412 x 823 at 1.75x, simulated throttling: 150 ms RTT, about 1.6 Mbit/s, 4x CPU slowdown), headless Chrome 158 on Windows 10, against the local development container (`uvicorn --reload`, no TLS, proxy or compression). Run from a temporary folder; not a project dependency.

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| `/` (3 runs) | 100 | 100 | 100 | 100 |
| `/about` | 100 | 100 | 100 | 100 |
| `/projects` | 100 | 100 | 100 | 100 |
| `/projects/pokemon` | 100 | 100 | 100 | 100 |
| `/projects/routewise` | 100 | 100 | 100 | 100 |
| `/contact` | 100 | 100 | 100 | 100 |
| `/privacy` | 100 | 100 | 100 | 100 |

Home: first and largest contentful paint 1.0 s, total blocking time 0 ms, layout shift 0. Advisory insights remain on caching headers and the render-blocking stylesheet. Content is placeholder text and there is no photo, so scores must be re-measured with real content.

### Needs the VPS or a public URL (pending)
- Lighthouse over HTTPS through Caddy, with real content.
- LinkedIn link preview; submission to Google Search Console.
- `SITE_URL` set on the server; canonical, sitemap and share-image URLs resolving there.

### Notes and deviations
- New required production variable `SITE_URL` (see `infra-handoff.md`).
- SEO overrides are content slots (`seo_<page>_title`, `seo_<page>_description`, `seo_image`; case studies `seo_project_<slug>_...`); none are seeded, so defaults come from content.
- The share image is a committed static card with the name and role; changing those does not redraw it (the admin panel can replace it through `seo_image`).
- No automatic Impressum: see the confirmation list above.

### M1.4 — remote CI (2026-12-09)
- PR #4, [run 48411601433](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48411601433) on `ab4eb2b`: `repo-hygiene`, `lint-and-test`, `container-smoke` success. The owner then asked for a cumulative review instead of merging.

### M1.4 — review remediation (2026-12-10)
Findings, fixes, evidence and the follow-up review: `reviews/m1.4-remediation.md`. Earlier M1.2–M1.4 smoke results ran with source mounted over the image; `scripts/smoke_image.sh` now tests the image as built.

**M1.5 must also:** provide `SITE_URL` to the app and migration commands; gate deploys on `/ready`; keep `/health` as the container health check; rehearse rollback to the previous image on the migrated schema.

### M1.4 — final verification (2026-12-10)
- **No-photo hero:** in production without a photo, the text uses two columns from 1024 px. Screenshots of the photo and development-placeholder layouts at 375, 768, 1024 and 1448 px were byte-identical before and after.
- **Assets:** `tests/test_assets.py` covers serving without a built stylesheet; `scripts/smoke_image.sh` checks the shipped CSS, its content type and version hash, and 404s.
- **Lighthouse 13.7.0**, same conditions as the M1.4 run (mobile preset, simulated throttling, headless Chrome 158 on Windows 10, local development container): performance, accessibility, best practices and SEO **100** on all seven pages (home three times). Home: first and largest contentful paint 0.9 s, total blocking time 0 ms, layout shift 0. Additionally against the production image (not part of the original conditions): home without photo and About, 100 in all four. Placeholder content, no photo, no TLS; HTTPS measurements remain pending.
- `uv run pytest`: 191 passed, 1 warning.

### M1.4 — closed (2026-12-10)
- Branch protection applied to `main` with owner approval (`branch-protection.md`).
- PR #4 merged with owner approval through the protection, without an administrator bypass: merge commit `8018c1a`.
- CI on `main` for `8018c1a`: [run 48540971539](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48540971539), `repo-hygiene` (39 commits scanned, no leaks), `lint-and-test` (191 passed), `container-smoke` (all PASS) — success.
- No automatic attribution in the merge commit or `main` history.
- Open: public release blockers and future requirements above. Security and cache headers are due in M1.5.

## M1.5 — Production packaging, deploy and rollback (branch `m1.5-packaging`)
Server `backendchris-prod-01` (Hetzner CX23, Nuremberg) was acquired on 2026-12-10. Infra configures and hardens it; it is **not** assumed ready. No public launch, registry publication, DNS change or VPS deployment in this milestone.

### Acceptance criteria (defined before implementation)
1. `compose.yml` publishes no ports, joins external network `web`, keeps the database on a private network and a named volume that `down -v` cannot delete, and sets memory, CPU and process limits. The app runs non-root with a read-only filesystem and no capabilities, and connects as a database role that is not a superuser.
2. Images are tagged and labelled with the full commit SHA, built from committed content only with base images pinned by digest. Two uncached builds of one commit contain identical application and dependency files (identical image digests are not promised).
3. `scripts/deploy.sh` refuses unsafe input before changing anything (bad tag, missing configuration or network, unexpected empty database, unavailable rollback image, concurrent run), backs up, migrates, switches, verifies `/ready` and key pages, and restores the previous image when verification fails or the run is interrupted.
4. Rollback never downgrades the database. The previous release's image serves on the new schema; a test rejects migrations that remove, narrow or newly require columns.
5. Deploy, rollback, container recreation and `down`/`up` preserve content, including edits and deletions made outside the seed. Deploys never run the seed after the first one.
6. The app sets a Content-Security-Policy and cache headers; the split with Caddy is documented and checked against Infra's Caddy snippet.
7. A rehearsal in disposable resources proves 3–6 including failure cases, locally and in CI.
8. `ROLLBACK.md` and `docs/infra-handoff.md` state everything the server must provide, and what only the VPS can verify.

Added at the acceptance review (2026-12-10), before implementing:

9. Restoring a dump never destroys the live database: the dump is loaded beside it, checked against the running release (older schemas are migrated, newer ones accepted only if that release can serve them) and swapped in atomically; failure or interruption leaves or puts back the previous data. Rehearsed in each case.
10. A lost terminal or SSH session does not abort a deploy or its recovery.

### Results — verified locally (2026-12-10)
- `uv lock --check`, ruff check and format clean; `uv run pytest`: **218 passed**, 1 warning (Starlette/`httpx`); Gitleaks full history: no leaks; `scripts/smoke_image.sh`: all PASS.
- Production `compose.yml` valid with the example environment file.
- `scripts/check_reproducible.sh`: two uncached builds of one commit contain the same 1216 application and dependency files. Their image digests differ (scope below).
- `scripts/rehearse_deploy.sh`: all cases pass (refusals, failed first deploy, first deploy behind Caddy 2.10.2, limits and privileges, preserved edits, trusted proxy, failed migration, crashing / not-ready / broken-page releases, interruption, concurrent run, rollback across a newer schema, failed restore, `down -v`, restore from a dump).
- Headless browser: the page is styled under the new Content-Security-Policy, no console errors (development stack).
- Critical review and fixes: `reviews/m1.5-review.md`.

Criteria 1–6 and 8 are met locally; 7 also needs the CI run.

### Needs remote CI
- The rehearsal and reproducibility steps added to `container-smoke` have never run on a Linux runner.

### Needs the VPS
- Server prerequisites in `infra-handoff.md` (Infra's confirmation pending).
- First deploy and a rollback on `backendchris-prod-01`, including building the image there or publishing it.
- Visitor IP and response headers through the real Caddy over HTTPS (IPv4); Lighthouse over HTTPS.
- Behaviour after a server reboot, resource use under the limits, off-server backup and restore.

### Deviations and notes
- 2026-12-10: no CI deploy workflow yet (D6 expected one); it needs publication approval and server credentials. Deployment is by script on the server (`decisions/0005`, proposed).
- 2026-12-10: `deploy/rehearsal.Caddyfile` copies Infra's header snippet for testing only.

### Acceptance review (2026-12-10)
- First CI run on `b8cc18b`: [run 48558647908](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48558647908), all three jobs success, including every rehearsal case on Linux.
- Criteria 9 and 10 added and met locally; findings 9 and 10 in `reviews/m1.5-review.md`.
- The extended rehearsal passes locally (27 cases). Without each of three earlier fixes it fails at the matching case.
- CI result for the final head is recorded on the pull request.

### M1.5 — closed (2026-12-10)
- Accepted by the owner for its locally and CI-verified scope. Final PR head `1e0745f`: [run 48609228372](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48609228372), all three jobs success (rehearsal on Linux included).
- PR #5 merged with owner approval through the branch protection, without an administrator bypass: merge commit `ec2f1f3`, same tree as `1e0745f`.
- CI on `main` for `ec2f1f3`: [run 48611815786](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48611815786), `repo-hygiene` (51 commits scanned, no leaks), `lint-and-test` (218 passed), `container-smoke` (44 PASS lines, rehearsal passed) — success.
- No automatic attribution in the merge commit or `main` history. The older merge commit `fcfcc59` carries the owner's real name as author; the owner decided not to rewrite history.
- Open: everything under "Needs the VPS" above, and the restore limitations in `reviews/m1.5-review.md`.

### Infra model reconciliation (2026-12-11)
Infra's working model (root-owned `/srv/portfolio`, no Docker group, scripts as root with `sudo -H`, fictional data only) was reviewed against the scripts, compose file and docs: no conflict with the application or its scripts. Changes, all in tooling and documentation: `state/` and `backups/` are created mode 700; `deploy.sh` checks free disk before a deploy or restore (Infra's open request); the rehearsal runs against Caddy 2.11.9 with Infra's route structure and covers both new behaviours plus the documented reset after private qualification; the handoff, `ROLLBACK.md` and this file describe the root model. One conflict is open and needs an owner decision: the footer links to `/impressum` and `/datenschutz` that Infra expects (see "Legal and production verification"). Results of the rehearsal are in the pull request.

### Legal pages (2026-12-12, owner decision, `decisions/0006`)
Acceptance criteria: the footer of every page links `/impressum` and `/datenschutz`; `/privacy` answers 308 with `Location: /datenschutz` (GET and HEAD, also with a trailing slash); the app has no privacy template, no sitemap entry for it and no legal content slots, and `python -m app.release` no longer requires them; the route contract, the facts the notice must state and the rules for renewed live qualification are in `infra-handoff.md`; no live server change.

Deviations: the app alone returns 404 for the two legal pages (they exist only behind Caddy), so `deploy.sh`, the smoke scripts and the rehearsal no longer treat `/privacy` as a 200 page. `CLAUDE.md` and `requirements.md` now point to `/datenschutz` as the privacy notice. The M1.4 records above keep describing the earlier `/privacy` page.

Results are in the pull request.
