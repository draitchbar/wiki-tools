# 23. Two clients, one plugin
**Decision.** The `wiki` plugin serves Claude Code and GitHub Copilot CLI with one set of files: one entry point, `wiki.py` (4), one `hooks.json`, one session context, one set of skills and agents. Each difference has one place: a hook has a bash line and a PowerShell line (Copilot on Windows) for the same command; the session context goes under each client's key; skills write `{plugin}` and `{wiki}`, which the context fills in; the guard's parser reads both clients' tool names and inputs. The guard has no client switch: the same checks apply whichever client calls.

**Why.** The wikis are used from both, and per-client copies drift. A client switch would be a second guard to test, and a way to pick the weaker one.

**Consequences.**
- Copilot reads none of Claude's settings rules. Source denies and the wiki's shell and MCP denies hold there only through the guard (3); its other denies don't.
- The wiki's allows reach Copilot as saved approvals, none wider than its rule, by a command the user runs in a terminal.
- Accepted: Copilot lets a call through when the guard hook times out; unattended Copilot runs are out of scope (21); Teams files over 4 MB can't be read in Copilot.
- `wiki-context-mcp` follows the same rule: one set of skills and one agent, which names each tool as both clients spell it. One file is Copilot's alone, `.plugin/plugin.json`: it hides the server the other manifest declares, which Copilot would start with its settings unfilled, ahead of the user's own registration.
- Details and what was checked per client: `docs/dev/clients.md`; reader bindings: 11.
