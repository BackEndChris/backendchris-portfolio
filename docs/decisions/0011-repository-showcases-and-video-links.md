# 0011: All projects are repository-based showcases; optional video walkthroughs

Status: requirements accepted by the owner, 2026-12-17. Supersedes point 2 of decision 0010. The implementation of the video link is a separate, not yet approved change (below).

## Decision
1. All three projects (Pokémon API, RouteWise, LARP Finance) are repository-based showcases: bilingual descriptions, stack, short project page and an editable GitHub link. **No hosted project demonstration is planned**, including a non-production LARP Finance.
2. Each project may have an **optional YouTube walkthrough link**, entered by the owner once the video is recorded. Until then nothing is shown and nothing is required: the release check does not ask for it.
3. The link is an **ordinary outbound link**, never an embedded player, so the pages make no request to YouTube, the Content-Security-Policy, the cookie statement and the privacy notice stay as they are, and the link only takes a visitor away when followed.
4. Descriptions stay bilingual. The link is one address per project, shared by both languages (a separate German video can be added later if wanted).

## Can the existing admin panel do it without a migration?
Not as it stands, but no migration is needed. Findings (reviewed 2026-12-17):
- GitHub link: `project.github_url` is already editable ("GitHub repository"), validated as https, and shown on cards and project pages in both languages. Nothing to do.
- "Website" (`external_url`) is editable but is rendered as "Visit <title>": the wrong wording for a video, so it is not reused.
- `project.docs_url` exists since migration 0001 (nullable text, 300 characters, https-or-null check, in the seed model) and is **not read anywhere**: not in the panel, not on a page. It can hold the video address with **no schema change, no migration and no effect on rollback** (an older release ignores it).

## Proposed minimal implementation (needs separate approval; not part of this change)
- Admin: one optional field "Video walkthrough (YouTube address)" on the project form, kind `url`, stored in `docs_url`; the form hint says it is optional and shown as a link only.
- Pages: on the project card and project page, when the value is set, one link next to "Source on GitHub", text from the catalogue (English "Watch the walkthrough on YouTube", German "Rundgang auf YouTube ansehen"), screen-reader suffix with the project title like the other links; no `iframe`, no script, no thumbnail.
- Validation: https address (the existing constraint); the form additionally accepts only `youtube.com`, `www.youtube.com`, `m.youtube.com` and `youtu.be` hosts, so a mistyped address cannot become some other site.
- Tests: the field saves, shows and clears; a card without it is unchanged; the link has no embed; German label; header and cookie tests unchanged; release check unchanged.
- Naming debt: the column is called `docs_url` but holds the video address; recorded here and in a code comment. A clean `video_url` column would be a tiny additive migration if the owner prefers it later.

## Consequences
The PRD (outside the repository) carries the matching amendment. No Infra work: no new route, service, header or privacy-notice fact. Nothing is deployed by this decision.
