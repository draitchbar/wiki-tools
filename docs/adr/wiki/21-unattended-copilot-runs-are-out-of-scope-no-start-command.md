# 21. Unattended Copilot runs are out of scope; no start command
**Decision.** Unattended GitHub Copilot CLI runs (`-p`, `--autopilot`, `--allow-all`) are out of scope (owner's decision, 2026-12-02). A wiki session starts with plain `claude` or `copilot` in the wiki's folder; there is no start command, launch preflight or live deny probe, and no other check takes their place.

**Why.**
- Phase 1c of the Copilot plan built the start commands (`wikistart`, `Start-Wiki`), `wiki.py preflight` with its static checks and a live deny probe through the client, and the guard's canary record they read: about 2,000 lines, and a start that needed a profile function and an environment variable, all for unattended Copilot runs.
- Those runs don't work well enough to carry it: Copilot `-p` doesn't start a manual-only skill, and the model may do the work without the skill's rules (#170); in a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard; whether `--allow-all` answers the guard's ask on a protected save was unknown (L4; checked 2026-12-06: interactively it doesn't, the prompt still reaches the user).

**Consequences.**
- Copilot is supported interactively (default prompts or assisted mode). Nothing enforces the scope: the docs say it, the wiki's `## Wiki guard` rule and the skills' canary still stop a session the guard doesn't cover.
- Claude Code's unattended runs (`claude -p "/wiki:ingest all --unattended"`, routines, cloud sessions) work as before the Copilot plan: phase 1c's start command had checked and probed them too (and any Claude start with `--dangerously-skip-permissions` or a permission mode); now, like every start, they rely on the in-session marker and canary.
- `--allow-all` or `--autopilot` in an interactive Copilot session is allowed. L4 (2026-12-06, Copilot CLI 1.0.121): under `--allow-all` a save that needs your permission still asks you; in assisted mode Copilot's reviewer answers that prompt, from the user's yes in chat; `--autopilot` wasn't checked, so such a save goes without it.
- The guard's rules are unchanged; `wiki.py preflight` is now an unknown command, refused from a tool call like any other (3).
- A future unattended Copilot design comes back as its own plan.
