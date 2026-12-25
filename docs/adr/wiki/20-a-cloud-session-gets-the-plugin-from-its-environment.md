# 20. A cloud session gets the plugin from its environment
**Decision.** In a Claude Code cloud session the plugin comes from the cloud environment, not the wiki. The environment's setup script (`plugins/wiki/cloud/SETUP.md`) clones the public wiki-tools repository; its variable `CLAUDE_CODE_PLUGIN_DIRS` loads `plugins/wiki` from that clone, which updates itself (19). The wiki is the session's only repository.

**Why.** A cloud session ignores the plugins a repository enables and the user's own. Rejected: a plugin folder in each wiki (a copy each, against 1); server-managed settings or a plugin synced from the claude.ai account (user scope, against 1); installing the plugin in the setup script (worked, not taken further; the self-update, 19, needs a clone); Remote Control only (the user's machine must be on); GitHub Copilot's cloud agent (`docs/development.md`, "Cloud sessions").

**Consequences.**
- A session without the plugin is unguarded. So the setup script fails loudly, and the wiki's `CLAUDE.md` tells Claude to stop when `Wiki guard: active` is missing. Open: whether a session starts after a failed script.
- The variable is undocumented for cloud sessions; an update may break it.
- Scripts tell the surface from the environment: `COPILOT_CLI` set is Copilot, else `CLAUDE_CODE_REMOTE=true` a cloud session, else local. The guard reads neither (23).
- A source that needs a second repository doesn't run there; one with a local sign-in only where the environment holds its reader and credential (24).
