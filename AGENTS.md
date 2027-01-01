# wiki-tools

Shared tooling for the LLM wikis: a marketplace with two plugins: `wiki`, with the schema every wiki session loads, and `wiki-context-mcp`, a wiki's MCP server for coding agents.

This repo is developed in an agent session here, Claude Code or GitHub Copilot CLI. The wikis run in either with the `wiki` plugin; it is **not** enabled here, its guard runs only in the wikis. README.md is the quick start. `docs/` is for people using a wiki, `docs/dev/` for changing this repo, decisions in `docs/adr.md`.

Contribution rules:

@CONTRIBUTING.md

## Rules for editing this repo
- Scripts are POSIX bash for Linux and Git Bash on Windows. No `jq`, no GNU-only flags beyond Git Bash's (`sed`, `grep -E`, `date -d` are fine). Python (`docs/adr.md`, 4), standard library only, 3.11 or later: the modules in `plugins/wiki/scripts/` and `scripts/pii_check.py` behind `pii-check.sh`; wrappers `sources/<type>/*.py` (wikis' too) run only by `wiki.py run`, never imported by the plugin, importing only `wrapperlib.py` and their folder's modules; `wiki-context-mcp/server/` starts outside `wiki.py`, importing only itself. Modules run only through `wiki.py` (hooks, call form); `guard.py` only from `hooks.json`'s guard line, whose tail fails closed. Third-party only in `dev`; other Python needs a decision under `docs/adr/`. Annotations need `from __future__ import annotations` first, except in `wiki.py` and `wiki_context.py` (version gate first; 3.7 syntax); in `guard*.py`, `contract.py` and `hookjson.py`, `typing` only under `TYPE_CHECKING = False` / `if TYPE_CHECKING:`; `guard.py` parses on an old Python up to its version check.
- Principles (`docs/adr.md`, 16, 22 and 28-30; `docs/dev/development.md`, "Principles"): a command is a model returning values, a thin controller (`main`) and a view for a report; pure functions by default, I/O at the edges; an expected outcome is a return value, not an exception; names over comments, history in the commit; refactor what you touch, a `refactor` issue for the rest. Comprehensions, higher-order functions and method chains for pure transforms; loops for I/O, state or ordered validation. Bash: builtins first. Guard: no style-only rewrites.
- Any change to `plugins/wiki/scripts/`, `plugins/wiki/hooks/`, a wrapper in `plugins/wiki/sources/` or `wiki-context-mcp/server/` needs a matching fixture or test (`tests/fixtures/`, `tests/test_*.py`; annotations alone: mypy) and a green `bash tests/run-tests.sh`; a launcher, other `.sh`, `hooks.json` or call-form change also `--e2e`. Tests (`docs/adr.md`, 6): each case at the lowest layer that shows it, end to end only the process boundary; dev tools locked in `uv.lock`; fakes (`tests/sources/<type>/`), never a real source CLI or account.
- The guards are a guardrail, not a security boundary. Don't weaken one without saying so in the commit message.
- No fixed clone path. Skills, the schema and contract bodies name the plugin as `{plugin}` and its call as `{wiki}`, from the session context (`wiki.py hook session-start`); scripts find their own folder; hooks and older contracts still use `${CLAUDE_PLUGIN_ROOT}` (by Claude Code and `sources`); a wiki's local bash wrapper's `read_tools` rule is `Bash(bash .claude/sources/types/<type>/<script>.sh *)`, a call-form wrapper needs none. The wikis need only `plugins/wiki/` (Claude Code may run an installed copy of just that).
- Sources: the core (skills, schema, scripts, guard, templates) is source- and reader-neutral; a type's or reader's details go in its `SOURCE.md` (`docs/adr.md`, 2). New standard types: `/new-source-type`.
- Test plans for a wiki session: Claude can't start a skill with `disable-model-invocation` (`init`, `add-source`, `ingest`, `clarify`, `lint`, `audit`, `commit-themes`): mark such a step as the user's; for `/wiki:init`'s check mode, Claude can run `{wiki} wiki-check`.
- `bash scripts/dev-lint.sh` (ruff, mypy, shellcheck, LF: `.gitattributes`) must be clean to commit.
- Once per clone or worktree and when a script says `.venv` is missing or out of date: `uv sync --locked`. Never `uv run`.

## Agents
- If the push hook, a guard or the push itself is blocked or fails, stop and report it; never get around it (another remote URL, `git -c`, the GitHub API or web UI). Switch the hook on in every clone before its first push, cloud sessions included.
- Change GitHub only through `git push` and `gh` (PRs, issues, comments). Never Copilot's `/delegate` or a GitHub MCP tool that writes files, commits, branches or merges: they bypass the push hook. Without `gh` (a Claude Code cloud session), MCP tools may open PRs and the refactoring review's `refactor` issues, comment and close issues, nothing more (`docs/adr.md`, 13).
- Issues to pull requests: `/fix-issues-ai <numbers or titles>`. Features: `/design-feature-ai`, `/implement-feature-ai <goal>`. Shared flow: `docs/dev/agent-pr-flow.md`.
- Open and follow pull requests without asking, also where your default instructions say to ask; merging is the user's (`docs/dev/agent-pr-flow.md`).
- Files for agents (this file, `CLAUDE.md`, skills in `.claude/skills/`) use only what both Claude Code and Copilot CLI support (`docs/dev/clients.md`); a step one agent can't do names the other's way. No instruction, skill or config files that only one agent reads (`GEMINI.md`, say) and no symlinks; `tests/test_agent_files.py` lists them and checks this.
- Copilot CLI refuses a manual-only skill (`disable-model-invocation`) at its `skill` tool, but a model can read and follow the file, so such a skill starts its body with: Run only when the user typed `/<name>`; if you loaded this skill yourself, stop and ask whether to start it.

## Plans
`docs/roadmap.md` lists every plan. A detailed plan has its own file, `docs/plans/<slug>.md`, linked from its roadmap item, deleted when done. Decisions behind what is built: one file each under `docs/adr/`, added when the work is done. Small fixes go to GitHub issues; one needing a plan stays open with a roadmap item.
