# Repository layout

What lives where in this repository. Everything the wikis need is under `plugins/wiki/`. The plugin for using a wiki from another repository is `plugins/wiki-context-mcp/`. How the parts work together: [architecture.md](architecture.md).

**TL;DR**
- In `plugins/wiki/`, `skills/`, `agents/` and `schema/` are what the model reads, `sources/` the standard source types, `hooks/hooks.json` the hooks and `templates/` the starting files.
- `plugins/wiki/scripts/` is the code. `wiki.py` is the one entry point, `guard.py` checks every tool call, `save.py` is the only push, `sources.py` shows a wiki's sources.
- The rest is for developing this repo: `tests/`, `scripts/` (lint, the personal-data check and the review's record), `.claude/skills/` (the repo's own skills), `.github/workflows/` (CI and the review).
- Decisions are in `docs/adr/`, plans in `docs/plans/`.

## Files

```
.claude-plugin/marketplace.json   marketplace "wiki-tools"
LICENSE, CONTRIBUTING.md          MIT; how collaborators work (by invitation)
AGENTS.md, CLAUDE.md              rules for coding agents; CLAUDE.md only imports AGENTS.md, which imports CONTRIBUTING.md
.claude/skills/new-source-type/   repo-local skill (Claude Code and Copilot CLI): add or promote a standard source type
.claude/skills/fix-issues-ai/     repo-local skill (both agents): triage issues, fix each in its own pull request, follow it until ready to merge
.claude/skills/implement-feature-ai/  repo-local skill (both agents): a goal or roadmap item, its open choices settled (the user asked only what is unsure and hard to revert), designed or planned, built by subagents in one pull request
.claude/skills/design-feature-ai/  repo-local skill (both agents): a goal or roadmap item, the user asked anything unclear about their intent, competing designs graded and distilled, reviewed until it holds, a design pull request with a staged delivery plan
.claude/skills/debt-check/        repo-local skill (both agents): read the whole repo for debt no single pull request shows, at most three `refactor` issues
plugins/wiki/
  schema/                         shared wiki schema, loaded at session start by wiki.py hook session-start
  templates/project-settings.json core of a wiki's .claude/settings.json (source rules come from the types)
  templates/cloud-hook.json       the hook a wiki with cloud sessions on adds to its .claude/settings.json: refuses every tool call in a cloud session without the plugin (docs/adr.md, 20)
  templates/source-type/SOURCE.md the source contract template
  templates/pages/entity.md       shared page template for people and organisations
  skills/{init,add-source,bind-reader,ingest,clarify,research,sync-status,save,commit-themes,lint,audit}/SKILL.md
  agents/{source-researcher,critic}.md  subagents /wiki:research dispatches (read-only research; independent critic)
  cloud/SETUP.md                  guided setup for a wiki in a Claude Code cloud session (turning cloud sessions on for the wiki, environment setup script, CLAUDE_CODE_PLUGIN_DIRS, the plugin's self-update); what was checked, what is untested
  skills/ingest/reading-files.md  core rules for reading fetched files (pdftotext, LibreOffice, OCR)
  skills/ingest/reader-selection.md  select-then-probe steps for a tool-neutral source (ingest, audit, clarify, research, bind-reader)
  skills/init/data-model.md       a wiki's ontology.md: the format, drafting, derive, the change procedure and review (init, ingest, research, clarify, save)
  hooks/hooks.json                PreToolUse guard + SessionStart cloud update (first; startup and resume), schema and status; every hook has a bash `command` and a `powershell` line, both starting wiki.py
  git-hooks-off/                  an empty hooks folder (a README only): save.py, cloud_update.py and clone_state.py run git with core.hooksPath set to it
  sources/                        standard source types
    gmail/SOURCE.md               Gmail threads by label, sender and recipient through whatever Gmail reader the machine supplies (tool-neutral, read-only; seen working: the claude.ai connector)
    google-drive/SOURCE.md        Google Drive folders through whatever Drive reader the machine supplies (tool-neutral; seen working: the claude.ai connector)
    ms-teams/SOURCE.md            Teams channels, chats and SharePoint folders through whatever Microsoft 365 reader the machine supplies (tool-neutral; seen working: the claude.ai connector)
    jira/SOURCE.md                Jira issues selected by named scopes (team, component, epic/initiative, project, JQL) through whatever Jira reader the machine supplies (tool-neutral)
    connectors.md                 local and cloud names of the claude.ai connectors (read by guard.py and shared/connectors.py; not a type)
    copilot-reads.md              Copilot MCP read tools passed unbound for ad hoc reads, one row per server (read by guard/copilot.py and shared/connectors.py; not a type)
    proton-files/SOURCE.md            Proton Drive through a reader (the proton plugin, aitchbar-ai-tools)
    onenote/SOURCE.md             OneNote notebooks through a reader (the onenote plugin, aitchbar-ai-tools)
    notion/SOURCE.md              Notion pages below named root pages, databases included, through whatever Notion reader the machine supplies (tool-neutral; seen working, as a wiki-local type: the claude.ai connector)
    local-folder/{SOURCE.md,read.py}  folders outside the wiki, read-only; `read.py` is the call-form wrapper (`wiki.py run local-folder read.py`, relative paths below a root, the model for new wrappers; its checks come from wrapperlib.py)
    codebase/{SOURCE.md,git.py,gh.py}  a git clone researched on demand by subagents (research type, agent_only); PR/issue context via gh; the call-form wrappers, on wrapperlib.py, with their sibling modules (gitrepo.py, gitcite.py, gitgrep.py)
    github-prs/{SOURCE.md,prs.py}  one GitHub repository's merged pull requests and reviews, by a team list; read-only through gh: GET calls to a fixed list of REST paths, and, outside a cloud session, one constant GraphQL query for the threads' flags; the call-form wrapper, on wrapperlib.py, with its sibling modules (rest.py, record.py, record_people.py, record_change.py, record_view.py)
  scripts/
    wiki.py                       the one entry point: `<py> -I -S -X utf8 wiki.py <command>` (sources, lint, save, run <type> <wrapper>, hook guard|session-start|cloud-update, guard-canary, ...); the hooks and the call form the guard allows start it; a version gate first, compiles on Python 3.7
    run-wrapper.sh                starts a bash wrapper from NUL-separated arguments on stdin (wiki.py run of a `.sh` wrapper): Git Bash then neither globs nor converts them
    py-launch.sh                  a tombstone, kept for good: a cloud snapshot's older hooks.json guard line reaches it, and it refuses every call, exit 2 (docs/adr.md, 19)
    wrapperlib.py                 the shared checks for Python source wrappers (instance, relative paths, link refusal, cache path), and starting a program by path and picking a gh account; `wiki.py run` passes its folder in WIKI_PLUGIN_SCRIPTS; a public interface (docs/adr.md, 4)
    wikiplugin/                   the modules, one package; each folder imports only itself and those above it in this list (docs/adr.md, 34)
      guard/                      what the guard loads at each tool call
        guard.py                  the PreToolUse hook (wiki.py hook guard): source/guard protection and no git push (every tool; unclassified tools passed but for hookjson's DENIED, GitHub and, in a wiki, unopened Copilot MCP names of known servers or while it isn't bound for Copilot), source denies, the wiki.py call form, rules from the contracts
        copilot.py                guard.py's code for Copilot CLI's MCP names (<server>-<tool>): bound names, copilot-reads.md's rows, known servers and copilot_bound (O1); a guard-side module, also imported by wiki_check.py (instance_servers, for its INFO line)
        hookjson.py               hook-input parsing and tool classification for guard.py (fails closed)
        contract.py               parsing of source contracts and instances for guard.py and the commands; the commands' `--plugin` (`plugin_arg`); the name of the `save` settings section
      shared/                     what several features use and none owns
        sourcelib.py              the commands' shared helpers: paths and output, git, reading and replacing files, a wiki's contracts, and their one `main` (`run_main`, `Die`)
        questions.py              the one parser of the deferred questions (`open-questions.md`) and their markers, for lint, ontology and sync-status
        connectors.py             the commands' reader of connectors.md's name pairs and copilot-reads.md's rows; the MCP rules a binding names, and their cloud names
        validation.py             whether a contract or an instance is valid, its reader binding included; `wrapperlib.py` needs it, so it is here
        wiki_settings.py          the one reader of the wiki's `cloud` setting (the `cloud` section of HEAD's .claude/settings.wiki.json; off when missing) and of whether this is a cloud session (`in_cloud`, CLAUDE_CODE_REMOTE); used by sources, save, the session start and wiki-check, never by the guard (docs/adr.md, 25); also home of `CONFIG`, `clean_env`, the git runner `git_bytes` (also sync_status.py's) and the cloud-name wording; imports no plugin module
        wikitext.py               the link targets in a page's text (`links_of`), for lint, ontology, query and merge_rules.py; pure
        synclog.py                the one reader of the sync log's `last_checked_<key>` lines, for sources, sync-status, lint and wiki-check (merge_rules.py has its own, stricter pattern); pure
        frontmatter.py            the one reader of a page's frontmatter, for lint, ontology and query: `props` (its values), `scalar`, which fence it lacks, the keys it can't read, and `key_lines`, where each key stands; pure
        pagefacts.py              what every page needs, for lint, `ontology check` and wiki-check: the lines of its text, and which required fields it lacks; pure
        callform.py               which plugin roots a `{wiki}` call can't name, for the session header and save's messages; pure
        pagelib.py                a wiki's pages, for lint, ontology, query and sync-status (only their number): the page list, slugs and name folding
      ontology/                   the data model, and finding pages by it
        ontology.py               `wiki.py ontology check|show|graph|migrate`: a wiki's optional data model, `ontology.md` (one JSON block): the model, reading the file, and `show`
        rules.py                  the format of that JSON block, as rules; every problem names its JSON path
        check.py                  `ontology check`: pages and templates against the model; also lint's ontology sections; check_model.py holds the finding and its kinds, check_view.py the report's form; pure
        history.py                `ontology check`'s part on the file's versions: the version rules against git's history and the log
        filters.py                the stored questions whose `where` or `has` names a term optional for their type, as notes for `ontology check` and `ontology graph --draft`; pure
        graph.py                  `ontology graph`: draws the model, or a draft outside the wiki, as an SVG file in the wiki's git folder (`wiki-ontology/`); graph_model.py places the boxes, arrows and labels, graph_view.py writes the SVG; both pure
        migrate.py                `ontology migrate`: rewrites and moves pages, and renames templates, after a change of the model (only with --apply, only what git can give back); migrate_model.py plans it, migrate_lines.py edits a page's lines, migrate_links.py finds the links a move breaks, migrate_view.py holds the output text
        query.py, query_view.py   `wiki.py query`: finds pages by type, field, name and relation, on any wiki, typed when it has an ontology.md (read-only); `--summary` counts types and keys, and names the keys it can't read; the view holds the output text
      lint/                       `wiki.py lint`
        lint.py                   `wiki.py lint`: deterministic wiki checks for /wiki:lint (read-only); reads the wiki, git and the clock
        model.py, view.py         lint's rules, from the pages' texts to findings, and the report's wording and section order; pure
      save/                       `wiki.py save`
        save.py                   `wiki.py save`: saves a wiki's commits to its own remote, at the URL and branch pinned in its committed .claude/settings.wiki.json (/wiki:save; the only push): the pin and URL checks, the merge (rule-shaped hunks resolved), the path tiers (a refusal lists the commits), the host's protection (gh api on GitHub), the push or the holding branch
        merge_rules.py            the pure rules that resolve conflict hunks in raw/sync-log.md, wiki/index.md and page frontmatter dates (docs/adr.md, 27)
        merge.py                  save.py's git glue for those rules (read, write, stage) and for the `commit:` lines of a permission refusal
      sources/                    which sources a wiki has, whether they are valid, bound and due
        readers.py                the session surface (claude-local, claude-cloud, copilot) and what each reader item is there: states, "no reader in this session", `sources show`'s reader lines, and `sources select` (the items a session calls among the tool names it found, the cursor groups out, the probe call; exit 4 for no reader)
        reader_checks.py          validation of the reader forms: contract `probe:`, `cursor_groups:` and `snapshot:`, Copilot-name collisions (`reader_plugin`/`reader_script` are ignored keys since W1), the GitHub refusal at install, newer-form notes
        permissions.py            the permission rules a wiki's sources need, and what the settings lack, deny or no longer need
        settings_json.py          a settings.json's permission rules, or the line of its first error; misspelt keys; pure
        validation_main.py        a command line for validation.py, permissions.py and settings_json.py: a seam for the tests, no command of `wiki.py`
        sources.py                read-only view of a wiki's sources (`wiki.py sources` list, show, select, due, catalog, contract, settings, check-settings)
        install_source.py         the user's (never Claude's) installer into .claude/sources/: `wiki.py install-source-file <target> [<file>]` runs the whole flow here, in PowerShell too: the content from the file or stdin, the check, the diff, the prompt (answered from stdin with a file argument, else the terminal; on Windows a pipe or redirect without a file argument is refused), the writing; another instance's errors refuse only when the install causes them, older ones are a note
        sync_status.py            `wiki.py sync-status`: staleness report from raw/sync-log.md, the open questions' count, with an ontology.md its types and a hint to review it, without one an offer to derive it once the wiki has grown, and with saving on the `unsaved:` line for local commits to paths needing permission (also the SessionStart status hook)
      ingest/                     helper commands for what a reader returned
        decode_download.py        `wiki.py decode-download`: a base64 download (e.g. Google Drive) into the source cache; finds the base64 (plain, or a saved tool result's "content" or "base64Content") and decodes it; Copilot CLI's saved tool output by its bare name, from the temp folder
        expand_saved.py           `wiki.py expand-saved`: a tool result a client saved as one long line of JSON, written indented (JSON held in strings expanded) to the key's cache folder (`saved/`; copies older than a day are deleted by the next `expand-saved` run for the key) for reading by line ranges; its input found as decode-download finds it (Copilot CLI's saved output by bare name)
        file_snapshot.py          `wiki.py file-snapshot` (compare, save, clear; `--merge`): walk snapshot for readers without modified times, with a version token per item, or whose dates miss added files (`google-drive`) (any access: tools type); the saved state in the cache, or with the contract's `snapshot: repo` in the wiki at raw/state/<key>.tsv
        ocr.py                    `wiki.py ocr`: the ocrmypdf wrapper (Linux; a Windows ocrmypdf on PATH should work, untested): gives a scanned PDF a text layer in raw/ocr/
      session/                    the hooks at session start
        start.py                  the SessionStart context hooks (wiki.py hook session-start): one schema file or the status, with a first line when the clone is behind its upstream (clone_state.py) and one naming instances that don't validate (every start, resume, /clear, compaction), each as one JSON object with the same text under Copilot's key and Claude's; the first part opens with the context header: the guard marker, the plugin root and the `{wiki}` call line (`{wiki}` and `{plugin}` in skills and the schema)
        clone_state.py            the session start's line in a local session when the wiki's clone is behind its upstream, ahead of it or both: a fetch of that one branch, stopped after 5 s, then the counts (docs/adr.md, 31)
        cloud_update.py           SessionStart (startup, resume): in a cloud session, fast-forwards the setup script's wiki-tools clone the plugin runs from, when it is on a branch (wiki.py hook cloud-update; cloud/SETUP.md, "Keeping the plugin current")
        filelib.py                with_file: a file's bytes handed to a function, its result returned
      setup/                      checking or writing a wiki's setup on a machine
        wiki_check.py             `wiki.py wiki-check`: setup check for /wiki:init check mode (read-only), lint in-process; also lists Markdown outside the layout and checks the Python the hooks start (`py -3` on Windows, `python3` elsewhere)
        wiki_check_model.py, wiki_check_view.py  wiki-check's rules with their wording, from files' texts and other modules' answers to findings, and the report's form; pure
        cloud_hook_model.py       wiki-check's rule on `templates/cloud-hook.json`'s hook: a wiki with cloud sessions on has it, as it is now; pure
        copilot_allows.py         `wiki.py copilot-allows`: the wiki's allows as Copilot CLI's saved approvals, none wider than the Claude rule it comes from; the user's, from a terminal
plugins/wiki-context-mcp/         the second plugin: using a wiki from another repository (docs/adr.md, 1; how to use it: docs/wiki-context.md)
  .claude-plugin/plugin.json      Claude Code's manifest: the server and its settings (wikis, repos, python)
  .plugin/plugin.json             Copilot CLI's: hides that server (docs/dev/clients.md)
  skills/{wiki-context,wiki-review}/SKILL.md  look the wiki up before changing code; check a change against it
  agents/wiki-researcher.md       answers one question from the wiki with citations; the server's four tools only
  server/                         the wiki-context MCP server: wiki_context.py, its entry point (`<py> -I -S -X utf8 wiki_context.py serve|setup|check|log-summary`; a version gate first, compiles on Python 3.7; docs/adr.md, 4); wc_cli.py (the commands), wc_mcp.py (the MCP protocol over stdio), wc_serve.py (one server process), wc_tools.py (the tool table and argument checks), wc_setup.py (setup's lines, and check's look at the installed plugin and the registrations), wc_repo.py (the code repository it runs in), wc_log.py (the call log), wc_summary.py (log-summary's text), wc_pages.py (page reader, section slugs, the shared types), wc_git.py (running git, the wiki's reads at one commit), wc_names.py (what the wiki's ontology.md calls the keys, types and status words the server reads by fixed names), wc_queries.py (the four tools, verify, drift), wc_search.py (how well a page answers a search), wc_check.py (check's model) and wc_render.py (the result texts)
scripts/pii-check.sh, pii_check.py  repo tooling, not the plugin: the personal-data check (docs/dev/development.md, "Personal data")
scripts/dev-env.sh                repo tooling: finds uv and .venv, stops when .venv is out of date with uv.lock, and for WIKI_TOOLS_DEV_VENV=off finds Python 3.11 or later on PATH (sourced by run-tests.sh and dev-lint.sh)
scripts/dev-lint.sh               repo tooling: the lint CI runs (ruff, mypy, shellcheck, LF line endings), from .venv
scripts/review-record.sh          repo tooling: reads the record line of a review's comment: `check` derives the verdict and the health rating, `table` prints a row per pull request (docs/plans/pr-review-layers.md, "The record")
pyproject.toml, uv.lock           the dev tools (the dev group) and their lock, installed into .venv by `uv sync --locked` (docs/dev/development.md, "Dev environment"); never the plugin's
.githooks/pre-push                runs the personal-data check on every push (switched on per clone)
.github/workflows/                ci.yml (lint, tests), pii.yml (personal-data check), claude-review.yml (the review with its reviewer guide, then the refactoring review)
tests/                            run-tests.sh (runs pytest from .venv), conftest.py, test_*.py (the repo, the skills' text, the hooks, the source types and wiki-context), scripts/ (the plugin's scripts' tests, in the folders of `wikiplugin/`), codebase_story.py (the codebase modules' shared setup), contract_wiki.py (the source types' contract tests' shared setup), wiki_context_story.py (the wiki-context modules' made-up wiki and its data model, its in-memory fake and the reader-parity table), github_prs_story.py (made-up pull requests for the github-prs modules), fixtures and fixture wikis, fakes
docs/                             the pages for people using a wiki; adr.md, the index of the decisions; the roadmap
docs/dev/                         the pages for people changing wiki-tools: architecture.md (start here), development.md (set up, test, send a change), layout.md, clients.md (Claude Code, Copilot CLI and cloud sessions), source-reference.md, guard-internals.md, skills-design.md; agent-pr-flow.md, what /fix-issues-ai, /implement-feature-ai and /design-feature-ai share; review-rubric.md, the questions a pull request's reviewing agent answers (not in use yet)
docs/adr/{general,wiki}/          one file per decision: how the repo is built and changed; the plugin and the wikis
docs/plans/                       one file per detailed plan, indexed in the roadmap
```

