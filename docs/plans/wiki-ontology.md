# Plan: a wiki ontology (wiki-ontology)

Status: **P1 to P3 built** (P1 and P2 2026-12-24, P3 2026-12-25; what differs from the text below: [As built](#as-built); P3's live runs done in Claude Code and Copilot CLI, 2026-12-26); P4 left. Design 2026-12-13, approved by the owner; from three competing designs (A smallest change, B one shared module, C ontology notes in the vault), graded and distilled with A as the backbone, then reviewed in three rounds until no blocker or major was left (see [Review outcomes](#review-outcomes)). Indexed in [the roadmap](../roadmap.md) as **A wiki ontology**. Deleted when phase P4 is done; the decisions then go to `docs/adr.md` as a new decision.

**TL;DR**
- A wiki may describe its data model in `ontology.md` at its root, one JSON block: page types, fields, typed relations, competency questions and deprecations. A wiki without one behaves as today.
- `{wiki} ontology` checks, shows and migrates; `{wiki} query` finds pages by type, field, name and relation, on any wiki.
- Scripts check pages: ingest and research before each commit, lint for the rest. The guard enforces nothing.
- The model changes only after the user's yes, by one procedure: new version, deprecation, migration, a `schema` commit.
- Delivery: P1 format and checks, P2 query, P3 creation, change and review, P4 drift signals. No spike.

AGENTS.md names no modules any more, so the five new ones need no change there (section 10).

## As built
What P1 and P2 settled differently or more exactly, for P3 and P4:
- **Query workflow:** step 1 now says to start with `query`, not Grep, Glob or `wiki/index.md`: agents grepped with the first wording (risk 1). Checked in headless Claude Code sessions on `tests/ontology-wiki/`; in Copilot CLI (2026-12-26) a field question went to `query` first, a subject question to grep (#406).
- **Modules:** `ontology/rules.py` (the format's rules) and `query_view.py` (output text) are split off, by responsibility. `AGENTS.md` no longer lists modules by name, so P3's needs no change there.
- **No message named `migrate`, `/wiki:init review` or `data-model.md`** until P3, which added the pointers.
- **A CQ's `query` may name deprecated terms and replaced enum values** (section 1's text, not the table's "only live terms"): deprecating a term must not make the file unloadable. `query --cq` follows the chain; P4 adds the signal.
- **Also refused:** a type named `same`; a `folder` that starts with `wiki/`; an empty CQ `query`; a `where` value outside its enum; a `replaced_values` target that is not in `values` (so a later rename also updates the older entries).
- **Names** compare through `pagelib.fold`; a `+` or `#` that ends a word counts, so C, C++ and C# are three names.
- **A page of a deprecated type** gets one WARN with the replacement and what the page lacks for it, no ERROR for missing fields.
- **The log entry** must name `ontology v<N>` in its heading, which P3's init and change procedure must write.
- **`props`** drops YAML comments (`#` after a space, outside quotes) and doesn't report keys it can't read (one with a space); derive needs those (P3).
- **The fixture** `tests/ontology-wiki/` is a clean wiki; tests plant their problems in copies.

What P3 settled differently, for P4; `skills/init/data-model.md` is now the text of the procedure:
- **Check before index and log:** ingest and research check their pages before editing `wiki/index.md` and `wiki/log.md`, not at the commit: a model change the check calls for has its own `Schema:` commit first, which stages the log.
- **Errors from before the run** are fixed only where that needs no judgement, else left and listed in the report; they start no model change and no question.
- **Order of a change:** the yes comes before the `migrate` dry run, since the plan is made from the edited `ontology.md`; a second yes when it moves pages or does more than was shown. `migrate` runs before any hand edit, since it refuses changed pages. The commit is made without paths, so a moved page's old path goes with it.
- **`migrate` asks git** (`ls-files`, `status`) which pages are as committed, instead of comparing with the HEAD blob: converted line endings are no change, and an ignored page is refused.
- **`migrate` also** turns an inline list of links into a block list, refuses a folder that differs in case only, counts a named `--moves` page an earlier run moved as done, and lists an old template beside an existing new one as a merge by hand.
- **Derive and review** need a user who answers, never accepted defaults.
- **A required value nobody knows:** an attended ingest or research run raises an `unclear` question too; `/wiki:clarify` doesn't just dismiss it, but offers to make the field optional. An attended ingest or research run also raises a `filing` question for a change that waits for review.
- **Lint skill:** one line came early (its cross-cluster pass takes the `status_as_of` types from `ontology show`); its `migrate` offer and the rest are P4.
- **Unreadable keys:** `query --summary` names, on its second line, every key with a character outside `A-Z a-z 0-9 _ -` or a space before its colon, not only one with a space in it.
- **Modules:** migrate is four: `ontology/migrate.py` (git and files) and the pure `ontology/migrate_model.py`, `migrate_links.py` and `migrate_view.py`.
- **Optional for new wikis too** (added after P3): `/wiki:init` asks whether a new or adopted wiki gets an `ontology.md` and takes yes, later or no: later is the usual advice for a new wiki, no the one for a small subject (#425). A "no" is a line in CLAUDE.md "Pages", which stops check mode's offer; a "no" to that offer writes the same line. "Not now" writes a "No `ontology.md` yet" line with the page count, which quiets the session start's offer until the wiki has twice as many pages.
- **Two findings more** (added after P3): a WARN for a link that is in both a relation and `related` of one page, and an INFO for a stored question that filters on a term optional for its type. The INFO shows only in a whole-wiki `check` and in `graph --draft`, not in `lint`, since good questions keep it.
- **Review without signals:** `data-model.md` and the skills name none; P4 adds them where section 9 says.

## Goal and requirements
Formalize each wiki's logical schema (today: prose in CLAUDE.md "Pages" plus `templates/<type>.md`, from which lint learns the `status_as_of` types, `plugins/wiki/scripts/lint.py:150-167`) into an explicit, machine-readable **ontology** created by `/wiki:init`, for more scalable and intelligent search and upkeep; and define how it is **reviewed and updated** as the wiki evolves.

The owner's decisions (2026-12-13):
1. **Scope:** page types (definition, folder, template, required/optional fields, which carry `status_as_of`), a small set of **typed relations** (target types, an inverse, stored one way; always `supersedes`; untyped `related` stays), **aliases** (one canonical page per thing), **competency questions** (CQs: 5-15 questions the wiki must answer; drafted first, later checked). Tag vocabulary/taxonomy: later.
2. **Every wiki opts in.** Without an ontology a wiki behaves exactly as today. `/wiki:init` asks for a new wiki, and its check mode offers to derive one.
3. **The ontology is the source of truth** once present: CLAUDE.md "Pages" becomes a pointer, templates keep page bodies, lint reads `status_as_of` types from it (templates as fallback without one).
4. **Enforcement:** a deterministic `{wiki}` check; ingest runs it on its pages before committing; lint reports the rest. The guard plays no part in enforcement.
5. **Review and update:** ingest's data-model review proposes (unattended: a `filing` question, never an edit); lint adds drift signals; review is a mode of `/wiki:init` (`/wiki:init review`); one shared change procedure (version, deprecation, scripted migration, `schema` commit) used by every path; sync-status nudges.
6. **Search:** a structural `{wiki} query` over frontmatter; `index.md` stays the human catalogue. No full-text or embeddings.
7. **Protection:** the model writes the ontology only after the user's yes, in a `schema` commit; lint flags an unlogged change. No guard protection.
8. Claude Code and Copilot CLI; Linux and Windows (ADR 23).

Grading: the gate (meets the above and the repo rules), then maintenance 50%, requirements 30%, ease of setup 20%.

**Two decisions bent, with reason** (the owner sees both at hand-back):
- Decision 5 put the change procedure "in the schema". Every file in `schema/` is loaded into each session (`tests/scripts/session/test_session_start.py:250-253`) and wiki-layout is at 8,991 of its 9,000 bytes, so the procedure is a plugin file the skills read (`skills/init/data-model.md`); the schema keeps the rule and a pointer, as for `reader-selection.md` (`docs/dev/skills-design.md`, "Reader selection and the probe").
- Decision 7 said "no guard change". A session may run only the commands in the guard's `MODEL_CALLABLE` (`guard.py:465-466`, refused at `:1411`), so the set gains `ontology` and `query`: an allowlist addition, no protection changed. `ontology migrate --apply` is the second model-callable command (after `save`) that rewrites tracked wiki pages; it only does what the model may already do with Edit and `git mv`. The commit and `docs/dev/guard-internals.md` say so.

## The design in brief
- One file per wiki, **`ontology.md` at the root**: a title, one line of prose, and exactly one fenced ```json block holding the whole model. `json.loads` is the parser (no YAML in the standard library, ADR 4); the file renders in Obsidian.
- Two call-form commands: **`{wiki} ontology <check|show|migrate>`** and **`{wiki} query`** (useful on every wiki, with or without an ontology). Options take their value as the next argument (`--page 'Two words'`), the form the guard's call-form grammar admits.
- Five modules: `pagelib.py` (the page reader and link helpers, moved out of lint), `ontology.py` (load, validate, show), `ontology/check.py` (check, history, signals, lint's sections), `ontology/migrate.py`, `query.py`.
- Hooks into `lint` (status types, ontology sections), `sync-status` (a vocabulary line and the filing-question nudge, reading two files only; without a model also CLAUDE.md and the list of pages, #425) and `wiki-check` (the file is not a stray). `MODEL_CALLABLE` gains two names.
- One plugin file, **`skills/init/data-model.md`**: format, drafting rules, derive, the change procedure, review.
- `/wiki:init` drafts the model from CQs; check mode offers derive and review; **review mode** runs the CQs, walks the drift signals and applies changes through the procedure; ingest and research look a name up before creating a page and check their pages before committing; a contract may suggest types in an optional `## Data model` section (codebase does).

## 1. The ontology file
Location: the wiki root, beside `CLAUDE.md` and `open-questions.md`: not under `wiki/` (a page for lint, `lint.py:111-133`), not under `templates/` (read as a template, `lint.py:152-166`). Obsidian's vault is the root (`skills/init/SKILL.md:144`). Like `CLAUDE.md` and `templates/`, it is outside save's content paths (`plugins/wiki/scripts/save.py:81`), so a save that carries a `schema` commit already asks.

Text outside the block holds no facts ("The data model of this wiki. Change it only as `/wiki:init review` or an ingest's data-model review says.").

**Parser** (`ontology.load(root)`): read bytes, decode `utf-8-sig`, drop CRs; no file → `None` (every behaviour as today). Refused with `OntologyError`: a merge conflict (both a `<<<<<<< ` and a `>>>>>>> ` line, save's rule, `save.py:114`); zero or two ```json blocks; a `JSONDecodeError` (line and column, offset to the file's line); a duplicate key (`object_pairs_hook`, the message names the key). Then `validate` returns a frozen model or every problem, each naming its JSON path.

### Schema (every key; anything else is an error; the whole format fixed in phase 1)
| Key | Shape | Rules |
|---|---|---|
| `format` | `1` | a newer value: "update the plugin" |
| `version` | int ≥ 1 (`type(v) is int`: no `true`, `3.0`, `NaN`) | +1 per `schema` commit |
| `fields` | `{name: {"kind": "text"\|"date"\|"list"\|"enum", "values"?: [..], "replaced_values"?: {old: new}, "def"?: str}}` | one kind per name wiki-wide (Obsidian's one property type per name); built-in fields never declared |
| `relations` | `{name: {"def": str, "to": [type..] \| "same", "inverse": name}}` | `to` live types; `supersedes` present with `to: "same"`, inverse `superseded_by` |
| `types` | `{name: {"def": str, "folder": str, "required": [name..], "optional": [name..]}}` | `def` one line, non-empty; `folder` relative below `wiki/`, no `..`; lists name live fields or relations, no overlap; a type carries `status_as_of` iff it lists it; 1-15 types; no `misc`/`other` |
| `deprecated` | `{name: {"kind": "type"\|"field"\|"relation", "replaced_by": name \| null, "since": int, "reason": str}}` | kept for good (one line each), so a name is never reused; `replaced_by` names a term of the same kind, live or itself deprecated: `check` and `migrate` follow the chain to a live term (a cycle is an error); `since` ≤ `version` |
| `cqs` | `[{"id": kebab, "q": str, "query"?: {"type"?: t, "where"?: {field: value}, "has"?: [name..]}}]` | 5-15 (0 allowed only at `version` 1 of a derived ontology, then a signal); ids unique; a `query` names only live terms. Data, not a command line: phase 1 validates it, `query --cq <id>` (phase 2) runs it |

**One namespace**: type, field, relation, inverse, built-in and deprecated names are all distinct. **Names:** a type is a value (`type: <t>`), so type names match `[a-z][a-z0-9_-]*` (init's default "type = folder name in singular" gives names such as `meeting-note`); field, relation and inverse names are page keys and match `[a-z][a-z_]*` (no digits or hyphens: lint's key pattern `[A-Za-z_]+:`, `lint.py:88`, would misread such a key after `sources:`). **`deprecated` keys are exempt** (any `[A-Za-z0-9_-]+`), so a legacy spelling a wiki already uses (`due-date`, `Meeting_Note`) can be declared deprecated with `replaced_by` a conforming name and renamed by `migrate`; derive lists such renames in its plan. Built-in fields, implicit on every type: `title type sources related created updated as_of aliases`. A relation's domain is the set of types that list it. A type's template is `templates/<type>.md` by name.

### Example (made-up home-renovation wiki)
````markdown
# Ontology

The data model of this wiki. Change it only as `/wiki:init review` or an ingest's data-model review says.

```json
{
  "format": 1,
  "version": 3,
  "fields": {
    "role": {"kind": "text"},
    "status": {"kind": "enum", "values": ["open", "decided", "dropped"], "replaced_values": {"pending": "open"}},
    "status_as_of": {"kind": "date"},
    "decided_on": {"kind": "date"},
    "valid_until": {"kind": "date"},
    "held_on": {"kind": "date"}
  },
  "relations": {
    "supersedes": {"def": "This page replaces the target as current.", "to": "same", "inverse": "superseded_by"},
    "offered_by": {"def": "The organisation that made the offer.", "to": ["organisation"], "inverse": "offers"},
    "decided_by": {"def": "Who took the decision.", "to": ["person"], "inverse": "decided"},
    "about": {"def": "The offer or topic discussed.", "to": ["offer", "topic"], "inverse": "discussed_in"},
    "works_for": {"def": "Employer or principal.", "to": ["organisation"], "inverse": "staff"}
  },
  "types": {
    "person": {"def": "A named individual the project deals with.", "folder": "people", "required": ["role"], "optional": ["works_for"]},
    "organisation": {"def": "A company or authority: supplier, bank, municipality.", "folder": "organisations", "required": [], "optional": []},
    "offer": {"def": "One version of a priced proposal from one organisation.", "folder": "offers", "required": ["offered_by", "status", "status_as_of"], "optional": ["valid_until", "supersedes"]},
    "decision": {"def": "A choice made or pending, by whom and when.", "folder": "decisions", "required": ["status", "status_as_of"], "optional": ["decided_on", "decided_by", "about", "supersedes"]},
    "meeting": {"def": "A dated meeting or call and what it settled.", "folder": "meetings", "required": ["held_on"], "optional": ["about"]},
    "topic": {"def": "A subject area that gathers pages: heating, financing.", "folder": "topics", "required": [], "optional": []}
  },
  "deprecated": {
    "meeting_note": {"kind": "type", "replaced_by": "meeting", "since": 3, "reason": "one type for meetings and calls"},
    "date": {"kind": "field", "replaced_by": "held_on", "since": 3, "reason": "one date field per meaning"}
  },
  "cqs": [
    {"id": "open-decisions", "q": "Which decisions are still open, and since when?", "query": {"type": "decision", "where": {"status": "open"}}},
    {"id": "current-offers", "q": "Which offers are current, and which version did each replace?", "query": {"type": "offer", "where": {"status": "open"}}},
    {"id": "supplier-offers", "q": "Which offers has a given supplier made?", "query": {"type": "offer", "has": ["offered_by"]}},
    {"id": "who-decided", "q": "Who decided what, and on which offer?", "query": {"type": "decision", "has": ["decided_by"]}},
    {"id": "why-chosen", "q": "Why did we pick one supplier over another?"}
  ]
}
```
````

### Page frontmatter
```yaml
---
title: Heat pump offer v2
type: offer
aliases:
  - Example Heat offer 2
sources:
  - "Gmail: \"Re: offer\" (2026-10-02)"
related:
  - "[[heating]]"
offered_by:
  - "[[example-heat-ab]]"
supersedes:
  - "[[heat-pump-offer-v1]]"
status: open
valid_until: 2026-11-30
created: 2026-10-02
updated: 2026-10-02
status_as_of: 2026-10-02
---
```
- A typed relation is always a block list of quoted `"[[page]]"` items, even for one target (one Obsidian property shape), written only in its declared direction; an inverse name as a page key is an error.
- `aliases:` is Obsidian's own property: other names of the same thing.
- A relation is written only where a source states the edge (research: "every edge stated in a source"); otherwise `related`.
- **A required value nobody can source** stays out, as ADR 12 has it: on a page that carries an `^[open: <id>]` marker of an open `unclear` or `filing` question, its missing or empty required fields are one WARN per page ("required `owner`, `status` missing while <id> is open"; the marker is per page, so the rule is too), an ERROR again once no such question is open. No sentinel value.
- With an ontology, `templates/<type>.md` holds the body only; a template that still has frontmatter is a WARN (a wiki may keep skeletons for Obsidian's Templates plugin).
- **Homonyms:** two things of one type with the same name get distinguishing titles (`Jane Doe (supplier)`); within a type the same normalised title, alias or slug is an ERROR.

### The page reader (`pagelib.py`)
One reader for `ontology`, `query` and lint's link helpers, moved from `lint.py` with no change in behaviour: `pages_of`, `slug_of`, `links_of`, `_key` and the regexes they use (`_LINK`, `_LINK_CUT`, `_DIR_CUT`; `lint.py:93-95, 102-147, 246-256`), which lint then imports. `lint.text_lines` stays in lint (`wiki_check.py:108` calls it), and so do `facts` and its regexes. Plus `props(text) -> dict[str, list[str] | str]`: the frontmatter between the `---` fences; keys `[A-Za-z0-9_-]+` (the same pattern as `deprecated` keys and migrate's line matcher, so legacy keys are seen; live names stay `[a-z][a-z_]*`; a key with a space is counted as unreadable, and derive lists it for a rename by hand); a scalar `key: value` (one pair of quotes stripped, `\"` unescaped inside double quotes); an inline list `key: [a, "b, c"]`; a block list of `- item` lines; one CR stripped per line; nested maps and anything else ignored. Lint's own `facts` stays for lint's existing checks, so lint's output for wikis without an ontology can't change. The reader has its own test table.

### Competency questions
A CQ with a `query` is checked by script: it names only live terms (else a load error; a deprecated term is a signal), and returns a page once the wiki has 20 or more pages (else a signal). Whether the result answers the question, and CQs without a query (why, how), only an LLM can judge: review mode does that (§4).

## 2. Commands
All are a core plus a thin `main` through `sourcelib.run_main` (ADR 30), in `wiki.py`'s `MODULES` (`plugins/wiki/scripts/wiki.py:113-115`). Exit codes: 0 ok, 1 refusal or findings, 2 usage, 3 internal error.

**Arguments** (the guard's call-form grammar, `guard.py:470-486, 720-780`; checked with `parse_call_form` in review): an option takes its value as the **next argument**, a plain word or quoted text: `--type offer`, `--where status:open`, `--where 'role:project manager'`, `--page 'Jane Doe'`, `--page 'Søren Example'`. Quoted text may not start with `-`, so `'--page=Two words'` is refused; `--x=<value>` is accepted only for a plain ASCII value. Page paths are always quoted: `{wiki} ontology check 'wiki/offers/x.md'`. A name holding characters the quoted form refuses (`( ) & '`) is looked up by its slug, or through `'@<path>'` (`sourcelib.py:249`); `--page` also folds punctuation, so `Jane Doe CEO` finds `Jane Doe (CEO)`. The same forms hold in bash, Git Bash and PowerShell 7 (the call form is one grammar, ADR 23).

### `{wiki} ontology`
The command's `main` lives in `ontology.py` and imports `ontology_check` or `ontology_migrate` inside the subcommand that needs it.
- **`check ['<page>'...]`** (`ontology/check.py`): the ontology, then the pages (all, or the named ones, resolved against the whole wiki); without named pages also the history check (§5) and the drift signals (§4), which a page-scoped check (ingest's and research's gate) skips. Output in lint's section form, then `Errors: N. Warnings: N.`; exit 1 on an error. No ontology: `ontology: no ontology.md; nothing to check.`, exit 0, so ingest and research can always call it. Each finding is reported in one place:
  | Sev | Finding |
  |---|---|
  | ERROR | ontology malformed (one finding naming line or key; page checks then skipped) |
  | ERROR | page `type:` not a live or deprecated type; missing or empty required field (WARN while an open question waits, §1) |
  | ERROR | relation value not a block list of `"[[x]]"`; target's type not in `to`; target slug ambiguous (two pages share it); self-link; inverse name as a page key; a missing target (an ERROR in `check`, ingest's gate; left out of `lint_sections`, since lint's broken-link ERROR already reports it) |
  | ERROR | `supersedes` cycle |
  | ERROR | two pages of one type with the same normalised title, alias or slug |
  | WARN | deprecated type, field, relation or enum value in use: "run `{wiki} ontology migrate`" |
  | WARN | field not declared for the page's type; wrong kind (date not `YYYY-MM-DD`, list as scalar, enum value not in `values`) |
  | WARN | template with frontmatter; template for no live type |
  | WARN | history (§5) |
  | INFO | drift signals (§4) and the nudge line |
- **`show [<type>]`** (`ontology.py`): Markdown. Without a type: version, types (folder, `def`, required/optional, status_as_of), relations (domain → `to`, inverse), CQs with the equivalent `query` command, deprecated terms. With a type: its `def`, fields with kinds and values, relations in and out with inverse names, deprecations pointing to it, and the **frontmatter skeleton** a new page starts from. The slice ingest and research read instead of the whole file.
- **`migrate [--moves ['<page>'...]] [--apply]`** (`ontology/migrate.py`): the plan comes only from the ontology (and, for folder changes, the last committed ontology, `git show HEAD:ontology.md`):
  - `type:` of a deprecated type → the end of its `replaced_by` chain;
  - a key that is a deprecated field or relation → the new key (a page holding both: refused for that page);
  - an enum value in `replaced_values` → the new value;
  - a relation written as a scalar `"[[x]]"` → a one-item block list (a line edit);
  - folder moves (`git mv`, same file name, so `[[wikilinks]]` hold, `lint.py:250-253`): only the pages this run retypes, and the pages of a type whose `folder` differs from the last committed ontology's. Other pages outside their type's folder (a subfolder of it counts as inside) are a signal, moved only with `--moves` (the named pages, or all of them without names), since the type may be the wrong half, so derive and review let the user choose per page;
  - `git mv templates/<old>.md templates/<new>.md` for a renamed type.
  Per page, the `git mv` comes first and the frontmatter rewrite second, so an interrupted run leaves either an unmoved page (planned again) or a moved one whose old `type:` still points at the move (the plan rewrites it, and a page already in the target folder needs no move): a rerun finishes the job. It rewrites only the matched frontmatter lines, bytes in and bytes out (BOM and line endings kept), each file written atomically (temp file, then replace). It never touches `ontology.md`, `index.md`, `log.md`, `open-questions.md`, `raw/`, `outputs/`. It lists what it can't do safely: path-style links to moved pages, `index.md` rows in a moved folder's section, splits, merges whose fields differ. Dry run by default; `--apply` refuses a page that is untracked or whose content differs from its HEAD blob (a staged rename left by an interrupted run is not "dirty") and a move whose target exists (each listed; the rest proceeds), then writes, then runs `check` on the touched pages; a second run plans nothing.

### `{wiki} query` (`query.py`)
Works on any wiki: without an ontology, frontmatter keys whose items are all wikilinks count as untyped relations (inverses shown as `<-key`), with a one-line notice.
- `--type <t>`, `--where <field>:<value>` (values exact, casefolded; a list matches any item; a page slug for relations), `--has <field>`: pages by type and values. `type:` values and key names compare exactly (a deprecated `Decision` and a live `decision` are different names). A deprecated type, field or relation also matches its replacement chain, with a note.
- `--page <name>`: resolves a slug, title or alias (folded) to the canonical page: type, path, scalar fields, outgoing relations, incoming ones under inverse names, `related` both ways, and the `supersedes` chain through it (oldest to newest, the current one marked, `CYCLE` if any).
- `--cq <id>`: runs a CQ's stored query.
- `--summary`: per `type:` value: count, folders, every key with its count, link-valued keys with target types and counts, templates with `status_as_of`. Feeds derive and review.
- Output: `- [[slug]] (type) wiki/path.md: title`, plus the fields named in `--where`/`--has` and `status_as_of` on each line, so an aggregate question needs no page reads; at most 200 lines, then `… N more`. Exit 0 also for `no pages` and `no page named …`; exit 1 only for two pages answering one name ("likely duplicates").

### Changes to existing commands
- **`lint.py`** (−~70 lines moved to `pagelib.py`, +~6): `status_types(root)` takes the ontology's types listing `status_as_of` when one loads, else the templates (unchanged code). `report` calls `ontology_check.lint_sections(root, ...)`, imported inside the function (no import cycle: `pagelib` imports nothing from lint or ontology), which returns `(lines, n_err, n_warn, n_info)`; a three-line edit in the over-limit `report` puts the counts into the header and the lines before `## Clusters`. A required `status_as_of` (an ERROR from `check`) suppresses lint's INFO "missing status_as_of" for that page, so it is reported once. No ontology: byte-identical output, proven by the existing `tests/scripts/lint/test_lint.py` records.
- **`wiki_check.py`** (0 net lines): `ontology.md` joins `_ROOT_MD` (`wiki_check.py:93`, not a stray) and the setup files that must be committed (`:579-580`); the fix text at `:361` names the data model ("each page type of the data model"). Errors reach wiki-check through lint (`:556-570`). The 634-line ceiling stands.
- **`sync_status.py`** (+~12 lines): reads only `ontology.md` and `open-questions.md`, never the pages (review measured 3.8 s for a cold first read of 1,000 pages on Windows). With an ontology, one line after the open-questions line: `Ontology v3: person, organisation, offer, decision, meeting, topic ({wiki} ontology show <type>).`, plus, at 3 or more open filing questions, a sentence asking the agent to tell the user to run `/wiki:init review`, then `/wiki:clarify`. `sync_status.main` already swallows every error (`sync_status.py:218-223`). The status hook runs on `startup|clear` (`hooks/hooks.json`), so after a compaction the line is gone until `/wiki:sync-status`; the skills call `show` where they need the model.
- **`guard.py`** (0 net lines: it is at its 2,721-line ceiling, `tests/test_code_size.py:28`): `MODEL_CALLABLE` gains `ontology` and `query`; `old_script` (`:2390`) subtracts them (never .sh scripts); the header comment at `:461-464` is reworded in place. Two recorded messages that list the set are re-recorded (`tests/fixtures/guard/block-wiki-hook-guard.msg`, `block-wiki-preflight.msg`).

## 3. Skills and schema prose
**Session-loaded schema** (each part ≤ 9,000 bytes with a 120-character root, `tests/scripts/session/test_session_start.py:258-265`). Measured by the review with the test's root: wiki-layout 8,991 today; the edits below give ≈ 8,818 in the end state; each phase's size is stated in §9 and checked by the test.
- Structure: `- \`ontology.md\` (optional): the data model as JSON (**Data model**).`
- Frontmatter: the `type:` comment "<a type of the data model>"; the `status_as_of` sentence (`wiki-layout.md:50`) ends "…; the data model names them."
- **Data model** (`:78-79`) replaced: "Page types (folder, fields, which carry `status_as_of`), typed relations, aliases and the questions the wiki must answer form its data model: `ontology.md`, or in older wikis CLAUDE.md "Pages" and `templates/`. `/wiki:init` sets it from the purpose; ingest proposes changes when material fits no type; `/wiki:init review` revises it. A change needs the user's yes and follows `{plugin}/skills/init/data-model.md`, in its own `schema` commit; unattended runs never make one."
- **Query workflow** step 1: "Find pages with `{wiki} query` (`--type`, `--where`, `--page` for a name and its neighbours), and `wiki/index.md`."
- Paid for by two sentences that restate lint's own report (`:10` "Lint warns when a row's Updated… are not checked."; `:11` "Lint flags removed or changed lines (…)").
- wiki-conventions "Naming" (8,579 → ≈ 8,736 measured with both lines): "One page per thing: its other names go in `aliases:`." And under Git: type, field and relation names and `Schema:` summaries avoid source guard words, like commit messages (ADR 3; question IDs too: `docs/dev/skills-design.md`, "Unattended ingest").

**New `plugins/wiki/skills/init/data-model.md`** (~100 lines, read with the Read tool like `skills/ingest/reader-selection.md`): **Format** (the table, a short example, the page conventions); **Drafting** (5-12 types; a new type only when it needs another template or other relations; no misc/other; a handful of relations, each needed by a CQ; a one-line `def` for every term; names models know where they fit: person, organisation, event); **Derive** (§7); **Change procedure** (§4); **Review** (§4).

**init** (`plugins/wiki/skills/init/SKILL.md`, +~30 lines net):
- Step 0.4: a fourth mode, **Review**: the argument is `review` and the check-mode conditions hold.
- Checklist: item 4 becomes **Competency questions** (5-15, from the purpose and the research, one at a time, each with a query where one fits); item 5 **Data model**, drafted from the CQs as `data-model.md` says; item 6 **Templates**, bodies only. Starting from `{plugin}/templates/pages/entity.md` (`:61`), init drops its frontmatter when the wiki has an ontology.
- Step 4 reviewer also gets the draft ontology: does each CQ map to a type, field or relation (or is it LLM-only)? A type no CQ or template need justifies?
- Step 5 plan: `ontology.md` in full; CLAUDE.md `## Pages` (`:85`) becomes "The data model is `ontology.md` (`{wiki} ontology show`); new pages start from `templates/<type>.md`." Step 6.5 also runs `{wiki} ontology check`. The init log entry names `ontology v1`.
- **Check mode** (`:149-155`): `ontology.md` missing: offer **Derive**; present: run `{wiki} ontology check` and, when its nudge shows, offer `/wiki:init review`. Check mode still writes nothing but commits the user approves.
- **Review mode** (~15 lines, §4).

**ingest** (`skills/ingest/SKILL.md`, +~10 lines):
- Before you start: with `ontology.md`, `{wiki} ontology show` instead of "Pages" and template frontmatter.
- Writing pages (`:112-117`): before creating a page, `{wiki} query --page '<name>'` (or the slug): a hit gets the new name in `aliases:` instead of a twin; start from `{wiki} ontology show <type>`'s skeleton and the template body; typed relations only where a source states them.
- Commit (`:126`): `{wiki} ontology check '<each page written>'`; fix every error; one that needs a model change goes to the data-model review (attended) or a `filing` question with the page under the closest type (unattended).
- Data-model review (`:94-101`): step 1 reads `{wiki} ontology show` and `check`'s signals; steps 3-4 become "propose and apply as the change procedure in `{plugin}/skills/init/data-model.md` says". Unattended (`:63`) adds: never edit `ontology.md` or run `ontology migrate --apply`; it commits with the errors it may not fix and lists them in its report (wiki-check then fails on them until `/wiki:clarify`: expected, not a setup failure).

**lint** (`skills/lint/SKILL.md`, +~5): Phase 1 notes the ontology sections; Phase 2's cross-cluster pass takes the `status_as_of` types from `{wiki} ontology show` (`:39`); Phase 5: ontology errors are page fixes; "deprecated in use" offers `{wiki} ontology migrate` (the change was approved, this finishes it); a likely duplicate is a merge proposal (keep one page, move facts and sources, the other's names into `aliases:`, links rewritten); signals are reported, never acted on: suggest `/wiki:init review`.

**sync-status** (+1 sentence): show the `Ontology` line as it is; when it suggests review, say so.

**clarify** (+1 line): a `filing` answer that changes the model follows the change procedure.

**save** (+1 row in the conflict table, `skills/save/SKILL.md:62-68`): `ontology.md` in a merge conflict is the user's (attended: the user resolves, as procedure step 7 says; unattended: `git merge --abort`).

**research** (`skills/research/SKILL.md`, +~8 lines): research is the only path that writes pages from a research source, so in a wiki built on a codebase most pages come from it, and without these lines they would meet the ontology only at lint. It has no `--unattended` flag, but it is not manual-only (no `disable-model-invocation`), and wiki-conventions has the model start it when pages don't answer (`schema/wiki-conventions.md:10`); with nobody to answer, the conventions' rule makes the run unattended (`:21`).
- Wiki first (step 1.6): `{wiki} query --page '<name>'` and `--type` beside the index and links.
- Write pages (step 6.1): with `ontology.md`, the page type comes from `{wiki} ontology show` instead of CLAUDE.md's page types; before creating a page, `{wiki} query --page '<name>'` (a hit gets the new name in `aliases:`); a new page starts from `{wiki} ontology show <type>`'s skeleton and the template body. A typed relation only where a cited line states the edge (an import or a call in code counts as stated; an inferred dependency goes in `related`); the cited body sentence that states it stays in the page, so `drift-all` on the page flags it when the code changes, and research re-checks the relation with the sentence. An edge to a thing with no page is left out of the frontmatter and named in prose (a missing target is an ERROR, and research doesn't make stub pages, `research/SKILL.md:69`).
- Commit (step 6.5): `{wiki} ontology check '<each page written>'` and fix every error. One that needs a model change: attended, put it to the user; on a yes the change procedure, whose `Schema:` commit comes before research's own (so research may make two commits); on a no, the page goes under the closest type and the declined change is noted in the `research` log entry and the report, with no question (procedure step 1, as attended ingest does, `skills/ingest/SKILL.md:101`). With nobody to answer: as **Unattended runs** below (closest type, a `filing` or `unclear` question with its `^[open: <id>]` marker, `open-questions.md` staged in the 6.5 commit). Without an ontology the check prints its one line and exits 0, as for ingest. Step 6.6 (no pages) writes no page and runs no check.

**audit:** no change; it finds pages through the query workflow.

**Data-model suggestions from a source type** (prose only; no format, command or core change): a contract may carry an optional `## Data model` section, beside its required ones. `sourcelib.SECTIONS` checks only the required headings (`sourcelib.py:90, 678`), and nothing else parses a contract's body by section (the only other section reader is `has_body_section(f, "Reader")` on instance files, `sources.py:322, 575`), so it needs no validation change, as jira's `## Jira` and `## Scopes` need none today. It suggests types, relations and competency questions that the type's material tends to need; it never makes them part of the wiki's model. The core stays source-neutral (ADR 2): `data-model.md` says only "a contract's `## Data model` section, if any, is a suggestion", and the type's terms live in its own `SOURCE.md`.
- **The section's first line** says what it is: "Suggestions for `/wiki:init` only. The wiki's model is `ontology.md` (or CLAUDE.md "Pages" without one); never use a type below that it doesn't have." Research reads a research contract in full (`{wiki} sources contract <type>`; `sources show` prints only its section names), so the line keeps research to the wiki's own model.
- **Who reads it:** init's create, for each source settled in checklist item 3, whose contract the add-source flow has already read in full (`init/SKILL.md:59`, `add-source/SKILL.md:34`): the suggested CQs at item 4, beside the user's own, and the types and relations at item 5, where each is kept only when a CQ adopted at item 4 needs it (`data-model.md`'s drafting rules apply unchanged). Derive and review mode read it for the wiki's instances (`{wiki} sources contract <type>`, §4 step 1, §7 step 1). A declined suggestion is recorded where its decision is: in `outputs/init-research-*.md` at create, in `outputs/ontology-review-*.md` at review, so the next review doesn't offer it again. A source added later, to a wiki that already has an ontology, is offered to review: add-source's closing step names `/wiki:init review` when the contract has the section.
- **codebase's section** (`sources/codebase/SOURCE.md`, ~12 lines). Each term is tied to a CQ, so none is dead weight when its CQ is adopted:
  | Term | Kind | Needed by |
  |---|---|---|
  | `component` (a module, service or library, by its build unit) | type | every CQ below |
  | `depends_on` ↔ `used_by` (component → component) | relation | "What depends on <component>?" (`--page`, incoming `used_by`) |
  | `interface` (an API, endpoint, event or file format the code exposes); `exposes` ↔ `exposed_by` (component → interface) | type, relation | "Which component exposes <interface>?" |
  | `data-entity` (a table, schema or message type); `job` (a scheduled or triggered run); `reads` ↔ `read_by` and `writes` ↔ `written_by` (component or job → data-entity) | types, relations | "What reads or writes <table>?" (`--page`, incoming `read_by`, `written_by`) |
  | `decision` (why the code is as it is: an ADR, a PR's reasoning); `explains` ↔ `explained_by` (decision → component, interface, data-entity) | type, relation | "Which decisions explain <component>?" (query: type `decision`, has `explains`); "Why is it built this way?" is LLM-only on top |
  | `owned_by` ↔ `owns` (component, job → the wiki's `person` or `team` type) | relation | "Who owns <component>?"; offered only when the wiki has a `person` or `team` type, or the user adds one with it; otherwise left out with its CQ |

  Names are plain words models already place: the type names match `[a-z][a-z0-9_-]*`, the relation and inverse names `[a-z][a-z_]*`, all distinct from each other, the built-ins and `supersedes`/`superseded_by` (§1), and they avoid source guard words (codebase has none; of all contracts only proton-files has one, `proton-drive`). The section says that a code graph is out of scope: pages hold what a research run learned, with citations at a pinned SHA; a type per class or file would go stale with every commit and duplicate what code tools already show.
- **The contract template and the authoring skills:** `templates/source-type/SOURCE.md` says "keep every section heading below", and `add-source/SKILL.md:84` and `.claude/skills/new-source-type/SKILL.md` fill "every body section", so the optional section goes in the template's how-to comment, not as a heading (else every new type gets one); `new-source-type` steps 3 and 6 (Docs) get one line each.
- **Other types** may add a section the same way later (a Jira contract might suggest `epic` and `issue`); none is part of this plan.

**Docs:** `docs/dev/guard-internals.md` (the model-callable set, and that `migrate --apply` rewrites tracked pages), `docs/dev/layout.md` (the script list), `wiki.py`'s usage records.

## 4. Review and update loop
**Drift signals** (`ontology_check.signals`, deterministic, one line each with its evidence; thresholds are constants, tuned after a live run; each condition counted once):
1. A type with no page, or one page once the wiki has 20 or more.
2. Likely misfiled: a page outside its type's folder (not a subfolder); a page carrying two or more fields declared only on another type.
3. Untyped links: 3 or more `related` links from pages of type A to pages of type B and no relation between them ("consider a relation").
4. Likely duplicates across types (the same folded title or alias).
5. Emergent field: an undeclared key on 3 or more pages of one type.
6. CQ not answerable: its query returns nothing (20+ pages); or the ontology has no CQs.
7. Open `filing` questions (`sourcelib.read_questions`, kind `filing`): the proposals unattended ingests left.
Deprecated terms in use are a `check` WARN, not a signal (a migration, not a review question).
**Nudge** (lint, `ontology check`, init's check mode): signals 1-6 number 5 or more, any CQ unanswerable, or 3 or more filing questions: `Ontology: N drift signals, M filing questions: consider /wiki:init review`. The hook shows only the filing-question part (§2).

**Review mode** (`/wiki:init review`, attended only; writes nothing before the go):
1. `{wiki} ontology check` (signals included) and `{wiki} query --summary`; read `ontology.md`, the open `filing` questions, the `schema` entries of `wiki/log.md`, the newest `outputs/init-research-*.md` and `outputs/ontology-review-*.md`; `{wiki} sources contract <type>` for each instance whose contract has a `## Data model` section (§3).
2. **CQ pass:** `{wiki} query --cq <id>` for each CQ with a query; one subagent judges every CQ with the purpose, `{wiki} query` and `index.md`: answered / partly (missing what) / not. Ask whether the purpose brought new questions or retired any.
3. **Grill** (init step 2's rules): one proposal at a time, each tied to a signal, a failing CQ, a filing question, or a contract suggestion that a CQ of this wiki needs (not one a review record shows declined), a recommendation "yes" accepts: add, split, merge, rename or deprecate a type, field or relation; change required/optional or `status_as_of`; add, reword or drop CQs; move misfiled pages (`migrate --moves`) or retype them. A changed purpose: offer init's research step (the Structure agent) on the new scope.
4. **Reviewer** (init step 4) on the change set with the signals and the CQ pass: overlap, terms no CQ needs, a redefinition instead of a deprecation, relations without source evidence.
5. **Plan:** the `ontology.md` diff, the `migrate` dry run, template and CLAUDE.md edits, filing questions it settles. "Go?"
6. Apply by the change procedure; close settled filing questions as clarify does; write `outputs/ontology-review-YYYY-MM-DD.md` (signals, decisions, declines with reasons) so the next review doesn't re-ask.

**The change procedure** (`skills/init/data-model.md`; used by review mode, ingest's data-model review, research's misfits, clarify's filing answers, init's create and derive):
1. Show the change (the ontology diff with `version` + 1, the migrate dry run, other files); apply only after the user's yes. Declined: note it in the triggering entry or report.
2. Edit `ontology.md`. A term is never redefined: a changed meaning or a rename adds the new term and moves the old to `deprecated` (`kind`, `replaced_by`, `since` = the new version, `reason`); a dropped term gets `replaced_by: null`; an enum value rename goes into `replaced_values`. Deprecated entries stay for good. Rewording a `def` without changing its meaning is allowed.
3. `{wiki} ontology migrate`, then `--apply`; fix by hand what it lists and what a split or merge needs (the pages shown in step 1).
4. `{wiki} ontology check`: no errors, no "deprecated in use" for this version's changes.
5. Prepend `## YYYY-MM-DD | schema | ontology v<N>: <summary>` to `wiki/log.md` (terms added, deprecated, migrated; pages moved).
6. One commit, named paths only (`ontology.md`, moved and edited pages, templates, `CLAUDE.md`, `wiki/log.md`), message `Schema: ontology v<N>: <summary>`, before any ingest or research commit (as today for ingest, `skills/ingest/SKILL.md:99`).
7. Merge conflict in `ontology.md`: keep both sides' terms, set `version` to the higher + 1, one `schema` entry for the merge; unattended runs abort the merge. A clean merge of two same-numbered versions is bumped in the next `schema` commit.

**Unattended runs** (an unattended ingest, and a research run with nobody to answer) never edit `ontology.md` and never run `migrate --apply` (a rule in prose, as today's "never apply a model change"); material that fits no type is filed under the closest type with a `filing` question whose suggestion may name the change (the ingest skill, "Unattended"; unchanged); they run `check` on their pages and fix what needs no judgement, leave an unsourced required value out with an `unclear` question (§1), and raise a `filing` question for the rest.

## 5. Protection and failure modes
- **History check** (`ontology_history.history`, WARN or INFO, so a wiki is never locked), comparing **parsed models**, not bytes:
  - uncommitted changes to `ontology.md`: WARN, unless its `version` is above HEAD's (a change in progress, as during the procedure's step 4);
  - the last commit touching it (`git log -1 --format=%H%x00%P -- ontology.md`): skipped when the commit has two parents (a merge), when the parent isn't available (shallow clone: `git cat-file -e <parent>` fails) or when the file is new there; otherwise against the parent's model: same `version` → "changed without a version bump" (a `def` rewording with a bump is fine; prose outside the block isn't compared); a live name gone and not in `deprecated` → "removed without deprecation"; a deprecated name live again → "redefined";
  - always: a `| schema |` or `| init |` heading in `wiki/log.md` naming `ontology v<version>`, else "no schema log entry";
  - a clean merge of two same-numbered versions: INFO "merged two v<N>: bump in the next `schema` commit", recognised when the last commit touching `ontology.md` has two parents, both available, whose models differ but carry the same `version` as the merge result.
- **Malformed ontology:** one ERROR with line or key in `check` and lint; page checks skipped; `query` falls back to untyped mode with a notice; `status_types` falls back to templates; `show` and `migrate` refuse; sync-status prints nothing extra. wiki-check fails through lint: right, the model is broken.
- **Mid-migration:** deprecated terms in use are WARNs naming `migrate`; an approved ontology with unmigrated pages is valid and blocks no ingest; `migrate` is idempotent. Unattended ingest refuses a dirty `wiki/` anyway (`skills/ingest/SKILL.md:52`).
- **Unknown fields on old pages:** WARN, never ERROR; derive declares every key in use.
- **A wiki without an ontology:** `load` is `None`; lint, wiki-check and sync-status byte-identical (except sync-status's offer to derive one once the wiki has grown, #425); `ontology check` has nothing to check; `query` works untyped; skills use CLAUDE.md "Pages" and templates.
- **A page fix against the ontology during ingest:** ingest never loosens the ontology to make a page pass; that is a proposal.

## 6. Platforms and clients
Standard-library Python 3.11 behind `wiki.py` in the call form; no hook, `hooks.json`, launcher or shell code. Bytes in and out for page rewrites; `git` through `sourcelib.git`; Windows case-only renames go through `git mv` like any other. Arguments in the forms of §2, which the one call-form grammar admits in bash, Git Bash and PowerShell 7 (`--e2e` boundary cases in §8). `/wiki:init review` is an argument of a manual-only skill, as init's raison d'être is today; the plugin file is read with the Read or file-view tool; subagents as init dispatches them today. Obsidian: `ontology.md` renders as a highlighted JSON block; relations are list properties of links (graph, backlinks, rename); `aliases` native.

## 7. Existing wikis: derive (opt-in)
Check mode, when `ontology.md` is missing, offers: "This wiki has no ontology; derive one from CLAUDE.md "Pages", `templates/` and the pages?" (yes accepts; no changes nothing).
1. `{wiki} query --summary`; read CLAUDE.md "Pages" and the templates, and `{wiki} sources contract <type>` for each instance whose contract has a `## Data model` section (offered against the CQs of step 2, as at create).
2. Draft: one type per `type:` value in use or named in "Pages" (folder: the most common one, conflicts noted; `def` from the Pages prose, asked when missing); `fields` from every key in use (kind from the values); `required` only where every page of the type has the key; `status_as_of` listed where the template has it; relations only for link-valued keys whose targets fall into one or two types (name and inverse asked), others stay in `related`; `supersedes` always. Then 5-15 CQs, one at a time (from the purpose, the index and the recent log), each with a query where one fits.
3. Plan: the full `ontology.md`; CLAUDE.md `## Pages` as the pointer beside the old text (what moved where); template frontmatter removed; the `migrate` dry run (scalar relations to lists, pages outside their folder listed for a choice); **pre-existing same-name pages of one type** listed, to be merged or given distinguishing titles before the commit.
4. On yes: write, `migrate --apply` (a second yes when it moves pages), `{wiki} ontology check` (no errors), one `schema` commit `Schema: ontology v1: derived from CLAUDE.md Pages and templates`.
What changes for them: CLAUDE.md "Pages" is a pointer; templates are bodies; lint gains the ontology sections; ingest validates; query is typed. What stays: pages, `related`, folders, `index.md`, `log.md`, sources, guard.

## 8. Tests (ADR 6)
- `tests/lint-wiki/` untouched: its records in `tests/scripts/lint/test_lint.py` prove the opt-in, and that moving helpers to `pagelib.py` changed nothing.
- New fixture `tests/ontology-wiki/` (the example ontology, ~15 pages, one planted problem per finding, body-only templates, a `schema` log entry), copied into a tmp `git init` per test as `tests/save_wiki.py` does.
- `tests/scripts/shared/test_pagelib.py`: the reader as a table (scalars, quotes and `\"`, inline and block lists, CR, keys with digits, nested maps ignored).
- `tests/scripts/ontology/test_ontology.py`: load and validate as a parametrised table (~30 malformed cases, incl. conflict markers by save's rule, a lone `=======` in prose accepted, duplicate key named, `version: true`, `3.0`, deprecated without `kind`, a `replaced_by` chain and a cycle, one-namespace clashes (built-in names included), a hyphenated type name accepted and a hyphenated key name refused, a legacy `deprecated` key (`due-date`) accepted, a CQ query with an unknown term); `show` recorded byte for byte.
- `tests/scripts/ontology/test_ontology_check.py`: each finding and severity; the open-question WARN for a missing required field; page-scoped check; history in tmp repos (no bump, removal, redefinition, missing log entry, uncommitted with and without a bump, a clean merge of two v4s, a shallow clone, a new file, a `def` rewording); each signal at its threshold and the nudge; `lint_sections` empty without an ontology.
- `tests/scripts/ontology/test_ontology_migrate.py`: dry run; `--apply` for type (with a chain), field, relation, enum value, scalar-to-list, template, retyped pages' folders, a changed `folder`, `--moves` with and without page names; a legacy key renamed (`due-date` → `due_date`); a subfolder left alone; BOM and CRLF kept; atomic write; idempotence, also after a run interrupted between a page's move and its rewrite; refusals (untracked, dirty, target exists, both keys).
- `tests/scripts/ontology/test_query.py`: each option, inverses via the ontology, untyped mode, folding with non-ASCII and punctuation, duplicates exit 1, `no page named` exit 0, chain with cycle in `--page`, `--cq`, `--summary`, the field values on result lines, usage exit 2.
- Extensions: `test_lint.py` (an ontology wiki's sections; `status_types` from the ontology; malformed ontology is one error; no double `status_as_of` report); `test_wiki_check.py` (`ontology.md` not stray, among the setup files); `test_sync_status.py` (the line; reads no page; never fails on a malformed file); `test_guard.py:183` (two names) with allow cases `query --page 'Two words'`, `query --page 'Søren Example'`, `ontology check 'wiki/offers/x.md'`, `ontology migrate --apply`, and deny cases `query '--page=Two words'`, `query --page=Søren`; the two re-recorded guard messages; `test_code_size.py` (new modules under the cap).
- `bash tests/run-tests.sh`, and `--e2e` (the call-form command set changes): one bash and one PowerShell boundary case with a quoted space and a non-ASCII letter.
- Skills: live runs (§11); steps that start `/wiki:init`, `/wiki:ingest`, `/wiki:lint` or `/wiki:clarify` are the user's (AGENTS.md, "Test plans").

## 9. Delivery
Each phase is one pull request that ships alone; the whole file format (including `deprecated.kind` and structured CQ queries) is fixed in phase 1, and no later phase of this plan changes it. Format 2, for three things a real wiki couldn't express, came after (`docs/adr.md`, 32). **No spike:** what the design rests on is read in code and checked by the review (the call-form grammar, `MODEL_CALLABLE`, the schema cap, JSON block parsing, git's behaviour on merges and shallow clones); whether agents use `query` is a live check whose failure changes prose, not mechanism.
1. **P1, format and checks** (inert for existing wikis): `pagelib.py` (helpers moved from lint, the reader), `ontology.py` (load, validate the full format, `show`), `ontology/check.py` (check without signals, history, `lint_sections`), lint's status types and sections, wiki-check's two strings and fix text, guard name `ontology`, `MODULES`, tests; the roadmap item and this plan. No schema text (wiki-layout stays 8,991).
2. **P2, query:** `query.py` (incl. `--cq` and `--summary`), guard name `query`, the wiki-layout query step **with the two paying cuts** (measured ≈ 8,851), tests. Useful at once on every wiki (untyped).
3. **P3, creation, change and review (built; live runs done):** `ontology migrate`; `skills/init/data-model.md`; init create (CQs first), check mode's derive offer and **review mode** (on `check` findings, CQs and filing questions; signals come in P4), which check mode offers in P3 at 3 or more open `filing` questions; sync-status's vocabulary and filing line (it reads only `ontology.md` and `open-questions.md`); ingest (show, name lookup, check before commit, data-model review through the procedure); research (the same name lookup, skeleton and check before its commit, the misfit and unattended paths); clarify and save lines; the optional contract `## Data model` section: `data-model.md`'s one line, init's and review's reading of it, add-source's review pointer, codebase's section, and a line on it in `docs/sources.md`, the contract template's how-to comment and `.claude/skills/new-source-type/SKILL.md`; one case in `tests/scripts/ontology/test_ontology.py` that the names in codebase's section pass §1's name patterns and namespace rule (the names kept as a list in the test, beside the section's table); wiki-layout Structure, frontmatter and Data model text (≈ 8,818), the wiki-conventions lines (≈ 8,736); live runs (the user starts init; Claude may start research): init on a new wiki and derive on an existing one, in Claude Code and Copilot CLI; init on a new wiki with a codebase source, to see the section's suggestions offered against the CQs and only the needed ones kept; and one `/wiki:research` run that writes a page in an ontology wiki, to see the name lookup and the check before its commit. Outcome: all passed in both clients (Copilot's: `tests/live/results.md`, 2026-12-26); the gaps found are #393 to #397 (all fixed), #405 (Copilot drops `review`), #406 (research's lookups skipped when the page is known) and #407 (init's recommendation for a small purpose).
4. **P4, drift:** signals (for wikis that have a model; the session start's offer, #425, is for those without: never both) and the full nudge (lint, `ontology check`, init's check mode), signals in `skills/init/data-model.md`, **Review** steps 1 (read), 3 (what a proposal rests on), 4 (the reviewer's input) and 6 (the record), in ingest's data-model review step 1, and in init's check mode step 4, which takes its nudge only from sync-status's `Ontology` line today; the lint skill's lines, its offer of `{wiki} ontology migrate` for deprecated terms among them (as `data-model.md` says under "Nothing in the model changes"); `docs/skills.md` and the module docstrings; the new decision under `docs/adr/`; live runs: review mode end to end with one rename through `migrate`, an unattended ingest with a misfit item.

## 10. Removed or simplified; size; ADRs and rules
- **Removed or simplified:** in ontology wikis, CLAUDE.md "Pages" content (a pointer line), template frontmatter, the template scan for `status_as_of` (kept as fallback), ingest's data-model steps 3-4 (now the shared procedure), research's "CLAUDE.md's page types and templates" (now `ontology show`), init's "Pages" and template-frontmatter checklist items (merged into the data model), the reviewer's "missing `status_as_of`" judgement (now deterministic); in the plugin, ~70 lines of page helpers leave `lint.py` for `pagelib.py`, and two restating sentences leave wiki-layout.
- **Size** (revised after review; design B priced the same scope at ~720 lines without query): Python ~1,150 new: `pagelib.py` ~150 (of it ~70 moved), `ontology.py` ~330, `ontology/check.py` ~380, `ontology/migrate.py` ~220, `query.py` ~250; existing modules about +20 and −70. Tests ~800 plus a fixture of ~20 files. Prose: `skills/init/data-model.md` ~100 lines; skills +~55 net (research +~5); codebase's `## Data model` ~10 lines; schema: wiki-layout −152 bytes, wiki-conventions +~110.
- **ADRs:** a new decision, "A wiki's data model is an opt-in JSON ontology", written when the work is done (AGENTS.md "Plans"): format and location, the source of truth over CLAUDE.md and templates, checked by script and never by the guard, changed by one procedure with version, deprecation and scripted migration, review in `/wiki:init review`, unattended runs never change it (the ingest skill's `filing` questions are the proposal queue; ADR 12 itself unchanged), and a contract's optional `## Data model` section only suggests (ADR 2's prose per type, extended to the data model).
- **Rule changes (the owner's answers):**
  - **AGENTS.md**: no change for the five new modules; its rule covers every module in `plugins/wiki/scripts/`.
  - No change to ADR 3 (an allowlist addition; `MODEL_CALLABLE` grew this way before), ADR 12 (the rule goes in the new decision) or ADR 22 (no ceiling raised; new modules under the cap).

## 11. Risks and open checks (live runs; skill starts are the user's)
1. **Agents ignore the ontology** (research: the Obsidian forum report). Mitigations: the vocabulary line, `show` in ingest, `query` in the query workflow, field values on result lines. Live: in both clients, a relation question ("who decided on the Example Heat offer?") to see whether `query` comes first; a live ingest and a live research run to see the name lookup and `check` run. Failing it strengthens prose, not mechanism. P3 runs: ingest and a new research page did the lookup and the check; in Copilot, research skipped the lookups for a page it knew, and a subject question went to grep first (#406).
2. **Relations no source states:** a rule in the procedure file and ingest; `check` catches shape, not truth; audit remains the truth check.
3. **Thresholds** too noisy or too quiet: constants, tuned after a live run on a wiki of 100+ pages.
4. **Derive on a messy wiki:** many ad-hoc keys become optional fields; same-name pages need decisions first; live check-mode run on an existing wiki.
5. **JSON errors** written by the model or by hand (a trailing comma): one ERROR naming line and column at the next check.
6. **Schema budget:** wiki-layout ends at ≈ 8,818 of 9,000; the next schema addition needs a trim.
7. **Copilot CLI:** `/wiki:init review` argument passing and `migrate --apply` under the guard on PowerShell 7; checked in the P3 and P4 live runs. P3: `migrate --apply` passed; the `review` argument doesn't reach the model (#405).
8. **Names the call form can't carry** (`( ) & '`): the lookup falls back to the slug or `'@<path>'`; watch the live ingest for refusals.

## Rejected alternatives (graded: gate, then maintenance 50 / requirements 30 / setup 20)
| Design | Gate | Maint. | Req. | Setup | Score | Why not the backbone |
|---|---|---|---|---|---|---|
| A, smallest change (`ontology.md` JSON block; `ontology` + `query`) | pass | 8 | 7.5 | 8 | 7.85 | backbone; took B's executable CQs, `show` skeleton, ontology-driven migrate, and C's vocabulary line and review record |
| B, one shared module (`ontology.json`, one command family) | pass | 7 | 8.5 | 7.5 | 7.55 | the file is invisible in Obsidian; template frontmatter an ERROR; one command family for search on wikis without an ontology |
| C, notes in the vault (one note per term in `ontology/`) | pass | 5.5 | 8 | 7.5 | 6.65 | ~990 lines in four modules plus many files per wiki; a second block parser; a schema change spread across files |
Also dropped: a YAML-subset ontology in frontmatter (a nested parser, ~100-120 lines plus tests, ADR 4); guard enforcement (decision 4); a generated `index.md` (decision 6); BM25 or embeddings (decision 6; research: lexical search plus structure suffices below a few thousand pages); an `unknown` sentinel for required values (review round 1, M5).

## Evidence
- Repo: `lint.py:82, 111-140, 150-167, 177-199, 240-256, 315, 375`; `wiki_check.py:93, 361, 556-570, 579-580`; `save.py:81, 114`; `guard.py:465-466, 470-486, 720-780, 1411, 2390`; `wiki.py:113-115`; `sync_status.py:218-223`; `sourcelib.py:249`; `tests/scripts/session/test_session_start.py:250-265`; `tests/test_code_size.py:40`; `skills/ingest/SKILL.md:52, 63, 94-101, 112-117, 126`; `skills/init/SKILL.md:60-61, 85, 144, 149-158`.
- Review experiments (round 1): `parse_call_form` on each argument form; schema sizes with the test's 120-character root; a clean merge of two v4 ontologies; `git clone --depth 1`; 1,000-page read times on Windows.
- Research (2026-12-13, five streams): competency questions first (Noy & McGuinness, Ontology Development 101; Ontogenia, arXiv 2503.05388); small, closed, defined (OBO principles; gist); code validates, the model proposes (Cagle, "How SHACL Makes Your LLMs Hum"; Sequeda et al., arXiv 2311.07509, 2405.11706); a handful of typed relations with inverses (Breadcrumbs; obsidian-second-brain); aliases and dedup by type (DEG-RAG, arXiv 2510.14271); proposal, approval, deprecation (OBO P19; EDC, arXiv 2404.03868); tools or it is ignored (forum.obsidian.md/t/do-formal-ontologies-help-ai-agents-in-our-vaults/110048); no YAML parser in the standard library.

## Review outcomes
Round 1 (1 blocker, 8 major, 17 minor; all accepted):
- **B1** quoted `'--x=value'` refused by the guard: options take the value as the next argument; paths quoted; slug or `'@<path>'` for other names; `--page` folds punctuation; guard allow and deny cases in §8. No guard change.
- **M1** `deprecated` had no kind: `kind` added; chains followed to a live term; one namespace for all names; entries kept for good (also minor 10).
- **M2** CQ query as a command line: structured data, run by `query --cq <id>`; phase 1 validates it with no CLI knowledge.
- **M3** phase budgets: the paying cuts move to P2; each phase's measured size in §9; review mode moves to P3 so P3's schema text names nothing unshipped.
- **M4** size: five modules from the start (`pagelib`, `ontology`, `ontology_check`, `ontology_migrate`, `query`), ~1,150 lines; the page reader's grammar specified; no import cycle (`pagelib` imports neither lint nor ontology; lint imports `ontology_check` inside `report`).
- **M5** `unknown` sentinel dropped: a missing required value is a WARN while an open question waits on it (ADR 12 unchanged).
- **M6** migrate moves only retyped pages and changed folders (`--moves` for the rest; subfolders count as inside); scalar relations rewritten to lists; derive lists same-name pages before the commit.
- **M7** history compares parsed models; skips merges, missing parents and new files; a clean merge of equal versions is INFO; no uncommitted WARN when the version is bumped.
- **M8** the hook reads only `ontology.md` and `open-questions.md`; the startup|clear limit stated.
Round 2 (0 blocker, 1 major, 11 minor; all accepted):
- **N1** one name pattern couldn't express legacy names: type names `[a-z][a-z0-9_-]*` (values), key names `[a-z][a-z_]*`, `deprecated` keys exempt so `migrate` can rename legacy spellings; built-in names join the namespace; derive lists the renames.
- Minors: `main` in `ontology.py` with lazy subcommand imports; the open-question WARN is per page; `git mv` before the rewrite, so an interrupted migrate is finished by a rerun; `--moves` takes page names; a missing target is an ERROR in `check` and left out of lint's sections; a page-scoped check skips history and signals; the vocabulary line and the review offer (on filing questions) move to P3; wiki-conventions ≈ 8,736 bytes; `guard.py` 0 net lines; `lint.text_lines`, `facts` and its regexes stay in lint, the link helpers' regexes move; how the clean-merge INFO is recognised.

Round 1 minors: 1 bends stated up front; 2 docs and records listed; 3 names without digits; 4 `lint_sections` returns counts, three-line edit, single reporting; 5 save's conflict rule; 6 strict int, duplicate key named; 7 homonyms and ambiguous targets; 8 each condition in one place; 9 plugin file renamed `data-model.md`; 10 deprecated kept for good; 11 atomic writes, BOM kept; 12 unattended residue stated; 13 `entity.md` frontmatter dropped by init, wiki-check strings; 14 guard words in names; 15 live-run steps are the user's; 16 plainly invented names; 17 `--chain` folded into `--page`, field values on result lines, exit codes simplified.

Round 3 (0 blocker, 1 major, 4 minor; all accepted; the reviewer judged the design ready after them, no further round):
- **R1** legacy keys unreadable: `pagelib.props` and migrate's line matcher read keys `[A-Za-z0-9_-]+`, the `deprecated` key pattern; keys with a space are listed by derive for a hand rename.
- Minors: "dirty" means content differs from the HEAD blob (an interrupted run's staged rename is not refused); `type:` values and key names compare exactly; schema sizes restated (wiki-layout ≈ 8,851 after P2, ≈ 8,818 after P3; wiki-conventions ≈ 8,736); `--where`/`--has` on a deprecated key match its replacement chain, with a note.
Final grades by the reviewer: gate pass; maintenance 7, requirements 8, setup 8; weighted 7.5.

Round 4, on two additions (2026-12-13: research checks its pages; a contract may suggest a data model), by a Fable reviewer (0 blocker, 4 major, 9 minor; all accepted):
- **S1** an attended research "no" filed a `filing` question: the decline is noted in the log entry and report, as attended ingest does.
- **S2** research is not always attended (the model may start it; headless runs are unattended by the conventions): its unattended path is the one in **Unattended runs**, with marker, question and `open-questions.md` in its commit.
- **S3** review and derive didn't read contracts: both read `sources contract` per instance; a CQ-backed suggestion may ground a proposal; declines recorded at create and review; research joins the procedure's users, its `Schema:` commit first.
- **S4** codebase's section had terms no CQ needed: every term tied to a CQ (table), `explains` added for decisions, `owned_by` only with a `person` or `team` type.
- Minors: step 1.6 not 6, 6.6 runs no check; jira's sections as the precedent (`## Research` is required for research types); suggested CQs at init item 4, types at item 5; the section's first line keeps research to the wiki's model; the template's how-to comment and `new-source-type`, not a heading; edges to things with no page stay in prose; the body sentence stating an edge stays for `drift-all`; the ADR clause; stale "ingest" wording, the roadmap clause and a name-pattern test.
