# 1. The wiki plugin: enabled per wiki, runnable from any clone
**Decision.** wiki-tools is a local-directory marketplace. Its plugin `wiki` maintains a wiki and is enabled in each wiki's `.claude/settings.json`, never at user scope; everything the wikis need lives under `plugins/wiki/`, and nothing names a fixed clone path. Using a wiki from a code repository is a plugin of its own, `wiki-context-mcp`.

**Why.** The guards must apply only in wiki sessions, the clone must work wherever it lives on each machine, and Claude Code may run an installed copy of only the plugin folder.

**Consequences.**
- `wiki-context-mcp` holds the read-only MCP server (4). It is never enabled in a wiki, and neither plugin imports the other.
- Skills and the schema name the plugin as `{plugin}` and its call as `{wiki}`, filled in from the session context (hooks use `${CLAUDE_PLUGIN_ROOT}`); scripts find their own folder; no wrapper needs a path-free wildcard rule now: a wiki's local bash wrapper keeps its relative rule (`Bash(bash .claude/sources/types/<type>/<script>.sh *)`), a call-form wrapper (every standard one) needs none.
- The shared schema is loaded by SessionStart hooks (`wiki.py hook session-start`, one file per hook, each under the 10,000-character cap on hook context), not imported by a wiki's CLAUDE.md.
- The repo itself is edited in sessions where the plugin is off, so the guards don't get in the way.
