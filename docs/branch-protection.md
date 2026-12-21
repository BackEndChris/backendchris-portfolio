# Protection of `main`

A repository ruleset protects `main` (applied 2026-12-10 with the owner's approval; changing it needs the owner's approval).

| Rule | Effect |
|---|---|
| Pull request required | Changes reach `main` through a pull request |
| Three status checks required: `repo-hygiene`, `lint-and-test`, `container-smoke` | A failing or missing CI run blocks the merge |
| Deletion and force-push blocked | History cannot be rewritten by accident |
| Branch need not be up to date | A branch does not have to be rebased before merging |

There is a single maintainer, so no approving review is required: GitHub does not let authors approve their own pull request.

If a CI job is renamed, update the ruleset in the same change, or merges will wait for a check that never reports.
