# Plan: readers from installed plugins

Absorbed 2026-12-03 by [Copilot readers, source by source](copilot-readers.md): built in its OneNote step on `wiki.py`, for both clients; its decisions stand except where that plan says otherwise. Roadmap item: **Readers from installed plugins** (was parked; fired 2026-11-30 by two live bindings of the OneNote reader installed as a user plugin). Status: design approved 2026-11-30 by the owner, with the gate wording below and the decision changes (ADRs 2, 3, 11) accepted; revised the same day on the owner's review (separation of concerns): a new module `plugin_layout.py` holds the clients' plugin layouts, with the ADR 4 and `AGENTS.md` change it needs accepted; next P0. Build it with `/implement-feature-ai installed-plugin-readers`.

How the design was chosen: three designs (A, a narrow guard exception by the reader's real path; B, the plugin's `bin/` on PATH; C, a core launcher) were graded with the requirements as the gate, then maintenance cost 50%, requirements 30%, ease of setup 20%; A won the first distillation, three adversarial review rounds moved the backbone to C, and the owner's check against the Copilot plan reshaped C into a `sources.sh` operation with a neutral `plugin:` item form. [Rejected alternatives](#rejected-alternatives) and [Review outcomes](#review-outcomes) record it.

## Goal and requirements

A source reader installed as a Claude Code plugin (`claude plugin install <plugin>@<marketplace>`, files under `<plugins root>/cache/<marketplace>/<plugin>/<version>/`) can be bound with `/wiki:bind-reader` and called by `/wiki:ingest`, `/wiki:audit` and `/wiki:clarify`, with no clone of the reader's repo.

