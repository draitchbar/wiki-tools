# Skills

The `wiki` plugin's skills, run in a wiki session. You start the ones marked *you*; Claude can't start them itself (`disable-model-invocation`). Claude may start the others when they fit.

**TL;DR**
- Set up a wiki with `/wiki:init`, add a source with `/wiki:add-source`, bind its reader with `/wiki:bind-reader` when the type is tool-neutral, then bring material in with `/wiki:ingest`.
- `/wiki:lint` checks the whole wiki, `/wiki:audit` checks pages against their sources; both only offer fixes.
- `/wiki:save` is the only push, and off until you turn it on.
- Claude can start only `bind-reader`, `sync-status`, `research` and `save` itself; the others wait for you to type them.
- With nobody to answer, a run leaves its questions in `open-questions.md`, as `/wiki:research` does with the few you can't answer now; `/wiki:clarify` goes through them with you.

| Skill | What it does | Started by |
|---|---|---|
| `/wiki:init <what the wiki is for>` | Sets up a wiki: **new** (empty folder), **adopt** (existing notes and files move into the layout), or **check** (reports what's missing; Claude can run its check, `{wiki} wiki-check`, itself; in a wiki without `ontology.md` it offers to derive one once the wiki has about 30 pages, unless you chose to go without). `/wiki:init review` goes over the data model. See `docs/setup.md`. | you |
| `/wiki:add-source <type> [key]` | Adds a source to the wiki and drafts its files for you to install. See `docs/sources.md`. | you |
| `/wiki:bind-reader <key>` | Binds a tool-neutral source (`access: tools`: `gmail`, `google-drive`, `jira`, `ms-teams`, `notion`, `onenote`, `proton-files`) to the reader this session has, in Claude Code (local) or Copilot CLI. In both, one order: it drafts the instance file's binding (its `reader` and `reader_deny` lists, which settings checks and the guard use, a `reader_allow` list for cache allows, which settings checks verify, and a `## Reader` section), keeping the other client's items and adding this session's, with the settings lines in Claude Code (none in Copilot); you install them, it runs `check-settings`, then tests each operation with one small read-only call; in Copilot its last call is one call of a denied write tool, which the guard must refuse. It ends with the plugin copy's commit, the line to update the other client's copy, and the commit line. In a local session, an ingest's Check starts it when the binding is missing or broken, and the ingest stops until you've installed the file; in a cloud session Check stops instead and says to bind in a local session. | you or Claude |
| `/wiki:ingest <key>` | Brings new material from one source into the wiki's pages. The first ingest of a source checks it, asks for a starting point and reviews the data model. `/wiki:ingest all` ingests every source last checked before today, oldest first, each with its own commit (`{wiki} sources due`); it skips first ingests, sources with **Check needed**, research sources and sources not available here, and ends with a summary per source. A source that fails before writing anything is skipped; one that fails after stops the run. `--unattended` never asks (for a scheduled run): it refuses first ingests and **Check needed**, and leaves each unclear fact, conflicting figure or doubtful filing as a question in `open-questions.md`, with a marker on the page; an item with instructions in it is held back whole and raised as a `suspicious` question (no marker, nothing written, cited without quoting). When saving is on, `--unattended` brings in the remote's changes first and saves at the end (`/wiki:save`'s rules; changes that need your permission go to a `claude/wiki-…` branch, with a draft pull request on GitHub: merge it, then delete the branch); an attended ingest offers `/wiki:save` and never saves by itself. | you |
| `/wiki:clarify [id]` | Walks the open questions with you, oldest first: you answer (cited as your statement) or dismiss each (for a value `ontology.md` requires, it offers to make the field optional instead of dismissing; for a `suspicious` item, "fine" reads it and writes its facts under ingest's rules; dismissing keeps it out for good); it updates the marked pages, logs it and commits, one commit per question. Sync-status counts open questions at session start and after `/clear`; lint flags old ones. | you |
| `/wiki:sync-status` | Shows how long ago each source was last checked (and when `raw/` has nothing new since) and suggests what to ingest next. With saving on, warns with an `unsaved:` line of local commits that change paths needing your permission; `/wiki:save` shows them. Also runs at every session start; in a local session, a start or `/clear` first fetches the wiki's branch and says when your clone is behind GitHub or has commits not pushed (it never pulls). | you or Claude |
| `/wiki:research <key> "<question>" [--critique] [--worktree]` | Researches a question in a research source (e.g. a codebase) with parallel agents and merges the findings into pages. It asks you what only you can answer; what you can't answer now and matters for the wiki waits in `open-questions.md`. See `docs/sources.md`. | you or Claude |
| `/wiki:save [--check]` | Saves the wiki's commits to its own remote with `{wiki} save`, the only push: to the default branch at the URL pinned in the committed `.claude/settings.wiki.json`, off until you turn it on (`docs/setup.md`, "Saving"). It merges the remote's changes first and resolves conflicts by fixed rules, logged as a `merge` entry. Content folders are pushed freely; other paths (`CLAUDE.md`, `.claude/…`, `.gitattributes`, …) only after it shows you the diff and you answer Yes at a permission prompt. `--check` pushes nothing and never goes on to the permission call. See **Saving** below. | you or Claude |
| `/wiki:lint` | Health-checks the wiki; details below. | you |
| `/wiki:audit <page> …` | Fact-checks pages against their sources, one or more per run; details below. | you |
| `/wiki:commit-themes` | Commits the wiki's changes as one commit per theme. Never pushes. | you |

## Unattended ingest

An unattended run never asks. It leaves each question in `open-questions.md`:

- **Closing a question:** in any ingest or research run, material or your answer that settles an `unclear` or `conflict` question closes it. A `filing` question needs your answer; a `suspicious` one needs `/wiki:clarify`.
- **You can type an answer into the file** (`answer: …`). `/wiki:clarify` applies it. Commit the edit first: unattended runs refuse to start while it is uncommitted.

## Research

`/wiki:research` runs its agents on the session's model, so start the session on the strongest model it offers. A smaller model gave thinner and some wrong answers.

## Lint and audit

`/wiki:lint` and `/wiki:audit` reimplement ideas from [kfchou/wiki-skills](https://github.com/kfchou/wiki-skills) (MIT) on our own schema. That plugin isn't installed: it requires its own wiki layout, and its optional cross-model audit sends wiki content to OpenAI or Google.

- **`/wiki:lint`:** `{wiki} lint` runs the structural checks (frontmatter, broken links, orphans, index coverage and index dates, dates, stale pages, `status_as_of`, pages over 400 lines and `wiki/index.md` over 300). Then one subagent per `wiki/` folder checks for contradictions, VAT ambiguities, superseded statements, banners to update on `as_of` pages, missing cross-references (grouped per folder) and other problems within a page. The report goes to `outputs/lint-YYYY-MM-DD.md` (`-2`, `-3`, … for a later run the same day), with the findings dropped after spot-checks, and fixes are only offered; a fix also updates the page's `wiki/index.md` row. Findings the user declined, deferred or judged fine (recorded by a stable key, page paths, kind and short text, in the `lint-fix` log entry, written even when every fix is declined) are listed under "Already decided" in later reports, matched by that key exactly, carried from report to report and not offered again.
- **`/wiki:audit <page> …`:** extracts every checkable claim of each page, then runs one subagent per cited source (each read as its type's **Resolve citation** says; local files; URLs) to verify it against the source wording. Each page gets its own report, `outputs/audit-<slug>-YYYY-MM-DD.md`, one commit records them all, and fixes are only offered.

## What an ontology is

An ontology is a short description of what your wiki is about, kept in one file, `ontology.md`. It is optional. It says:

- **Which kinds of page there are,** and what each one records: an offer has a status and a date.
- **How pages relate:** an offer is *offered by* an organisation, a decision is *decided by* a person.
- **Which questions the wiki must answer,** such as "Which decisions are still open?"

With one, pages of a kind are described the same way, and Claude can check them and follow the links by meaning: ask what a supplier has offered, and it can look up the offers linked to that supplier instead of searching the text. A small wiki does fine without.

You don't write the file yourself. `/wiki:init` drafts it with you, `/wiki:init review` goes over it later, and it changes only when you say yes. To see it as a picture, ask Claude to run `{wiki} ontology graph`.

## Finding pages, and a data model

- **`{wiki} query`** finds pages by their frontmatter, on any wiki: `--type offer`, `--where status:open`, `--has decided_by` (more words after `--type`, or after one `--where` with the field repeated, are alternatives: `--type plant task --where season:spring season:summer`; a second `--where` narrows), `--page 'Jane Doe'` (a title, alias or file name: the page, its links both ways and what it supersedes; when no page has the name, the pages it may mean, such as `Jane Doe` for `J. Doe`, `Doe` or `Doe, Jane`) and `--summary` (types, folders and keys in use). Claude starts with it when a question names a thing, a type or a field value, and searches the text for other subjects or when it finds nothing.
- **`ontology.md`** (optional, at the wiki's root) is the wiki's data model as one JSON block: page types with their folders and fields, typed relations, deprecated terms and the questions the wiki must answer. A deprecated field or relation may have a replacement per page type, a question may ask for any of several values or types, and a list may have fixed values (`"format": 2`, only for a file that uses one of these; an older plugin asks to be updated). `{wiki} ontology show [<type>]` prints it, `{wiki} ontology graph` draws it as an SVG file to open in a browser (a box per type, an arrow per relation, highlighted when you hover over it; `--draft` draws a proposed one), `{wiki} ontology check ['<page>' ...]` checks the pages against it, `{wiki} lint` includes those findings, both the whole-wiki check and `graph --draft` note a stored question whose filter may miss pages, and `{wiki} query --cq <id>` runs a question's stored query and shows, per page, every field and relation its type declares that the page has a value for. `tests/ontology-wiki/ontology.md` is an example, and `plugins/wiki/skills/init/data-model.md` has the format. A wiki without it works as before.
- **Who writes it:** `/wiki:init` asks whether a new or adopted wiki should have one: yes, later or no, with later the usual advice. Check mode offers to derive it for a wiki without from about 30 pages, until you say no, and `/wiki:init review` goes over it with you. Ingest, research and clarify propose changes when material or an answer doesn't fit. A change takes your yes, one procedure (`data-model.md`, **Change procedure**) and its own `Schema:` commit; an unattended run never changes the file.
- **With an `ontology.md`, ingest and research** look a name up before they create a page, and check the pages they wrote before they edit `wiki/index.md` and `wiki/log.md`.
- **`{wiki} ontology migrate [--moves ['<page>'...]] [--apply]`** brings pages in line with a changed model: deprecated types, fields and values renamed (a key replaced per page type by each page's type, the replaced items of a list too), links on a relation's line made a block list, pages moved to their type's folder, templates renamed. Without `--apply` it only prints what it would do. It refuses a page that is new, ignored or not as committed, and lists what is left to do by hand.
- **At session start,** the sync-status block names the model's version and types, and at 3 or more open `filing` questions asks the agent to tell you, in its first reply, to run `/wiki:init review` first (it settles them together), then `/wiki:clarify` for the rest. In a wiki without one, it asks the agent to tell you to run `/wiki:init`, which offers to derive it, from 30 pages when every source has had its first ingest and from 50 regardless; "not now" quiets that until the wiki has twice as many pages, "no" for good.

## Saving

What one save does (`--check` and `--update` push nothing):

```mermaid
flowchart TD
    %% part: save
    start["save.py runs: /wiki:save<br/>or an unattended ingest"] --> checks{"Config, remote and<br/>host protection in order?"}
    checks -->|"no"| refused["Nothing pushed:<br/>the commits stay local"]
    checks -->|"yes"| merge["Fetch and merge<br/>the remote's branch"]
    merge -->|"conflict"| rules["Fixed rules resolve what they decide<br/>(save/merge.py, merge_rules.py)"]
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

**When a save is refused,** Claude shows the reason and the fix. Most fixes are yours: the settings file, the remote or its branch protection.

**When both sides changed,** save merges and never overwrites your work:

- Rows and questions from both sides are kept, in the sync log, the state files and `open-questions.md`.
- Two figures for one fact are both kept, and raise a `conflict` question.
- What no rule decides, Claude resolves. A conflict in a protected file (`.claude/…`) is yours, and so is one in `ontology.md`; an unattended run gives up the merge instead.
- Each merge is recorded in `wiki/log.md`.

**What to know:**

- Read the diff before you allow a change outside the content folders. Nothing checks that you did.
- On a host other than GitHub, save can't check the protection against force pushes and deletion; it only reminds you.
- Lint findings never block a save.

Turning it on, and which paths need your permission: [setup.md, "Saving"](setup.md#saving).

---

How the skills work inside, and why: [dev/skills-design.md](dev/skills-design.md).
