# Plan: the `onenote` source read through the `onenote` plugin

Status: planned 2026-11-29, decided by the user. To be built with `/implement-feature-ai onenote-plugin-reader`. The reader's pull request (draitchbar/aitchbar-ai-tools#5) is merged, with the interface below. Its live tests passed for a personal account on Linux and Windows. A work account is still blocked: the tenant needs a one-time admin grant of `Notes.Read` to the new app. The live end-to-end test in a work wiki waits for that grant.

## Why
The user's wikis read OneNote through two readers:
- the `onenote` plugin of `draitchbar/aitchbar-ai-tools` (personal account; raw REST, device code, a token file);
- a personal skill around the Microsoft Graph PowerShell SDK (work tenant), which two work wikis bind today.

They are merged into one generic, read-only reader: the `onenote` plugin, usable in any session, not only in wikis. The wiki keeps the tool-neutral `onenote` contract (ADR 10, ADR 2). Reader plugins inside wiki-tools are parked (ADR 2, PR #149); none of that machinery is needed here.

## The reader (plan #2, in aitchbar-ai-tools, built there by its own session)
The user's decisions for the reader, with their order of criteria: Windows and Linux, then token security, then ease of setup.
- **Code:** rewritten in Python (standard library only) behind a bash launcher that fails closed, like the `proton` reader; A's and the work skill's behaviour is the spec. No Graph SDK, no PowerShell; GET requests only, to `graph.microsoft.com` only. Tests run in-process.
- **Commands:** one command interface with JSON output. Section paths are accepted as well as ids, and `status` doubles as the scope report.
- **Fixes from the work skill:**
  - paging with `$skip` (the 100-page cap, Caveats "Paging");
  - always-fresh reads;
  - its text rendering carried over exactly (a golden rendered by the skill's own converter pins it), so existing snapshots still compare;
  - a `files` command.
- **Account:** one account per machine, from a local config file (tenant, client id, optional `out_root`). A work account uses a new app registration with only `Notes.Read` consented. The scope check refuses anything beyond `Notes.Read` and the sign-in scopes.
- **Sign-in:**
  - browser sign-in (PKCE), run by the user in a terminal;
  - device code kept for personal accounts and machines without a browser;
  - an access token from `ONENOTE_ACCESS_TOKEN`, for an Actions run ([OneNote cloud plan](onenote-cloud.md)); work accounts only, since a personal account's token can't be checked for its scope.
- **Token storage:** DPAPI on Windows; a 600 file on Linux, which relies on disk encryption.
- **Out of scope:** Teams; the plugin stays named `onenote`.
- **The guard stays as it is** (the user's decision, 2026-11-29). A wiki binds one rule for the reader's script, run from the user's clone of aitchbar-ai-tools, as the `proton` reader is: the guard refuses commands naming `.claude/plugins/` (`docs/guard.md`, "Known false positives"). A rule per section was weighed and not taken.

The interface the wiki binds, final in plan #2's pull request (draitchbar/aitchbar-ai-tools#5). JSON on stdout; errors on stderr as `onenote: <message>`, exit 1; times UTC `YYYY-MM-DDTHH:MM:SSZ`. A section path is `Notebook > [Group > …] > Section`, case-insensitive; if two sections share a path, the reader refuses and asks for `--id <sectionId>`. Each page lands in `<out-dir>/<title>_<first 12 id chars>/` (`page.txt`, `page.html`, `metadata.json`, `files/`); `page.txt` is `# <title>`, `Created: <created>`, a blank line, then the text, byte-identical to the work skill's rendering (pinned there by goldens, and changed only together with this contract).

| Operation | Command (`bash <clone>/plugins/onenote/scripts/onenote.sh …`) |
|---|---|
| show scope | `status` (`grantedScope`, `write`) |
| list notebooks | `notebooks` |
| list sections | `sections` (`path` with section groups, `modified`) |
| list pages | `pages --section "<path>"` (every page, oldest first, `created`) |
| read page | `page --id <id> --out-dir <dir> --no-attachments --no-images` (fresh; the JSON's `text` is the path of `page.txt`) |
| read section | `section-export --section "<path>" --out-dir <dir> --no-attachments --no-images` (fresh, text only) |
| download page files | `files --id <id> --out-dir <dir>` (empties and refills the page's `files/`) |

## Tasks (wiki-tools)

**T1, contract and docs** (depends on plan #2's merged interface)
- Files: `plugins/wiki/sources/onenote/SOURCE.md`, `docs/sources.md`, `docs/setup.md`, `docs/layout.md`, `docs/plans/onenote-cloud.md`, `docs/roadmap.md`, `docs/adr.md` if a line changes.
- **The contract's Caveats** name the reader seen working: the `onenote` plugin, run from a clone, with the operation table above. They also say that sign-in (`signin`) is the user's, in a terminal, never allowed in settings. The contract stays tool-neutral: the tables are notes, not rules (ADR 10).
- **List new:** one line for a change of reader. If the first ingest after the change finds most pages "edited", diff a few of them. If the differences are only rendering, rewrite those snapshots from the fresh text instead of re-ingesting, and say so in the report.
- **A failed page in a section read:** `section-export` records a page it can't read (`failed`, and `{id, title, error}` in `pages`) and goes on. List new re-reads each failed page with **read page**. What still fails is reported as unreadable, and the cursor isn't moved past that section's modified time, so the page is retried at the next ingest.
- **`docs/sources.md`:** a paragraph like the `proton-files` one: the reader, its setup and its tests live in the `onenote` plugin of aitchbar-ai-tools; here, the contract.
- **`docs/setup.md`** (the sources row) and **`docs/layout.md`** (the `onenote` line) name the plugin.
- **`docs/plans/onenote-cloud.md`:** the reader that takes an access token is the `onenote` plugin's `ONENOTE_ACCESS_TOKEN`. The token must belong to the machine's configured work account (its `appid`/`azp` the config's `client_id`, its `tid` the tenant, its audience Graph), so the workflow writes `config.json` (`tenant`, `client_id`) to `~/.config/onenote-graph/` before Claude runs.
- **Done when:** a contract-only change passes `tests/run-tests.sh` (parity and neutrality tests), and no doc names the personal skill.
- Model: sonnet.

**T2, `onenote` not available in a cloud session** (independent; from the [OneNote cloud plan](onenote-cloud.md), "Separately, now")
- Files: `plugins/wiki/scripts/sources.py` (`platform_ok` and its callers), tests.
- Today `sources.sh list`/`due` report an `access: tools` instance as available in a cloud session even when its `reader` list names only local commands (`Bash(...)`). In a cloud session (`CLAUDE_CODE_REMOTE`), such an instance is reported unavailable, and `due` skips it, with the reason "its reader is a local command; not in a cloud session". An instance whose readers are all connector tools (`mcp__…`) stays available. A mixed instance stays available, since Check names what's missing.
- The rule must stay source-neutral: it keys on the reader items' form, never on a type name (`tests/test_source_neutral.py`).
- **Done when:** there are tests for `list`, `show` and `due`, locally and in a cloud session, with a Bash reader, a connector reader and a mixed reader; `plugins/wiki/cloud/SETUP.md`'s line "`sources.sh list` still reports every source as available" is updated.
- Model: opus.

**T3, end** (the last task, or the coordinator)
- Remove this page and its roadmap item, and add an ADR line if the build calls for one.

## Migration (per wiki with an `onenote` instance bound to the personal skill: two work wikis)
0. **Gate:** the wikis stay on the personal skill until the reader's live step 3 passes: a page read by both readers gives byte-identical `page.txt`. Only the goldens prove it so far.
1. Pull the aitchbar-ai-tools clone. A work account also needs the config file and the new app registration, with `Notes.Read` granted by an admin if the tenant blocks user consent (plan #2's README).
2. Sign in, in a terminal: `bash <clone>/plugins/onenote/scripts/onenote.sh signin --browser`.
3. In the user settings (`~/.claude/settings.json`), replace the skill's allow rule with one read rule per command, since the same script also signs in (the contract's Caveats "Settings"; the plugin's README lists them): `Bash(bash */plugins/onenote/scripts/onenote.sh status)`, `… notebooks)`, `… sections*)`, `… pages *)`, `… page *)`, `… section-export *)`, `… files *)`. `signin` and `signout` get no rule.
4. `/wiki:bind-reader onenote` (the user's step) drafts the new `reader` list and `## Reader` section. Install it with `install-source-file.sh` and commit.
5. `/wiki:ingest onenote` (the user's step). The first ingest must not report most pages as edited (T1's rule covers a rendering drift).
6. Once both wikis have ingested through the plugin, retire the skill's OneNote script only; its Teams part stays.

Citations, `cursor_onenote` and the snapshots carry over: a citation is section, title and created date, and the snapshots are written by the wiki.

## Live test: end to end in one work wiki (the user's steps are marked)
1. Migration steps 1 to 4 in that wiki. `check-settings` and `wiki-check.sh` must be clean.
2. `/wiki:bind-reader onenote` (the user's) runs the contract's Bind tests against the plugin:
   - scope;
   - notebooks;
   - sections with group paths;
   - paging past 100 (a section with more pages than one batch, or a matching independent count);
   - a fresh page with a link;
   - one file.
3. `/wiki:ingest onenote` (the user's): Check reports `Notes.Read` only; List new picks the changed sections; no mass "edited". A new or edited page is ingested and cited. The cursor moves.
4. `/wiki:audit <a page with a OneNote citation>` (the user's): the citation resolves through the plugin.
5. `/wiki:ingest onenote --unattended` (the user's): it runs without a prompt.
6. In a cloud session of the wiki (after T2), `sources.sh due` skips `onenote` with the reason.
7. Results in `tests/live/results.md`, with no names, sections or page titles.

## Not in this plan
- The Actions workflow for unattended OneNote ([OneNote cloud plan](onenote-cloud.md)).
- Readers from installed plugins (parked).
- Teams through Graph.
