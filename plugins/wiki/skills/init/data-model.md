# The data model: format, drafting, derive, change, review

A wiki's data model is `ontology.md` at its root; without one, it is CLAUDE.md "Pages" and `templates/`. `/wiki:init` creates it for a new wiki that wants one from the start (**Drafting**), derives it for an existing wiki (**Derive**) and reviews it (**Review**). Every later change, whichever skill it comes from, follows the **Change procedure**. `{wiki} ontology show` prints the model, `{wiki} ontology graph` draws it, `{wiki} ontology check` checks it and the pages.

**Who may change it.** Only a session with a user who answers. An unattended run, or one with nobody to answer, never edits `ontology.md` and never runs `{wiki} ontology migrate --apply`: it files material under the closest type and leaves a `filing` question. Derive and review are never run on accepted defaults either: a non-interactive run reports the offer and changes nothing. (Setting up a new wiki is different: there `/wiki:init` may write version 1 in a non-interactive run.)

**When a go or a yes counts.** For the plans of **Derive**, the **Change procedure** and **Review**, as for `/wiki:init`'s own: only once everything the step lists has been shown to the user in this conversation, in full, not as a summary or a file path. Answer an earlier one by showing the plan and asking again. After a change to the plan, show the changed part again and ask anew.

## Format
A `# Ontology` title, one line of prose, and exactly one fenced `json` block that holds the whole model. Facts outside the block are not read.

```json
{
  "format": 1,
  "version": 2,
  "fields": {
    "role": {"kind": "text"},
    "status": {"kind": "enum", "values": ["open", "decided"], "replaced_values": {"pending": "open"}},
    "status_as_of": {"kind": "date"},
    "held_on": {"kind": "date", "def": "The day it took place."}
  },
  "relations": {
    "supersedes": {"def": "This page replaces the target as current.", "to": "same", "inverse": "superseded_by"},
    "decided_by": {"def": "Who took the decision.", "to": ["person"], "inverse": "decided"}
  },
  "types": {
    "person": {"def": "A named individual the project deals with.", "folder": "people", "required": ["role"], "optional": []},
    "decision": {"def": "A choice made or pending, by whom and when.", "folder": "decisions", "required": ["status", "status_as_of"], "optional": ["decided_by", "supersedes"]},
    "meeting": {"def": "A dated meeting or call and what it settled.", "folder": "meetings", "required": ["held_on"], "optional": []}
  },
  "deprecated": {
    "meeting_note": {"kind": "type", "replaced_by": "meeting", "since": 2, "reason": "one type for meetings and calls"}
  },
  "cqs": [
    {"id": "open-decisions", "q": "Which decisions are open, and since when?", "query": {"type": "decision", "where": {"status": "open"}}},
    {"id": "who-decided", "q": "Who decided what?", "query": {"type": "decision", "has": ["decided_by"]}},
    {"id": "meetings", "q": "Which meetings were held, and when?", "query": {"type": "meeting", "has": ["held_on"]}},
    {"id": "people", "q": "Who is involved, and in what role?", "query": {"type": "person"}},
    {"id": "why", "q": "Why was each decision made?"}
  ]
}
```

