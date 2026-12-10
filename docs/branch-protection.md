# Proposed protection for `main`

**Status: proposal. Nothing has been changed on GitHub.** Applying it is a repository settings change and needs the owner's approval.

A repository ruleset. Single maintainer, so **zero** required approvals (GitHub does not let authors approve their own pull request).

```json
{
  "name": "protect-main",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "bypass_actors": [
    { "actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request" }
  ],
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": false,
        "required_status_checks": [
          { "context": "repo-hygiene", "integration_id": 15368 },
          { "context": "lint-and-test", "integration_id": 15368 },
          { "context": "container-smoke", "integration_id": 15368 }
        ]
      }
    }
  ]
}
```

| Setting | Effect |
|---|---|
| Pull request required | No direct pushes to `main` |
| Three status checks required (GitHub Actions only) | A failing or missing CI run blocks the merge |
| Deletion and force-push blocked | History cannot be rewritten by accident |
| Admin bypass, `pull_request` mode | The owner can still merge a pull request if CI itself is broken, by ticking an explicit box; direct pushes stay blocked |
| `strict` off | A branch need not be rebased onto `main` before merging |

Trade-off of the bypass: tools signed in with the owner's account can use it too. `CLAUDE.md` already forbids `--admin` merges. For no escape hatch, use `"bypass_actors": []`; the owner can then disable the ruleset during an outage.

Apply, after approval (with the JSON saved as `ruleset.json`):

```
gh api repos/BackEndChris/backendchris-portfolio/rulesets --method POST --input ruleset.json
```

If a CI job is renamed, update this ruleset in the same change, or merges will wait for a check that never reports.
