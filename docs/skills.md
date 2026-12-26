# Skills

The `wiki` plugin's skills, run in a wiki session. You start the ones marked *you*; Claude can't start them itself (`disable-model-invocation`). Claude may start the others when they fit.

**TL;DR**
- Set up a wiki with `/wiki:init`, add a source with `/wiki:add-source`, bind its reader with `/wiki:bind-reader` when the type is tool-neutral, then bring material in with `/wiki:ingest`.
- `/wiki:lint` checks the whole wiki, `/wiki:audit` checks pages against their sources; both only offer fixes.
- `/wiki:save` is the only push, and off until you turn it on.
- Claude can start only `bind-reader`, `sync-status`, `research` and `save` itself; the others wait for you to type them.
- With nobody to answer, a run leaves its questions in `open-questions.md`; `/wiki:clarify` goes through them with you.

**The call form.** A skill names the plugin's scripts as `{wiki} <command> <args>` (for example `{wiki} sources list`, `{wiki} lint`, `{wiki} save --check`) and the plugin's files as `{plugin}/...`. The SessionStart context header gives both, filled in: `{plugin}` is the plugin's folder (quoted `'...'`), `{wiki}` is `<py> -I -S -X utf8 '<plugin>/scripts/wiki.py'` (`<py>` is `py -3` on Windows, `python3` elsewhere), which the guard recognises and lets through without a prompt (`docs/guard.md`, "The call form"). No skill has a `` !`cmd` `` line or `${CLAUDE_PLUGIN_ROOT}` for a script call, since Copilot CLI fills in neither, and a relative path starting with `_` or `-` is written with a leading `./`. No skill's `allowed-tools` names a plugin script (the `git`, `pdftotext` and `libreoffice` entries stay), and no skill or contract names a core `.sh` script (`tests/test_agent_files.py`). A path the call form can't carry (Claude's absolute `tool-results/*.bin`, a name with `( ) ' & !`) goes as the first line of a file below the wiki or the key's cache folder, passed as `'@<file>'` to `{wiki} ocr` or `{wiki} decode-download` (without `--key`, `{wiki} ocr`'s path file can only be below the wiki).

**Manual-only skills** (`init`, `add-source`, `ingest`, `clarify`, `lint`, `audit`, `commit-themes`; `disable-model-invocation`) start with a line saying to run only when the user typed `/<name>` and otherwise to stop and ask: Copilot CLI refuses such a skill at its `skill` tool, but a model can read the skill file and follow it by hand. A test plan therefore marks starting them as the user's step.

**The guard marker and the canary.** The context holds `Wiki guard: active (<commit>)`, ahead of the wiki-conventions part's heading (the parts may arrive in any order, so not always at the top). Nothing proves the guard runs before a session starts; the wiki's CLAUDE.md rule has the first call be the canary, and the skills that read a source (`bind-reader`, `ingest`) also run `{wiki} guard-canary <nonce>` once per session and stops unless the output holds the guard's own refusal message (`guard canary: the guard ran and refused this call`).

**Reader selection and the probe.** Every skill that reads a tool-neutral source (`ingest`, unattended too, `audit`, `research`, a re-read in `clarify`) first looks up the bound tools in the session's tool list, runs `{wiki} sources select <key> [<name>...]` with the names it found, and makes the probe call it prints, before any state, cursor or cache change (`plugins/wiki/skills/ingest/reader-selection.md`, `docs/adr.md` 12). Exit 4, no reader in this session, skips the source with nothing changed; a probe error is a failed Check; from then on only the printed items are called. The steps are a file the skills read, not part of the schema, whose parts are near the size limit for a session's context.

**Nobody to answer** (a headless or autopilot run, or a question answered "the user is not available"): the run is unattended, as `/wiki:ingest --unattended` is: each question is deferred to `open-questions.md`, nothing that needed the answer is written, and the run reports the open questions (`plugins/wiki/schema/wiki-conventions.md`).

