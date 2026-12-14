# Plan: Google Drive and Gmail through the Google Workspace CLI (`gws`)

Status: update 2026-12-13: step O's route (`reader_plugin`, `plugin:<command>`, `{wiki} sources reader`) described below is withdrawn; the `google` plugin ships its own MCP server over its read commands and the wiki binds it with the existing `mcp:` items, as in [onenote-source.md](onenote-source.md) 1.4. Original status: design, 2026-12-03, from three competing designs (graded below), reviewed in three rounds, ready; scope rule changed by the owner 2026-12-04 (decision 1). Two parts: **Part 1**, a generic read-only reader plugin `google` in aitchbar-ai-tools, built there from its own plan (`docs/plans/google-reader.md` there, which took over Part 1's detail on 2026-12-04; summarised here); **Part 2**, the wiki side in wiki-tools: notes in the `google-drive` and `gmail` contracts, steps D and G of [Copilot readers, source by source](copilot-readers.md#steps-d-and-g-google-drive-then-gmail). Indexed in [the roadmap](../roadmap.md). Deleted when step G is done.

## Goal and requirements

Read Google Drive and Gmail into wikis through `gws` (the Google Workspace CLI, https://github.com/googleworkspace/cli; npm `@googleworkspace/cli`; 0.22.5 at design time, pre-1.0, "not an officially supported Google product"), in Claude Code and Copilot CLI. The owner's answers (2026-12-03):

1. **Scope:** both Drive and Gmail in the reader. Wiki side: `google-drive` first (done = a wiki binds a Drive instance to the reader and ingests through it, in Claude Code and Copilot CLI on Linux and Windows, live-proven: step D's bar), then `gmail` in its own pull request (step G).
2. **Timing:** the reader is built now. The wiki side **waits for step O** (plugin readers) and uses its route from the start: `reader_plugin`, `reader_script`, `plugin:<command>` items, run by `{wiki} sources reader <key> <command> [args…]`. No clone-route binding meanwhile.
3. **Where the wiki side lives:** left to the designs; decided below (contract notes).
4. **Sign-in:** one shared gws sign-in, **kept as it is** (2026-12-04, replacing "refuse while the granted scopes are broader than read-only" of 2026-12-03): the reader needs a read scope per service and accepts a superset; a read-only re-sign-in is optional. Other gws use on the machine keeps its access.
5. **The reader's own hook**, in every session where the plugin is enabled, like `proton`: no direct `gws` but help, version and `auth status`; no access to the gws config folder; no non-Markdown file naming gws.
6. **Clients and platforms:** Claude Code and Copilot CLI; Linux and native Windows (Claude through Git Bash, Copilot through PowerShell 7 and `py -3`).
7. **Users:** a skill for everyday reading in any session, plus a stable command interface with a golden test that the wiki contracts rely on.
8. The repos' rules; the claude.ai Google Drive and Gmail connectors stay allowed readers, as alternatives in J1's format. Read-only everywhere.

**Grading:** the requirements as a gate; then maintenance 50%, requirements 30%, ease of setup 20%.

## The design in eight lines

1. **A generic reader plugin `google`** in aitchbar-ai-tools (not named `gws`, so its own paths never contain the word its hook and the wiki guard refuse): `scripts/google.py`, 13 **task-level commands** (`signin`, `status`, six for Drive, five for Gmail), each printing fixed, compact JSON pinned by a golden transcript.
2. **Read-only rests on two guardrails:** a fixed table of GET methods with reader-built parameters, and the plugin's hook. The token may hold write scopes: the gate before every command (`gws auth status` reads Google's tokeninfo) checks only that a read scope is present, and `status` lists the write-capable ones.
3. **The reader pages itself** to the end (never `--page-all`, which stops at 10 pages) and says `"complete": true`, or fails: J1's "complete walks only" holds on this route.
4. **Downloads and non-text reads land in the cwd** (the wiki's instance cache), relative paths, so the wiki's `decode-download` isn't needed on this route.
5. **No people in the output** but a Gmail message's sender: Drive never asks Google for owners, editors or permissions; Gmail drops recipients unless asked.
6. **The hook** (`hook.py`, a `command` and a `powershell` line with a builtin prefilter) works in both clients.
7. **The wiki side is notes in the two existing contracts** (`guard_words: gws`, `probe:`, a known-reader paragraph per contract, two reader-neutral sentences), copied into the instance's per-reader subsection by `/wiki:bind-reader`. **No core change, no wiki reader plugin, no new type.**
8. **Order:** reader spike, R1 (hook), R2 (Drive), R3 (Gmail) in aitchbar-ai-tools now; D and G in wiki-tools after step O.

---

## Part 1: the `google` reader plugin (aitchbar-ai-tools)

The reader is built in aitchbar-ai-tools from its own plan, `docs/plans/google-reader.md` there (draitchbar/aitchbar-ai-tools PR #9, merged 2026-12-04 as `plugins/google/PLAN.md`; moved in PR #11). That file took over this part's sections 1.1 to 1.13 under the same numbers, and is the one source for the reader since; "1.x" in this file means its section. The owner changed its scope rule on 2026-12-04 (decision 1, below).

The reader is general (aitchbar-ai-tools' ADR 5): it doesn't depend on wiki-tools, which is one caller of its public interface (commands, output, exit codes, `status` fields, pinned by its golden files). Within one interface version it only grows. Any other change is a new version that replaces the old one, not kept beside it, with a migration path in the reader's pull request and README and `"interface": N` in `status`; the owner tells callers. So the wiki side follows the reader, not the other way round. What it relies on, interface 1:

- **Plugin** `google@aitchbar-ai-tools` (not named `gws`: its own paths never hold the word its hook and the wiki guard refuse), enabled at user scope so its hook runs in every session (1.9); disabled in wiki-tools' own `.claude/settings.json` (W0).
- **Entry** (1.3): `<py> -I -S -X utf8 <plugin>/scripts/google.py <command> [args…]`, `<py>` being `python3` or `py -3`: an argument list, no shell, stdin empty, cwd the wiki's cache folder for the source, relative arguments; an argument the wiki can't type plainly arrives as the lines of an `@file` the wiki expands.
- **Interface 1** (1.5): 13 task-level commands, `signin`, `status`, `drive-get`, `drive-list`, `drive-find`, `drive-read`, `drive-download`, `drive-revisions`, `gmail-labels`, `gmail-search`, `gmail-thread`, `gmail-message`, `gmail-attachment`, each printing one compact JSON object. Exit codes: 0 ok, 1 Google or gws failed, 2 usage, 3 the gate. Listings say `"complete": true` or fail; downloads and non-text reads land below the cwd; Gmail search takes structured flags plus `--query`; attachments are addressed by MIME part. Within interface 1, fields are only added.
- **The scope gate** (1.4, as of 2026-12-04): the existing sign-in is kept, and a superset of the read scopes is accepted. A Drive command needs `drive` or `drive.readonly`; a Gmail command needs `https://mail.google.com/`, `gmail.modify` or `gmail.readonly`. A command whose service has no read scope refuses (exit 3), naming the scope to add. Other scopes, write scopes included, don't refuse.
- **`status`** (1.5, as of 2026-12-04): `{"interface":1,"gws":"0.22.5","min":"0.22.5","signed_in":true,"scopes":[…],"read_only":false,"writable":["drive","gmail.modify",…],"drive":true,"gmail":true}`, short scope names. `writable` lists the write-capable scopes; `read_only` is true only when `writable` is empty; `drive`/`gmail` say a read scope for the service is granted. Exit 0 when signed in, even with write scopes; exit 3 when neither service is readable. (The `refused` field of the 2026-12-03 design is gone.)
- **Read-only** rests on the reader's fixed table of GET methods (1.6) and its hook (1.7), both guardrails, as in the `proton` plugin; not on the token, which can write, send and delete. A way past the hook (`g''ws`, a script, `eval`) or a reader bug could change Drive or send mail.
- **The hook** (1.7): refuses the command word `gws` but help, version and `auth status`; the gws config folder in any tool; non-Markdown writes naming `gws`. The reader's own calls pass.
- **The golden** `tests/google/wiki-contract.golden` (1.10) pins interface 1; it changes only with a new interface version (ADR 5 there), which the contracts here then follow.

## Part 2: the wiki side (wiki-tools)

### 2.1 Where it lives: notes in the contracts
The two existing contracts carry the reader's notes, as `## Bind` does for the connectors today (ADR 2 and 10), and `/wiki:bind-reader` copies them into the instance's per-reader subsection `### plugin:google` (`copilot-readers.md`, "Data model", per-reader notes). No wiki reader plugin (design C, costed below: ~350 core lines and a new instance key after J1, to move ~40 lines of prose), no new type (ADR 10). The parked row **Reader plugins for connector workarounds** fired on "the first reader with code starts (the `gws` reader)"; the code lives in a generic reader that runs through O's runtime, so the row's code trigger is answered without it, and J1's per-reader notes answer its second-reader trigger. **Core changes: none.**

### 2.2 Step D: `google-drive/SOURCE.md` (one pull request, after step O and R2)
- **Frontmatter:** `guard_words: gws`; `probe: show scope, get item` (J1's field; a connector binding without show scope probes with get item). The minimal reads, named in the contract as J1 requires: **show scope** with no argument; **get item** on the instance's first folder ID.
- (Already shipped as **W0**, when R1 merged: wiki-tools' own `.claude/settings.json` disables `google@aitchbar-ai-tools` beside `proton`, since the plugin is enabled at user scope (1.9) and its hook would refuse this repo's own fixtures, tests, `grep gws` and commit messages; a running session is restarted after it. S6 confirms Copilot honours it; if not, the Copilot development notes say to disable it by hand.)
- **Operations, reader-neutral** (two sentences): **read file** — "A reader that saves a file it can't render as text into `<cache>` (it says where): read that file with the core file-reading rules." **download file** — "A reader that writes below `<cache>` given a path relative to it: pass `<folder path>/<path below the folder>`, through `'@<file>'` when the call form can't carry it."
- **`## Bind`, "Known reader: the `google` plugin"** (~15 lines): `reader_plugin: google@aitchbar-ai-tools`, `reader_script: scripts/google.py`; `show scope: plugin:status`, `get item: plugin:drive-get`, `list folder: plugin:drive-list`, `search by name: plugin:drive-find`, `read file: plugin:drive-read`, `download file: plugin:drive-download`, `list revisions: plugin:drive-revisions`. Fixed arguments, in the call form (`docs/guard.md`, "The call form"): `drive-list <id> --since <last_checked>` (and `--folders` for the walk); `drive-read <id> --to '<folder path>/<path below>'` (`--comments` for Docs when comments matter); `drive-find <name> --in <parent>`. Facts: listings are complete (`"complete": true`); search is exact; show scope exists: Check's **Scope** step reports `status` and, when `writable` isn't empty, warns, as for any reader that can write, that read-only rests on the reader's GET-only commands and its hook, not on the token (no deny rules are needed: only bound commands run); it doesn't block. Check also **stops** when `status` says an `interface` other than 1: the reader has replaced the interface these notes were written for, and its README gives the migration path (the contracts follow in a wiki-tools pull request). A missing read scope shows as `"drive": false` and the Drive commands exit 3 naming the scope to add: Check stops on that (get item fails); downloads land in `<cache>`, so no `decode-download`; no `reader_deny` (only bound commands run; sign-in and writes aren't commands). Quirks: Sheets, and uploaded Office files, are saved and read with the core file-reading rules, which need LibreOffice (the connector rendered them as text: a small regression on this route, said in Caveats; an uploaded `.pptx`, which the core rules don't list, is converted with LibreOffice `--convert-to pdf` or listed as not read); no older revision of a Google-native file; exports capped at 10 MB. Inside a wiki the `google:drive` and `google:gmail` skills can't be used (plugin folders are protected); the ingest runs the reader. `sources show`'s sign-in line runs `signin`, which prints the terminal steps. Setup: the plugin's README. Keep instance keys free of the letters `gws` (the guard word is a substring).
- **Caveats:** "Readers seen working" gains the plugin after D's live run; the "Planned: … `gws` …" sentence goes. **Read-only** gains a clause for this reader: with the `google` plugin it rests on the reader's GET-only commands and its hook, since the shared sign-in may hold write scopes (`status` lists them under `writable`).
- **Tests (ADR 6, in-process):** an instance fixture binding `plugin:` items with connector alternatives validates against `operations:` and `probe:`; guard fixtures: `gws drive files list` and `bash -c "gws …"` refused in a wiki, `{wiki} sources reader gdrive drive-list 1AbC --since 2026-11-01` allowed, a non-Markdown write naming `gws` refused. No fake gws here: the interface is pinned by the reader's golden.
- **Docs:** `docs/guard.md`'s false-positive table gains the `gws` substring (any command, commit message or non-Markdown write in any wiki).
- **Done** (step D's bar): `/wiki:bind-reader`, `/wiki:ingest`, a second ingest from the date, `/wiki:audit` on a cited page, one direct `gws` refused by both the guard and the reader's hook, and a connector-bound instance still ingesting; Claude and Copilot, Linux and Windows. L3 (the hook under Copilot on Windows) first.

### 2.3 Step G: `gmail/SOURCE.md` (one pull request, after D and R3)
- **Frontmatter:** `guard_words: gws`; `probe: show scope, list labels`; minimal reads: **show scope** with no argument, **list labels** with no argument.
- **`## Bind`, "Known reader: the `google` plugin"** (~15 lines): `show scope: plugin:status`, `search threads: plugin:gmail-search`, `read thread: plugin:gmail-thread`, `thread dates: plugin:gmail-thread` (with `--dates`), `list labels: plugin:gmail-labels` (with `--counts` followed by the instance's labels), `read message: plugin:gmail-message`, `download attachment: plugin:gmail-attachment`. Facts: **List new** passes the instance's labels, senders, recipients and `exclude` terms as flags and the window as `--after`, never a raw query, in the call form: an address quoted (`--from 'x@example.com'`), a label with a space quoted (`--label 'Team X'`), an `exclude` term without its leading `-` (`--exclude category:promotions`), and a label or term with `( ) ' & !` as `'@<file>'` lines (one flag and value per line); the user's filter, and **Resolve citation**'s search by subject, go as `--query` through `'@<file>'`; every search is complete, so **Full pages** splitting doesn't apply; search gives `newest`, so **thread dates** is needed only for a history-row thread whose `newest` is missing; attachments are addressed by part, stable across reads (the "ID from a read just before" rule is harmless here); bodies are plain text; recipients only with `--recipients`. `download attachment` writes `attachments/<file name>` below `<cache>`.
- **Scope** and **Caveats** as in D, with `"gmail"` and the Gmail read scopes (`https://mail.google.com/`, `gmail.modify`, `gmail.readonly`). **Tests** as in D, for the Gmail binding and probe; `tests/fixtures/sources/edge.out` holds the Gmail contract's text verbatim and is re-recorded (D likewise for any Drive text it holds). **Done** as in D.
- When G is done: the roadmap item goes; ADR 2's consequence on reader plugins and ADR 10 gain one clause each ("a reader with code ships in its own generic plugin, run by `sources reader`; the type's contract keeps the notes"); the parked row is narrowed (below); this plan is deleted.

### 2.4 Existing wikis, cloud, Copilot
- **Connector-bound wikis:** unchanged and valid. The one behaviour change at D's merge: a direct `gws` command (and the letters `gws` anywhere in a shell command or non-Markdown write) is refused in **every** wiki, since guard words load from every standard contract. Moving an instance to the reader is an optional `/wiki:bind-reader` run that keeps the connector items as alternatives (J3).
- **Cloud sessions:** `plugin:` items aren't usable there (ADR 17): Gmail keeps its connector's cloud name; Drive stays local-only (unpaired). A wiki bound to both selects the connector in the cloud.
- **Copilot:** the same binding serves Copilot through O's plugin lookup (no Google connector is listed for Copilot).
- **The config folder in a wiki:** the wiki guard doesn't refuse a Read of `~/.config/gws/` ("reads in general" are not covered, `docs/guard.md`); the reader's hook does where the plugin is enabled. The setup enables it at user scope; the contracts' setup note says so. Where it isn't enabled, a Read stays possible (the stored credentials are keyring-encrypted): a named gap.

## Delivery, across both repos

| Phase | Repo | Pull requests | Depends on | Live checks |
|---|---|---|---|---|
| S spike | aitchbar-ai-tools | results in the README and fixtures (with R1) | — | S1 to S7 |
| W0 | wiki-tools | one line in `.claude/settings.json`: `"google@aitchbar-ai-tools": false` | R1 merged (before the owner enables the plugin) | restart the session; S6 for Copilot |
| R1 hook | aitchbar-ai-tools | one | S | hook tests in CI |
| R2 Drive | aitchbar-ai-tools | one | R1 | L1 |
| R3 Gmail | aitchbar-ai-tools | one | R2 | L2 |
| D | wiki-tools | one | step O, R2 | L3 first; D's done run |
| G | wiki-tools | one | D, R3 | G's done run |

Each pull request ships alone. Interface 1 only grows (R3 appends Gmail), and the contracts add a reader without changing an operation, so no phase changes a format a later one needs.

## Size, removals, ADRs
- **aitchbar-ai-tools:** ~1,650 product and prose lines, ~1,100 test lines; nothing removed.
- **wiki-tools:** 0 core lines; ~40 contract lines added, ~4 removed (the "Planned" sentences); ~80 test lines; a `docs/guard.md` row.
- **Removed or simplified:** on this route, `decode-download`, Gmail's **Full pages** splitting and the "read-only not verified" Scope result; the roadmap item and the parked row's `gws` trigger when G is done.
- **ADRs (wiki-tools):** 2 and 10, one clause each, recorded when G is done. No change to `AGENTS.md`, `CONTRIBUTING.md` or agent files in wiki-tools.
- **aitchbar-ai-tools `CLAUDE.md`:** 1.11, accepted by the owner.

## Decisions taken by the owner (2026-12-03)
1. **Scopes: a read scope must be present; a superset is accepted** (2026-12-04, replacing the exact allowlist taken 2026-12-03: identity, `drive.readonly`, `drive.metadata.readonly`, `gmail.readonly`, anything else refused). The existing sign-in is kept and other gws use on the machine keeps its access. The cost: the token can write, send and delete, so read-only rests on the reader's GET-only method table and its hook, guardrails rather than a boundary, as in `proton`; `status` reports `writable`, and the wiki's Check warns on it.
2. **aitchbar-ai-tools `CLAUDE.md`** changes (1.11): the launcher clause and the three rule lines, both accepted; rule (b) now names the method table and the hook, not a scope gate (2026-12-04).
3. **One plugin, organised per service** (1.1), not a plugin per service; Google Tasks later, outside this plan.

## Risks and open checks
1. **The token can write** (decision 1): a way past the hook or a reader bug could change Drive or send mail. Mitigation in the reader (1.13, risk 3): GET methods only, asserted by a test; the hook; `status` reports `writable`, and Check warns.
2. **gws churn** (pre-1.0) stops every caller until a reader PR; fail closed.
3. **Gate cost** (~1 s per command; S4).
4. **The `gws` guard word** is a substring in every wiki: new false positives at D's merge (`docs/guard.md`).
5. **Copilot on Windows** (the `powershell` hook line, the direct `py -3` start, gws's native `.exe`): S6, then L3 before D.
6. **A new reader interface** (ADR 5 there) replaces interface 1 without waiting for wiki-tools: Check's interface stop (2.2) catches it before an ingest; the contracts then follow the migration path in a wiki-tools pull request.
7. Step O's shape (`reader_plugin`, `reader_script`, `'@<file>'` lines, cwd) is taken as `copilot-readers.md` fixes it; if O changes it, Part 2 follows; Part 1's interface doesn't depend on it beyond 1.3.

## Rejected alternatives (graded)
Gate first, then maintenance 50 / requirements 30 / setup 20.

| Design | Gate | Maint. | Req. | Setup | Score |
|---|---|---|---|---|---|
| **A** passthrough: `call <method> '@params.json'` over 9 GET methods with parameter allowlists, `download`, `attachment`; queries and JSON in contract notes; plugin `google` | passes | 6: the interface is Google's raw API and gws's; every wiki call writes a JSON `@file` first; queries live in contract prose | 7: the model composes JSON per call; Gmail search gives no subjects (a contract change) | 7 | 6.5 |
| **B** task-level, plugin `gws`, no `.sh` launcher, structured Gmail flags, non-text reads saved | passes | 7: one place for gws changes, ~700 lines of normalisation | 9 | 7 | 7.6 |
| **C** two layers; recommended collapsed to contract notes; plugin `google`, task-level, attachments by MIME part, a skill launcher kept | passes (C-full, a `google-reader` wiki plugin, only if J1 reserves a new instance key) | 7.5 | 8.5 | 7 | 7.7 |
| **C-full** the wiki reader plugin | strains requirement 2 (a new instance key after J1 locks older copies out) | 4: ~350 core + 250 test + 160 plugin lines, six mechanisms, for ~40 lines of prose (PR #149's trade, ADR 2) | 6 | 6 | — |

**Distilled:** C as the backbone (name, task-level commands, part-addressed attachments, the launcher kept for the skill), with B's structured Gmail search flags, `drive-read` saving non-text files instead of refusing them, the `.env` check and environment scrubbing instead of refusal, and the separate `hook.py`; A's verified facts (status reads tokeninfo; the token variables' precedence; the revoke step). Rejected on their own: a clone-route binding before step O (the owner's timing answer); a reader-own config folder (the owner chose one shared sign-in); a passthrough with JSON parameters (A); a wiki reader plugin (C-full).

## Review outcomes
Round 1 (adversarial, fresh context; 0 blocker, 2 major, 10 minor; all taken):
- **M1** a `.env` in a parent folder refills the token variables after the reader drops them (gws's `dotenvy::dotenv()` walks up): the refusal now covers the cwd and every parent (1.4), with a test; S5 only confirms.
- **M2** the plugin's user-scope hook would refuse wiki-tools' own D and G work: wiki-tools' `.claude/settings.json` disables it (W0); S6 checks Copilot honours it.
- **m1** Claude runs hook commands with `/bin/sh`: the `command` line uses proton's `exec bash` pattern and a `prefilter.sh` (1.7).
- **m2** call-form notes for addresses, labels with spaces, `exclude` terms and `( ) ' & !`, and Resolve citation's subject search (2.3).
- **m3** `tests/fixtures/sources/edge.out` re-recorded with the contract text (2.3).
- **m4** a relative `--to` need only stay below the cwd (1.5).
- **m5** `--counts` for named labels only; S7 measures cost and concurrent token refreshes, with a serial fallback.
- **m6** Sheets and Office files need LibreOffice on this route, PPTX converted or listed: a named regression (2.2).
- **m7** `google.py` re-estimated at ~1,000 lines, Gmail split out from the start.
- **m8** part IDs `0.1` accepted.
- **m9** a `signin` command for `show`'s sign-in line; the probes' minimal reads named in both contracts.
- **m10** the skill is refused inside wikis (plugin folders protected): said in the skill and the contract note.

## Evidence
- wiki-tools: `docs/adr.md` 2, 3, 10, 11, 17; `docs/plans/copilot-readers.md` §2 ("Data model", "Plugin readers"), Steps D and G; `docs/plans/installed-plugin-readers.md` "Data model" (withdrawn 2026-12-10, `docs/plans/onenote-source.md`); `docs/plans/teams-reader-plugin.md` ("Pattern for the other sources", "Later: readers with code"); `plugins/wiki/scripts/guard.py` (call-form exemption from guard words, lines 141-143; `contains_any` on guard words, 2458, 2538; guard words from every contract, 1585); `plugins/wiki/sources/google-drive/SOURCE.md`, `gmail/SOURCE.md`; `docs/guard.md`.
- aitchbar-ai-tools: `CLAUDE.md`; `plugins/proton/` (`guard.sh`, `drive.sh`, `drive.py`, `hooks.json`, README); `tests/proton/wiki-contract.golden`.
- gws 0.22.5: `gws --help` (flags, `--page-limit` default 10, exit codes, environment), `gws auth --help`, `gws auth login --help` (`--readonly`, `-s`), `gws schema drive.files.export` (10 MB), masked `gws auth status` (26 scopes, `token_valid`), the npm layout (`run.js` → `bin/<native>`), the binary's tokeninfo URL; https://github.com/googleworkspace/cli (`auth_commands.rs`, README "Precedence", `.env`).

Round 2 (0 blocker, 1 major, 3 minor; all taken; the 11 other round-1 fixes verified):
- **N1** the `.env` refusal of round 1 fired on any `.env` (most project folders, a `~/.env`), against requirement 7: it now refuses only a `.env` that sets a `GOOGLE_WORKSPACE*` or `GWS_*` name, or can't be read (1.4), with three tests.
- **n1** the wiki-tools disable line ships as its own one-line pull request, W0, when R1 merges, not with step D (which waits for step O).
- **n2** delivery table S1 to S7; the gate's cost note corrected (no `gcloud`; the enabled-APIs lookup when a project id is set); `--counts` with the instance's labels in Gmail's note.
- **n3** the gate runs for every command but `signin`.

Round 3 (0 blocker, 0 major, 1 minor; taken): **p1** the `.env` key check ignores case and a leading `export` (1.4), with a test. The reviewer judged the design ready; its grades: gate passes, maintenance 7.5, requirements 8.5, setup 7.

Owner review of the hand-back (2026-12-03): one plugin with per-service modules and skills (`google:drive`, `google:gmail`) instead of one `google:reader` skill; per-service plugins considered and rejected (shared runner, gate and hook can't be shared across plugins; one shared sign-in couples their allowlists); Google Tasks later, outside this plan; the exact scope allowlist kept; both `CLAUDE.md` changes of 1.11 accepted.

Owner change (2026-12-04): the exact allowlist replaced by "a read scope must be present; a superset is accepted", keeping the existing sign-in (decision 1). Part 1's detail moved to aitchbar-ai-tools' plan (now `docs/plans/google-reader.md`), which carries the change; Part 2's Scope step, Read-only caveat and risks follow it here.

Owner decision in aitchbar-ai-tools (2026-12-05, its ADR 5): its readers are general, with a versioned public interface; wiki-tools is one caller. Part 1's summary says so, and Check stops on an interface other than 1 (2.2; risk 6).
