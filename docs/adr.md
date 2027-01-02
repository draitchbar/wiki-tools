# Architecture decisions: the wiki plugin

The decisions behind how wiki-tools is built, and why. Plans and parked work are in `docs/roadmap.md`; how to use the plugin is in README.md and the pages it links. Other files cite a decision as `docs/adr.md, N`; when a change earns a new decision rather than an amendment: `docs/dev/development.md`, "Recording a decision".

One file per decision: `docs/adr/general/` for how the repo is built and changed, `docs/adr/wiki/` for the plugin and the wikis. Numbers run across both.

## General

| # | Decision | In one line |
|---|---|---|
| 6 | [Tests: unit, functional, end to end](adr/general/06-tests-unit-functional-end-to-end.md) | Each case at the lowest layer that can show it; the process boundary in a few chosen cases; live checks by hand. |
| 7 | [Changes through pull requests, checked on both platforms](adr/general/07-changes-through-pull-requests-checked-on-both-platforms.md) | Lint and tests on Linux and Windows before every merge. |
| 8 | [Public from a fresh history, with a personal-data check](adr/general/08-public-from-a-fresh-history-with-a-personal-data-check.md) | No personal data anywhere; checked before the push and in CI. |
| 9 | [Two coding agents, one set of rules](adr/general/09-two-coding-agents-one-set-of-rules.md) | Claude Code and Copilot CLI read the same files. |
| 13 | [Agent pull request flows](adr/general/13-agent-pull-request-flows.md) | `/fix-issues-ai`, `/implement-feature-ai` and `/design-feature-ai` hand back pull requests, never merge. |
| 14 | [The review writes a reviewer guide](adr/general/14-the-review-writes-a-reviewer-guide.md) | The Claude review answers a rubric and tells the approver what is theirs to decide. |
| 15 | [Dev tools in a locked venv, type-checked strictly](adr/general/15-dev-tools-in-a-locked-venv-type-checked-strictly.md) | `uv sync --locked` into `.venv`; `mypy --strict` on the plugin's Python. |
| 16 | [Functional by default](adr/general/16-functional-by-default.md) | Pure models, I/O at the edges; a pure module is known by its name or a list. |
| 22 | [Size and complexity limits](adr/general/22-size-and-complexity-limits.md) | ruff's per-function limits at their defaults and a 600-line cap per module; older code carries a `noqa` or a ceiling. |
| 28 | [Short decisions, pages that scan, few comments](adr/general/28-short-decisions-pages-that-scan-few-comments.md) | A decision is about 200 words, a long page starts with a TL;DR or a table of contents, a named complex part has a diagram, a comment states an outside constraint or an interface. |
| 29 | [Engineering principles, checked by machine first](adr/general/29-engineering-principles-checked-by-machine-first.md) | Single responsibility, separation of concerns, DRY; what a machine can check blocks the pull request. |
| 30 | [A command is a model, a controller and, for a report, a view](adr/general/30-a-command-is-a-model-a-controller-and-for-a-report-a-view.md) | The model returns values, `main` parses and writes; an expected outcome is a return value; no CLI framework. |
| 34 | [Folders by feature over a guard and a shared folder](adr/general/34-folders-by-feature-over-a-guard-and-a-shared-folder.md) | One package, `wikiplugin/`; a folder imports only itself and lower ones, and a test checks it. |

## Wiki