| Skill | What it does | Started by |
|---|---|---|
| `/wiki:init <what the wiki is for>` | Sets up a wiki: **new** (empty folder), **adopt** (existing notes and files move into the layout), or **check** (reports what's missing; Claude can run its check, `{wiki} wiki-check`, itself; in a wiki without `ontology.md` it offers to derive one, unless you chose to go without). `/wiki:init review` goes over the data model. See `docs/setup.md`. | you |
| `/wiki:add-source <type> [key]` | Adds a source to the wiki and drafts its files for you to install. See `docs/sources.md`. | you |
| `/wiki:bind-reader <key>` | Binds a tool-neutral source (`access: tools`: `gmail`, `google-drive`, `jira`, `ms-teams`, `onenote`, `proton-files`) to the reader this session has, in Claude Code (local) or Copilot CLI. In both, one order: it drafts the instance file's binding (its `reader` and `reader_deny` lists, which settings checks and the guard use, a `reader_allow` list for cache allows, which settings checks verify, and a `## Reader` section), keeping the other client's items and adding this session's, with the settings lines in Claude Code (none in Copilot); you install them, it runs `check-settings`, then tests each operation with one small read-only call; in Copilot its last call is one call of a denied write tool, which the guard must refuse. It ends with the plugin copy's commit, the line to update the other client's copy, and the commit line. In a local session, an ingest's Check starts it when the binding is missing or broken, and the ingest stops until you've installed the file; in a cloud session Check stops instead and says to bind in a local session. | you or Claude |
| `/wiki:ingest <key>` | Brings new material from one source into the wiki's pages. The first ingest of a source checks it, asks for a starting point and reviews the data model. `/wiki:ingest all` ingests every source last checked before today, oldest first, each with its own commit (`{wiki} sources due`); it skips first ingests, sources with **Check needed**, research sources and sources not available here, and ends with a summary per source. A source that fails before writing anything is skipped; one that fails after stops the run. `--unattended` never asks (for a scheduled run): it refuses first ingests and **Check needed**, and leaves each unclear fact, conflicting figure or doubtful filing as a question in `open-questions.md`, with a marker on the page; an item with instructions in it is held back whole and raised as a `suspicious` question (no marker, nothing written, cited without quoting). When saving is on, `--unattended` brings in the remote's changes first and saves at the end (`/wiki:save`'s rules; changes that need your permission go to a `claude/wiki-…` branch, with a draft pull request on GitHub: merge it, then delete the branch); an attended ingest offers `/wiki:save` and never saves by itself. | you |
| `/wiki:clarify [id]` | Walks the open questions with you, oldest first: you answer (cited as your statement) or dismiss each (for a value `ontology.md` requires, it offers to make the field optional instead of dismissing; for a `suspicious` item, "fine" reads it and writes its facts under ingest's rules; dismissing keeps it out for good); it updates the marked pages, logs it and commits, one commit per question. Sync-status counts open questions at session start and after `/clear`; lint flags old ones. | you |
| `/wiki:sync-status` | Shows how long ago each source was last checked (and when `raw/` has nothing new since) and suggests what to ingest next. With saving on, warns with an `unsaved:` line of local commits that change paths needing your permission; `/wiki:save` shows them. Also runs at every session start; in a local session, a start or `/clear` first fetches the wiki's branch and says when your clone is behind GitHub or has commits not pushed (it never pulls). | you or Claude |
| `/wiki:research <key> "<question>" [--critique] [--worktree]` | Researches a question in a research source (e.g. a codebase) with parallel agents and merges the findings into pages. See `docs/sources.md`. | you or Claude |
| `/wiki:save [--check]` | Saves the wiki's commits to its own remote with `{wiki} save`, the only push: to the default branch at the URL pinned in the committed `.claude/settings.wiki.json`, off until you turn it on (`docs/setup.md`, "Saving"). It merges the remote's changes first and resolves conflicts by fixed rules, logged as a `merge` entry. Content folders are pushed freely; other paths (`CLAUDE.md`, `.claude/…`, `.gitattributes`, …) only after it shows you the diff and you answer Yes at a permission prompt. `--check` pushes nothing and never goes on to the permission call. See **Saving** below. | you or Claude |
| `/wiki:lint` | Health-checks the wiki; details below. | you |
| `/wiki:audit <page> …` | Fact-checks pages against their sources, one or more per run; details below. | you |
| `/wiki:commit-themes` | Commits the wiki's changes as one commit per theme. Never pushes. | you |

## Unattended ingest

Why `/wiki:ingest … --unattended` and `open-questions.md` work as they do (`docs/adr.md`, 12):

- **Closing a question:** in any ingest, material that settles an `unclear` or `conflict` question closes it. A `filing` question needs your answer; a `suspicious` one needs `/wiki:clarify`.
- **An answer you type into the file** (`answer: …`) is applied only by `/wiki:clarify`. While that edit is uncommitted, unattended runs refuse to start.
- **Fixed bullets per question,** so that scripts can count them.
- **No source name in an ID:** commit messages carry the IDs, and the guard refuses those words.
- **The skills are prose:** a live run checks them, not the tests.

## Research

Why `/wiki:research` runs as it does (`docs/adr.md`, 5; what a run does: `docs/sources.md`, "Research types"):

- **Model and effort:** the agents run on the session's model at medium effort, so start the session on the strongest model it offers. A smaller model or low effort gave thinner and some wrong answers. A cheaper setup must cost at least 15% less at equal quality.
- **No code index:** searches scoped to a few paths, and leaving bulk files out, are the fix for slow searches. An index must save at least 25% of the time or cost at equal quality.
- **If an index comes,** it only gives leads. It is built in the cache, never in the clone. The names kept for it are in the `codebase` contract's Caveats.

## Lint and audit

`/wiki:lint` and `/wiki:audit` reimplement ideas from [kfchou/wiki-skills](https://github.com/kfchou/wiki-skills) (MIT) on our own schema. That plugin isn't installed: it requires its own wiki layout, and its optional cross-model audit sends wiki content to OpenAI or Google.

- **`/wiki:lint`:** `{wiki} lint` runs the structural checks (frontmatter, broken links, orphans, index coverage and index dates, dates, stale pages, `status_as_of`). Then one subagent per `wiki/` folder checks for contradictions, VAT ambiguities, superseded statements, banners to update on `as_of` pages, missing cross-references (grouped per folder) and other problems within a page. The report goes to `outputs/lint-YYYY-MM-DD.md` (`-2`, `-3`, … for a later run the same day), with the findings dropped after spot-checks, and fixes are only offered; a fix also updates the page's `wiki/index.md` row. Findings the user declined, deferred or judged fine (recorded by a stable key, page paths, kind and short text, in the `lint-fix` log entry, written even when every fix is declined) are listed under "Already decided" in later reports, matched by that key exactly, carried from report to report and not offered again.
- **`/wiki:audit <page> …`:** extracts every checkable claim of each page, then runs one subagent per cited source (each read as its type's **Resolve citation** says; local files; URLs) to verify it against the source wording. Each page gets its own report, `outputs/audit-<slug>-YYYY-MM-DD.md`, one commit records them all, and fixes are only offered.

## Finding pages, and a data model

- **`{wiki} query`** finds pages by their frontmatter, on any wiki: `--type offer`, `--where status:open`, `--has decided_by`, `--page 'Jane Doe'` (a title, alias or file name: the page, its links both ways and what it supersedes) and `--summary` (types, folders and keys in use). Claude uses it with `wiki/index.md` to answer questions.
- **`ontology.md`** (optional, at the wiki's root) is the wiki's data model as one JSON block: page types with their folders and fields, typed relations, deprecated terms and the questions the wiki must answer. `{wiki} ontology show [<type>]` prints it, `{wiki} ontology check ['<page>' ...]` checks the pages against it, `{wiki} lint` includes those findings, and `{wiki} query --cq <id>` runs a question's stored query. `tests/ontology-wiki/ontology.md` is an example, and `plugins/wiki/skills/init/data-model.md` has the format. A wiki without it works as before.
- **Who writes it:** `/wiki:init` asks whether a new or adopted wiki should have one, and recommends going without for a small subject. Check mode offers to derive it for a wiki without, until you say no, and `/wiki:init review` goes over it with you. Ingest, research and clarify propose changes when material or an answer doesn't fit. A change takes your yes, one procedure (`data-model.md`, **Change procedure**) and its own `Schema:` commit; an unattended run never changes the file.
- **With an `ontology.md`, ingest and research** look a name up before they create a page, and check the pages they wrote before they edit `wiki/index.md` and `wiki/log.md`.
- **`{wiki} ontology migrate [--moves ['<page>'...]] [--apply]`** brings pages in line with a changed model: deprecated types, fields and enum values renamed, links on a relation's line made a block list, pages moved to their type's folder, templates renamed. Without `--apply` it only prints what it would do. It refuses a page that is new, ignored or not as committed, and lists what is left to do by hand.
- **At session start,** the sync-status block names the model's version and types, and suggests `/wiki:init review` at 3 or more open `filing` questions.

## Saving

What one save does (`--check` and `--update` push nothing):

```mermaid
flowchart TD
    %% part: save
    start["save.py runs: /wiki:save<br/>or an unattended ingest"] --> checks{"Config, remote and<br/>host protection in order?"}
    checks -->|"no"| refused["Nothing pushed:<br/>the commits stay local"]
    checks -->|"yes"| merge["Fetch and merge<br/>the remote's branch"]
    merge -->|"conflict"| rules["Fixed rules resolve what they decide<br/>(save_merge.py, merge_rules.py)"]
    rules --> claude["Claude resolves the rest,<br/>logs and commits the merge"]
    claude -->|"save again"| start
    merge -->|"no conflict"| paths{"Which paths<br/>changed?"}
    paths -->|"content, or allowed by you"| push["Pushed to<br/>the default branch"]
    paths -->|"symlink or submodule"| refused
    paths -->|"needs permission, attended"| ask["Claude shows the diff,<br/>the guard asks you"]
    ask -->|"yes: save --allow"| start
    ask -->|"no"| refused
    paths -->|"needs permission, unattended"| held["Pushed to a holding branch,<br/>for you to merge"]
```

`/wiki:save` runs `{wiki} save` and acts on its exit code: 0 saved (or nothing new), 1 refused, 3 a merge conflict left in progress (save first resolves what the rules below decide and prints a `resolved: <path>: <rule>` line per file it resolved whole; Claude resolves the rest). A permission refusal lists the commits it asks about as `commit:` lines. A refusal is shown with its fix and never worked around; most are yours to fix (the config, the remote, the host's protection). The conflict rules: `raw/sync-log.md` takes each source's state lines from the side with the later history row (the remote's on the same date) and keeps both sides' history rows; `raw/state/*.tsv` keeps both sides' rows (a URI with two different tokens is checked again by the next ingest); `open-questions.md` keeps both sides' blocks (a duplicate ID is renumbered); pages and `wiki/index.md` combine both sides, and two figures for one fact are both kept and raise a `conflict` question; anything else is combined, or else the remote's version is kept and what was dropped is recorded. Each merge gets a `## YYYY-MM-DD | merge | <files>` entry in `wiki/log.md`, one line per file, those save resolved included. Save leaves to Claude what no rule decides: page bodies, index rows for one page with different summaries, a history row edited on both sides, newest-first history tables, protected files and files with CRLF line endings. A conflict in a protected file (`.claude/…`) is yours to resolve. One in `ontology.md` is yours to decide (an unattended run aborts the merge).

How the push is kept to the right place (`docs/adr.md`, 18; conflicts: 27; turning it on, and which paths need your permission: `docs/setup.md`, "Saving"):

- **The target** is the URL and branch in the committed config, read from HEAD. Save takes no URL, and refuses when git's config would send the pinned URL elsewhere.
- **Git runs in a cleaned environment:** without the git settings the session's environment carries, without hooks, without a prompt for a password, and with TLS checks on.
- **Your permission** is an "ask" from the guard. A headless run can't be asked and is denied, so an unattended run uses a holding branch.
- **`origin/<base>`** is moved to the remote's branch by a save and by `--update`, when `origin` is the pinned URL. If that fails, save only warns.

Other ways, not taken:

- **A `git push` the guard lets through:** git takes the remote, the branch and the URL from config a session can change.
- **A pre-push hook:** it must be installed in every cloud VM, and `core.hooksPath` switches it off.
- **A Stop hook:** it runs after every turn and would push half-finished work.
- **A branch and pull request per run:** until one is merged, the next run ingests the same material again and the sync-log diverges.
- **Rebase:** it rewrites commits and can stop at each one.
- **A check of the content for personal data:** the wiki is private, so this is an accepted risk. What is pushed stays in the history.
- **A list of refused git settings:** constant upkeep, and it would refuse the cloud proxy's own settings.

Left open:

- A command obfuscated enough to pass the guard can push anywhere.
- `core.sshCommand` or a proxy can redirect the connection, and git's config can change between save's check and its push.
- You can allow a change without reading its diff.
- On a host other than GitHub, save can't check the protection against force pushes and deletion; it only reminds you.
- Lint findings never block a save, since a cloud session's unpushed commits are lost.
