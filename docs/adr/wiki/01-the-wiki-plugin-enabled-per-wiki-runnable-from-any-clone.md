# 1. The wiki plugin: enabled per wiki, runnable from any clone
**Decision.** wiki-tools is a local-directory marketplace. Its plugin `wiki` maintains a wiki and is enabled in each wiki's `.claude/settings.json`, never at user scope; everything the wikis need lives under `plugins/wiki/`, and nothing names a fixed clone path. Using a wiki from another repository is a plugin of its own, `wiki-context-mcp`.

**Why.** The guards must apply only in wiki sessions, the clone must work wherever it lives, and Claude Code may run a copy of only the plugin folder.

**Consequences.**
- `wiki-context-mcp` holds the read-only MCP server (4), two skills and an agent; neither plugin imports the other.
- It may be on in another wiki's session (owner, 2026-12-30), answering only if the user names that wiki's repository, for the answer alone. Weaker than off: words, not the guard, keep the text out of its pages.
- Skills and the schema name the plugin as `{plugin}` and its call as `{wiki}`, filled in from the session context; scripts find their own folder; only a wiki's local bash wrapper needs a path rule, a relative one (`docs/dev/guard-internals.md`).
- The shared schema is loaded by SessionStart hooks (one file per hook, each under 10,000 characters), not imported by a wiki's CLAUDE.md.
- The repo itself is edited in sessions where `wiki` is off.
