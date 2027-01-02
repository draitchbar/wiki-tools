# 20. A cloud session gets the plugin from its environment
**Decision.** In a Claude Code cloud session the plugin comes from the environment, not the wiki. The environment's setup script (`plugins/wiki/cloud/SETUP.md`) clones the public wiki-tools repository; its variable `CLAUDE_CODE_PLUGIN_DIRS` loads `plugins/wiki` from it, and it updates itself (19). The wiki is the only repository a session starts with; a source may attach the one its instance names, with `read` access, uncloned (33).

**Why.** A cloud session ignores the plugins a repository enables and the user's own. Rejected: a plugin folder in each wiki (copies, against 1); server-managed settings or a claude.ai-synced plugin (user scope, against 1); installing it in the setup script (19 needs a clone); Remote Control only (needs the user's machine); Copilot's cloud agent (`docs/dev/clients.md`).

**Consequences.**
- A session may start without the plugin, unguarded, after a failed setup script. So a wiki with cloud sessions on carries a hook (`templates/cloud-hook.json`, a copy despite 1) that then refuses every tool call; `wiki-check` compares it.
- The variable is undocumented for cloud sessions; updates may break it.
- Scripts tell the surface by environment: `COPILOT_CLI` set is Copilot, else `CLAUDE_CODE_REMOTE=true` a cloud session, else local. The guard reads neither (23).
- A source that needs a clone of a second repository doesn't run there; one with a local sign-in only where the environment holds its reader and credential (24).
