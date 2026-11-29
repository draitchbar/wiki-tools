# Plan: two work wikis move their `onenote` instance to the `onenote` plugin

Status: planned 2026-11-29. The contract already names the plugin as the reader seen working; what is left is per wiki. Blocked until the work account's app has an admin grant of `Notes.Read`. Delete this page when both wikis have moved and the live test is recorded.

## Migration (per wiki with an `onenote` instance bound to the earlier reader: two work wikis)
0. **Gate:** the wikis stay on the earlier reader until a page read by both readers gives a byte-identical `page.txt` (the reader's live step 3 in aitchbar-ai-tools). Only the reader's goldens prove it so far.
1. Pull the aitchbar-ai-tools clone. A work account also needs the config file and its own app registration with only `Notes.Read`, granted by an admin if the tenant blocks user consent (the plugin's `docs/setup.md`).
2. Sign in, in a terminal: `bash <clone>/plugins/onenote/scripts/onenote.sh signin --browser`.
3. In the user settings (`~/.claude/settings.json`), replace the earlier reader's allow rule with one read rule per command, since the same script also signs in (the contract's Caveats, "Settings"): `Bash(bash */plugins/onenote/scripts/onenote.sh status)`, `… notebooks)`, `… sections*)`, `… pages *)`, `… page *)`, `… section-export *)`, `… files *)`. `signin` and `signout` get no rule.
4. `/wiki:bind-reader onenote` (the user's step) drafts the new `reader` list and `## Reader` section. Install it with `install-source-file.sh` and commit.
5. `/wiki:ingest onenote` (the user's step). The first ingest must not report most pages as edited (the contract's List new rule for a change of reader covers a rendering drift).
6. Once both wikis have ingested through the plugin, retire the earlier reader's OneNote part only.

A wiki bound to the plugin's earlier `onenote.ps1` (gone from the plugin) moves by steps 2 to 5 without the gate: its snapshots differ from the new format in rendering only, which List new's change-of-reader rule handles. One personal wiki has moved (`tests/live/results.md`, "OneNote through the `onenote` plugin, personal account"); its first ingest that picks a section still has to show the snapshot rewrite and an edited page coming through.

Citations, `cursor_onenote` and the snapshots carry over: a citation is section, title and created date, and the snapshots are written by the wiki.

## Live test: end to end in one work wiki (the user's steps are marked)
1. Migration steps 1 to 4 in that wiki. `check-settings` and `wiki-check.sh` must be clean.
2. `/wiki:bind-reader onenote` (the user's) runs the contract's Bind tests against the plugin: scope; notebooks; sections with group paths; paging past 100 (a section with more pages than one batch, or a matching independent count); a fresh page with a link; one file.
3. `/wiki:ingest onenote` (the user's): Check reports `Notes.Read` only; List new picks the changed sections; no mass "edited". A new or edited page is ingested and cited. The cursor moves.
4. `/wiki:audit <a page with a OneNote citation>` (the user's): the citation resolves through the plugin.
5. `/wiki:ingest onenote --unattended` (the user's): it runs without a prompt.
6. In a cloud session of the wiki, `sources.sh due` skips `onenote` with the reason "its reader is a local command; not in a cloud session".
7. Results in `tests/live/results.md`, with no names, sections or page titles.
