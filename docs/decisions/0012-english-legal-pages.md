# 0012: English legal pages

**Status:** accepted 2026-12-21 (owner decision); amends 0006

## Context
Decision 0006 put one German-only pair of legal pages (`/impressum`, `/datenschutz`) in front of the app. The site is bilingual (0009), and the owner requires the legal pages in German and English.

## Decision
- Infra's Caddy serves four pages. German: `/impressum`, `/datenschutz`. English: `/legal-notice`, `/privacy-policy`. The app still holds no legal text and no personal identity details; both stay outside this repository.
- The footer on every public page links to the pair that matches the page's language, with that language's labels: English pages "Legal notice" and "Privacy policy", German pages (`/de/...`, including the German 404) "Impressum" and "Datenschutz". Labels and destinations come from `app/i18n.py` and `LEGAL_PATHS` in `app/web.py`.
- `/privacy` (the old English address) now redirects, permanently and relatively, to `/privacy-policy`. `/de/impressum` and `/de/datenschutz` still redirect to the German pages.
- The legal pages stay out of the sitemap and out of the release gate (`python -m app.release` still cannot see them); Infra's public-mode checks cover them.

## Why
Each language gets a legal page in its own language without a language switcher or cookie on the legal pages, and the app keeps one rule: the address decides the language. Keeping the content on Caddy keeps real names and addresses out of Git and keeps fictional qualification text apart from real text (0006).

## Alternatives considered
One bilingual page per kind (long, and mixes languages); app-rendered legal pages (rejected in 0006); `/en/...` prefixed English addresses (English has no prefix elsewhere).

## Consequences
- Infra adds two routes (`/legal-notice`, `/privacy-policy`) beside the existing two and serves a German and an English file for each kind. Until Infra does, the English footer links end in 404 behind the app alone, as the German ones already do in development.
- The facts list in `docs/infra-handoff.md` ("Legal pages") is unchanged: the app processes data exactly as before.
