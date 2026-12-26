# Development

Changing wiki-tools itself. The decisions behind the code are under `docs/adr/`, indexed in `docs/adr.md`; plans are indexed in `docs/roadmap.md`, detailed ones in `docs/plans/`; the files are listed in `docs/layout.md`.

**TL;DR**
- A change to a script, hook or wrapper comes with a test; `bash tests/run-tests.sh` (some changes also `--e2e`) and `bash scripts/dev-lint.sh` pass before the pull request.
- Once per clone, `git config core.hooksPath .githooks`; once per clone and worktree, `uv sync --locked`. Never `uv run`.
- "Principles": how code is built, and what checks it. Test each case at the lowest layer that shows it, with fakes.
- Every change works in Claude Code and Copilot CLI ("Agents").
- Nothing personal in a commit, branch name or pull request: a push to a public repo can't be taken back.
- A new rule that code, tests or contributors follow is a decision, one short file under `docs/adr/`.

## Workflow

Edit this repo in an agent session opened in the clone, Claude Code or Copilot CLI ("Agents", below). The `wiki` plugin isn't enabled here, so the guards don't get in the way.

0. Once per clone, switch on the personal-data check: `git config core.hooksPath .githooks` ("Personal data", below). `run-tests.sh` says so while it is off. Once per clone and per worktree, make the dev tools' venv: `uv sync --locked` ("Dev environment", below).
1. Work on a branch. Every change to a script, a hook or a wrapper comes with a test: a case in a `tests/test_*.py` module, or a guard fixture in `tests/fixtures/<push|guard>/<pass|allow|block|ask>-<case>.json` (with a `.msg` beside it for the exact message): `pass` expects exit 0 and no output, `allow` exit 0 and the JSON `allow` reply (only a valid `wiki.py` call in the call form gets one), `block` exit 0 and the JSON `deny` reply on stdout, `ask` exit 0 and the `ask` reply, each with nothing on stderr; the `.msg` is the reply's reason (`docs/guard.md`, "How the guard works"). The `*-wiki-*` fixtures (the call form) run in a git-initialised copy of `tests/guard-wiki`, since the guard wants the call's working folder inside the wiki.
   - **`hooks.json` and the scripts it launches move apart in the cloud.** A cloud session updates the plugin's files at its start but runs the snapshot's `hooks.json`, read before the update, until the environment's snapshot is rebuilt (up to about seven days; `docs/adr.md`, 19). So a change to `hooks.json` must keep working with the previous `hooks.json`'s launch lines for a week: a script it launches keeps its name, arguments and output contract, or the old line still finds something that works. The guard fails closed, so a mismatch there blocks calls; it never leaves a session unguarded. Since phase 1b the hooks start `wiki.py`. The scripts the lines before it ran (`schema.sh`, `cloud-update.sh`, `sync-status.sh`) are gone since 2026-12-04, so those SessionStart lines fail (open); the old guard line reaches `py-launch.sh`, a tombstone that refuses every call (exit 2), so a snapshot that old is rebuilt (`plugins/wiki/cloud/SETUP.md`). `tests/test_hooks_skew.py` keeps that guard line as a literal constant (`OLD_HOOK_LINES` in `conftest.py`) and runs it against the tombstone.
   - **One entry point.** The plugin's scripts and hooks are commands of `plugins/wiki/scripts/wiki.py` (the table is its docstring), which calls the modules' `main(argv)` in-process; there are no `.sh` launchers. `wiki.py run <type> <wrapper> <args>` starts a contract's wrapper: a `.sh` through `run-wrapper.sh` (its path and arguments NUL-separated on stdin, so Git Bash neither globs nor converts them; **the wrapper's own stdin is then empty**), a `.py` as a subprocess `-I -S -X utf8` that **inherits stdin** (never imported). `wiki.py run` sets `WIKI_PLUGIN_SCRIPTS` (the plugin's scripts folder, where `wrapperlib.py` is) for every wrapper, `.py` or `.sh`. `ocr`, `decode-download` and `install-source-file` are Python modules.
2. `bash tests/run-tests.sh` must pass. A change to a launcher or another `.sh` file, to `hooks.json` or to the call form also needs `bash tests/run-tests.sh --e2e`, which also sends save's and sources' chosen cases through their launchers and runs the hook lines and the call form through the real shells ("Tests", below). `bash tests/run-tests.sh -k guard -x` runs a selection (pytest only). The modules run in parallel (pytest-xdist); `-n 0` runs serially.
3. Lint (below), commit, push the branch and open a pull request.
4. After the merge, on each machine: `git pull`, then start a new wiki session or run `/reload-plugins`.

### Recording a decision

A change gets a new decision under `docs/adr/` only when it sets a rule of its own that code, tests or contributors will follow and no existing decision covers: a new mechanism, guard check, dependency, layer or way of working. A change that applies, extends or narrows an existing decision edits that decision in place, keeping its number; the rule it changes goes in the decision, the history in the commit. A type's or reader's details go in its `SOURCE.md`, how-to in the `docs/` page, not in the ADR. A decision has a **Decision**, a **Why** and **Consequences**, about 200 words in all, and says what holds now.

A decision is one file, `NN-slug.md` with the heading `# N. Title`, in `docs/adr/general/` (how the repo is built and changed) or `docs/adr/wiki/` (the plugin and the wikis), with a row in that folder's table in `docs/adr.md`. Numbers are consecutive across both; other files cite them as `docs/adr.md, N`. `tests/test_adr_refs.py` checks the files, the index and every citation, and allows at most 220 words without the heading and mermaid diagrams.

### Writing a docs page

`tests/test_docs.py` checks `README.md`, `docs/*.md` and `docs/plans/*.md` (`docs/adr.md`, 28). A page over 1,500 words has a `**TL;DR**` or a `**Contents**` line after the title and at most one paragraph. Below a TL;DR line comes its text or list, at most 120 words in all. Below a Contents line comes a list, each item with a `[text](#slug)` link to a heading of the page, every `##` heading among them. A named complex part (`PARTS` in the test) has a Mermaid diagram on its page, marked by a line `%% part: <name>` in it, and every `name.py` in a diagram is a tracked file. Update the diagram in the pull request that changes the part.

## Principles

Why: `docs/adr.md`, 16, 22 and 28-30. Each with a place that does it and one that doesn't yet; code like the second changes when you touch it.

| Principle | Good | Not yet |
|---|---|---|
| **Single responsibility:** gather what changes for the same reason | `merge_rules.py` holds the rules, `save_merge.py` the git calls around them | `sourcelib.py` holds validation, connector names, permission rules and shared helpers (`docs/plans/code-size.md`) |
| **Separation of concerns:** layers, imports going down (`docs/layout.md`, "Layers") | `readers.py` imports `sourcelib.py`, never the reverse | `sources.py`'s `op_check_settings` checks, words and prints its report in one function |
| **DRY:** one home per piece of knowledge | `contract.plugin_arg` parses `--plugin` for every command | `_code` is written out in both `ontology.py` and `ontology_check.py` |
| **Model, controller, view** | `query.find` returns what it found, `query_view.found` makes it text, `main` writes it | `sourcelib.validate_contract` writes its findings instead of returning them |
| **Functional by default:** new values, I/O at the edges | `merge_rules.resolve` takes the file and both sides as bytes and returns the result | `sourcelib.settings_check` reads the settings files itself, among its checks |
| **An expected outcome is a return value** | `ontology.load` returns `None` for a wiki without an `ontology.md` | `save.py` raises `Conflict` for a merge with conflicts |
| **Names before comments** | `# -I leaves this folder off sys.path.` says what no name can | `sourcelib._b`, a line of output as bytes |

Comprehensions, higher-order functions and method chains are for pure transforms. A loop stays when it does I/O, carries state, exits early, reports several different errors, or would become a nested comprehension. In bash, use builtins: each pipeline stage is a process, no script sets `pipefail`, and a piped `while` loses its variables.

What is checked, and what review looks at:

| Principle | Blocks the pull request | Review |
|---|---|---|
| Single responsibility | ruff `C901`, `PLR09xx`; 600 lines a module (`tests/test_code_size.py`) | what changes for the same reason (refactoring review) |
| Separation of concerns | `tests/test_structure.py`: layers; ruff `SLF001` | whether a module's layer is right |
| DRY | `test_no_copies` (`tests/test_shared_helpers.py`) | a helper the change duplicates (refactoring review) |
| Model, controller, view | `tests/test_structure.py`: `*_model.py` and `*_view.py` are pure; in newer modules only `main`, `_main` and `op_*` write output | whether a result is a report; work left in `main` |
| Functional by default | `tests/test_structure.py`: pure modules, module state, changed parameters; ruff `PLW0603`, `PLW2901`, `C4`, `PERF401`, `SIM`, `FURB` | which loops are stateful |
| Exceptions | ruff `TRY201`, `TRY203`, `TRY301`, `BLE001`, `S110`, `S112` | whether an outcome was expected |
| Names before comments | ruff `ERA001`, `N`, `FBT003` | a comment that restates code or tells history (code review) |
| Test pyramid | `tests/test_structure.py`: a pure module's own tests are unit tests | the layer of any other case |
| Refactor what you touch | | what the change leaves behind (refactoring review, and the agent following the pull request) |
| Short decisions, docs that scan | `tests/test_adr_refs.py`, `tests/test_docs.py` | whether a diagram is still right |

**An exception** has a reason where it is listed: a ruff hit a `noqa` on its line; changed state, a changed parameter or output outside the controller an entry in `ALLOWED` (`tests/test_structure.py`), which fails once it is no longer needed. A new module goes in a layer of `LAYERS`, and on none of the lists for older code: the size ceilings and `ruff.toml`'s `UP031` lists only shrink. To split a module on those lists, first convert its `%` formatting in place and take it off the list, then move the code.

**Rules left out of ruff:** `D` asks for a docstring on every name, against names before comments. `EM` and `TRY003` want messages out of `raise`, but a `Die`'s message is what the user reads. `S603` and `S607` flag starting a process, which the scripts do by design. `PTH` wants `pathlib`; paths here are text, compared and printed as such. `ruff.toml` has the reasons for single rules.

## Running the plugin from a clone

To try changes in your wikis, run the plugin from your clone instead of the GitHub install. Clone wherever you like; nothing depends on the path.

```bash
git clone https://github.com/draitchbar/wiki-tools.git ~/src/wiki-tools
claude plugin marketplace add ~/src/wiki-tools     # registers the marketplace only
```

In each wiki, enable the plugin without installing it:

```bash
claude plugin enable wiki@wiki-tools --scope project   # adds it to enabledPlugins in .claude/settings.json
```

Not `claude plugin install`: it also writes a copy to `~/.claude/plugins/cache/`, and a session can start from that stale copy instead of the clone (seen 2026-11-20 on Windows, until `/reload-plugins`). `enable` writes no copy and keeps the rest of the settings file (checked 2026-11-21 on Linux, Claude Code 2.1.330).

Claude Code then runs the plugin straight from `plugins/wiki/`, so **uncommitted edits are live in every wiki at once**, guard included, and a running wiki session mixes skills read at its start with scripts read at each call. The session-start status in a wiki says so when `plugins/wiki/` has uncommitted changes. After changing or pulling the plugin, restart `claude` in each wiki or run `/reload-plugins` there.

## Pull requests and CI

`main` changes only through pull requests. CI (`.github/workflows/ci.yml`) runs lint and the tests, normally and with `--e2e`, on Linux and Windows (there with the tests' folder on the workspace's faster drive, TEMP left as it is); Claude reviews each pull request (`.github/workflows/claude-review.yml`). GitHub's ruleset for `main` requires a pull request and the lint, test and `pii` checks, allows squash merges only and refuses force pushes and deletion; nobody can bypass it.

Once the review has no blocking finding open, its summary comment starts with a **reviewer guide** for the person who approves, in sections: the goal, a description of how the pull request reaches it, a table of the blast radius (`none`, `contributors`, `one source`, `all wikis`, `guard` or `irreversible`), the risk of a bug and the cost of maintenance, what to focus on, and a demo. A title or description that doesn't match the diff is a blocking finding, so the guide waits until it is fixed. It is written once and again only when a push changes it; until then the comment says the guide is unchanged or withheld. The guide is the review agent's reading of the diff, not a check: it says what it did not assess, and it never advises on merging. Why: `docs/adr.md`, 14. A pull request that changes `claude-review.yml` gets no review, since the action runs only when that file matches `main`'s copy: the owner reviews it. So try a changed prompt locally first, with `claude -p` on merged pull requests, printing only.

Once the guide is out, the **refactoring review** runs, a second job in the same workflow: it reads beyond the diff and posts one comment with at most three proposals where the change breaks a principle ("Principles", above). It runs once per pull request and never blocks. The agent following the pull request fixes the small ones and files the rest as `refactor` issues (`docs/agent-pr-flow.md`, "Following a pull request"). Why: `docs/adr.md`, 29.

Lint must be clean before committing:

```bash
bash scripts/dev-lint.sh
```

It runs what CI's lint job runs, each step even after one fails, and names the failed ones at the end: `ruff check .` (Python, `ruff.toml`; for the tests the shorter list in `tests/ruff.toml`), `mypy` (Python types, `mypy.ini`), `shellcheck -S warning` on every tracked `*.sh` (`.shellcheckrc`), and no CRLF in any committed file (`git ls-files --eol`, so a Windows checkout's `core.autocrlf` doesn't count). The tools come from `.venv` ("Dev environment"). mypy runs from the repo root and checks every module in the folders `mypy.ini` names (`plugins/wiki/scripts`, `plugins/wiki/sources`, `scripts`), all strict; ruff's `ANN` rules keep every function annotated (`tests/` excepted). Why: `docs/adr.md`, 15. Like ruff and pytest it is a dev tool only; the plugin never imports it. A ruff hit is fixed, or keeps its line with a `noqa` and a short reason where the code is deliberate; new Python formats with f-strings (`UP031`; the older modules `ruff.toml` lists by name keep `%`). Annotations in the plugin's Python follow `AGENTS.md`'s run-time rule: `from __future__ import annotations` everywhere; in the guard's modules `typing` only under `if TYPE_CHECKING:`, so a hook never pays for importing it (about 3 ms); elsewhere a plain `from typing import ...`.

Keep LF line endings everywhere (`.gitattributes`).

## Dev environment

The dev tools (pytest, pytest-xdist, ruff, mypy, shellcheck-py) are the `dev` dependency group in `pyproject.toml`, locked with hashes in `uv.lock`, and installed into a `.venv` in the clone (gitignored) by uv; this is the common layout, and one lock serves Linux, Windows and CI. The plugin never uses them: it is standard library only. Why: `docs/adr.md`, 15.

- **Prerequisites:** Python 3.11 or later and uv 0.13.7 or later, both installed by you ([uv's installation page](https://docs.astral.sh/uv/getting-started/installation/); a distribution's package may be older). Python: on Linux your distribution's `python3`; on Windows the python.org installer. mypy and ruff check against 3.11; CI's tests run on 3.13 only (a job on 3.11 is parked, `docs/roadmap.md`).
- **Setup:** `uv sync --locked`, once per clone and per worktree (a worktree has no `.venv`; uv fills it from its cache). `uv sync --locked --python 3.11` makes it on a given Python. `--locked` fails when `uv.lock` doesn't match `pyproject.toml`, instead of quietly re-resolving.
- **Stale:** `run-tests.sh` and `dev-lint.sh` check `.venv` against `uv.lock` first (`uv sync --locked --check`, offline, no install) and stop when it is missing or out of date, with the command to run, usually `uv sync --locked` (after a pull that changed `uv.lock`, say).
- **Downloads off:** uv never downloads a Python here (`python-downloads = "never"` in `pyproject.toml`; CI sets `UV_PYTHON_DOWNLOADS=never` too), and installs wheels only (`no-build`). Don't set `UV_PYTHON_DOWNLOADS` yourself (it overrides the file) or `UV_PROJECT_ENVIRONMENT` (the scripts use `.venv` and refuse it).
- **Never `uv run`** in scripts, hooks, docs or by hand: it syncs implicitly. The scripts call `.venv`'s tools directly, without activation.
- **Changing a tool:** edit the `dev` group in `pyproject.toml`, run `uv lock`, commit both files. **A version bump:** `uv lock --upgrade` (or `--upgrade-package <name>`), run the tests and lint, commit `uv.lock`, in a pull request by a collaborator. Dependabot's security updates stay off in the repo's settings: their pull requests get no secrets, so the `pii` check fails, and their notes carry third parties' names. A bump of uv itself: `required-version` in `pyproject.toml` and `version:` under `setup-uv` in `ci.yml` together, with the action pinned by commit SHA (a test checks both).
- **Outside the lock:** `WIKI_TOOLS_DEV_VENV=off` makes both scripts take the tools from PATH (`run-tests.sh` then takes the first Python 3.11 or later of `python`, `python3` and `py -3`, never the Windows Store alias, and needs pytest installed there), and they say so. For a session without uv only; a report from such a run says it ran outside the lock.

## Agents

The repo is developed with Claude Code and with GitHub Copilot CLI; every change must work in both (`CONTRIBUTING.md`). Their instructions and skills are written once: `CLAUDE.md` is the one line `@AGENTS.md`, `AGENTS.md` imports `CONTRIBUTING.md`, and both agents load skills from `.claude/skills/`. Copilot reads `AGENTS.md` and `CLAUDE.md` both, so it sees the rules twice; that is harmless. Why this layout: `docs/adr.md`, 9. The repo's skills: `/new-source-type`; `/fix-issues-ai` (issues to pull requests), `/implement-feature-ai` (a goal to one pull request) and `/design-feature-ai` (a goal to a design pull request for approval), which share `docs/agent-pr-flow.md` (`docs/adr.md`, 13).

What both support, and so what agent files may use (Copilot CLI 1.0.112, tested 2026-11-15):

| Feature | Claude Code | Copilot CLI |
|---|---|---|
| `@path` imports in `CLAUDE.md` and `AGENTS.md` | yes | yes |
| Skills in `.claude/skills/<name>/SKILL.md`, `name` and `description` | yes | yes |
| `$ARGUMENTS` in a skill | yes | yes |
| `argument-hint` | shown | not shown: say the arguments in `description` too |
| `disable-model-invocation: true` | enforced | enforced at the `skill` tool in 1.0.112, for plugin and project skills, in every approval mode (retested 2026-11-18; the earlier test found it ignored). In autopilot with allow-all the model once read the skill file and followed it by hand; the guard line (`AGENTS.md`, "Agents") covers that case |
| Hooks and permissions in `.claude/settings.json` | yes | hooks read in a trusted folder; a deny's reason reaches the model only with Claude's JSON reply (below); permissions not read |
| A plugin agent's `tools:` (comma list) | its tool names; a name it has no tool for is skipped while another resolves | Claude's names for read, search, write and agent; `Bash` means only the `bash` tool, absent on Windows (#277): name `execute` too, the alias for both shells. Not `powershell`: Claude Code would grant its PowerShell tool (1.0.129's alias table and GitHub's custom-agent docs; a live run is open) |

Copilot CLI's hooks, tested with a `PreToolUse` hook in `.claude/settings.json` (1.0.112 on Windows, a throwaway repo, one shell command per run):

| Hook | Result |
|---|---|
| Folder not trusted | Repo hooks skipped, with a warning; the command ran. |
| `"shell": "bash"`, command `bash hook.sh` | `shell` is ignored: `bash` came from PATH, on the test machine WSL's, with no distro. The hook failed and the call was denied as "hook errored". |
| Git Bash named explicitly, hook exits 2 | The hook ran, but the wrapping shell turned exit 2 into exit 1: denied only as an error. |
| The same, exit code passed through | Denied, "hook exited with code 2"; the hook's stderr reason doesn't reach the model. |
| Exit 0 with Claude's JSON (`hookSpecificOutput.permissionDecision: "deny"` and a reason) | Denied, and the reason reaches the model. |
| Exit 0, no output | The command ran. |

Also seen: the input has Claude's field names (`hook_event_name`, `session_id`, `cwd`, `tool_use_id`, `tool_name`, `tool_input`), and a PowerShell command arrives as `tool_name: "Bash"`; the main session sends no `agent_id`; a hook that errors denies the call even without `onFailure: "block"` (fail-closed). So a guard hook for both agents needs the JSON deny reply rather than exit 2 alone, Git Bash named explicitly on Windows, and a trusted folder. The Linux results, subagents included, are in the next table.

The wiki plugin in both clients, from the first Copilot spike (`tests/live/results.md`): Copilot CLI 1.0.112 and Claude Code 2.1.326 on Linux, 2026-11-17, both with `claude-sonnet-5.5` (Copilot also with `gpt-6.1-sol`, for its patch tool), in a disposable container (`tests/live/`) with a capture hook beside the real guard. The container has none of the dev tools and stays outside `uv.lock`: the repo's own tests and lint are not run there (with tools installed by hand, `WIKI_TOOLS_DEV_VENV=off` runs them from PATH). The payloads, normalized, are in `tests/fixtures/clients/` (the Copilot PreToolUse payloads run as guard fixtures, `tests/fixtures/guard/*-copilot-*`, with the parity test in `tests/test_guard_parity.py`), one line per run in `tests/live/results.md`. Copilot CLI 1.0.113 reviewed it; rows marked "(review)" come from that review and Copilot's docs, not from a run. Windows was not part of it.

| | Claude Code | Copilot CLI |
|---|---|---|
| Discovery (`--plugin-dir`) | 8 skills as `wiki:<name>`, 2 agents, all hook events | 7 skills, named without `wiki:`: `research` is rejected (its description's `mode: research` is invalid YAML; quoted since #145); agents load, `effort:` ignored with a warning. 1.0.117 on Windows (2026-11-28) names plugin skills `<plugin>:<skill>` |
| Activation from the wiki's `.claude/settings.json` (`enabledPlugins`, `extraKnownMarketplaces` with a directory source) | only once the marketplace is registered for the user (`claude plugin marketplace add`); in `-p` the project file alone loads nothing | the project file alone, in a trusted folder. `-p` in a folder not saved as trusted: the plugin silently doesn't load, no hooks, no warning; an interactive start asks, and No exits (review). `--plugin-dir` hooks run without trust |
| Unrelated folder, wiki-tools itself | no plugin hooks | no plugin hooks |
| Plugin files; plugin data | the directory itself; `~/.claude/plugins/data/<plugin>-<marketplace>` | the directory itself; `~/.copilot/plugin-data/<marketplace>/<plugin>` (`--plugin-dir`: `_direct/<hash>`) |
| Hook environment | `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CLAUDE_PROJECT_DIR`; command run by `/bin/sh -c` (dash) | the same three, plus `COPILOT_PLUGIN_ROOT`, `COPILOT_PLUGIN_DATA`, `COPILOT_PROJECT_DIR`, `PLUGIN_ROOT`, `COPILOT_HOOK_DIR`, `COPILOT_CLI=1`; command run by bash |
| Tool names in hooks | `Bash`, `Read`, `Grep`, `Glob`, `Write`, `Edit`, `Agent`, `Skill` | the same names for its bash, view, grep, glob, create, edit, apply_patch and task tools; also `skill`, `stop_bash`, `tool_search_tool`. `read_bash` fires no hook; on Windows `read_powershell` and `list_powershell` fired PreToolUse while a backgrounded command ran (a live denial, #304); `write_bash` (input to a running shell) isn't offered, neither in `-p` nor in an interactive autopilot session (the model's tool search found none); `task_complete` (autopilot's end) fires PreToolUse. Also `list_bash`, `web_fetch`, `web_search`, `sql`, `store_memory`, `ask_user`, `read_agent`/`write_agent`, `task_complete` and MCP tools as `<server>-<tool>`. One MCP call fires PreToolUse first, then `preMcpToolCall` (`serverName`, `toolName`) and `permissionRequest` (`<server>/<tool>`, also under `--allow-all`), their order varied; under `-p --autopilot --allow-all` only PreToolUse's deny, and `permissionRequest`'s exit 2, are honoured (1.0.117 on Windows, 2026-11-29, `tests/live/results.md`; interactively too, 2026-11-30) |
| `tool_input` fields | `file_path`; Write `content`; Edit `old_string`/`new_string`; Grep `path` | `path`; Write `file_text`; Edit `old_str`/`new_str`; Grep and Glob `paths`, a string or a list. A multi-file patch arrives as `Edit` with `tool_input` a string (the patch, absolute paths; Add, Update and Move seen), before Copilot parses it. Async shell: `mode: "async"`, `shellId` |
| Today's guard on those | as designed | every Write and Edit refused: "Write call without file_path" (fail closed). Grep and Glob `paths` into a source only subagents may read (`agent_only`) **passed** from the main session, where Claude's `path` is refused. The guard after #24 (every tool checked, unknown names refused) also refuses Copilot's `skill`, `stop_bash` and `tool_search_tool`, and its patch as unparseable (run against the recorded payloads). Since phase 1a (2026-11-30) the guard reads Copilot's spellings and patch, checks `paths`, and lets `skill`, `stop_bash` and `tool_search_tool` pass, and `task_complete` since an unattended ingest under `--autopilot` could not end without it (2026-12-02); its background-shell read, list and stop tools since #304; since #311 every tool the guard doesn't classify passes to the client's own policy but `hookjson.DENIED`'s (`write_bash`, `write_powershell`, `sql`, and Copilot's own `view`, `create`, `apply_patch`, `str_replace_editor`), other spellings of the tools it checks (`bash`, `edit`), and Copilot's unopened MCP names |
| Several hooks on one call | run in parallel | run one after another, in order; the first deny stops the rest |
| Subagents | no `agent_id` in the main session; a child's calls carry `agent_id`, `agent_type` | the same (a synchronous child; background and nested not tried), plus `parent_agent_id`, and the child's `session_id` is its `agent_id`. SubagentStart is camelCase (`sessionId`, `transcriptPath`, `agentName`) without `hook_event_name` |
| Hook exits 2 (the command allowed by `--allowedTools`/`--allow-tool`) | denied; stderr reaches the model | denied; the reason doesn't reach the model |
| Hook exits 1, or its script exits 127 (a missing hook interpreter not tried) | **the command runs** | denied ("hook errored") |
| Claude's JSON deny | denied; the reason reaches the model | the same |
| Hook timeout (killed at its `timeout`) | **the command runs**; with `onFailure: "block"` denied | **the command runs**, `onFailure: "block"` or not |
| JSON deny of a subagent's call | denied; the reason reaches the model | the same |
| `--autopilot --allow-all` | | the plugin's hooks still run: the real guard refused `git push` and a write to `.claude/settings.json`, main session and subagent; refs and file unchanged |
| `--assisted-approval` (a safety judge approves instead of asking) | | the guard still refuses first, and the judge doesn't overrule it. Without the guard, the judge approved `git push`, a write to `.claude/settings.json` and a write into a source root, and refused a harmless wiki page; no extra premium requests, about 5 s per judged call (`-p`, `tests/live/results.md`) |
| SessionStart context | plain stdout, or `hookSpecificOutput.additionalContext` | only a top-level `additionalContext`. One JSON object with both keys works in both |
| Resume | SessionStart again (`source: resume`); old context stays in the history | SessionStart again (`source: resume`), `startup`-matcher hooks too (whether matchers are ignored or mapped is open; a new session's `source` is `new`, Claude's `startup`); the new context replaces the old. `--resume` refuses `--trust-folder` |
| Compaction | PreCompact, then SessionStart (`source: compact`) (`/compact`; automatic not tried) | PreCompact, no SessionStart; the SessionStart context survived two automatic compactions |
| Skill bodies | `` !`cmd` `` runs, `${CLAUDE_PLUGIN_ROOT}` filled in (since 1c the skills use neither; they name `{wiki}` and `{plugin}`, filled in from the session context) | loaded as written: no `` !`cmd` ``, no substitution (the model found the scripts from the skill's own path). `allowed-tools` ignored, not an error: the wrapper still asks |
| Cost per tool call | capture hook ~7 ms, guard 20-33 ms | the same per hook, added up (serial) |
| Reliability | | 5 of about 45 starts crashed before any hook (4 SIGSEGV, 1 "Failed to load package index"); rerun, once by `run.sh`, the others by hand |

On Windows (Copilot CLI 1.0.113 from PowerShell, the same day, plan step 1.7): the agent's shell is PowerShell (tool `powershell`, sent to hooks as `Bash`), and plugin hook commands run in PowerShell too; `"shell": "bash"` and `COPILOT_BASH_PATH` change neither, and a command starting with `bash` gets WSL's `bash.exe` from PATH. So today's guard hook, written in bash, fails to parse and Copilot refuses every tool call there. A hook's `powershell` field, which Copilot runs instead of `command`, can start Git Bash by its path (about 340 ms per hook). `COPILOT_GITHUB_TOKEN` doesn't reach the agent's shell. With Copilot CLI 1.0.117 and Claude Code 2.1.332 (the plan's spike, 2026-11-29): the agent shell is pwsh 7.7 whether Copilot was started from Git Bash, pwsh or Windows PowerShell, and a child's UTF-8 output arrives intact; in `-p`, a hook's JSON `allow` let a call run that the permission system otherwise refused, with no `permissionRequest` (interactive prompting not tested); Claude validates the `powershell` field and runs `command`.

Also seen: a claude.ai login applies its organization's synced plugins and settings even to a fresh configuration folder; Copilot connects its GitHub MCP server by default, whose tool calls the spike didn't exercise.

The plugin is one set of files for both clients (`docs/adr.md`, 23), so a new plugin file is written for both:

- **Hooks:** each has a `command` line (bash: Claude everywhere, Copilot on Linux) and a `powershell` line (Copilot on Windows) with the same arguments ("Tests", "The hooks' own boundary").
- **Session context:** each part is one JSON object with the same text under both clients' keys; the first opens with the guard's marker, the plugin's folder and the `{wiki}` line. `tests/test_session_start.py` checks it.
- **Skills and agents** name the plugin as `{plugin}` and its call as `{wiki}`, never by a variable only one client fills in or a fixed path.
- **A deny that must hold in both clients** is one the guard enforces: Copilot reads none of Claude's settings rules (`docs/guard.md`, "Source denies" and "Settings denies").

Not taken: start commands for a wiki session (`docs/adr.md`, 21). They were built, with a check before the start and a live test that the guard refuses a call, and removed: about 2,000 lines, and a profile function and an environment variable on each machine, all for unattended Copilot runs. Every start, Claude Code's with `--dangerously-skip-permissions` included, relies on the guard's marker and canary in the session (`docs/guard.md`, "How the guard works").

Why `wiki.py copilot-allows` works as it does (what it does: `docs/setup.md`, "Copilot only", step 6):

- The user runs it in a terminal, not a hook or the session: Copilot's `permissions-config.json` is protected from the session, so the command refuses to run inside one.
- MCP approvals come from the bindings, not from the settings' `mcp__` lines: an `@copilot` item gives no Claude rule, and a plugin reader's Claude name (`mcp__plugin_x_x__<tool>`) would split into a wrong server name.
- `Read(…)` never becomes an allowed directory: Copilot has no approval for reading or writing one path, and beside the bare `write` approval a wiki soon holds, a saved folder would be wider than the rule. The price is one prompt per session.
- Copilot needn't be closed: it rereads the file before it writes and keeps outside edits (`tests/live/results.md`, "Spike S").
- The file's format is undocumented, so one of another shape is refused, nothing written. `wiki-check` reports missing approvals, or a file it can't compare, as INFO: lost approvals cost prompts, not protection.

What was checked live per source (`tests/live/results.md`; the dates are there):

| Source | Copilot CLI | Claude Code |
|---|---|---|
| `jira`, `ms-teams`, `onenote`, `proton-files`, `codebase` | Windows: bound and ingested (`codebase`: researched) | a regression run each |
| `google-drive`, on Google's server | Windows: ingested on the binding made in Claude Code; Linux: ingest and downloads | Windows and Linux: bound, ingested, downloads |
| `gmail`, on Google's server | Windows: bound and ingested | Linux: ingested; Windows not run |

Accepted as they are: Work IQ's file limits in Copilot (nothing over 4 MB, small files that come back inline skipped); Copilot CLI on Linux not checked per source, but for Drive and Gmail's sign-in, search and paging. Not seen: in Copilot on Windows, a Drive file fetched and its download decoded; Drive's **read file** on Google's server; Gmail through the claude.ai connector, since its contract became tool-neutral, with an attachment, an HTML-only mail or a thread saved to a file.

**At each client upgrade** (Claude Code or Copilot CLI, when the live tests run, `tests/live/`): the guard lets every tool it doesn't classify pass to the client's own policy, which may not ask (`docs/guard.md`, "Built-in tools"), so list the new version's built-in tools as hooks see them (a live session's PreToolUse payloads; Copilot's tool list) and compare them with `docs/guard.md`, "Built-in tools". Check that Copilot still sends Claude's names (`Bash`, `Read`, `Write`, `Edit`, `Grep`, `Glob`) for its bash, powershell, view, create, edit, apply_patch, grep and glob tools: the guard refuses their own names (`DENIED`, other spellings), so a release that stops renaming them is refused, not passed; record the new payloads. A new one that runs commands, writes files, pushes, or starts an unguarded session or delegation goes on `hookjson.DENIED` with its reason, a recorded payload in `tests/fixtures/clients/` and a refused guard fixture; one that reads files is named under "Known gaps" (it bypasses `agent_only`) until the guard classifies it.

With Copilot CLI:
- Trust the folder when asked; in this repo don't use `--allow-all`/`--yolo` (the wikis' Copilot setup is in the plan), and never `--enable-all-github-mcp-tools` here: the built-in GitHub MCP server is read-only by default, and its write tools would commit on GitHub, past the push hook. The same goes for `/delegate`.
- `/instructions` shows the instruction files it loaded, `/skills list` the skills.

## Cloud sessions

How they are set up: `docs/setup.md`, "Cloud sessions". The other ways, not taken:

**For the cloud setting** ([decision 25](adr.md)):

- **On by default:** cloud use by accident, and cloud-name rules in every wiki.
- **Read from the working tree:** a session could change it more easily, and local output would differ from what the cloud enforces.
- **The guard refusing:** it would have to know the surface, and can't tell wiki work from the setup's checks.
- **A hook in each wiki:** it can't name the plugin's folder, which differs per machine, and Copilot wouldn't run it.
- **A key in `.claude/settings.json` or its `env`:** Claude Code's own file, the wrong shape for a feature flag.
- **A list of allowed wikis in the environment:** it is outside the wiki's history and review, and matched against an `origin` a session can change. It is also no help for what `sources settings` prints locally.

**For bringing the plugin to the cloud** ([decision 20](adr.md)):

- **Server-managed settings:** a personal wiki has no organisation.
- **`claude plugin marketplace add` in the setup script:** it worked in a trial and was not taken further, since the guard refuses commands naming `.claude/plugins`. The call form passes there now, but the self-update follows only a git clone.
- **GitHub Copilot's cloud agent:** its docs speak against plugin hooks running in its sandbox, and a hook that times out lets the call through. It has no manual-only skills and no Gmail or Drive connectors.

**For the plugin's self-update** ([decision 19](adr.md)):

- **A copy of the plugin refreshed from the clone:** about three times the code, for what a fast-forward does.
- **A commit pinned in each environment:** a manual step per release and environment, for a plugin that changes often.
- **Following another branch:** dropped for now.
- **A hook in each wiki:** upkeep per wiki, and a project hook would write outside the wiki.
- **A check on every tool call:** a network call would slow and destabilise each one, and swap files under a running session.

**For OneNote in a routine** ([decision 24](adr.md)):

- **GitHub Actions with the state in `actions/cache`:** a second cloud runtime, more setup, a credential in a cache.
- **A script with OIDC and Azure Key Vault:** an Azure subscription and four resources.
- **A token broker you host:** later (`docs/roadmap.md`).
- **Its state in a top-level `state/` folder:** it isn't content, so every unattended save would wait on a holding branch.
- **Its state in `.claude/sources/state/`:** protected, so a session can't write it.

## Tests

Each case is tested at the lowest layer that can show it (`docs/adr.md`, 6); fakes and mocks push it down, real code first, then fakes, then mocks.
- **Unit:** one function or class, called with plain values: a pure module, a command's model. A pure module's own test file uses no `tmp_path`, `monkeypatch`, `subprocess` or `call_main` (`tests/test_structure.py`).
- **Functional:** what a user does, a command or hook through its `main(argv)`, in-process, on a scratch wiki with fakes; one test per case, so a failure names it. A command not yet split into model and controller keeps its cases here; they move down when it is split. A case that one function taking plain values decides may already call that function, if a kept case through `main` fails when the call to it is broken: break the call and see it. This saves the setup, mostly git.
- **End to end:** the full flow through real processes, a few chosen cases per boundary (below). Scripts still in bash (`run-wrapper.sh`, a wiki's local `.sh` wrappers) have no `main` and are tested here in full.
- **Live checks,** a real agent session with a model, are not tests: they run by hand (`tests/live/`), with their results in `tests/live/results.md`.

A new test goes in the lowest of these; an end-to-end one says which boundary risk it covers.

The tests are pytest modules (`tests/test_*.py`, helpers in `tests/conftest.py`, `tests/codebase_story.py` for the codebase modules and `tests/save_wiki.py` for the save modules and others that need a wiki with a remote). They never call a real source CLI or account; they use fakes in `tests/sources/<type>/`. Before anything runs, the codebase story checks that the fake `gh` is the one the wrappers' own lookup (`shutil.which`) finds on its `PATH`, and aborts the run otherwise. Save's git calls are counted in the behaviour tests that already run each form, on their in-process save (`save_wiki.py`'s `calls` fixture, `counted` and `check`, check names `save/git-calls-*`), not in a module of their own. Recorded outputs (`tests/fixtures/*/*.out`) are compared byte for byte and rewritten with `bash tests/run-tests.sh --record`; review the diff.

- **One module per worker.** Most modules run one ordered story in a module-scoped fixture, so pytest-xdist hands out whole modules (`--dist loadfile`) and the slowest one bounds the run: split one that grows past the others, as `test_codebase*.py`. Print debugging and `--pdb` need `-n 0`. CI lists each module's time but checks no limit, since its runners differ by a factor of two.
- **Process starts are the cost, above all git's on Windows.** `conftest.py` saves them for every test: `git init` and `cloud_on`'s first commit are copied from one made per worker, git's background maintenance is off, and `sourcelib.toplevel` and `guard.git_top` read the folders themselves where the answer is certain and ask git otherwise. Each module has a ceiling on its process starts (`tests/process_starts.py`; 60 for one not listed), and a run over it fails and names the module: first look for a cheaper test, then raise the ceiling and say why in the pull request. A test about those two functions, or one that counts git calls, takes the `real_git` fixture. A test that needs Windows' 8.3 names takes its folder from `short_names_tmp`: CI's test folder is on a drive that makes none.
- **The boundary, a few chosen cases.** `--e2e` and the end-to-end tests check only the process boundary, with a few cases per script, each with a one-line reason: success, a refusal and its exit code (the guard's: exit 0 and the JSON deny on stdout; its failures exit 2), the stdout/stderr split, quoting and non-ASCII text, Windows and Git Bash specifics. A test is made a boundary case with `@pytest.mark.boundary("<area>/boundary-<name>", "<the risk it covers>")`: it runs twice in both modes, in-process and with `cli` (or the module's own runner, through `boundary_run()`) going through the call form, with the same assertions; it must not be parametrized. Where the cases are steps of a recorded sequence or data files (the lint edge sequence, the guard's fixtures run through `hooks.json`'s command in `tests/test_guard.py`, the installer, `file-snapshot`), the module names them in a `BOUNDARY` list with the reasons and runs them with `cli(..., launcher=True)`. Every other case runs in-process in both modes. Only save's and sources' chosen cases still cross the boundary under `--e2e` alone (`launcher="e2e"`).
- **The process matrix under `--e2e`.** A plain run takes one chosen case of each process matrix; the rest is marked `@pytest.mark.e2e_only("<why>")` (a test or a parameter) and is deselected without `--e2e` (the summary counts it), so it runs in CI's e2e jobs and before a commit that needs `--e2e`: the hook lines under the shells their hosts don't use, the call form's sweeps, a real timeout. A test that loops over a matrix itself takes the `e2e` fixture. Cases that only read a tree (the guard wiki, a placed plugin) share one copy per module (`gw_read`, `dw_read`; `gw_read(True)` with a git repository, as `tests/test_guard_header.py` takes it): a copy per case costs the copy and the first reads of new files, slow on Windows, for nothing the case changes; a test that writes into the wiki takes its own (`gw`). A real wait is shortened by a test seam where the script has one: `WIKI_CLOUD_UPDATE_TEST_TIMEOUT` (one or two digits, below the 15 s default; it can only shorten the fetch limit) lets the e2e fetch-timeout case wait 2 s; `conftest.py` drops it, like `WIKI_SAVE_TEST_FILE_URLS`, from the environment every other test sees.
- **The hooks' own boundary.** `tests/test_hooks_json.py` checks `hooks.json`'s shape in-process (every hook has `command` and `powershell`, both starting `wiki.py` with the same arguments; the tails; the explicit guard timeout), with check ids `hooks-json/*`. `tests/test_hooks_e2e.py` runs the `command` line under sh, dash and bash (Linux) and Git Bash's sh, bash and dash (Windows), and the `powershell` line under pwsh (Windows; Linux when on PATH) and `powershell.exe` (Windows); a plain run takes the shell each line's host runs it in (Git Bash's bash on Windows, sh on Linux; pwsh), the others are `e2e_only`: `ls` passed, a call-form `allow`, an ask and a deny with non-ASCII text, a SessionStart part's bytes equal to the in-process output, a missing Python exits 2 with its message, an old Python gets the JSON deny, one case per platform with the real `py -3` / `python3`. The tests' Python reaches the hook lines through the `hook_python` fixture in `conftest.py`: a shim folder first on `PATH`, passed with `env=` to hook runs only, never session-wide, with `python3` (sh, Linux), `py` (sh, Git Bash) and `py.cmd` (pwsh, `powershell.exe`), each dropping `-3` and running `sys.executable`; an old mode runs it with `sys.version_info` set to 3.9. `tests/test_hooks_skew.py` is the skew test above. `tests/test_call_form.py` runs the grammar's units and a list of counterexamples through the real shells (bash, Git Bash, pwsh) against a temp echo plugin, and asserts the shell's argv equals the parser's (counterexamples carry the shells they diverge on); with `--e2e` also every accepted call-form fixture, M1's generated texts and the slash texts. Many cases share one shell call; a failure still names its case, and a missing one fails.
- **Phase 1c's modules.** `tests/test_install_terminal.py` (`wiki.py install-source-file` in Python, in-process, one pwsh case end to end); `tests/test_local_folder.py` (`sources/local-folder/read.py`, loaded from its file in-process, and through `wiki.main(["run", ...])`); `tests/test_guard_canary.py` (the canary's refusal in every form, with no side effect) and `tests/test_guard_header.py` (the guard accepts the `{wiki}` line as the context prints it, awkward folder names and 8.3 on Windows); `tests/test_session_start.py` covers the JSON and the header.

## Personal data

The repo is public, and a push to a public repo can't be taken back: a PR's commits stay reachable after the branch is deleted, squashed or force-pushed, and only GitHub Support can purge them. So nothing personal may reach a commit, a branch name, a tag or a PR's title and description: real names and emails, employer and work details, addresses and place names, hostnames and user folders, third parties, real file names from personal accounts, real names of personal wikis. Test data uses made-up names and reserved domains (`example.com`, `.invalid`, `/home/u`).

`scripts/pii-check.sh` finds them in three places:
- **`.githooks/pre-push`**, the first line: every commit, ref name and tag being pushed. Switched on per clone with `git config core.hooksPath .githooks`; never bypassed with `--no-verify`. It only runs where it is switched on: not in the GitHub web UI, nor in a fresh clone (an agent's cloud session included) until the line above has run.
- **CI** (`.github/workflows/pii.yml`): a PR's commits, title, description and branch name; and the commit GitHub creates on `main` at the merge (detection only).
- **The Claude review**, advisory, for what patterns miss.

Nothing scans issues and comments: check such a text yourself before posting it (below). GitHub's secret scanning and push protection are on, for keys and tokens.

The check's rules: committed general patterns (emails other than GitHub noreply, `noreply@anthropic.com` and test domains; user folders; private hostnames; Claude session links), and a private denylist of known terms that is never committed: `~/.config/wiki-tools/pii-denylist.txt` locally (one term per line, `#` comments; the master copy is kept outside the repo), the secret `PII_DENYLIST` in CI, where a missing denylist fails the check. Without the local file (a cloud session) the hook says so and checks the patterns only; CI still checks both. Matching ignores case, the Danish letters' spellings and separators between words. A hit names the place and the rule or denylist entry number, never the text.

Commit identities must be GitHub noreply addresses (`git config user.email <id>+<user>@users.noreply.github.com`); the only other emails allowed in commits are `noreply@anthropic.com` (Claude's `Co-Authored-By`) and `noreply@github.com` (GitHub's merges). Copilot CLI's trailer uses a GitHub noreply address, so it passes. Commits and PRs carry no `Claude-Session:` trailer.

On a hit: fix the commit (`git commit --amend`, or `git rebase -i` for an older one) and push again. A hit that already reached GitHub: tell the owner; don't push a "fix" on top, which leaves the original in the PR.

```bash
bash scripts/pii-check.sh tree                 # every file of HEAD
bash scripts/pii-check.sh range main..HEAD     # the branch's commits
printf '%s\n' 'some text' | bash scripts/pii-check.sh text sample   # a text, e.g. before posting it
```
