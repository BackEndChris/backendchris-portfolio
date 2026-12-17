# CLAUDE.md

`backendchris-portfolio`: the personal portfolio at `backendchris.dev`. FastAPI + Jinja2 + HTMX + Tailwind + PostgreSQL; one repo, one deployment unit. Goal: help the owner get a backend software-engineering job; the site leads with backend work.

## Start of every session
Read `docs/launch-plan.md` (current milestone and launch scope) and, for release blockers, `docs/phase-1.md`. `docs/requirements.md` is the sanitized in-repo snapshot of requirements. The authoritative PRD is outside this repo: `C:\Projects_2\BackEndChris\Personal Portfolio Website — PRD & Roadmap.md`; if they differ, the external PRD wins and the snapshot is corrected. Read only what the milestone touches; do not re-read the whole codebase.

## Responsibility boundaries
- This repo owns the portfolio app: code, Dockerfile, `compose.yml`, CI, `deploy.sh`, `ROLLBACK.md`, tests.
- `backendchris-infra` (separate repo/conversation) owns server, networking, Caddy/HTTPS, monitoring, backups, DR. **Never modify, commit to or push it.** Needs from infra go into `docs/infra-handoff.md` for the owner to relay.
- Pokémon API and RouteWise are independent repos shown as portfolio showcases only (description, stack, GitHub link); their hosted demos are **cancelled** (`docs/decisions/0010`), so the portfolio has no server-side clients for them. LARP Finance is shown the same way. No hosted project demonstration is planned (`docs/decisions/0011`); each project has a GitHub link and an optional YouTube walkthrough link, never an embedded player.
- Planning/architecture come from the owner and ChatGPT; the owner has final approval on major decisions.

## Hard rules
- **Never** enter credentials or payment details; the owner does that. See "Approval workflow" for what needs approval.
- **Scope frozen to PRD v1.** No React/Next.js/Node app runtime/Kubernetes/component kits without approval. Every dependency and abstraction needs a stated reason; add dependencies in the milestone that first uses them.
- **No secrets in Git or images.** Only `.env.example` with dummy values. Gitleaks on full history. Seed content is public CV-level information only.
- **Git:** repo-local identity `304614883+BackEndChris@users.noreply.github.com`; never touch global Git config. Focused commits. After M1.0 bootstrap: one short-lived branch per milestone, PR into `main`.
- **GitHub CLI:** use `gh` (authenticated as `BackEndChris`) to create PRs, read CI (`gh pr checks`, `gh run view`) and perform approved merges. It changes no approval gate (see "Approval workflow"), and merges never use `--auto` or `--admin`. Never print or log tokens (no `gh auth token`, no `--show-token`). PR titles and bodies, merge commit subjects and bodies follow the attribution rules (no Claude/Anthropic trailers, footers or session links); GitHub-side text bypasses the local Git hooks, so check it before submitting (`gh pr merge --subject/--body`) and the merge commit afterwards.
- **Local only** until production infra exists: no public deploys. **No public release before the authenticated admin panel and its content management work** (`docs/decisions/0004`). Never commit real personal details.
- **Placeholders** (case-study claims, unfinished features, dummy content) must be clearly marked and must never reach a public production release; `python -m app.release` and the release blockers in `docs/phase-1.md` gate this.
- Lasting decisions get a record in `docs/decisions/` (context, decision, why, alternatives, consequences).

## Approval workflow
Revised by the owner on 2026-12-09.

**Authorized without asking, within an approved milestone:** implementation, file edits, testing, local commits, creating the milestone branch, pushing to milestone branches (never to `main`), creating the PR, verifying CI and fixing in-scope CI failures. Finish implementation, local verification, PR creation and remote CI verification before presenting the handover.

**Explicit approval required:**
- merging into `main`
- starting a new milestone
- architecture or scope changes
- unapproved dependencies
- paid resources and account creation
- public deployments (including publishing images to GHCR)
- destructive operations, force-pushes and history rewrites
- security-sensitive operations (for example secrets, tokens, permissions, repository or branch-protection settings, Git hooks)