Why it doesn't work today: the guard refuses every shell command naming `.claude/plugins` (`guard.py:165` `_SEGMENTS`, `protected_hit` `:530`), and `${CLAUDE_PLUGIN_ROOT}` is not in the Bash tool's environment ("The variables aren't present in the environment of commands Claude runs through the Bash tool", https://code.claude.com/docs/en/plugins-reference, "Environment variables"). The only route is a clone (`docs/guard.md:85-87`; onenote `SOURCE.md:112`).

The two live cases (2026-11-30):
- **Installed from GitHub, no clone.** The reader's skill calls `bash "${CLAUDE_PLUGIN_ROOT}/scripts/onenote.sh"`; the guard refuses the path and the variable is unset in Bash. The model then looked for a clone instead of saying at once that it can't bind.
- **Installed from a local clone.** The marketplace was added from a local clone and the plugin installed with `claude plugin install` (user scope). The session ran a cache copy at version `104084f148d4`, the clone's commit on 2026-11-28, before the reader's rewrite (#5 of the reader repo, 2026-11-29): an old PowerShell reader (personal accounts only, capped paging). The guard refused the copy's path; the clone, outside `.claude/plugins`, was never found. P0 checks the install behaviour.

The gate (the user's, 2026-11-30):
1. A plugin-installed reader from **any marketplace** can be bound and used by ingest, audit and clarify, no clone; a plugin update (new version folder; the old one gets `.orphaned_at`, deleted after 14 days, https://code.claude.com/docs/en/plugins/loading.md) needs no rebind.
2. `/wiki:bind-reader` says up front, before searching for a clone or asking, whether a plugin reader can be bound, why not, and how; and says when the installed copy is stale.
3. **Protection: "the same level of protection as with a clone"** (the user's words), with the user's earlier choice that only the bound commands open, resolved to that plugin's folder, and every other mention of `.claude/plugins` stays refused (`wiki`'s folder, `installed_plugins.json`, `known_marketplaces.json`, the guard's Python cache, other plugins); fail closed; any opening stated in the commit message. *Wording adapted for this design (accepted by the owner, 2026-11-30):* nothing under `.claude/plugins` opens to a shell command at all; only the commands the binding names run, from that plugin's folder, through a core script.
4. Claude Code locally, Linux and Windows (Git Bash). **Fits the Copilot plan (`docs/plans/copilot-wiki-support.md`) with no format change:** its `wiki.py` entry point, its argument grammar (§2), its neutral reader items (§6), Copilot's layout `~/.copilot/installed-plugins/<marketplace>/<plugin>/`. No Copilot code now. Cloud sessions unchanged.
5. Clone bindings keep working untouched; no migration.
6. `AGENTS.md`, `CONTRIBUTING.md`; the core stays source- and reader-neutral (ADR 2).

Reach, stated: "any marketplace" holds for readers that are a bash script with subcommands (`bash <x>.sh <command> …`), one script per binding, whose needed arguments can be written plainly (below); both readers in the reference marketplace fit. A plugin's MCP tools were bindable already. A reader that is only `bin/` executables or ad-hoc code can't be bound from its install; `reader-plugin` says so.

Grading after the gate: maintenance 50%, requirements 30%, ease of setup 20%.

## The design in brief

- **A new `sources.sh` operation, `reader <key> <command> [args…]`.** It reads the instance's protected binding, checks that `<command>` is one it names (case-sensitively, on the real argv), asks `plugin_layout.py` for the bound plugin's live install folder, and starts the reader's script with bash, the arguments as a list, in the instance's cache folder. No new script and no new script name: `sources.sh` is a core script already; in the Copilot plan it becomes `wiki.py sources reader …` with nothing to port.
- **Two instance keys and a neutral item form.** `reader_plugin: <plugin>@<marketplace>`, `reader_script: <path>.sh`, and `reader` items `<operation>: plugin:<command>`. `sources.sh settings` renders each `plugin:` item to the client's call form, today `Bash(bash */scripts/sources.sh reader <key> <command> *)`, after the Copilot plan's phase 1c its `wiki.py` form. The binding never holds a call form, a path or a version.
- **The guard opens nothing under `.claude/plugins`.** A plain Bash-tool call of `sources.sh reader` passes as a core-script call, plus a pre-check (a bound key and command, by words), an arguments check (no argument names a protected path or source root), and a naming rule (any other command naming `sources.sh reader` is refused, as `save.sh` is). A direct call into a plugin folder stays refused, with a message that points to the `reader` operation.
- **One module for the clients' plugin layouts, `plugin_layout.py`** (the owner's review, 2026-11-30): where Claude Code (and later Copilot) keeps plugins, which version is live, and what the marketplace records say. The guard asks it which folders to protect; `sources.py` asks it for a bound plugin's folder. Neither knows a layout; `sourcelib.py` keeps only the source side (binding, commands, cache folder). A client's layout change is one edit in one file.
- **Relative arguments.** The reader runs in `~/.cache/wiki-sources/<wiki>/<key>/`, so contracts write output folders relative to it (`--out-dir Garden/`): no `~` or `/` at the start of an argument, as the Copilot plan's grammar requires.
- **bind-reader asks the plugin first.** `sources.sh reader-plugin <plugin>` says how the plugin is present (enabled from a clone, installed copy of a clone, installed from a git host), its version, whether the copy is behind its clone, and whether and how it can be bound. For a plugin reader, the binding is installed before the tests.

## Mechanism

### Data model
```
reader_plugin: onenote@aitchbar-ai-tools
reader_script: scripts/onenote.sh
reader:
  - show scope: plugin:status
  - list notebooks: plugin:notebooks
  - list sections: plugin:sections
  - list pages: plugin:pages
  - read page: plugin:page
  - read section: plugin:section-export
  - download page files: plugin:files
```
- `reader_plugin`: Claude Code's plugin id, `<plugin>@<marketplace>`, each part `[A-Za-z0-9][A-Za-z0-9._-]*`, kept as written for the disk (lowercased only in the guard). The same pair names a Copilot install.
- `reader_script`: plain name segments joined by `/`, ending `.sh`, no `.`/`..`, not absolute.
- `plugin:<command>`: `<command>` is `[a-z][a-z0-9-]*` (`guard.py:154` `_OP`). The set of commands of an instance's `plugin:` items is what runs; nothing else of the reader can. Sign-in and write commands are never an operation: no `reader_deny` needed for them.
- `plugin:` is a fourth item form beside the Copilot plan's `mcp:<server>/<tool>`, `mcp__…` and `Bash(...)` (§6 there). An operation may have other items beside a `plugin:` one (the Copilot plan's alternatives per client).
- Validation, **in `contract.py`** (the guard imports only `contract` and `hookjson`, `guard.py:121-123`; `sourcelib.reader_errors` calls it): `plugin:` items need both keys, and the keys need at least one `plugin:` item; only on an `access: tools` instance; `reader_plugin` isn't the running `wiki` plugin. One function, `contract.plugin_commands(f)`, gives the bound commands to the guard and `sources.py`. A binding that fails validation breaks the sources: the guard fails closed, as for any bad binding.
- An existing `Bash(bash */scripts/reader.sh …)`-style item of a clone binding is untouched: nothing in this design reads a script name from `reader` items.

### Rendering (`sourcelib.reader_rules`, `:765-793`)
`sources.sh settings --key <key>` renders `plugin:<command>` to `Bash(bash */scripts/sources.sh reader <key> <command> *)`, plus the bare `… <command>)` form only if P0 (e) shows Claude Code's ` *)` doesn't match a call with no arguments (review 2, m6; decided in P0, not L1, so no wiki bound in between gets stale lines; review 3, m3). `check-settings` verifies them; `stale` lists a rendered rule no instance binds any more (review 2, m8). In the Copilot plan's phase 1c the same items render to its call form, or to nothing where the guard's `allow` covers plugin calls (its §2, §7): one change in `reader_rules`, no wiki touched.

### Finding the plugin (`plugin_layout.py`, shared by the guard and `sources.py`)
Separation of concerns (the owner's review, 2026-11-30): how a client installs plugins is neither a source concern (`sourcelib.py`: contracts, instances, bindings) nor the guard's own logic. Today the guard holds the only copy (`_plugins_root`, `_CACHE_LAYOUT`, `_NAME_SEG`, `guard.py:166-171`, `386-434`); this design would have needed a second copy for the lookup, and review 3 already found the two drifting (two layouts in one, one in the other). So the knowledge moves to one module, `plugins/wiki/scripts/plugin_layout.py`, standard library only, a guard module by ADR 4's rules (`from __future__ import annotations`; `typing` only under `TYPE_CHECKING`; no `subprocess`, no JSON parse at import time, so the guard pays about a millisecond):
- **The table, per client** (Claude Code now; Copilot's row in its plan's phase): the roots (`CLAUDE_CODE_PLUGIN_CACHE_DIR` if set, else `$CLAUDE_CONFIG_DIR/plugins` if set, else `<home>/.claude/plugins`, `<home>` from `contract._home()`), the folder layouts (`R/cache/<m>/<p>/<v>/` and `R/<m>/<p>/<v>/`; Copilot later `~/.copilot/installed-plugins/<m>/<p>/`, no version folder), the version-segment charset (`[A-Za-z0-9._+-]+`, not `.`/`..`), the live-version rule (no `.orphaned_at`; or `installed_plugins.json` if P0 says so), and where the marketplace records are (`known_marketplaces.json`).
- **For the guard** (moved from `guard.py`, behaviour unchanged): `protected_roots(forms, homes, plugin_path)`, what `_plugins_root` computes today with its limits (never home or above, the wiki or above, a drive or filesystem root), plus the moved root of a bound plugin (below); `cache_layout_hit(text)` for the guard's message. The guard keeps its spellings and normalisation (`norm`, `drive_form`, `slash_form`).
- **For `sources.py`**: `live_folder(plugin_id)` (exactly one live version folder, or a refusal reason: not installed here; only an old version, update incomplete; several, naming them); `marketplace_record(marketplace)` (`source`, `installLocation`, read lazily from `known_marketplaces.json`); `version(folder)`.
- **Callers keep their own concerns:** `sources.py` checks the script (`<folder>/<reader_script>`, a regular file whose real path stays inside the folder's; the folder isn't or doesn't contain `wiki`'s own), and runs `git -C <clone> rev-parse HEAD` for the staleness line (no `subprocess` in a guard module). `sourcelib.py` has no plugin layout code.
- **How the plugin is present** (from live case 2; `reader-plugin`, in `sources.py`, from `marketplace_record` and the folder found):
  1. **Enabled from a local clone, not installed**: runs in place from the clone (`docs/guard.md:87`, observed). Bind it as a clone, by path, as today; `reader-plugin` says "if enabled, it runs from `<clone>`" (it doesn't read settings) and gives the clone's script path.
  2. **Installed copy of a local clone**: a frozen copy. Bindable through `reader`, but `reader-plugin` recommends the clone route (updates with `git pull`), and when the version is a commit that isn't a prefix of the clone's full `HEAD`, says the copy is behind and gives the update or uninstall-and-enable steps. A failing git gives no staleness line, never a refusal (review 3, m6).
  3. **Installed from a git host**: bound through `reader`. `reader-plugin` and `show` print the version; third-party marketplaces don't auto-update by default (loading reference, "When auto-update runs"), so bind-reader suggests `claude plugin marketplace update <m>` and `claude plugin update <id>` (in the user's terminal) when the reader doesn't fit the contract.
- Python reads these files and the cache folders; no shell command names them, so the guard's command checks are not involved.

### The `reader` operation (`sources.py`, about 60 lines; `sources.sh` usage lines)
`bash <wiki plugin>/scripts/sources.sh reader <key> <command> [args…]`:
1. At least two arguments, else usage (review 2, m4). The instance validates and has `reader_plugin`; `<command>` is in `contract.plugin_commands` (case-sensitive: the guard lowercases, review 2). Else: `reader: <command> isn't a command of <key>'s reader binding (bound: status, notebooks, …)`.
2. Resolve the folder and script (above); any doubt refuses, nothing runs.
3. On the real argv, every argument is refused if it has a `..` path segment (the reader runs in the cache folder; `--out-dir ../../x` would leave it unseen by the guard's text check) (review 3, M3).
4. `cwd` = the instance's cache folder `~/.cache/wiki-sources/<wiki>/<key>/` (made if missing).
5. The reader starts through the Copilot plan's fixed driver, `scripts/run-wrapper.sh` (a few lines: read NUL-separated arguments from stdin into an array, then `exec bash -- <script> "${args[@]}"`), which that plan adds for wrappers and keeps; P1 adds it now. The arguments travel NUL-separated on stdin, never on bash's command line: started from Python with arguments on its command line, Git Bash replaced an `@file` argument with the file's contents (the Copilot plan, §2, "Wrappers that stay bash"). The reader's own stdin is then at end of file (no reader needs it). stdout and stderr inherited, stdout flushed first; its exit code returned; termination passed on where the platform allows (review 3, m8). The driver isn't a core script: the guard refuses any command naming it (the plugin's `scripts` folder, as today).
6. **Which bash** (review 3, M3): the Copilot plan's rule, now: on Windows the Git Bash next to `git.exe`; elsewhere a PATH walk in code that skips the current folder, any folder inside the wiki and, on Windows, `System32` (WSL's `bash.exe`). Never `shutil.which` (on Windows it looks in the current folder, the wiki, first).

One Python start per call (0.1 s on Linux, review 2; L2 measures Windows).

`sources.sh`'s header ("read-only view … Writes nothing") changes: `reader` runs a bound reader, which may write into the instance's cache. One new `.py` file, `plugin_layout.py` (above): ADR 4 gains a consequence and `AGENTS.md` lists it with the guard's modules and their `TYPE_CHECKING` rule (accepted by the owner, 2026-11-30). No `reader.py`: the operation stays in `sources.py` (review 2, m11).

### The guard (about 90 lines, review 2's estimate)
- **The operation word** (review 3, M1, M2): the first argument of a plain `sources.sh` call must be a bare `[a-z-]` word; a quoted or escaped one (`'reader'`, `"reader"`, `r\eader`) is refused, since bash would read it as `reader` and the guard's text checks would not. `_DIAG_SOURCES` matches the operation as that first word, not anywhere in the command (today `… reader notes pages x/sources.sh show` passes as a diagnostic while a source is broken). `reader` is refused while a source file is broken.
- **Pre-check `plugin_reader`**, beside `save_form`: for a plain Bash-tool call (`call.tool == "Bash"`; Monitor counts as bash in `hookjson.py:71` and is refused explicitly) of `wiki`'s own `sources.sh` with `reader` as its first word, the next two must be a plain key and command (`[a-z0-9-]` words), the instance must have `reader_plugin`, and `contract.plugin_commands` must hold the command. Else refused, naming the bound commands.
- **Arguments check**: a `sources.sh reader` call's argument text (group 2 of `_SCRIPT_QUOTED`/`_SCRIPT_BARE`, as `save_words` uses, `guard.py:1016-1027`) goes through `protected_hit` and the source-root check before the core-script exemption (`:1107`, `:1139`). So `--out-dir ~/.claude/plugins/…`, into the `wiki` folder, `.claude/sources` or a source root is refused. Guard words are not checked there: the call runs only the reader, and a remote item's name may contain one (review 2, m9).
- **Naming rule** (review 2, M2): any shell command whose normalised text has `sources.sh` followed by `reader` as the next word (ended as `_NAME_END`, `guard.py:164`, so `reader-plugin` doesn't count; review 3, m1), other than the plain Bash call of `wiki`'s own `sources.sh`, is refused (`bash -x /tmp/scripts/sources.sh reader …`, `env bash …`, `bash -- …`, a lookalike path). Fixtures for each.
- **Messages** (the incident followed the generic "read with Read, Grep or Glob"): a command naming a path in a plugin cache layout gets "a reader plugin runs only through `sources.sh reader <key> <command>`; see `sources.sh show <key>` and `/wiki:bind-reader`"; a non-plain `reader` call names the character and "write it plainly: ids for names with `>`, output folders relative to the cache"; an unbound command names the bound ones; an instance without `reader_plugin` says it isn't bound to a plugin.
- **Moved plugins root** (review 1, m4; review 2, m2), computed by `plugin_layout.protected_roots`: when an instance has `reader_plugin` and its plugin's folder exists under `R` (one `isdir`), `R` is protected as `.claude/plugins` is, with `_plugins_root`'s limits kept (never home or above, the wiki or above, a drive or filesystem root, `guard.py:416-419`). Computed lazily, for shell and write calls only (they load the sources anyway). Adds refusals only.
- Unchanged: `_SEGMENTS`, `protected_hit`, every write check, PowerShell, `no_push`, `no_gh_write`, `nested_claude`, `save_form`, `broken_sources` (a `reader` call isn't a diagnostic: refused while a source is broken).

**The opening, for the commit message:** a plain Bash call of `wiki`'s own `sources.sh reader` now runs code from another plugin's install folder, which no command could reach before: only the commands a protected binding names, of the plugin it names, with arguments that name no protected path. Eight skills allow `sources.sh *` in `allowed-tools`, and a user may have such a rule too: there a `reader` call needs no rendered rule, and the guard's pre-check and the `reader` operation's own check are the gates (review 3, m5; said in `sources.sh`'s header too). No refusal is removed; refusals are added (the operation word, the naming rule, the moved plugins root).

### How the model gets the call
`sources.sh show <key>`, for an instance with `reader_plugin`, adds:
```
Reader plugin onenote@aitchbar-ai-tools, installed copy, version 4f2a9c1e0b7d: commands status, notebooks, sections, pages, page, section-export, files
Call: bash <wiki plugin>/scripts/sources.sh reader onenote <command> <arguments>   (plain arguments; output folders relative to the cache)
Sign-in (the user, in a terminal, not Claude): bash "<full script path>" signin …   (see the reader's setup)
```
`show`'s item lines say a `plugin:` item is local (no cloud name; review 3, m7). The sign-in line (review 2, m7) gives the user the copy's full path, since there is no clone path to give; Claude can't run it (the guard refuses the path) and doesn't. A resolution failure: stdout first, then `sources: reader plugin: <message>` on stderr, exit 1 (#149's 3a shape); `due` lists the instance under Skipped. Ingest stops the source (`ingest/SKILL.md:38`); audit marks its claims "not checked here" (`audit/SKILL.md:41`); clarify gets one sentence (show the message, don't read the item; it has none today); bind-reader's hard rule (`SKILL.md:15`) gains: a refusal starting `sources: reader plugin:` doesn't stop it.

### Protection against the clone route

| | Clone route today | Plugin route |
|---|---|---|
| Bound read commands | allow rules, no prompt | allow rules, no prompt; command checked by words (guard) and on the real argv (`reader`) |
| Sign-in / write commands | `reader_deny` deny rules, else a prompt | **refused** (not bound); no prompt can open them |
| Other commands or scripts in the reader's folder | prompt (folder unprotected) | **refused** |
| Writes to the reader's code and hooks | Write/Edit with a prompt | **refused** |
| A lookalike script matching the allow rule | runs with no prompt (review 1, run) | **refused** (naming rule; the reader's path refused) |
| Arguments naming protected paths or roots | refused | refused (arguments check) |
| `wiki`'s folder, plugin records, other plugins | refused | refused |
| A moved plugins root | not protected unless `wiki` is in it | **refused** when a bound plugin is in it |
| Broken binding | fail closed | fail closed |

Known gaps, as for every guard check (`docs/guard.md:96-100`). A guardrail, not a boundary (ADR 3).

## Fit with the Copilot plan (`docs/plans/copilot-wiki-support.md`)
- **Entry point** (its §2): no new launcher; `sources.sh reader` becomes `wiki.py sources reader`. The Python side (`sources.py`) is what both run.
- **Argument grammar** (its §2), corrected by review 3 (M4): what fits today's plain rule doesn't all fit that grammar, and the instance format doesn't depend on it. Fits: options, relative output folders written single-quoted from the start (`--out-dir 'Garden/'`, since `/` isn't a word character there), and work-account ids. Open for the Copilot phase: OneNote personal-account ids contain `!` (`aitchbar-ai-tools/tests/onenote/fake_graph.py:47`), in neither the word set nor the text allow-list; Proton's remote paths start with `/` (`/my-files/…`). Either the grammar admits them for `sources reader` arguments (they reach the reader on stdin, never a command line, so the cross-shell concern there is the caller's line only), or the reader takes them from a file. P2's edit of the Copilot plan lists both.
- **Arguments on stdin**: the same fixed driver (`run-wrapper.sh`) the plan uses for wrappers.
- **Reader items** (its §6): `plugin:<command>` is a neutral form like `mcp:`; it renders per client in `reader_rules`; alternatives per operation are allowed.
- **Rules** (its §7): rendered, so phase 1c changes `reader_rules`, not wikis.
- **Guard** (its §3): no client switch; the pre-check reads words. Its source-deny check (item 5) has nothing to do for `plugin:` items (unbound commands are refused); it still covers other items.
- **Layouts** (its §3, item 8): Copilot's `installed-plugins/<m>/<p>/` (no version folder) is one more row in `plugin_layout.py`'s table, used by the lookup and the guard alike; that plan's protected `installed-plugins/`, `plugin-data/` and `config.json` can live in the same row.
- **Windows** (its §6 table): with `wiki.py sources reader` starting the reader's `.sh` through Git Bash (as its `wiki.py run` starts wrappers), the OneNote and Proton cells for Copilot on Windows can be filled without a PowerShell entry in the reader plugins, given Git Bash (as `codebase` needs). For that plan to decide.
- **Its §1 "reader plugins run from their clone"** becomes one option of three (P2 edits the line).
- **One `reader_plugin` per instance:** where Claude and Copilot both use a plugin reader for an instance, they use the same plugin id.

## Platforms and clients
- **Linux**: as above.
- **Windows, Git Bash**: `sources.sh` is called as today; `sources.py` normalises `R` (backslashes, `C:`); bash gets the script path in `C:/…` form and the arguments as a list. `--e2e` on Windows CI covers the start; L2 the real reader.
- **PowerShell tool, Monitor**: refused.
- **Cloud**: unchanged. `local_reader` (`sources.py:249`) counts a `plugin:` item as local (a local reader), so the instance is unavailable there.

## bind-reader
`sources.sh reader-plugin <plugin>[@<marketplace>]` (read-only, a diagnostic covered by the skill's `allowed-tools`): the id, how it's present (the three cases), the version, the `.sh` scripts in it (names), whether the copy is behind its clone; or why it can't be bound: not installed or enabled here; several marketplaces (name one); several live versions; no `.sh` script (only MCP tools: bind those; only `bin/` or ad-hoc code: can't be bound); it is `wiki`; a cloud session.

Skill changes:
- Step 2, a new first rule: "If a candidate is a plugin's skill (`<plugin>:<skill>`) or the user says the reader is installed as a plugin, run `sources.sh reader-plugin <plugin>` first and report its answer as it is. Never search the disk for a clone: `reader-plugin` names the clone when there is one."
- **Plugin readers: install, then test** (only bound commands run). After mapping, draft the instance file (`reader_plugin`, `reader_script`, `plugin:` items, the `## Reader` section); the user installs it and adds the settings lines; then the `## Bind` tests run through `sources.sh reader`. No deny round. A failed test: a corrected file and a second install. The MCP and clone flows keep today's order.
- If the reader's commands or options don't fit the contract and `reader-plugin` reports a copy behind its clone or an installed version, say "update the plugin first" with the commands, before anything else.
- Arguments plain: ids, relative output folders.

## The onenote contract
Caveats, **Reader seen working**: the `onenote` plugin, bound as an installed plugin (`plugin:` items) or from a clone (as today). The command table moves to id forms (`pages --id <sectionId>`, `section-export --id <sectionId> …`; the reader has them, `onenote.py:1231-1250`, `sections` prints ids, `:1126`) and relative output folders, single-quoted (`--out-dir '<section>/'`, the reader runs in `<cache>`); clone bindings keep absolute `~/…` folders, which still work there. Folder names replace `; & | < > $` and backtick with `-` (a section `Q&A`), as snapshot names replace `/ \ :`. The installed reader must be the Python one (`onenote.sh`, 2026-11-29 or later): say so, with the update commands. Follow-up in the reader repo (not this plan's PRs): its skill's "Wikis call the reader from the repo clone" points to `sources.sh reader`.

## Existing wikis
No migration. Without the keys nothing new runs, and no existing item has the `plugin:` form. Clone bindings keep working. Moving to the installed plugin is a rebind. A `wiki` copy from before P1 reads a `plugin:` item as a broken binding and refuses every shell and write call (fail closed; review 3, m2): a wiki used on two machines needs both on P1 or later before the rebind (cloud copies update themselves, ADR 19). Said in bind-reader's hand-over.

## Setup for the user
1. `claude plugin install onenote@aitchbar-ai-tools` (or enable it from a clone); sign in as the reader's setup says, with the path `show` prints.
2. In the wiki: `/wiki:bind-reader <key>`; install the instance file; paste the settings lines; the tests run; `check-settings`; commit.
3. On an update: nothing in the wiki. Installed from a marketplace that doesn't auto-update: `claude plugin marketplace update` and `claude plugin update` now and then; `show` prints the version.

## Tests (ADR 6)
- A fake reader plugin `tests/sources/reader-plugin/` (`scripts/rdr.sh` prints its argv NUL-separated, its cwd, and exits with a code it's given), copied by a fixture into a temp plugins root in both layouts, with an orphaned version and a second live one; a fake `known_marketplaces.json` for the three presence cases, the local clone a temp git repo; made-up names; `conftest.py`'s `_DROP` gains `CLAUDE_CODE_PLUGIN_CACHE_DIR` and `CLAUDE_CONFIG_DIR`.
- Guard cases through `hookjson.parse` (the `guard_run` fixtures, `tests/test_guard.py:59-65`; `_clean` turns newlines into `;`). Pass: a bound command. Refused, with messages: an unbound command; an unknown key; no `reader_plugin`; non-plain arguments (`>`, `;`, `$`, backtick, newline); an argument naming `.claude/plugins`, the `wiki` folder or a source root; a direct call of the plugin's script (cache-layout message); `bash -x`, `bash --`, `env bash` and a lookalike path with `sources.sh reader`; Monitor; PowerShell; the moved root when bound, and not when nothing bound is in it (`CLAUDE_CODE_PLUGIN_CACHE_DIR=/tmp`); a broken binding.
- `tests/test_reader_binding.py`: the keys and `plugin:` items (one item per operation, as `reader_errors` requires today; alternatives per operation are the Copilot plan's change; review 3, m4).
- Guard additions from review 3: a quoted or escaped operation word refused; `reader` refused while a source is broken; `… reader … x/sources.sh show` not a diagnostic; `reader-plugin` not caught by the naming rule. `reader` op: a `..` argument refused; Windows `--e2e` cases with `@file` and `*` arguments reach the fake reader literally; bash not taken from the wiki or `System32`.
- `tests/test_plugin_layout.py` (new, in-process): the table's roots and layouts, live-version rule, marketplace records, `protected_roots` with every case `_plugins_root`'s tests cover today (moved there unchanged, so the guard's behaviour is pinned before and after the move), Windows spellings as strings; `tests/test_agent_files.py` or the import test: `typing` stays out of `plugin_layout.py` at run time.
- `tests/test_reader_plugin.py` (new, in-process): `reader` (bound command runs in the cache folder; unbound refused; `PAGES` refused, case-sensitive; one argument: usage; exit code passed on); lookup (both layouts, not installed, orphaned only, several live, moved roots, Windows-spelled paths as strings, script missing, symlink out, `reader_script` with `..`, `wiki` itself); `reader-plugin` (the three presence cases, copy behind its clone, version printed); `show` lines and refusal; `due` skip; `settings` rendering of `plugin:` items and `stale`.
- `tests/test_bind_reader.py`: text pins (the `reader-plugin` rule first; no clone search; install-then-test; update-first; the hard-rule exception); `tests/test_skill_save.py` or a clarify pin for clarify's sentence.
- `tests/test_source_neutral.py`: no type, plugin or marketplace name in the new core code.
- End to end (`--e2e`, Linux and Windows CI; `sources.sh` changes): `sources.sh reader` passes `--id 'a b' x/` byte-exact to the fake reader, runs it in the cache folder, returns its exit code; an unbound command exits 1 and the fake never runs.

## Delivery
- **P0, live pre-check (user, about 20 min, no PR; results in `tests/live/results.md`):** on Linux and Windows Git Bash, with a made-up test plugin: (a) `claude plugin install` from a git-hosted marketplace, then `claude plugin update` to a new commit: the cache layout, the `.orphaned_at` marker on the old folder at the update, the version name; (b) `claude plugin install` from a marketplace added from a local clone: does it copy to the cache (as in live case 2), at the clone's commit; (c) the same marketplace with the plugin only enabled: does it run in place; (d) `CLAUDE_CODE_PLUGIN_CACHE_DIR` set: root or cache folder; (e) does an allow rule `Bash(bash */x.sh y *)` match `bash /p/x.sh y` with no further argument. **Exit criteria:** as documented and as case 2 shows → P1 as planned; marker late or several live folders normal → the lookup reads `installed_plugins.json` (internals only); a different layout → back to the design. Nothing depends on how Claude Code matches rules for paths under `.claude/` (no call names one).
- **P1, one PR (core; the owner reviews, guard change):** first commit: `plugin_layout.py` with the guard's existing plugin-root code moved into it, unchanged behaviour, its tests, `AGENTS.md`'s Python list and import rule; then `contract.py` (validation, `plugin_commands`), `plugin_layout.py` (lookup, marketplace records, the bound moved root), `sourcelib.py` (rendering, `stale`), `sources.py` (`reader`, `reader-plugin`, `show`/`due` lines), `sources.sh` usage and header, `guard.py` (pre-check, arguments check, naming rule, messages, moved root, docstring), tests, `--e2e`; `docs/guard.md` rows for the new refusals, the opening and the naming rule's false positives (a commit message naming `sources.sh reader`). The commit message states the opening. Ships alone; the format is final here.
- **P2, one PR (skills, contract, docs):** bind-reader, clarify's sentence, the schema's sentence ("call a reader plugin through `sources.sh reader`, as `show` prints; never look for a clone"); the onenote contract; `docs/guard.md` (false-positive row `:85`, paragraph `:87`, rewritten with the three presence cases), `docs/sources.md`, `docs/skills.md`, `docs/setup.md`, `README.md`; `docs/adr.md` (a new decision; ADR 4: `plugin_layout.py`, one place for the clients' plugin layouts, a guard module; ADR 3: one more core-script operation, with an arguments check and a naming rule; ADR 11: the `plugin:` form, the install-then-test order, and its last line goes; ADR 2: `sources.py` reads keys only); `docs/roadmap.md` (the parked row removed; **Reader plugins for connector workarounds** notes the lookup now exists); `docs/plans/copilot-wiki-support.md` (§1's clone line; §6's fourth item form; §6 table's Windows cells, as an option). Live checks L1-L4 before merging. This plan file goes with P2.

Size: production about 100 `sources.py` (with the presence cases and the git compare), 60 `sourcelib.py`, 110 `plugin_layout.py` (about 40 of it moved from `guard.py`), 50 `contract.py`, 60 `guard.py` net, 10 `sources.sh`, 10 `run-wrapper.sh`; skills about 35 lines; tests about 420; docs about 120 changed.

## Live checks
- **L1** (P2; ingest, audit and clarify are the user's steps): bind the installed `onenote` with `/wiki:bind-reader`; `/wiki:ingest <key>`, `/wiki:clarify`, `/wiki:audit` on a cited page; no clone on disk; bare `sections` with the rendered rules (one or two rules needed).
- **L2** (P2): L1's ingest on Windows Git Bash, a user folder with a space if available; time per call.
- **L3** (P2): `claude plugin update` between sessions and mid-session: no rebind, no settings change.
- **L4** (P2): bind-reader's first answer for each presence case (enabled from a clone, installed copy of a clone that's behind, installed from GitHub), a plugin not installed, one with only `bin/`, and in a cloud session.

## Risks
1. Claude Code changes its cache layout, marker or `known_marketplaces.json`: `reader` refuses (closed); `reader-plugin` loses the clone hint, not the binding. The fix is one edit in `plugin_layout.py`'s table, which the guard and the lookup share.
2. A reader whose needed arguments can't be plain, with no id form, can't be bound from its install (it can from a clone).
3. A planted version folder in a plugins root needs a write the guard refuses (`.claude/plugins`, and a bound moved root).
4. One Python start per reader call, against a network call each.
5. The naming rule refuses harmless text naming `sources.sh reader` (a commit message); listed as a false positive.

## Rejected alternatives
| Design | Gate | Maint. 50% | Req. 30% | Setup 20% | Score | Why not |
|---|---|---|---|---|---|---|
| C, a core launcher (backbone; here a `sources.sh` operation, with A's layout lookup and arguments check) | passes | 7.5 | 8 | 7 | **7.55** | chosen |
| A, narrow guard exception by real path | passes after review 1's fixes | 7 | 7.5 | 7 | 7.15 | about 150 lines of text matching in the guard's path check; unattended use depends on Claude Code running `bash ~/.claude/…` under an allow rule without a prompt (unverified); opens the plugin folder; its rules hold a call form the Copilot plan replaces |
| B, the plugin's `bin/` on PATH | **fails** "any marketplace" | (8) | (7) | (7) | out | every reader must ship `bin/`; PATH-walk shadow checks in the hook; reported shell-snapshot bugs |

Within C, rejected: a separate `reader.sh` launcher (review 2, M1: the name collides with readers' own scripts and would sit in every binding; and the Copilot plan removes `.sh` launchers); `exec bash` from a launcher (replaced by Python starting bash with a list, the Copilot plan's own rule); launcher-shaped `Bash(...)` items in the binding (a call form the Copilot plan's phase 1c replaces: the `plugin:` form is rendered instead).

## Review outcomes
Round 1 (`fable`), A as the backbone; not ready. B1 (bind order) fixed: install-then-test. M1 (text matching), M2 (P0 could change the design): resolved by switching to C. M3 (messages), M4 (size, validator location, clarify, hard rule): fixed. Minors m1-m14 taken or moot, as recorded in round 2's table.

Round 2 (`fable`), C as the backbone; ready after two edits. M1 (`reader.sh` collides): resolved, no new script at all (`sources.sh reader`). M2 (lookalike only in the plain spelling): fixed by the naming rule. m1 (gate wording): flagged in requirement 3 for the user. m2 (moved root limits, lazy): taken. m3 (both layouts): taken, and in P0. m4 (argument count, case): taken. m5 (guard size): 90 lines. m6 (bare command vs ` *`): both rules rendered, L1 decides. m7 (sign-in path): `show`'s sign-in line. m8 (stale rendered rules): taken. m9 (guard words in arguments): stated. m10 (`test_reader_steps.py`): pins go in `tests/test_bind_reader.py`. m11 (ADR 4): stated, no new `.py`.

Round 3 (`fable`); ready after four edits, all taken. M1 (quoted operation word gets past the text checks): the first argument must be a bare word. M2 (a `reader` call passing as a diagnostic while a source is broken): the operation matched as the first word; `reader` refused while broken. M3 (Windows: arguments on bash's command line; `shutil.which` finds the wiki's or WSL's bash): arguments on stdin through the Copilot plan's `run-wrapper.sh`; bash found by that plan's rule; `..` refused on the real argv. M4 (Copilot grammar claims): corrected; `!` in OneNote ids and Proton's `/` paths listed as open for the Copilot phase; output folders single-quoted. Minors m1-m9 taken (name-end boundary; pre-P1 copies; one rule decided in P0; one item per operation in P1; the broad `sources.sh *` permission stated; git prefix compare; `show`'s local line; flush and termination; `sourcelib.py` 150 lines).

After the pull request opened, the owner's review on separation of concerns: the plugin lookup sat in `sourcelib.py` (the sources' library) and duplicated the guard's copy of Claude Code's layout. Fixed: `plugin_layout.py`, one module for the clients' plugin layouts, shared by the guard and `sources.py`; the guard's `_plugins_root` moves into it unchanged in P1's first commit. ADR 4 and `AGENTS.md` change for the new file (accepted). Alternative kept on record: the table in `contract.py` (no rule change, but a second concern in the contract module).

After round 2, from the owner's review against the Copilot plan: the binding held a call form that plan replaces, a new `.sh` launcher of the kind it removes, and `~/…` arguments its grammar refuses. Fixed: the `plugin:` item form rendered per client, the work as a `sources.sh` operation in Python, the reader run in the cache folder with relative arguments. From live case 2 (an installed copy of a local clone, frozen before the reader's rewrite): the three presence cases, the version and staleness lines, update-first in bind-reader, P0 steps (b) and (c).

## Evidence
- Guard: `plugins/wiki/scripts/guard.py` 121-123, 166-171 and 386-434 (the plugin-root code that moves to `plugin_layout.py`), 140-171, 217-221, 386-434, 530-543, 576-663, 949, 1000-1027, 1063-1090, 1100-1160; `hookjson.py` 71, 112-113.
- Bindings: `contract.py` 214-245; `sourcelib.py` 677-710, 765-793, 940-960; `sources.py` 249-258; `sources.sh` header.
- Skills: `ingest/SKILL.md` 38; `audit/SKILL.md` 41; `clarify/SKILL.md` 32; `bind-reader/SKILL.md` 15, steps 2-6.
- Docs: `docs/guard.md` 59, 85-87, 96-100; `docs/adr.md` 2, 3, 4, 11, 19; `docs/roadmap.md` 46; `docs/plans/copilot-wiki-support.md` §1, §2, §3, §6, §7; onenote `SOURCE.md` 9, 112-125.
- Reader: `aitchbar-ai-tools` `plugins/onenote/scripts/onenote.py` 24, 43, 75, 785, 1126, 1231-1250; commits `104084f` (2026-11-28, PowerShell reader) and `2cabb13` (2026-11-29, Python reader).
- Claude Code: https://code.claude.com/docs/en/plugins-reference; https://code.claude.com/docs/en/plugins/loading.md.
