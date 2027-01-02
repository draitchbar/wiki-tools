# Development

How to set up a clone, make a change, test it and send it. How wiki-tools is built: [architecture.md](architecture.md). Who may contribute and the ground rules: [`CONTRIBUTING.md`](../../CONTRIBUTING.md).

**Contents**
- [First-time setup](#first-time-setup)
- [Making a change](#making-a-change)
  - [Changing a script](#changing-a-script)
  - [Changing the hooks](#changing-the-hooks)
- [Principles](#principles)
- [Tests](#tests)
- [Lint](#lint)
- [Dev environment](#dev-environment)
- [Running the plugin from a clone](#running-the-plugin-from-a-clone)
- [Pull requests and CI](#pull-requests-and-ci)
- [Decisions and docs](#decisions-and-docs)
  - [Recording a decision](#recording-a-decision)
  - [Writing a docs page](#writing-a-docs-page)
- [Coding agents](#coding-agents)
- [Personal data](#personal-data)

## First-time setup

You need git, Python 3.11 or later and uv ([Dev environment](#dev-environment) has the versions).

1. Clone the repository.
2. Switch on the personal-data check, once per clone ([Personal data](#personal-data)):
   ```bash
   git config core.hooksPath .githooks
   ```
3. Install the dev tools, once per clone and per worktree:
   ```bash
   uv sync --locked
   ```
4. Check that all is well:
   ```bash
   bash tests/run-tests.sh
   ```

Work in an agent session opened in the clone, Claude Code or Copilot CLI ([Coding agents](#coding-agents)), or without one. The `wiki` plugin isn't enabled here, so its guard doesn't get in the way.

## Making a change

1. **Work on a branch.**
2. **Write the change with its test.** Every change to a script, a hook or a wrapper has one ([Tests](#tests)).
3. **Update the docs** it makes wrong, and record a decision if it sets a new rule ([Decisions and docs](#decisions-and-docs)).
4. **Run the checks:**

   | Command | When |
   |---|---|
   | `bash tests/run-tests.sh` | always |
   | `bash tests/run-tests.sh --e2e` | also when you changed a launcher or another `.sh` file, `hooks.json`, the call form, or `wiki_context.py` or its protocol loop |
   | `bash scripts/dev-lint.sh` | always |

   While you work, `bash tests/run-tests.sh -k guard -x` runs a selection. The modules run in parallel; `-n 0` runs them one after another.
5. **Commit, push the branch and open a pull request** ([Pull requests and CI](#pull-requests-and-ci)).
6. **After the merge,** on each machine: `git pull`, then start a new wiki session or run `/reload-plugins`.

### Changing a script

The plugin's scripts and hooks are commands of `plugins/wiki/scripts/wiki.py` (the table is its docstring), which calls the modules' `main(argv)` in-process; there are no `.sh` launchers. `wiki.py run <type> <wrapper> <args>` starts a contract's wrapper: a `.sh` through `run-wrapper.sh` (its path and arguments NUL-separated on stdin, so Git Bash neither globs nor converts them; **the wrapper's own stdin is then empty**), a `.py` as a subprocess `-I -S -X utf8` that **inherits stdin** (never imported). `wiki.py run` sets `WIKI_PLUGIN_SCRIPTS` (the plugin's scripts folder, where `wrapperlib.py` is) for every wrapper, `.py` or `.sh`. `ocr`, `decode-download` and `install-source-file` are Python modules.

### Changing the hooks

**`hooks.json` and the scripts it launches move apart in the cloud.** A cloud session updates the plugin's files at its start but runs the snapshot's `hooks.json`, read before the update, until the environment's snapshot is rebuilt (up to about seven days; `docs/adr.md`, 19). So a change to `hooks.json` must keep working with the previous `hooks.json`'s launch lines for a week: a script it launches keeps its name, arguments and output contract, or the old line still finds something that works. The guard fails closed, so a mismatch there blocks calls; it never leaves a session unguarded. Since phase 1b the hooks start `wiki.py`. The scripts the lines before it ran (`schema.sh`, `cloud-update.sh`, `sync-status.sh`) are gone since 2026-12-04, so those SessionStart lines fail (open); the old guard line reaches `py-launch.sh`, a tombstone that refuses every call (exit 2), so a snapshot that old is rebuilt (`plugins/wiki/cloud/SETUP.md`). `tests/test_hooks_skew.py` keeps that guard line as a literal constant (`OLD_HOOK_LINES` in `conftest.py`) and runs it against the tombstone.

A hook, skill or agent file is written for both clients: [clients.md](clients.md#writing-a-file-for-both-clients).

## Principles

How the code is built. Why: `docs/adr.md`, 16, 22, 28-30 and 34. Each with a place that does it and one that doesn't yet; code like the second changes when you touch it.

| Principle | Good | Not yet |
|---|---|---|
| **Single responsibility:** gather what changes for the same reason | `merge_rules.py` holds the rules, `save/merge.py` the git calls around them | `wiki_settings.py` reads the `cloud` setting and also holds a git runner and the wording about cloud names |
| **Separation of concerns:** folders, imports going down (`docs/dev/architecture.md`, "Code folders") | `sources/` imports `shared/`, never the reverse | `sources.py`'s `op_check_settings` checks, words and prints its report in one function |
| **DRY:** one home per piece of knowledge | `contract.plugin_arg` parses `--plugin` for every command | the same helper is `_code` in `ontology.py` and `code` in `ontology/check_view.py` |
| **Model, controller, view** | `query.find` returns what it found, `query_view.found` makes it text, `main` writes it | `install_source.check` gathers its findings as report text, bullets included |
| **Functional by default:** new values, I/O at the edges | `merge_rules.resolve` takes the file and both sides as bytes and returns the result | `permissions.settings_check` reads the settings files itself, among its checks |
| **An expected outcome is a return value** | `ontology.load` returns `None` for a wiki without an `ontology.md` | `save.py` raises `Conflict` for a merge with conflicts |
| **Names before comments** | `# -I leaves this folder off sys.path.` says what no name can | `sourcelib._b`, a line of output as bytes |

Comprehensions, higher-order functions and method chains are for pure transforms. A loop stays when it does I/O, carries state, exits early, reports several different errors, or would become a nested comprehension. In bash, use builtins: each pipeline stage is a process, no script sets `pipefail`, and a piped `while` loses its variables.

What is checked, and what review looks at:

| Principle | Blocks the pull request | Review |
|---|---|---|
| Single responsibility | ruff `C901`, `PLR09xx`; 600 lines a module (`tests/test_code_size.py`) | what changes for the same reason (refactoring review) |
| Separation of concerns | `tests/test_structure.py`: folders; ruff `SLF001` | whether a module's folder is right |
| DRY | `test_no_copies` (`tests/test_shared_helpers.py`) | a helper the change duplicates (refactoring review) |
| Model, controller, view | `tests/test_structure.py`: `model.py`, `view.py`, `*_model.py` and `*_view.py` are pure; in newer modules only `main`, `_main` and `op_*` write output | whether a result is a report; work left in `main` |
| Functional by default | `tests/test_structure.py`: pure modules, module state, changed parameters; ruff `PLW0603`, `PLW2901`, `C4`, `PERF401`, `SIM`, `FURB` | which loops are stateful |
| Exceptions | ruff `TRY201`, `TRY203`, `TRY301`, `BLE001`, `S110`, `S112` | whether an outcome was expected |
| Names before comments | ruff `ERA001`, `N`, `FBT003`; `tests/test_comments.py`: comments and docstrings at most a fifth of a module, no section banners, no history | a comment that restates code; one that excuses a shortcut blocks (code review) |
| Test pyramid | `tests/test_structure.py`: a pure module's own tests are unit tests, in its folder of `tests/scripts/` (a `wiki-context` module's directly in `tests/`); one without a test file is listed | the layer of any other case |
| Refactor what you touch | | what the change leaves behind (refactoring review, and the agent following the pull request) |
| Short decisions, docs that scan | `tests/test_adr_refs.py`, `tests/test_docs.py` | whether a diagram is still right |

**An exception** has a reason where it is listed: a ruff hit a `noqa` on its line; changed state, a changed parameter or output outside the controller an entry in `ALLOWED` (`tests/test_structure.py`), which fails once it is no longer needed. A new module goes in the folder that [layout.md](layout.md#where-a-module-goes) gives it, and on none of the lists for older code: the size ceilings and `ruff.toml`'s `UP031` lists only shrink. To split a module on those lists, first convert its `%` formatting in place and take it off the list, then move the code.

**A comment** passes when it says what the code can't: how Git Bash, PowerShell, git or a client behaves, what an attacker could do, what a caller may rely on. One that explains why our own code is odd ("for now", "rare enough", "maybe a second copy of the module") marks code to fix, or an issue to file. The ceilings in `tests/test_comments.py` follow a module down; a pull request that raises one says why. A guard comment goes only with a change to the code it explains, or once a test shows what it says.

**Rules left out of ruff:** `D` asks for a docstring on every name, against names before comments. `EM` and `TRY003` want messages out of `raise`, but a `Die`'s message is what the user reads. `S603` and `S607` flag starting a process, which the scripts do by design. `PTH` wants `pathlib`; paths here are text, compared and printed as such. `ruff.toml` has the reasons for single rules.

## Tests

Each case is tested at the lowest layer that can show it (`docs/adr.md`, 6); fakes and mocks push it down, real code first, then fakes, then mocks.
- **Unit:** one function or class, called with plain values: a pure module, a command's model. A pure module's own test file uses no `tmp_path`, `monkeypatch`, `subprocess` or `call_main` (`tests/test_structure.py`).
- **Functional:** what a user does, a command or hook through its `main(argv)`, in-process, on a scratch wiki with fakes; one test per case, so a failure names it. A command not yet split into model and controller keeps its cases here; they move down when it is split. A case that one function taking plain values decides may already call that function, if a kept case through `main` fails when the call to it is broken: break the call and see it. This saves the setup, mostly git.
- **End to end:** the full flow through real processes, a few chosen cases per boundary (below). Scripts still in bash (`run-wrapper.sh`, a wiki's local `.sh` wrappers) have no `main` and are tested here in full.
- **Live checks,** a real agent session with a model, are not tests: they run by hand (`tests/live/`), with their results in `tests/live/results.md`.

A new test goes in the lowest of these; an end-to-end one says which boundary risk it covers.

The tests are pytest modules: the plugin's scripts' in `tests/scripts/`, in the folders of `wikiplugin/`, the rest directly in `tests/` ([layout.md](layout.md#where-a-test-module-goes)). Helpers are in `tests/conftest.py`, `tests/codebase_story.py` for the codebase modules, `tests/wiki_context_story.py` for the wiki-context modules (a made-up wiki built by one `git fast-import`, and `FakeSource`, an in-memory stand-in for git that a parity test holds equal to it), `tests/github_prs_story.py` for the github-prs modules (made-up pull requests as GitHub answers them) and `tests/save_wiki.py` for the save modules and others that need a wiki with a remote. A wiki-context test that runs `serve`, `setup`, `check` or `log-summary` points `HOME` and `USERPROFILE` at a temporary folder: the clients' settings and the call log are below it. They never call a real source CLI or account; they use fakes in `tests/sources/<type>/`. Before anything runs, the codebase story checks that the fake `gh` is the one the wrappers' own lookup (`shutil.which`) finds on its `PATH`, and aborts the run otherwise; `tests/test_github_prs_process.py`, the one github-prs module that starts a `gh`, does the same. Save's git calls are counted in the behaviour tests that already run each form, on their in-process save (`save_wiki.py`'s `calls` fixture, `counted` and `check`, check names `save/git-calls-*`), not in a module of their own. Recorded outputs (`tests/fixtures/*/*.out`) are compared byte for byte and rewritten with `bash tests/run-tests.sh --record`; review the diff.

- **One module per worker.** Most modules run one ordered story in a module-scoped fixture, so pytest-xdist hands out whole modules (`--dist loadfile`) and the slowest one bounds the run: split one that grows past the others, as `test_codebase*.py`. Print debugging and `--pdb` need `-n 0`. CI lists each module's time and slowest phase. A test's setup, call or teardown over its module's limit, or a run over its platform's (`tests/time_limits.py`), prints a line and fails nothing: CI's runners differ by a factor of two.
- **Process starts are the cost, above all git's on Windows.** `conftest.py` saves them for every test: `git init` and `cloud_on`'s first commit are copied from one made per worker, git's background maintenance is off, and `sourcelib.toplevel` and `guard.git_top` read the folders themselves where the answer is certain and ask git otherwise. Each module has a ceiling on its process starts (`tests/process_starts.py`; 60 for one not listed), and a run over it fails and names the module: first look for a cheaper test, then raise the ceiling and say why in the pull request. A test about those two functions, or one that counts git calls, takes the `real_git` fixture. A test that needs Windows' 8.3 names takes its folder from `short_names_tmp`: CI's test folder is on a drive that makes none.
- **The boundary, a few chosen cases.** `--e2e` and the end-to-end tests check only the process boundary, with a few cases per script, each with a one-line reason: success, a refusal and its exit code (the guard's: exit 0 and the JSON deny on stdout; its failures exit 2), the stdout/stderr split, quoting and non-ASCII text, Windows and Git Bash specifics. A test is made a boundary case with `@pytest.mark.boundary("<area>/boundary-<name>", "<the risk it covers>")`: it runs twice in both modes, in-process and with `cli` (or the module's own runner, through `boundary_run()`) going through the call form, with the same assertions; it must not be parametrized. Where the cases are steps of a recorded sequence or data files (the lint edge sequence, the guard's fixtures run through `hooks.json`'s command in `tests/scripts/guard/test_guard.py`, the installer, `file-snapshot`), the module names them in a `BOUNDARY` list with the reasons and runs them with `cli(..., launcher=True)`. Every other case runs in-process in both modes. Only save's and sources' chosen cases still cross the boundary under `--e2e` alone (`launcher="e2e"`).
- **The process matrix under `--e2e`.** A plain run takes one chosen case of each process matrix; the rest is marked `@pytest.mark.e2e_only("<why>")` (a test or a parameter) and is deselected without `--e2e` (the summary counts it), so it runs in CI's e2e jobs and before a commit that needs `--e2e`: the hook lines under the shells their hosts don't use, the call form's sweeps, a real timeout. A test that loops over a matrix itself takes the `e2e` fixture. Cases that only read a tree (the guard wiki, a placed plugin) share one copy per module (`gw_read`, `dw_read`; `gw_read(True)` with a git repository, as `tests/scripts/guard/test_guard_header.py` takes it): a copy per case costs the copy and the first reads of new files, slow on Windows, for nothing the case changes; a test that writes into the wiki takes its own (`gw`). A real wait is shortened by a test seam where the script has one: `WIKI_CLOUD_UPDATE_TEST_TIMEOUT` (one or two digits, below the 15 s default; it can only shorten the fetch limit) lets the e2e fetch-timeout case wait 2 s; `conftest.py` drops it, like `WIKI_SAVE_TEST_FILE_URLS`, from the environment every other test sees.
- **The hooks' own boundary.** `tests/test_hooks_json.py` checks `hooks.json`'s shape in-process (every hook has `command` and `powershell`, both starting `wiki.py` with the same arguments; the tails; the explicit guard timeout), with check ids `hooks-json/*`. `tests/test_hooks_e2e.py` runs the `command` line under sh, dash and bash (Linux) and Git Bash's sh, bash and dash (Windows), and the `powershell` line under pwsh (Windows; Linux when on PATH) and `powershell.exe` (Windows); a plain run takes the shell each line's host runs it in (Git Bash's bash on Windows, sh on Linux; pwsh), the others are `e2e_only`: `ls` passed, a call-form `allow`, an ask and a deny with non-ASCII text, a SessionStart part's bytes equal to the in-process output, a missing Python exits 2 with its message, an old Python gets the JSON deny, one case per platform with the real `py -3` / `python3`. The tests' Python reaches the hook lines through the `hook_python` fixture in `conftest.py`: a shim folder first on `PATH`, passed with `env=` to hook runs only, never session-wide, with `python3` (sh, Linux), `py` (sh, Git Bash) and `py.cmd` (pwsh, `powershell.exe`), each dropping `-3` and running `sys.executable`; an old mode runs it with `sys.version_info` set to 3.9. `tests/test_hooks_skew.py` is the skew test above. `tests/scripts/guard/test_call_form.py` runs the grammar's units and a list of counterexamples through the real shells (bash, Git Bash, pwsh) against a temp echo plugin, and asserts the shell's argv equals the parser's (counterexamples carry the shells they diverge on); with `--e2e` also every accepted call-form fixture, M1's generated texts and the slash texts. Many cases share one shell call; a failure still names its case, and a missing one fails.
- **Phase 1c's modules.** `tests/scripts/sources/test_install_terminal.py` (`wiki.py install-source-file` in Python, in-process, one pwsh case end to end); `tests/test_local_folder.py` (`sources/local-folder/read.py`, loaded from its file in-process, and through `wiki.main(["run", ...])`); `tests/scripts/guard/test_guard_canary.py` (the canary's refusal in every form, with no side effect) and `tests/scripts/guard/test_guard_header.py` (the guard accepts the `{wiki}` line as the context prints it, awkward folder names and 8.3 on Windows); `tests/scripts/session/test_session_start.py` covers the JSON and the header.
- **Guard fixtures.** A guard case can be a guard fixture in `tests/fixtures/<push|guard>/<pass|allow|block|ask>-<case>.json` (with a `.msg` beside it for the exact message): `pass` expects exit 0 and no output, `allow` exit 0 and the JSON `allow` reply (only a valid `wiki.py` call in the call form gets one), `block` exit 0 and the JSON `deny` reply on stdout, `ask` exit 0 and the `ask` reply, each with nothing on stderr; the `.msg` is the reply's reason (`docs/dev/guard-internals.md`, "How the guard works"). The `*-wiki-*` fixtures (the call form) run in a git-initialised copy of `tests/guard-wiki`, since the guard wants the call's working folder inside the wiki.

## Lint

```bash
bash scripts/dev-lint.sh
```

It must be clean before you commit. It runs what CI's lint job runs, each step even after one fails, and names the failed ones at the end: `ruff check .` (Python, `ruff.toml`; for the tests the shorter list in `tests/ruff.toml`), `mypy` (Python types, `mypy.ini`), `shellcheck -S warning` on every tracked `*.sh` (`.shellcheckrc`), and no CRLF in any committed file (`git ls-files --eol`, so a Windows checkout's `core.autocrlf` doesn't count). The tools come from `.venv` ("Dev environment", below). mypy runs from the repo root and checks every module in the folders `mypy.ini` names (`plugins/wiki/scripts`, `plugins/wiki/sources`, `scripts`), all strict; ruff's `ANN` rules keep every function annotated (`tests/` excepted). Why: `docs/adr.md`, 15. Like ruff and pytest it is a dev tool only; the plugin never imports it. A ruff hit is fixed, or keeps its line with a `noqa` and a short reason where the code is deliberate; new Python formats with f-strings (`UP031`; the older modules `ruff.toml` lists by name keep `%`). Annotations in the plugin's Python follow `AGENTS.md`'s run-time rule: `from __future__ import annotations` everywhere; in the guard's modules `typing` only under `if TYPE_CHECKING:`, so a hook never pays for importing it (about 3 ms); elsewhere a plain `from typing import ...`.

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

Once the review has no blocking finding open, its summary comment starts with a **reviewer guide** for the person who approves, in sections: the goal, a description of how the pull request reaches it, a table of the blast radius (`none`, `contributors`, `one source`, `all wikis`, `guard` or `irreversible`), the risk of a bug and the code base health (better, same or worse), what to focus on, and a demo. A title or description that doesn't match the diff is a blocking finding, so the guide waits until it is fixed. It is written once and again only when a push changes it; until then the comment says the guide is unchanged or withheld. The guide is the review agent's reading of the diff, not a check: it says what it did not assess, and it never advises on merging. What the review looks for and how the guide rates are in [review-rubric.md](review-rubric.md), which the workflow reads from `main`, so a pull request that changes the page is still judged by the old one. Why: `docs/adr.md`, 14. A pull request that changes `claude-review.yml` gets no review, since the action runs only when that file matches `main`'s copy: the owner reviews it. So try a changed prompt locally first, with `claude -p` on merged pull requests, printing only.

Once the guide is out, the **refactoring review** runs, a second job in the same workflow: it reads beyond the diff and posts one comment with at most three proposals where the change breaks a principle ("Principles", above). It runs once per pull request and never blocks. The agent following the pull request fixes the small ones and files the rest as `refactor` issues (`docs/dev/agent-pr-flow.md`, "Following a pull request"). Why: `docs/adr.md`, 29.

## Decisions and docs

### Recording a decision

A change gets a new decision under `docs/adr/` only when it sets a rule of its own that code, tests or contributors will follow and no existing decision covers: a new mechanism, guard check, dependency, layer or way of working. A change that applies, extends or narrows an existing decision edits that decision in place, keeping its number; the rule it changes goes in the decision, the history in the commit. A type's or reader's details go in its `SOURCE.md`, how-to in the `docs/` page, not in the ADR. A decision has a **Decision**, a **Why** and **Consequences**, about 200 words in all, and says what holds now.

A decision is one file, `NN-slug.md` with the heading `# N. Title`, in `docs/adr/general/` (how the repo is built and changed) or `docs/adr/wiki/` (the plugin and the wikis), with a row in that folder's table in `docs/adr.md`. Numbers are consecutive across both; other files cite them as `docs/adr.md, N`. `tests/test_adr_refs.py` checks the files, the index and every citation, and allows at most 220 words without the heading and mermaid diagrams.

### Writing a docs page

`tests/test_docs.py` checks `README.md`, `docs/*.md`, `docs/dev/*.md` and `docs/plans/*.md` (`docs/adr.md`, 28). A page over 1,500 words has a `**TL;DR**` or a `**Contents**` line after the title and at most one paragraph. Below a TL;DR line comes its text or list, at most 120 words in all. Below a Contents line comes a list, each item with a `[text](#slug)` link to a heading of the page, every `##` heading among them. A named complex part (`PARTS` in the test) has a Mermaid diagram on its page, marked by a line `%% part: <name>` in it, and every `name.py` in a diagram is a tracked file. Update the diagram in the pull request that changes the part.

**Who reads it decides where it goes.** `README.md` and the pages in `docs/` are for people using a wiki: what to do, what they see, what can go wrong. The pages in `docs/dev/` are for people changing wiki-tools: how it works inside, test findings, routes rejected. A user page links to a developer page for the inside story, and doesn't tell it.

## Coding agents

The repo is developed with Claude Code and with GitHub Copilot CLI, and every change must work in both (`docs/adr.md`, 9). Instructions and skills are written once: `CLAUDE.md` is the one line `@AGENTS.md`, `AGENTS.md` imports `CONTRIBUTING.md`, and both agents load skills from `.claude/skills/`. What such a file may use: [clients.md](clients.md#what-agent-files-may-use).

| Skill | Takes | Gives |
|---|---|---|
| `/fix-issues-ai` | issues | a pull request for each |
| `/implement-feature-ai` | a goal | one pull request |
| `/design-feature-ai` | a goal | a design pull request, for approval |
| `/debt-check` | nothing | at most three `refactor` issues, from reading the whole repo |
| `/new-source-type` | a type | a new or promoted standard source type |

The first three share [agent-pr-flow.md](agent-pr-flow.md) (`docs/adr.md`, 13).

With Copilot CLI:
- Trust the folder when asked; in this repo don't use `--allow-all`/`--yolo` (the wikis' Copilot setup is in the plan), and never `--enable-all-github-mcp-tools` here: the built-in GitHub MCP server is read-only by default, and its write tools would commit on GitHub, past the push hook. The same goes for `/delegate`.
- `/instructions` shows the instruction files it loaded, `/skills list` the skills.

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
