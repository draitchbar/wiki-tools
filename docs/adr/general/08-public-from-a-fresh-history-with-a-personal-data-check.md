# 8. Public from a fresh history, with a personal-data check
**Decision.** The public repo started from one commit of the cleaned files; the earlier history, which holds personal data, stays private. Nothing in the repo, its commits, branches, pull requests or issues carries personal data. `scripts/pii-check.sh` looks for it in a pre-push hook and in CI. MIT licence; issues and pull requests are for collaborators, who push branches to the repo, not to forks.

**Why.** Rewriting the old history and making that repo public would have left its old commits reachable on GitHub. A push to a public repo can't be taken back: pull request refs survive deleted branches and force pushes, and forks and clones keep everything. So the check runs before the push where it can, and CI catches the rest.

**Consequences.**
- The check has committed patterns and a private denylist. A hit names its place and the rule, never the text. CI's check is required for a merge. The rules: `docs/development.md`, "Personal data".
- Accepted: edits in the GitHub web UI skip the hook, and issues and comments aren't scanned. CI's check and the Claude review run a pull request's own workflow code with the repo's secrets, so the owner reviews every change to `.github/workflows/` and the check.
- A clone made before the repo was public holds the earlier history and must never push here.
