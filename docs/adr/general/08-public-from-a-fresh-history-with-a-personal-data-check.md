# 8. Public from a fresh history, with a personal-data check
**Decision.** The public repo started from one commit of the cleaned files; the earlier history, which holds personal data, stays private. Nothing in the repo, its commits, branches, PRs or issues carries personal data, and `scripts/pii-check.sh` checks it in a pre-push hook and in CI. MIT licence; issues and pull requests are for collaborators, who push branches to the repo, not to forks.

**Why.** A push to a public repo can't be taken back: pull request refs survive deleted branches and force pushes, and forks and clones keep everything. So the check runs before the push where it can, and CI catches the rest.

**Consequences.**
- Three layers: the check (committed patterns plus a private denylist, `PII_DENYLIST` in CI; a hit names its place and entry number, never the term); `.githooks/pre-push`, switched on per clone with `git config core.hooksPath .githooks`; and CI (`pii.yml`, a required check, plus an advisory section in the review). Rules: `docs/development.md`, "Personal data", and `CONTRIBUTING.md`.
- The `main` ruleset requires a PR and the checks, allows squash merges only, blocks force pushes and deletion, with no bypass. Secret scanning and push protection are on.
- The PII job and the review run with the secrets on a PR's own workflow code, so the owner reviews every change to `.github/workflows/` and the check. Edits in the GitHub web UI skip the hook; issues and comments aren't scanned. A clone made before the release must never push here.
