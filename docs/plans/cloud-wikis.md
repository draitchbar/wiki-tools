# Plan: the remaining live checks for wikis in a cloud session

Status: 2026-11-27; pruned 2026-12-16 to the checks still worth running. Wikis run in Claude Code cloud sessions and routines: the plugin comes from the environment (`docs/adr.md`, 20) and updates itself (19), connector rules carry both names (17) in each wiki that turns cloud sessions on (25), and saving pushes through `{wiki} save` (18). The guided setup and its user-facing "Still to test" are in `plugins/wiki/cloud/SETUP.md`. This page is only what is left to check live, with how each is run and when it passes. Indexed in [the roadmap](../roadmap.md).

Record each run in `tests/live/results.md`, "Cloud sessions", with the Claude Code version, and tick it off here; a check that fails gets an issue, and a decision it changes is amended under `docs/adr/`. When every check is done or moved to an issue, this page is deleted.

Most checks need the user: a new session or a routine started at claude.ai/code, or a resume. A cloud session can run the in-session checks itself.

## Setup and the guard (20, 19)

1. **A failing setup script.** An environment whose setup script exits 1. Passes if the session doesn't start, or starts with the plugin's absence obvious and every tool call refused. If it starts unguarded, build the open item of `plugins/wiki/cloud/SETUP.md`, "Still to test" (a project hook in the wiki that refuses everything when `CLAUDE_CODE_REMOTE` is `true` and the plugin isn't loaded) and check again.
2. **Self-update from a stale snapshot.** After a commit lands on wiki-tools `main`, a new session in an environment whose snapshot is older. Passes if `/opt/wiki-tools/.git/refs/heads/main` (or `packed-refs`) is the new `main` and the session start shows `wiki plugin updated <old> -> <new>` once. If the session shows a fresh clone instead, the snapshot was rebuilt: try again later.

## Saving (18)

3. **The holding branch.** A routine's `/wiki:ingest <key> --unattended` with a change that needs permission: the save goes to a holding branch and opens a draft pull request through `gh api -X POST …/pulls` via the proxy, and the next run stops while that branch is there. (Routines saved to the default branch with no stalled prompt, 2026-12-09 and 2026-12-16.)

## Connectors (17)

4. **Google Drive's cloud name,** once the connector is attached in a cloud session; then its pair is added by pull request.

## Not checks

Open work found by the checks, tracked in the roadmap item and issues rather than here: classifying the cloud-only tools in the guard (they pass to Claude Code's own policy now); the contracts' `platforms` don't know the cloud (`{wiki} sources` does); the `ms-teams` folder snapshot lost with each VM; two machines ingesting the same source; the environment's Stop hook asking to push the session branch; Proton Drive (routes in `SETUP.md`); OneNote with a personal account (parked in the roadmap).
