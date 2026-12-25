# 19. The plugin updates itself at the start of a cloud session
**Decision.** In a Claude Code cloud session the plugin runs from the wiki-tools clone the setup script made (20). Its first session-start hook fast-forwards that clone to `origin/main`. The hook fails open: any failure leaves the clone as it was, and the session goes on. The guard protects the clone as it protects the plugin's folder.

**Why.** The setup script's result is a snapshot, rebuilt about once a week, so a session could otherwise run a week-old plugin. The hook fails open because a session-start hook must not stop the session; the guard itself fails closed (3). Unprotected, the clone would let a session change the guard it runs under. Refused: a refreshed copy of the plugin (more code), a commit pinned per environment (a manual step per release), a hook in each wiki.

**Consequences.**
- Accepted: every session runs the latest `main`, so a bad commit reaches the next session at once.
- A session starts with the snapshot's `hooks.json`, so a changed one must keep working with the previous launch lines for a week.
- An older snapshot calls removed scripts. Its guard line reaches `py-launch.sh`, a tombstone that refuses every call. Its session-start lines fail open: no update, schema or sync status until a rebuild.
- Details: `plugins/wiki/cloud/SETUP.md`, "Keeping the plugin current"; routes refused: `docs/setup.md`, "Cloud sessions".
