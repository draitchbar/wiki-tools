# 3. The guard: a guardrail that fails closed
**Decision.** One PreToolUse hook, `guard.py`, sees every tool call and refuses what could write into a source, push past the user or change the guard's own machinery. It fails closed. A protection goes into the wiki's permission rules first; a guard check is added only where a rule can't do it, or a client doesn't read the rules, and the harm justifies its upkeep.

**Why.** The guard matches text: it stops accidents and straightforward misuse, but is not a security boundary. A rule matches a command's shape, so `eval "git push"` gets past it, and Copilot CLI reads none.

**Consequences.**
- `git push` is checked first, so no exception lets one through. GitHub MCP tools are refused too.
- The plugin's scripts run only in the call form.
- Source denies (11) and the wiki's own shell and MCP denies hold in both clients.
- Accepted risk: a built-in tool the guard doesn't classify passes to the client's own policy, which may not ask. So does, in Copilot, a tool of a server no source names, once every source is bound there (O1); until then it is refused, as a source's server's unbound tools always are.
- A guard is never weakened without saying so in the commit message.
- What it blocks: `docs/guard.md`; how, and its gaps: `docs/dev/guard-internals.md`.