## Where a module goes

A module of the `wiki` plugin goes in a folder of `wikiplugin/` ([decision 34](../adr.md)), the first that fits:

1. The guard loads it: `guard/`.
2. It serves one feature: that feature's folder. A new command that fits no folder gets one of its own, even for one module, with a row in `FOLDERS` (`tests/test_structure.py`) and an empty `__init__.py`.
3. Several features use it: `shared/`. If it is itself a command, or plainly part of one feature, it stays in that feature's folder, as long as everything that imports it is there or higher.

`scripts/` itself takes only what something outside starts by path or imports by name.

Some that aren't obvious:

- `contract.py` and `hookjson.py` are in `guard/`, though commands use them too: the guard's rules bind them.
- `query.py` is in `ontology/`: it reads pages by the model, and `migrate_view.py` uses its view.
- `sync_status.py` is in `sources/`, because `sources.py` imports it. It asks `save.py` about unsaved commits, so `save/` is below `sources/`.
- `install_source.py` is in `sources/`, not `setup/`: it checks a contract or an instance and writes it.

## Where a test module goes

The first that fits:

1. It tests modules of one folder of `wikiplugin/`: the same folder in `tests/scripts/`.
2. It tests several folders together: the folder that owns what is asserted, else directly in `tests/scripts/`.
3. It tests `wiki.py`, `wrapperlib.py` or `run-wrapper.sh`: directly in `tests/scripts/`.
4. Anything else (checks of the whole repo, the skills' text, `hooks.json`, a source type and its contract, `wiki-context`): directly in `tests/`.

File names are unique across the folders: test modules import each other by bare name, and `tests/process_starts.py` and `HEAVY` in `conftest.py` list them by name. A new folder goes in `FOLDERS` and in `tests/pytest.ini`'s `pythonpath`; `tests/test_structure.py` checks both. It checks the placement only of a pure module's own tests; the others are for review.
