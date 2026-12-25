# 9. Two coding agents, one set of rules
**Decision.** The repo is developed with Claude Code and GitHub Copilot CLI, and rules and skills are written once for both: `CONTRIBUTING.md` holds the policy, `AGENTS.md` imports it and adds the code and agent rules, `CLAUDE.md` is the one line `@AGENTS.md`, and skills live in `.claude/skills/`. No file only one agent reads, no symlinks, no agent hooks or committed permissions.

**Why.** Collaborators may use either agent, and rules kept in two places drift. The `@` import is the one mechanism both document (a symlink fails on Windows, where `core.symlinks` is often off). `CLAUDE.md` stays because older or telemetry-off Claude Code sessions read only it, and `claude-review.yml` names it. Enforcement stays where both agents meet it: the pre-push hook, CI and the review.

**Consequences.**
- `tests/test_agent_files.py` checks the layout. Accepted: Copilot loads the rules twice.
- Copilot's coding agent, `/delegate` and GitHub MCP write tools are not used, since they commit on GitHub past the push hook. Sessions without `gh` have a narrow exception (13).
- A model can read a manual-only skill that Copilot refused to start and follow it, so such a skill opens with a line telling the agent to stop unless the user typed the command; it holds only if the agent obeys.
- What both support: `docs/development.md`, "Agents". The plugin is written once too (23).
