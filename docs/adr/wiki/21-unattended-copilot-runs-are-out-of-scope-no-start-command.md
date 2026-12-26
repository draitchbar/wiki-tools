# 21. Unattended Copilot runs are out of scope; no start command
**Decision.** Unattended GitHub Copilot CLI runs (`-p`, `--autopilot`, `--allow-all` with nobody there) are out of scope. For an unattended run, use Claude Code: `claude -p`, a routine or a cloud session. A wiki session starts with plain `claude` or `copilot` in the wiki's folder, with no start command and no check of the guard before it.

**Why.** Unattended Copilot runs don't work well enough. `-p` doesn't start a skill only the user may start, and the model may then do the work without the skill's rules. In a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard. Start commands with a launch check and a live test of the guard were built and removed: much code, and set-up on each machine, all for those runs.

**Consequences.**
- Copilot is supported interactively, with its default prompts or in assisted mode. There, `--allow-all` and `--autopilot` are allowed.
- Accepted: nothing enforces the scope, and no start is checked, Claude Code's with `--dangerously-skip-permissions` included. The session's context, the wiki's rules and the skills tell the model to stop when the guard doesn't answer (`docs/dev/guard-internals.md`, "How the guard works"): instructions, not enforcement.
- An unattended Copilot design would come back as its own plan.
- Details: `docs/setup.md`, "Copilot only"; what was removed: `docs/dev/clients.md`.
