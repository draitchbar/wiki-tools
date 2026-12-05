# Architecture decisions: the wiki plugin

The decisions behind how wiki-tools is built, and why. Plans and parked work are in `docs/roadmap.md`; how to use the plugin is in README.md and the pages it links. Other files cite a decision as `docs/adr.md, N`; when a change earns a new decision rather than an amendment: `docs/development.md`, "Recording a decision".

| # | Decision | In one line |
|---|---|---|
| 1 | One plugin, enabled per wiki, runnable from any clone | Everything under `plugins/wiki/`, enabled in each wiki, no fixed path. |
| 2 | Source-neutral skills and pluggable sources | Types and instances; the core names no source, server or tool. |
| 3 | The guard: a guardrail that fails closed | One hook checks every tool call, only for what settings rules can't express or a client doesn't read. |
| 4 | Python behind one entry point | Python 3.11+ standard library, started only through `wiki.py`; no shims or launchers, only a tombstone. |
| 5 | Codebase research | `/wiki:research` answers from code through capped Opus agents, with no code index. |
| 6 | Tests: a test pyramid, in parallel | Every case in-process, the process boundary end to end in a few chosen cases; xdist by module, test modes as separate CI jobs. |
| 7 | Changes through pull requests, checked on both platforms | Lint and tests on Linux and Windows before every merge. |
| 8 | Public from a fresh history, with a personal-data check | No personal data anywhere; checked before the push and in CI. |
| 9 | Two coding agents, one set of rules | Claude Code and Copilot CLI read the same files. |
| 10 | Tool-neutral source types | A type lists operations; each instance binds the reader on its machine. |
| 11 | Reader binding: a skill and a machine-readable binding | `/wiki:bind-reader` tests the reader and drafts `reader` and `reader_deny`. |
| 12 | Unattended ingest defers its questions to a file | Never asks, never guesses; questions go to `open-questions.md`. |
| 13 | Agent pull request flows | `/fix-issues-ai`, `/implement-feature-ai` and `/design-feature-ai` hand back pull requests, never merge. |
| 14 | The review writes a reviewer guide | The Claude review tells the approver where to look. |
| 15 | Dev tools in a locked venv, type-checked strictly | `uv sync --locked` into `.venv`; `mypy --strict` on the plugin's Python. |
| 16 | Functional style where it fits | Comprehensions for pure transforms, loops for the rest. |
| 17 | Connector names per surface come from a plugin table | Each connector rule is emitted under its local and its cloud name. |
| 18 | Saving to the wiki's remote through a core script | `wiki.py save` pushes to a pinned URL; the model never gets `git push`. |
| 19 | The plugin updates itself at the start of a cloud session | A `SessionStart` hook fast-forwards the cloud clone to `main`; the guard protects the clone. |
| 20 | A cloud session gets the plugin from its environment | The environment's setup script clones wiki-tools and `CLAUDE_CODE_PLUGIN_DIRS` loads it; nothing is vendored into a wiki. |
| 21 | Unattended Copilot runs are out of scope; no start command | Wikis start with plain `claude` or `copilot`; Copilot is supported interactively, unattended runs use Claude Code. |
| 22 | Size and complexity limits | ruff's per-function limits at their defaults and a 600-line cap per module; older code carries a `noqa` or a ceiling. |
| 23 | Two clients, one plugin | One entry point, hooks, context and skills serve Claude Code and Copilot CLI; the guard has no client switch. |

## 1. One plugin, enabled per wiki, runnable from any clone
**Decision.** wiki-tools is a local-directory marketplace with one plugin, `wiki`, enabled in each wiki's `.claude/settings.json`, never at user scope; everything the wikis need lives under `plugins/wiki/`, and nothing names a fixed clone path.

**Why.** The guards must apply only in wiki sessions, the clone must work wherever it lives on each machine, and Claude Code may run an installed copy of only the plugin folder.

**Consequences.**
- Skills and the schema name the plugin as `{plugin}` and its call as `{wiki}`, filled in from the session context (hooks use `${CLAUDE_PLUGIN_ROOT}`); scripts find their own folder; the wikis' settings use path-free wildcard rules for bash wrappers (`Bash(bash */sources/<type>/<script>.sh *)`), none for a call-form wrapper.
- The shared schema is loaded by SessionStart hooks (`wiki.py hook session-start`, one file per hook, each under the 10,000-character cap on hook context), not imported by a wiki's CLAUDE.md.
- The repo itself is edited in sessions where the plugin is off, so the guards don't get in the way.

## 2. Source-neutral skills and pluggable sources
**Decision.** The core (skills, schema, scripts, the guard, templates) knows nothing about any particular source or reader. A source is a **type**, whose contract is `SOURCE.md` (flat, bash-parseable frontmatter and prose per operation), and **instances**, one guard-protected file each in the wiki's `.claude/sources/instances/`, keyed by `/wiki:ingest`'s argument.

**Why.** New sources shouldn't need changes to the skills or the guard, and a wiki must be able to add a source of its own without a wiki-tools release.

**Consequences.**
- Standard types live in `plugins/wiki/sources/<type>/`; wiki-local types in the wiki's protected `.claude/sources/types/`, may ship wrappers and may not shadow a standard type. Promotion to standard happens in wiki-tools, with fixtures and tests.
- Every type is read-only by contract, plus narrowly declared bookkeeping writes (no standard type declares one). Operations: check, list new, fetch, optional mark ingested, cite and resolve citation. Each source declares its state (at least `last_checked`), stored generically in `raw/sync-log.md`. A key with state but no instance file is a manual key.
- A type whose read-only property tool permissions can't keep ships a wrapper with an allowlist of operations.
- The protected `.claude/sources/` tree is written only by the user: Claude drafts, `wiki.py install-source-file`, run in a terminal outside Claude, checks, shows the diff and installs.
- The test of neutrality: core may read any contract or instance key and act on it, but may not branch on a type, server or tool name, nor hold a list of them ("e.g." examples are fine). A reader's names and behaviour go in the type's `SOURCE.md`, the instance's binding, or a reader plugin. `tests/test_source_neutral.py` checks the core's code.
- Known exceptions: the shared reader-data file `sources/connectors.md` (17), read like a contract; a generic mechanism with one user, a candidate for a reader plugin: the dispatcher limit (11); the folder snapshot (10), generic, which stays core; the guard's refusal of GitHub MCP tools (3), a protection, not a reader. Hosts are outside the rule: `save.py` calls GitHub's API for a `github.com` remote (18). User guides may name types.
- Reader plugins (a reader's notes in a plugin beside `wiki`, so a contract names no connector) were built for `ms-teams` and not merged, 2026-11-29 (PR #149, branch `claude/teams-reader-build` at `a2bd316`; the spike's Findings in `docs/plans/teams-reader-plugin.md`): about 430 core lines, six mechanisms and a migration per wiki, for about 25 lines of prose moved out of a contract (YAGNI). Until a type has a second reader or a reader brings code (`docs/roadmap.md`, **Reader plugins for connector workarounds**), a type's `SOURCE.md` names the readers seen working, as above.

