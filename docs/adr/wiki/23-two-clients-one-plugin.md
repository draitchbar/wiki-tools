# 23. Two clients, one plugin
**Decision.** The `wiki` plugin serves Claude Code and GitHub Copilot CLI with one set of files: one `wiki.py` (4), `hooks.json`, session context, and set of skills and agents. Each difference has one place: a hook has a bash line and a PowerShell line (Copilot on Windows); skills write `{plugin}` and `{wiki}`, which the context fills in; the guard's parser reads both clients' tool names and inputs. The guard has no client switch: the same checks apply whichever client calls.

**Why.** The wikis are used from both, and per-client copies drift. A client switch would be a second guard to test, and a way to pick the weaker one.

**Consequences.**
- Copilot reads none of Claude's settings rules. Source denies and the wiki's shell and MCP denies hold there only through the guard (3); its other denies don't.
- The wiki's allows reach Copilot as saved approvals, none wider than its rule, by a command the user runs.
- Accepted: Copilot lets a call through when the guard hook times out; unattended Copilot runs are out of scope (21); Teams files over 4 MB can't be read in Copilot.
- `wiki-context-mcp` follows the same rule. One file is Copilot's alone, `.plugin/plugin.json`: it hides the other manifest's server, which Copilot can't configure.
- Details per client: `docs/dev/clients.md`; reader bindings: 11.
