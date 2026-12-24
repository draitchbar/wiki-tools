# 24. OneNote unattended in a cloud routine; source state in the repo
**Decision.** A source whose reader signs in locally runs in a Claude Code cloud routine when the environment loads its reader plugin (the setup script clones it from its `main` branch, `CLAUDE_CODE_PLUGIN_DIRS` loads it) and holds its credential: for `onenote` a refresh token as a Body-parameter network secret for `login.microsoftonline.com` (fallback: the variable `ONENOTE_REFRESH_TOKEN`). A contract may keep its per-item state (ids, paths, version tokens; never text or titles) in `raw/state/<key>.tsv` through `{wiki} file-snapshot` (`snapshot: repo`), committed with the ingest, so a fresh VM and the user's machines share it.

**Why.**
- One OneNote ingest had to run with the user's machine off; a routine is the runtime the connector sources already use (17 to 20), so there is no second cloud runtime.
- The cache starts empty in each VM (20); `raw/` is pushed as content by an unattended save (18).
- A refresh token within the model's reach bends the owner's token rule, accepted for a dedicated app with only `Notes.Read`, with the risk written down (`plugins/wiki/cloud/SETUP.md`, "Reader plugins").
- Rejected: GitHub Actions with the state in `actions/cache` (a second runtime, more setup, a credential in a cache); OIDC and Key Vault (an Azure subscription and four resources); a token broker the user hosts (a later roadmap item); a OneNote-only state command (against 2); a top-level `state/` (every unattended save to a holding branch) or `.claude/sources/state/` (protected, so unusable).

**Consequences.**
- The reader is not pinned (the owner's choice, 2026-12-16, after the design pinned it at its squash-merge SHA): what is merged to its `main` handles the token from the next snapshot rebuild on, with no review step in between; SETUP gives the line that pins it again.
- Any process in the VM can redeem the seed through the proxy; the token-endpoint deny is a guardrail only (3). The seed lasts up to 90 days: re-seed by day 80 with `export-refresh` in the user's terminal; a failed refresh fails Check, which names the fix. Setup: `plugins/wiki/cloud/SETUP.md`, "Reader plugins".
- Edits are judged against the citing pages, not a diff; a correction by deletion only by a two-sided rule, asked as a question unattended (12). Git gets page ids, section paths and unsalted text hashes.
- Each OneNote wiki moves to repo state once, attended and local (`docs/sources.md`). A reader must write walk rows: one that doesn't stops the ingest. (The fallback that kept cache snapshots for such a reader was removed 2026-12-22, once both work wikis had moved to the `onenote` plugin.)
- Untested: revocation cutting off the cloud token (postponed; SETUP gives Microsoft's steps). The done run (2026-12-16) confirmed a day-later redeem of the same seed, a scheduled run waiting on a tool call moved to the background (`MCP_TOOL_TIMEOUT`), and state saved on Windows matching a read on Linux.
