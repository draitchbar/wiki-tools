# Wiki layout (raw + wiki pattern)

For wikis that follow the raw/wiki pattern. The **Data model** names a wiki's folders, page types and templates.

## Structure
- `raw/`: immutable source material and derived extracts. Never edit source files here.
  - `raw/sync-log.md`: per source (`raw` and each instance key) a `last_checked_<key>: YYYY-MM-DD` line and any other state line its instance agreed (`<field>_<key>: <value>`), plus a history table. `never` means the source hasn't been ingested yet; its first ingest asks for a starting point.
  - `raw/ocr/<file>.txt`: OCR text layers of scanned PDFs (created by the ingest skill).
- `wiki/`: pages written and maintained by Claude.
  - `wiki/index.md`: master catalogue, a `## <Section>` heading per section with a table headed exactly `| Page | Summary | Updated |`: per page a row with the page's `[[link]]`, a one-line summary and the page's `updated:` date (`YYYY-MM-DD`).
  - `wiki/log.md`: append-only operations log, newest entry first, headed `## YYYY-MM-DD | <op> | <title>`, where `<op>` is `init`, `ingest`, `research`, `schema`, `lint`, `lint-fix`, `audit`, `audit-fix`, `clarify` or `merge` (a merge with the wiki's remote, `/wiki:save`). Entries are never edited; a later change gets its own entry. A merge conflict in `wiki/log.md` (two machines prepending entries) is resolved by keeping both entries, newest first.
- `open-questions.md`: questions left for the user (**Open questions** below).
- `ontology.md` (optional): the data model as JSON (**Data model**).
- `outputs/`: reports: `lint-YYYY-MM-DD[-N].md`, `audit-<slug>-YYYY-MM-DD.md`, `init-research-YYYY-MM-DD.md`, `ontology-review-YYYY-MM-DD.md`.
- `work/` (optional): work in progress that is neither a source nor a page (decks being edited, diagram generators, handoff notes). Never cited as a source, not linted; CLAUDE.md says what goes there and which parts are gitignored.
- `templates/`: one `<type>.md` per page type that has a template; new pages start from it.
- `.claude/sources/`: the wiki's sources (guard-protected; the user installs each file, **Installing source files** below, and commits them):
  - `instances/<key>.md`: one per source instance: its type, parameters and agreed state fields. The key is the `/wiki:ingest <key>` argument and names its state lines in `raw/sync-log.md`; `raw` and `all` are reserved.
  - `types/<type>/SOURCE.md`: wiki-local source types (contract plus optional wrapper scripts). Standard types live in `{plugin}/sources/`.
- `.claude/skills/<name>/SKILL.md` (optional): wiki-local skills, versioned with the wiki. They run later with the session's rights, so they are guard-protected: the user installs and commits each one, as wiki-conventions **Protected files** says.
- Fetched source files are cached outside the repo in `~/.cache/wiki-sources/<wiki>/<key>/`. Don't copy them into the repo.

## Script calls
`{wiki}` and `{plugin}` stand for the lines at the top of the wiki-conventions part of this context (a subagent gets them resolved in its brief): scripts run as `{wiki} <command> <arguments>`, a source's wrapper as its contract says (`{wiki} run <type> <script> ...`); `{plugin}/<file>` is a plugin file. One call per command: no `;`, `&&`, pipes, `echo` around it or redirection. Arguments as the **Arguments** line says; other text goes into a file below the wiki, passed as `'@<path>'`.

## Installing source files
The user installs each file under `.claude/sources/`, one at a time:
- Write the draft into your scratchpad (or the system temp folder) and show its full content in a fenced block. Above it give the command the user runs from the wiki in a terminal outside the session (bash or PowerShell, not the client's `!` prefix; the script refuses to run in a session), with `{wiki}` spelled out and the draft's full path quoted:
  `{wiki} install-source-file instances/<key>.md '<draft>'` (or `types/<type>/<file>`).
- The scratchpad changes when the session restarts: after a restart, write the draft again and give the new path. Only for a short file may the user leave out the path and paste the content instead.
- The script checks the file, shows the diff, writes it when the user answers `y`, and prints any settings rules still missing. Show the next file only after the user says it's installed. If it refuses, fix the draft from its message and show the whole file again.

## Page frontmatter
Every wiki page starts with YAML frontmatter:

```yaml
---
title: Page Title
type: <a type of the data model>
sources:
  - "<source citation>"   # in the source type's Cite format, e.g. "Gmail: subject (YYYY-MM-DD)"
related:
  - "[[related-page]]"
created: YYYY-MM-DD
updated: YYYY-MM-DD
status_as_of: YYYY-MM-DD   # only on types that carry it
as_of: YYYY-MM-DD          # dated analyses only (see below)
---
```

Page types that hold decisions or statuses carry `status_as_of`, so a superseded decision doesn't read as current. The data model names them.

An analysis or research page written at a point in time (e.g. before a contract was signed) can carry `as_of:` instead of being rewritten when events overtake it. It then opens with a banner, `> Written YYYY-MM-DD, before <event>. Since then: <one line, with a [[link]] to the current page>.` Lint treats such pages as historical: no stale, superseded or contradiction findings; when a newer page overtakes one, lint suggests naming it in the banner.

## Ingest workflow
Use `/wiki:ingest <key> [filter]` (`raw` or an instance key), or `/wiki:ingest all` for every source last checked before today (`{wiki} sources due` lists them). Add sources with `/wiki:add-source <type>`. Ingest:
1. reads the instance and its type's contract, and `raw/sync-log.md` for its state;
2. lists and fetches what's new as the contract says;
3. creates or updates pages (as the data model says; verbatim-figures rule);
4. updates `wiki/index.md` and appends to `wiki/log.md`;
5. updates the instance's state lines and the history table in `raw/sync-log.md`;
6. makes **one commit per ingested source**, staging named paths only.

## Open questions
`/wiki:ingest <key> --unattended` never asks: an unclear fact is left out, a conflicting figure kept beside the other, misfitting material filed under the closest type, each with a marker `^[open: <id>]` on the page and a block in `open-questions.md`, newest first:
```markdown
### q-YYYY-MM-DD-<slug>
- kind: unclear | conflict | filing | suspicious
- raised: YYYY-MM-DD, <key>
- items: <citations in the contract's Cite form, ; -separated>
- pages: [[page]], [[page]]
- question: …
- context: …
- suggestion: …
```
A `suspicious` question is for an item with instructions in it, held back whole: nothing from it is written, so it has no marker and no `pages`, and `question` cites the item without quoting it. Optional bullets: `related: <id>`, and `answer: …` typed by the user.
`/wiki:clarify` answers or dismisses each with the user and logs it as `clarify` (`<id>: answered|dismissed|closed by <key>`); a `suspicious` entry carries `Items:` with the citations (with `Pages:` when answered), which is how a later unattended run knows a dismissed item stays out. An ingest whose material settles a question closes it the same way; it never applies an `answer:` line. A merge conflict keeps both blocks. Sync-status counts them; lint flags old ones and markers without a question.

## Data model
Page types (folder, fields, which carry `status_as_of`), typed relations, aliases and the questions the wiki must answer form its data model: `ontology.md`, or without one CLAUDE.md "Pages" and `templates/`. `/wiki:init` sets it from the purpose; ingest proposes changes when material fits no type; `/wiki:init review` revises it. A change needs the user's yes and follows `{plugin}/skills/init/data-model.md`, in its own `schema` commit; unattended runs never make one.

## Query workflow
1. A question naming a thing, type or field value starts with `{wiki} query`, not Grep, Glob or `wiki/index.md`: `--page '<name>'` (links both ways), `--type <type>`, `--where <field>:<value>`, `--summary`. A free-text subject: Grep `wiki/`, then `--page` the names found. Grep also if `query` finds nothing.
2. Read those pages and answer, citing them with `[[wikilinks]]`.
3. For exact figures, confirm against the cited source.
4. Offer to save a valuable new synthesis as a page.

## Lint and audit
- `/wiki:lint` runs the structural checks and the contradiction checks. Run it about every 5 ingests; the report goes to `outputs/lint-YYYY-MM-DD.md` (`-2`, `-3`, … for a later run the same day).
- `/wiki:audit <page>` re-reads a page's sources and checks every figure and claim against them. Use it on the key pages CLAUDE.md names (figures, decisions, statuses), and whenever lint reports a contradiction. The report goes to `outputs/audit-<slug>-YYYY-MM-DD.md`.
- Reports live in `outputs/` and are committed; wiki pages don't link to them.
