# Repository layout

What lives where in this repository. Everything the wikis need is under `plugins/wiki/`.

## Files

```
.claude-plugin/marketplace.json   marketplace "wiki-tools"
LICENSE, CONTRIBUTING.md          MIT; how collaborators work (by invitation)
AGENTS.md, CLAUDE.md              rules for coding agents; CLAUDE.md only imports AGENTS.md, which imports CONTRIBUTING.md
.claude/skills/new-source-type/   repo-local skill (Claude Code and Copilot CLI): add or promote a standard source type
.claude/skills/fix-issues-ai/     repo-local skill (both agents): triage issues, fix each in its own pull request, follow it until ready to merge
.claude/skills/implement-feature-ai/  repo-local skill (both agents): a goal or roadmap item, its open choices settled (the user asked only what is unsure and hard to revert), designed or planned, built by subagents in one pull request
.claude/skills/design-feature-ai/  repo-local skill (both agents): a goal or roadmap item, the user grilled on intent, competing designs graded and distilled, reviewed until it holds, a design pull request with a staged delivery plan
plugins/wiki/
  schema/                         shared wiki schema, loaded at session start by wiki.py hook session-start
  templates/project-settings.json core of a wiki's .claude/settings.json (source rules come from the types)
  templates/source-type/SOURCE.md the source contract template
  templates/pages/entity.md       shared page template for people and organisations
  skills/{init,add-source,bind-reader,ingest,clarify,research,sync-status,save,commit-themes,lint,audit}/SKILL.md
  agents/{source-researcher,critic}.md  subagents /wiki:research dispatches (read-only research; independent critic)
  cloud/SETUP.md                  guided setup for a wiki in a Claude Code cloud session (environment setup script, CLAUDE_CODE_PLUGIN_DIRS, the plugin's self-update); what was checked, what is untested
  skills/ingest/reading-files.md  core rules for reading fetched files (pdftotext, LibreOffice, OCR)
  hooks/hooks.json                PreToolUse guard + SessionStart cloud update (first; startup and resume), schema and status; every hook has a bash `command` and a `powershell` line, both starting wiki.py
  git-hooks-off/                  an empty hooks folder (a README only): save.py and cloud_update.py run git with core.hooksPath set to it
  sources/                        standard source types
    gmail/SOURCE.md               Gmail threads by label, sender and recipient through whatever Gmail reader the machine supplies (tool-neutral, read-only; seen working: the claude.ai connector)
    google-drive/SOURCE.md        Google Drive folders through whatever Drive reader the machine supplies (tool-neutral; seen working: the claude.ai connector)
    ms-teams/SOURCE.md            Teams channels, chats and SharePoint folders through whatever Microsoft 365 reader the machine supplies (tool-neutral; seen working: the claude.ai connector)
    jira/SOURCE.md                Jira issues selected by named scopes (team, component, epic/initiative, project, JQL) through whatever Jira reader the machine supplies (tool-neutral)
    connectors.md                 local and cloud names of the claude.ai connectors (read by sourcelib.py; not a type)
    proton-files/SOURCE.md            Proton Drive through a reader (the proton plugin, aitchbar-ai-tools)
    onenote/SOURCE.md             OneNote notebooks through a reader (the onenote plugin, aitchbar-ai-tools)
    local-folder/{SOURCE.md,read.py}  folders outside the wiki, read-only; `read.py` is the call-form wrapper (`wiki.py run local-folder read.py`, relative paths below a root, the model for new wrappers; its checks come from wrapperlib.py)
    codebase/{SOURCE.md,git.sh,gh.sh}  a git clone researched on demand by subagents (research type, agent_only); PR/issue context via gh
  scripts/
    wiki.py                       the one entry point: `<py> -I -S -X utf8 wiki.py <command>` (sources, lint, save, run <type> <wrapper>, hook guard|session-start|cloud-update, guard-canary, ...); the hooks and the call form the guard allows start it; a version gate first, compiles on Python 3.7
    run-wrapper.sh                starts a bash wrapper from NUL-separated arguments on stdin (wiki.py run of a `.sh` wrapper): Git Bash then neither globs nor converts them
    guard.py                      the PreToolUse hook (wiki.py hook guard): source/guard protection and no git push (every tool; unknown tools refused), source denies, the wiki.py call form, rules from the contracts
    hookjson.py                   hook-input parsing and tool classification for guard.py (fails closed)
    contract.py                   parsing of source contracts and instances for guard.py (the Python side of lib-source.sh)
    py-launch.sh                  the old hook launcher (cached interpreter, probe, fails closed): no hook runs it since phase 1b; kept unchanged for a cloud snapshot's older hooks.json until phase 5 (docs/adr.md, 19)
    py_version.py                 prints the interpreter py-launch.sh found; no longer used by wiki-check since phase 1b
    lib-source.sh                 jq-free instance reading for the source wrappers and the wikis' local types; validation runs in sourcelib.py
    py-run.sh                     what the .sh shims use to find Python and run wiki.py with their arguments and exit code; sourced, the bridge lib-source.sh calls
    sourcelib.py                  validation, needed rules and settings parsing for the scripts and lib-source.sh; the scripts' shared helpers and their one `main` (`run_main`, `Die`)
    sources.sh                    read-only view of a wiki's sources (list, show, due, catalog, contract, settings, check-settings); a shim for `wiki.py sources`
    sources.py                    the work of sources.sh
    install-source-file.sh        the old bash installer, kept in full until phase 5 (it keeps the terminal itself: paste, diff, prompt, and calls install_source.py for the rest)
    install_source.py             the user's (never Claude's) installer into .claude/sources/: `wiki.py install-source-file <target> [<file>]` runs the whole flow here, in PowerShell too: the content from the file or stdin, the check, the diff, the prompt (answered from stdin with a file argument, else the terminal; on Windows a pipe or redirect without a file argument is refused), the writing
    decode-download.sh            shim for `wiki.py decode-download` (base64 download, e.g. Google Drive, into the source cache); removed in phase 5
    decode_download.py            the checks and paths of decode-download; finds the base64 (plain, or a saved tool result's "content") and decodes it
    file-snapshot.sh              folder-walk snapshot for readers without modified times (any access: tools type); work in file_snapshot.py
    session_start.py              the SessionStart context hooks (wiki.py hook session-start): one schema file or the status (every start, resume, /clear, compaction), each as one JSON object with the same text under Copilot's key and Claude's; the first part opens with the context header: the guard marker, the plugin root and the `{wiki}` call line (`{wiki}` and `{plugin}` in skills and the schema)
    cloud_update.py               SessionStart (startup, resume): in a cloud session, fast-forwards the setup script's wiki-tools clone the plugin runs from, when it is on a branch (wiki.py hook cloud-update; cloud/SETUP.md, "Keeping the plugin current")
    schema.sh, cloud-update.sh    shims for an older hooks.json line (a cloud snapshot's): they run the two hooks above through py-run.sh; removed in phase 5
    sync-status.sh                staleness report from raw/sync-log.md, and the open questions' count; a shim for sync_status.py (the SessionStart status hook runs it through wiki.py)
    sync_status.py                the work of sync-status.sh
    ocr.sh                        shim for `wiki.py ocr`; removed in phase 5
    ocr.py                        the ocrmypdf wrapper (Linux; a Windows ocrmypdf on PATH should work, untested): gives a scanned PDF a text layer in raw/ocr/
    wrapperlib.py                 the shared checks for Python source wrappers (instance, relative paths, link refusal, cache path); `wiki.py run` passes its folder in WIKI_PLUGIN_SCRIPTS; a public interface (docs/adr.md, 4)
    lint.sh                       deterministic wiki checks for /wiki:lint (read-only); a shim for lint.py
    lint.py                       the work of lint.sh
    wiki-check.sh                 setup check for /wiki:init check mode (read-only); also lists Markdown outside the layout and checks the Python the hooks start (`py -3` on Windows, `python3` elsewhere); a shim for wiki_check.py
    wiki_check.py                 the work of wiki-check.sh, lint in-process
    save.sh                       saves a wiki's commits to its own remote, at the URL and branch pinned in its committed .claude/settings.wiki.json (/wiki:save; the only push); a shim for save.py
    save.py                       the work of save.sh: the pin and URL checks, the merge, the path tiers, the host's protection (gh api on GitHub), the push or the holding branch
scripts/pii-check.sh, pii_check.py  repo tooling, not the plugin: the personal-data check (docs/development.md, "Personal data")
scripts/dev-env.sh                repo tooling: finds uv and .venv, stops when .venv is out of date with uv.lock (sourced by run-tests.sh and dev-lint.sh)
scripts/dev-lint.sh               repo tooling: the lint CI runs (ruff, mypy, shellcheck, LF line endings), from .venv
pyproject.toml, uv.lock           the dev tools (the dev group) and their lock, installed into .venv by `uv sync --locked` (docs/development.md, "Dev environment"); never the plugin's
.githooks/pre-push                runs the personal-data check on every push (switched on per clone)
.github/workflows/                ci.yml (lint, tests), pii.yml (personal-data check), claude-review.yml
tests/                            run-tests.sh (runs pytest from .venv), conftest.py and test_*.py, codebase_story.py (the codebase modules' shared setup), fixtures and fixture wikis, fakes
docs/                             these pages, the ADR, the roadmap, a security review; agent-pr-flow.md, what /fix-issues-ai, /implement-feature-ai and /design-feature-ai share
docs/plans/                       one file per detailed plan, indexed in the roadmap
```
