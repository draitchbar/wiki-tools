# 9. Two coding agents, one set of rules
**Decision.** The repo is developed with Claude Code and with GitHub Copilot CLI, and rules and skills are written once for both: `CONTRIBUTING.md` holds the policy, `AGENTS.md` imports it and adds the code and agent rules, `CLAUDE.md` is the one line `@AGENTS.md`, and skills live in `.claude/skills/`. No file only one agent reads, no symlinks, no agent hooks or committed permissions.

**Why.** Collaborators may use either agent, and rules kept in two places drift. The `@` import is the one mechanism both document (a symlink fails on Windows, where `core.symlinks` is often off). `CLAUDE.md` stays because older or telemetry-off Claude Code sessions read only it, and `claude-review.yml` names it. Enforcement stays where both agents meet it: the pre-push hook, CI and the review.

**Consequences.**
- `tests/test_agent_files.py` checks the layout. Copilot loads the rules twice; accepted.
- Copilot's coding agent, `/delegate` and GitHub MCP write tools are not used, since they commit on GitHub past the push hook (narrowed for sessions without `gh`, 13).
- Copilot enforces `disable-model-invocation`, but a model can still read a refused skill and follow it by hand, so a manual-only skill opens with a line telling the agent to stop unless the user typed the command.
- What both agents support, and how Copilot runs hooks (a guard hook for both would need Claude's JSON deny reply, a trusted folder, and on Windows a `powershell` field): `docs/development.md`, "Agents".
- Extended from developing the repo to the plugin: the wikis run in either client with the same `wiki` plugin, written once for what both support, with no file or branch for one client only (23).