## 3. The guard: a guardrail that fails closed
**Decision.** One PreToolUse hook, `guard.py`, sees every tool call (matcher `*`) and refuses what could write into a source, push past the user, or change the guard's own machinery; it fails closed. A protection goes into the wiki's permission rules when it can be expressed there reliably; a guard check is added only when it can't (or when a client, Copilot CLI, doesn't read the rules), and only when the harm justifies its upkeep.

**Why.**
- The sources must stay read-only and the guard machinery protected from the session it guards. Matching command text is not a security boundary, but it reliably stops accidental and straightforward misuse.
- Rules can't do what the kept checks do: a committed rule can't name the per-machine plugin folder; `Bash(...)` rules match a command's shape and miss `git -C x push`, `env …`, `sh -c` and `eval "git push …"` (checked 2026-11-19 in headless runs on Claude Code 2.1.326 and 2.1.328, Linux and Windows; on Windows `Git push …` got through too; fixtures `tests/fixtures/push/block-eval-push`, `block-git-capitalized-push`); rules don't see written content, apply to subagents alike (so can't express agent_only), and are static, while contracts change at hook time.
- Irreversible harm (`git push`, writes into a source) stays guarded by a deterministic check even where a rule also covers it. `git push` is checked first, so no later exception can let one through.
- A GitHub MCP server's write tools push past git (seen in a cloud session, 2026-11-24), and a list of them would keep growing, so every tool of a server whose name contains `github` is refused.
- Fail closed: a check that can't read its input or its contracts must not wave calls through. Copilot CLI lets a call through when a hook times out, so its guard hook has an explicit timeout and the gap is named (`docs/guard.md`).

**Consequences.**
- What it blocks, the exceptions (the call form, plain calls of contract wrappers), the known false positives and the cost per call are in `docs/guard.md`.
- A new built-in tool is refused until `hookjson.py` classifies it. While any contract or instance can't be used, every shell and write call is refused except read-only diagnostics.
- A contract's `forbidden_tools` and an instance's `reader_deny` become deny rules through `wiki.py sources settings` in Claude's settings, and the guard enforces them too (a `source_denies` check, since phase 1b): Copilot CLI doesn't read those rules, and a deny must hold in both clients (23). MCP items are refused under each name the tool can have (Claude local, Claude cloud from `connectors.md`, Copilot `<server>-<tool>`); `Bash(...)` and `PowerShell(...)` items are one set of command patterns matched in every shell tool (a prefix, or with a `*` inside, its literal parts found anywhere in the command text, in order, with word boundaries, unlike Claude's settings rules, which are anchored on the whole command; other spellings of the command pass, `docs/guard.md`), so a commit message naming one is a known false positive (`docs/guard.md`).
- `git -c`, `git --config-env` and every `git config` but a read are refused, and `copilot` joins `claude` as a refused nested session: under Copilot's `--allow-all` no prompt would stand between the model and a config key that runs a command (`core.hooksPath`, a `!` alias). A Claude behaviour change: interactive Claude loses the prompt for these, and `git -c core.quotepath=off log` is refused. Only a Monitor WebSocket watch is left to the permission prompt.
- A valid call of `wiki.py` in the call form gets the one JSON `allow` the guard gives, and is exempt from the shell checks in PowerShell and Monitor too; its root may be a realpath form. These are loosenings, named in the commit that made them.
- The call form is the only way a tool call runs the plugin's scripts (C4 of `docs/plans/copilot-readers.md`): a core script's old `.sh` form is refused with the call form to use, a tightening; plain calls of contract wrappers (`sources/<type>/*.sh`, a wiki's local ones) stay accepted.
- Copilot CLI's tools are sorted into the same classes as Claude's (shell, write, read, harmless) in `hookjson.py`: its PowerShell tool is a shell, its patch `Edit` a write to every target; a tool of either client that isn't classified is refused.
- Copilot's MCP names (J2 of `docs/plans/copilot-readers.md`, 2026-12): a `<server>-<tool>` that exactly equals the Copilot name of a bound `mcp:` item is that item's `mcp__<server>__<tool>`, checked as Claude's call (once per canonical name when two items render alike, any refusal refusing; the dashed name's own denies first). Exact names only, never a prefix, and no MCP config file read (owner decision 2, 2026-12-03); a literal item and a `github` server open no name. A loosening, named in its commit: a bound tool passes in Copilot as in Claude; an unbound one stays refused there, where Claude prompts.
- The user's own `~/.claude/skills` is not protected, since a source's reader may live there; accepted, as it is outside every wiki.
- `wiki.py save` is a second push path, its `--allow` gets an "ask" reply, and `gh` with a subcommand that writes past git is refused (18).
- A plugin that runs from `plugins/wiki` of a git clone has the whole clone protected, as the plugin folder is (19).
- A guard must never be weakened without saying so in the commit message.

## 4. Python behind one entry point
**Decision.** The guard and the scripts' work are Python 3.11 or later, standard library only, started through one entry point, `wiki.py` (`<py> -I -S -X utf8 <plugin>/scripts/wiki.py <command>`, `<py>` being `py -3` on Windows and `python3` elsewhere), which calls the modules in-process. The hooks start `wiki.py` directly, the guard hook failing closed (a SessionStart hook doesn't, 19); skills, contracts and the user call the scripts in the same form (the call form, `{wiki} <command>`). There are no `.sh` shims or launchers: what is left of them is `py-launch.sh`, a tombstone kept for good that refuses every call (19).

**Why.** On Windows every process start in Git Bash costs about 25 ms and a Python start 100–250 ms, so pipelines of `sed`, `awk` and `grep` took seconds per call; one Python process does the same work in milliseconds. A hook that starts bash fails in Copilot CLI on Windows, whose hooks run in PowerShell, so every hook has a `command` (bash) and a `powershell` line that both start the same Python entry point. The `.sh` shims, kept while contracts, settings and older `hooks.json` lines named them, went in C4 of `docs/plans/copilot-readers.md` once skills and contracts used only the call form: two forms of every script were two paths for the guard to judge and the tests to cover, and a shim ran only in bash, not in Copilot's PowerShell. PowerShell would have meant a second implementation and platform-specific skills.

**Consequences.**
- The hook line finds Python only as `py -3` or `python3` (the old launcher's cache and probe of `python` are gone) and turns a missing Python or any exit but 0 into exit 2 with a message. `wiki.py` checks the version first, with only `sys` and `os` imported, and so has no `from __future__` import and compiles on Python 3.7; on an old Python the guard hook answers a JSON deny naming the floor. `guard.py` keeps its own version check and parses on an old Python up to it.
- The scripts' `.sh` names are gone (`schema.sh`, `cloud-update.sh`, `sync-status.sh`, `sources.sh`, `lint.sh`, `wiki-check.sh`, `save.sh`, `ocr.sh`, `decode-download.sh`, `file-snapshot.sh`, `install-source-file.sh`), and `py_version.py` with them; the guard refuses a call of one with the call form to use (3). Bash stays for `lib-source.sh` (with `py-run.sh`, cut down to the bridge it calls), the `codebase` wrappers and wikis' local `.sh` wrappers; `wiki.py run` starts a bash wrapper through `run-wrapper.sh`, with the arguments on stdin so Git Bash converts none. `local-folder/read.sh` was removed in phase 2 (`read.py` is that type's wrapper).
- A source type's wrapper may be Python too, standard (`sources/<type>/*.py`) or a wiki's own: standard library only, 3.11 or later, started by `wiki.py run` as `<py> -I -S -X utf8 <wrapper>` and never imported by the plugin. Its shared checks come only from `scripts/wrapperlib.py`, whose folder `wiki.py run` passes in `WIKI_PLUGIN_SCRIPTS` to every wrapper (a bash wrapper gets it too); wrapperlib's public functions are an interface wikis depend on, so they are kept and only added to. New wrappers are Python.
- On Windows the scripts refuse Git Bash mount paths (`/tmp/x`); callers pass `pwd -W` paths, and `py-run.sh`'s bridge hands Python its arguments unconverted (`MSYS2_ARG_CONV_EXCL='*'`). Paths built from the home folder print as `C:/...`.
- Annotations cost nothing at run time: `from __future__ import annotations` (except `wiki.py`, above); in the guard's modules `typing` only under `TYPE_CHECKING` (importing it adds about 3 ms to every guard start; a test checks it stays out).
- `scripts/pii_check.py` follows the same rules behind `pii-check.sh`, which finds Python itself.
- No other Python without a decision recorded here. Python is a prerequisite for every wiki; `/wiki:init` checks for it. Users on an older Python get a blocking guard until they upgrade; a Windows Python without the py launcher gets one too.

## 5. Codebase research
**Decision.** A `codebase` instance points at a local git clone and is a research type: `/wiki:ingest` refuses it, and `/wiki:research <key> "<question>" [--critique] [--worktree]` answers on demand through `wiki:source-researcher` agents on Opus at `medium` effort, with no code index. The main session reasons and never reads the code (`agent_only`).

**Why.** The code is too large for the main session's context and changes too fast to copy into the wiki; capped agents keep the context small, and citations at a pinned SHA keep claims checkable. Cheaper settings (Sonnet, Opus at low effort) gave thinner and some wrong answers; a cheaper setup must cost at least 15% less at equal quality. Search is too small a share of research time for an index to reach the bar of 25% less time or cost.

**Consequences.**
- At most 10 agents per step and 5 steps per run, then the session asks. Agents read through `git.sh` (read-only, at a pinned SHA; the working tree only with `--worktree`) and `gh.sh` (behind the instance's `gh_user`). `git fetch` is allowed; clone and worktree only after asking.
- Findings merge into existing pages, cited with path, lines and SHA. `--critique` adds an independent `wiki:critic`, at most 3 rounds. Staleness is checked when the wiki answers from cited code (`drift`).
- Run notes live in `~/.cache/wiki-sources/<wiki>/<key>/runs/`, re-verified before reuse on another SHA.
- If an index ever comes, it is a lead generator only, built in the cache, never in the clone; `setup.sh <key> graph` and the `git.sh` operations `graph-query`, `graph-path` and `graph-explain` are reserved for it.

## 6. Tests: a test pyramid, in parallel
**Decision.** The test strategy is a pyramid, as a general principle for every test in the repo. Every case of a script's, hook's or the guard's behaviour is tested in-process, through its module's `main(argv)`. The end-to-end layer, through a real bash (Git Bash on Windows) and, for the hooks and the call form, PowerShell, tests only the process boundary: a few chosen cases per launcher or script, each with a reason (success, a refusal and its exit code, the stdout/stderr split, quoting and non-ASCII text, Windows specifics). Scripts still in bash have no `main` and are tested in full end to end. The guard and the scripts' modules keep their cases in-process in both modes beside a few chosen boundary cases, run through the launcher in both modes (#123, #129, #130); `--e2e` adds save's and sources' chosen launcher cases and the `e2e_only` process matrices (the hook lines under every shell, the call form's sweeps). The suite is pytest, started with `bash tests/run-tests.sh` from the repo's `.venv` (15); modules run in parallel with pytest-xdist, one module per worker (`--dist loadfile`), and CI runs the plain and `--e2e` modes as separate jobs.

**Why.** Each layer tests what only it can. Behaviour is decided in Python, so every case belongs where a failure names the case and runs in milliseconds, free of shell quoting. The boundary (bash, the launchers, Git Bash re-parsing a command line, stdin and stdout encodings) is the same for every case, so repeating every case through it adds no coverage; a few cases chosen for the risks it carries cover it, and a failure there points to the boundary, not to a rule. That the suite is also faster, on Windows by minutes, follows from this; it is not the reason. Most modules run one ordered story in a module-scoped fixture, which xdist's default distribution would rerun on every worker.

**Consequences.**
- `--e2e` is required before a commit that touches a launcher, another `.sh` file, `hooks.json` or the call form. Tests use fakes (`tests/sources/<type>/`), never a real source CLI or account. Recorded outputs are compared byte for byte and rewritten with `--record`.
- One normaliser (`norm`) maps every spelling of a path to `@TMP@` and `@PLUGIN@`. Arguments to bash go NUL-separated through a file to a fixed driver, since Git Bash re-parses its command line on Windows; there a restricted `PATH` still has Git's folders in front.
- The required checks are `test (<os>, plain)` and `test (<os>, e2e)`. Print debugging and `--pdb` need `-n 0`; `--check-names` runs serially.
- The slowest story bounds a run: a story that grows past the others is split into modules (as `test_codebase*.py`, over `tests/codebase_story.py`, and the save tests over `tests/save_wiki.py`, which builds each wiki once and copies it per test). In CI, `run-tests.sh` adds `--durations=20` and the summary lists each module's summed time; no time limit is checked. The heaviest modules start first (a small list in `tests/conftest.py`; a stale list only costs time).
- Where a new test goes, and what the boundary cases cover: `docs/development.md`, "Tests".

## 7. Changes through pull requests, checked on both platforms
**Decision.** `main` changes only through pull requests. CI (`ci.yml`) runs lint (`bash scripts/dev-lint.sh`: ruff, mypy, shellcheck, no CRLF) and the suite, plain and with `--e2e`, on Linux and Windows; Claude reviews each pull request (`claude-review.yml`).

**Why.** Every script must run under Linux bash and Git Bash on Windows, and most Windows problems only show on Windows.

**Consequences.** Lint must also be clean before committing, through the same script. Line endings are LF everywhere (`.gitattributes`). Real use in a wiki is still checked by hand for changes that affect sessions.

## 8. Public from a fresh history, with a personal-data check
**Decision.** The public repo started from one commit of the cleaned files; the earlier history, which holds personal data, stays private. Nothing in the repo, its commits, branches, PRs or issues carries personal data, and `scripts/pii-check.sh` checks it in a pre-push hook and in CI. MIT licence; issues and pull requests are for collaborators, who push branches to the repo, not to forks.

**Why.** A push to a public repo can't be taken back: pull request refs survive deleted branches and force pushes, and forks and clones keep everything. So the check runs before the push where it can, and CI catches the rest.

**Consequences.**
- Three layers: the check (committed patterns plus a private denylist, `PII_DENYLIST` in CI; a hit names its place and entry number, never the term); `.githooks/pre-push`, switched on per clone with `git config core.hooksPath .githooks`; and CI (`pii.yml`, a required check, plus an advisory section in the review). Rules: `docs/development.md`, "Personal data", and `CONTRIBUTING.md`.
- The `main` ruleset requires a PR and the checks, allows squash merges only, blocks force pushes and deletion, with no bypass. Secret scanning and push protection are on.
- The PII job and the review run with the secrets on a PR's own workflow code, so the owner reviews every change to `.github/workflows/` and the check. Edits in the GitHub web UI skip the hook; issues and comments aren't scanned. A clone made before the release must never push here.

## 9. Two coding agents, one set of rules
**Decision.** The repo is developed with Claude Code and with GitHub Copilot CLI, and rules and skills are written once for both: `CONTRIBUTING.md` holds the policy, `AGENTS.md` imports it and adds the code and agent rules, `CLAUDE.md` is the one line `@AGENTS.md`, and skills live in `.claude/skills/`. No file only one agent reads, no symlinks, no agent hooks or committed permissions.

**Why.** Collaborators may use either agent, and rules kept in two places drift. The `@` import is the one mechanism both document (a symlink fails on Windows, where `core.symlinks` is often off). `CLAUDE.md` stays because older or telemetry-off Claude Code sessions read only it, and `claude-review.yml` names it. Enforcement stays where both agents meet it: the pre-push hook, CI and the review.

**Consequences.**
- `tests/test_agent_files.py` checks the layout. Copilot loads the rules twice; accepted.
- Copilot's coding agent, `/delegate` and GitHub MCP write tools are not used, since they commit on GitHub past the push hook (narrowed for sessions without `gh`, 13).
- Copilot enforces `disable-model-invocation`, but a model can still read a refused skill and follow it by hand, so a manual-only skill opens with a line telling the agent to stop unless the user typed the command.
- What both agents support, and how Copilot runs hooks (a guard hook for both would need Claude's JSON deny reply, a trusted folder, and on Windows a `powershell` field): `docs/development.md`, "Agents".
- Extended from developing the repo to the plugin: the wikis run in either client with the same `wiki` plugin, written once for what both support, with no file or branch for one client only (23).

## 10. Tool-neutral source types
**Decision.** A type whose reader is a tool on the user's machine is `access: tools`: its contract lists the operations it needs (`required`, `recommended` or `optional`) and names, allows and denies no tools; each instance binds a reader with `/wiki:bind-reader` (11). The standard types `jira`, `google-drive`, `ms-teams` and `gmail` are tool-neutral, like `onenote` and `proton-files`.

**Why.** The contracts named one connector's tools, so when the claude.ai Atlassian connector was replaced, every Jira wiki stopped until the contract changed (2026-11-19); another connector version, server, CLI or reader plugin would each have needed a new type. What a type defines (scopes, cursor, citations) doesn't depend on the tool; which tool reads the source is a fact about the machine.

**Consequences.**
- The readers seen working, their operation names, the write tools to deny and their quirks are notes in each type's `SOURCE.md` (`## Bind`, Caveats), not rules.
- A weaker guardrail until an instance is bound: `wiki.py sources settings <type>` gives no reader rules, and the denies come from each instance's `reader_deny`. An unbound instance can't ingest: Check starts `/wiki:bind-reader`, which has the user add the denies before any test call.
- Read-only rests on the connection's scope and those denies; with no **show scope**, Check reports it as not verified.
- A tool-neutral contract can't declare a write, so Gmail is read-only and keeps date state plus the thread IDs in `raw/sync-log.md` instead of a label (the `gmail` contract has the rules).
- Generic mechanisms any such type may use: Check requires the operations a used parameter needs (a table in the contract; `ms-teams`); `/wiki:bind-reader` hands over a contract's `## Bind` extras; `{wiki} file-snapshot` finds changed files when a reader's list folder has no modified times; it stays core, also if reader plugins come (2).

## 11. Reader binding: a skill and a machine-readable binding
**Decision.** `/wiki:bind-reader <key>` binds a tool-neutral instance to the reader on this machine: it runs in the main session (Check may start it), has the user deny the reader's write tools, runs the contract's read-only tests on an item the user names as safe, and drafts the instance's frontmatter lists `reader` (`<operation>: <item>`, an item being a tool, optionally with one `<field>=<value>` limit, or one of the forms below) and `reader_deny`. It writes nothing itself.

**Why.**
- A binding in prose went unchecked (the first live run missed an allow line, `tests/live/results.md`). A subagent can't reach MCP tools or ask the user; the main session sees and calls the tools.
- Settings can't limit an MCP tool by its input, so a dispatcher such as Atlassian's `executeRead`, which reaches every Atlassian product, was held to the contract's operations only by text. The limit keeps a session to the source; no rule can, so the guard checks it.
- Deny rules express `reader_deny` exactly in Claude's settings; Copilot CLI doesn't read them, so the guard repeats them (3).

**Consequences.**
- Instance validation checks the binding against the contract's `operations:`; `wiki.py sources settings` and `check-settings` turn it into allow and deny rules, in the wiki's settings or the user's. `check-settings` flags misspelled settings keys, since one silently drops every rule in the file.
- The guard refuses a call to a tool bound only with limits unless its input has one of their values, and, while a source file can't be used, every MCP tool a `reader` list names. A tool bound without a limit anywhere in the wiki is unlimited for every instance. It also refuses every `reader_deny` item itself (an MCP tool under each of its names, a `Bash(...)` or `PowerShell(...)` item as a command pattern), as it does a contract's `forbidden_tools` (3).
- The binding lives per instance: a wiki on another machine with other tool names is re-bound (Check finds the tools gone); a listed claude.ai connector also serves cloud sessions (17).
- **Items** (J1, 2026-12): `mcp__<server>__<tool>[ <field>=<value>]` (a literal, a Claude name), `mcp:<server>/<tool>[ <field>=<value>][ @copilot]` (the server has no `__` and no trailing `_`), a shell rule, and `plugin:<command>` (with the instance's `reader_plugin` and `reader_script`, checked by `reader_checks.py`; its runtime comes later). `contract.reader_entry` and `deny_entry` parse them; an `mcp:` item without `@copilot` becomes its literal for every rule, so settings, cloud pairs and limits need no second path. Several items under one operation are alternatives: an operation counts as usable in a session when any of its items is (`readers.py`); choosing among them against the live tool list is a later step (J3's `sources select`). The same tool twice on one operation is an error, whichever form; one tool on two operations is fine. A `@copilot` item names a server only Copilot has and renders no Claude rule; one tool bound with and without `@copilot` anywhere in the wiki is refused, as is a server whose Copilot name (`<server>-<tool>`) collides with another's. In Copilot the guard knows a bound `mcp:` item's exact Copilot name (J2, 3), never a literal's, so a Copilot binding uses `mcp:` items.
- **Limits are per item** (`<field>=<value>`, one per item); a tool bound only with limits is limited, and one unlimited item anywhere in the wiki frees it. `reader_deny` takes the same `mcp:` form (with `@copilot`) and the guard expands it under the local name, the cloud pair's name and Copilot's dashed name. A contract's `forbidden_tools` may use the `mcp:` form too: the settings render it as `mcp__<server>__<tool>` (no rule for `@copilot`; no cloud-name rule, as for a literal there) and the guard denies it under every name, as it does a `reader_deny` item. A `reader_deny` item of a form this copy can't read breaks the wiki (`docs/guard.md`); other invalid deny items are refused by validation only.
- **Forward tolerance:** an unknown `<word>:` form or `@<word>` marker in `reader` validates as "needs a newer wiki plugin" (an INFO in `wiki-check`, a `Note:` at install) and the guard refuses its tools unless another item frees them, under the local and the paired cloud name; in `reader_deny` it is broken, since a deny the guard can't read must not be dropped. A copy older than J1 refuses an instance with a new form in validation; its guard breaks the wiki on a new `reader` form but ignores an `mcp:` deny item.
- A contract may add `probe:` (the operations a session tests first) and `cursor_groups:` (operations that stand or fall together, all or nothing); `reader_checks.contract_errors` checks both. An instance's `## Reader` section may hold per-reader notes under `### mcp:<server>` or `### mcp__<server>` headings, shown only where that reader is usable (`plugin:` notes come with the plugin-reader runtime). `install-source-file` refuses a `reader` or `reader_deny` item that names a GitHub server and isn't already in the installed file (an existing one stays valid; the guard refuses every tool of a `github` server, 3).
- `reader_allow` (an instance list beside `reader_deny`, unquoted items) holds the allow rules a binding needs beyond its operations, one named shape: a cache rule `Edit(~/.cache/wiki-sources/**)` or `Edit(~/.cache/wiki-sources/*/*/<path>)`, narrowed to the wiki and instance like the contracts' cache rules. Named shapes, because `check-settings` verifying a rule makes it look legitimate, and `reader` items accept any `Bash(...)` rule. The helper-script shape `Bash(bash */scripts/<script>.sh *)` is **legacy** (2026-12, with the call form, which the guard allows without a rule): still valid, so an instance file never turns broken, but never drafted or rendered; `wiki-check` reports the item and a matching settings rule as INFO "no longer needed" (`check-settings` lists a matching rule under `stale`). A contract's `recommended_tools` (`<rule> (<operation>)`: a rule that spares a prompt, never one that protects; `gmail`, `google-drive`, `proton-files`: the cache `Edit` rule for their download) is drafted by `/wiki:bind-reader` as a `reader_allow` item, and is not required of an existing instance: its absence is a WARN when the instance binds the operation it serves, INFO otherwise, never a failure. `sources settings` (the whole wiki, or `<type> --key <key>`) emits the rules, `check-settings` verifies them (met in the wiki's or the user's settings; a rule met only in the user's is reported as not enough for a cloud session or routine). It doesn't make an instance bound, and the guard ignores it (it enforces `reader_deny` and `forbidden_tools`, not allows).
- Read-only during the tests rests on the denies added first and on plain "Yes" answers. Readers from an installed plugin's cache aren't covered (`docs/roadmap.md`, parked).

## 12. Unattended ingest defers its questions to a file
**Decision.** `/wiki:ingest <key|all> --unattended` never asks and never guesses: what it would ask becomes a question in `open-questions.md` at the wiki root (`unclear`, `conflict` or `filing`), with a marker `^[open: <id>]` on each page, and `/wiki:clarify` (manual-only) walks them with the user.

**Why.** A scheduled ingest is only useful if it can't stall on a question and can't write a guess into the wiki. One file, with markers where the facts belong, keeps what is missing visible and brings every answer back through the user. The format is fixed bullets so scripts can count it; IDs avoid source names, since commit messages carry them and the guard refuses those words.

**Consequences.**
- A run starts only on a clean `wiki/`, `raw/sync-log.md` and `open-questions.md`; it refuses first ingests and **Check needed**, and where a contract asks the user it takes the choice that fetches and writes nothing extra.
- One commit and one `clarify` log entry per answered or dismissed question. Any ingest closes a question its material settles; none applies a typed `answer:` line, and such an uncommitted edit makes scheduled runs refuse until `/wiki:clarify` applies it.
- `sourcelib.open_questions` parses the file for the sync status (also after `/clear`) and lint.
- The skills are prose, checked by a live run, not by the suite. Scheduling itself is parked (`docs/roadmap.md`).

## 13. Agent pull request flows
**Decision.** Three manual-only repo skills hand work back as pull requests for the user to approve and never merge: `/fix-issues-ai <numbers or titles>` (one branch and pull request per issue worth fixing), `/implement-feature-ai <goal>` (one pull request per goal, built from tasks on an integration branch) and `/design-feature-ai <description and/or roadmap item>` (one design pull request per goal; it builds nothing). Each decides what it can and flags it in the pull request; they share `docs/agent-pr-flow.md` (models, brief, pull request text, following a pull request).

**Why.** The user's time goes to the few choices only they can make and to the merge; a wrong call costs a closed pull request, not a migration. One pull request per issue or goal keeps each squash commit and review about one thing. Fresh-context reviewers catch what an implementer missed.

**Consequences.**
- `/fix-issues-ai` triages by severity against the cost of maintenance (above all closer coupling), closes what isn't worth fixing with reasons in a comment, and puts an issue that needs a plan on `docs/roadmap.md`.
- `/implement-feature-ai` asks only what it can't settle with confidence and would be hard to revert; a goal that needs a design stops at a design pull request with `docs/plans/<slug>.md` until it is merged.
- `/design-feature-ai` is for a goal whose design deserves more than that: it grills the user on intent (never on what the repo answers), sizes the work, has one to three competing designs drafted and graded (requirements as a gate, then maintenance cost 50%, requirements 30%, ease of setup 20% unless the grilling changes them), distills one, has it reviewed on the strongest model until no blocker or major is left (at most 3 rounds), and hands back a TL;DR with a staged delivery plan (a spike first only when an unverified behaviour could change the design). On approval it opens the design pull request and follows it. A design may propose changing an ADR, `AGENTS.md`, `CONTRIBUTING.md` or an agent file, with an alternative that keeps the rule; each such change needs the user's explicit yes before the pull request. It stays separate from `/implement-feature-ai`, which builds the merged plan.
- Subagents work in worktrees, which share the clone's git config and run its push hook. Where a session has no `gh` (a cloud session), GitHub MCP tools may open pull requests, comment and close issues, since that commits nothing; tools that write files, commits or branches, or merge, stay unused, because they pass the push hook (9). A cloud session has no personal denylist; the `pii` job runs the same check.
- The skills are prose, checked by use; `tests/test_agent_files.py` checks their frontmatter and guard line.

## 14. The review writes a reviewer guide
**Decision.** Once a pull request has no blocking finding open, the Claude review (`claude-review.yml`) starts its summary with a reviewer guide for the approver: the goal, a description, an assessment table (blast radius from a fixed set, risk of a bug, cost of maintenance), what to focus on, and a demo. A title or description that doesn't match the diff is a blocking finding.

**Why.** Most pull requests are written by an agent and approved by one person, who needs to know where a few minutes of attention should go. Blast radius and risk are kept apart, since a wide change can be unlikely to break. Judgment with named reasons rated better than a count of risk factors in a trial on merged pull requests. A wrong description blocks because the squash merge makes it the commit on `main`.

**Consequences.**
- The guide is derived from the diff, says what it did not assess, holds no findings and no advice on merging, and is rewritten only when a push changes it.
- A fixed set of emojis marks ratings and status; others are the agent's choice. The exact wording is in the workflow's prompt; a summary for contributors in `docs/development.md`, "Pull requests and CI".
- A pull request that changes `claude-review.yml` gets no review, so a change to the guide's wording is tried locally (`claude -p` against merged pull requests) first.

## 15. Dev tools in a locked venv, type-checked strictly
**Decision.** The dev tools (pytest, pytest-xdist, ruff, mypy 2.x, shellcheck-py) are the `dev` group in `pyproject.toml`, pinned with hashes in a committed `uv.lock`, and installed into a gitignored `.venv` only by an explicit `uv sync --locked`; never `uv run`. Every module behind a launcher and `scripts/pii_check.py` pass `mypy --strict`, and ruff's `ANN` rules keep every function annotated.

**Why.**
- The same tool versions on laptops, in CI and in agent sessions, and nothing installed into the user's or the system's Python. `[dependency-groups]` with a `uv.lock` is the common layout; one lock serves Linux, Windows and CI.
- `uv run` installs whatever a changed script declares (`docs/kfchou-security-review.md`, finding 3); a sync from a committed, hashed lock does not. Wheels only (`no-build`), so no package's build code runs; uv never downloads a Python.
- A stale venv that only warned would give "green locally, red in CI", so the scripts stop instead.
- Wrong shapes had shipped unseen (`None` reaching a string method, `bytes | str` used as `str`). Strict, because a checker that skips unannotated code checks little; `ANN` checks that annotations exist, mypy that they are right.

**Consequences.**
- uv 0.13.7 or later is a prerequisite for developing the repo, not for the wikis; without it, `WIKI_TOOLS_DEV_VENV=off` takes the tools from PATH and the run is reported as outside the lock. Setup and lock bumps: `docs/development.md`, "Dev environment".
- CI pins `setup-uv` by commit SHA at `required-version` (a test checks). Lock bumps are a collaborator's pull request; Dependabot security updates stay off, since their pull requests get no secrets and their notes carry third parties' names.
- mypy and ruff check against 3.11 (4); CI tests on 3.13 only, and a test job on the floor is parked (`docs/roadmap.md`). A new module in scope goes into `mypy.ini` strict from its first line; `tests/` is out of scope.

## 16. Functional style where it fits
**Decision.** In Python, a value built from an iterable with no side effects is a comprehension, a generator expression or `any`/`all`; a loop stays when its body does I/O, carries state, reports several different errors, or would need a nested or multi-condition comprehension. No fluent wrappers; bash stays builtin-first.

**Why.** Most loops here validate in order, track state, exit early or do I/O, and read better as loops (a 2026-11-23 survey found about 6 to 11% plain maps or filters). Python has no chainable collection API, and the standard-library rule (4) excludes libraries that add one. The guard fails closed, so a change in evaluation order can wrongly block or allow a call. In bash each pipeline stage is a process (4), no script sets `pipefail`, and a piped `while` loses its variables.

**Consequences.** ruff enforces the simple cases (`C4`, `PERF401`; `C408` off). The guard's modules are exempt from `PERF401` and aren't rewritten for style alone. Which loops count as stateful stays a judgement for the author and the reviewer.

## 17. Connector names per surface come from a plugin table
**Decision.** The plugin ships a pair table, `plugins/wiki/sources/connectors.md` (`servers:`, one `local=<server> cloud=<server>` item per claude.ai connector seen live on both surfaces), and `wiki.py sources settings` emits each binding rule under its cloud name too. Bindings stay in local names; only `sourcelib.py` reads the table, and the guard reads it only to deny under every name.

**Why.** A cloud session sees other tool names (`mcp__Gmail__*` for `mcp__claude_ai_Gmail__*`), and settings rules are literal, so in the cloud nothing denied the write tools while routines run in auto mode. A cloud session reads only the committed `.claude/settings.json`, a deny beats an allow, and a rule can't constrain input, so both names in the committed settings is the one place that holds. Rejected (2026-11-25): a binding per environment in each instance; a binding overlay written by the setup script; generated `settings.local.json` or user settings (not read in the cloud); per-environment settings files; glob-server deny rules; a guard that maps names (a second layer over rules, 3).

**Consequences.**
- Servers match exactly, never as a prefix; mapping goes local to cloud. A tool bound only with limits is denied under its cloud name, since the guard's limits hold only under the bound name. Cloud-name rules count only from the wiki's own settings. An `mcp:<server>/<tool>` item (11) renders the same way, its cloud name from this table; the guard expands an `mcp:` deny under the local, the cloud and Copilot's name, and knows a bound `mcp:` item's Copilot name (3); cloud names play no part in Copilot.
- Fails closed: a broken table makes the instance invalid; a bound instance whose cloud-name lines are missing gets **Check needed**. In a cloud session, an unbound instance or a tool with no known cloud name stops with a message.
- Accepted gap: the guard's "sources are broken" block knows only bound names, so a read tool passes under its cloud name then; write tools stay denied by settings.
- Not covered: Google Drive (cloud name not seen) and the Desktop app's `mcp__<uuid>__*` names. A pair is added by pull request once both surfaces were seen. Open live checks: `docs/plans/cloud-wikis.md`; if a cloud-name deny doesn't hold, this decision is revised.

## 18. Saving to the wiki's remote through a core script
**Decision.** The model never gets a push. One core script, `wiki.py save` (`save.py`), opt-in per wiki, saves the wiki's commits to the URL and branch pinned in the committed, guard-protected `save` section of `.claude/settings.wiki.json`: never forced, merging the remote's branch rather than rebasing, and relying on the host to refuse force pushes and deletion of that branch (checked on `github.com` before every save). Where `origin` equals the pinned URL, a save and `--update` also move `refs/remotes/origin/<base>` to the remote's base (a cloud session's `origin/<base>` lagged after a save, 2026-11-26); a failure there is only a warning.

**Why.**
- In a cloud session only what is pushed lasts, so a routine is worth running only if its commits are saved.
- A `git push` let through the guard was rejected: git takes the remote, refspec and URL from config a session can change. With force pushes and deletion refused by the host, the danger left is a push to the wrong place, an injected instruction sending the wiki elsewhere; the script takes no URL and reads the pin from HEAD, which the model can't change without the user's permission.
- Paths outside the content paths (control files, the config itself) need the user's permission, since they change what later sessions run or where they save.
- Rejected: a pre-push hook, a Stop hook, a branch and pull request per run, rebase, a content check (`docs/plans/wiki-save.md`, removed when built; see commit 3295ff4).

**Consequences.**
- How it works (path tiers, `--allow`, holding branches, conflicts, host checks): `docs/setup.md`, "Optional: saving from Claude"; the guard's side: `docs/guard.md`.
- **A guard is weakened** (3): the save is a second push path. `no_push` stays first and unchanged in what it matches. `--allow <plain paths>` gets an "ask" reply, denied in a headless run, so unattended runs use a holding branch. Any command naming `save.sh`, its old name, and its test settings are refused. A tightening beside it: `gh` with `api`, `pr`, `repo`, `release`, `workflow`, `secret`, `variable` or `gist` is refused, as these write past git.
- Core code calls a host: `save.py` calls `gh api` on `github.com` (REST only); other hosts get a reminder, not a check (2).
- Left open: an obfuscated command can push anywhere, as before; transport config (`core.sshCommand`, proxies) can redirect the connection, as a config denylist was rejected for its upkeep; a config change between check and push; an approval given without reading the diff. Personal data once pushed stays in the history; lint findings never block a save, since an unpushed cloud commit is lost. Open live checks: `docs/plans/cloud-wikis.md`.

## 19. The plugin updates itself at the start of a cloud session
**Decision.** In a Claude Code cloud session the plugin runs straight from the wiki-tools clone the setup script makes (`/opt/wiki-tools`, loaded with `CLAUDE_CODE_PLUGIN_DIRS`), and its first `SessionStart` hook, `wiki.py hook cloud-update` (`cloud_update.py`), fast-forwards that clone to `origin/main` at the start of each session. It acts only when `CLAUDE_CODE_REMOTE` is `true` and the clone is on `main`, and it fails open: exit 0 on every path, the fetch stopped after 15 s, and any failure leaves the clone as it was. The guard protects the clone as it protects the plugin folder (3).

**Why.**
- A setup script runs only when the environment's snapshot is built, about once a week, so a session could otherwise run a plugin a week old while the plugin changes often (live tests, 2026-11-26).
- A fast-forward does what a copy has to do by hand (replace, remove, record the commit). Rejected: refreshing a copy at `/opt/wiki-plugin` (about three times the code, review 2026-11-27); a Python hook (rejected on 2026-11-27 for the launcher it paid on every start; since phase 1b the hook is Python after all, 4: `wiki.py` is the one launcher every hook needs for its `powershell` line, so the cost is gone); a pinned commit bumped per environment; following another branch (dropped for now, owner's review 2026-11-27); a hook per wiki; checking for updates on every tool call.
- Without the clone protected, a session could check out another commit or edit `.git/` and change the guard it runs under.

**Consequences.**
- Every cloud session runs the latest `main`: a bad commit reaches the next session at once; there is no pin for now.
- **Version skew:** sessions start with the snapshot's `hooks.json` until it is rebuilt, so a `hooks.json` change must keep working with the previous launch lines for a week (`docs/development.md`, "Workflow"); the rule stays for every future `hooks.json` change. The lines before phase 1b ran scripts removed in C4 of `docs/plans/copilot-readers.md`, after the week: the old guard line reaches `py-launch.sh`, a tombstone kept for good that refuses every call with exit 2 (a hook exiting 1 or 127 would let the call run), so it fails closed, and `tests/test_hooks_skew.py` pins it; the old SessionStart lines (`schema.sh`, `cloud-update.sh`, `sync-status.sh`) fail open until the environment is rebuilt (`plugins/wiki/cloud/SETUP.md`). The guard fails closed, so a mismatch blocks calls, never leaves a session unguarded.
- Git runs in a cleaned environment, as `save.py`'s (18); `HOME` and the proxy variables are inherited, since the cloud fetch needs them.
- **The guard is tightened** (3): a shell command naming the clone is refused, `git -C /opt/wiki-tools rev-parse HEAD` included; Read, Grep and Glob still read it. A local install that loads the plugin from a wiki-tools checkout gets the same protection. `hook` isn't a command a tool call may run, so the model can't start it.
- Locally it does nothing. Environments made with the first setup script must replace it; guide and open live checks: `plugins/wiki/cloud/SETUP.md`.

## 20. A cloud session gets the plugin from its environment
**Decision.** In a Claude Code cloud session the plugin comes from the cloud environment, not the wiki: the environment's setup script clones the public wiki-tools repository and its variable `CLAUDE_CODE_PLUGIN_DIRS` loads `plugins/wiki` from that clone (19 keeps it current). Nothing of the plugin is vendored into a wiki, and a cloud wiki is the session's only repository. The guided setup is `plugins/wiki/cloud/SETUP.md`.

**Why.**
- A cloud session ignores the plugins a repository's `enabledPlugins` turns on and those installed on the user's machine; the spike (2026-11-21, `tests/live/results.md`, "Cloud sessions") showed the clone route working: skills, schema, sync status, the guard and a routine starting `/wiki:ingest all --unattended`.
- Rejected: Remote Control only (needs the user's machine on, though it stays the way to reach a local wiki); a plugin folder or vendored skills in each wiki (a copy per wiki, against 1); server-managed settings or a plugin synced from the claude.ai account (user scope, against 1; a personal wiki has no organisation); `claude plugin marketplace add` in the setup script (installs under `.claude/plugins/`, which the guard refuses in commands); GitHub Copilot's cloud agent (plugin hooks in its sandbox contradicted by its docs, fail-open hook timeouts, no manual-only skills, no Gmail or Drive connectors).

**Consequences.**
- It rests on `CLAUDE_CODE_PLUGIN_DIRS`, documented for containers and CI, not cloud sessions; an update may break it.
- With a second repository the session starts above both clones and loses the wiki's settings and sync status, so sources that need another repository (`codebase`) stay local.
- Only what is pushed lasts (18), and the cache starts empty in each VM, so state kept there (the `onenote` and `ms-teams` snapshots) doesn't carry over.
- Sources with a local reader or sign-in (`local-folder`, `onenote`, `proton-files`) don't run there; connector sources do (17). `wiki.py sources` says so (2026-11-29): an `access: tools` instance whose `reader` items are all local commands is not available in a cloud session (`list` says why, `show` refuses, `due` skips it), keyed on the items' form, never on a type. J1 (2026-12) generalised that to the session surface: `readers.session` reads `COPILOT_CLI` (non-empty: `copilot`) and `CLAUDE_CODE_REMOTE=true` (`claude-cloud`), else `claude-local`, in scripts only, never in the guard. Each `reader` item is available, configured but unverified, not usable or "needs a newer wiki plugin" there (a shell rule is not usable in the cloud, a Claude name not in Copilot, a paired literal or `mcp:` item is configured, a limited-only paired tool not usable in the cloud). An instance whose required operation has no usable item, or a cursor group with one out, has **no reader in this session**: `list` and `show` say so (the all-local cloud case keeps its wording), `due` skips it. So a mixed binding stays available only while every required operation has a usable item; a required operation bound only by local commands, or only by a paired limited-only item, makes the instance unavailable in the cloud (before J1 it stayed available, its Check naming what was missing). An unpaired cloud literal stays as bound, configured but unverified. In a Copilot session a literal MCP item is not usable and an `mcp:` item is configured, unverified (since J2, whose guard knows its exact Copilot name; in J1 it needed a newer wiki plugin), so an instance bound only by literals is "no reader in this session" there. A Copilot session on Windows runs PowerShell, so a `Bash(bash …)` item is not usable there: an instance bound only by such items is "no reader in this session" in Copilot on Windows (before J1 it showed available).
- Open: a failing setup script may start a session without the plugin, so unguarded. Live checks: `docs/plans/cloud-wikis.md`.

## 21. Unattended Copilot runs are out of scope; no start command
**Decision.** Unattended GitHub Copilot CLI runs (`-p`, `--autopilot`, `--allow-all`) are out of scope (owner's decision, 2026-12-02). A wiki session starts with plain `claude` or `copilot` in the wiki's folder; there is no start command, launch preflight or live deny probe, and no other check takes their place.

**Why.**
- Phase 1c of the Copilot plan built the start commands (`wikistart`, `Start-Wiki`), `wiki.py preflight` with its static checks and a live deny probe through the client, and the guard's canary record they read: about 2,000 lines, and a start that needed a profile function and an environment variable, all for unattended Copilot runs.
- Those runs don't work well enough to carry it: Copilot `-p` doesn't start a manual-only skill, and the model may do the work without the skill's rules (#170); in a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard; whether `--allow-all` answers the guard's ask on a protected save is unknown (L4).

**Consequences.**
- Copilot is supported interactively (default prompts or assisted mode). Nothing enforces the scope: the docs say it, the wiki's `## Wiki guard` rule and the skills' canary still stop a session the guard doesn't cover.
- Claude Code's unattended runs (`claude -p "/wiki:ingest all --unattended"`, routines, cloud sessions) work as before the Copilot plan: phase 1c's start command had checked and probed them too (and any Claude start with `--dangerously-skip-permissions` or a permission mode); now, like every start, they rely on the in-session marker and canary.
- `--allow-all` or `--autopilot` in an interactive Copilot session is allowed, with one caveat until L4 runs: save a change that needs your permission without those options.
- The guard's rules are unchanged; `wiki.py preflight` is now an unknown command, refused from a tool call like any other (3).
- A future unattended Copilot design comes back as its own plan.

## 22. Size and complexity limits
**Decision.** In the Python under `plugins/` and `scripts/`, ruff enforces pylint's and McCabe's defaults per function: complexity 10 (`C901`), 6 returns, 12 branches, 5 arguments, 50 statements (`PLR0911`, `PLR0912`, `PLR0913`, `PLR0915`), and `RUF100` flags a `noqa` no longer needed. A test (`tests/test_code_size.py`) caps a module at 600 lines. A function over a limit carries a `noqa` on its `def` line naming this decision, with a reason where it is kept for good; a module over the cap has a ceiling in the test, at its size within 20 lines, raised only by a pull request that says why. The guard's modules meet the limits in new code only: their existing `noqa`s stay, and `guard.py`'s ceiling shows growth without forcing a split, since it is one file by design. `tests/` is exempt. The scripts share one `main` wrapper (`sourcelib.run_main`: a refusal exits 1, a Git Bash path 3, anything else 3 as an internal error, or the exit code a command passes) and one `Die`, with the home folder (`home()`) and a key's cache folder (`cache_dir()`), each defined once (`test_no_copies`); `sync_status` (a hook that never fails the session start) and `save` (its own exit codes) keep their own `main`, and the guard its own home lookup, since it stays off `sourcelib`. Code that only looks alike and changes for different reasons stays separate. A script command is a core and a thin `main`: the core takes typed arguments and returns results or raises `Die` (or another error) whose message is the user-facing text, with no `argv`, printing or exit codes; `main` parses `argv`, calls the core and prints its results, and `run_main` adds the `<prog>: ` prefix and chooses the exit code. The messages and exit codes are an interface and don't change with the split. No CLI library: each `main` parses by hand, and `wiki.py` stays the dispatcher.

**Why.** By 2026-11-27 one module, `sourcelib.py`, held six concerns in 1215 lines (1229 by 2026-11-28), and 30 functions were over a default limit, the largest at 263 lines and complexity 57; nothing in the lint stopped either from growing. When the limits landed (2026-12-03), 47 functions in 17 files took a `noqa` and five modules a ceiling (`guard.py` 2638 lines, `sourcelib.py` 1293, `save.py` 1005, `sources.py` 746, `wiki_check.py` 642). The numbers are conventions (PEP 8 sets none): pylint's and McCabe's defaults are the ones most Python tools ship and readers know, and complexity predicts defects better than length. Per-function `noqa`s rather than per-file ignores, so a file with one old offender still checks its new code; ceilings that follow a file down, so the backlog can shrink but not grow back unseen. The guard keeps its shape for the reasons in 3 and 16. Splitting for a number alone was rejected: where a whole reads better than its pieces, the `noqa` stays with its reason. The core-and-`main` boundary because the scripts mixed the two: another module couldn't reuse a command's work without its messages (by #183 the cache folder was built by hand in four modules), and testing the work meant reading stderr. `argparse` was rejected: its own usage and error output, exit code 2 and abbreviated long options would change interfaces that callers and the guard's call-form grammar rely on. The plan and its measurements: `docs/plans/code-size.md` (deleted when done).

**Consequences.** Extends 16 from style to size. A new function over a limit fails the lint; the author splits it or writes the reason. A module that passes 600 is split by responsibility, not given a ceiling. Which split reads better stays a judgement for the author and the reviewer, as in 16. A new command is written as a core and a thin `main` from the start; its tests call the core with plain values and keep a few message tests for `main`.

## 23. Two clients, one plugin
**Decision.** The `wiki` plugin serves Claude Code and GitHub Copilot CLI with one set of files: one entry point, `wiki.py` (4); one `hooks.json` whose every hook has a `command` line (bash: Claude everywhere, Copilot on Linux) and a `powershell` line (Copilot on Windows) starting the same `wiki.py` command; one SessionStart context, each part one JSON object with the same text under Copilot's key and Claude's, opening with the guard marker, the plugin root and the `{wiki}` call line; and one set of skills and agents, which name the plugin as `{plugin}` and its call as `{wiki}`, filled in from that context. The guard has no client switch: one parser (`hookjson.py`) reads both clients' tool names and input spellings, and the same checks apply whichever client sent the call (3).

**Why.**
- The wikis are used from both clients, as the repo is developed in both (9), and what is kept per client drifts. A client switch in the guard would be a second guard to test, and a way to pick the weaker one.
- Copilot CLI doesn't read Claude's settings rules, so a deny that must hold everywhere goes into the guard (3). A hook that starts bash fails in Copilot on Windows, whose hooks run in PowerShell (4).
- `{plugin}` and `{wiki}` from the context keep skills free of one client's variable (`${CLAUDE_PLUGIN_ROOT}`) and of a fixed path (1).

**Consequences.**
- A difference the guard can't bridge is named, not switched on: Copilot lets a call through when the guard hook times out (`docs/guard.md`); unattended Copilot runs are out of scope (21).
- In Claude a source deny holds twice, as a settings rule and in the guard; in Copilot only in the guard.
- New plugin files are written for both clients. `tests/test_hooks_json.py` checks that every hook has both lines with the same arguments; `tests/test_session_start.py` checks the context's JSON and header.
- Reader bindings per client: J1 (2026-12) landed the format (`mcp:`, `@copilot`, `plugin:`, the surface) and the guard's expansion of `mcp:` (and `@copilot`) deny items under every name (denies under dashed names predate it); J2 (2026-12) made the Copilot names of bound `mcp:` items known to the guard, exactly (3); plugin readers come in later steps of `docs/plans/copilot-readers.md`, which amend this decision.
