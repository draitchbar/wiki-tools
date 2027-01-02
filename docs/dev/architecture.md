# Architecture

How wiki-tools is built, for people and coding agents about to change it: the parts, how they work together, and the rules that must keep holding. Each section names the decision behind it; the exact rules are on the pages it links.

**Contents**
- [Overview](#overview)
- [The parts](#the-parts)
- [Code folders](#code-folders)
- [One entry point](#one-entry-point)
- [Sources](#sources)
- [Readers](#readers)
- [The data model and queries](#the-data-model-and-queries)
- [The guard](#the-guard)
- [What a session is told](#what-a-session-is-told)
- [Saving](#saving)
- [Clients and cloud](#clients-and-cloud)
- [Rules that must hold](#rules-that-must-hold)
- [Where to read more](#where-to-read-more)

## Overview

wiki-tools is a plugin, `wiki`, for a coding agent: Claude Code or Copilot CLI. (A second plugin, `wiki-context-mcp`, serves a wiki to sessions in other repositories: [One entry point](#one-entry-point).) A wiki is a git repository of Markdown pages. In a wiki, the agent reads sources (mail, drives, issue trackers, code) and writes cited pages.

The model does the reading, judging and writing. Code does what must be exact: checking tool calls, comparing states, linting, pushing. So the plugin has two kinds of content: prose the model follows (skills, schema, contracts) and Python that it calls or that watches it.

```mermaid
flowchart LR
    %% part: architecture
    user["You"] --> agent["Agent session<br/>Claude Code or Copilot CLI"]
    prose["Prose: skills, schema,<br/>source contracts"] -->|"loaded into"| agent
    agent -->|"every tool call"| guard["Guard hook<br/>guard.py"]
    guard -->|"passed"| wiki["The wiki's repository"]
    guard -->|"passed"| scripts["Commands<br/>wiki.py"]
    guard -->|"passed, read only"| reader["Reader: connector,<br/>MCP server, plugin"]
    scripts -->|"wrappers, read only"| sources["Sources"]
    reader --> sources
    scripts -->|"save.py only"| remote["The wiki's remote"]
```

The plugin is enabled in each wiki, never for the user, and works from any folder ([decision 1](../adr.md)).

## The parts

All of the plugin is under `plugins/wiki/`. A file-by-file list: [layout.md](layout.md).

| Part | Holds |
|---|---|
| `skills/`, `agents/` | What the model does, step by step; the research subagents |
| `schema/` | The wiki's conventions and layout, loaded into every session |
| `sources/<type>/` | One contract, `SOURCE.md`, per kind of source, some with a wrapper script |
| `hooks/hooks.json` | Starts the guard on each tool call, and the context at session start |
| `scripts/` | All Python, behind `wiki.py` |
| `templates/` | Starting files for a wiki, and for a new source type |

A wiki keeps its own side: pages in `wiki/`, collected material and state in `raw/`, its sources in `.claude/sources/`, the permission rules in `.claude/settings.json` and optional features in `.claude/settings.wiki.json`.

## Code folders

The Python of the `wiki` plugin is one package, `wikiplugin/` in `plugins/wiki/scripts/`. Each folder imports only itself and the folders below it ([decision 34](../adr.md)). `wiki.py` beside the package starts the commands.

```mermaid
flowchart TD
  %% part: folders
  entry["wiki.py"]
  setup["setup/: wiki_check.py, wiki_check_model.py, wiki_check_view.py, cloud_hook_model.py, copilot_allows.py"]
  session["session/: start.py, clone_state.py, cloud_update.py, filelib.py"]
  ingest["ingest/: decode_download.py, expand_saved.py, file_snapshot.py, ocr.py"]
  sources["sources/: sources.py, readers.py, reader_checks.py, permissions.py, settings_json.py, validation_main.py, install_source.py, sync_status.py"]
  save["save/: save.py, merge.py, merge_rules.py"]
  lint["lint/: lint.py, model.py, view.py"]
  ontology["ontology/: ontology.py, rules.py, filters.py, history.py, check.py, check_model.py, check_view.py, graph.py, graph_model.py, graph_view.py, migrate.py, migrate_lines.py, migrate_links.py, migrate_model.py, migrate_view.py, query.py, query_view.py"]
  shared["shared/: sourcelib.py, questions.py, connectors.py, validation.py, wiki_settings.py, pagelib.py, frontmatter.py, pagefacts.py, wikitext.py, synclog.py, callform.py"]
  guard["guard/: guard.py, copilot.py, contract.py, hookjson.py"]
  entry --> setup --> session --> ingest --> sources --> save --> lint --> ontology --> shared --> guard
```

- **A command** is a model that returns values, a thin controller (`main`) and, for a report, a view ([decision 30](../adr.md)).
- **A source's wrapper** (`sources/<type>/*.py`) imports only `wrapperlib.py` and its own folder, and `wrapperlib.py` only `guard/` and `shared/`; `wiki_context.py` and its `wc_*.py` (the MCP server, below) import only each other. `scripts/pii_check.py` imports nothing of the plugin.
- **A pure module** takes values and returns values, no I/O ([decision 16](../adr.md)): every `model.py`, `view.py`, `*_model.py` and `*_view.py`, and the others in the list `PURE`.
- **The check:** `tests/test_structure.py` holds the lists (`FOLDERS`, `PURE`) and checks every import. What else it checks: [development.md, "Principles"](development.md#principles).

## One entry point

Hooks, skills, contracts and the user start the plugin's code one way ([decision 4](../adr.md)):

```
<py> -I -S -X utf8 <plugin>/scripts/wiki.py <command>
```

`<py>` is `py -3` on Windows and `python3` elsewhere; the hooks look for no other Python. One form gives the same arguments in bash, Git Bash and PowerShell, and lets the guard recognise a call exactly ([guard-internals.md](guard-internals.md#how-the-guard-works), "The call form").

Python 3.10 is past its end of life, hence 3.11. Rejected: PowerShell (a second implementation); `.sh` launchers beside `wiki.py` (two forms of every call to guard and test).

- **The plugin's modules** run in `wiki.py`'s own process. It checks the Python version first; on an older Python the guard hook refuses the call and names the version needed.
- **A source's wrapper**, the plugin's or a wiki's own, is started by `wiki.py run` as a process of its own. New ones are Python 3.11 or later, standard library only. The modules it imports are never listed in the contract's `scripts:`.
- **One MCP server is the exception** ([decision 4](../adr.md)): `wiki_context.py`, in the `wiki-context-mcp` plugin's `server/`, is started outside `wiki.py`, by an MCP client (from the plugin's manifest or the user's registration) or by the user in a terminal, as `<py> -I -S -X utf8 <clone>/plugins/wiki-context-mcp/server/wiki_context.py <command>`. Its commands are `serve`, `setup`, `check` and `log-summary` ([how to use it](../wiki-context.md)). It checks the Python version first, as `wiki.py` does, and compiles on Python 3.7 up to that check. Its modules, `wc_*.py`, import only each other and the standard library, never `wrapperlib.py` (which needs `WIKI_PLUGIN_SCRIPTS`, set only by `wiki.py run`). Neither plugin imports the other.
- **`wrapperlib.py`'s public functions** are used by the wikis' own wrappers too, so they are kept and only added to.
- **Bash** is left only for a wiki's own `.sh` wrappers, started through `run-wrapper.sh` or by a plain `bash .claude/sources/types/<type>/<script>.sh` call.
- **Paths on Windows:** the scripts refuse Git Bash's mount paths (`/tmp/x`), which Python can't open; pass the path as `pwd -W` prints it. A drive path (`/c/x`) is converted. Paths below the home folder are printed as `C:/...`.

## Sources

The core (skills, schema, scripts, guard, templates) knows no particular source ([decision 2](../adr.md)). It talks to each through two files:

- **A type** is a contract, `SOURCE.md`. Its frontmatter says what an instance must supply, what state it keeps, and which tools are allowed and forbidden. Its body says how to **check**, **list new**, **fetch**, **mark ingested**, **cite** and **resolve a citation**. A wiki can have types of its own.
- **An instance** is one wiki's use of a type, under a key: its parameters, such as folders or labels.

The skills follow the contract, the guard enforces its rules, and `sources.py` shows both to the session. The key names the instance's state. What several machines must share, such as the date last checked, is in the wiki's repository.

There are two ways to read a source:

- **Ingested:** new material goes into pages. With nobody to answer, an ingest never guesses; it leaves its questions in `open-questions.md` ([decision 12](../adr.md)).
- **Researched:** a source too large to ingest, such as a codebase, is read on demand by capped research subagents ([decision 5](../adr.md)).

## Readers

A type for an online service names no tools ([decision 10](../adr.md)). It lists operations, such as "list pages" and "read a page". Each wiki **binds** them to a reader it has: a connector, an MCP server or a plugin.

- **The binding is data** in the instance: `reader` lists the tools per operation, `reader_deny` the reader's write tools ([decision 11](../adr.md)). The settings rules and the guard's checks both come from it.
- **One binding serves several clients.** A tool's name differs between Claude Code, a cloud session and Copilot CLI. An item's form says where it works, and a table maps connectors to their cloud names ([decision 17](../adr.md)).
- **Each run selects.** The session says which tools it has, `sources select` picks from the binding, and one probe call is made before any state changes. With no usable reader, the source is skipped and nothing changes.
- **A reader with code** is a plugin beside `wiki`. The core has no opening for it.

So a new reader is a new binding, not a change to the contract or the core. The forms and rules: [source-reference.md](source-reference.md).

## The data model and queries

A wiki may describe its page types, fields and typed relations in `ontology.md`; for a user: [skills.md](../skills.md#what-an-ontology-is), the format: `plugins/wiki/skills/init/data-model.md`. `{wiki} query` finds pages by their frontmatter, with or without that file. It only reads.

**Who decides to query.** The model does. The schema's "Query workflow" (`plugins/wiki/schema/wiki-layout.md`) tells it to start with `query` when a question names a thing, type or field value, to grep for other subjects or when `query` finds nothing, and then to read the pages found. No code enforces this. With an `ontology.md`, the session start names the types, and ingest and research look a name up before they create a page.

**What a call does** (`query.py`, printed by `query_view.py`):

1. **Loads the model** with `ontology.load`. Without a file, or with a malformed one, it prints a notice and goes on untyped.
2. **Reads the frontmatter of every page** under `wiki/` but `index.md` and `log.md`, at each call. There is no index or cache, so an answer is never stale.
3. **Runs one of four forms:**

| Form | Finds |
|---|---|
| `--type`, `--where`, `--has` | The pages all conditions hold for |
| `--page <name>` | The page with that title, alias, file name or path: its fields, its links both ways, its `supersedes` chain. Two pages of one name exit 1; with none, it lists the pages the name may mean |
| `--cq <id>` | What the query stored with a question in `ontology.md` finds, with every field and relation the page's type lists. Without a usable model it exits 1 |
| `--summary` | The types, folders, keys and link targets in use |

Output stops at 200 lines, with `… N more`.

**What the model adds:**

- **Old names keep working.** A deprecated type, field, relation or value and its replacement match as one, resolved by the page's type where the replacement is per type. A note names the old one. So pages needn't be migrated before they are found.
- **Links have a meaning.** A page holds a relation in one direction only; `--page` on the target shows it under the inverse's name. Untyped, a key that holds only links counts as a relation, and its inverse is `<-key`. `related` is never typed.
- **Nothing is checked.** An unknown term gets a note, not an error. Checking pages against the model is `ontology check`'s job.

**Stored questions** (`cqs`) are what the model is designed and reviewed against: `/wiki:init review` runs each. Nothing matches a user's question to one; `ontology show` lists them with their calls.

**The `wiki-context` server doesn't use `query`.** It has its own four tools and reads `ontology.md` only for what the wiki calls the few names it needs (`wc_names.py`; [decision 32](../adr.md)). A test holds its names equal to `query`'s.

## The guard

One hook sees every tool call and refuses it, asks the user or lets it pass ([decision 3](../adr.md)). It covers what the client's permission rules can't express, or what a client doesn't read.

- **It protects** the sources, its own files, files that run code later, and the remote.
- **It reads the contracts and instances at each call,** so it needs no code for a new source.
- **It fails closed.** Input it can't parse, a crash or a broken source file blocks calls.
- **It is a guardrail against accidents, not a security boundary.** It matches command text, and there is no sandbox.

What it means for a session: [guard.md](../guard.md). How it works and its gaps: [guard-internals.md](guard-internals.md).

## What a session is told

At session start, hooks load the shared schema and a status: how stale each source is, open questions, whether the clone is behind its remote ([decision 31](../adr.md)). The first lines carry the guard's marker, the plugin's folder and the `{wiki}` call line. Skills write `{wiki}` and `{plugin}` instead of a path, so no file holds a machine's path.

Skills are prose, so nothing enforces them; what must hold is in code. How they are written and why: [skills-design.md](skills-design.md).

## Saving

The model never gets `git push`. `save.py` pushes to one URL and branch, pinned in the wiki's committed settings ([decision 18](../adr.md)). It merges first, resolves conflicts that fixed rules decide ([decision 27](../adr.md)), and asks before pushing anything outside the content folders. With nobody to ask, those changes go to a holding branch.

The flow, as a diagram: [skills.md, "Saving"](../skills.md#saving).

## Clients and cloud

One set of files serves Claude Code and Copilot CLI ([decision 23](../adr.md)). They differ in tool names, hook replies and which settings they read, so the code takes both spellings, and the guard has no client switch. Copilot reads none of Claude's permission rules; a deny that must hold in both is the guard's.

Copilot CLI is supported interactively only; unattended runs use Claude Code ([decision 21](../adr.md)).

In a cloud session the environment's setup script clones wiki-tools ([decision 20](../adr.md)), and the clone updates itself at each start ([decision 19](../adr.md)). Cloud use is off for a wiki until its committed settings turn it on ([decision 25](../adr.md)).

What was tested per client, and the routes rejected: [clients.md](clients.md).

## Rules that must hold

Break one only with a new or changed decision.

| Rule | Checked by |
|---|---|
| The core names no source type, server or tool, but in its two data files | `tests/test_source_neutral.py`; review for prose |
| Imports go down the folders only; pure modules do no I/O | `tests/test_structure.py` |
| `wiki_context.py` and `wc_*.py` import no module of the repo but each other | `tests/test_structure.py` |
| The plugin uses the Python standard library only | review |
| Modules run only through `wiki.py`; wrappers only through `wiki.py run`, but a wiki's own `.sh` ones also by a plain `bash` call; one MCP server, `wiki_context.py`, outside it ([decision 4](../adr.md)) | the guard, for a session's calls |
| A guard failure blocks the call | `tests/test_hooks_e2e.py`, `tests/scripts/guard/test_guard_input.py` |
| `save.py` is the only push | the guard |
| No standard source type writes to its source | the contracts, the guard |
| Skills and contracts hold no fixed plugin path | `tests/test_agent_files.py` |
| Everything works in Claude Code and Copilot CLI, on Linux and Windows | CI for both systems; live tests for the clients |
| A wiki needs only `plugins/wiki/` | review |

## Where to read more

| Page | For |
|---|---|
| [layout.md](layout.md) | Which file holds what |
| [source-reference.md](source-reference.md) | Contracts, instances, bindings and cloud names, exactly |
| [guard-internals.md](guard-internals.md) | The guard's checks, matching and gaps |
| [skills-design.md](skills-design.md) | How the skills work and why |
| [clients.md](clients.md) | Claude Code, Copilot CLI and cloud sessions: differences and test findings |
| [review-rubric.md](review-rubric.md) | The questions a pull request's reviewing agent answers, and the form of its comment; not in use yet ([plan](../plans/pr-review-layers.md)) |
| [development.md](development.md) | Setting up, testing and sending a change |
| [adr.md](../adr.md) | Every decision, with its reason |
