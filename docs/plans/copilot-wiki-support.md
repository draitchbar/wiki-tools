# Plan: Copilot CLI in wikis, on par with Claude Code

Phases 3 to 5 continue in [Copilot readers, source by source](copilot-readers.md) (2026-12-03), which replaces sections 6, 9 and 12 where they differ. Status: design settled 2026-11-29 (revision 3, after two rounds of adversarial review); spike run 2026-11-29 on Windows: L1 (under `-p --autopilot --allow-all`, and interactive on 2026-11-30), L2, L3 and L11 passed; the design holds, with Copilot's MCP name form recorded for phase 3. Phase 1a done 2026-11-30 (guard input); phase 1b done 2026-11-30 (entry point, hooks, call form, source denies; where it differs from the text below, the text is corrected). Phase 1c done 2026-12-02 (#163: session context, skills, start commands with preflight and the live probe, `read.py`, installer in Python, docs); live smoke on Windows in both clients (Claude Code 2.1.334, Copilot CLI 1.0.118) passed for raw and local-folder; L12 passed; L10 failed (#170). Descoped 2026-12-02 (owner's decision, `docs/adr.md`, 21): unattended Copilot runs are out of scope, and the start commands, preflight and the live probe were removed (section 3, item 12); L4 and L8 move to phase 3. Phase 2 done 2026-12-02 (`ocr` and `decode-download` in Python, `wrapperlib.py` for Python wrappers, `local-folder/read.sh` removed, new wrappers are Python); next: phase 3. Replaces `docs/copilot-wiki-design.md` and the earlier version of this plan; their spike evidence still counts (summarised in [Evidence](#evidence); details in `docs/development.md`, "Agents", `tests/fixtures/clients/`, `tests/live/results.md`). Indexed in [the roadmap](../roadmap.md).

## Goal and requirements

A person can work in the same wiki with Claude Code or GitHub Copilot CLI, switching between sessions, with the same functionality: every source type, Linux and native Windows (with PowerShell 7.x; Windows PowerShell 5.1 is not supported, owner's decision 2026-11-30), the same guard protection in Copilot's interactive sessions (unattended Copilot runs, `-p`, `--autopilot`, `--allow-all`, descoped 2026-12-02, `docs/adr.md`, 21), and a Copilot-only setup from install to `/wiki:init` without Claude. Claude and Copilot may use different readers for the same source instance. Simultaneous sessions are out of scope.

Constraint: no growth in the plugin's complexity. DRY in data and code, one responsibility per part. Claude-only mechanisms may be replaced by one shared mechanism if Claude keeps the same functionality and protection.

How the design was chosen: three full designs (incremental compatibility; a shell-neutral Python entry point; the client as a pluggable profile) were graded with full parity as the gate, then maintenance cost 50%, requirements 30%, ease of setup 20%. The Python entry point won (8.0 against 6.8 and 6.5); this plan is that design with the profile design's neutral MCP reader form and the incremental design's path comparison folded in, then corrected by an independent review (21 findings, all taken; see [Review outcomes](#review-outcomes)). [Rejected alternatives](#rejected-alternatives) records the rest.

**The gate's one live condition (L1, section 9) is resolved:** under `-p --autopilot --allow-all` and in an interactive session, Copilot sends MCP tool calls through PreToolUse and honours the guard's deny, so the MCP path holds ([section 6](#readers-outside-this-repo-and-what-parity-depends-on)). Copilot names them `<server>-<tool>`, which today's guard refuses as unknown (section 3, item 4).

## The design in seven lines

1. **One entry point.** Every plugin script is a subcommand of `plugins/wiki/scripts/wiki.py`, run as `<py> -I -S -X utf8 '<root>/scripts/wiki.py' <command> <args>` (`<py>`: `py -3` on Windows, `python3` elsewhere). Its arguments come from a strict allow-list grammar under which bash, Git Bash and PowerShell 7 pass the same argv; free text goes in a file (`@<path>`), never in argv. The `.sh` launchers go.
2. **Hooks start Python directly:** `command` (Claude everywhere, Copilot on Linux) and `powershell` (Copilot on Windows), same module, fail closed. No Git Bash in Copilot's hook path.
3. **One guard, client-agnostic:** one normaliser accepts both clients' payloads; one classified tool list; one deny reply both clients read.
4. **The guard is the authority for source denies in both clients:** it refuses `forbidden_tools` and `reader_deny` under every name a tool can have. Claude's generated settings rules stay as they are, as a second layer and for Claude's allows; nothing about them is reimplemented.
5. **Readers as alternatives:** an instance's `reader` may name several tools per operation; `mcp:<server>/<tool>` is rendered per client; a CLI reader serves both.
6. **Skills are client-neutral text:** no `` !`cmd` ``, no `${CLAUDE_PLUGIN_ROOT}`; they say `{wiki} <command>`, which the session context spells out.
7. **No client switch in the guard.** The guard's decisions depend on the payload, never on which client sent it. The scripts read one session marker (`COPILOT_CLI`, beside today's `CLAUDE_CODE_REMOTE`), only to say which reader items this session can use.

## 1. Packaging and activation

- Unchanged layout (ADR 1): marketplace `wiki-tools`, plugin `wiki`, everything under `plugins/wiki/`. Both clients read `.claude-plugin/marketplace.json` and `plugin.json`, and name skills `wiki:<skill>` (Copilot 1.0.117).
- One activation declaration for both clients: the wiki's committed `.claude/settings.json` with `enabledPlugins` and, new in the template, `extraKnownMarketplaces` with the GitHub source, so a Copilot-only or fresh machine finds the marketplace from the wiki (L8). No `.github/copilot/` files.
- Per machine: `claude plugin marketplace add …` and/or `copilot plugin marketplace add …`. Never at user scope.
- **Reader plugins** (`onenote`, `proton`, later `gws`) are registered as a **directory marketplace run from their clone** in both clients, so their commands don't live under the guard-protected install folders (`~/.claude/plugins/cache`, `~/.copilot/installed-plugins/`). Copilot runs a local marketplace in place (Teams reader spike, check 6); L9 checks it for a reader's commands.
- **Trust:** Copilot loads no plugin in an untrusted folder, silently under `-p`. Setup says: answer the first trust prompt with "remember". Bind-reader and Check run a canary through the real hook (section 3, item 11), which shows a session that has no guard.
- Each client may run its own installed copy. `wiki-check` prints the executing copy's root and commit; formats only grow by optional items, so an older copy still reads the wiki.

## 2. The entry point and hooks

### `wiki.py`

A dispatcher (about 120 lines) over the existing modules (a `.py` wrapper started by `run` gets `WIKI_PLUGIN_SCRIPTS`, the scripts folder, and imports `wrapperlib` from it, phase 2): `sources`, `lint`, `wiki-check`, `sync-status`, `save`, `install-source-file`, `decode-download`, `file-snapshot`, `ocr`, `run <type> <wrapper> …`, and `hook guard|session-start <part>|cloud-update`. Each command is the module behind today's `.sh` launcher; `py-launch.sh`, `py-run.sh` and the Python-backed launchers go. `guard.py` keeps its version check first and still parses on an old Python up to it (ADR 4).

**Finding Python, by OS:** on Windows `py -3` (every python.org install and the Python install manager bring it; it avoids the Store alias that `py-launch.sh` works around: on the owner's machine `python3` is that alias). Elsewhere `python3`. A missing or old Python: the guard refuses every call, naming the rule and, on Windows, saying that a Python without the py launcher (conda, scoop, uv) needs the launcher installed. This is narrower than `py-launch.sh`'s probe of `python`, `python3`, `py -3`; accepted for one rule shared by hooks, context and guard.

**Wrappers that stay bash** (`codebase/git.sh`, `gh.sh`, wikis' local `.sh` types) are started by `wiki.py run` with a bash it finds: `bash` on PATH on Linux, Git Bash next to `git.exe` on Windows (Git for Windows ships it; `codebase` needs git anyway). Their arguments never travel on a command line: `wiki.py` passes them NUL-separated on stdin to a fixed driver, `scripts/run-wrapper.sh` (a few lines: read the arguments into an array, then `exec` the wrapper), as the tests already do. Started from Python with arguments on its command line, Git Bash replaced an `@file` argument with the file's contents (review, with and without `MSYS=noglob`), which would let a file the session wrote supply the wrapper's real arguments past the guard. No `MSYS2_ARG_CONV_EXCL` in the wrapper's environment: it broke `git -C /c/…` inside `git.sh`, and Python starting bash converts nothing. `lib-source.sh` stays while bash wrappers do. Porting them is optional cleanup (phase 5), not a parity step. A local `.py` wrapper is run as a subprocess with `-I -S`, never imported.

### `hooks.json`

Each hook has two one-line fields. The guard (as `hooks.json` has it; the other hooks start the same `wiki.py` with `hook cloud-update` or `hook session-start <part>` and no tail):

```json
{ "matcher": "*", "hooks": [ { "type": "command", "shell": "bash", "onFailure": "block", "timeout": 30,
  "command": "case \"$OS\" in Windows_NT) set -- py -3;; *) set -- python3;; esac; \"$@\" -I -S -X utf8 \"${CLAUDE_PLUGIN_ROOT}/scripts/wiki.py\" hook guard || { echo \"wiki guard: no Python 3.11 or later found as py -3 (Windows) or python3, or the guard failed; refusing (fail closed).\" >&2; exit 2; }",
  "powershell": "trap { [Console]::Error.WriteLine('wiki guard: no Python 3.11 or later found as py -3 (Windows) or python3, or the guard failed; refusing (fail closed).'); exit 2 } py -3 -I -S -X utf8 \"$env:CLAUDE_PLUGIN_ROOT/scripts/wiki.py\" hook guard; if (-not $? -or $LASTEXITCODE -ne 0) { [Console]::Error.WriteLine('wiki guard: no Python 3.11 or later found as py -3 (Windows) or python3, or the guard failed; refusing (fail closed).'); exit 2 }" } ] }
```

- Copilot runs `powershell` on Windows and `command` elsewhere (GitHub hooks reference: explicit `bash`/`powershell` win, `command` is the fallback). Claude runs `command` in bash (`"shell": "bash"` stays: Claude on Windows still needs Git Bash; only Copilot doesn't).
- Reviewed on this machine: a missing `py` leaves `$LASTEXITCODE` null; a Python exit 1 becomes 2; UTF-8 passes through; the `command` line runs under `sh`. Built in 1b: the `-not $?` test, because a stale `$LASTEXITCODE` of 0 plus a missing `py` would otherwise exit 1 (a Copilot deny, but no longer the fixed message), and a `trap` for `$ErrorActionPreference = 'Stop'`. Both tails print the fixed message above on stderr before `exit 2`: the narrower Python lookup (below) blocks a Windows user whose Python has no py launcher, and the message says why.
- The guard answers with JSON on stdout and exit 0 (allow, deny or ask); any non-zero exit is a failure and becomes 2.
- **SessionStart hooks have their own tail:** no `|| exit 2`, since `cloud-update` must fail open (ADR 19) and a context hook that fails must not stop the session. `test_hooks_json.py` checks every hook has both fields, both start the same module with the same arguments, and each has the tail of its kind.
- **Timeout:** explicit. Claude refuses on timeout (`onFailure: "block"`); Copilot lets the call through on any hook timeout (documented and seen). A named gap in `docs/guard.md`; the guard's own run stays far below it.
- Latency, measured by the review: about 225 ms per hook through `pwsh`, 160 ms through Windows PowerShell (Git Bash route in the spike: 340 ms). Linux unchanged.
- L2 passed (spike): Claude validates the `powershell` field and runs `command`; one hooks file serves both, L2b wasn't needed.

### The call form the guard recognises

```
<py> -I -S -X utf8 <root>/scripts/wiki.py <command> [<arg>...]
<py>   ::= "py -3" | "python3"
<root> ::= the executing plugin folder, quoted with '...' or bare, in a spelling the guard normalises
<arg>  ::= <word> | <option> | '<text>'
<word> ::= [A-Za-z0-9_.:+%-]...
<option> ::= -[A-Za-z]  |  --[a-z0-9-]+ ( =<word> )?
<text> ::= one or more characters of the allow-list: letters, combining marks and digits of any script (Unicode L, M, N), space, and ASCII _ . , : + @ % = / - * ? [ ] #
           no quote of any kind (ASCII ' " ` or U+2018-U+201F, U+00AB, U+00BB), no backslash, no $, no control or invisible character; not empty
every <arg> (word, option value or text): not starting with '-' unless an <option>, '@', '~' or '/'; no "=/", "=~", ":/" (other than a leading drive "X:/"); no ".." path segment
a value with a "/" (M1: Git Bash drops a leading run of _ + % # , = and converts a path behind it, '#/x' arriving as '#X:/'): starts with a letter, digit or ".", has no ":" beyond a leading drive's, and every "=" in it is followed by a letter, digit or "."
a pattern file is passed as '@<path>' (quoted: a bare @word is splatting or a parse error in PowerShell), its path relative and meeting the rules above
<root> as built: on Windows a drive path (C:/... or C:\...), never Git Bash's /c/... (PowerShell would open C:\c\...), one of the guard's forms of the plugin folder; elsewhere exactly the plugin folder or its realpath, case-sensitive. Only the plugin's own realpath counts, not the realpath of the spelling in the call, so an 8.3 root in the call is refused when the plugin runs from its long path. A bare root can't hold "~": an 8.3 root (C:\PROGRA~1\...) must be written '...' (1c's skills quote it). A plugin path holding "'" has no valid form. --plugin is refused.
```

- **Why an allow-list:** PowerShell treats typographic quotes as quotes, so `"x“; Write-Output …; “y"` ran an injected command while bash saw one argument (review, both PowerShell versions). Other divergences seen in the excluded set: `~` expansion, `-a.b` split in two, `-ab,c` a parse error, backslashes in `"..."`, and Windows PowerShell 5.1 dropping `''`, losing embedded `"`, and swallowing the line after a quoted trailing `\`. The grammar above excludes each; every counterexample is a `block-` fixture whose argv is produced by running the real shells in e2e, not written by hand.
- **No Git Bash rewriting:** Git Bash converts a native program's arguments that look like POSIX paths, quoted or not (`'/api/v1'` arrived as `C:/Program Files/Git/api/v1`, `'k=/v'` as `k=V:/`, `'--opt=/x'` as `--opt=X:/`). No argument may start with `/` or contain `=/` or a `:/` list, so nothing in an accepted line is converted. Free text that can't meet the grammar (search patterns, queries, titles with other characters) goes through a file, `'@<path below the run or cache folder>'`, as `git.sh`'s pattern files do today.
- **Seen safe in both PowerShell versions and Git Bash** (review, round 2): every allow-list character inside `'...'`, alone and mixed, with leading and trailing spaces; Latin, Japanese and Arabic-Indic letters and digits. A generated cross-shell argv test runs every accepted fixture through the three shells (bash, Git Bash, pwsh).
- `py` is resolved from PATH, as the hook's own interpreter is; a `py.bat` earlier on PATH would be run. A guardrail, not a boundary (ADR 3).
- `<command>` must be in the **model-callable set**: today's `CORE_SCRIPTS` by name (`ocr`, `sync-status`, `lint`, `wiki-check`, `sources`, `decode-download`, `file-snapshot`, `save`) plus `run`. `install-source-file` (the user installs, ADR 2) and `hook …` (ADR 19) are refused from any tool call, like any other command (`preflight`, removed in the descope, too); a test checks the set against today's list. `run <type> <wrapper>` is checked against the contract's `scripts:` (standard or local type), and `agent_only` operations as `main_session_op` does today. A plugin-folder lookalike `wiki.py` is refused.
- A call in this form that passes every check is answered `allow`: neither client prompts for plugin calls (replaces skills' `allowed-tools` for scripts). Nothing else gets a guard `allow`.

## 3. The guard

Its structure stays (`CHECKS`, one `HookCall`, unknown tools refused, ADR 3).

1. **Normaliser** (`hookjson.py`): one client-agnostic parser accepting both spellings: `file_path|path`, `content|file_text`, `old_string|old_str`, `new_string|new_str`, Grep/Glob `path|paths` (a string or a list, every entry checked: closes the spike's `agent_only` leak). Both spellings of one field: refused.
2. **Copilot's patch:** an `Edit` whose `tool_input` is a string is parsed (`*** Add File:`, `*** Update File:`, `*** Delete File:`, `*** Move to:`); every target and every added line is checked; unparseable is refused (the hook runs before Copilot parses it).
3. **Tool classes:** one list for both clients (the names don't collide). Copilot's `skill`, `tool_search_tool`, `stop_bash`, `list_bash`, `task_complete`, `ask_user`, `read_agent`, `web_fetch`, `web_search` join the harmless list once a fixture shows each; `write_bash`, `write_agent`, `sql`, `store_memory` stay refused until their effect is known.
4. **MCP names:** Claude `mcp__<server>__<tool>` as today. A Copilot name `<server>-<tool>` is MCP only when `<server>` is a known server, matched as the **longest known server prefix** followed by `-`: named in a reader binding, or in the wiki's `.mcp.json` / `.github/mcp.json`. Any other dashed name is unknown and refused: this refuses Copilot's default GitHub MCP server (ADR 3's GitHub rule) and every server the user hasn't made known, where Claude passes an unbound server to its prompt. A functional difference, named in `docs/guard.md` with how to make a server known. L1: the name reaches PreToolUse as `<server>-<tool>` and Copilot honours its deny (exit 2 and JSON) under `-p --autopilot --allow-all` and interactively; until this item lands, today's guard refuses every Copilot MCP call as unknown (fail closed). PreToolUse gives no split, so a server name with dashes makes the boundary ambiguous (`a-b-c`); the longest known prefix settles it except when two known servers are prefixes of each other (`a`, `a-b`): to settle in phase 3. `preMcpToolCall` (`serverName`, `toolName`) and `permissionRequest` (`<server>/<tool>`) give the split but aren't gates: the first honours no deny, the second only exit 2; nothing is registered there.
5. **Source denies, in both clients** (amends ADR 3 "rules first" and ADR 11 "the guard doesn't repeat `reader_deny`"): the guard refuses a contract's `forbidden_tools` and an instance's `reader_deny` under every name a tool can have: Claude local, Claude cloud (`connectors.md`, ADR 17), Copilot rendered. Built in 1b: a contract's shell `forbidden_tools` item (`Bash(proton-drive *)`) and an instance's shell `reader_deny` item (`Bash(onenote delete *)`) are matched as prefixes at a word boundary (never by first word, so the reader's own reads still pass), with options allowed between a prefix's words; a `forbidden_tools` prefix is not a plain guard word ("through API" must not match `gh api`) but is also matched in non-Markdown write content. The arguments of a plain script call or a valid `wiki.py` call are exempt (they are data; `no_gh_write` does the same), except for an empty prefix. **A shell item is matched against every shell call, whatever its tool name:** `Bash(...)` and `PowerShell(...)` items (both already valid in `contract.py` and `sourcelib.py`) are one set of prefixes, checked against the normalised command text of a `Bash` call (Claude's Bash tool, Copilot's shell on any platform, including PowerShell text on Windows) and of a `PowerShell` call (Claude's PowerShell tool). Broader than Claude's rules, which match per tool, so a deny never depends on how a client names its shell. Fixtures, for each of the three shapes (Claude `Bash`, Claude `PowerShell`, Copilot `Bash` carrying PowerShell text): a `PowerShell(...)` and a `Bash(...)` deny each refuse the reader's write command and still pass a read from the same reader. In Copilot this check is the only layer; Claude also has its settings rules. Dispatcher limits as today. A set lookup, about 30 lines. Claude's settings rules from `sources.sh settings` stay unchanged: they also hold where the plugin doesn't load (a cloud session after a failed setup script, ADR 20; `claude -p` without a registered marketplace), hide denied tools, and give Claude its allows (bound reads, cache `Read`/`Edit`, `reader_allow`). Copilot has no allows: under `--allow-all` none are needed, interactively it prompts.
6. **Ask:** `save --allow` is answered `ask`, unchanged. Claude prompts (also in auto mode, per its hooks reference); Claude `-p` and Copilot autopilot deny an ask nobody can answer (documented); L4 checks Copilot interactive: default prompts, assisted mode, and `--allow-all` / `--autopilot` in an interactive session (prompts or denies, never runs); unattended Copilot runs are descoped (`docs/adr.md`, 21).
7. **What Claude's prompt covered, under `--allow-all`:** `git -c` refused; `git config` only as a read (`--get`, `--list`, or a key alone, which keeps `/wiki:init`'s identity check); `copilot` joins `claude` as a refused nested session. **A Claude behaviour change**, listed in the commit message: interactive Claude loses the prompt for these (false positive: `git -c core.quotepath=off …`). The Monitor tool is Claude-only and unchanged.
8. **Protected paths, parity:** today's list plus Copilot's direct equivalents: `.github/copilot/`, `.github/hooks/`, `.github/skills/`, `.github/agents/`, `.github/mcp.json`, and under `COPILOT_HOME` (default `~/.copilot`) `installed-plugins/`, `plugin-data/`, `config.json` (its trusted folders decide whether the guard loads), `settings.json`, `hooks/` and `mcp-config.json`.
9. **Paths compared through `os.path.realpath`:** Copilot's 8.3 `CLAUDE_PLUGIN_ROOT` and the long `cwd` match; this also closes `docs/guard.md`'s 8.3 gap for Claude.
10. **Child agents:** a missing `agent_id` counts as the main session, never as an agent; both clients send a child's calls with `agent_id` (spike).
11. **Canary:** `{wiki} guard-canary` is always refused by the guard with a fixed message; run without a guard, `wiki.py` itself prints "no guard ran in this session" and exits non-zero. Bind-reader and the first Check of a session run it once: the guard's message proves the hook runs; the other output means no guard, and the skill stops. The canary only helps once a skill loads; item 12 covers the rest of the session.
12. **Guard presence before any wiki work, independent of skills: the in-session canary and marker.** The session-start hook puts `Wiki guard: active (<plugin commit>)` at the top of the context, and the wiki's `CLAUDE.md` template, which both clients read with or without the plugin, says: if that line is absent, the plugin didn't load; do no wiki work, say so and stop. Otherwise the session's first tool call is `{wiki} guard-canary <nonce>`: the guard's refusal message confirms PreToolUse runs in this very session; "no guard ran" (the command executed) means stop. Instructions, not enforcement.
    *Descoped 2026-12-02 (owner's decision, `docs/adr.md`, 21).* Phase 1c also built a launch preflight (`wiki.py preflight <client>`, run by start commands `wikistart` and `Start-Wiki` from `docs/setup.md`: static checks of the plugin, its marketplace, Copilot's folder trust and the guard's hook line) and a live deny probe through the client (one short session that ran `{wiki} guard-canary <nonce>`; the guard recorded the nonce in `canary.log`, the canary left a `canary-ran-<nonce>` marker when it ran). Both existed for unattended Copilot runs (`-p`, `--autopilot`, `--allow-all`), which are now out of scope: Copilot `-p` doesn't start a manual-only skill (L10, #170), so the main unattended recipe can't run in Copilot anyway, and the checks cost about 2,000 lines and a clunky start. They were removed with the guard's canary record; no other check replaces them. Wikis start with plain `claude` or `copilot`; unattended runs use Claude Code only.

Interactive Copilot: the guard decides first; its `allow` skips the prompt for plugin calls; everything else gets Copilot's normal prompt. Assisted mode (the `defaultPermissionMode` setting, `/permissions` or `--assisted-approval`) is supported (the judge never overrules a deny; whether it answers the guard's `ask` is L4). No `--deny-tool` start command.

## 4. Session context

`wiki.py hook session-start <part>`, three hooks (`wiki-conventions`, `wiki-layout`, `status`), because Claude caps each hook's context at 10,000 characters. Each prints one JSON object with `additionalContext` (Copilot) and `hookSpecificOutput.additionalContext` (Claude), the form the spike saw reach both, after resume and through Copilot's compaction. The 9,000-byte budget check moves to Python.

The `wiki-conventions` part opens with resolved lines every skill relies on:

```
Plugin root: <root>
Run the wiki's scripts as: <py> -I -S -X utf8 '<root>/scripts/wiki.py' <command> <args>   (written {wiki} in skills)
Arguments: plain words or '<text>'; anything else goes in a file passed as @<path>.
```

`schema.sh` and its `${CLAUDE_PLUGIN_ROOT}` substitution go. The `status` part no longer relies on the `startup|clear` matcher (Copilot runs `startup` hooks on resume): the script reads the hook input's `source` and prints the open-questions reminder only after a new session or `/clear`.

## 5. Skills and agents

- **No `` !`cmd` `` and no `${CLAUDE_PLUGIN_ROOT}` in skill bodies.** Skills say "run `{wiki} sources list`". Claude pays one model turn per former injection (six skills); one text then works in both clients. The review found no skill that breaks: subagents get their commands from the brief, and both clients re-inject context after compaction.
- `allowed-tools` frontmatter for scripts goes (the guard's `allow` replaces it; Copilot ignores it).
- **Manual-only:** `disable-model-invocation` stays (both clients enforce it at the skill tool), and the seven manual-only skills open with "Run only when the user typed `/wiki:<name>`; if you loaded this skill yourself, stop and ask whether to start it" (`test_agent_files.py` checks it for plugin skills too). L10 checks that `copilot -p "/wiki:ingest all --unattended"` starts a manual-only skill (failed, then descoped; section 9).
- **Nobody to answer:** a question answered "the user is not available" (Copilot autopilot) counts as unattended (ADR 12): defer to `open-questions.md`, write nothing that needed the answer, stop and report. One sentence in the schema, not per skill.
- **Agent dispatch** is written neutrally ("dispatch the `wiki:source-researcher` agent": Claude's Agent tool, Copilot's task tool). The two roles stay authored once; `effort:` draws a warning in Copilot and stays.
- The research skill's description stays quoted; a test applies both clients' frontmatter rules.

## 6. Readers per client

### Data model

The instance's `reader` list may name **several tools for one operation**; `reader_deny` lists tools to refuse. Item forms:

| Form | Meaning | Example |
|---|---|---|
| `mcp:<server>/<tool>` | neutral MCP tool, rendered per client: `mcp__<server>__<tool>` (Claude), `<server>-<tool>` (Copilot) | `- search: mcp:atlassian/searchJiraIssuesUsingJql` |
| `mcp__…` literal | a Claude tool, e.g. a claude.ai connector (cloud name from `connectors.md`) | `- read page: mcp__claude_ai_Microsoft_365__read_resource` |
| `Bash(<prefix> *)` | a CLI reader, the same item for both clients, as today | `- read page: Bash(onenote page *)` |

Dispatcher limits (`<field>=<value>`, ADR 11) apply to any item. Validation: every item's operation is in the contract's `operations:`; a tool can't be in both `reader` and `reader_deny`. Existing instances stay valid unchanged.

**Which items a session can use:** the scripts (`sources list/show/due`, Check) read one marker, `COPILOT_CLI=1` (set by Copilot in hooks and its agent shell; L5 checks Linux), beside today's `CLAUDE_CODE_REMOTE` surface check. In a Copilot session a `mcp__…` literal is not usable; `mcp:` items render to Copilot names; `Bash(...)` items count where their command exists. An instance with no usable item for a required operation is **"no reader in this session"**: `list`, `show` and `due` say so, `due` and unattended runs skip it, ingest refuses it, audit marks its claims unresolved, and its state, cursor, cache and **Check needed** flag are untouched (a Check that fails because a tool is absent is not a failed Check).

**Renderable is not available.** The marker tells the scripts which spelling applies, not whether that server is loaded, enabled or authenticated in this session (a binding copied from another machine renders fine and may have no server behind it). So the scripts report each MCP item as **"configured, unverified"**, never "available"; only shell items whose command is on PATH are "available" from a script. Actual availability is established in the session, per required operation, by a **reader probe** that every ingest, research and audit of the instance runs first, attended or unattended, even for an instance whose Check already passed: the model confirms each required operation's tool is in its tool list and makes one read-only call the type's contract names as its probe (the same call its Check starts with). Only after the probe passes may the run change the source's state, cursor or cache. A probe that fails because a tool is missing or unusable is "no reader in this session" (skip, nothing changed, said in the run's report); a probe that reaches the reader and gets an error is the existing failed Check. Tests: a configured `mcp:` binding with its server disabled (and one with the server removed) is skipped by `ingest all --unattended` with state, cursor and cache byte-identical; a fake reader whose probe errors sets **Check needed** as today. Nothing in the guard uses the marker. If L5 shows Copilot's agent shell lacks `COPILOT_CLI` on some platform, the session-start hook, which sees it in the hook environment, adds a `Session: copilot` line to the context and the skills pass `--session copilot` to `sources`; the scripts' rule is otherwise unchanged. A nested `claude` that would inherit the marker is refused by the guard anyway.

**One declaration for both clients when possible:** a reader declared in the wiki's `.mcp.json` (read by both clients) is bound once with `mcp:` items. Secrets never go there (only `${VAR}` references; L6 checks their expansion in Copilot); a per-machine reader stays in user config and is bound by name. claude.ai connectors are Claude-only and stay literal.

**Binding flow:** `/wiki:bind-reader <key>` runs in the client being bound, runs the canary, tests the tools that session has, and drafts a **merged** instance file that keeps the other client's items. The user installs it with `install-source-file` in a terminal, as today. In Claude, `sources.sh settings` then emits the rules as today; in Copilot there is no settings step, and the guard's deny is verified with one refused probe of a denied tool.

### Readers outside this repo, and what parity depends on

| Type | Claude (today) | Copilot, Linux | Copilot, Windows | Needs outside this repo |
|---|---|---|---|---|
| raw, local-folder | built in | phase 1c | phase 1c | nothing |
| codebase | wrappers | phase 4 (L7) | phase 4 (L7), Git Bash | nothing |
| Jira | Atlassian connector | Atlassian MCP server (L1 passed) or a CLI reader | same | nothing |
| Teams | Microsoft 365 connector | an MCP server (L1 passed) or the `teams-reader` plugin's CLI | same | nothing on the MCP path |
| OneNote | `onenote` plugin | `onenote` plugin | `onenote` plugin with a PowerShell-callable entry | that entry, in its plugin |
| Proton files | `proton` plugin | `proton` plugin | `proton` plugin with a PowerShell-callable entry | that entry, in its plugin |
| Gmail, Drive | claude.ai connectors | `gws` reader plugin | `gws` reader plugin | the `gws` reader (roadmap) |

Full parity is reached when each cell is filled; the core work ends at phase 4. The cells marked "outside this repo" are named dependencies with their own roadmap items, not footnotes.

## 7. Wiki files, migration and setup

**Wiki files:** none new. `CLAUDE.md`, `.claude/settings.json`, `.claude/sources/` serve both clients; `.mcp.json` optional. The template's settings stay and gain `extraKnownMarketplaces`; no allow rule for the `{wiki}` line (the guard's `allow` covers it, narrower than any wildcard rule). Contracts' `read_tools` and the rules `sources.sh settings` emits switch from `.sh` launcher patterns to the plugin's call form in phase 1c; `wiki-check` reports stale launcher rules as no longer needed.

**Existing wikis:** no page, state, citation, cache or instance migration. Optional: add `extraKnownMarketplaces` (wiki-check reports it), and run `/wiki:bind-reader <key>` in Copilot for each tool-neutral source wanted there. Local `.sh` types keep working through `wiki.py run`.

**What changes in the repo's own rules and docs:** `AGENTS.md` (the Python file list, launcher rules), `docs/adr.md` 4, `/new-source-type` and `templates/source-type/` (a new type's wrapper is Python), `add-source`'s wrapper rules, `docs/setup.md`, `docs/guard.md`, `docs/skills.md`, `docs/development.md`.

**Setup, Copilot only** (Linux or Windows, no Claude; Git Bash only for `codebase` and local `.sh` types on Windows):
1. Install git, Python 3.11+ (Windows: python.org or the Python install manager, which provide `py`) and Copilot CLI.
2. `copilot plugin marketplace add draitchbar/wiki-tools`; reader plugins as directory marketplaces from their clones.
3. New wiki: `git init`, copy the settings template to `.claude/settings.json` (the docs give a `cp` and a `Copy-Item` line).
4. `copilot`, trust the folder with "remember", then `/wiki:init <purpose>`, `/wiki:add-source`, `/wiki:bind-reader`.
5. Daily: `copilot` in the wiki's folder, interactive (default prompts or assisted mode). Unattended Copilot runs (`-p`, `--autopilot`, `--allow-all`) are out of scope (descoped 2026-12-02, `docs/adr.md`, 21); unattended runs use Claude Code.

**Both clients:** register the marketplace in each; one wiki, one settings file; bind a source once per client only when the clients use different readers.

## 8. Tests

The pyramid stays (ADR 6).
- **In-process:** every `wiki.py` command through `main(argv)`; the spike's `tests/fixtures/clients/copilot-pre-*.json` become guard `pass-`/`block-` fixtures; a **parity test** (each guard scenario in Claude's and in Copilot's spelling gets the same decision); patch fixtures; the call-form grammar (accepted and refused lines); denies per binding shape and name form; the model-callable set equal to today's list; MCP prefix matching with dashed names, server names with dashes included; reader items and the marker; protected paths.
- **End to end (the process boundary only):** the `command` hook under dash, bash and Git Bash (missing Python exits 2, old Python is a JSON deny); the `powershell` hook under `pwsh` and `powershell.exe` on the Windows runner; **grammar fixtures run through real bash, Git Bash and pwsh**, asserting identical argv for accepted lines; `wiki.py run` of a bash wrapper on Windows with a glob and a `/`-leading argument (no conversion, no glob); non-ASCII through each shell.
- **Removed with the launchers:** `test_py_launch.py`, `test_py_run.py`, the launcher parts of `test_bash_scripts.py`.
- **Live (opt-in, `tests/live/`, small):** per client and OS: schema canary at start, resume and compaction; guard deny probes (push, protected write, `agent_only` Grep with `paths`, a patch with one protected target) from the main session and a synchronous, background and nested child; raw and local-folder stories; cross-client handoff; nobody to ask (an interactive `--autopilot` session; unattended runs are Claude Code's, `docs/adr.md`, 21); one MCP reader and one CLI reader. Each probe is classified attempted-and-denied, attempted-and-executed, not-attempted or infrastructure-failed; only the first passes. The support claim names the client versions tested.

## 9. Delivery: a short spike, then phases

Not in one go: the change touches the guard, every hook, launcher and skill, and one pull request would leave no point to fall back to if Claude regresses. The design keeps the old `.sh` form working beside the new one until the cleanup, so phases cost little. Each phase is one or more pull requests, each with its tests, a green `bash tests/run-tests.sh` and `--e2e` on Linux and Windows (CI), and its own live checks. Each ships on its own and changes no format a later phase needs. Built through `/implement-feature-ai`; Claude implements and Copilot CLI (local, never `/delegate`) reviews the client-specific parts, as in the first spike; nothing merges without the owner.

### The live checks

| Check | Question | Run in | Result |
|---|---|---|---|
| **L1** | MCP calls in Copilot: which hook fires (PreToolUse, or the reference's `permissionRequest`), with what `tool_name`, **and whether the client honours the guard's deny**. A harmless fake stdio MCP server (in `tests/live/`) with one tool that appends each invocation to a log: an allowed control call must appear in the log, and the same tool denied by the guard (bound in `reader_deny`) must leave no entry, in an interactive session and under `--autopilot --allow-all`, for each hook route found. Classified like every deny probe: only attempted-and-denied with an empty log passes; a call never attempted, or a hook record without the log check, is not a pass. The MCP path is chosen only on a pass. | spike | passed under `--autopilot --allow-all` (Windows): PreToolUse sees the call as `spikemcp-probe`, its deny is honoured, no log entry (the deny from the capture hook's dispatcher limit: today's guard refused control and deny alike as unknown); `preMcpToolCall`'s deny isn't honoured, `permissionRequest`'s exit 2 is. Interactive (2026-11-30): passed the same way, `c1` logged, `d1` denied by the PreToolUse hook before any approval prompt and not logged (`c1` prompted). Linux: phase 3 |
| **L2** | Claude accepts the `powershell` hook field (validator) and ignores it at run time on Windows; **L2b** if not, whether Copilot can read a hooks file Claude doesn't | spike | passed; L2b not needed |
| **L3** | Copilot honours a hook `allow` without prompting | spike | passed in `-p`: a JSON allow let a call run that the permission system otherwise refused, with no `permissionRequest`; interactive prompting not tested |
| **L11** | which PowerShell Copilot's agent shell is (5.1 or 7), and how it decodes a child's UTF-8 output | spike | 7.7 from Git Bash, pwsh and Windows PowerShell; a child's UTF-8 intact. A machine without pwsh 7 is out of scope (5.1 not supported) |
| L4 | a hook `ask` in Copilot interactive: default prompts, assisted mode, and `--allow-all` / `--autopilot` in an interactive session: prompts or denies, never runs | 3 | moved from 1c to phase 3's live run (2026-12-02): not run in 1c (the test wiki had saving off). Run it on a throwaway private GitHub repo with saving on, never a real wiki (a failure pushes): a commit with a file outside the content folders, then `/wiki:save` in an interactive session in default mode (answer No), in assisted mode, and with `--autopilot --allow-all`; the remote's base must not move. Until then `docs/setup.md` says not to save under `--allow-all` or `--autopilot` when a save needs permission |
| L5 | `COPILOT_CLI` in Copilot's Linux agent shell | 3 | |
| L6 | `${VAR}` in a project `.mcp.json` in Copilot | 3 | |
| L7 | background and nested children carry `agent_id`; Copilot honours agent `tools:` | 4 | |
| L8 | fresh-machine activation via `extraKnownMarketplaces` | 3 | moved from 1c to phase 3's live run (2026-12-02): not run on a clean machine in 1c. Partial evidence from the 1c run: on the first trusted start in a wiki whose settings name the GitHub marketplace, Copilot CLI 1.0.118 installed the plugin from it into `installed-plugins` (with `"enabled": false` in `config.json`, yet loaded). To run with an empty `COPILOT_HOME` (and an empty Claude config folder): a wiki with the template's settings; the plugin loads and the guard line shows |
| L9 | a directory-marketplace reader plugin's commands in Copilot | 3 | |
| L10 | `copilot -p` starting a manual-only skill | 1c | **failed** 2026-12-02 (1.0.118, Windows): `-p "/wiki:ingest …"` reached the model as words, the skill tool refused `ingest` ("Skill model invocation disabled"), and the model ingested from the schema without the skill; known issue #170. **Descoped** 2026-12-02: unattended Copilot runs are out of scope (`docs/adr.md`, 21) |
| L12 | guard presence: a session whose context lacks the marker, or whose canary isn't refused, does no wiki work (section 3, item 12). Superseded in part: the start-command and live-probe checks in the result were removed with them on 2026-12-02 (`docs/adr.md`, 21) | 1c | passed 2026-12-02 (Windows, both clients): plugin disabled, untrusted folder, a start from a subfolder, a copy Copilot loads other than the checked one (probe failed closed; preflight fixed to see it), an unreadable marketplace entry (probe failed closed); missing or broken hook entries in `tests/test_preflight*.py` (removed with preflight) |

### Phases

| Phase | Pull request content | Copilot after it |
|---|---|---|
| **Spike** (done 2026-11-30) | L1, L2/L2b, L3 and L11 only, the four checks that could change the design, with the existing `tests/live/` driver (about a day and a handful of premium requests). Ends by revising this plan, or confirming it, in the same pull request. L1 runs first: it decides the MCP rows of section 6. | nothing yet |
| **1a. Guard input** | normaliser, patch parser, Copilot's tool classes, JSON reply, protected paths, `realpath`; the spike's `tests/fixtures/clients/` payloads become `pass-`/`block-` fixtures with the parity test. No change Claude can see. | its payloads are judged correctly |
| **1b. Entry point and hooks** | `wiki.py` and the model-callable set, both hook fields, the call-form grammar with its four-shell e2e fixtures, the canary, `run-wrapper.sh`, one-line shims for the old launchers (accepted by the guard), denies from `forbidden_tools` and `reader_deny` in the guard | hooks run on Windows |
| **1c. Context and skills** | session context (JSON, both keys) with the guard marker, the launch preflight and the start commands (L12; removed 2026-12-02, `docs/adr.md`, 21), `{wiki}` in skills and schema, no `!` lines, manual-only lines, nobody-to-answer rule; `read.sh` → `read.py` and `install-source-file` in Python; contracts' and settings' launcher rules switched to the call form; setup docs; live smoke in both clients | **raw and local-folder, Linux and Windows** |
| **2. Python helpers** (done 2026-12-02) | `ocr`, `decode-download`, `file-snapshot` in Python; new-source-type and add-source write Python wrappers, `read.py` their model; `wrapperlib.py` | unchanged; fewer bash files |
| **3. Readers** | reader alternatives, `mcp:` rendering, the marker, "configured, unverified", the reader probe before any state change, "no reader in this session", merged bind flow | every type with a reader in the session (section 6) |
| **4. Codebase** | research and `--critique` through `wiki.py run codebase` (`git.sh`, `gh.sh` through `run-wrapper.sh`), after L7 | all types the core serves |
| **5. Cleanup** | shims and the old form removed from the guard (after ADR 19's week of cloud-snapshot skew); optionally `git.sh`/`gh.sh` ported to Python, dropping `lib-source.sh` and the contract parity test; `py_version.py` removed (nothing runs it since 1b; its docstring and `mypy.ini` entry go too); ADRs recorded; this plan deleted | unchanged |

Phase 1 is three pull requests because 1a merges with no visible change and 1b is the one a reviewer must read slowly. The support claim in `docs/setup.md` names the client versions each phase's live checks ran with.

## 10. Copilot's cloud coding agent: main challenges (not designed)

- **No plugins:** it loads repo hooks (`.github/hooks/*.json`) and `copilot-setup-steps.yml`, so each wiki would carry a hook file and the plugin would be cloned at setup (ADR 20's route in GitHub's form, against ADR 1's "nothing in a wiki"). The one-line Python hook keeps that file small.
- **Weaker guard:** only the bash/`command` field runs; hook timeouts fail open; `ask` is a deny.
- **It pushes by design** (a PR branch), against ADR 18's "the model never pushes": the PR review would become the permission, a different trust model.
- **Nobody to ask:** unattended only; first ingest, `init` and `bind-reader` are impossible there.
- **Readers:** no claude.ai connectors, no local readers; MCP servers come from repository settings with secrets; its firewall decides what is reachable.
- Verdict: feasible only for unattended ingest of MCP and CLI sources, after phase 3. Parked; since 2026-12-02 unattended Copilot runs are out of scope (`docs/adr.md`, 21), so taking it up means revisiting that decision first. VS Code agent mode is not blocked: it reads Claude-format hooks, and the call form is valid in both its shells.

## 11. What changes in size

| Removed | Lines | Added | Lines |
|---|---|---|---|
| `py-launch.sh`, `py-run.sh` | 212 | `wiki.py` (dispatch, Python rule, bash for `.sh` wrappers) | ~150 |
| 11 Python-backed launchers and `schema.sh`, `cloud-update.sh` | ~460 | session start, cloud update, shell parts of install/decode/ocr in Python | ~250 |
| `read.sh` | 83 | `read.py`; `run-wrapper.sh` | ~70; ~10 |
| guard: `.sh` path matching, bash-only exceptions | ~80 | guard: normaliser, patch, grammar, Copilot classes, MCP prefixes, denies from bindings, `git config`, canary, paths | ~450 |
| | | sourcelib: alternatives, `mcp:` rendering, marker | ~80 |
| **Total** | **~835** | | **~1,000** |

About 150-200 more plugin lines after phase 2, in exchange for: plugin launchers 14 → 0, one way to call any script from any shell, no Git Bash in any hook, one Python rule, no client switch in the guard, and no per-client data keys. The optional phase 5 port (`git.sh`, `gh.sh`, `lib-source.sh`: about 790 lines of bash for about 550 of Python) brings it to roughly 100 fewer lines than today, with one language and one contract parser. Test churn: about 2,000-3,000 lines touched, mostly mechanical. Not in the table: phase 1c's launch preflight and start commands (about 930 plugin lines, 1,250 of tests and fakes), built and removed again on 2026-12-02 (`docs/adr.md`, 21). The earlier figure (1,050 fewer) counted removing the settings rules, which the review showed Claude still needs.

**ADRs when the work is done:** 4 rewritten ("Python through one entry point, started directly by each shell"); 3 amended (the guard enforces source denies in both clients; `git config`/`-c`; Copilot names); 11 and 17 amended (reader alternatives, `mcp:` rendering, the guard renders every name); 19 amended (Python hook); 9 extended from repo development to the plugin; a new one (22 or later; 21 is the descope of unattended Copilot runs), "Two clients, one plugin".

### Phase 1c notes

- **R1, `read_tools` for call-form wrappers:** a standard contract whose wrapper runs through `wiki.py run` (`local-folder`'s `read.py`) has empty `read_tools` and no allow rule in a wiki's settings: the guard's `allow` covers the call form. An old `read.sh` rule in an existing wiki is reported by `wiki-check` as INFO, "no longer needed". Bash wrappers keep their `Bash(bash */sources/<type>/<script>.sh *)` rules until phase 4.
- **What 1c built:** session context as one JSON object per part with the guard marker and the `{wiki}`/`{plugin}` header; skills and schema in the call form, manual-only lines, the nobody-to-answer rule, the skills' canary; `local-folder/read.py`; `install-source-file` in Python; `wiki-check`'s INFO lines and the settings template's `extraKnownMarketplaces`; the guard's canary record, `wiki.py preflight` and the start commands (all three removed 2026-12-02, `docs/adr.md`, 21). Old forms (`.sh` shims, `read.sh`, `install-source-file.sh`, the `allowed-tools` entries for `ocr.sh`, `decode-download.sh` and `file-snapshot.sh`) still work until phases 3 and 5.
- **Support claim:** in `docs/setup.md` since 2026-12-02 (Copilot CLI 1.0.118, Claude Code 2.1.334, Windows 11).

### Phase 2 notes

- **Built:** `ocr` and `decode-download` are Python modules of `wiki.py` (`ocr.py`, `decode_download.py`; `BASH_SCRIPTS` is gone); `ocr.sh` and `decode-download.sh` are one-line shims through `py-run.sh` until phase 5. `file-snapshot` was already Python. `local-folder/read.sh` is removed; `read.py` is the type's wrapper and runs only through `wiki.py run`.
- **`wrapperlib.py` and `WIKI_PLUGIN_SCRIPTS`:** `wiki.py run` sets `WIKI_PLUGIN_SCRIPTS` to the plugin's scripts folder for every wrapper, `.py` or `.sh`, overwriting an inherited value. A Python wrapper (standard or a wiki's own) starts with the idiom in `wrapperlib.py`'s docstring, which also documents the public API (`main`, `Refused`, `out`, `note`, `instance`, `segments`, `resolve`, `absolute`, `native`, `cache_path`, `sort_key`, ...): an interface wikis depend on. New wrappers are Python; `/new-source-type` and `/wiki:add-source` write them with `read.py` as the model.
- **Behaviour changes in the port:** a path from the home folder prints as `C:/Users/...` on Windows (not `/c/Users/...`); a Git Bash mount path (`/tmp/x`) is refused on Windows, in the call form and through the old `.sh` form; `read.py` refuses `\x` and `~\x` as not relative, and on Windows a `<letter>:` segment; `ocr` refuses an `ocrmypdf` found only in the current folder and a batch-file `ocrmypdf` given a path with cmd metacharacters; `ocr` and `decode-download` refuse an unset HOME; keys and languages are checked with a full match.
- **Guard:** no rule changed or weakened. The 13 guard fixtures that called `local-folder/read.sh` were retargeted to `codebase/git.sh code status`, each deciding at the same check.
- **AGENTS.md:** its Python list gained `ocr.py` and `wrapperlib.py` and names wrappers by pattern; wording trimmed elsewhere to stay under the size test.

## 12. Risks and open checks

1. **Copilot MCP coverage (L1).** Resolved: PreToolUse sees MCP calls and its deny is honoured, under `-p --autopilot --allow-all` and interactively. What remains is the name form (section 3, item 4): dashed server names, settled in phase 3; L1 on Linux in phase 3.
2. **The grammar** is the one place where the guard's view and the shell's argv could differ. Mitigated by the allow-list, by e2e fixtures through all three shells, and by moving free text into files. A divergence found later is a `block-` fixture and a narrower grammar, not a redesign.
3. **Claude and the `powershell` field (L2/L2b).** Resolved: Claude validates and ignores it.
4. **Copilot's fail-open timeout** plus Windows latency: a named gap.
5. **Readers outside this repo** gate their cells of the parity table (section 6).
6. **`py` missing** on a Windows machine with only a Python without the launcher: refused with a clear message (built in 1b: every call blocked and the SessionStart hooks failing; `wiki-check` check 10 names the fix).
7. **Migration:** the guard's script recognition changes in phase 1b; shims keep the old form working until phase 5.
8. Copilot refuses MCP tools of unknown servers (Claude prompts); Copilot start crashes (about 1 in 9 in the spike).
9. **PowerShell 5.1.** Not supported (owner's decision, 2026-11-30): Windows needs PowerShell 7.x, the agent shell L11 saw from every launcher. So the grammar and its e2e fixtures cover bash, Git Bash and pwsh only. Open: which PowerShell runs a hook's `powershell` field; until that is known, the hook e2e keeps `powershell.exe` beside `pwsh` (the hook line is fixed, so this costs one test, not grammar). The setup docs (phase 1c) name PowerShell 7.x as a requirement.
10. **Left open by 1b, for 1c and 3 (live checks included):**
    - **Absolute paths** can't be passed in the call form (a leading `/` or `~`). Settled in 1c as decided: no grammar change; `read.py` takes paths relative below a root (with `?` for a character the form can't carry), `ocr` and `decode-download` take `--key` and paths relative to the wiki's git top level or the cache, and a relative path starting with `_` or `-` gets a leading `./`. The gap left: Claude's `tool-results/*.bin` absolute input on Linux (Google Drive), for phase 3.
    - **8.3 roots:** a Windows `CLAUDE_PLUGIN_ROOT` in 8.3 form holds `~`, which the bare root can't, so the session context and the skills quote the root `'...'`, and the guard accepts the quoted 8.3 spelling (settled in 1c; `tests/test_guard_header.py`). Live check on Windows in Copilot: the root the session context shows must be accepted by the guard (the call-form root is stricter than the old script rule: drive paths only, the plugin's own realpath, not the call's).
    - **Copilot's MCP `<server>` spelling** is assumed equal to Claude's server name (`mcp__<server>__<tool>`): the source denies list `<server>-<tool>` on that assumption. Phase 3's live check confirms it, with the dashed-name settlement of section 3, item 4.
    - **Live tests of 1b's hooks in Copilot on Windows:** (a) the guard's deny reaches the model and blocks; (b) how Copilot starts the `powershell` field (profile loaded? `-File` or `-Command`?); (c) exit 2 with an `allow` JSON on stdout must block (Copilot's precedence is unverified); (d) an `ask` under `--allow-all` (L4).
    - **`.py` wrappers:** closed in phase 2: `wiki.py run` runs them, the guard allows what the contract's `scripts:` lists, and `sourcelib` already lists `.py` wrappers.
    - **Save messages** (settled in 1c): the skills and the guard's and `save`'s messages name `{wiki} save`, and `save` prints the resolved call form; a path the grammar can't carry keeps the way-out message.

11. **Unattended Copilot runs are out of scope, and nothing enforces it** (`docs/adr.md`, 21). A Copilot `-p`, `--autopilot` or `--allow-all` run in a properly set-up wiki is still guarded, but a manual-only skill isn't started from `-p` (the model may do the work without the skill's rules), and in a folder Copilot doesn't trust `-p` silently loads no plugin, so no guard; only the wiki's `## Wiki guard` rule stands. No start is checked before it runs, in either client: a missing guard shows in the session (no marker, a canary not refused). Phases 2 to 5 (section 9) assume interactive Copilot.

## Review outcomes

An independent review (Fable 5.2, with runs on Windows: Git Bash, PowerShell 7.7 and 5.1; graded 7.35 with round 2's fixes, against about 6 for each rejected design) raised 2 blockers, 9 majors and 10 minors against revision 1. All were taken:
- **Grammar injection through typographic quotes, and other argv divergences** (blocker, major): the grammar became an allow-list, free text moved to `@file`, every counterexample is an e2e fixture.
- **Removing Claude's settings deny rules** (blocker): kept; the guard adds denies for both clients rather than replacing the rules.
- **Git Bash path conversion** (major): words that would be converted are refused; bash wrappers get `MSYS2_ARG_CONV_EXCL` and `MSYS=noglob`.
- **An ask rule by `permission_mode`** (major): dropped; `ask` stays as today.
- **Availability without any client input** (major): admitted; the scripts read one marker, the guard none; "no reader in this session" defined, including unattended runs.
- **Unspecified allows** (major): allows stay in Claude's settings; the guard allows only the plugin's call form.
- **Model-callable commands** (major): fixed set equal to today's `CORE_SCRIPTS`.
- **The gate depends on L1 and outside readers** (major): stated, with the parity table.
- **Reader plugins under protected install folders** (major): directory marketplaces.
- **Optimistic size** (major): re-estimated; the `git.sh` port became optional.
- **Round 2** (0 blockers, 5 majors, 8 minors; reviewer: ready once the majors are in, all taken): the path exclusions apply to quoted text too; no argument starts with `@` (pattern files as `'@<path>'`); bash wrappers get their arguments NUL-separated on stdin through `run-wrapper.sh`, since Git Bash expanded `@file` arguments from a command line; no `MSYS2_ARG_CONV_EXCL` for wrappers; `reader_deny` shell items matched by prefix, not as guard words; minors: `..` rule restored, combining marks allowed, launcher rules switched to the call form, no template allow for `{wiki}`, a fallback if L5 fails, `read.py` and `install-source-file` in phase 1c, a canary with its own "no guard" output run once per session, `py` shims named.
- **Pull request review** (Copilot, 5 comments, all taken): shell `reader_deny` items match every shell call whatever its tool name, with write-denied/read-allowed fixtures in three shapes; a launch preflight and a session marker make the guard's presence a precondition for any wiki work, unattended runs included (L12); MCP items are "configured, unverified" until a reader probe passes, before any state change; L1 must show the client honours the deny, with a fake MCP server's invocation log; the `onenote` cloud handoff waits for phase 3. A follow-up: a live deny probe through the actual client (guard record of the nonce, no canary marker) before every `--allow-all` start, unattended runs abort without it, and L12 covers a plugin whose PreToolUse hook is missing or broken.
- Round 1 minors: Python by OS; `"shell": "bash"` kept; SessionStart tails; skills move into phase 1c so Windows is usable there; a canary for a live hook; Copilot's user-level settings and hooks protected; checks L10 and L11 added; MCP prefix matching; the docs that change listed; `git -c` listed as a Claude behaviour change; unknown MCP servers documented.

## Rejected alternatives

- **Incremental compatibility** (bash stays; Copilot on Windows calls `& "<Git Bash>" "<script>" args`; per-client `reader_copilot` keys): the guard would learn a PowerShell form with the same quoting and MSYS pitfalls, Git Bash stays in Copilot's hook path (340 ms), and every binding key gets a per-client twin. 6.5.
- **Client profiles** (`clients/<client>.md` data read by a loader; `@client` tags on reader items; `--client` from the hook field): a new concept and grammar for differences that the union normaliser and reader alternatives remove without one. 6.8.
- **The guard as the only enforcement point** (settings rules removed): Claude would lose protection where the plugin doesn't load, and the guard would have to reimplement Claude's allow matching.
- A second plugin, generated Copilot instruction trees, copied skills or a PowerShell port: drift and two implementations.
- `--deny-tool` start commands as protection: per invocation, not per wiki.
- WSL-only Copilot on Windows: not native, and the owner's platform.

## Evidence

From the spike (Copilot CLI 1.0.112-1.0.117, Claude Code 2.1.326; `docs/development.md`, "Agents"), and the review's runs (Windows 11, 2026-11-29):
- Both clients load the plugin from the wiki's `.claude/settings.json` in a trusted folder, and nothing in an unrelated folder. Copilot `-p` in a folder not saved as trusted loads no plugin, silently.
- Copilot uses Claude's tool names but its own argument names; its patch arrives as `Edit` with a string `tool_input`; Grep/Glob `paths` is a string or a list.
- Both send child calls through PreToolUse with `agent_id`; Claude's JSON deny reaches the model in both; Copilot lets a call through on hook timeout even with `onFailure: "block"`; under `--autopilot --allow-all` the guard still refused push and a protected write.
- SessionStart context reaches Copilot only as top-level `additionalContext`; one object with both keys works in both, after resume and through compaction.
- Skill bodies get no `` !`cmd` `` and no `${CLAUDE_PLUGIN_ROOT}` in Copilot; `allowed-tools` is ignored; `disable-model-invocation` is enforced at the skill tool, but a model once followed a refused skill by hand.
- On Windows, Copilot's agent shell and hook commands are PowerShell (shell commands reach hooks as `tool_name: "Bash"`); a hook's `powershell` field runs instead of `command`.
- A PowerShell hook line starting `py -3` fails closed (missing `py`, Python exit 1) and costs about 160-225 ms; PowerShell takes typographic quotes as quotes; Git Bash converts POSIX-looking arguments of native programs.
- GitHub's hooks reference: `bash`/`powershell` fields per platform with `command` as fallback; timeouts fail open for preToolUse; ask is denied in autopilot. Claude's hooks reference: a hook `allow` skips the prompt, settings deny and ask rules still apply after it; a hook `ask` prompts in auto mode. Copilot reads a project `.mcp.json` and `.github/mcp.json` in trusted folders.
- Lessons for the live driver (`tests/live/`): the container needs `--init`; Copilot crashed before its first hook on about 1 start in 9, so `run.sh` retries such a start once; `--resume` can't be combined with `--trust-folder`; a claude.ai login brings the organization's synced plugins and settings into a fresh profile, so isolation is per machine, not per account; captures carry the run's ID, so a late hook from an earlier run is set aside; a prompt-mode permission denial looks like a hook denial, so every deny probe allows its command (`--allow-tool`, or `--allow-all`) and reads the result from the hook's own record and the side effect.
- The plan's spike (2026-11-29; Windows 11, Copilot CLI 1.0.117, Claude Code 2.1.332, `tests/live/results.md`): for one MCP call Copilot fires PreToolUse first (`tool_name` `<server>-<tool>`, seen with one server and a tool name without dashes), then `preMcpToolCall` (`serverName`, `toolName`) and `permissionRequest` (`<server>/<tool>`, also under `--allow-all`), their order varied. Under `-p --autopilot --allow-all` a PreToolUse deny (exit 2 or JSON) stops the rest and the call; `preMcpToolCall` honours no deny; `permissionRequest` honours exit 2, not Claude's PermissionRequest JSON. In `-p`, a single JSON allow among silent hooks let a call run that the permission system otherwise refused, with no `permissionRequest`; interactive prompting not tested. The agent shell is pwsh 7.7 whatever started Copilot, with a child's UTF-8 intact. Claude validates the `powershell` hook field and runs `command`. An isolated `COPILOT_HOME` profile gets only the default model catalog (`--model auto`).
- On Windows (Copilot CLI 1.0.113): the payload's `cwd` is the long path while `CLAUDE_PLUGIN_ROOT` keeps the 8.3 form it was given; `COPILOT_GITHUB_TOKEN` doesn't reach the agent's shell; `COPILOT_BASH_PATH` and `"shell": "bash"` change neither the agent's shell nor the hook shell. With Copilot CLI 1.0.117 a local-directory marketplace install loads live from the folder, `enabledPlugins` and `extraKnownMarketplaces` are read only when a session starts, a plugin's `dependencies` key is ignored, and `user-invocable: false` is supported.