| # | Decision | In one line |
|---|---|---|
| 1 | [The wiki plugin: enabled per wiki, runnable from any clone](adr/wiki/01-the-wiki-plugin-enabled-per-wiki-runnable-from-any-clone.md) | Everything the wikis need under `plugins/wiki/`, enabled in each wiki, no fixed path; using a wiki from another repository is a second plugin. |
| 2 | [Source-neutral skills and pluggable sources](adr/wiki/02-source-neutral-skills-and-pluggable-sources.md) | Types and instances; the core names no source, server or tool. |
| 3 | [The guard: a guardrail that fails closed](adr/wiki/03-the-guard-a-guardrail-that-fails-closed.md) | One hook checks every tool call, only for what settings rules can't express or a client doesn't read. |
| 4 | [Python behind one entry point](adr/wiki/04-python-behind-one-entry-point.md) | Python 3.11+ standard library, started through `wiki.py` (one MCP server entry point excepted); no shims or launchers, only a tombstone. |
| 5 | [Codebase research](adr/wiki/05-codebase-research.md) | `/wiki:research` answers from code through capped research agents on a strong model, with no code index. |
| 10 | [Tool-neutral source types](adr/wiki/10-tool-neutral-source-types.md) | A type lists operations; each instance binds the reader on its machine. |
| 11 | [Reader binding: a skill and a machine-readable binding](adr/wiki/11-reader-binding-a-skill-and-a-machine-readable-binding.md) | `/wiki:bind-reader` tests the reader and drafts `reader` and `reader_deny`. |
| 12 | [Unattended ingest defers its questions to a file](adr/wiki/12-unattended-ingest-defers-its-questions-to-a-file.md) | Never asks, never guesses; questions go to `open-questions.md`. |
| 17 | [Connector names per surface come from a plugin table](adr/wiki/17-connector-names-per-surface-come-from-a-plugin-table.md) | Each connector rule is emitted under its local name and, with cloud sessions on for the wiki, its cloud names. |
| 18 | [Saving to the wiki's remote through a core script](adr/wiki/18-saving-to-the-wiki-s-remote-through-a-core-script.md) | `wiki.py save` pushes to a pinned URL; the model never gets `git push`. |
| 19 | [The plugin updates itself at the start of a cloud session](adr/wiki/19-the-plugin-updates-itself-at-the-start-of-a-cloud-session.md) | A `SessionStart` hook fast-forwards the cloud clone to `main`; the guard protects the clone. |
| 20 | [A cloud session gets the plugin from its environment](adr/wiki/20-a-cloud-session-gets-the-plugin-from-its-environment.md) | The environment's setup script clones wiki-tools and `CLAUDE_CODE_PLUGIN_DIRS` loads it; nothing is vendored into a wiki. |
| 21 | [Unattended Copilot runs are out of scope; no start command](adr/wiki/21-unattended-copilot-runs-are-out-of-scope-no-start-command.md) | Wikis start with plain `claude` or `copilot`; Copilot is supported interactively, unattended runs use Claude Code. |
| 23 | [Two clients, one plugin](adr/wiki/23-two-clients-one-plugin.md) | One entry point, hooks, context and skills serve Claude Code and Copilot CLI; the guard has no client switch. |
| 24 | [OneNote unattended in a cloud routine; source state in the repo](adr/wiki/24-onenote-unattended-in-a-cloud-routine-source-state-in-the-repo.md) | The reader plugin loads in a routine with its refresh token as a network secret; `snapshot: repo` keeps a source's state in `raw/state/<key>.tsv`. |
| 25 | [Cloud sessions are opt-in per wiki](adr/wiki/25-cloud-sessions-are-opt-in-per-wiki.md) | A `cloud` section in the committed `.claude/settings.wiki.json`, read from HEAD, off when missing; off, a cloud session runs no source and doesn't save, and no cloud-name rules are emitted but a limited tool's denies. |
| 26 | [Google through its own MCP servers](adr/wiki/26-google-through-its-own-mcp-servers.md) | Drive, Gmail, Calendar and Tasks through Google's remote servers with read-only sign-ins, in both clients; the claude.ai connectors an alternative in Claude. |
| 27 | [Save resolves rule-shaped conflicts and lists the commits it asks about](adr/wiki/27-save-resolves-rule-shaped-conflicts-and-lists-the-commits-it-asks-about.md) | The merge resolves what fixed rules decide, a permission refusal names its commits, and sync-status warns of unsaved protected changes. |
| 31 | [A local session start says when the clone is behind](adr/wiki/31-a-local-session-start-says-when-the-clone-is-behind.md) | The status part fetches the branch checked out, for at most 5 s, and reports behind, ahead or both; it never pulls. |
| 32 | [ontology.md raises its format number only for what it uses](adr/wiki/32-ontology-md-raises-its-format-number-only-for-what-it-uses.md) | `format` 2 only with a form that needs it; an older plugin refuses the file and asks to be updated. |
| 33 | [The guard limits a tool's inputs to what a contract states](adr/wiki/33-the-guard-limits-a-tool-s-inputs-to-what-a-contract-states.md) | A contract's `limited_tools` gives the values a tool's inputs must have; what that leaves open is accepted. |