This authorization never overrides the security, privacy, attribution or repository-boundary rules, and never justifies bypassing a tool-level safety check or hook.

## Architecture constraints
- Container `portfolio-app`, port `8000`; production `compose.yml` publishes no ports, joins external network `web`, DB only on a private network.
- Uvicorn: `--proxy-headers --forwarded-allow-ips 172.30.0.2` (Caddy's fixed address, infra ADR 0004).
- Images tagged by commit SHA/release tag, never `latest`; exact base-image pins; non-root. Public image pulls should need no registry auth unless genuinely necessary.
- `/health` = process up; `/ready` = DB reachable and schema compatible (a newer schema stays ready). Migrations are backward compatible: the previous image must run on the new schema (verified at M1.5).
- Phase 1 public pages: server-rendered, **no cookies**, no third-party requests, self-hosted assets. (Future authenticated admin may use secure session cookies.) IPv4-only v1.
- Sync SQLAlchemy 2.0 + psycopg 3 + Alembic; Tailwind via pinned, checksum-verified standalone CLI; Python deps via `uv` (`uv.lock` committed); system font stack.
- Design (owner-approved reference image, `docs/decisions/0003-visual-design.md`): professional, understated, spacious, visually structured. White header; two-column desktop hero with a large square photo; light-grey projects band with three columns and thin separators; white footer. Responsive on tablet and phone, one system typeface, near-black text, one accent. No gradients, glassmorphism, glows, unnecessary shadows, animations, emoji headings or decorative illustrations. The reference governs looks only, never content.
- All personal and portfolio content must stay editable data (database or media volume) so the Phase 3 admin panel can manage it without a code change; never hardcode it in templates. Do not build the admin panel before its phase.
- The privacy notice is the real `/datenschutz`, served by Infra's Caddy (`docs/decisions/0006`); `/privacy` only redirects. Update the facts list in `docs/infra-handoff.md` ("Legal pages") in the same change that processes personal data differently (forms, cookies, logging, third parties), and tell the owner so Infra updates the notice.

## Testing and checks (milestone-aware)
- Run only the checks that apply to what the milestone has introduced; each milestone's list is in `docs/phase-1.md`. Never require a file or component before its milestone, and never count an empty, skipped or vacuous check (zero tests collected, nothing linted) as evidence that functionality works.
- Always applicable: Gitleaks on full history: `docker run --rm -v "$PWD:/repo" ghcr.io/gitleaks/gitleaks:v8.28.0 git /repo --redact`; `uv lock --check`.
- Once introduced: ruff, pytest, `docker compose config -q`, container smoke tests (`scripts/smoke_dev.sh`, `scripts/smoke_image.sh`; see phase doc).
- **Database tests** use a dedicated, disposable test database (name must contain `_test`; the fixture refuses to run otherwise and never connects to the dev or production database). They create and drop their own schema.
- **Seed** is idempotent and non-destructive: it inserts missing content and never overwrites existing rows; replacing content requires an explicit, separately named operation.
- **Browser-level tests** (Playwright or similar) are added only in the milestone that first ships interactive behaviour, and are scoped to that behaviour.
- Windows Git Bash: `MSYS_NO_PATHCONV=1` for docker commands with container paths.

## Milestone workflow
1. Define acceptance criteria in `docs/launch-plan.md` before implementing.
2. Record results as **Verified locally** (command + actual output summary), **Needs remote CI**, or **Needs the VPS**. Never tick a VPS/remote item from a local run. Remote CI is verified after publication and is required before formal closure.
3. Log deviations with date and reason.
4. After local verification, push the branch, open the PR and verify CI (see "Approval workflow"), then stop at the merge gate for owner review.

## Working style
Explain unfamiliar concepts briefly (problem solved, why used). Economical context. Report faithfully: failures with output; skipped steps stated.
