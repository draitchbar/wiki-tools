# Plan: ontology format 2 (ontology-format-2)

Status: **design, reviewed, the open question decided by the owner** (2026-12-28; [Review outcomes](#review-outcomes)); waiting for the merge. From issue #424; indexed in [the roadmap](../roadmap.md) as **Ontology format 2**. It changes one statement of [the ontology plan](wiki-ontology.md), "no later phase changes the format"; merging this plan accepts that. Deleted when built.

**TL;DR**
- One change to `ontology.md`'s format adds a replacement per page type in `deprecated`, any-of in a question's `type` and `where`, and fixed `values` on a list.
- Only a file that uses one of them needs `"format": 2`; format 1 files work as before.
- `ontology migrate` splits a key by page type; what the replacements don't cover is left for a person.
- `{wiki} query --where status:open status:pending` means either value.
- Released plugins already answer format 2 with "update the plugin": no release has to come first.
- `wiki-context` follows the model, so a recorded split of `status` no longer turns a rejected decision into a current one.
- Five tasks, no wiki migration.

## Goal
A real wiki's first model couldn't express three things (issue #424):
1. Several page types share a key (`status`) with different values. Each type needs its own field, but `deprecated` takes one replacement, so `migrate` can't do the split.
2. A question can't ask for any of several values or types, so it lists a whole type instead.
3. A list drawn from a small set of names accepts a misspelled one unnoticed.

Decided in the issue: one design and one format change; format 1 files keep working unchanged; `format` 2 only for a file that uses a new form; no general query language.

## The format
| Form | Where | Format 1 | Format 2 also allows |
|---|---|---|---|
| Replacement per type | `deprecated.<name>.replaced_by` | a name or `null` | an object, page type → name |
| Any-of | `cqs[].query.type`, each value in `cqs[].query.where` | text | a list of texts |
| Fixed values in a list | `fields.<name>` of kind `list` | no `values` | `values`, and with it `replaced_values` |

Nothing else changes. A made-up garden wiki, only the parts that differ:

```json
{
  "format": 2,
  "version": 4,
  "fields": {
    "plant_status": {"kind": "enum", "values": ["sown", "growing", "gone"]},
    "task_status": {"kind": "enum", "values": ["open", "done"], "replaced_values": {"pending": "open"}},
    "season": {"kind": "list", "values": ["spring", "summer", "autumn"], "replaced_values": {"fall": "autumn"}}
  },
  "deprecated": {
    "status": {"kind": "field", "replaced_by": {"plant": "plant_status", "task": "task_status"},
               "since": 4, "reason": "a plant and a task have different statuses"}
  },
  "cqs": [
    {"id": "bed-rules", "q": "Which rules hold for the north bed?",
     "query": {"type": "rule", "where": {"applies_to": ["north-bed", "all-beds"]}}},
    {"id": "spring-work", "q": "What needs attention in spring?",
     "query": {"type": ["plant", "task"], "where": {"season": "spring"}}}
  ]
}
```

### The `format` number
| The file | `"format": 1` | `"format": 2` |
|---|---|---|
| uses a new form | error, one line per place: `deprecated.status.replaced_by: a replacement per type needs "format": 2` | valid |
| uses none | valid, as today | valid (accepted, but the skills don't write it) |

- **Who sets it:** the change procedure writes 2 in the change that adds the first new form, and 1 again if the last one goes. No command rewrites `ontology.md`.
- A new form under 1 is an error because an older plugin would answer it with a puzzling line. 2 without one is accepted because removing a question shouldn't break a file.
- Format 3 and up: "update the plugin", as today. `format` is no part of the model, so the history check ignores it; the change that sets it raises `version` anyway.

### Replacement per type
- For kinds `field` and `relation`; a deprecated `type` keeps one name or `null`.
- Each key is a **live** type. Each value is a term of the same kind as the entry, live or deprecated. An empty object is an error, and so is `null` inside one: leave the type out.
- **A page's type is resolved first.** So with a type renamed in the same version, the object names the new type, and a page still under the old one follows.
- **Later changes to a named type.** Renamed: its key gets the new name, as every `to` that names it does. Dropped: its key goes, and an object left empty becomes `null`. Merged: first finish what the split left "By hand", since a leftover page would follow the merged type's entry; then one entry stays, or none when the replacements differ. A forgotten key is a load error that names the place.
- **An entry that doesn't fit:** when a type's replacement ends at a term the type doesn't list, as in a swapped `{"plant": "task_status", …}`, `migrate` leaves the key alone and `check` names the entry. Renaming would be final: afterwards nothing on the page is deprecated, so a second run wouldn't repair it. It isn't a load error, since a later version may drop the field from the type. Plain names behave as today.
- **Chains** are followed per page type, through names and objects in any mix: `state` → `status` → `{"plant": "plant_status"}` ends as `plant_status` on a plant, and has no replacement on a page of a type not named.
- **Cycles:** any cycle over all the replacements is an error, also one that no single type would run into.
- **A page of a type not named,** without a type, or of an unknown or dropped type: no replacement, as for `null`. `check` warns, `migrate` lists it under "By hand", and neither guesses.

### Any-of
- A list holds two or more different texts; a single one is written as text, so it doesn't raise the format for nothing.
- Values of one field are alternatives. Different fields, and `has` (no any-of there), must all hold, as today.
- Every value follows today's rule for one: a known type, live or deprecated; a value of the enum, or of the list with `values`, replaced ones included.
- **Asking across a split** goes by the old name: `{"type": ["plant", "task"], "where": {"status": "open"}}`. Such a value is checked against the values of all its replacements together, replaced ones included, for the types asked about (all of them without a `type`); if one of those is free text, nothing is checked. A deprecated name with only plain replacements stays unchecked, as today.

### Fixed values in a list
- `values` is optional on a list and follows an enum's rules: not empty, no value twice. `replaced_values` needs `values`; each old value is gone from it, each new one is in it.
- Each item is compared exactly, as an enum's value is. An empty list is judged as today (only when the field is required).

## What the commands do
**`query`, on the command line.** After `--type` and `--where`, more words up to the next option are alternatives:

```text
{wiki} query --type plant task --where season:spring season:summer
{wiki} query --where 'applies_to:north-bed' 'applies_to:all-beds' --has source_of
```

- Each word of one `--where` repeats the field, and the field must be the same; otherwise it is bad usage (exit 2). So a forgotten quote (`--where role:project manager`) stays an error.
- A word with a `:` among several after `--type` is bad usage too: `--type decision status:open` lacks its `--where`.
- A second `--where` still narrows ("all of"), as today. A second `--type` stays bad usage.
- The guard's call form takes these words as they are (tried with `parse_call_form`), so it doesn't change.

**`query` on the old name** matches by each page's own type. `--where status:open` finds a plant by `status` or `plant_status`, and a task by `status` or `task_status`. `--where task_status:open` also finds a task still under `status`, never a plant. On a page whose type isn't named, `status` finds only `status`. The note: `` `status` is deprecated, now `plant_status` on `plant`, `task_status` on `task`. `` Replaced enum and list values are resolved after that, per page.

**`ontology migrate`**
- Renames the key by the page's live type, and in the same run applies the new field's `replaced_values` (`status: pending` on a task becomes `task_status: open`).
- A page that holds both the old and the new key is refused, as today.
- "By hand": ``holds `status`, which has no replacement for type `rule` ``, or, for an entry that doesn't fit, ``holds `status`, whose replacement for type `plant`, `task_status`, the type doesn't list: correct `deprecated.status.replaced_by` ``.
- Rewrites replaced items of a list, on the key's line and in a block list, keeping quotes, comments and line endings. Each value then stands once, at its first place, also when two old items get one new value. An item whose removal would take a comment with it goes "By hand", and so does one that goes on below its line.
- In an inline list, a new value holding `,`, `[`, `]`, `{` or `}` is quoted. The changed page is read again, and refused unless exactly the expected items come back.

**`ontology check`, and lint through it**
- A deprecated key: the replacement for the page's type, `with no replacement for type …`, or the entry that doesn't fit.
- A list item outside `values`: a WARN under "values of the wrong kind", one per key, naming the items. A replaced one is under "deprecated terms in use".
- The note on questions whose filter may miss pages gives a line per type of an any-of `type`. `ontology graph --draft` prints the same notes.

**`ontology show`** prints the replacement per type and a list's values; `show <type>` prints only that type's replacement, and a new page's skeleton offers the values.

**No change:** the picture `ontology graph` draws, `sync-status`, `save`, `wiki-check` and the guard.

**`wiki-context`** changes; see the next section.

## `wiki-context` follows the model
It reads five keys and two types by fixed names, and takes a decision without `status` as current. So any rename of a decision's `status` turns a **rejected decision into a current one** (run in the review).

**The change.** A new pure module, `wc_names.py` (a name ending in `_model` may not import `wc_pages`), reads `ontology.md` out of the snapshot the pages come from: the same commit, no new git read. When a commit's pages are opened (`wiki_of`), it puts what a page holds under the model's name, or an old one, under the fixed name. The queries, `check` and `drift` keep reading fixed names; a page's text, and its type as shown, stay as written.

| Fixed name | Followed because |
|---|---|
| `status` | the false "current" |
| `supersedes` | its live name is fixed, but a page still under an old one would leave its target "current" |
| `explains`, `paths`, `status_as_of` | the same loop; without the first two a decision or component silently drops out |
| types `decision`, `component` | a renamed `decision` loses its mark |

Section headings (`## Decisions`, …) stay fixed.

- **Keys:** those `query` accepts for the page's type, the live one and every old one that ends there, so an unmigrated page is read too. If a page holds several, all their values count. For a name dropped for this type, only the fixed name is read.
- **Types:** the page's type is case-folded before the lookup, as `wiki-context` does today; that is the one intended difference from the core. When the model deprecates `decision` or `component`, its live type is followed only if no other old name leads there, the names on its own chain (`decision` → `adr` → `record`) aside: after a merge, not every page of the live type is a decision. Otherwise only pages still written with the fixed name count, and `check` says so.

**What a decision's status says,** in a wiki with an `ontology.md`. The field's `replaced_values` are applied first, to the page's value and to the three words alike: if `rejected` became `declined`, both mean rejected.

| Value | Mark |
|---|---|
| `current`, `rejected`, `superseded` | as today |
| any other | the wiki's own word, `[status: decided]`, through `wc_render.field` (one line, control characters escaped, 200 characters) |
| none | `[STATUS UNKNOWN]` |

- Of several values, the first of `rejected`, `superseded`, another word, `current` wins. A page that supersedes the decision still comes before all. Own words and unknown are sorted after current.
- `read_page`'s header shows a decision's mark and all its values as written: `status: [REJECTED] current, declined (2026-03-01)`. Today it prints the first value only. `superseded by:` stays.
- `drift` reads each commit with that commit's own model. It adds `note: status: <word>` or `note: status-unknown` when the value itself changed, not when only a key or a replaced value was migrated.

**No usable model.**
- No `ontology.md`: exactly as today.
- Malformed (a wrong type in any part it reads, or a cycle anywhere, as in the core), or a newer format: nothing is renamed; the table above applies to the fixed key. `check` and all four tools print `ontology.md not used: <why>`, in fixed words, since the agent never sees `check`. With `drift`, the line names the commit.
- **What remains:** a page that holds both keys, with an old `status: current`, still shows as current while the file is unusable, or while the model doesn't connect the two (next point).

**A split done by hand** (`replaced_by: null`, or a `decision_status` of the wiki's own with no entry for `status`) says nowhere which field is the status, so its decisions are unknown. `check` names the cause once, ``no field of `decision` stands for `status` ``, instead of a line per page. The remedy is under [Migration](#migration). Otherwise `check` keeps `decision without status` for a missing one, and has no line for a word of the wiki's own.

**The price:** in a wiki with an `ontology.md`, a decision without a status, or with a word of the wiki's own, no longer reads as current. Nothing guesses whether `decided` still holds.

**Older copies.** Only phase 1a is built (`check`; no server yet), so no deployed server can show a wrong status. This ships in the same pull request as the format, before phase 1b's `serve`. So the change procedure needs no rule against renaming `status`; its general notice (below) also names machines that serve the wiki.

## Compatibility
**An older plugin needs no preparation.** The check for a newer format came with the first version that read `ontology.md` (#353), and runs before every other rule. Run on `main` (e4350c3) with a format 2 file:

| Command | What the older plugin does |
|---|---|
| `ontology show`, `migrate` | exit 1: `format: 2 is newer than this plugin reads (1); update the plugin` |
| `ontology check`, `lint` | one ERROR with that text; no page is checked against the model |
| `query` | works without the model; a notice points to `ontology show` |
| `query --cq` | exit 1: no usable `ontology.md` |
| `sync-status` | leaves its `Ontology` line out, without a word |
| ingest, research (by their text) | ingest stops with nothing changed; research writes no pages; both suggest `/wiki:init review` |
| `/wiki:clarify` (by its text) | still writes answers to pages, without the page check; suggests the review too |
| `/wiki:init review` (by its text) | reads "malformed" and proposes a fix, which could be a rewrite to format 1 |

**Clients with different copies** (#416): the older one changes nothing by script, but the last two rows are a real risk. So the plan of a change that sets 2 says before the yes: update the plugin in every client, machine and cloud environment that uses or serves this wiki; until then, don't accept a proposed fix to `ontology.md` from an older copy. No command can check that. From this version on, the skills take that message as "update", never as something to fix.

**Merge conflicts.** Two changes conflict on the lines `format` and `version` in the usual case (tried). `format` is 2 when the merged file uses a new form. A wrong 1 is a load error, and so is a type renamed on one side and named in an object on the other.

## Alternatives weighed
| Choice | Instead of | Why |
|---|---|---|
| Types not named: by hand | a `"*"` default | a default hides a forgotten type, and a wrong rename looks like a finished one |
| Live types as keys | live or deprecated | one spelling per type; two old names of one merged type could disagree |
| The old name matches by page type | it matches every replacement on any page | `task_status:open` would find unmigrated plants |
| Several words, field repeated | commas: `status:open,pending` | values hold commas today (`sources:web: example.com, about`), and an unquoted comma is outside the call form |
| | `--where status:open pending` | a forgotten quote would silently become any-of |
| | a repeated `--where`, or `\|` | the first already means "all of"; the call form refuses the second |
| `wiki-context` renames keys when it opens the pages | a lookup at each place that reads one | about ten places, and one forgotten is a silent error |
| | running `{wiki} query` | it reads the working tree, not a commit; a process per call |
| | importing the core's `ontology.py` | the server imports only its own modules (`docs/adr.md`, 4) |
| Another word shown as it is | as current, or as unknown | the first is a guess; the second hides every `decided` |
| `format` by what the file uses | always 2 from now on | would lock older copies out of wikis that gain nothing |

## Tasks
| Task | Depends on | Owns (scripts and their tests) | Tier |
|---|---|---|---|
| 1. Format and query | none | `ontology_rules.py`, `ontology.py`, `ontology_filters.py`, `query.py`, `query_view.py`; `test_ontology.py`, `test_ontology_filters.py`, `test_query.py`, one row in `test_call_form.py` | strong |
| 2. Check | 1 | `ontology_check.py`; `test_ontology_check.py`; for a new module, `test_structure.py`, `docs/dev/architecture.md` (its `layout.md` line at integration) | standard |
| 3. Migrate | 1 | `ontology_migrate_model.py`, `ontology_migrate_view.py`, `pagelib.py`; `test_ontology_migrate_model.py`, `test_ontology_migrate.py`, `test_pagelib.py` | strong: it rewrites people's pages |
| 4. Prose | 1 to 3, 5 | `data-model.md`, the `SKILL.md` of ingest, research and clarify, `docs/skills.md`, `docs/plans/wiki-context.md`, `docs/plans/github-prs.md`; `test_data_model_prose.py` | standard |
| 5. `wiki-context` | 1 | `wc_names.py` (new), `wc_queries.py`, `wc_render.py`, `wc_check.py`, `docs/dev/layout.md`; `test_wiki_context_names.py` (new), `test_wiki_context_core.py`, `test_wiki_context_check.py` | strong: a wrong answer here misleads coding agents |

Tasks 2, 3 and 5 can run in parallel. The integration step removes the roadmap item and this file, corrects the links to it, and adds a decision under `docs/adr/wiki/`: when the format number rises, and why.

**1. Format and query.** The shared interface: `Ontology.replacement(name, page_type=None)` follows a chain for a page of that type, given live or deprecated; without a type, an object has no replacement. `Query.type` and the values of `Query.where` become tuples. Whether an entry fits its type is a second function of the model, which tasks 2 and 3 share. Cycle detection has to handle a name with several successors.
- Tests: each new form under 2 and 1; every rule above that can fail; mixed chains; a cycle through an object; `show` for a split; the old name on a named type, an unnamed type and an unmigrated page; any-of on types, values, links and replaced values; the usage errors, `--type decision status:open` among them; a question across a split with a wrong value, with and without a `type`; the any-value-anywhere test over a format 2 model.
- Done when: `tests/ontology-wiki/` stays format 1 and its recorded output is unchanged. Existing tests that change, to be reported: `newer-format` (now 3), `format-true` and `deprecated-by-list` (their wording); and, for the tuples, the `where` in `test_lookups` and the `Query` and `Conditions` built from strings in `test_query.py`.
- `query.py` has 539 of 600 lines. If it goes over, reading the arguments moves to a module of its own, with its row in `LAYERS`, before task 2 starts.

**2. Check.** Passes the page's type wherever a deprecated key is resolved, and judges list items.
- Tests: a deprecated key on a named and an unnamed type, and on a page of a renamed type; a swapped object; a required field still held under the old key; wrong, replaced and empty lists; lint's sections.
- `ontology_check.py` has 574 of 600 lines. If it goes over, the history part moves to a module of its own.

**3. Migrate.** `pagelib.KeyLine` learns where each item of a block list stands; the view gets the wording for a removed item.
- Tests: a split over two types in one run, with a type renamed in the same version; an enum value replaced after the split; an unnamed type under "By hand"; a swapped object (no page changes); both keys on one page; items in both list forms, with quotes, a comment, CRLF, a new value with a comma, a duplicate, and two old values that become one; a second run plans nothing.

**4. Prose.** `data-model.md`:
- **Format:** the table's three rows and the `format` rule. The new forms are shown inline, not in a second `json` block, which the example's test refuses.
- **Derive:** a key several types share with different values is split, `since` 1.
- **Change procedure,** step 1: the notice about older copies. Step 2: splitting a key by type, where each new field gets those of the old one's `values` and `replaced_values` that its pages hold, found with `{wiki} query --type <type> --where <field>:<value>` **before** the edit; what later changes to a named type do; adding `values` to a list, with the pages whose items don't fit shown in the plan; an earlier split by hand, as under Migration (no server's name there: the core stays source-neutral). The merge paragraph: `format`.
- **Drafting:** any-of instead of listing a whole type; the old name to ask across a split.
- **Review,** step 1, and the malformed case in ingest, research and clarify: "newer than this plugin reads" means update the plugin; never propose a fix.

`docs/skills.md`: the query forms, and what migrate rewrites.

`docs/plans/wiki-context.md`, what becomes false: the page shape and its constants are fixed names (lines 28, 44); the marks and their order (52, 60); `read_page`'s header (54); `wiki_info`'s lines (55); what `check` reports (71); the `drift` notes (121); "none uses ontology code" (190: it reads the model with its own code, and 1b comes after this change); the later option's "fixed names" and fallback constants (216).

`docs/plans/github-prs.md`, the `## Data model` line (190): also `status`, with `current`, `rejected` and `superseded`.

**5. `wiki-context`.** As designed above. `wc_queries.py` grows by a few lines (532 of 600). `FORMAT_VERSION` goes to 2, since a result text changes (`wc_render.py`'s own rule).
- Tests, statuses: a rejected decision after a split, migrated and not; a plain rename; a chain into an object; `rejected` renamed; another word, also with control characters and over-long; `supersedes` under an old name.
- Through `read_page`: both keys on one page, `declined`, no status.
- Types: a renamed one and its old pages; one renamed twice; two old names merged into one live type.
- Models: none; each unusable one, its line in all four tools; a wrong type anywhere in the JSON, never a crash; a split by hand, with `null` and without an entry, one `check` line.
- `drift`: over a migration, and over a status that changed too.
- One table of models the core accepts, read by both `wc_names` and `ontology`, which must accept the same names.
- Done when: the only existing `test_wiki_context_*` expectations that change are the format number, a decision's header line, and `ontology.md`'s own text, since the fixtures' prose-only file gets a small valid model.

Checks for every task: `bash tests/run-tests.sh` and `bash scripts/dev-lint.sh`; `--e2e` once at integration, for the call-form row.

**The design pull request** also changes, in `wiki-ontology.md`, "no later phase changes it" to say that format 2 came later and where it is designed, and links this plan from the roadmap item.

## Migration
None: no wiki has to change. A wiki that split a key by hand may keep it so, unless `wiki-context` reads it and the key is a decision's `status`: then the `null` becomes an object (`{"decision": "decision_status", …}`), or the missing entry is added, by the change procedure, with a new `version`.

## Live steps
None: the fixture wiki covers what the commands do. The first real split is the user's, and doesn't hold the pull request.

## Demo
In a copy of a wiki where two types share `status`:
1. Ask for the split, then `{wiki} ontology migrate`: each page's rename follows its type. Then `--apply`.
2. `{wiki} query --where status:open` finds the pages under their new keys, with the note.
3. Misspell an item of a list with `values`: `{wiki} ontology check` names it.

## Research
- **Git's repository format,** the closest precedent: a reader that doesn't know the version must not operate on the repository, and bumps are kept to a minimum. ([repository-version](https://raw.githubusercontent.com/git/git/master/Documentation/technical/repository-version.adoc))
- **Compose files** went the other way: `version` only informs. A model read half would judge pages wrongly. ([Compose specification](https://raw.githubusercontent.com/compose-spec/compose-spec/main/04-version-and-name.md))
- **OBO ontologies** separate `replaced_by`, which a tool may apply, from `consider`, which a person must look at: here, "By hand". ([oboInOwl](https://raw.githubusercontent.com/geneontology/go-ontology/master/contrib/oboInOwl))
- **GitHub's issue search:** label values inside one qualifier are alternatives, a repeated qualifier narrows. ([filtering issues](https://raw.githubusercontent.com/github/docs/main/content/issues/tracking-your-work-with-issues/using-issues/filtering-and-searching-issues-and-pull-requests.md))

## Decided by the owner (2026-12-28)
- No type keeps the old name in a split: a name is live or deprecated, never both.
- `wiki-context` is made to follow the data model as part of this work, instead of a limit on splitting `status`.

## Review outcomes
Two rounds (2026-12-28), all findings accepted.

**First, 12 findings:**
- A split of `status` made `wiki-context` show a rejected decision as current, and the owner question hid it: decided, task 5.
- Migrate: a swapped object is left "By hand"; a new value with a comma is quoted and read back; two items that become one stand once.
- Query: a word with `:` after `--type` is bad usage; a question across a split has its value checked; the note on unlisted fields is cut.
- "Can't damage" was too strong: the table and the notice extended, three skills and the review step corrected.
- Rules added for the old enum's `replaced_values` and for later changes to a named type; missing files, tests and size limits added to the tasks.

**Second, 8 findings on the `wiki-context` part:**
- Every `decided` in the plugin's own example became unknown: the wiki's word is shown.
- `read_page`'s header could still say `status: current` for a rejected decision: the mark and all values.
- A split by hand hid the status: a remedy and one `check` line. A missing status is reported once.
- The agent wasn't told of an unusable model: a line in every tool; "never" corrected.
- A cycle makes the file unusable, as in the core; case-folding is stated; a merged type isn't followed.
- Two other plans' outdated lines are listed in task 4.

Not checked: the merge trial, the external links, Windows, `--e2e`.
