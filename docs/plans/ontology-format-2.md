# Plan: ontology format 2 (ontology-format-2)

Status: **design, reviewed, waiting for the owner** (2026-12-28; [Review outcomes](#review-outcomes)). From issue #424; indexed in [the roadmap](../roadmap.md) as **Ontology format 2**. It changes one statement of [the ontology plan](wiki-ontology.md), "no later phase changes the format"; merging this plan accepts that. Deleted when built.

**TL;DR**
- One change to `ontology.md`'s format adds a replacement per page type in `deprecated`, any-of in a question's `type` and `where`, and fixed `values` on a list.
- Only a file that uses one of them needs `"format": 2`; format 1 files work as before.
- `ontology migrate` splits a key by page type; what the replacements don't cover is left for a person.
- `{wiki} query --where status:open status:pending` means either value.
- Released plugins already answer format 2 with "update the plugin": no release has to come first.
- Four tasks, no wiki migration. One question for the owner: a wiki served by `wiki-context` can't split a decision's `status` yet.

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
- A new form under 1 is an error because an older plugin would answer it with a puzzling line instead of "update the plugin". 2 without a new form is accepted because removing a question shouldn't break a file.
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

**`wiki-context`** serves `ontology.md` as text and never parses it, but reads the page key `status` by that fixed name, and takes a decision without one as current. Once a split renames `status` on `decision`, it shows a **rejected decision as CURRENT** to coding agents (run in the review). A split renames it on every type named, and a type left out keeps a deprecated key. So in a wiki it serves, `status` can't be split while `decision` has it, until that reader follows the model. The change procedure and `docs/plans/wiki-context.md` say so.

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

**Clients with different copies** (#416): the older one changes nothing by script, but the last two rows are a real risk. So the plan of a change that sets 2 says before the yes: update the plugin in every client, machine and cloud environment that uses this wiki; until then, don't accept a proposed fix to `ontology.md` from an older copy. No command can check that. From this version on, the skills take that message as "update", never as something to fix.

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
| `format` by what the file uses | always 2 from now on | would lock older copies out of wikis that gain nothing |

## Tasks
| Task | Depends on | Owns (scripts and their tests) | Tier |
|---|---|---|---|
| 1. Format and query | none | `ontology_rules.py`, `ontology.py`, `ontology_filters.py`, `query.py`, `query_view.py`; `test_ontology.py`, `test_ontology_filters.py`, `test_query.py`, one row in `test_call_form.py` | strong |
| 2. Check | 1 | `ontology_check.py`; `test_ontology_check.py`; for a new module, `test_structure.py`, `docs/dev/architecture.md`, `docs/dev/layout.md` | standard |
| 3. Migrate | 1 | `ontology_migrate_model.py`, `ontology_migrate_view.py`, `pagelib.py`; `test_ontology_migrate_model.py`, `test_ontology_migrate.py`, `test_pagelib.py` | strong: it rewrites people's pages |
| 4. Prose | 1 to 3 | `data-model.md`, the `SKILL.md` of ingest, research and clarify, `docs/skills.md`, `docs/plans/wiki-context.md`; `test_data_model_prose.py` | standard |

Tasks 2 and 3 can run in parallel. The integration step removes the roadmap item and this file, corrects the links to it, and adds a decision under `docs/adr/wiki/`: when the format number rises, and why.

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
- **Change procedure,** step 1: the notice about older copies; in a wiki that coding agents read through a server, a decision's `status` isn't renamed (no server's name there: the core stays source-neutral). Step 2: splitting a key by type, where each new field gets those of the old one's `values` and `replaced_values` that its pages hold, found with `{wiki} query --type <type> --where <field>:<value>` **before** the edit; what later changes to a named type do; adding `values` to a list, with the pages whose items don't fit shown in the plan. The merge paragraph: `format`.
- **Drafting:** any-of instead of listing a whole type; the old name to ask across a split.
- **Review,** step 1, and the malformed case in ingest, research and clarify: "newer than this plugin reads" means update the plugin; never propose a fix.

`docs/skills.md`: the query forms, and what migrate rewrites.

Checks for every task: `bash tests/run-tests.sh` and `bash scripts/dev-lint.sh`; `--e2e` once at integration, for the call-form row.

**The design pull request** also changes, in `wiki-ontology.md`, "no later phase changes it" to say that format 2 came later and where it is designed, and links this plan from the roadmap item.

## Migration
None: no wiki has to change. A wiki that split a key by hand, with `replaced_by: null`, may keep it so.

## Live steps
None: the fixture wiki covers what the commands do. The first real split is the user's, and doesn't hold the pull request.

## Demo
In a copy of a wiki where two types share `status`:
1. Ask for the split, then `{wiki} ontology migrate`: each page's rename follows its type. Then `--apply`.
2. `{wiki} query --where status:open` finds the pages under their new keys, with the note.
3. Misspell an item of a list with `values`: `{wiki} ontology check` names it.

## Research
- **Git's repository format,** the closest precedent: a reader that doesn't know the version must not operate on the repository, and bumps are kept to a minimum. Readers learn a format before anyone writes it; here they already refuse correctly. ([repository-version](https://raw.githubusercontent.com/git/git/master/Documentation/technical/repository-version.adoc))
- **Compose files** went the other way: `version` only informs, unknown fields give a warning. A model read half would judge pages wrongly. ([Compose specification](https://raw.githubusercontent.com/compose-spec/compose-spec/main/04-version-and-name.md))
- **OBO ontologies** separate `replaced_by`, which a tool may apply, from `consider`, which a person must look at first: here, the "By hand" cases. ([oboInOwl](https://raw.githubusercontent.com/geneontology/go-ontology/master/contrib/oboInOwl))
- **Avro** makes an unknown enum symbol an error unless a default is declared. ([Avro specification](https://raw.githubusercontent.com/apache/avro/main/doc/content/en/docs/%2B%2Bversion%2B%2B/Specification/_index.md))
- **GitHub's issue search:** label values inside one qualifier are alternatives, a repeated qualifier narrows. ([filtering issues](https://raw.githubusercontent.com/github/docs/main/content/issues/tracking-your-work-with-issues/using-issues/filtering-and-searching-issues-and-pull-requests.md))

## Open question for the owner
**No type keeps the old name in a split, and therefore a wiki served by `wiki-context` can't split a decision's `status` until that reader follows the model. Accept?** Otherwise decisions could keep `status` while other types move. But the name would be live and deprecated at once. The format's single namespace and the history check (a deprecated name that is live again counts as redefined) both rest on a name being one or the other. Allowing it later would be another format change. Recommendation: accept.

## Review outcomes

One round (2026-12-28), 12 findings, all accepted:
1. A split of `status` makes `wiki-context` show a rejected decision as current: effect stated, covered in step 1 of the change procedure, a line in its plan.
2. The owner question hid that cost: restated with it.
3. A swapped object renames pages wrongly for good: an entry that doesn't fit its type is left "By hand", and `check` names it.
4. A new value with a comma splits an inline list: quoted, and the page is read again before it is accepted.
5. Two old items can become one value: each value stands once; an item with a comment goes "By hand".
6. A forgotten `--where` after `--type` became a type: a word with `:` there is bad usage.
7. "Can't damage" was too strong: clarify and review added to the table, the notice extended, three skills and the review step corrected.
8. A question across a split had an unchecked value: checked against its replacements' values.
9. The old enum's `replaced_values` were lost at a split: step 2 carries them over.
10. The task table missed files, tests that change and a size limit: added.
11. Dropping or merging a named type later was open: rules added.
12. The note on fields a type doesn't list: cut.

Not checked: the merge trial, the external links, Windows, `--e2e`.
