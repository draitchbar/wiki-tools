# 13. Agent pull request flows
**Decision.** Three repo skills that only the user starts hand work back as pull requests: `/fix-issues-ai` (one per issue worth fixing), `/implement-feature-ai` (one per goal) and `/design-feature-ai` (one per design; it builds nothing). Approving and merging are the user's, never the agent's. An agent decides what it can and flags it in the pull request. `/implement-feature-ai` asks only what it can't settle with confidence and would be hard to revert; a design run also asks about unclear intent, and for a yes to each changed repo rule.

**Why.** The user's time goes to the choices only they can make and the merge; a wrong call costs a closed pull request, not a migration. One pull request per issue or goal keeps each squash commit and review about one thing. Fresh-context reviewers catch what an implementer missed.

**Consequences.**
- A fresh agent reviews designs, plans, features and fixes, as advice.
- GitHub is changed only through `git push` and `gh`. Without `gh` (a cloud session), GitHub MCP tools may open pull requests, `refactor` issues and the debt check's (29), comment and close issues: that commits nothing. Tools that write files, commits or branches, or merge, stay unused: they bypass the push hook (9).
- The skills are prose, checked by use; tests check only their form. Shared steps, refactoring proposals included: `docs/dev/agent-pr-flow.md`.
