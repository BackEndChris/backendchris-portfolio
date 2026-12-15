# 0009: English and German site

Status: accepted by the owner, 2026-12-15 (milestone L5).

## Context
The site launches with real content and a permanent admin account. It must be complete in English and German, keep every English address, and let both languages be edited independently. German content is written by the owner; nothing is machine-translated.

## Decision
1. **URLs.** English keeps its paths. German is the same path under `/de` (`/de`, `/de/about`, `/de/projects`, `/de/projects/<slug>`, `/de/contact`). No language detection and no cookie: the address is the language.
2. **Shared and translated.** Shared: name, contact addresses, links, photo, share image, dates, stack, project slug, organisation and school names. Translated: role, headline, introduction, biography, projects introduction, search titles and descriptions, project summary and the seven case-study sections, skill category, job title and description, degree title. A project title and a certificate title have an optional German override.
3. **Storage.** Single texts: `content_slot` rows named `<key>_de`. Entries: new NOT NULL columns `*_de` with default `''` (migration `0005`). No table is rebuilt, nothing is renamed, nothing is copied.
4. **Missing German.** See `app/services/translation.py`. A text with English but no German is shown in English marked `lang="en"` and its German page is `noindex` and left out of hreflang and the sitemap. An entry with no German text is left out of the German site, so adding English content never changes a published German page. Empty optional English fields need no German.
5. **Release.** The release check requires complete German and lists each gap, so it is also the to-do list after launch.
6. **Interface text** lives in `app/i18n.py` (one catalogue, English and German side by side, a test enforces parity). German wording is the author's and is proofread by the owner. The admin panel stays English.
7. **Legal pages** stay German-only and unchanged at `/impressum` and `/datenschutz`; `/de/impressum` and `/de/datenschutz` redirect to them. Compliance decisions stay with the R2 process.

## Alternatives
- A second table or a translation table per entity: more joins and a bigger migration for no gain here.
- Language by cookie or `Accept-Language`: needs a cookie notice and makes pages vary by request.
- Showing English silently in German: invisible to readers and screen readers; rejected for `lang="en"` marking.

## Consequences
The previous image keeps working on the new schema (rollback needs no downgrade). Every new translatable field needs a German column and a panel input (a test checks this). Infra routes `/de` and `/de/*` to the app like any other path.
