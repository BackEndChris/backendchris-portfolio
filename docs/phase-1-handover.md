# Phase 1 handover (2026-12-10)

*Dated snapshot. The admin panel was built afterwards and the site went public on 2026-12-21.*

"Phase 1" is this repository's name for the portfolio work. In the PRD roadmap it is phase **2** (phase 1 is the server, in `backendchris-infra`); the admin panel is PRD phase **3**.

**State:** built, verified locally and in CI, merged to `main` (`ec2f1f3`). **Not deployed, not published, not launched.** The phase has not met its server-dependent exit criteria.

## Completed milestones
| Milestone | Delivered | Merge | CI evidence |
|---|---|---|---|
| 1.0 | Repository, lockfile, secret scan | direct (bootstrap) | [48321479928](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48321479928) |
| 1.1 | App skeleton, Docker, health and readiness | PR #1, `fcfcc59` | [48373495132](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48373495132) |
| 1.2 | Data model, migrations, non-destructive seed | PR #2, `b4035ab` | [48377323691](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48377323691) |
| 1.3 | Public pages and approved design | PR #3, `2d3def1` | [48409725694](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48409725694) |
| 1.4 | SEO, privacy, quality, review remediation | PR #4, `8018c1a` | [48540971539](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48540971539) |
| 1.5 | Production packaging, deploy, rollback, restore, headers | PR #5, `ec2f1f3` | [48611815786](https://github.com/BackEndChris/backendchris-portfolio/actions/runs/48611815786) |

## Final verification evidence
- Required checks `repo-hygiene` (secret scan of the full history, lockfile), `lint-and-test` (ruff, 218 tests) and `container-smoke` (dev and shipped-image smoke tests, build reproducibility, 27-case deploy, rollback and restore rehearsal).
- Lighthouse mobile 100 in all four categories on all seven pages (M1.4, local development container, placeholder content, no TLS).
- Layout checked without horizontal scroll from 375 to 1448 px (M1.3, M1.4).
- Reviews: `reviews/m1.4-remediation.md`, `reviews/m1.5-review.md`. Both are self-reviews, not independent ones.

**What the evidence does not cover**
- Nothing has run on the real server, behind the real Caddy or over HTTPS.
- Two builds of a commit give identical application and dependency files, not identical image digests.
- Restore and rollback check that the release has the columns it needs, not constraints or the meaning of data. A restore needs disk for a second copy and keeps the old database until removed by hand.
- A power loss or `kill -9` during a deploy or restore needs the manual steps in `../ROLLBACK.md`. The failure to swap a database back during an unreachable database is not rehearsed.
- No automated browser layout tests yet.

## Outstanding infrastructure dependencies
Full detail and the server acceptance run: `infra-handoff.md`.
- Hardened server with Docker, Caddy and the `web` network; `/srv/portfolio` and its `.env`. Since 2026-12-11 Infra runs it in private qualification with fictional data: `/srv/portfolio` is root-owned and the scripts run as root (`infra-handoff.md`, "Running the scripts as root").
- Off-server backups and a restore test.
- Log retention is set by Infra to 14 days; the real `/datenschutz` must say so. Whether Cloudflare proxies traffic; uptime checks.
- Legal pages (decision 0006, 2026-12-12): Caddy's `/impressum` and `/datenschutz` are canonical, the footer links to both and `/privacy` redirects. The real files and a check behind real Caddy are still needed. Which later changes need renewed live qualification: `infra-handoff.md`, "Renewed live qualification".
- An owner-only route for checking HTTPS and visitor IPs without launching.
- Decisions still needing owner approval: publishing images to GHCR, and any CI deploy workflow with server credentials.

## Public-release blockers
The authoritative checklist is "Public release blockers" in `phase-1.md`. In short:
- The authenticated admin panel and its content management (`decisions/0004`).
- Real content entered through it; `python -m app.release` passing (it reports placeholders today).
- Legal facts and checks (held by Infra's real legal files, not by the app); tracked in the owner's private notes.
- Server-dependent criteria verified, CI green on the release commit, and the owner's approval to go public.

## Resuming later
1. Infra: work from `infra-handoff.md`; bring server results back to the portfolio conversation.
2. Portfolio: record those results, then plan the admin panel (PRD phase 3) with acceptance criteria first. Its needs are listed under "Future requirements" in `phase-1.md`, and the Content-Security-Policy must be revisited for it.
