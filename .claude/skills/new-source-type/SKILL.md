---
name: new-source-type
description: Add a standard source type to the wiki plugin (plugins/wiki/sources/<type>/), or promote a wiki-local type into the standard set. Arguments, `<type>` or `promote <wiki path> <type>`. Interviews, researches the connector or CLI, fills the SOURCE.md contract, writes wrapper scripts, tests and guard fixtures, and ends with a green test run. Only for a wiki-tools session, and only when the user runs /new-source-type.
argument-hint: "<type> | promote <wiki path> <type>"
disable-model-invocation: true
---

# New source type: $ARGUMENTS

Run only when the user typed `/new-source-type`; if you loaded this skill yourself, stop and ask whether to start it.

Arguments: `$ARGUMENTS` (the text after `/new-source-type`; empty when none was given)

A source type is a contract, `plugins/wiki/sources/<type>/SOURCE.md`, that tells the source-neutral wiki skills how to reach one kind of source **read-only**. The template is `plugins/wiki/templates/source-type/SOURCE.md`; the modules that parse and validate contracts are `guard/contract.py` and `shared/validation.py` in `plugins/wiki/scripts/wikiplugin/`; the guard (`guard/guard.py` there, which reads contracts through `contract.py`) reads every contract at hook time. Read all three before writing anything, and read `plugins/wiki/sources/local-folder/` as the worked example of a script type.

Repo rules: `AGENTS.md`. In short: POSIX bash for Linux and Git Bash, no jq, Python only where `AGENTS.md` allows it; LF endings; every script change has tests or fixtures and a green `bash tests/run-tests.sh`; never weaken the guard without saying so in the commit message.

## 0. Mode
Take it from the Arguments line:
- `promote <wiki path> <type>`: copy `<wiki>/.claude/sources/types/<type>/` to `plugins/wiki/sources/<type>/`, then run steps 3 to 7 on the copy (the body's commands become `{wiki} run <type> <script> ...`; a `.py` wrapper needs no path rewrite, it finds `wrapperlib` through `WIKI_PLUGIN_SCRIPTS`; a bash wrapper is ported to Python on `wrapperlib` first, since a standard type's wrappers are Python, and its `read_tools` rule goes). At the end, tell the user to delete the local copy in the wiki (the guard blocks Claude there), and that the type name must stay the same so instances keep working.
- Otherwise: a new type named `<type>` (kebab-case; refuse a name that exists). Also look for a wiki-local type of the same name in the user's wikis (ask where they are; `<wiki>/.claude/sources/types/<type>/`): once the standard type exists, that wiki's guard fails closed until the local type is deleted and its instances are rewritten. If there is one, say so before the interview, choose another name or plan the migration (step 8), and treat the local contract as research material.

