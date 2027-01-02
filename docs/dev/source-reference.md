# Source reference

How sources work in detail: contracts, instances, reader bindings, cloud names and the `sources` commands. For changing a contract, a reader form or the code behind them. The design in short: [architecture.md](architecture.md#sources); setting up a source: [sources.md](../sources.md).

**Contents**
- [Types and instances](#types-and-instances)
  - [Research types](#research-types)
  - [Tool-neutral types](#tool-neutral-types)
- [Adding or promoting a standard type](#adding-or-promoting-a-standard-type)
- [The `sources` commands](#the-sources-commands)
- [What the core may know](#what-the-core-may-know)
- [Reader binding](#reader-binding)
  - [Selection](#selection)
  - [Cloud names](#cloud-names)
  - [Session surface](#session-surface)
  - [Build steps](#build-steps)
- [State in the wiki's repository](#state-in-the-wikis-repository)
- [OneNote reader](#onenote-reader)
- [Proton Drive reader](#proton-drive-reader)

## Types and instances

- **Source type**: a `SOURCE.md` contract. The template, `plugins/wiki/templates/source-type/SOURCE.md`, explains each field.
  - **Frontmatter** (flat, bash-parseable): access kind, platforms, the parameters an instance must supply, the state it needs, `cite_prefix`, allowed read and bookkeeping tools, forbidden tools, limited tools ("Limited tools", below), guard words and wrapper scripts. A tool-neutral one may add `probe` (what a session tests first) and `cursor_groups` (operations that stand or fall together).
  - **Body:** one section per operation, **Check**, **List new**, **Fetch**, **Mark ingested**, **Cite**, **Resolve citation**, plus **Caveats**. Optional: **Data model**, page types, relations and competency questions that `/wiki:init` may offer; they are suggestions, not the wiki's model.
- **Standard types** live in `plugins/wiki/sources/<type>/`: `gmail`, `google-drive`, `ms-teams`, `jira`, `proton-files`, `local-folder`, `codebase`, `onenote`, `notion`, `github-prs`.
- **Local types** live in a wiki's `.claude/sources/types/<type>/`. They have no test harness, and can't reuse a standard type's name.
  - They may ship wrapper scripts. New ones are Python, stdlib only, using the shared checks of `wrapperlib.py`, and are run as `wiki.py run <type> <wrapper>.py`, as the standard `local-folder`'s `read.py` is.
  - A wiki's existing bash wrappers stay in their plain form. One that sources the plugin's old bash library (removed 2026-12-20) no longer runs, and `wiki-check` fails it until it is ported to Python.
- **Source instance**: a wiki's use of a type, `.claude/sources/instances/<key>.md` (type, parameters, agreed state fields).
  - The key is the `/wiki:ingest <key>` argument and names the state lines (`last_checked_<key>`, ...) in `raw/sync-log.md`.
  - One wiki may have several instances of one type. `raw` (built in) and `all` (`/wiki:ingest all`) are reserved and can't be instance keys.
  - `folders_checked_<key>` (`ms-teams`, folder listings with modified times): its own state field, the UTC date a folder walk started, written only by a "list folder: modified times yes" reader (the snapshot mode leaves it alone). The next bind adds it to an instance; missing counts as never, so the first run walks every folder in full.
- **Manual key**: a `last_checked_<key>` line with no instance file (e.g. `web`). Its material enters via `raw/` or as user statements; sync-status and `wiki.py sources list` show it, `/wiki:ingest` can't read it, and lint accepts citations starting `<key>:`. Add one with `/wiki:add-source manual <key>`.
- **Read-only by contract** (except `access: tools`, below). The only writes a type may declare are narrow bookkeeping; no standard type declares one, and a wiki-local type may. The guard reads every contract and instance at hook time; `.claude/sources/` and `plugins/wiki/sources/` are protected, so Claude drafts these files and you save and commit them.

### Research types

A type with `mode: research`, e.g. `codebase`, is for a source too large or too fast-moving to ingest. `/wiki:ingest` refuses it and sync-status leaves it out. `/wiki:research <key> "<question>" [--critique] [--worktree]` researches it on demand:

- **The main session** plans and dispatches up to 10 `wiki:source-researcher` agents per step (at most 5 steps), with notes in `~/.cache/wiki-sources/<wiki>/<key>/runs/`.
- **Every brief** is scoped by the run's search paths, from the contract's **Research**, e.g. `codebase`'s 2 to 6 pathspecs in `plan.md`.
- **A long operation** the contract names (`codebase`'s `fetch`) is started by the main session itself.
- **An optional `wiki:critic`** checks every claim through its own agents (at most 3 rounds).
- **Findings** are merged into existing pages, cited at a pinned commit. The shared schema tells wiki sessions to check such citations for drift before answering from them.
- **With `agent_only: yes`** the main session can't read the source at all; only subagents can. The guard blocks its Read, Grep and Glob there, and every wrapper operation outside the contract's `main_ops`.

### Tool-neutral types

A type with `access: tools` (`onenote`, `notion`, `proton-files`, `jira`, `google-drive`, `ms-teams`, `gmail`) names no tools. It lists the operations it needs (list sections, list pages, read a page, ...), and the session uses whatever this machine supplies for them: a CLI, a skill or an MCP server. The contract allows no tools (only its own cache folder may be allowed); the allow and deny rules come from each instance's binding ([Reader binding](#reader-binding)).

How read-only is kept is in each contract's Caveats:

| Type | What keeps it read-only |
|---|---|
| `onenote` | **The connection's scope** (Graph `Notes.Read`). Check reports the scope and warns if it can write. |
| `proton-files` | **The reader's read-only operations**, since Proton has no read-only sign-in: the `proton` plugin's MCP server, read commands only, and its own hook. The contract still denies and guards the `proton-drive` CLI itself (`forbidden_tools`, `guard_words`), so only the reader reaches it. |
| `jira`, `google-drive`, `ms-teams`, `gmail` | **The connection's access or scope** (`drive.readonly` for Drive and `gmail.readonly` for Gmail, where the reader can have them; the Graph read permissions for Teams) **and the deny rules for the reader's write tools** (the instance's `reader_deny`). |
| `notion` | **The deny rules for the reader's write tools** (`reader_deny`), by exact name: no read-only sign-in is known. Check, and each run that can show the scope, warns about a write tool no deny names. |

What some of them keep as state, and how they stay inside their parameters:

- **`google-drive`** keeps a date state beside its state in the repo (`raw/state/<key>.tsv`, `snapshot: repo`).
- **`onenote`** has a cursor on the section modified time and a row per page (id, path, hash) in the wiki's `raw/state/<key>.tsv`. So edited pages come back, and local and cloud runs share what was seen. Page modified times from Graph can't be trusted.
- **`notion`** has only the date state, which stays where it is after a failed or incomplete listing. The sync-log history names each page read or left, so a page edited on the day it was read, or never read at all, is found again. It keeps no page state in the repo, as `google-drive` does: that would find every move and edit, but costs more upkeep and a transition for instances already in use. Take it up if the date rules miss pages.
- **`proton-files`:** the session passes the instance's `roots` to the reader on every call that takes them, and the file's root as download's base. This is a reader-side check, weaker than the wrapper that read them from the instance before 2026-11-07.

## Adding or promoting a standard type

In a session in wiki-tools, `/new-source-type <type>` or `/new-source-type promote <wiki path> <type>`. It researches the connector or CLI read-only, fills the contract, writes the wrapper, tests and guard fixtures, and ends with a green `run-tests.sh`. Promotion is your call, when a local type has proved useful.

## The `sources` commands

`{wiki} sources list|show <key>|select <key> [<name>...]|due|catalog|contract <type> [--section <name>]...|settings [<type>... [--key <key>]]|check-settings`, run in a wiki, shows what the skills see.

- **`due`** is what `/wiki:ingest all` ingests: every source last checked before today, oldest first (`raw` only when sync-status doesn't find it unchanged). The rest is under Not due (checked today, nothing new in `raw/`) or Skipped, with the reason:
  - research, `never`, **Check needed**, invalid, not available on this platform, manual key, unreadable date;
  - no reader in this session (e.g. a local command in a cloud session);
  - no root on this machine: an `access: filesystem` instance none of whose `roots:` exists here. `show` and `select` refuse it, saying to add this machine's path to `roots:`.
- **`show <key>`** prints the instance's state, reader lines and instance file, then the contract's path and section names (`top` first) with the command to read them, not the contract.
- **`contract <type>`** prints the whole contract. With `--section <name>` (repeatable) it prints only those parts, in contract order: `top` (the frontmatter and the text before the first `##` heading) or a `## <name>` section (a heading inside fenced code isn't one). An unknown name exits 1 with the list.

The ingest, audit and clarify skills read a contract by section as each step comes (`/wiki:ingest`), so none of their reads is long enough to spill to a file (issues #165, #228). `/wiki:bind-reader` reads by section too, all before its first question: the top, **Bind** and **Caveats**, then **List new** and the sections **Bind** points to. `/wiki:add-source` still reads the whole contract.

## What the core may know

The core (skills, schema, scripts, guard, templates) knows no particular source or reader (`docs/adr.md`, 2).

- **The rule:** the core may read any key of a contract or an instance and act on it. It may not branch on a type, server or tool name, or hold a list of them; an example after "e.g." is fine. `tests/test_source_neutral.py` checks the code, review the prose. User guides may name types.
- **Two data files hold server names,** and are read like a contract: `connectors.md` ("Cloud names", below) and `copilot-reads.md`, the read tools a Copilot session may call without a binding, for a question you ask. What such a read returns only answers you: the schema keeps it out of pages and citations, which the guard can't check.
- **Other exceptions:** `limited_tools` is generic: the core reads the tool and its values from the contract. The limit on a dispatcher's tool ("Reader binding", below) is generic, but has one user today, so it could move to a reader plugin. The folder snapshot (`{wiki} file-snapshot`) is generic and stays in the core: it compares a walk with the saved one by a version token per item (a size, a time or a hash). The guard's refusal of GitHub's MCP tools is a protection, not a reader. Hosts are outside the rule: `save.py` calls GitHub's REST API when the remote is on GitHub, and `wrapperlib.py` picks the `gh` account a wrapper uses.
- **Read-only without permission rules:** where these can't keep a type read-only, its wrapper allows only listed operations. A wrapper may send a POST only as a GraphQL query whose text is a constant in the wrapper, checked by a test.
- **A reader with code** is a plugin beside `wiki`, bound through the MCP server it ships, like any connector. The core has no lookup, runtime or guard opening for such plugins. Such a reader may write the rows `{wiki} file-snapshot` reads, a documented format, as the `onenote` reader does.
- **Not taken: a plugin that holds only a reader's notes,** so that a contract names no connector. Built for `ms-teams`, it took about 430 lines in the core, six mechanisms and a migration in each wiki, to move about 25 lines of prose. Until a type has a second reader or a reader brings code, a type's `SOURCE.md` names the readers seen working (`docs/roadmap.md`, **Reader plugins for connector workarounds**).

## Reader binding

How a tool-neutral instance names its reader, and why it is done this way: `docs/adr.md`, 11.

- **The bind:** `/wiki:add-source` records which reader the user means to use; `/wiki:bind-reader <key>`, run in the main session of the client being bound (Claude Code local or Copilot CLI), then drafts the instance's binding, has you install it and tests it, in that order in both clients, following the contract's `## Bind` section. The bind is merged: it keeps the other client's items and adds this session's. It ends with the line that updates the other client's copy of the plugin, since an older copy can't use an item form it doesn't know ("Newer forms", below). A copy from before the `mcp:` form does worse: its guard ignores an `mcp:` deny item, so update it before the other client's next session.
- **Until the bind** the guardrail is weaker: the rules for a reader's tools, its write denies included, come from the instance, so `{wiki} sources settings <type>` prints none of them. An unbound instance can't ingest.
- **During the tests:** in Copilot a tool no installed binding names is refused, or left to Copilot's prompt, so no test can count on a call before the install. Read-only during the tests rests on the installed denies and on your answers at the prompts: a plain "Yes" in Claude Code; in Copilot "don't ask again" for a bound read tool, never for a write tool.
- **`reader`** (a frontmatter list): `<operation>: <item>`, the operation as the contract's `operations` names it. Frontmatter lists are read literally, not as YAML, so a quoted item is refused. An item is
  - a literal, `mcp__<server>__<tool>`: the tool's Claude name, never usable in Copilot;
  - `mcp:<server>/<tool>`: for both clients, when both have the server under that key (no `__` in it, no `_` at its end). For the settings and the guard it is its literal too. With ` @copilot` at the end, a server only Copilot has, with no Claude rule;
  - a shell rule, `Bash(…)` or `PowerShell(…)`.
- **Alternatives:** several items for one operation are alternatives; it is usable when any of them is. One tool may serve two operations, but not stand twice under one. Refused across the wiki: one tool bound with and without `@copilot`, and an `mcp:` item whose Copilot name (`<server>-<tool>`) another bound or denied tool has too.
- **Limits:** an MCP item may end in one `<field>=<value>` (before `@copilot`), such as a dispatcher's `name=listJiraProjects`. The guard refuses a limited tool called with another value, which no settings rule can express. One item without a limit, anywhere in the wiki, frees the tool for every instance; within one instance the two together are refused.
- **`reader_deny`:** the reader's write tools, in the same forms, without limits. Each becomes a deny rule in Claude's settings (none for `@copilot`), and the guard refuses it in both clients (`docs/dev/guard-internals.md`, "Source denies").
- **Newer forms:** an unknown `<word>:` form or `@<word>` marker in `reader` is valid but never used ("needs a newer wiki plugin": INFO in `wiki-check`, a `Note:` at install), and the guard refuses the tools it names unless another item binds them. In `reader_deny` it makes the wiki broken, as does a malformed `mcp:` item, since a deny the guard can't read must not be dropped; any other invalid deny item is refused by validation only.
- **`copilot_names: <server>[,<server>...]`:** the servers whose plain `mcp:` items were bound or checked in Copilot (validation refuses a listed server no `mcp:` item of `reader` names). The guard takes those items' Copilot names as known, and once every instance is bound, each MCP operation with such an item or an `@copilot` one (an optional operation of the contract may have none), the wiki is bound for Copilot and other servers' tools go to Copilot's prompt there (`docs/dev/guard-internals.md`); `wiki-check` names an instance that isn't, as INFO. It lists servers, not the whole instance, so a line kept by mistake can't vouch for a server added later. `/wiki:bind-reader` keeps it up to date; the instance file is protected, so a session can't forge it.
- **`reader_allow`** (unquoted): allow rules the binding needs beyond its operations, only a cache rule (`Edit(~/.cache/wiki-sources/**)` or `Edit(~/.cache/wiki-sources/*/*/<path>)`; an older core helper script item, `Bash(bash */scripts/<script>.sh *)`, stays valid but is never rendered, and `wiki-check` reports it as no longer needed: the call form needs no rule). Only these shapes, because a rule `check-settings` verifies looks legitimate. The guard ignores the list, and a `reader_allow` alone doesn't make an instance bound.
- **`recommended_tools`** (in the contract): `<rule> (<operation>)`, a cache rule that spares a prompt, never one that protects; `gmail`, `google-drive` and `proton-files` name the cache `Edit` rule for their download. It is drafted as a `reader_allow` item, copied as written: validation then refuses any other cache item but the broad one, since a rule narrowed by hand can cover a folder nothing writes to. Until an instance has it, in `reader_allow` or in the wiki's settings (`sources settings <type> --key <key>` prints it), `check-settings` and `wiki-check` report it, WARN when the instance binds the operation it serves, INFO otherwise, never a failure.
- **`## Reader`** (a section in the instance's body): the fixed arguments. Notes for one reader go under `### mcp:<server>` or `### mcp__<server>` and are shown only where that reader is usable.
- **Checks:** instance validation checks the binding against the contract. `{wiki} sources settings` and `check-settings` give its allow and deny rules, `reader_allow` included, met in the wiki's or your user settings, except the cloud names below, which count only from the wiki's own `.claude/settings.json`. `check-settings` notes a `reader_allow` rule met only in your user settings as enough locally but not for a cloud session or routine, lists under `stale` every helper-script allow, and flags misspelled settings keys, since one can make Claude Code ignore the whole file, denies included. `install-source-file` refuses a new item that names a GitHub server; one already installed stays valid, but the guard refuses its tools.

### Limited tools

A contract of any access type may limit an MCP tool the session has, so that a source can use it only for what the instance names (`docs/adr.md`, 33):

```yaml
limited_tools:
  - mcp__<server>__<tool> owner/repo={repo} access=read
```

- **An item** is the tool's name (a list item, or the one value on the key's own line), then one or more `<input>=<value>`, single spaces between. Inputs are top-level inputs of the tool. A value is a literal (letters, digits, `_ . : -`) or `{<parameter>}`, a parameter of the instance. `<input>/<input>={<parameter>}` splits the parameter at its one `/` over the two inputs. No input twice.
- **Per instance:** each instance of the type gives each item one entry, with its own parameter values; the parameter has exactly one value, on its line or as a one-item list. A call passes when every input of one entry is a string with its value; a parameter's value is compared without regard to case, a literal exactly.
- **Entries add up:** a call passes when any one entry of the tool matches, and the entries come from every item, instance and type that names it. So a second item for a tool, in this contract or another type's, widens what is allowed; it never narrows it.
- **Refused by the guard:** any other value, a missing input, an input that isn't a string (`docs/dev/guard-internals.md`, "Limited tools"). An input the item doesn't name is not checked.
- **Fail closed:** an instance whose parameter is missing, has several values or doesn't split makes the wiki broken, and the tool is refused. So does an item that doesn't parse, but only when the type has an instance in the wiki: with none, the guard doesn't read the item. Validation reports both, and a `{<parameter>}` the contract's `parameters` doesn't list.
- **No reader binding frees it,** and the limit holds under the tool's name as written. A wiki with no instance of the type is not affected.

### Selection

An ingest (unattended too), audit, research run or clarify re-read first picks its reader (`plugins/wiki/skills/ingest/reader-selection.md`; `docs/adr.md`, 11 and 12):

1. It looks up the bound tools in the session's tool list and runs `{wiki} sources select <key> [<name>...]` with the names it found.
2. `select` picks per operation the first item in binding order the session has, applies required operations and cursor groups, and prints the selection and the probe call. Exit 4, no reader in this session, skips the source with nothing changed.
3. The run makes the probe call before any state, cursor or cache change. A probe error is a failed Check.

**When a tool is missing.** Selection, not Check, finds a bound tool missing from the session: `select` exits 4 for a required operation with no item there. The fix depends on the surface:

- **Locally** a tool is gone, so the ingest stops and starts `/wiki:bind-reader <key>`.
- **In a cloud session,** attach the connector to the session or routine (a tool `show` lists as `cloud: unknown` can't run there yet).
- **In Copilot,** configure or sign in to the `mcp:` server (`/mcp auth <server>`), with `/wiki:bind-reader` only when the instance has no Copilot items.

A recommended or optional operation with no item is unbound in that session, and Check says so and goes on. Check starts `/wiki:bind-reader` when there is no `reader` list (for `ms-teams` also when an operation a parameter the instance uses needs has no item). A new connector or reader is therefore a new instance file, not a new contract.

### Cloud names

A claude.ai connector's tools have other names in a Claude Code cloud session, which reads only the committed settings. `plugins/wiki/sources/connectors.md` lists the connectors whose cloud names are known: Gmail, Microsoft 365, Atlassian (`docs/adr.md`, 17).

**With cloud sessions on** for the wiki (`docs/adr.md`, 25):

- **The rules** of such a connector come under each of its cloud names too (`mcp__Gmail__…` for `mcp__claude_ai_Gmail__…`), so a wiki bound locally also runs in a cloud session. Microsoft 365 and Atlassian have two each, with an underscore and with a hyphen, each matched exactly.
- **A tool bound only with a limit** is denied under its cloud names.
- **Selection** uses the cloud names first and the bound one when the session lacks it, and exits 4 when neither is there (attach the connector).
- **`{wiki} sources show <key>`** prints each tool's cloud names.

**With cloud sessions off** (no `cloud` section in the committed `.claude/settings.wiki.json`, the default):

- **`sources settings`** prints local names only but the cloud-name denies of a tool bound only with a limit.
- **`check-settings`** asks for no other cloud-name lines and lists those of its bindings still present as no longer needed (INFO).
- **`show`** lists no cloud names but those denies.
- **In a cloud session no source runs:** `list` says so, `show` and `select` refuse, `due` skips every source, `raw` included.
- **A `reader_deny` rule's cloud-name deny** then holds in the guard only, which denies it under every cloud name.
- **A tool bound only with a limit** stays denied under each of its cloud names by a settings rule whatever the setting: `sources settings` prints it, `check-settings` and `wiki-check` require it, `install-source-file` lists it when it is missing. The guard's limits hold only under the bound name (`docs/adr.md`, 25).

**In a cloud session** an operation whose tool is denied there (`cloud: denied`) is unbound. A bound instance whose cloud-name rules the wiki's settings lack gets **Check needed: cloud rules missing from .claude/settings.json** from `show` (and `due` skips it). Its contract stops the source until the lines are added and committed, so an ingest never runs there with the reader's write tools undenied.

- **Accepted gap:** while a source file is broken, the guard refuses a reader's tools under their bound names only, so a bound read tool passes under its cloud name. Write tools stay denied: by the settings with cloud sessions on, and by the guard's own cloud-name denies while it can read `connectors.md`.

### Session surface

`{wiki} sources` reads `COPILOT_CLI` (non-empty: Copilot) and `CLAUDE_CODE_REMOTE=true` (Claude cloud), else Claude local. It judges each `reader` item for that surface by the item's form, never by the source type: available, configured but unverified, not usable, or "needs a newer wiki plugin". The guard reads neither variable (`docs/dev/guard-internals.md`).

- **In a cloud session** a shell rule is not usable, nor is a paired connector tool bound only with a limit. Every other MCP item is configured, unverified, a connector without a pair and a reader plugin's tools (`mcp__plugin_…`) too, so `due` doesn't skip them.
- **`@copilot` items** are for Copilot alone.
- **In Copilot** a literal MCP item is not usable and an `mcp:` item is configured, unverified (the guard knows its exact Copilot name, `docs/dev/guard-internals.md`), so an instance bound only by literals is "no reader in this session" there.
- **In Copilot on Windows,** which runs PowerShell, a `Bash(bash …)` item is not usable, and an instance bound only by such items is "no reader in this session".

An instance with no usable item, or a required operation with none (a cursor group is all or nothing), is **no reader in this session**: `list` says "no" with the reason, `show` refuses (exit 1) and `due` skips it.

- **An all-local cloud binding** says "no (its reader is a local command; not in a cloud session)".
- **A required operation** bound only by local commands, or only by a paired limited-only item, is out in the cloud too (a connector alternative for it keeps the instance available).
- **`show` prints item states** only for a binding with `mcp:` or newer-form items (a `plugin:` item is a newer form since W1), a contract with `probe:` or `cursor_groups:`, or in a Copilot session.

### Build steps

The steps that built this, as comments and tests name them: **J1** the item forms and the session surface, **J2** the guard's exact Copilot names (`docs/dev/guard-internals.md`), **J3** the merged bind, `sources select` and the probe, **O1** `copilot_names` and what it opens, **W1** the `plugin:` form and its two keys withdrawn ("OneNote reader", below): a reader plugin is bound through its MCP server.

## State in the wiki's repository

A contract with `snapshot: repo` keeps an instance's state in `raw/state/<key>.tsv`, not in the local cache, so every machine and a cloud routine share it (`docs/adr.md`, 24; `{wiki} file-snapshot`).

- **What it holds, for `onenote`:** URIs, section paths and text hashes; no titles, no text. Anyone with the repository can still test a guess of a page's whole text against a hash, so keep the repository private.
- **It must be committed.** If the wiki's `.gitignore` hides `raw/`, the call refuses and names the line. The fix: change `raw/` to `raw/*`, then add `!raw/state/` and `!raw/state/*.tsv` after it (git can't re-include a file below an ignored folder).
- **Two machines** share it once both are on the same commit, so run `{wiki} save --update` before an attended ingest. A merge conflict keeps both sides' rows. Two rows for one URI with different tokens both stay, and the next ingest that reads that page's section checks it again.
- **A `google-drive` instance without a state file** builds it in an attended ingest: that run takes its candidates by date and reports older files that neither a page nor the sync-log history names. An unattended run ingests by date and saves no state.

## OneNote reader

The reader for the `onenote` type, its setup (sign-in, the config file for a work account) and its tests live in the `onenote` plugin of `draitchbar/aitchbar-ai-tools` (`plugins/onenote/docs/setup.md` there). Here: the contract (`plugins/wiki/sources/onenote/SOURCE.md`), whose Caveats list the tools the wiki uses and the rules for allowing them; sign-in is the user's, never an allow rule.

The wiki binds the plugin through the MCP server it ships, key `onenote`, as it binds a connector:

- **Bound tools:** `status`, `notebooks`, `sections`, `pages`, `page`, `section-export` and `files`.
- **What it drafts:** a Claude literal (`mcp__plugin_onenote_onenote__<tool>`) and an `mcp:onenote/<tool> @copilot` item per operation, and the contract's nine shell denies.
- **Checks:** the guard checks the tools' text inputs (`reader_inputs`, `docs/dev/guard-internals.md`); the reader's `out_root` confines its writes.
- **No clone route:** a plugin with no MCP server can't be bound from its install; there is no clone route for OneNote and none is drafted.

## Proton Drive reader

The reader for the `proton-files` type, its CLI's recorded syntax, the CLI's setup and the reader's tests live in the `proton` plugin of `draitchbar/aitchbar-ai-tools` (`plugins/proton/README.md`; its design, the decisions and the hardening backlog in `docs/proton-design.md` there), since 2026-11-07. Here: the contract (`plugins/wiki/sources/proton-files/SOURCE.md`) and the guard word `proton-drive`.

The plugin is installed in each client and bound through the MCP server it ships, key `proton`, in both clients:

- **Bound tools:** six (`status`, `changed`, `list`, `info`, `size`, `download`), each with a Claude literal (`mcp__plugin_proton_proton__<tool>`) and an `mcp:proton/<tool> @copilot` item.
- **No denies:** the server has no write or sign-in tool.
- **Checks:** the guard checks a bound tool's text inputs (`reader_inputs`: `path`, `to`, `base`, `since`; not the `root` array), and the reader's own cache check confines `download`'s `to` to the user's cache folder.
- **Not bound:** the skill's shell route (`proton:drive`). The source doesn't run in a cloud session either (the CLI and its sign-in are local).
