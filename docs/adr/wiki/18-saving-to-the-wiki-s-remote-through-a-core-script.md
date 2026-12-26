# 18. Saving to the wiki's remote through a core script
**Decision.** The model never gets a push. One script, `{wiki} save`, off until a wiki turns it on, pushes the wiki's commits to the URL and branch pinned in the committed `.claude/settings.wiki.json`. Content (pages, `raw/`, outputs, open questions) is pushed without asking. Any other path needs the user's permission; unattended, it waits on a holding branch. Save merges, never rebases or forces. The host must refuse force pushes and deletion: checked before each save on GitHub, a reminder elsewhere.

**Why.** In a cloud session only what is pushed lasts. Git takes a push's target from config a session can change, so an injected instruction could send the wiki elsewhere; save takes no URL and reads the pin from HEAD. The other paths can change what later sessions run. Rejected: a `git push` let through the guard, a pre-push or Stop hook, a pull request per run, rebase, a content check.

**Consequences.**
- The guard is weakened (3): save is a second way to push. `git push` stays refused.
- In a cloud session, save refuses while cloud sessions are off for the wiki (25).
- Lint findings never block a save.
- Accepted: personal data stays in the history; an obfuscated command can push anywhere; a diff may be allowed unread.
- Reasons, open risks: `docs/dev/skills-design.md`, "Saving"; setup: `docs/setup.md`.
