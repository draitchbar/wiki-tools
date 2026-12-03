# Plan: Copilot readers, source by source

Status: design draft, 2026-12-03, from three competing designs (graded below) and an adversarial review in progress; three rule changes are pending the owner's answer (section 9). Not started. Replaces phases 3 to 5 of `docs/plans/copilot-wiki-support.md` (its sections 6, 9 and 12 point here) and the approved plan `docs/plans/installed-plugin-readers.md` (absorbed; its decisions and the ADR changes the owner accepted there stand). Indexed in [the roadmap](../roadmap.md). Deleted when the codebase step is done.

## Goal and requirements

Every source type works in GitHub Copilot CLI on par with Claude Code, **one source at a time**, after a **clean-up** that removes what phases 1 to 2 left behind. The owner's answers (2026-12-03):

1. **Clean-up first:** the Copilot plan's phase 5 items that don't depend on readers (the old `.sh` shims and the guard's old script form, from **2026-12-10**; `py_version.py`; the ADRs already earned) and the code-size plan's phases 1 and 2. `git.sh`/`gh.sh` to Python waits for the codebase step.
2. **All seven types:** `jira`, `ms-teams`, `onenote`, `proton-files`, `google-drive`, `gmail`, `codebase` (absorbs the Copilot plan's phase 4). **Done** for a source: a wiki binds it and ingests it (researches, for `codebase`) in Copilot CLI on **Windows and Linux**, under the same guard as Claude Code, proven by a **live run**; Claude keeps working throughout. Work outside this repo is the source's named prerequisite, in its own repo.
3. **`installed-plugin-readers.md` absorbed:** built once, for both clients, on `wiki.py`.
4. **Grading:** requirements as a gate; then maintenance 50% (including value per pull request), requirements 30%, ease of setup 20%.

Constraints: `AGENTS.md`, `CONTRIBUTING.md`, the ADRs; unattended Copilot runs stay out of scope (ADR 21); interactive Copilot only.

## The design in eight lines

1. **Clean-up in four pull requests:** size limits; one shared `main` with each command as a core and a thin `main`; everything moved to the call form; then (on or after 2026-12-10) shims, launchers, the guard's old script form and `py_version.py` removed, and the earned ADRs recorded.
2. **A spike on Jira** settles the facts that could change the format before it is fixed.
3. **The instance format is fixed once,** in the first reader pull request, for every form a later source needs (several items per operation, `mcp:<server>/<tool>`, `plugin:<command>` with `reader_plugin`/`reader_script`). An older plugin copy would read a later form as a broken binding and lock the other client out of the wiki; fixing the format once avoids that at three points.
4. **Behaviour grows per source:** each source's pull requests add only what it needs first (Jira: `mcp:` rendering, Copilot's MCP names in the guard, the session surface, the probe, the merged bind; OneNote: plugin readers for both clients).
5. **No client switch in the guard;** the scripts read one session marker to say which reader items this session can use.
6. **Every ingest, research and audit starts with a reader probe** (the contract's `probe:` operation) before any state changes; a missing tool is "no reader in this session", skipped with nothing changed.
7. **Reader plugins are started by `wiki.py`** (`{wiki} sources reader <key> <command>`), a `.py` entry directly, a `.sh` one through `run-wrapper.sh`; no shell between the model and the reader, so a reader plugin needs a Python entry for Copilot on Windows, not a PowerShell one.
8. **Order:** Jira, Teams (both MCP: Work IQ is already connected in the owner's Copilot), OneNote, Proton, codebase, then Google Drive and Gmail (gated by the `gws` reader outside this repo).

## 1. Clean-up

### The date gate
ADR 19 (`docs/adr.md:256`, `docs/development.md:11`): a `hooks.json` change keeps the previous launch lines working for a week, because a cloud session runs its snapshot's `hooks.json` until the environment is rebuilt. `hooks.json` last changed in b5bb0ab (2026-11-30), so the hook-line shims (`py-launch.sh guard`, `schema.sh`, `cloud-update.sh`, `sync-status.sh`) may go from 2026-12-07. The owner's **2026-12-10** (a week after the last shim change, #183) is used for all removals. Condition: no pull request changes `hooks.json` before C4, or the date moves to a week after it. C4's description quotes `git log -1 --format=%cI -- plugins/wiki/hooks/hooks.json`. An environment not rebuilt for longer fails closed (every call refused) until rebuilt; `plugins/wiki/cloud/SETUP.md` says so.

### C1. Size limits (code-size phase 1, `docs/plans/code-size.md`)
As planned (ruff `C901`, `PLR0911/0912/0913/0915`, `RUF100`; a `noqa` per offender naming the new ADR; `tests/test_code_size.py`), with **re-measured ceilings**: `guard.py` 2580, `sourcelib.py` 1293, `save.py` 1005, `sources.py` 746, `wiki_check.py` 642 (000e21d). The size ADR lands here. No behaviour change.

### C2. One `main`, each command a core plus a thin `main` (code-size phase 2)
`sourcelib.run_main`, one `Die`, `home()`, `cache_dir(root, key)`; `file_snapshot`, `sync_status`, `ocr`, `decode_download` and `wrapperlib`'s helpers converted; the four hand-built cache paths go. Before the readers because `sources reader` and `plugin_layout.py` are written core-first from the start.

### C3. Everything to the call form (no guard change)
- Skills' `allowed-tools` lines for `decode-download.sh`, `file-snapshot.sh`, `ocr.sh` (`ingest`, `audit`, `clarify`) go: the guard's `allow` covers the call form.
- Contract bodies switch to `{wiki} decode-download`, `{wiki} file-snapshot <key> compare|save`, `{wiki} install-source-file` (`gmail`, `google-drive`, `ms-teams`, `onenote`, `proton-files`; 13 references).
- **The gap the old form still covers** (paths the grammar can't carry: Claude's absolute `tool-results/*.bin`, names with `( ) ' & !`): `ocr` and `decode-download` take an input `'@<file>'`, a relative file below the wiki or the key's cache folder whose first line is the real path, read as data by the core, which applies today's checks to it. The grammar doesn't change. `google-drive` and `gmail` get the narrowed cache `Edit` rule `onenote` already has, so writing the path file doesn't prompt. `ingest/reading-files.md` loses its old-form fallbacks.
- `sourcelib._HELPER_ALLOW` becomes a **legacy shape**: still valid (an instance file must not turn broken, which would block the wiki), never drafted, never rendered; `wiki-check` reports the item and a matching settings rule as INFO "no longer needed". `bind-reader` stops drafting helper items. ADR 11's `reader_allow` paragraph amended.
- `KEPT_SCRIPTS` in `tests/test_agent_files.py` empties and the test inverts: no skill or contract names a core `.sh` script.

### C4. Removal (merge on or after 2026-12-10)
- **Removed:** `py-launch.sh`, `py-run.sh`'s launcher part, `schema.sh`, `cloud-update.sh`, `sync-status.sh`, `sources.sh`, `lint.sh`, `wiki-check.sh`, `save.sh`, `ocr.sh`, `decode-download.sh`, `file-snapshot.sh`, `install-source-file.sh` (about 590 bash lines); `py_version.py` and its `mypy.ini` entry. `py-run.sh` keeps only `_pr_call` while `lib-source.sh` needs it (until the codebase step).
- **Guard:** stops accepting plain calls of core `.sh` scripts (`CORE_SCRIPTS`' `.sh` paths, `LOOKALIKE_ENDS`, `_DIAG_SOURCES`' `sources.sh` form, the `save.sh` plain-call path); `MODEL_CALLABLE` becomes a literal set; the text rule refusing anything naming `save.sh` stays. Plain calls of `sources/*/*.sh` and wikis' local `.sh` wrappers stay accepted (codebase until its step; local types beyond it). **A tightening only**, said in the commit.
- **Tests:** `test_hooks_skew.py`, `OLD_HOOK_LINES`, `test_py_launch.py`, the launcher cases of `test_py_run.py` and `test_bash_scripts.py` removed; fixtures calling an old form become `block-` fixtures with the call-form hint; `--e2e` green on both OSes.
- **ADRs recorded:** 4 rewritten (Python through one entry point, no shims or launchers); 19 amended (the week rule stays for future `hooks.json` changes; the old lines are gone); 3 amended (the call form; Copilot's tool classes; source denies in both clients); 9 extended from repo development to the plugin; a new **"Two clients, one plugin"** (entry point, hooks, context and skills for both clients; no client switch in the guard), amended per source below.
- **Existing wikis:** old settings rules naming core `.sh` scripts are dead and reported INFO since C3; nothing to migrate.

## 2. The reader mechanism: what is built when

| Part | Built in | Files |
|---|---|---|
| **Format:** alternatives, `mcp:`, `plugin:`, `reader_plugin`/`reader_script` (`.py` or `.sh`), `probe:` in contracts | J1 | `contract.py`, `sourcelib.reader_errors` |
| `mcp:` rendering to Claude rules (with the cloud pair) and to Copilot names; denies under every name | J1 | `sourcelib.reader_rules`, `guard.add_tool_names` |
| Session surface (`claude-local`, `claude-cloud`, `copilot`) replacing the cloud-only `local_reader`; "available", "configured, unverified", "no reader in this session", "needs a newer wiki plugin" | J1 | `sources.py` |
| Copilot MCP names in the guard (known servers, longest prefix, ambiguity refused) | J2 | `guard.py` |
| Reader probe; merged bind flow | J3 | skills `ingest`, `audit`, `clarify`, `research`, `bind-reader`; schema |
| Plugin readers: `plugin_layout.py` (Claude and Copilot rows, directory marketplaces), `{wiki} sources reader`, `{wiki} sources reader-plugin`, `'@<file>'` reader arguments | O1, O2 | new `plugin_layout.py`; `sources.py`; `guard.py` |
| `git.py`, `gh.py` on `wrapperlib`; `lib-source.sh` gone | K1 | `sources/codebase/` |

### Data model (fixed in J1)
```
reader_plugin: onenote@<marketplace>        # optional, with reader_script and plugin: items
reader_script: scripts/onenote.py           # relative, .py or .sh, no ..
reader:
  - search: mcp__claude_ai_Atlassian_MCP__searchJiraIssuesUsingJql    # Claude literal (claude.ai connector)
  - search: mcp:atlassian/searchJiraIssuesUsingJql                    # neutral MCP item
  - find project: mcp:atlassian/executeRead name=getVisibleJiraProjects
  - read page: plugin:page                                            # plugin reader
  - list folder: Bash(proton-reader list *)                           # CLI on PATH
reader_deny:
  - mcp:atlassian/executeWrite
```
- Several items for one operation are **alternatives**; the session uses the first usable one. "Reader binds '<op>' twice" (`sourcelib.py:707`) becomes "the same tool twice". A tool can't be in both `reader` and `reader_deny`. Dispatcher limits (ADR 11) apply per item.
- `mcp:<server>/<tool>`: `[A-Za-z0-9_-]+` each; rendered `mcp__<server>__<tool>` (Claude, plus the cloud name where `connectors.md` pairs the server) and `<server>-<tool>` (Copilot). A server named `github…` is refused (ADR 3).
- `plugin:<command>` with both keys, as approved (`installed-plugin-readers.md`, "Data model"), and `reader_script` may also end in `.py`.
- **Contracts:** an `access: tools` contract gains `probe: <operation>` (its Check's first read-only call); `sources show` prints the probe and the instance's reader notes inline.
- A form whose runtime isn't built yet (`plugin:` before O2) validates and shows as "needs a newer wiki plugin": never available, never broken.
- Existing instances stay valid; the legacy `reader_allow` helper shape too (C3).

### Which items a session can use (J1)
The surface comes from `COPILOT_CLI=1` (Copilot) and `CLAUDE_CODE_REMOTE=true` (Claude cloud), in scripts only; the guard never reads them.

| Item | claude-local | claude-cloud | copilot |
|---|---|---|---|
| `mcp__…` literal | configured, unverified | if paired (ADR 17) | not usable |
| `mcp:` | configured, unverified | configured, unverified | configured, unverified |
| `Bash(...)`/`PowerShell(...)` | available if on PATH | not usable | available if on PATH (a `Bash(bash …)` item not on Windows) |
| `plugin:` | available if the plugin is found | not usable | available if the plugin is found |

No usable item for a required operation: **"no reader in this session"**: `list` and `show` say so, `due` and unattended runs skip it, ingest refuses it, audit marks its claims unresolved; state, cursor, cache and **Check needed** untouched. If the spike shows `COPILOT_CLI` missing from Copilot's agent shell, the session-start hook (which sees it) prints `Session: copilot` and the skills pass `--session copilot`.

### Copilot MCP names in the guard (J2)
- Today a Copilot `<server>-<tool>` is `unknown` and refused (`hookjson.py:129-137`); denies are already registered under the dashed name (`guard.py` `add_tool_names`).
- **New:** after the sources load, an unknown name is MCP when it is `<s>-<t>` and `s` is the **longest known server** followed by `-`. Known servers: every server of an `mcp:` item or `mcp__s__…` item in a binding (`reader` or `reader_deny`). The call gets the canonical name `mcp__s__t`, so limits, denies and source denies apply unchanged. Any other dashed name stays unknown and refused (Copilot's default GitHub server included).
- **Ambiguity:** two known servers where one plus `-` is a prefix of the other (`a`, `a-b`) are refused at validation ("rename one server"), so a valid wiki never has the case (settles the Copilot plan's section 3, item 4).
- **Pending the owner (rule change 2):** only bindings make a server known, not the wiki's `.mcp.json` or `.github/mcp.json` as the Copilot plan proposed. Alternative that keeps the plan: also read those files' server keys (about 30 guard lines).
- **A loosening, named in the commit:** today every Copilot MCP call is refused; after J2 a bound server's tools pass, as Claude's do. An unbound server stays refused in Copilot where Claude prompts (`docs/guard.md`).
- **Tests:** a generated parity matrix: every bound tool, an unbound one, a limited dispatcher in and out of its limit, a denied write tool, under Claude local, Claude cloud and Copilot names, each with the same decision; the spike's captured payloads as fixtures.

### Probe and merged bind (J3)
- **Probe:** every ingest, research and audit of an `access: tools` instance first confirms each required operation's tool is in the session's tool list (Claude's ToolSearch, Copilot's `tool_search_tool`, both harmless to the guard), then makes the `probe:` call. Only after it passes may the run change state, cursor or cache. A missing tool: "no reader in this session", skip, report. An error from the reader: the existing failed Check. One paragraph in the schema; one line in each skill.
- **Bind, merged:** `/wiki:bind-reader <key>` runs in the client being bound, runs the canary, offers the readers this session has, and drafts an instance that **keeps the other client's items** and adds this session's as alternatives (`mcp:` when the server is the same in both clients, a literal for a claude.ai connector).
- **Pending the owner (rule change 1): one order for both clients, draft, install, then test.** In Copilot a server is refused until a binding names it, so testing first is impossible there; the approved plugin plan installs first already. The denies are in force before the first test call. Claude change: the separate "deny settings first" round becomes part of the one install. Alternative that keeps today's Claude order: two orders in the skill (test first in Claude, install first in Copilot).
- In Copilot there are no settings lines; the deny is verified by one call of a denied tool, which the guard must refuse.

### Plugin readers (O1, O2; the absorbed plan on `wiki.py`)
Kept from the approved plan: the instance keys and `plugin:` items; nothing under any plugins folder opens to a shell command; the reader runs in the instance's cache folder with relative arguments; `plugin_layout.py` as the one module for client layouts, used by the guard and `sources.py`; `reader-plugin` first in bind, never a clone search; its tests and live checks. Changed by building on `wiki.py` after C4:
- **`{wiki} sources reader <key> <command> [args…]`** (a core plus a thin `main`). The call form gives the guard the real argv, so the approved plan's naming rule and operation-word checks are moot: the guard part shrinks from about 90 lines to about 40 (key and command bound; arguments free of protected paths and source roots; refused while broken; plugin roots protected from `plugin_layout`). No settings rules for `plugin:` items in either client (the guard's `allow` covers the call form).
- **Entry kinds:** a `.py` entry runs as `<py> -I -X utf8 <script>` (no `-S`: a reader may need its site-packages), arguments as a list; a `.sh` entry through `run-wrapper.sh` with arguments on stdin and Git Bash found as today.
- **`'@<file>'` arguments:** an argument `'@<file>'` (relative, below the instance's cache) is replaced by the file's lines, one argument each, read by the core. Carries OneNote personal ids with `!` and Proton remote paths starting `/` without a grammar change. The guard applies the arguments check to the file's text at hook time (a guardrail: the file can change between the hook and the run, ADR 3).
- **`plugin_layout.py`:** Claude's rows as approved (`cache/<m>/<p>/<v>/`, `.orphaned_at`, the marketplace records, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`) **and Copilot's** (`$COPILOT_HOME` or `~/.copilot`, `installed-plugins/<m>/<p>/`, settled by O1's pre-check since the docs disagree), plus directory marketplaces of either client. Lookup: the session's client's install, a directory marketplace, then the other client's install; `show` says which. **One binding serves both clients** and clone and install alike.
- **`{wiki} sources reader-plugin <plugin>`:** the approved presence cases, per client.
- Cloud: `plugin:` items are not usable there.

## 3. Per source

C = Claude, Cp = Copilot; L = Linux, W = Windows. Every source's **done** run: in Cp L and Cp W, `/wiki:bind-reader` and `/wiki:ingest` (the user's steps), a second ingest from the cursor, `/wiki:audit` on one cited page, one deny probe refused by the guard; plus a Claude regression ingest of the same instance. Each step starts only after the previous one is done.

### Step J: `jira` (the spike's source; builds the MCP half)
- **Routes:** C local and cloud: the claude.ai Atlassian connector (literal; cloud name from `connectors.md`). Cp L and W: the GitHub-hosted Atlassian Rovo connector (`/mcp`, https://docs.github.com/en/copilot/concepts/customizations/copilot-connectors) or the Atlassian remote MCP server (https://github.com/atlassian/atlassian-mcp-server) in `~/.copilot/mcp-config.json` or a committed `.mcp.json` with only `${VAR}` references; the spike picks the route the docs recommend.
- **Outside prerequisites:** none in other repos; per machine a connector or server (and possibly the org policy for Copilot connectors).
- **Pull requests:** J1 format, rendering, surface; J2 guard names; J3 probe, bind, the Jira contract (`probe: site access`, `## Bind` names per client, the dispatcher limit in both spellings).
- **Tests:** binding forms and the surface table (`test_reader_binding.py`, `test_sources*.py`); the parity matrix; `ingest all --unattended` (Claude) with a configured `mcp:` server disabled leaves state, cursor and cache byte-identical.
- **Live, besides done:** L4 (the save `ask` in Copilot interactive: default, assisted, `--allow-all`; on a throwaway private repo, never a real wiki), L8 (fresh `COPILOT_HOME`, activation from `extraKnownMarketplaces`).
- **Migration:** none. Adding Copilot is a bind run in Copilot, which merges its items in.

### Step O: `onenote` (first plugin reader)
- **Routes:** C local, Cp L, Cp W through `plugin:` items (installed or a directory marketplace from the clone). C cloud: not available (ADR 20). Clone bindings with `Bash(...)` items keep working in Claude.
- **Outside prerequisite (the `onenote` plugin's repo):** a Python entry (`onenote.py`, its implementation already) taking relative output folders and id forms. **Pending the owner (rule change 3):** this replaces the "PowerShell-callable entry" named in the Copilot plan and the owner's answer 2, since `wiki.py` starts the reader and no shell is between. Alternative that keeps it: a `.ps1` entry kind in `sources reader` (about 30 more lines).
- **Pull requests:** O1 `plugin_layout.py` (the guard's plugin-root code moved in unchanged first), with its live pre-check (the approved P0 a to e, plus Copilot's install layout and a directory-marketplace reader, L9); O2 `sources reader` and `reader-plugin`, the guard checks, `@file` arguments, the OneNote contract (id forms, relative `--out-dir`, `probe: show scope`), skills and docs; `installed-plugin-readers.md` and its roadmap item deleted.
- **Tests:** the approved fake reader plugin in every layout of both clients, a `.py` and a `.sh` entry; `--e2e` passing `'a b'`, `*`, `@file` with `!` and `/x` byte-exact through bash, Git Bash and pwsh.
- **Live, besides done:** the approved L1 to L4 in Claude (an update needs no rebind; the presence cases).
- **Migration:** none required. `docs/plans/onenote-migration.md` stays gated on its admin grant and moves to a `plugin:` binding when it runs.

### Step P: `proton-files`
- **Routes:** C local, Cp L, Cp W through the `proton` plugin's entry and `plugin:` items; clone bindings stay for Claude.
- **Outside prerequisite:** the `proton` plugin's Python entry; `--to` relative to the cache; the `proton-drive` CLI on Windows (unverified).
- **Core:** none. Remote roots start with `/my-files/`, so they travel as `'@roots'`.
- **Contract:** Fetch and Check with relative `--to` and `@roots`; the probe. `forbidden_tools: Bash(proton-drive *)` already holds in both clients.

### Step K: `codebase` (absorbs the Copilot plan's phase 4)
- `git.sh`, `gh.sh` ported to `git.py`, `gh.py` on `wrapperlib` (about 790 bash lines for about 550 Python); `lib-source.sh`, `py-run.sh` and the contract parity test go. Contract `scripts:` names the `.py` files; `read_tools` lose the `.sh` rules.
- **Guard:** stops accepting plain calls of *standard* `.sh` wrappers; wikis' local `.sh` types stay accepted through `run-wrapper.sh` and `wiki-check` suggests `{wiki} run`. `agent_only` checked as today.
- **L7 first** (background and nested children carry `agent_id`; Copilot honours agent `tools:`): `agent_only` rests on it. A failure keeps codebase Claude-only and is reported.
- **Routes:** every local route through `{wiki} run codebase git.py …`; no Git Bash for Copilot on Windows after it. C cloud unchanged.
- **Done:** `/wiki:research` and `--critique` in Cp L and Cp W, plus Claude.
- **Migration:** old `Bash(bash */sources/codebase/*.sh *)` rules reported INFO.

### Step T: `ms-teams` (second MCP source; reuses step J)
- **Routes:** C local and cloud: the Microsoft 365 connector, unchanged. Cp L and W: **Work IQ** (https://learn.microsoft.com/microsoft-365-copilot/extensibility/workiq-overview), already connected in the owner's Copilot CLI (owner, 2026-12-03), so its licence and tenant consent are in place; bound with `mcp:` items, its write tools (it can create messages) in `reader_deny`.
- **Outside prerequisites:** none in other repos; per machine, Work IQ connected in Copilot.
- **The open question is coverage, not access:** whether Work IQ's tools give what the contract's operations need (channel and chat messages with paging and times, the folder listing with sizes for the snapshot walk, file download into the cache). Work IQ is built for Copilot's own answers, so some tools may return summaries rather than items. Checked in the spike (S8). Where an operation is missing, the instance binds what Work IQ covers and the step says which operations stay Claude-only, or a read-only Graph reader fills the gap later through step O's route (outside this repo).
- **Core:** none expected beyond step J; the folder walk is `{wiki} file-snapshot` since C3; L6 only if Work IQ needs a token in `.mcp.json`.
- **Contract:** `## Bind` with Work IQ's names, its write tools to deny, `probe:`.
- **Migration:** none; adding Copilot is a bind run in Copilot.

### Steps D and G: `google-drive`, then `gmail`
- **Outside prerequisite:** the `gws` reader plugin (roadmap): a Python entry, read-only scopes, a `status` that checks the granted scopes and the version, protection of `~/.config/gws/`. `gws mcp` has no read-only mode, so it is a command reader.
- **Routes:** C local: the claude.ai connectors (unchanged) or the `gws` plugin; C cloud: Gmail through its connector, Drive unpaired (ADR 17); Cp L and W: the `gws` plugin through `plugin:` items (no Google connector is listed for Copilot, https://docs.github.com/en/copilot/reference/supported-connectors).
- **Core:** none. The reader writes downloads into the cache itself, so the `tool-results/*.bin` gap doesn't arise on this route; `decode-download` stays for the connectors.
- **Contracts:** `guard_words: gws`, `## Bind` names, the probe. Drive first (one state rule fewer), Gmail reuses it.

## 4. The spike (Jira, about a day, no product code)

During C4's wait, with the `tests/live/` driver, a capture-only PreToolUse hook and a throwaway wiki with a hand-written instance, on Windows and Linux. Only what could change the format J1 fixes or the guard's J2:

| # | Question | If it fails |
|---|---|---|
| S1 | Copilot's `tool_name` for the Rovo connector and for a remote server configured as `atlassian` and as a dashed name: exactly `<server>-<tool>`, case kept? | the rendering rule changes before J1 (e.g. a case rule; or, if the connector's server name isn't stable, connector items get a literal Copilot form) |
| S2 | Copilot's MCP `tool_input` shape: is the dispatcher's `name` top-level? | the limit check reads Copilot's shape in `hookjson`; if it is missing, dispatcher operations (both only recommended) are refused in Copilot |
| S3 | The Rovo server's short tool names against the claude.ai connector's | they differ: `## Bind` lists two name sets, and `mcp:` serves only same-named servers |
| S4 | L1 on Linux: the guard's deny honoured interactively | the MCP route fails the gate on Linux: Jira in Copilot waits for a command reader, and step O goes first |
| S5 | L5: `COPILOT_CLI` in the agent shell, Linux and Windows | the `Session: copilot` fallback |
| S6 | Sign-in from Copilot CLI (OAuth in the connector or the remote server); if only a token works, L6 (`${VAR}` in a project `.mcp.json`) | setup docs; without either, per-user `mcp-config.json` only |
| S7 | Copilot's tool search lists an MCP server's tools | the probe rests on the call alone |
| S8 | Work IQ in the owner's Copilot: its server name and `tool_name` form, its tool list against `ms-teams`' operations (messages with paging and times, folder listing with sizes, download), and which tools write | coverage short: step T binds what it covers and names the rest, or waits for a Graph reader; a different name form: as S1 |

Plugin-layout questions (P0, L9) change only step O's internals and run in O1. Results go to `tests/live/results.md`; the spike's pull request confirms or revises this plan before J1.

## 5. Order, and why
**C1 → C2 → C3 → C4 (≥ 2026-12-10) → spike (parallel with C4's wait) → J → T → O → P → K → D → G.**
- **Jira first:** no outside dependency; it carries the spike and builds the MCP half; the dispatcher limit is the hardest guard case.
- **Teams second:** Work IQ is already connected in the owner's Copilot, so it needs nothing outside this repo and reuses step J's MCP half with no new core code; its tool coverage is checked in the spike.
- **OneNote third:** the approved plan already waits for it (a live incident, value in Claude too); it builds the plugin half that P, D and G reuse; its reader is Python already.
- **Proton fourth:** almost free after O.
- **Codebase fifth:** in-repo only, independent of readers; it comes before the steps the `gws` reader gates, so nothing in-repo waits on it.
- **Drive, Gmail last:** each ships when the `gws` reader exists.

## 6. Protection, both clients
- **Nothing weakened unsaid.** Tightenings: C4 (old forms), K (standard `.sh` wrappers), refused ambiguous servers, refused unbound Copilot servers. Openings, each named in its commit: J2 (bound Copilot MCP tools pass, as Claude's do); O2 (`sources reader` runs a bound command from another plugin's folder, as approved); `@file` inputs (read as data by the core, never a shell).
- **Denies:** `reader_deny` and `forbidden_tools` under every name in both clients; `mcp:` deny items expand to every rendered name.
- **Failure modes:** no Python → every call refused; a broken binding → shell and write calls refused; a server the guard doesn't know → refused in Copilot, prompted in Claude; a plugin reader not found → "no reader in this session", never a clone search; Copilot's fail-open hook timeout (a named gap); a missing guard → the marker and canary.
- Copilot has no settings layer, so the guard is its only deny: hence the parity matrix in J2.

## 7. Platforms and Copilot-only setup
- **Linux:** `python3`. **Windows:** Claude through Git Bash (its hooks run `command` in bash); Copilot through pwsh 7 (L11) and `py -3`; after step K, Git Bash only for wikis' local `.sh` types and `.sh` reader entries.
- **Setup, Copilot only:** install git, Python 3.11+ (with `py` on Windows), pwsh 7 and Copilot CLI; `copilot plugin marketplace add draitchbar/wiki-tools`; create the wiki from the settings template; `copilot` in its folder, trust with "remember"; `/wiki:init`; per source, the reader (an MCP connector or server for Jira and Teams; `copilot plugin install <reader>@<marketplace>` or a directory marketplace, plus its sign-in in a terminal, for OneNote, Proton and Google); `/wiki:add-source`, `/wiki:bind-reader <key>`; install the drafted file with the line bind-reader prints; the tests run; commit.

## 8. Delivery
| Phase | Pull requests | Live checks |
|---|---|---|
| Clean-up | C1, C2, C3 (in this order), C4 on or after 2026-12-10 | Claude and Copilot smoke on Windows after C4 (raw, local-folder) |
| Spike | results and plan revision only | S1 to S8 |
| J jira | J1, J2, J3 | done run, L4, L8 |
| T ms-teams | one | done run |
| O onenote | O1, O2 | P0 + Copilot layout + L9 (in O1); approved L1 to L4; done run |
| P proton-files | one | done run |
| K codebase | K1 port, K2 guard and contract | L7, done run |
| D, G | one each, after the `gws` reader | done runs |

Every pull request ships alone with green `bash tests/run-tests.sh` (and `--e2e` where a launcher, `hooks.json` or the call form changes); none changes a format a later one needs (the format is fixed in J1).

## 9. Size, removals, ADRs
| | Removed | Added |
|---|---|---|
| C2 | ~150 (repeated `main`s, `Die`, home, cache) | ~80 |
| C3 | ~40 (old-form fallbacks) | ~40 (`@file` input) |
| C4 | ~590 bash, ~80 guard, `py_version.py`; tests ~700 | ADR text |
| J | | ~120 `contract`/`sourcelib`, ~80 `sources`, ~70 guard, ~40 skills; tests ~450 |
| O | ~40 moved out of the guard | ~110 `plugin_layout`, ~110 `sources`, ~40 guard; tests ~400 |
| P, T, D, G | | contract text; tests ~50 each |
| K | ~790 bash | ~550 Python |
| **Net plugin code** | **~1,700** | **~1,240**: about 450 fewer lines than today |

**ADRs:** size limits (C1); 4 rewritten, 19 amended, 3 amended, 9 extended, new "Two clients, one plugin" (C4); 11 and 17 amended (J: alternatives, `mcp:` rendering, Copilot names; and the bind order if rule change 1 is accepted); 2, 3, 4, 11 as the approved plugin plan (O); 5 and 10 amended (K). `AGENTS.md`: the Python list gains `plugin_layout.py` (accepted already), later `git.py` and `gh.py`, and loses `py_version.py`.

**Rule changes pending the owner** (each with the alternative that keeps the rule):
1. **One bind order for both clients: draft, install, then test.** Alternative: two orders in the skill.
2. **Only bindings make an MCP server known to the guard in Copilot.** Alternative: also read the wiki's `.mcp.json` and `.github/mcp.json` server keys (about 30 guard lines).
3. **Reader plugins ship a Python entry, not a PowerShell-callable one** (changes the Copilot plan's section 6 table and the owner's answer 2). Alternative: a `.ps1` entry kind (about 30 lines).

## 10. Risks and open checks
1. **S1, Copilot's name form,** decides whether `mcp:` is neutral; it is in the spike because J1 fixes the format.
2. **Teams in Copilot** rests on Work IQ (a preview) covering the contract's operations; S8 checks it. Operations it lacks stay Claude-only until a Graph reader exists.
3. **Outside readers** (`onenote` and `proton` Python entries; `gws`) gate steps O, P, D, G; named prerequisites with their own items.
4. **Copilot's plugin install layout** is documented two ways; O1's pre-check settles it (one row in `plugin_layout.py`).
5. **A form fixed early** could prove wrong at a later source; mitigation: the approved plugin validation is taken as it is, and J1 adds only `.py` entries and `probe:`.
6. **The C4 date** moves if `hooks.json` changes first; a cloud environment not rebuilt in a week fails closed until rebuilt.
7. **`@file` arguments** are read at hook time and again at run time (a race the guard can't close; a guardrail, ADR 3).
8. **Two machines or two clients on different plugin copies:** a pre-J1 copy reads the new forms as a broken binding (fail closed); update both before rebinding (cloud copies update themselves, ADR 19).
9. **Open live checks, by step:** spike S1 to S8; J: L4, L8; O: P0, Copilot layout, L9; K: L7; P: `proton-drive` on Windows.

## Rejected alternatives
- **Mechanism first** (design A, 7.30): the whole reader mechanism in two pull requests before any source. Same end state, but the first usable source comes two pull requests later and the plugin half is built before a plugin source proves it. Taken from it: `probe:` as contract data; one plugin binding serving both clients' layouts; spike checks S3 and S7.
- **Readers as declarations** (design C, 7.40): named reader files in the core, instances bound by name, tool names derived per client, closed servers. Strong where connectors rename tools, but it adds a new data kind, couples this repo to other readers' commands, rewrites ADRs 10, 11 and 17, replaces the approved plugin design, and rests on an unverified premise (same short tool names per server across clients, S3). Taken from it: the generated parity matrix; reader notes printed inline by `sources show`; codebase before the outside-gated sources. Closing a bound server to undeclared tools stays with the roadmap item "Connector tools opt-in", not here.
- **Grow the format per source** (design B as first briefed): each new form would read as a broken binding on an older plugin copy and lock the other client out, three times; so B fixes the format once.

## Evidence
- Repo (000e21d): `sourcelib.py:707` (one item per operation), `hookjson.py:129-137` (dashed names unknown), `guard.py` (2580 lines; `add_tool_names`; `CORE_SCRIPTS`), `hooks.json` last changed b5bb0ab 2026-11-30, `docs/adr.md:256` (ADR 19's week), `docs/plans/installed-plugin-readers.md`, `docs/plans/copilot-wiki-support.md` sections 3, 6, 9, 11, 12.
- Web: Copilot CLI MCP servers, https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers; Copilot connectors, https://docs.github.com/en/copilot/concepts/customizations/copilot-connectors and https://docs.github.com/en/copilot/reference/supported-connectors; Copilot CLI plugin reference, https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference; Atlassian MCP server, https://github.com/atlassian/atlassian-mcp-server; Work IQ, https://learn.microsoft.com/microsoft-365-copilot/extensibility/workiq-overview.
