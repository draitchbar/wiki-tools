# 1. The wiki plugin: enabled per wiki, runnable from any clone
**Decision.** wiki-tools is a local-directory marketplace. Its plugin `wiki` maintains a wiki and is enabled in each wiki's `.claude/settings.json`, never at user scope; everything the wikis need lives under `plugins/wiki/`, and nothing names a fixed clone path. Using a wiki from another repository is a plugin of its own, `wiki-context-mcp`.

**Why.** The guards must apply only in wiki sessions, the clone must work wherever it lives on each machine, and Claude Code may run an installed copy of only the plugin folder.

**Consequences.**
- `wiki-context-mcp` holds the read-only MCP server (4), two skills and a research agent; neither plugin imports the other.
- It may be enabled in another wiki's session too (owner, 2026-12-30). Its server answers there only if the user's repositories name that wiki, and what it returns falls under the schema's rule for reading outside a source run: answer the user, save and cite nothing. Weaker than keeping it off: only words, not the guard, keep the text out of that wiki's pages, until the `wiki-context` source type is built.
- Skills and the schema name the plugin as `{plugin}` and its call as `{wiki}`, filled in from the session context (hooks use `${CLAUDE_PLUGIN_ROOT}`); scripts find their own folder; no wrapper needs a path-free wildcard rule now: a wiki's local bash wrapper keeps its relative rule (`Bash(bash .claude/sources/types/<type>/<script>.sh *)`), a call-form wrapper (every standard one) needs none.
- The shared schema is loaded by SessionStart hooks (`wiki.py hook session-start`, one file per hook, each under the 10,000-character cap on hook context), not imported by a wiki's CLAUDE.md.
- The repo itself is edited in sessions where the plugin is off, so the guards don't get in the way.