| Key | Rules (every key above is there, no other) |
|---|---|
| `format` | `1`; `2` for a file that uses a form of **Format 2** |
| `version` | 1 for a new model, +1 per commit that changes it |
| `fields` | name → `kind` (`text`, `date`, `list` or `enum`), an enum's `values` (a list may have them: **Format 2**), optional `def`. One kind per name in the whole wiki, and one set of `values`: types with different values need different names (`workshop_status`, `decision_status`). `replaced_values`: an old value → a value that is in `values`; only with `values` |
| `relations` | name → `def`, `to` (a list of live types, or `"same"` for the page's own type), `inverse`. `supersedes` is always there, exactly as above but for its `def` |
| `types` | 1 to 15; name → one-line `def`, `folder` (relative to `wiki/`, without a leading `wiki/`), `required` and `optional` (live fields and relations, none in both lists). None named `misc`, `other` or `same` |
| `deprecated` | old name → `kind` (`type`, `field` or `relation`), `replaced_by` (a term of the same kind, or `null` when dropped; per page type: **Format 2**), `since` (a version), `reason`. Kept for good |
| `cqs` | 5 to 15 competency questions: kebab-case `id`, `q`, and a `query` with `type`, `where` or `has` where one fits. None at all only at version 1. A query may name deprecated terms. `{wiki} query --cq <id>` shows of each page found its value of every field and relation the page's type lists; `has` narrows which pages are found, so it isn't the way to show a key |

**Format 2** adds three forms. A file that uses one says `"format": 2`; other files stay at 1. The change that adds the first form sets 2, and the one that removes the last sets 1 again. A `format` newer than this plugin reads means: update the plugin.
- **A replacement per page type,** for a deprecated field or relation: `"replaced_by": {"plant": "plant_status", "task": "task_status"}`. Each key is a live type; each value is a term of the same kind, live or deprecated. An empty object, or a `null` in one, is an error: leave the type out. A page of a type not named, or without a type, has no replacement. A cycle over all the replacements is an error.
- **Any-of in a question:** `type`, and each value in `where`, may be a list of two or more different texts, met by any of them: `"type": ["plant", "task"]`, `"where": {"applies_to": ["north-bed", "all-beds"]}`. Different fields must all hold; `has` has no any-of.
- **Fixed values in a list:** `"values": ["spring", "summer", "autumn"]`, and with them `replaced_values`. `values` isn't empty and holds no value twice; every item of every page is one of them, compared exactly.

- **Names:** a type matches `[a-z][a-z0-9_-]*`; a field, relation or inverse `[a-z][a-z_]*`; a deprecated name `[A-Za-z0-9_-]+`. All of them share one namespace, with the built-in fields every page has: `title type sources related created updated as_of aliases` (never declared or listed). So a key on the pages can't keep the name of a type (a key `customer` beside a type `customer`): it gets a new name. The old one can't be in `deprecated` while the type has it, so `migrate` can't rename it: rename it by hand on every page that has it, as a hand edit the plan lists.
- **`status_as_of`:** a type whose pages hold decisions or statuses lists it, and it is declared under `fields`.
- **Templates:** `templates/<type>.md` holds the page body only. The frontmatter comes from `{wiki} ontology show <type>`.

**On the pages**
- A relation is a block list of quoted links, also for one target (`decided_by:`, then `  - "[[jane-doe]]"`). It is written only in its own direction, never under its inverse name, and only where a source states it; any other link goes in `related`. A link is in one of the two: when it becomes a relation, its entry in `related` of the same page goes. The target page's own `related` entry back stays: it is that page's link, for whoever browses the wiki by its links.
- One page per thing: its other names go in `aliases:`. Two things of one type with the same name get distinguishing titles, aliases and file names (`Jane Doe (supplier)`).
- A required value nobody can source is left out, never invented. The check then fails, unless the page carries the `^[open: <id>]` marker of an open `unclear` or `filing` question.

## Drafting
1. **Questions first.** The competency questions are what the wiki must answer: 5 to 15, from the purpose and the research. Show the whole proposed list first, then settle it all together or one by one, as the user prefers. Give each a `query` where a type, a field value or a filled key answers it; a why or how has none. A filter (`where` or `has`) on a term that is optional for the type leaves out every page without it, so use one only when the question means exactly those pages; otherwise list the type. A question about any of several values or types asks for them in a list (**Format 2**) rather than list a whole type. Across a key split by page type, it asks by the old name, which matches each page by its own type: `{"type": ["plant", "task"], "where": {"status": "open"}}`.
2. **Then the terms.** At least one question needs each type, or the type is dropped or the question added; a field or relation is there because a question or a page body needs it. Usually 5 to 12 types; fewer is fine when no question needs more, and about three can be right for a small subject. A new one only where it needs another template or other relations; no catch-all type. A handful of relations. Start from things every reader knows: person, organisation, event.
3. **A one-line `def` for every type and relation**, sharp enough to choose between two types.
4. **`required` is a promise** every page of the type keeps, or the check fails. Require only what the material always states; the rest is `optional`. When pages exist already, require only what each of them has, or gets in the same change.
5. **A contract's suggestions.** The contract of a source type may have a `## Data model` section. It is a suggestion: offer its questions beside the user's own, and keep a type or relation only when an adopted question needs it. Record what the user declines, so it isn't offered again.
6. **Names go into commit messages,** so avoid the words the guard refuses there (wiki-conventions, **Git**).

## Drawing
A plan that adds or changes types, fields or relations also shows the model as a picture: a box per type, an arrow per relation. It comes on top of the full text, never instead of it, and before you ask for the go. With nobody to answer, skip it. The picture is an aid, not one of the parts that must be shown in full: the link is enough, and a go counts without it.
1. **A folder that isn't a git repo yet** (as a new or adopted wiki may be): the command runs only in a repo. Ask whether you may run `git init` now, for the drawing; it only creates `.git/`, which stays even if the user then says no to the plan. On a no, skip the drawing and say so.
2. **Write the draft,** the whole proposed `ontology.md`, to `~/.cache/wiki-sources/<wiki>/_ontology/draft.md`, with `~` written out and `<wiki>` the name of the wiki's root folder. It is outside the wiki. Use the Write tool (Copilot: the file-creation tool), and make the folder if it is missing. If an earlier draft is there, read it and replace its whole content (with the edit tool where the create tool refuses an existing file). If you can't write the draft, don't draw: the command would draw the earlier one.
3. **Draw it:** `{wiki} ontology graph --draft`. It prints the picture's path and a `file://` link. Give the user the link to open in a browser; if your client can show an SVG file, show it too. Where the link doesn't open (a cloud session, or a browser that may not read the folder), show or send them the file if your client can, otherwise give them the path; in a cloud session, say that the path is on the session's machine, not theirs.
4. **After a change to the types, fields or relations,** write the draft and draw again.

Problems the command finds in the draft are problems in the plan: fix them first, then draw again. A `Note:` line about a question's filter is not one: keep the filter when the question means exactly those pages. If anything else here fails, say so and go on with the text. The picture lies in `.git/`, so it is never committed; `{wiki} ontology graph` draws the wiki's own `ontology.md` at any time.

## Derive
For a set-up wiki without `ontology.md`, on the user's yes to the offer. It changes how pages are described, not what they say.
1. **Read:** `{wiki} query --summary` (cut at 200 lines, `… N more`: then `{wiki} query --type <type>` for the types not shown), CLAUDE.md, `templates/`, `wiki/index.md` and the recent `wiki/log.md`; `{wiki} sources list`, then `{wiki} sources contract <type> --section 'Data model'` once per type (exit 1: it has none).
2. **Draft** version 1 by **Drafting**, from what is there:
   - A type per `type:` value in use or named in "Pages"; its folder is the one most of its pages are in; its `def` comes from "Pages" (ask when it is missing).
   - A field for every key in use, its kind from the values; `required` only where every page of the type has it; `status_as_of` on the types whose template has it.
   - A key with a small fixed set of values, a different set per type (`{wiki} query --type <type> --has <key>` shows them), is split: a field per type, and the key in `deprecated` with a replacement per type (**Format 2**) and `since` 1.
   - A relation only for a key that holds links to pages of one or two types; ask for its meaning and inverse. Other links stay in `related`.
   - An old spelling (`due-date`, `Meeting_Note`) goes in `deprecated`, with its new name and `since` 1. A type or key with any other character (a space, `é`) can't be listed there: its pages are changed by hand. The summary's "Keys not read" line, its second, names candidates: look at the page first, since a line of a longer value can look like a key.
   - The questions (**Drafting**, 1). Ask first which ones the user has put to the wiki lately. A user who wants none yet may have none at version 1, and no type is then dropped for lack of one; say that the first later change will need them (**Change procedure**, step 1).
3. **Reviewer:** one subagent gets the draft, the summary of the pages (step 1), the questions and this file's path, and reports overlapping terms, terms no question needs, relations no page or source states, names likely to change later, and filters that miss pages (**Drafting**, 1). Settle its findings in the draft, with the user where they need an answer, before you show the plan.
4. **Plan,** shown in full: `ontology.md` and its picture (**Drawing**); what happens to the pages (retyped, renamed keys, links made into lists, `related` entries that became relations); the hand edits: pages without a type, pages of one type that share a name (merged, or given distinguishing names), keys not read, keys `migrate` can't rename (**Format**, **Names**); the templates without their frontmatter; and CLAUDE.md `## Pages` beside the old text, as the pointer `/wiki:init` writes plus any rule `ontology.md` has no place for (a "No `ontology.md`, by choice" or "No `ontology.md` yet" line goes); for a format 2 model, what **Change procedure** step 1 says before the yes about older copies. Run `git status` first: uncommitted changes under `wiki/` or `templates/`, or to `CLAUDE.md`, are the user's to commit before you go on.
5. On the yes to this plan (the one to the offer doesn't count), go on with the **Change procedure** from step 2. Its commit is `Schema: ontology v1: derived from CLAUDE.md Pages and templates`. An error the plan didn't foresee is shown and settled with the user; a value a page lacks makes the field `optional`.

Without a yes the wiki works as before. "Not now" and "no" are each noted in CLAUDE.md (`/wiki:init`, **Check mode**): the first quiets the session start's offer until the wiki has twice as many pages, the second ends the offers.

## Change procedure
One change is one new version, one migration and one commit. Finish it before starting another: migrate refuses pages with uncommitted changes.
1. **Show it and get the yes.** The `ontology.md` diff with `version` + 1 and, when **Drawing** calls for it, the new model's picture; the pages it touches, found with `{wiki} query` (`--type <old>`, `--has <old key>`, `--where <field>:<old value>`); the template, `wiki/index.md` and CLAUDE.md edits. Run `git status`: uncommitted changes to these files that this run didn't make are the user's to commit first. A model without questions is valid only at version 1, so it gets its 5 or more in this same change (**Drafting**, 1). If the user doesn't want to settle them now, the change waits for `/wiki:init review`: file the material under the closest type, and leave a `filing` question or keep the one there is. When the change sets `format` 2, say before the yes: update the plugin in every client, machine and cloud environment that uses or serves this wiki; until then, don't accept a fix to `ontology.md` that an older copy proposes. A "no": note it in the log entry or report of the run that proposed it.
2. **Edit `ontology.md`, and nothing else yet.** A term is never redefined; only the wording of a `def` may improve.
   - Renamed, or a changed meaning: add the new term, and move the old one out of its table into `deprecated`, `since` the new version. Update every list and `to` that names it.
   - Dropped, or split with no rule by page type: the same, with `replaced_by: null`.
   - Value of an enum, or of a list with `values`, renamed: the new value replaces the old in `values`, and the old goes in `replaced_values`. Older entries that point to the old value get the new one.
   - A key split by page type, such as a `status` with other values on each type:
     1. **For step 1's diff, before the edit,** find the types that have the key: those that list it in `ontology.md`, and any other whose keys in `{wiki} query --summary` include it or an old name of it (for types the summary leaves out, ending in "… N more": `{wiki} query --type <type> --has <field>`). For each of them, and each value and replaced value of the old field: `{wiki} query --type <type> --where <field>:<value>`. Read the value each line shows, since a query for an old value also returns pages at the new one.
     2. A new field per type. Each gets those of the old one's `values` and `replaced_values` that its pages hold, and the value a kept replaced value stands for. The plan lists each value no page holds, and asks which type's field gets it.
     3. In each type's `required` or `optional`, the new field replaces the old one; a type you give no new field loses the old one there.
     4. The old name moves out of `fields` (or `relations`) into `deprecated`, `since` the new version, `replaced_by` an object from each type to its field (**Format 2**). No type keeps the old name; the pages of a type left out are changed by hand.
   - `values` added to a list: `{wiki} query --has <field>` shows each page's items (where it ends in "… N more", add `--type <type>`, type by type). The plan shows the pages whose items don't fit, each with its remedy: a value added, a `replaced_values` entry, or a hand edit.
   - A type that a `replaced_by` object names: renamed, its key gets the new name, as every `to` that names it does. Dropped, its key goes, and an object left empty becomes `null`. Merged: before this change, finish by hand what the split left, in a commit of its own (**Nothing in the model changes**, below), since a leftover page would follow the merged type's entry; then one entry stays, or none when the replacements differ.
   - A key split by hand earlier (`replaced_by: null`, or no entry in `deprecated`) may stay so. The exception is a decision's `status`, where another program reads the wiki through this model: it would find no status. Then the `null` becomes an object (`{"decision": "decision_status"}`), or the missing entry is added, in a change like any other. Where another type still lists `status`, that type gets a field of its own in the same change (split by page type, above): a name can't be both live and deprecated.
3. **Migrate, before any page is edited by hand.** Run `{wiki} ontology migrate`: it prints what it would do and writes nothing. Show it. Where it says a type doesn't list the replacement, fix `ontology.md` and run it again: correct `replaced_by`, or, where the split missed it, add the field to the type's `required` or `optional`. If it moves pages, or does anything step 1 didn't show, get a second yes; on a "no", put `ontology.md` back as HEAD has it with the Edit tool (a derived one is new: delete it with `rm ontology.md`) and stop. Pages listed as outside their type's folder move only with `--moves '<page>' ...`: the user picks them, since the type may be what is wrong. Then run the same call with `--apply`, and keep its output for step 4: a later run no longer lists what is left by hand for pages already moved. It also exits 1 when it refused a page or failed on one (do what the reason says and run it again; not for the pages a run under way has written, see **In the middle of an ingest or a research run** below) or when the pages it touched have errors that step 4 fixes.
4. **Then the edits by hand:** what the `--apply` run listed under "By hand"; keys it can't rename (**Format**, **Names**); pages that get another type (`git mv` first, then the frontmatter); `related` entries that are now in a relation of the same page (**On the pages**); rows in `wiki/index.md` (a new folder gets its own section); template bodies; CLAUDE.md. A merge of two pages keeps one, with the other's facts, sources, and names in `aliases:`, and rewrites the links to the other.
5. **Check:** `{wiki} ontology check` has no error this change caused (after a derive: none at all) and none of its old terms in use. Its warning about a missing log entry goes with step 6. Never loosen the model to make a page pass; that is a new proposal.
6. **Log:** prepend `## YYYY-MM-DD | schema | ontology v<N>: <summary>` to `wiki/log.md`. The heading must name `ontology v<N>`. Below it: terms added, deprecated and migrated, pages moved.
7. **Commit.** First see in `git status` that nothing unrelated is staged; if something is, ask the user. Then `git add` each path you changed, by name (`ontology.md`, pages, templates, `CLAUDE.md`, `wiki/index.md`, `wiki/log.md`); a moved page or renamed template by its **new** path only, since `git mv` has staged the old one. Then `git commit -m "Schema: ontology v<N>: <summary>"` **without paths**: with paths, a moved page's old file would stay in HEAD.

**In the middle of an ingest or a research run** (or a clarify question whose page is already edited), this commit comes before the run's own, and holds nothing of the run's facts, index rows or log entry. Migrate refuses the pages the run has already written; that is expected. Change those by hand and commit them with the run. Step 5 doesn't count what the check says about them: the run's own page check does, once they are moved. A page the run created is untracked: it moves with plain `mv`, at any time. A tracked page the run edited moves with `git mv`, only after the `Schema:` commit, since `git mv` stages it; the run's own commit is then also made without paths, because it carries the staged old path.

**Nothing in the model changes** (pages still using deprecated terms after an earlier change, or only moves): show the dry run and get the yes, then steps 3 to 7 with the current version; no version bump.

**A merge conflict in `ontology.md`** is the user's to decide; an unattended run aborts the merge. Keep both sides' terms, set `version` to the higher one + 1 and `format` to what the merged file needs (**Format 2**), and prepend a `schema` entry for it, all in the merge commit. A name one side deprecated stays deprecated, and a type one side renamed gets the new name in the other side's `replaced_by` objects. Migrate only after the merge commit, by "Nothing in the model changes" above. When two changes with the same version number merged without a conflict, the next change takes care of it with its + 1.

## Review
For a wiki with `ontology.md`, only with a user who answers. Nothing is written before the go in step 5 but **Drawing**'s draft and picture.
1. **Read:** `{wiki} ontology check`, `{wiki} query --summary`, `ontology.md`, the open `filing` questions in `open-questions.md`, the `schema` entries of `wiki/log.md`, the newest `outputs/init-research-*.md` and `outputs/ontology-review-*.md`, and the source types' suggestions (**Derive**, step 1). If `ontology.md` is malformed, propose the fix first. A message that its `format` is newer than this plugin reads is not that case: tell the user to update the plugin, and stop; never propose a fix to the file.
2. **Question pass:** run `{wiki} query --cq <id>` for each question with a query. Then one subagent judges every question, given the purpose, the results, `{wiki} query` (resolved in its brief) and `wiki/index.md`: answered, partly (what is missing) or not. On a young wiki an empty result may only mean no material yet. Ask the user which questions they have put to the wiki lately, and whether the purpose has brought new ones or retired any.
3. **Proposals,** one at a time, each with a recommendation "yes" accepts. Each rests on a finding of the check, a question the wiki can't answer, a `filing` question, a type no page uses or no question needs, or a suggestion one of the wiki's questions needs that no earlier review declined. It may add, rename, split, merge or drop a type, field or relation; change what is required or carries `status_as_of`; change the questions; retype or move pages. If the purpose itself has changed, offer the skill's research step (its **Structure** agent) on the new scope first.
4. **Reviewer:** one subagent gets the proposed changes, the findings, the question pass and this file's path, and reports overlapping terms, terms no question needs, a redefinition where a deprecation belongs, and relations no source states.
5. **Plan:** the change as the **Change procedure** step 1 shows it (and, when **Drawing** calls for it, the new model's picture), the `filing` questions it settles, and the record. Ask: "Go?"
6. **Apply:**
   - The change, by the **Change procedure** from step 2; the record is written before its step 7 and is among the paths of that commit. When the model and the pages stay as they are, the record gets a commit of its own (`Ontology review YYYY-MM-DD`).
   - The record is `outputs/ontology-review-YYYY-MM-DD.md` (frontmatter `type: report`): what was found, decided and declined, with reasons. Derive writes one too, the same way, when the user declined a suggestion.
   - Each settled `filing` question, afterwards, closed as `{plugin}/skills/clarify/SKILL.md` says for one the user answered (**Each question**, steps 3 and 5; read it with the Read tool), with its own commit.
