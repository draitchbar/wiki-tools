# Plan: Copilot readers, source by source

Status: design draft, 2026-12-03, from three competing designs (graded below); reviewed in three rounds; ready; the owner's five decisions taken 2026-12-03, all as recommended (section 9, see [Review outcomes](#review-outcomes)); J1 waits only for the spike. C1 to C4 done 2026-12-03 (`docs/adr.md`, 22; C4 merges after the owner's Gmail, Drive and Proton wikis are rebound); the rest not started. Replaces phases 3 to 5 of `docs/plans/copilot-wiki-support.md` (its sections 6, 9 and 12 point here) and the approved plan `docs/plans/installed-plugin-readers.md` (absorbed; its decisions and the ADR changes the owner accepted there stand, except where "Changed" below says otherwise). Indexed in [the roadmap](../roadmap.md). Deleted when the codebase step is done.

## Goal and requirements

Every source type works in GitHub Copilot CLI on par with Claude Code, **one source at a time**, after a **clean-up** that removes what phases 1 to 2 left behind. The owner's answers (2026-12-03):

1. **Clean-up first:** the Copilot plan's phase 5 items that don't depend on readers (the old `.sh` shims and the guard's old script form, from **2026-12-10**; `py_version.py`; the ADRs already earned) and the code-size plan's phases 1 and 2. `git.sh`/`gh.sh` to Python waits for the codebase step.
2. **All seven types:** `jira`, `ms-teams`, `onenote`, `proton-files`, `google-drive`, `gmail`, `codebase` (absorbs the Copilot plan's phase 4). **Done** for a source: a wiki binds it and ingests it (researches, for `codebase`) in Copilot CLI on **Windows and Linux**, under the same guard as Claude Code, proven by a **live run**; Claude keeps working throughout. Work outside this repo is the source's named prerequisite, in its own repo.
3. **`installed-plugin-readers.md` absorbed:** built once, for both clients, on `wiki.py`.
4. **Grading:** requirements as a gate; then maintenance 50% (including value per pull request), requirements 30%, ease of setup 20%.

Constraints: `AGENTS.md`, `CONTRIBUTING.md`, the ADRs; unattended Copilot runs stay out of scope (ADR 21); interactive Copilot only. The end state is conditional: steps D and G rest on the `gws` reader, which doesn't exist yet, and step T on Work IQ, a preview.

## The design in eight lines

1. **Clean-up in four pull requests:** size limits; one shared `main` with each command as a core and a thin `main`; everything moved to the call form; then (after 2026-12-10) shims, the guard's old script form and `py_version.py` removed, `py-launch.sh` cut to a fail-closed tombstone kept for good, and the earned ADRs recorded.
2. **A spike** on Jira, Work IQ and the plugin layouts settles every fact that could change the format before it is fixed.
3. **The instance format is fixed once,** in the first reader pull request, for every form a later source needs (several items per operation, `mcp:<server>/<tool>`, `@copilot` items, `plugin:<command>` with `reader_plugin`/`reader_script`, cursor groups, per-reader notes). An older plugin copy reads a later form as a broken binding and locks the other client out of the wiki; fixing the format once avoids that at three points.
4. **Behaviour grows per source:** each source's pull requests add only what it needs first (Jira: `mcp:` rendering, Copilot's exact MCP names in the guard, the session surface, the probe, the merged bind; OneNote: plugin readers for both clients).
5. **No client switch in the guard;** the scripts read one session marker to say which reader items this session can use.
6. **Every ingest, research and audit starts by selecting its readers against the live tool list** (`sources select`: the first candidate present per operation, in binding order) **and making the probe call** (the first entry of the contract's `probe:` list that the instance binds and the session has), before any state changes; no usable reader is "no reader in this session", skipped with nothing changed.
7. **Reader plugins are started by `wiki.py`** (`{wiki} sources reader <key> <command>`), a `.py` entry directly, a `.sh` one through `run-wrapper.sh`; no shell between the model and the reader. The reader runtime lives in a new module, `readers.py`.
8. **Order:** Jira, Teams (both MCP; Work IQ is already connected in the owner's Copilot), OneNote, Proton, codebase, then Google Drive and Gmail (gated by the `gws` reader outside this repo).

## 1. Clean-up

### The date gate
ADR 19 (`docs/adr.md:256`, `docs/development.md:11`): a `hooks.json` change keeps the previous launch lines working for a week, because a cloud session runs its snapshot's `hooks.json` until the environment is rebuilt. `hooks.json` last changed in b5bb0ab (2026-11-30), so the hook-line shims may go from 2026-12-07. The owner's **2026-12-10** (a week after the last shim change, 8f03e55, #183, 2026-12-03 08:30 CET) is used for all removals: C4 merges after 2026-12-10 08:30 CET. Condition: no pull request changes `hooks.json` before C4, or the date moves to a week after it. C4's description quotes `git log -1 --format=%cI -- plugins/wiki/hooks/hooks.json`. **Waived by the owner, 2026-12-03:** the wikis' cloud environments are not important and are rebuilt after the merge, so C4 waits only for the rebind; the week rule (ADR 19) stays for later `hooks.json` changes.

**An older snapshot after C4.** Its guard line sources `py-launch.sh` (`tests/conftest.py:576-577`). With the file gone that line exits 1 (or 127), and a hook exiting 1 or 127 lets the command run in Claude (`docs/development.md:111`; `onFailure: "block"` is proven only for a timeout, `:113`). So C4 **keeps a tombstone `py-launch.sh`**: a few lines that print "this cloud environment's snapshot is too old; rebuild it" and exit 2, sourced or executed. One test runs the old guard line against it and expects exit 2. The tombstone stays indefinitely (it is a few lines; removing it would reopen this for any snapshot still that old), with no removal step. The old SessionStart lines (`schema.sh`, `cloud-update.sh`, `sync-status.sh`) may fail open: they then print an error, and the session has no schema, no update and no status until the rebuild, while the guard line still refuses every call. `plugins/wiki/cloud/SETUP.md` says so.

### C1. Size limits (code-size phase 1, `docs/plans/code-size.md`)
As planned (ruff `C901`, `PLR0911/0912/0913/0915`, `RUF100`; a `noqa` per offender naming the new ADR; `tests/test_code_size.py`), with **re-measured ceilings**: `guard.py` 2580, `sourcelib.py` 1293, `save.py` 1005, `sources.py` 746, `wiki_check.py` 642 (000e21d). The size ADR lands here. No behaviour change.

### C2. One `main`, each command a core plus a thin `main` (code-size phase 2)
`sourcelib.run_main`, one `Die`, `home()`, `cache_dir(root, key)`; `file_snapshot`, `sync_status`, `ocr`, `decode_download` and `wrapperlib`'s helpers converted; the four hand-built cache paths go. Before the readers because `readers.py` and `plugin_layout.py` are written core-first from the start.

### C3. Everything to the call form (no guard change)
- Skills' `allowed-tools` lines for `decode-download.sh`, `file-snapshot.sh`, `ocr.sh` (`ingest`, `audit`, `clarify`) go: the guard's `allow` covers the call form.
- Contract bodies switch to `{wiki} decode-download`, `{wiki} file-snapshot <key> compare|save`, `{wiki} install-source-file` (`gmail`, `google-drive`, `ms-teams`, `onenote`, `proton-files`; 13 references). `ocr.py`'s and `decode_download.py`'s `USAGE` strings name the call form.
- **The gap the old form still covers** (paths the grammar can't carry: Claude's absolute `tool-results/*.bin`, names with `( ) ' & !`, a leading `/`): any positional of `ocr` and `decode-download`, input **and** destination, may be `'@<file>'`, a relative file below the wiki or the key's cache folder whose first line is the real value, read as data by the core, which applies today's checks to it. One helper defines the meaning once (`sourcelib.at_file`); O2 builds on it for reader arguments, with a lines variant (it takes the first line only). The grammar doesn't change (`guard.py:701-705` accepts `'@…'` today); the guard's messages stop calling it "the pattern file" (`guard.py:704`).
- **The cache `Edit` rule for `gmail` and `google-drive`,** so writing the path file doesn't prompt and an unattended ingest can write it. It must not turn an existing wiki's `wiki-check` red: a rule in a contract's `read_tools` is required, and a missing one fails at `wiki_check.py:208`. So it is not put in `read_tools`. Instead the contract gains `recommended_tools:` (one key, `contract.py`), each item a rule and the operation it serves: `- Edit(~/.cache/wiki-sources/*/*/**) (download file)`. The key is for this class of rule only: one that spares a prompt, never one that protects. `bind-reader` drafts the rule as a `reader_allow` item (the cache shape `_CACHE_ALLOW` accepts, `sourcelib.py:664`, so no older copy reads it as broken). `settings_check` returns a third list: a recommended rule missing from both the settings and the instance's `reader_allow`. `wiki-check` and `check-settings` report it **WARN** when the instance binds the operation it serves (Drive's download file, Gmail's download attachment), INFO otherwise, never a failure. WARN is a new line kind in `wiki-check` (today only `fail` and `info`, `wiki_check.py:156-161`): printed like a failure, it leaves the exit code alone. `wiki_check.py` sits at its ceiling (642), so C3 raises it by the few lines `warn` takes, saying why. The text: "`<key>`: without the cache rule a download whose path needs a path file prompts, and an unattended run is denied it; rebind with `/wiki:bind-reader <key>` (its `reader_allow` item: `Edit(~/.cache/wiki-sources/*/*/**)`), or add the settings line `{wiki} sources settings <type> --key <key>` prints". Once rebound it is a `reader_allow` item and required, as every one is today. `settings_check` grows by about 15 lines; C3 raises `sourcelib.py`'s ceiling by that much, saying why.
- `sourcelib._HELPER_ALLOW` becomes a **legacy shape**: still valid (an instance file must not turn broken, which would block the wiki), never drafted, never rendered; `wiki-check` reports the item and a matching settings rule as INFO "no longer needed". `bind-reader` stops drafting helper items (`bind-reader/SKILL.md:62`), and the ms-teams and onenote `## Bind` text on `reader_allow` (`ms-teams/SOURCE.md:108`, `:159`; `onenote/SOURCE.md:65`) changes with it. ADR 11's `reader_allow` paragraph amended.
- `ingest/reading-files.md` loses its old-form fallbacks. `KEPT_SCRIPTS` in `tests/test_agent_files.py` empties and the test inverts: no skill or contract names a core `.sh` script.
- **Existing wikis:** old settings rules naming the helper `.sh` scripts are reported INFO "no longer needed". `gmail` and `google-drive` instances get the WARN or INFO line above until rebound; `wiki-check` stays green. **Rebind them before C4 merges:** on Linux Claude's saved download is always an absolute `tool-results/*.bin` path, so after C4 the path file is the only route, and without the rule unattended Claude runs (`claude -p`, cloud routines) are denied downloads and interactive ones prompt. C3's release note says so, and C4 waits until the owner's Gmail, Drive and Proton wikis are rebound.

### C4. Removal (merge after 2026-12-10 08:30 CET)
- **Removed:** `schema.sh`, `cloud-update.sh`, `sync-status.sh`, `sources.sh`, `lint.sh`, `wiki-check.sh`, `save.sh`, `ocr.sh`, `decode-download.sh`, `file-snapshot.sh`, `install-source-file.sh`, and `py-launch.sh` down to its tombstone (about 490 bash lines); `py_version.py` and its `mypy.ini` entry. `py-run.sh` stays, trimmed to what `lib-source.sh` needs (`_pr_find`, `_pr_call`), until K.
- **`scripts/pii-check.sh`** sources `py-run.sh` today (`scripts/pii-check.sh:11-13`). In C4 it finds Python itself and keeps everything `_pr_call` gives it today: `py -3` on Windows, `python3` elsewhere; the 3.11 floor (an older Python exits 2, not run); `-I -S -X utf8` (UTF-8 for the denylist's non-ASCII letters on Windows); under Git Bash `MSYS2_ARG_CONV_EXCL='*'` and the script path in native form. None found or too old: exit 2, so the push hook blocks. `tests/test_pii_check.py` gains the old-Python case. A `scripts/pii*` change: the owner reviews it (`CONTRIBUTING.md`, "Trust").
- **Guard:** stops accepting plain calls of core `.sh` scripts (`CORE_SCRIPTS`' `.sh` paths, `LOOKALIKE_ENDS`, `_DIAG_SOURCES`' `sources.sh` form, the `save.sh` plain-call path); `MODEL_CALLABLE` becomes a literal set; the text rule refusing anything naming `save.sh` stays. Plain calls of `sources/*/*.sh` and wikis' local `.sh` wrappers stay accepted (codebase until its step; local types beyond it). **A tightening only**, said in the commit.
- **Tests:** `test_hooks_skew.py` keeps one case (the old guard line against the tombstone, exit 2); `OLD_HOOK_LINES`' other lines, `test_py_launch.py`, the launcher cases of `test_py_run.py` and `test_bash_scripts.py` removed; fixtures calling an old form become `block-` fixtures with the call-form hint; `--e2e` green on both OSes.
- **Other files naming the old forms** (each found by grep at 000e21d): `.shellcheckrc` (line 2's sourced-library list), `docs/layout.md` (`:42-57`), `plugins/wiki/cloud/SETUP.md` (`:87`, the old lines; `:115`, `file-snapshot.sh`), `plugins/wiki/git-hooks-off/README` (`save.sh`), `.claude/skills/new-source-type/SKILL.md` (`lib-source.sh`, until K), `docs/development.md`, `docs/guard.md`.
- **`AGENTS.md`:** the Python list loses `py_version.py`; "Modules run only through `wiki.py` (hooks, call form, `.sh` shims via `py-run.sh`); `guard.py` only from `hooks.json`'s guard line, whose tail fails closed, or `py-launch.sh` (old cloud lines, fails closed) until phase 5" becomes "Modules run only through `wiki.py` (hooks, call form); `guard.py` only from `hooks.json`'s guard line, whose tail fails closed". `AGENTS.md` with `CONTRIBUTING.md` is 8173 bytes against the 8192 limit (`tests/test_agent_files.py:44`), so every `AGENTS.md` change in this plan is net shorter.
- **ADRs recorded:** 4 rewritten (Python through one entry point, no shims or launchers but the tombstone); 19 amended (the week rule stays for future `hooks.json` changes; the old lines fail closed through the tombstone); 3 amended (the call form; Copilot's tool classes; source denies in both clients); 9 extended from repo development to the plugin; a new **"Two clients, one plugin"** (entry point, hooks, context and skills for both clients; no client switch in the guard), amended per source below. The approved plugin plan's new decision is folded into it at step O.

## 2. The reader mechanism: what is built when

| Part | Built in | Files |
|---|---|---|
| **Format:** alternatives, `mcp:`, `@copilot` (decision 5, accepted), `plugin:`, `reader_plugin`/`reader_script` (`.py` or `.sh`), cursor groups, per-reader notes, `probe:` in contracts, forward tolerance | J1 | `contract.py`, `readers.py`, `sourcelib.reader_errors` |
| `mcp:` rendering to Claude rules (with the cloud pair) and to Copilot names; denies under every name; `guard.add_reader` expands `mcp:` items into `limits`, `free` and `named` | J1 | `contract.py` (parsing, names), `readers.py` (Claude rules), `guard.add_tool_names`, `guard.add_reader` |
| Session surface (`claude-local`, `claude-cloud`, `copilot`) replacing the cloud-only `local_reader`; the states below | J1 | new `readers.py`; `sources.py` calls it |
| Copilot MCP names in the guard (exact names) | J2 | `guard.py`, `hookjson.py` |
| Reader probe; merged bind flow | J3 | skills `ingest`, `audit`, `clarify`, `research`, `bind-reader`; schema |
| Plugin readers: `plugin_layout.py` (Claude and Copilot rows, directory marketplaces), `{wiki} sources reader`, `{wiki} sources reader-plugin`, `'@<file>'` reader arguments | O1, O2 | new `plugin_layout.py`; `readers.py`; `guard.py` |
| `git.py`, `gh.py` on `wrapperlib`; `lib-source.sh`, `py-run.sh` gone | K1 | `sources/codebase/`, `scripts/` |

**Module sizes.** `contract.py` (308 lines, imported by the guard on every call) takes only what the guard needs: item parsing and name expansion. Validation of the new forms, the Claude rule rendering, the surface and the reader runtime go in `readers.py` (about 300 lines by O2), with imports one way: the callers (`sources.py`, `install_source.py`, `wiki_check.py`) call `readers.py`, and `readers.py` imports `sourcelib` (its `out`, `Die`, `cache_dir`, the pair table), never the reverse. `sourcelib.reader_errors` and `reader_rules` keep today's forms; the callers add the new forms' errors and rules from `readers.py`. So `sourcelib.py` gains nothing in J1, and `sources.py` only call sites. The approved plan's "no `reader.py`" predates the size ADR (listed under "Changed"). `guard.py`'s ceiling, lowered by C4, is raised in J2 and O2, each saying why (the size ADR: its ceiling shows growth).

### Data model (fixed in J1)
```
reader_plugin: onenote@<marketplace>        # optional, with reader_script and plugin: items
reader_script: scripts/onenote.py           # relative, .py or .sh, no ..
reader:
  - search: mcp__claude_ai_Atlassian_MCP__searchJiraIssuesUsingJql    # Claude literal (claude.ai connector)
  - search: mcp:atlassian/searchJiraIssuesUsingJql                    # neutral MCP item
  - find project: mcp:atlassian/executeRead name=getVisibleJiraProjects
  - read issue: mcp:rovo/executeRead name=getJiraIssue @copilot      # limit, then the marker
  - list chats: mcp:workiq/fetch @copilot                             # a server only Copilot has
  - read page: plugin:page                                            # plugin reader
  - list folder: Bash(proton-reader list *)                           # CLI on PATH
reader_deny:
  - mcp:atlassian/executeWrite
  - mcp:workiq/create_entity @copilot
```
- Several items for one operation are **alternatives**, tried in binding order. The surface table (below) only narrows the candidates; the choice rests on the **live tool list**, in J3's probe: for each operation the first candidate whose tool is in the session's tool list is selected, and only then are required operations and cursor groups evaluated. So a detached first connector doesn't skip a wiki whose second reader still works. "Reader binds '<op>' twice" (`sourcelib.py:707`) becomes "the same tool twice". A tool can't be in both `reader` and `reader_deny`. Dispatcher limits (ADR 11) apply per item.
- `mcp:<server>/<tool>`: `[A-Za-z0-9_-]+` each, no `__` in the server (`mcp:a__b/t` would render as server `a`); rendered `mcp__<server>__<tool>` (Claude, plus the cloud name where `connectors.md` pairs the server) and `<server>-<tool>` (Copilot, per S1).
- **`@copilot`** (owner decision 5, accepted 2026-12-03; issue #186 explores an agent-agnostic list instead) at the end of an `mcp:` item marks a server only Copilot has: it renders no Claude rule, so `check-settings` and `wiki-check` don't ask for rules nobody needs, and a Claude session counts it "not usable". Every other `mcp:` item renders Claude rules, and `check-settings` treats them as it treats literals. The guard denies a `@copilot` deny item under every name anyway. **Order:** `mcp:<server>/<tool>[ <field>=<value>][ @copilot]`; today's parser reads everything after the first space as the limit (`contract.py:241-255`), so J1's parser takes the marker off the end first. **Who writes it:** a Copilot bind drafts `@copilot` unless the user says Claude has the same server; a later Claude bind that finds the same server drops it.
- **GitHub servers:** `install-source-file` and `bind-reader` refuse an item, `mcp:` or literal, whose server contains `github` (case-insensitive, the test `no_push` uses). An existing instance holding one stays valid; the guard never makes a Copilot name known from it (J2).
- `plugin:<command>` with both keys, as approved (`installed-plugin-readers.md`, "Data model"), and `reader_script` may also end in `.py`.
- **Complete walks only.** A run moves a group's field only when every listing behind it reached its end (each paging continuation followed to exhaustion, or a listing the reader states is unpaged and complete). An incomplete walk ingests what it read and leaves the field unchanged, and says so; the next run reads the overlap again (the contract's "already ingested" checks skip duplicates). A route that can't show completeness for an operation (no continuation, no stated completeness) makes that operation unusable, so its group is out on that route.
- **Cursor groups.** A contract may declare `cursor_groups:`, each a name, the operations whose results move one shared state field, and that field: `- messages: list channels, list channel posts, list replies, list chats, list chat messages, read message (cursor)`. A group is all or nothing: a session that has no usable item for one of the group's operations the instance binds uses **none** of them. That group is then "no reader in this session", and its state field stays untouched; other groups go on. This holds whether the operations are `required` or not (`ms-teams` has no required operation). If a required operation's group is out, the whole instance is out. **Validation:** every operation of a group exists in `operations:`; an operation is in at most one group; the field is in `state:`; a group never names `last_checked`, which stays the date of the newest run, written by every run, so "untouched" holds for a group's own field.
- **Per-reader notes.** The instance's `## Reader` section gets one subsection per reader, named by its tool family (`### mcp__claude_ai_Microsoft_365`, `### mcp:workiq`, `### plugin:onenote`), so facts like "list folder: modified times yes/no" sit beside their reader. The contract reads the subsection of the item in use; `sources show` prints the one for this session's items. This answers the trigger of the parked roadmap item "Reader plugins for connector workarounds" (two readers' notes in one contract, e.g. Teams in Copilot) without a reader plugin; step T updates that row.
- **Contracts:** an `access: tools` contract gains `probe: <operation>[, <operation>…]`, an ordered list of read-only calls (the first is its Check's first call); `sources select` uses the first one the instance binds and the session has, so a recommended probe operation never stops an instance that doesn't bind it. The list must end in a `required` operation (validation), with the minimal read for it named in the contract. `sources show` prints the probe and the reader notes inline.
- A form whose runtime isn't built yet (`plugin:` before O2) validates and shows as "needs a newer wiki plugin": never available, never broken.
- **Forward tolerance** (about 10 lines in J1): a `reader` item whose rule is `<word>:<rest>` with an unknown `<word>`, or that ends in an unknown `@<word>`, validates as "needs a newer wiki plugin". The same in `reader_deny` is broken (fail closed: a deny the guard can't read must not be skipped). So for `reader` forms only pre-J1 copies ever meet the lock-out, once; a future `reader_deny` form still breaks a J1 copy, by design. `install-source-file` prints the "needs a newer wiki plugin" state as a warning at install, so a typo such as `mpc:` is seen once.
- Existing instances stay valid; the legacy `reader_allow` helper shape too (C3).

### Which items a session can use (J1)
The surface comes from `COPILOT_CLI=1` (Copilot) and `CLAUDE_CODE_REMOTE=true` (Claude cloud), in scripts only; the guard never reads them.

| Item | claude-local | claude-cloud | copilot |
|---|---|---|---|
| `mcp__…` literal | configured, unverified | if paired (ADR 17) | not usable |
| `mcp:` | configured, unverified | configured, unverified | configured, unverified (J1 alone: needs a newer wiki plugin) |
| `mcp:… @copilot` | not usable | not usable | as `mcp:` |
| `Bash(...)`/`PowerShell(...)` | available if on PATH | not usable | available if on PATH (a `Bash(bash …)` item not on Windows) |
| `plugin:` | available if the plugin is found | not usable | available if the plugin is found |

Until J2 lands the guard refuses every Copilot MCP call, so J1's surface shows Copilot `mcp:` items as "needs a newer wiki plugin"; J2 switches the cell. No usable item for a required operation, or a cursor group out: **"no reader in this session"**: `list` and `show` say so, `due` and unattended runs skip it, ingest refuses it, audit marks its claims unresolved; state, cursor, cache and **Check needed** untouched. If the spike shows `COPILOT_CLI` missing from Copilot's agent shell, the session-start hook (which sees it) prints `Session: copilot` and the skills pass `--session copilot`.

### Copilot MCP names in the guard (J2): the exact-name rule
- Today a Copilot `<server>-<tool>` is `unknown` and refused (`hookjson.py:129-137`); denies are already registered under the dashed name (`guard.py` `add_tool_names`).
- **New:** after the sources load, a Copilot tool name is MCP only when it **equals** the Copilot rendering of a bound or denied `mcp:` item in any instance. A dictionary from rendered name to canonical name(s); no prefix logic. Literals don't open Copilot names (the surface calls them "not usable" there); literal denies stay registered under the dashed name as today (`guard.py:1587-1607`). Every other dashed name stays unknown and refused: an unbound tool of a bound server, an unbound server, Copilot's default GitHub server.
- **Where:** in `guard.main`, after the context loads the sources and before `decide` (`hookjson.parse` has no sources; it imports only `json`). The call gets the canonical name `mcp__s__t`, so `no_push` (first in `CHECKS`, kind `mcp` only, `guard.py:1768-1773`) sees it; then limits, denies and source denies apply unchanged. A name two items render alike: `decide` runs once per canonical name, and any refusal refuses. Validation still reports such a collision ("rename one server"), since a bound item colliding with a denied one would be refused in Copilot for good.
- **`hookjson`:** `inputs` is filled only for kind `mcp` (`hookjson.py:326-327`); a reclassified call gets `inputs` filled the same way (Copilot's `tool_input` shape per S2), so dispatcher limits work. Without it every limited dispatcher would be refused in Copilot.
- **GitHub:** a server containing `github` never makes a name known (refused at validation for new items, ignored by the guard for old ones).
- **Owner decision 2 (accepted 2026-12-03):** only exact names of `mcp:` items in bindings are known; `.mcp.json` and `.github/mcp.json` are never read by the guard, as the Copilot plan proposed. Alternative: also read those files' server keys and accept their tools by server prefix (about 30 guard lines and a prefix rule with its ambiguity case).
- **A loosening, named in the commit:** today every Copilot MCP call is refused; after J2 a bound tool passes, as Claude's do. An unbound tool stays refused in Copilot where Claude prompts (`docs/guard.md`).
- **Tests:** a generated parity matrix: every bound tool, an unbound tool of a bound server, an unbound server, a `github` server, a limited dispatcher in and out of its limit, a denied write tool, under Claude local, Claude cloud and Copilot names, each with the same decision (Copilot's unbound cases refused). Fixtures from the spike's captured payloads, rewritten by hand with made-up values (no host, cloud id, tenant or name).

### Probe and merged bind (J3)
- **Selection, then probe:** every ingest, research and audit of an `access: tools` instance first looks up the tools of its candidate items in the session's tool list (Claude's ToolSearch, Copilot's `tool_search_tool`, both harmless to the guard) and writes the names it found to a file in the cache; `{wiki} sources select <key> '@<file>'` (in `readers.py`, a core plus a thin `main`) picks, per operation and in binding order, the first candidate present, then applies required operations and cursor groups, and prints the selection, the groups that are out, and the probe call. The run then makes that `probe:` call with the selected item. The choice is a script's, so it is tested in-process: a case where the first candidate is absent and the second present selects the second; one where a group loses an operation drops the whole group. Only after it passes may the run change state, cursor or cache (unattended runs too; ADR 12). A missing tool: "no reader in this session", skip, report. An error from the reader: the existing failed Check. One paragraph in the schema; one line in each skill.
- **Bind, merged:** `/wiki:bind-reader <key>` runs in the client being bound, runs the canary, offers the readers this session has, and drafts an instance that **keeps the other client's items** and adds this session's as alternatives (`mcp:` when the server is the same in both clients; in Copilot `@copilot` by default, as above; a literal for a claude.ai connector), with a reader-notes subsection per reader. It prints the commit of the plugin copy it runs and the line to update the other client's copy of `wiki@wiki-tools`, since an older copy reads the new forms as broken.
- **Owner decision 1 (accepted 2026-12-03): one order for both clients, draft, install, then test.** In Copilot a tool is refused until an installed binding names it, so install-first is forced there whichever way the owner answers; the decision is about Claude; the approved plugin plan installs first already. The denies are in force before the first test call. Claude change: the separate "deny settings first" round becomes part of the one install. Cost: a wrong first mapping means a second install. Alternative that keeps today's Claude order: two orders in the skill (test first in Claude, install first in Copilot).
- **Settings in Copilot:** none to paste. `check-settings` and `wiki-check` in a Copilot session check the wiki's `.claude/settings.json` as in Claude (it is the Claude side's file), skipping `@copilot` items; the Copilot deny is verified by one call of a denied tool, which the guard must refuse.

### Plugin readers (O1, O2; the absorbed plan on `wiki.py`)
Kept from the approved plan: the instance keys and `plugin:` items; nothing under any plugins folder opens to a shell command; the reader runs in the instance's cache folder with relative arguments; `plugin_layout.py` as the one module for client layouts, used by the guard and `readers.py`; `reader-plugin` first in bind, never a clone search; `show`'s sign-in line; its tests and live checks. Built on `wiki.py`:
- **`{wiki} sources reader <key> <command> [args…]`** (a core plus a thin `main`, in `readers.py`). The call form gives the guard the real argv, so the approved plan's naming rule and operation-word checks are moot: the guard part shrinks from about 90 lines to about 40 (key and command bound; arguments free of protected paths and source roots; `..` refused on the real argv and on `@file` lines; refused while broken; plugin roots protected from `plugin_layout`). No settings rules for `plugin:` items in either client (the guard's `allow` covers the call form).
- **Entry kinds:** a `.py` entry runs as `<py> -I -S -X utf8 <script>` (as both existing readers run today), arguments as a list; the entry must be standard library only, or bring its own bootstrap. A `.sh` entry runs through `run-wrapper.sh` with arguments on stdin and Git Bash found as today. The reader's stdin is empty for both.
- **`'@<file>'` arguments:** C3's helper: an argument `'@<file>'` (relative, below the instance's cache) is replaced by the file's lines, one argument each. (C3's `sourcelib.at_file` takes the file's first line as one value, so this needs a lines variant beside it.) Carries OneNote personal ids with `!` and Proton remote paths starting `/` without a grammar change. The guard checks the file's text at hook time; the core reads the file once at run time and re-checks there (`..`, absolute paths outside the cache, source roots), and refuses an output folder outside the cache. That closes most of the hook-to-run race (a guardrail, ADR 3).
- **`plugin_layout.py`:** Claude's rows as approved (`cache/<m>/<p>/<v>/`, `.orphaned_at`, the marketplace records, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`) **and Copilot's** (`$COPILOT_HOME` or `~/.copilot`, `installed-plugins/<m>/<p>/`, as S10 settles), plus directory marketplaces of either client. Lookup: the session's client's install, then a directory marketplace; never the other client's install. `show` says which copy runs and warns when a newer copy of the plugin is installed elsewhere. **One binding serves both clients** and clone and install alike.
- **`{wiki} sources reader-plugin '<plugin>@<marketplace>'`** (quoted: the bare form is refused by the grammar): the approved presence cases, per client. "Can't be bound" also lists a `_direct` install (`installed-plugins/_direct/<id>/`, no marketplace).
- **`show`'s sign-in line** gives the copy's full path, runnable from PowerShell and bash: `py -3 -I -S -X utf8 '<copy>/<reader_script>' signin …` (`python3` outside Windows), as the reader's setup names its sign-in.
- Cloud: `plugin:` items are not usable there.
- **Changed from the approved plan:** presence case 1 (enabled from a local clone) is bound through `plugin:` (the directory-marketplace lookup), not by path. A reader run from a clone or a directory marketplace gets the guard's `allow` while its code stays writable by the model, as on today's clone route; the approved table's "writes to the reader's code: refused" holds for installed copies only. The runtime is in `readers.py`, not `sources.py`. No fallback to the other client's install.

## 3. Per source

C = Claude, Cp = Copilot; L = Linux, W = Windows. Every source's **done** run: in Cp L and Cp W, `/wiki:bind-reader` and `/wiki:ingest` (the user's steps), a second ingest from the cursor, `/wiki:audit` on one cited page, one deny probe refused by the guard; plus a Claude regression ingest of the same instance. Each step starts after the previous one is done, with one exception: a step blocked on something outside this repo or on the owner's parity gate (T on Work IQ's coverage or file limits; P, D, G on their reader plugins) stays open, and the next step goes on; the blocked step resumes when its prerequisite is ready.

### Step J: `jira` (the spike's source; builds the MCP half)
- **Routes:** C local and cloud: the claude.ai Atlassian connector (literal; cloud name from `connectors.md`). Cp L and W: the GitHub-hosted Atlassian Rovo connector (`/mcp`, https://docs.github.com/en/copilot/concepts/customizations/copilot-connectors) or the Atlassian remote MCP server (https://github.com/atlassian/atlassian-mcp-server) in `~/.copilot/mcp-config.json` or a committed `.mcp.json` with only `${VAR}` references; the spike picks the route the docs recommend.
- **Outside prerequisites:** none in other repos; per machine a connector or server (and possibly the org policy for Copilot connectors).
- **Pull requests:** J1 format, rendering, surface; J2 guard names and `hookjson`; J3 selection and probe, bind, the Jira contract (`probe: site access, search`: `site access` is recommended, so an existing instance that binds only `search` and `read issue` probes with `search` and a minimal query, limit 1, and keeps working with no migration; a test covers that binding, `## Bind` names per client, the dispatcher limit in both spellings).
- **Tests:** binding forms, `@copilot`, cursor groups and the surface table (`test_reader_binding.py`, `test_sources*.py`); the parity matrix; `ingest all --unattended` (Claude) with a configured `mcp:` server disabled leaves state, cursor and cache byte-identical.
- **Live, besides done:** L4 (the save `ask` in Copilot interactive: default, assisted, `--allow-all`; on a throwaway private repo, never a real wiki), L8 (fresh `COPILOT_HOME`, activation from `extraKnownMarketplaces`).
- **Migration:** none. Adding Copilot is a bind run in Copilot, which merges its items in.

### Step T: `ms-teams` (second MCP source; reuses step J)
- **Routes:** C local and cloud: the Microsoft 365 connector, unchanged. Cp L and W: **Work IQ** (https://learn.microsoft.com/microsoft-365-copilot/extensibility/workiq-overview), already connected in the owner's Copilot CLI, so its licence and tenant consent are in place; bound with `mcp:… @copilot` items. From its plugin's skill references (S8 confirms live): server `workiq`; reads `fetch` (Graph paths, up to 50 per call), `fetch_blob` (bytes up to 4 MB, as `base64Content`); writes `do_action`, `create_entity`, `update_entity`, `delete_entity`, `upload_blob`, which go in `reader_deny` with `ask`. Bind only `fetch` and `fetch_blob`; the exact-name rule closes the rest.
- **Coverage (expected):** channels, posts, replies, chats and chat messages yes (chats with `@odata.nextLink` paging, better than the connector's cap; channel posts without order, filter or paging); folder listing yes, with sizes and modified times, so no snapshot on this route; file reading only as a download of up to 4 MB plus local conversion; search chat messages no (not needed with chat paging).
- **Cursor groups:** `messages` (channels and chats, the one `cursor`) and `folders`, which gets its own state field in T2, `folders_checked_<key>` (the date the folder walk last ran), separate from `last_checked`, which stays the run date. If Work IQ can't serve every message operation the instance binds, Copilot binds none of them and messages are "no reader in this session" in Copilot; folders go on with their own state. A run that skips the folders (the user's choice, a filter, or the group out) leaves `folders_checked` and the snapshot as they are, so the next reader lists from there and misses nothing. A missing `folders_checked_<key>` (every existing wiki after T2) counts as never: a modified-times reader then does one full folder walk, with the contract's "already ingested" checks, and never falls back to `last_checked`. A Copilot run (modified times yes) lists files changed since `folders_checked`, moves it, and leaves Claude's snapshot alone; Claude's next walk compares against that older snapshot and re-reads what Copilot already read. Extra reads, no missed file.
- **T1, core:** `decode-download` finds base64 under `base64Content` as well as `content`, in both its paths (`decode_download.py:59`, the regex `_CONTENT`, and `:71`, the JSON key test), with a test. S8 also finds where Copilot puts a multi-megabyte MCP result (a file the call can name, or the context), since the model can't retype base64.
- **Channel posts must be complete, not only unordered.** Listing everything before filtering fixes the order, not truncation: if Work IQ returns only the first page of a channel, newer chat messages would move the shared cursor past unseen posts. S8 therefore lists a channel with more posts than one response holds and checks that a continuation is returned and followed to the last post. If it is, T2 binds it with the complete-walk rule; if completeness can't be shown, **list channel posts** is unusable on this route, the `messages` group is out in Copilot (Claude unaffected), and T stays open.
- **T2, contract:** a rule for unordered channel-post listings (no "stop at the first conversation with nothing after C": list all pages to the end, then filter by time), chosen by a reader-notes line "channel posts in activity order: yes/no"; **read file** as a download plus the core's file-reading rules; the 4 MB cap as a named limit (larger files reported as the contract reports `.drawio` today); `## Bind` with Work IQ's names, its write tools in `reader_deny`; with `get_schema` and `search_paths` unbound, every Graph path and query limit the ingest needs is written in `## Bind` or the reader notes (a long block, about a dozen paths: budgeted in T2); `fetch` bound unlimited, as the contract already accepts the connector's `read_resource` (the owner's decision, taken 2026-12-03, decision 4); `probe:`; per-reader notes for both readers.
- **Done** is conditional on the owner accepting the file limits (4 MB, local conversion only) as parity, and on every message operation the instance uses having a Copilot reader. Otherwise T stays open on a Graph reader through step O's route (outside this repo).
- **Migration:** none; adding Copilot is a bind run in Copilot.

### Step O: `onenote` (first plugin reader)
- **Routes:** C local, Cp L, Cp W through `plugin:` items (installed or a directory marketplace from the clone). C cloud: not available (ADR 20). Clone bindings with `Bash(...)` items keep working in Claude.
- **Outside prerequisite (the `onenote` plugin's repo):** small: its `.py` entry exists and runs standard-library-only under `-I -S`; it needs relative output folders and the id forms. **Owner decision 3 (accepted 2026-12-03):** a Python entry replaces the "PowerShell-callable entry" named in the Copilot plan and the owner's answer 2 (`py -3 … onenote.py` is callable from PowerShell, so the answer is arguably met). Alternative: a `.ps1` entry kind in `sources reader` (about 30 more lines; changes what `reader_script` may end in, so decided before J1).
- **Pull requests:** O1 `plugin_layout.py` (the guard's plugin-root code moved in unchanged first), with S9 to S11's results; O2 `sources reader` and `reader-plugin` in `readers.py`, the guard checks, `@file` arguments, the OneNote contract (id forms, relative `--out-dir`, `probe: show scope`), skills and docs; `installed-plugin-readers.md` and its roadmap item deleted.
- **Tests:** the approved fake reader plugin in every layout of both clients, a `.py` and a `.sh` entry; `--e2e` passing `'a b'`, `*`, `@file` with `!` and `/x` byte-exact through bash, Git Bash and pwsh; the run-time re-check of `@file` lines.
- **Live, besides done:** the approved L1 to L4 in Claude (an update needs no rebind; the presence cases).
- **Migration:** none required. `docs/plans/onenote-migration.md` stays gated on its admin grant and moves to a `plugin:` binding when it runs.

### Step P: `proton-files`
- **Routes:** C local, Cp L, Cp W through the `proton` plugin's entry and `plugin:` items; clone bindings stay for Claude.
- **Outside prerequisites:** `--to` relative to the cache; the `proton-drive` CLI on Windows (unverified). **Prerequisite check:** the Proton plugin ships its own bash PreToolUse hook; whether it runs, fails or blocks under Copilot on Windows (pwsh) is checked before the step starts.
- **Core:** none. Remote roots start with `/my-files/`, so they travel as `'@roots'`.
- **Contract:** Fetch and Check with relative `--to` and `@roots`; the probe. `forbidden_tools: Bash(proton-drive *)` already holds in both clients.

### Step K: `codebase` (absorbs the Copilot plan's phase 4)
- `git.sh`, `gh.sh` ported to `git.py`, `gh.py` on `wrapperlib` (660 bash lines, with `lib-source.sh` 790, for about 550 Python); `lib-source.sh`, `py-run.sh` and the contract parity test go (the `py-launch.sh` tombstone stays). Contract `scripts:` names the `.py` files; `read_tools` lose the `.sh` rules.
- **Guard:** stops accepting plain calls of *standard* `.sh` wrappers; wikis' local `.sh` types stay accepted through `run-wrapper.sh` and `wiki-check` suggests `{wiki} run`. `agent_only` checked as today.
- **L7 first** (background and nested children carry `agent_id`; Copilot honours agent `tools:`): `agent_only` rests on it. A failure keeps codebase Claude-only and is reported.
- **Routes:** every local route through `{wiki} run codebase git.py …`; no Git Bash for Copilot on Windows after it. C cloud unchanged.
- **Other files:** `.claude/skills/new-source-type/SKILL.md` stops naming `lib-source.sh`; `plugins/wiki/agents/source-researcher.md` (`:11`, `:17`) stops naming `git.sh`; `.shellcheckrc` loses the sourced-library line; `AGENTS.md` lists `git.py`, `gh.py`, and its bash wrapper `read_tools` sentence narrows to wikis' local types.
- **Done:** `/wiki:research` and `--critique` in Cp L and Cp W, plus Claude.
- **Migration:** old `Bash(bash */sources/codebase/*.sh *)` rules reported INFO.

### Steps D and G: `google-drive`, then `gmail`
- **Outside prerequisite:** the `gws` reader plugin (roadmap): a Python entry, read-only scopes, a `status` that checks the granted scopes and the version, protection of `~/.config/gws/`. `gws mcp` has no read-only mode, so it is a command reader. **Prerequisite check,** as for P: the `gws` reader's own hook (the one protecting `~/.config/gws/`) under Copilot on Windows.
- **Routes:** C local: the claude.ai connectors (unchanged) or the `gws` plugin; C cloud: Gmail through its connector, Drive unpaired (ADR 17); Cp L and W: the `gws` plugin through `plugin:` items (no Google connector is listed for Copilot, https://docs.github.com/en/copilot/reference/supported-connectors).
- **Core:** none. The reader writes downloads into the cache itself, so the `tool-results/*.bin` gap doesn't arise on this route; `decode-download` stays for the connectors.
- **Contracts:** `guard_words: gws`, `## Bind` names, the probe. Drive first (one state rule fewer), Gmail reuses it.

## 4. The spike (about a day, no product code)

During C4's wait, with the `tests/live/` driver, a capture-only PreToolUse hook and a throwaway wiki with a hand-written instance, on Windows and Linux. Only what could change the format J1 fixes or the guard's J2:

| # | Question | If it fails |
|---|---|---|
| S1 | Copilot's `tool_name` for the Rovo connector and for a remote server configured as `atlassian` and as a dashed name: exactly `<server>-<tool>`, case kept? | the rendering rule changes before J1 (e.g. a case rule; or connector items get a literal Copilot form) |
| S2 | Copilot's MCP `tool_input` shape: is the dispatcher's `name` top-level? | `hookjson` reads Copilot's shape for reclassified calls; if `name` is missing, dispatcher operations (both only recommended) are refused in Copilot |
| S3 | The Rovo server's short tool names against the claude.ai connector's | they differ: `## Bind` lists two name sets, and `mcp:` serves only same-named servers |
| S4 | L1 on Linux: the guard's deny honoured interactively | the MCP route fails the gate on Linux: Jira in Copilot waits for a command reader, and step O goes first |
| S5 | L5: `COPILOT_CLI` in the agent shell, Linux and Windows | the `Session: copilot` fallback |
| S6 | Sign-in from Copilot CLI (OAuth in the connector or the remote server); if only a token works, L6 (`${VAR}` in a project `.mcp.json`) | setup docs; without either, per-user `mcp-config.json` only |
| S7 | Copilot's tool search lists an MCP server's tools | the probe rests on the call alone |
| S8 | Work IQ: its server name and `tool_name` form; its tool list against `ms-teams`' operations; which tools write; `fetch`'s input shape; where a multi-megabyte result lands; **a channel with more posts than one response: a continuation returned and followed to the last post** | coverage short: the `messages` group stays Claude-only, folders may go on; a different name form: as S1; `fetch` needing a limit: decision 4's alternative, a path-prefix limit form in J1 |
| S9 | The approved P0 (a) to (d) in Claude, Linux and Windows: install and update layout, `.orphaned_at`, a local-clone marketplace (copied or in place), `CLAUDE_CODE_PLUGIN_CACHE_DIR`. P0 (e) is moot: `plugin:` items render no settings rule | a different layout: back to the design before J1 (`installed-plugin-readers.md:174`) |
| S10 | Copilot's install layout: `installed-plugins/<m>/<p>/` against `_direct/<id>/`, version and update behaviour | `reader_plugin`'s form changes before J1 |
| S11 | L9: a directory-marketplace reader plugin's commands in Copilot | readers only from installs in Copilot; the lookup row changes |

Results go to `tests/live/results.md`; captured payloads become fixtures only after a hand rewrite with made-up values. The spike's pull request confirms or revises this plan, **J1 starts only when it is in** (the owner's five decisions were taken in the design pull request, 2026-12-03).

## 5. Order, and why
**C1 → C2 → C3 → C4 (after 2026-12-10) → spike (parallel with C4's wait) → J → T → O → P → K → D → G.**
- **Jira first:** no outside dependency; it carries the spike and builds the MCP half; the dispatcher limit is the hardest guard case.
- **Teams second, conditionally:** if S8 or T's done run shows Work IQ short of the gate, T stays open and O goes on (T's fallback reader needs O's plugin route); T resumes when that reader exists. Work IQ is already connected in the owner's Copilot, so it needs nothing outside this repo; it proves the MCP half on a second server before the plugin half; two pull requests (T1 core, T2 contract).
- **OneNote third:** the approved plan already waits for it (a live incident, value in Claude too); it builds the plugin half that P, D and G reuse; its reader is Python already.
- **Proton fourth:** almost free after O.
- **Codebase fifth:** in-repo only, independent of readers; it comes before the steps the `gws` reader gates, so nothing in-repo waits on it.
- **Drive, Gmail last:** each ships when the `gws` reader exists.

## 6. Protection, both clients
- **Nothing weakened unsaid.** Tightenings: C4 (old forms; the tombstone keeps old cloud guard lines closed), K (standard `.sh` wrappers), refused `github` servers, refused unbound Copilot tools. Openings, each named in its commit: J2 (bound Copilot MCP tools pass, as Claude's do); O2 (`sources reader` runs a bound command from another plugin's folder, as approved); `@file` inputs (read as data by the core, never a shell, re-checked at run time); `fetch` bound unlimited if decision 4 is accepted.
- **Denies:** `reader_deny` and `forbidden_tools` under every name in both clients; `mcp:` deny items, `@copilot` ones included, expand to every rendered name.
- **Failure modes:** no Python → every call refused; a broken binding → shell and write calls refused; a tool the guard doesn't know → refused in Copilot, prompted in Claude; a plugin reader not found → "no reader in this session", never a clone search; a cursor group partly served → none of it used; an old cloud snapshot → every call refused by the tombstone, its SessionStart lines fail open; Copilot's fail-open hook timeout (a named gap); a missing guard → the marker and canary.
- Copilot has no settings layer, so the guard is its main deny: hence the parity matrix in J2. A second, optional layer: an MCP server's `tools` list in the user's Copilot config (§7).

## 7. Platforms and Copilot-only setup
- **Linux:** `python3`. **Windows:** Claude through Git Bash (its hooks run `command` in bash); Copilot through pwsh 7 (L11) and `py -3`; after step K, Git Bash only for wikis' local `.sh` types and `.sh` reader entries.
- **Setup, Copilot only:** install git, Python 3.11+ (with `py` on Windows), pwsh 7 and Copilot CLI; `copilot plugin marketplace add draitchbar/wiki-tools`; create the wiki from the settings template; `copilot` in its folder, trust with "remember"; `/wiki:init`; per source, the reader (an MCP connector or server for Jira and Teams; `copilot plugin install <reader>@<marketplace>` or a directory marketplace, plus its sign-in in a terminal, for OneNote, Proton and Google); where you configure an MCP server yourself, list only its read tools in its `tools` config (not possible for connectors); `/wiki:add-source`, `/wiki:bind-reader <key>`; install the drafted file with the line bind-reader prints; the tests run; commit.

## 8. Delivery
| Phase | Pull requests | Live checks |
|---|---|---|
| Clean-up | C1, C2, C3 (in this order), C4 after 2026-12-10 08:30 CET | Claude and Copilot smoke on Windows after C4 (raw, local-folder) |
| Spike | results and plan revision | S1 to S11 |
| J jira | J1, J2, J3 | done run, L4, L8 |
| T ms-teams | T1 core, T2 contract | done run |
| O onenote | O1, O2 | approved L1 to L4; done run |
| P proton-files | one | Proton hook under Copilot on Windows first; done run |
| K codebase | K1 port, K2 guard and contract | L7, done run |
| D, G | one each, after the `gws` reader | the `gws` hook under Copilot on Windows first; done runs |

Every pull request ships alone with green `bash tests/run-tests.sh` (and `--e2e` where a launcher, `hooks.json` or the call form changes); none changes a format a later one needs (the format is fixed in J1, after the spike and the owner's decisions).

## 9. Size, removals, ADRs
Production lines, estimated:

| | Removed | Added |
|---|---|---|
| C2 | ~150 (repeated `main`s, `Die`, home, cache) | ~80 |
| C3 | ~40 (old-form fallbacks) | ~70 (`@file` helper for every positional, `recommended_tools` with WARN) |
| C4 | ~490 bash, ~80 guard, `py_version.py`; tests ~700 | tombstone ~5 (kept for good), ADR text |
| J | | ~420: `contract` ~80, `readers` ~210 (validation, Claude rules, surface, forward tolerance), guard ~60, `hookjson` ~10, skills ~50; tests ~500 |
| T | | ~15 `decode_download`; contract text; tests ~80 |
| O | ~40 moved out of the guard | ~330: `plugin_layout` ~150, `readers` ~130, guard ~40, `sources` ~10; tests ~450 |
| P, D, G | | contract text; tests ~50 each |
| K | ~790 bash, `py-run.sh` ~115 | ~550 Python |
| **Total** | **~1,700** | **~1,500**: roughly level with today |

The gain is fewer languages and paths (no shims, launchers or bash wrappers in the core), not fewer lines. Outside the plugin: `scripts/pii-check.sh` gains a few lines (C4).

**ADRs:** size limits (C1); 4 rewritten, 19 amended, 3 amended, 9 extended, new "Two clients, one plugin" (C4); 11 and 17 amended (J: alternatives, `mcp:` and `@copilot` rendering, exact Copilot names, cursor groups, per-reader notes; and the bind order if rule change 1 is accepted); 12 amended (J3: the probe before any state change in unattended runs); 20 amended (J1: the session surface replaces `local_reader`, and "keyed on the items' form" becomes the surface table); 2, 3, 4, 11 as the approved plugin plan, its new decision folded into "Two clients, one plugin" (O); 5 and 10 amended (K).

**`AGENTS.md`** (net shorter each time, see C4): C4 the Python list loses `py_version.py` and the "Modules run only through `wiki.py` … until phase 5" sentence loses the shims and `py-launch.sh`; J and O add `readers.py` and `plugin_layout.py` (the latter accepted already); K adds `git.py`, `gh.py` and narrows the bash wrapper `read_tools` sentence to wikis' local types.

**Owner decisions** (asked in the design pull request, answered 2026-12-03: all five as recommended; the alternatives are kept for the record):
1. **One bind order for both clients: draft, install, then test.** In Copilot install-first is forced either way (the exact-name rule refuses a tool before its binding is installed). Alternative: two orders in the skill (test first in Claude, install first in Copilot).
2. **Only exact names of `mcp:` items in bindings are known to the guard in Copilot; `.mcp.json` is never read by the guard.** Alternative: also read the wiki's `.mcp.json` and `.github/mcp.json` server keys and accept their tools by prefix (about 30 guard lines, an ambiguity rule).
3. **Reader plugins ship a Python entry, not a PowerShell-callable one** (changes the Copilot plan's section 6 table and the owner's answer 2). Alternative: a `.ps1` entry kind (about 30 lines).
4. **Work IQ's `fetch` bound unlimited,** as the contract already binds the connector's `read_resource` (it reaches all of Graph; denies and the exact-name rule still close writes and other tools). Alternative: a path-prefix limit form (`fetch entityUrls^=/teams/,/chats/,/drives/`): more than 40 guard lines, since `entityUrls` is an array and `hookjson` keeps only string fields today, and it limits little (`/drives/` still opens every drive the user can reach).
5. **`@copilot`, a client marker on `mcp:` items** (accepted for now; issue #186 explores whether an agent-agnostic list, such as the surfaces a server exists on, would be better, before or with T2). The Copilot plan rejected `@client` tags on reader items ("Client profiles": a new concept and grammar for differences that reader alternatives remove). This differs in one respect: Claude has a settings layer whose check must know which rules nobody needs, and Copilot has none; the marker is one word, on `mcp:` items only, and changes only settings checks and the surface. Alternative that keeps the rejection: no marker; `mcp:` items always render Claude rules, and `check-settings` reports a missing **allow** line for an `mcp:` item as INFO (it only prompts); deny lines stay required, since they are Claude's only layer where the plugin doesn't load (ADR 20).

## 10. Risks and open checks
1. **S1, Copilot's name form,** decides whether `mcp:` is neutral; it is in the spike because J1 fixes the format.
2. **Teams in Copilot** rests on Work IQ (a preview) covering the message operations as one group; S8 checks it. File reading is capped at 4 MB; parity needs the owner's yes.
3. **Outside readers** (`onenote` and `proton` entries; `gws`) gate steps O, P, D, G; named prerequisites with their own items.
4. **A form fixed early** could prove wrong at a later source; mitigation: the spike covers the plugin layouts (S9 to S11) and Work IQ (S8), the approved plugin validation is taken as it is, and forward tolerance makes an unforeseen `reader` form read as "needs a newer wiki plugin" on J1 copies, not as broken; a future `reader_deny` form still breaks a J1 copy, by design.
5. **The C4 date** moves if `hooks.json` changes first; a cloud environment not rebuilt in a week fails closed through the tombstone until rebuilt. Gmail, Drive and Proton wikis must be rebound before C4 (C3).
6. **`@file` arguments** are read at hook time and re-checked at run time; what remains is a guardrail, ADR 3.
7. **Two machines or two clients on different plugin copies:** a pre-J1 copy reads the new forms as a broken binding (fail closed); bind-reader prints the copy's commit and the update line for the other client (cloud copies update themselves, ADR 19).
8. **Open live checks, by step:** spike S1 to S11; J: L4, L8; P: the Proton hook and `proton-drive` on Windows; K: L7.

## Review outcomes
Round 1 (adversarial, against 000e21d):
- **B1** (stale cloud snapshot runs unguarded after C4): fixed; a `py-launch.sh` tombstone exits 2, with one test; SessionStart lines fail open, stated.
- **B2** (a partial Teams binding moves the shared cursor past unread messages): fixed for messages; cursor groups in the data model, all or nothing, not tied to `required`; folders in round 2's M1.
- **M1** (format fixed before facts known): fixed; P0, Copilot's layout and L9 are S9 to S11; J1 waits for the spike (the owner decisions were taken in the design pull request).
- **M2** (J2's server-prefix rule had gaps): fixed; the exact-name rule, rename before `CHECKS`, `hookjson` fills `inputs`, `github` servers never known, rule change 2 reworded.
- **M3** (destination names, `wiki-check` red, migration line): fixed; `'@<file>'` for any positional; the new cache rule as `recommended_tools`, INFO until rebound; the migration line corrected; usage strings changed.
- **M4** (`pii-check.sh` uses `py-run.sh`): fixed; it finds Python itself in C4, owner-reviewed; `py-run.sh` stays trimmed until K; counts corrected.
- **M5** (settings and reader notes across two clients): fixed; `mcp:` items render Claude rules, `@copilot` items none; one `## Reader` subsection per reader, which answers the parked roadmap trigger.
- **M6** (size claim, ceilings): fixed; `readers.py` holds the runtime; the table recomputed, roughly level; `guard.py`'s ceiling raised in J2 and O2 with reasons.
- **M7** (Work IQ needs core and contract work): fixed; T1 core (`base64Content`), T2 contract (unordered listing, download, 4 MB, names, `fetch`); decision 4 added; done conditional on the owner.
- **m1** (personal data in captured payloads): taken; fixtures rewritten by hand.
- **m2** (`.py` entries without `-S`): taken; `-I -S`, standard library or its own bootstrap.
- **m3** (`@file` race, output folders): taken; run-time re-check, output outside the cache refused.
- **m4** (clone reader code writable): noted as a difference; presence case 1 under "Changed".
- **m5** (Proton's own hook under Copilot): taken; step P prerequisite check.
- **m6** (approved items not carried by name): taken; ADR folded, sign-in line, empty stdin, `..` on argv and `@file`, `_direct`.
- **m7** (ADRs 20 and 12, `AGENTS.md` lines): taken; both listed, `AGENTS.md` changes listed with its size limit.
- **m8** (C4's file list): taken; each file verified by grep and listed.
- **m9** (J1 to J2 window): taken; J1 shows Copilot `mcp:` as "needs a newer wiki plugin".
- **m10** (two plugin copies): taken; bind-reader prints its commit and the other client's update line.
- **m11** (Copilot's `tools` config): taken; in setup.
- **m12** (`reader-plugin`'s argument quoting): taken.
- **m13** (fallback to the other client's install): taken; dropped, `show` warns of a newer copy.

Round 2:
- **M1** (the folders group shared `last_checked`): fixed; `folders_checked_<key>` in T2; a group never names `last_checked`; three validation rules; the step T and J1 wording corrected.
- **M2** (`@copilot` reverses a rejected `@client` tag): now owner decision 5, with the no-marker alternative; order `… <field>=<value> @copilot`; a Copilot bind drafts it unless the user says Claude has the server.
- **M3** ("nothing fails" for Gmail and Drive): WARN for instances binding a download; rebind before C4, or unattended Claude runs on Linux are denied downloads; the printed `reader_allow` shape is one `allow_ok` accepts.
- **M4** (no way to add a form later): forward tolerance in J1; unknown `reader` forms "need a newer wiki plugin", unknown `reader_deny` forms are broken.
- **m1** (tombstone's end): kept for good, no removal step.
- **m2** (exact-name mechanics): rename in `guard.main` before `decide`; `decide` once per canonical name; collisions reported at validation; literals don't open Copilot names; decision 1 forced for Copilot, stated.
- **m3** (`pii-check.sh`): the floor, `-I -S -X utf8` and the Git Bash handling named; old-Python test.
- **m4** (`sourcelib.py` ceiling): the code moves to `readers.py`; `sourcelib.py` gains call sites, its ceiling raised with a reason only if passed (and in C3 for `settings_check`).
- **m5** (`contract.py` load, `decode_download.py:71`): `contract.py` keeps parsing and names; rendering in `readers.py`; `:71` with `:59`.
- **m6** (`source-researcher.md`): in K's file list.
- **m7** (the `gws` hook): a D and G prerequisite check.
- **m8** (Work IQ paths in the contract): budgeted in T2.
- **m9** (decision 4's alternative): its real cost and reach stated.
- **m10** (B2's outcome): reworded.

Round 3 (verdict: ready):
- **n1** (no WARN level in `wiki-check`): a new line kind, exit code unchanged; `wiki_check.py`'s ceiling raised in C3.
- **n2** (`sourcelib` and `readers` importing each other): one direction; callers call `readers.py`, which imports `sourcelib`.
- **n3** (missing `folders_checked_<key>`): counts as never; one full walk, no fallback to `last_checked`.
- **n4** (decision 5's alternative too broad): allow lines INFO, deny lines still required.
- **n5** (forward tolerance hides typos): `install-source-file` warns at install.
- **n6** (future `reader_deny` forms): stated: they break a J1 copy, by design.

### Owner review on the design pull request (2026-12-03)
- **Fallback by live availability:** fixed; alternatives are tried in binding order against the live tool list by `sources select`, before required operations and cursor groups; tested with an absent first candidate.
- **Jira probe vs existing bindings:** fixed; `probe:` is an ordered list ending in a required operation; Jira's is `site access, search`; tested with a binding without `site access`.
- **Teams cursor and truncated channel listings:** fixed; complete walks only move a group's field; S8 proves paging to exhaustion on a channel beyond one page, or the messages group stays out in Copilot.
- **OneNote waiting on Teams:** fixed; a step blocked outside the repo or on the parity gate stays open and the next goes on; T resumes when its reader is ready.

## Rejected alternatives
- **Mechanism first** (design A, 7.30): the whole reader mechanism in two pull requests before any source. Same end state, but the first usable source comes two pull requests later and the plugin half is built before a plugin source proves it. Taken from it: `probe:` as contract data; one plugin binding serving both clients' layouts; spike checks S3 and S7.
- **Readers as declarations** (design C, 7.40): named reader files in the core, instances bound by name, tool names derived per client, closed servers. Strong where connectors rename tools, but it adds a new data kind, couples this repo to other readers' commands, rewrites ADRs 10, 11 and 17, replaces the approved plugin design, and rests on an unverified premise (same short tool names per server across clients, S3). Taken from it: the generated parity matrix; reader notes printed inline by `sources show`; codebase before the outside-gated sources. The exact-name rule now closes a bound server's unbound tools in Copilot; in Claude that stays with the roadmap item "Connector tools opt-in".
- **Grow the format per source** (design B as first briefed): each new form would read as a broken binding on an older plugin copy and lock the other client out, three times; so B fixes the format once.
- **Client profiles** (the Copilot plan's rejected `@client` tags): still rejected as a concept; `@copilot` is the one exception put to the owner (decision 5), because reader alternatives can't tell `check-settings` which Claude rules nobody needs.
- **Server-prefix names in the guard** (this draft before review 1): a longest-prefix rule needed an ambiguity refusal the guard couldn't see across instances, and opened unbound tools of a bound server.

## Evidence
- Repo (000e21d): `sourcelib.py:664` (`_CACHE_ALLOW`), `:707` (one item per operation), `hookjson.py:129-137` (dashed names unknown), `:326-327` (`inputs` only for kind `mcp`), `guard.py` (2580 lines; `add_tool_names`; `CORE_SCRIPTS`; `:701-705` the `'@…'` grammar; `:1768-1773` `no_push`), `wiki_check.py:208` (missing source rules fail), `decode_download.py:59` (`_CONTENT`), `scripts/pii-check.sh:11-13`, `tests/conftest.py:576-577` (old guard line), `docs/development.md:111-113` (exit 1 or 127 runs the command in Claude), `tests/test_agent_files.py:44` (`AGENTS.md` size), `hooks.json` last changed b5bb0ab 2026-11-30, `docs/adr.md:256` (ADR 19's week), `docs/plans/installed-plugin-readers.md` (`:70` presence case 1, `:115` the protection table, `:174` P0), `docs/plans/copilot-wiki-support.md` sections 3, 6, 9, 11, 12.
- Web: Copilot CLI MCP servers, https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers; Copilot connectors, https://docs.github.com/en/copilot/concepts/customizations/copilot-connectors and https://docs.github.com/en/copilot/reference/supported-connectors; Copilot CLI plugin reference, https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference; Atlassian MCP server, https://github.com/atlassian/atlassian-mcp-server; Work IQ, https://learn.microsoft.com/microsoft-365-copilot/extensibility/workiq-overview.
