# 0003: Visual design target

**Status:** accepted (owner direction), 2026-12-09

## Context
M1.3 first implemented the PRD's single column of about 720 px. The owner then selected a reference image as the official design target for the site.

## Decision
- The reference image is authoritative for layout, proportions, spacing, typography and hierarchy. It is not a source of content.
- White header (name, About, Projects, Contact, Request my CV); two-column desktop hero with a large square photo placeholder and the introduction; light-grey projects band with three columns and thin separators; white footer.
- Same container, type scale and rules on all public pages. Tablet and phone stack naturally.
- No gradients, glassmorphism, glows, unnecessary shadows, animations or decorative illustrations.
- Personal content stays data, so the Phase 3 admin panel can manage it.

## Why
The owner prefers simplicity that is spacious and visibly structured over a narrow text column.

## Alternatives considered
Keeping the 720 px column (superseded by the owner).

## Consequences
The image itself is not in the repository (it contains fictional content). The first implementation was built from the owner's written description because the image did not reach the implementing session; proportions, spacing and type still need comparing against it.
