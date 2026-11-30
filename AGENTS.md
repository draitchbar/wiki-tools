# wiki-tools

Shared tooling for the LLM wikis: a local-directory plugin marketplace with one plugin, `wiki`, which also carries the schema it loads into every wiki session.

This repo is developed in an agent session opened here, Claude Code or GitHub Copilot CLI (`docs/development.md`, "Agents"). The wikis run only in Claude Code, with the `wiki` plugin; it is **not** enabled here, and its guard hooks are active only inside the wikis. README.md is the quick start; details are in `docs/`, decisions in `docs/adr.md`.

The contribution rules, for people and agents alike:

@CONTRIBUTING.md

## Rules for editing this repo
- Scripts are POSIX bash that must run under Linux bash and Git Bash on Windows. No `jq`, no GNU-only flags beyond Git Bash's (`sed`, `grep -E`, `date -d` are fine). Python (`docs/adr.md`, 4), standard library only, 3.11 or later: `wiki.py`, `guard.py`, `hookjson.py`, `contract.py`, `py_version.py`, `session_start.py`, `cloud_update.py`, `preflight.py`, `sourcelib.py`, `sources.py`, `lint.py`, `wiki_check.py`, `sync_status.py`, `install_source.py`, `decode_download.py`, `file_snapshot.py`, `save.py`, `sources/local-folder/read.py` and `scripts/pii_check.py` behind `pii-check.sh`. Modules run only through `wiki.py` (hooks, the call form, the `.sh` shims via `py-run.sh`); `guard.py` only from `hooks.json`'s guard line, whose tail fails closed, or `py-launch.sh` (old cloud lines, fails closed) until phase 5. Third-party only in `dev`; no other Python without a decision in `docs/adr.md`. Annotations need `from __future__ import annotations` first, except in `wiki.py` (version gate first; 3.7 syntax); in `guard.py`, `contract.py` and `hookjson.py`, `typing` only under `TYPE_CHECKING`; `guard.py` parses on an old Python up to its version check.
- Python style (`docs/adr.md`, 16): comprehensions for pure transforms; loops for I/O, state or ordered validation; no fluent wrappers. Bash: builtins first. Guard: no style-only rewrites.
- Keep LF line endings (`.gitattributes`).
- Any change to `plugins/wiki/scripts/`, `plugins/wiki/hooks/` or a wrapper in `plugins/wiki/sources/` needs a matching fixture or test (`tests/fixtures/`, `tests/test_*.py`; type annotations alone are covered by mypy) and a green `bash tests/run-tests.sh`; a launcher, other `.sh`, `hooks.json` or call-form change also `--e2e`. Tests (`docs/adr.md`, 6): every case in-process, end to end only the process boundary; dev tools locked in `uv.lock`; fakes (`tests/sources/<type>/`), never a real source CLI or account.
- The guards are a guardrail, not a security boundary. Don't weaken one without saying so in the commit message.
- No fixed clone path. Skills, the schema and contract bodies name the plugin as `{plugin}` and its call as `{wiki}`, filled in from the session context (`wiki.py hook session-start`); scripts find their own folder; hooks and older contracts still use `${CLAUDE_PLUGIN_ROOT}` (filled in by Claude Code for hooks, by `sources` for contracts); a bash wrapper's `read_tools` rule is `Bash(bash */sources/<type>/<script>.sh *)`, a call-form wrapper needs none. Everything the wikis need lives under `plugins/wiki/` (Claude Code may run an installed copy of only that).
- Sources: the core (skills, schema, scripts, guard, templates) is source- and reader-neutral; a type's or reader's details go in its `SOURCE.md` (`docs/adr.md`, 2). New standard types: `/new-source-type`.
- Test plans sent to a wiki session: Claude can't start a skill with `disable-model-invocation` (`init`, `add-source`, `ingest`, `clarify`, `lint`, `audit`, `commit-themes`): mark such a step as the user's; for `/wiki:init`'s check mode, Claude can run `{wiki} wiki-check`.
- `bash scripts/dev-lint.sh` (ruff, mypy, shellcheck, LF) must be clean to commit.
- Once per clone or worktree, and whenever a script says `.venv` is missing or out of date: `uv sync --locked`. Never `uv run`.

## Agents
- If the push hook, a guard or the push itself is blocked or fails, stop and report it; never get around it (another remote URL, `git -c`, the GitHub API or web UI). The hook must be switched on in every clone before its first push, cloud sessions included.
- Change GitHub only through `git push` and `gh` (PRs, issues, comments). Never Copilot's `/delegate` or a GitHub MCP tool that writes files, commits, branches or merges: they bypass the push hook. Without `gh` (a Claude Code cloud session), MCP tools may open PRs, comment and close issues, nothing more (`docs/adr.md`, 13).
- Issues to pull requests: `/fix-issues-ai <numbers or titles>`. Features: `/design-feature-ai`, `/implement-feature-ai <goal>`. Shared flow: `docs/agent-pr-flow.md`.
- Files for agents (this file, `CLAUDE.md`, skills in `.claude/skills/`) use only what both Claude Code and Copilot CLI support (`docs/development.md`, "Agents"); a step one agent can't do says so and gives the other's way. No instruction, skill or config files that only one agent reads (`.github/copilot-instructions.md`, `.github/instructions/`, `.github/skills/`, `.github/agents/`, `.github/mcp.json`, `.github/copilot/settings.json`, `.agents/`, `GEMINI.md`, `.claude/CLAUDE.md`) and no symlinks. `tests/test_agent_files.py` checks this.
- Copilot CLI refuses a manual-only skill (`disable-model-invocation`) at its `skill` tool, but a model can read and follow the file, so such a skill starts its body with: Run only when the user typed `/<name>`; if you loaded this skill yourself, stop and ask whether to start it.

## Plans
`docs/roadmap.md` lists every plan: what is in progress, planned and parked. A plan worked out in detail gets its own file, `docs/plans/<slug>.md`, linked from its roadmap item, and is deleted when the work is done. `docs/adr.md` records the decisions behind what is built; a new decision goes there when its work is done. Small fixes go to GitHub issues; an issue needing a plan stays open with a roadmap item referring to it.