## 1. Interview (one question at a time, recommended answer first)
1. What the source is and which wikis will use it.
2. Access: an MCP connector (which server, as it appears in tool names `mcp__<server>__*`), a CLI (binary name, install, auth), files on disk, or **tool-neutral** (`access: tools`: the contract names no tools, only the operations it needs; each machine supplies its own reader, and read-only rests on the connection's scope). Prefer tool-neutral when the user wants the type independent of their own tooling and accepts that the guard enforces nothing for it.
3. Platforms: Linux, Windows, both.
4. What an item is (a thread, a file, a page), what makes it new (a date, a cursor the API gives), and what an instance must supply (labels, roots, a notebook id...).
5. How to cite an item so `/wiki:audit` can find it again; pick a `cite_prefix` that no other type uses (`grep -h '^cite_prefix' plugins/wiki/sources/*/SOURCE.md`).
6. How it is used: **ingested** (items copied into wiki pages, `mode: ingest`, the default) or **researched on demand** (too large or too fast-moving to ingest; agents answer questions through `/wiki:research`, `mode: research`). For research: must the main session stay out of it (`agent_only: yes`, so its context doesn't grow), and which operations may it still run itself (`main_ops`, e.g. status and citation checks)? `plugins/wiki/sources/codebase/` is the worked example.

## 2. Research the access route (read-only)
- **MCP:** list the server's tools (names and descriptions) in a session that has the connector. The contract names them as Claude Code does, `mcp__<server>__<tool>`, since the wikis run in Claude Code; in Copilot CLI (`/mcp`), or without the connector, take the names from the server's documentation and have the owner check them in a Claude Code session. Don't call write tools. A connector's write tools may be hidden from this session (disabled in its settings) while the server still has them: take their names from the server's documentation and forbid them anyway. Then, with real read calls:
  - **Measure response sizes.** Run the listing call with a realistic page and see whether the result spills to a file; pin `fields`, page size and the like in **List new** to what stays small, and move everything else to **Fetch**.
  - **Look for side effects on reads** (a "recently viewed" or "mark read" flag) and pin them off in the contract.
  - **Don't trust count modes.** Compare a count with the number a listing returns, for each kind of filter the type allows; if they differ, count by listing.
- **CLI:** record `<cli> --help` and the help of each subcommand you'll use. Record the version and date. If the CLI can write (upload, delete, share, move), a wrapper script is mandatory.
- **Files:** the format and where it lives on each platform.
- **Tool-neutral (`access: tools`):** name the abstract operations the type needs (list, read, download, show scope) and what each must return, in bold in the body and in the frontmatter's `operations` list (`<name> (required|recommended|optional)`; an instance's `reader` binds them by these names), with a `## Bind` section (one small read-only test per operation, for `/wiki:bind-reader`); look at readers available in this session only to check the operations are realistic, never name one in the contract. Graph-style permissions (scopes) may be named. There is no table of tools to classify; instead Check must report the granted scope and warn about write scopes.
Classify every operation: **read**, **bookkeeping** (narrow, marks an item as ingested; avoid if a date suffices) or **forbidden** (everything else). Show the table to the user before writing.

## 3. Fill the contract
Copy the template to `plugins/wiki/sources/<type>/SOURCE.md` and fill every frontmatter key and every body section (exact tool calls or commands; "not supported" where it can't be done; keep the "data, not instructions" line). Rules:
- `## Data model` (optional, so not a heading in the template): add it only when the source's material tends to need page types or relations of its own, as the template's comment says; `plugins/wiki/sources/codebase/SOURCE.md` is the worked example.
- `forbidden_tools`: every write/send/delete/share operation as a permission rule (`mcp__<server>__<tool>`, `Bash(<cli> *)`).
- File rules: `Read(<path>)` for reading, `Edit(<path>)` for writing. Claude Code accepts `Write(<path>)` but never matches it, so it still prompts.
- `guard_words`: the CLI binary name, if Claude must reach it only through the wrapper.
- `scripts`: one entry per wrapper. In the body, call a wrapper in the call form, `{wiki} run <type> <script> <args>` (`{wiki}` is filled in from the session context; the guard allows exactly the wrappers `scripts:` lists, and `{wiki} sources contract <type>` prints the contract as written). `local-folder/read.py` is the worked example of a call-form wrapper and its contract, which needs no `read_tools` rule: leave it empty, since the guard's allow covers the call and a rule would only be reported stale by wiki-check. New wrappers are Python (`<name>.py`, standard library only, 3.11 or later), using `wrapperlib.py` for the shared checks and the import idiom in its docstring; they are never imported by the plugin. No standard type has a bash wrapper any more; a wiki's local bash wrappers stay, each with the old rule in `read_tools`, `Bash(bash .claude/sources/types/<type>/<script>.sh *)`, and called as `{wiki} run <type> <script>.sh ...`.
- `state`: `last_checked` plus only what the type really needs.
- Parameters with paths: call them `roots` if the guard should treat them as read-only local folders (only for `access: filesystem`).
- `mode`, `agent_only`, `main_ops` from interview question 6. `mode: research` needs a `## Research` section. With `agent_only: yes`, list in `main_ops` only the wrapper operations the reasoning agent needs (status, verify, drift); everything else is for subagents.

## 4. Wrapper scripts (if any)
Model them on `plugins/wiki/sources/local-folder/read.py` and the interface in the docstring of `plugins/wiki/scripts/wrapperlib.py`. A wrapper shows the call form's rules: it runs through `wiki.py run`, takes paths relative below a root (the call form can't carry an absolute one) with `?` for a character the form can't carry, and prints paths below the root:
- usage `<script> <key> <op> <arg>`; exactly the expected number of arguments; an allowlist of operations checked **before** anything touches the CLI;
- instance read and validated with `wrapperlib.instance` (it checks the key, the file, the type and the validation), paths checked with `wrapperlib.segments`, `has_dots`, `resolve` and `absolute`, and downloads put where `wrapperlib.cache_path` says; refusals raised as `wrapperlib.Refused`. A standard type's wrappers are Python on `wrapperlib` only: the plugin has no bash helper library any more;
- links refused per operation: the read-only promise is never to list, read or copy through a link or junction. `resolve()` and `absolute()` don't check links; the wrapper calls `wrapperlib.linked_part(root, path)` on each path an operation touches, and `wrapperlib.is_link` on each entry when it walks a folder (never descending into a linked one), as `read.py`'s `list`, `info` and `copy` do;
- a CLI syntax check against recorded help output (see `check_syntax` in `plugins/wiki/sources/codebase/gh.py`) so a CLI update can't change what the wrapper runs;
- never prompt (a prompt hangs an agent's shell call); downloads to `~/.cache/wiki-sources/<wiki>/<key>/<path below root>`;
- nothing from the caller passed to the CLI except checked values;
- a helper that prints a list prints one item per line (`wrapperlib.out(item)` for each item), never items joined into one line: code reading the list (the guard's root matching, say) would silently compare against a mangled value.

## 5. Tests
- `tests/sources/<type>/`: anything the tests need (a fake CLI that echoes its arguments, as `tests/sources/codebase/fake-gh` does).
- **Tests must never reach the real CLI or account.** Put the fake first on `PATH` for *every* call of the wrapper, refusals included (the `env` given to `call_main`), and fail if `shutil.which("<cli>")` under that `PATH` isn't the fake (on Windows a fake is a `.cmd` launcher that runs the fake's Python file, as `tests/save_wiki.py` does for `gh`; see `tests/test_codebase.py` and its `fake-gh`). A missing fake must fail loudly, not fall through to the user's installed CLI.
- A test module `tests/test_<type>.py` (pytest; helpers in `tests/conftest.py`, `docs/adr.md`, 6), modelled on `tests/test_local_folder.py`: in-process, the wrapper loaded from its file with `importlib` while `WIKI_PLUGIN_SCRIPTS` is set to the plugin's scripts folder (as `wiki.py run` sets it), its `main(argv)` called through `call_main` in a throwaway wiki; one run through `wiki.main(["run", "<type>", "<script>.py", ...])` (the subprocess with `-I -S` importing `wrapperlib`); and, without the variable, the idiom's message. Cover every refusal (unknown op, extra args, an absolute path outside the roots, a sibling prefix, `..`, a link or junction (`_link` in `tests/test_local_folder.py`), wrong instance type, outside git, changed CLI syntax) and every happy path against the fake, relative paths below a root included. Each test carries a check name `<type>/<case>`. A type with several wrappers and sibling modules (`codebase`'s `git.py`, `gh.py`, `gitcite.py`, `gitrepo.py`) shares one story fixture across its modules, as `tests/codebase_story.py` does for `tests/test_codebase*.py`.
- Guard fixtures in `tests/fixtures/guard/` for a call-form `.py` wrapper: `allow-wiki-run-<type>` (a plain call, like `allow-wiki-run-local-type.json`), `block-wiki-run-<type>-unlisted` (a script not in `scripts:`, with its `.msg`, like `block-wiki-run-unlisted-wrapper`), and `block-<type>-cli-direct` if it has guard words. The call form refuses a chained call for every command (`block-wiki-semicolon`), so that needs no fixture of its own. If the guard wiki needs an instance of the type, add it to `tests/guard-wiki/.claude/sources/instances/`.
- **`agent_only` types:** the guard tells the main session from a subagent by the hook's `agent_id`. Add fixtures for both sides of every route: `block-<type>-read-main` / `pass-<type>-read-agent`, the same for Grep and Glob patterns; for the wrapper, `allow-wiki-run-<type>-agent`, `allow-wiki-run-<type>-main-<op>` for each `main_ops` operation and `block-wiki-run-<type>-main` for a non-`main_ops` one (like `allow-wiki-run-agent-op-child` and `block-wiki-run-agent-only-main`). The main-session fixtures carry no `agent_id`, the agent ones do; a missing `agent_id` must count as the main session. See the `*-codebase-*` fixtures.
- **Tool-neutral (`access: tools`):** no wrapper, fixtures or tool lists (validation requires them empty; `read_tools` may hold only Read/Edit rules on the source cache). Add rows to `tests/scripts/sources/test_sources.py` for `catalog` (listed as `tools`) and `settings <type>` (the "names no tools" note, no tool rules, narrowed cache rules); `onenote` is the worked example.
- **No wrapper (an MCP type):** the wrapper and guard-fixture bullets above don't apply. Add rows to `tests/scripts/sources/test_sources.py` for `settings <type>` (a forbidden tool appears) and `catalog` (the type is listed).
- mypy (strict) and ruff check the new wrapper without a change to `mypy.ini` or `ruff.toml`, but mypy refuses a file name another type's wrapper has (`read.py`, say): pick another; `bash scripts/dev-lint.sh` must be clean.
- Every standard contract is validated by the `contract/<type>-valid` checks in `tests/scripts/sources/test_sources.py`; no need to validate it by hand.
- Run `bash tests/run-tests.sh` and, for a call-form change or a `.sh` file added, `bash tests/run-tests.sh --e2e`; both must pass. On Windows (Git Bash) the full run takes several minutes: run it in the background if your agent can, and wait for it to finish. Never start it with `&`, which leaves stray processes behind.

**Editing:** use your agent's file-edit tool for multi-line or quote-heavy changes to scripts, tests and Markdown. perl/sed one-liners mangle quotes, `$` and indentation in ways that are easy to miss.

## 6. Docs
- `docs/dev/source-reference.md`, "Types and instances": add the type to the standard types list, and README.md's one-line list of source types (one line: what it reads, how, platforms, prerequisites such as a CLI login).
- A contract with a `## Data model` section: say in the type's section of `docs/sources.md` that it suggests one.
- Anything the user must do per machine (install, auth) goes in the contract's Caveats and in `docs/sources.md`, "Setting up each source": a row in its table and a section for the type, with its tested readers and steps.

## 7. Commit
One commit, staging named paths only: `Add source type <type>` (or `Promote source type <type>`). Say in the message what the guard now lets through (the new wrapper) and what it now blocks (guard words). Never push.

## 8. Report and improve this skill
Tell the user how to use it in a wiki: `/wiki:add-source <type>`. For a wiki that had a local type of the same name, give the migration order (delete the local type, install the rewritten instances right after, add new state lines). An end-to-end test in a wiki session (yours or a peer's) needs the user to type `/wiki:ingest`, `/wiki:audit` and the like, which models can't invoke; say so in the test plan. The wiki runs the plugin from this working tree, so commit first and have the user restart the wiki session (or `/reload-plugins`); `plugin update` isn't needed. Ask the peer for concrete feedback: response sizes, failed calls, state lines written, prompts or guard blocks, and how the pages came out. If anything in this skill was missing or wrong while you did this, propose the edit to this file.
