# 0011: All projects are repository-based showcases; optional video walkthroughs

Status: accepted by the owner, 2026-12-17; implemented in migration 0006. Supersedes point 2 of decision 0010.

## Decision
1. All three projects (Pokémon API, RouteWise, LARP Finance) are repository-based showcases: bilingual descriptions, stack, short project page and an editable GitHub link. **No hosted project demonstration is planned**, including a non-production LARP Finance.
2. Each project may have an **optional YouTube walkthrough link**, entered by the owner once the video is recorded. Until then nothing is shown and nothing is required: the release check does not ask for it.
3. The link is an **ordinary outbound link**, never an embedded player, so the pages make no request to YouTube, the Content-Security-Policy, the cookie statement and the privacy notice stay as they are, and the link only takes a visitor away when followed.
4. Descriptions stay bilingual. The link is one address per project, shared by both languages (a separate German video can be added later if wanted).

## Can the existing admin panel do it without a migration?
Not as it stands. `docs_url` could have held it without a migration, but the owner preferred a dedicated column. Findings (reviewed 2026-12-17):
- GitHub link: `project.github_url` is already editable ("GitHub repository"), validated as https, and shown on cards and project pages in both languages. Nothing to do.
- "Website" (`external_url`) is editable but is rendered as "Visit <title>": the wrong wording for a video, so it is not reused.
- `project.docs_url` exists since migration 0001 (nullable text, 300 characters, https-or-null check, in the seed model) and is **not read anywhere**: not in the panel, not on a page. It can hold the video address with **no schema change, no migration and no effect on rollback** (an older release ignores it).

## Implementation (owner-approved 2026-12-17; supersedes the `docs_url` proposal)
The owner chose a dedicated column; `docs_url` is left untouched and unused.
- Migration `0006_video_url`: one nullable `project.video_url` (300 characters) and the check `ck_project_video_url_youtube` (https, exactly `youtube.com`, `www.youtube.com`, `m.youtube.com` or `youtu.be`, a path, no whitespace, no backslash, no `@`). Purely additive: all rows start empty, the previous image ignores the column, a rollback needs no downgrade.
- Validation (`app.web.is_youtube_url`, one rule for form and template): parsed with `urlsplit`, exact hostname match, no port, no user name, non-empty path, at most 300 characters. Look-alike hosts (`youtube.com.evil.example`, `youtube.com@evil.example`), `youtube-nocookie.com` and `music.youtube.com` are refused. The template re-checks, so a stored value is never linked unless it passes.
- Admin: optional field "Video walkthrough (YouTube address)"; emptying it removes the link; a wrong address is refused with a message and nothing is saved. It is not translated, so it never creates a missing-German warning and the release check ignores it.
- Pages: "Watch project walkthrough" / "Projektvorstellung ansehen", an ordinary `<a href>` on the project card and project page. No `iframe`, script, thumbnail or request to YouTube; the CSP, cookie statement and privacy notice are unchanged. Without a value the HTML is byte-identical to before.

## Consequences
The PRD (outside the repository) carries the matching amendment. No Infra work: no new route, service, header or privacy-notice fact. Nothing is deployed by this decision.
