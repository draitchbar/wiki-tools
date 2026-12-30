# 23. Two clients, one plugin
**Decision.** The `wiki` plugin serves Claude Code and GitHub Copilot CLI with one set of files: one entry point, `wiki.py` (4), one `hooks.json`, one session context, one set of skills and agents. Each difference has one place. The guard has no client switch: the same checks apply whichever client calls.

**Why.** The wikis are used from both, and per-client copies drift. A client switch would be a second guard to test, and a way to pick the weaker one.

**Consequences.**
- Copilot reads none of Claude's settings rules: source denies and the wiki's shell and MCP denies hold there only through the guard (3).
- The wiki's allows reach Copilot as saved approvals, by a command the user runs.
- Accepted: Copilot lets a call through when the guard hook times out; unattended Copilot runs are out of scope (21); Teams files over 4 MB can't be read in Copilot.
- `wiki-context-mcp` follows the same rule. One file is Copilot's alone, `.plugin/plugin.json`: it hides the server of the other manifest, which Copilot can't configure.
- Details and what was checked per client: `docs/dev/clients.md`; reader bindings: 11.
