# 25. Cloud sessions are opt-in per wiki
**Decision.** A wiki does wiki work in a Claude Code cloud session only when its committed `.claude/settings.wiki.json` says `{"cloud": {"enabled": true}}`. Scripts read it from HEAD, never the working tree; missing or invalid means off. While it is off, in a cloud session no source runs, `{wiki} save` refuses, and the session start tells Claude to stop.

**Why.** One cloud environment loads the plugin for several wikis, so without a switch each would run there unasked. A wiki that runs there also needs its connector rules under cloud names, committed (17); the others are spared them. Committed and guard-protected, the switch is reviewed, and a session can't turn itself on. Rejected: a variable in the environment (not per wiki); a hook in each wiki (a copy of plugin logic, against 1); refusing in the guard (a second guard state to test).

**Consequences.**
- The guard ignores the switch: it refuses a source's denied tools under every cloud name, on or off. Except for a tool bound only with a limit (11): the guard has no deny for it there, so its cloud-name deny is always a settings rule.
- Not a privacy boundary: the repository is in the VM before any hook runs. The session start only instructs; the scripts refuse.
- Details: `docs/setup.md`; rejected routes: `docs/development.md`, both "Cloud sessions".
