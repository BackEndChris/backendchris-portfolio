# 0010: Project showcase scope

Status: accepted by the owner, 2026-12-17. Point 2 is superseded by decision 0011. Documentation only: no application, schema or content change.

## Context
The PRD planned hosted Pokémon API and RouteWise services, project subdomains, interactive demos at `/projects/{slug}/demo`, demo sandboxes, quota protection and server-side clients. The accelerated launch (L1 to L5) already deferred all of it. The owner has now decided not to host those two projects at all.

## Decision
1. The Pokémon API and RouteWise remain portfolio showcases: concise description, technical information (stack, short editable sections) and a GitHub link. Their hosted demos are **cancelled, not deferred**. Visitors who want to try either are directed to its repository for documentation, installation and local testing.
2. Non-production LARP Finance is the only hosted project demonstration, linked from its card ("Website" field). Production LARP Finance remains separate and is not linked as a demo.
3. English/German support and admin editability are unchanged (decision 0009).
4. The unused columns `demo_path` and `docs_url` and the reserved `/projects/<slug>/demo` address stay as they are: removing columns would break rollback compatibility, and nothing reads them.
5. The repository visibility of RouteWise is the owner's decision and is unchanged; a GitHub link to a private repository will not work for visitors until it is made public.

## Why
Hosting two extra services adds cost, attack surface and operations (quota protection, sandboxes, cleanup) that do not improve the first impression a reviewer gets; the repositories show the work, and the case studies explain it.

## Alternatives
- Keep the demos deferred: leaves requirements that will not be built.
- Embed a recorded demo: not asked for; can be added later as screenshots.

## Consequences
Everything is done in the admin panel (summary, stack, GitHub address, short sections, the LARP Finance "Website" link, German texts; see `docs/admin-runbook.md`). The authoritative PRD carries the amendment of 2026-12-17; wherever it still describes demos, subdomains or project services, the amendment prevails. No Infra work is needed: there are no project subdomains, services or routes to provide.
