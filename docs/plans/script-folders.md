# Plan: folders for the plugin's scripts

Status: design 2027-01-01, reviewed and approved by the owner. Phases 1 and 2 are built; `tests/` is next.

**TL;DR**
- The Python in `plugins/wiki/scripts/` moves into one package, `wikiplugin/`, with nine folders: the guard, a shared base and seven features.
- A folder imports only itself and the folders below it. A test checks that.
- `wiki.py`, `wrapperlib.py` and the two `.sh` files stay where they are, so wikis, hooks and allow rules notice nothing.
- Names lose a prefix their folder repeats. No function body, message or exit code changes.
- Three phases: prepare and move, both built, then the same folders for `tests/`.
- After the move, rebuild the cloud environments' snapshots.

## Goal

The folder holds 49 Python modules side by side. Nothing shows which belong together or which may import which, but a list in a test.

**Decided by the owner:** move and rename; splitting `sourcelib.py` stays its own plan ([code-size.md](code-size.md), phase 4); `tests/` gets the same folders in a later phase; maintenance cost counts most.

**Must hold:** every module has one obvious home; folders follow the imports; no change in behaviour; the guard no looser, still failing closed, no slower; `scripts/wiki.py`, `scripts/py-launch.sh` and `import wrapperlib` keep working from outside; Linux, Windows, both clients and cloud clones; no shims (`docs/adr.md`, 4).

## The folders

```
plugins/wiki/scripts/
  wiki.py  wrapperlib.py  run-wrapper.sh  py-launch.sh     named from outside: they stay
  wikiplugin/
    guard/     guard  copilot  contract  hookjson
    shared/    sourcelib  wiki_settings  pagelib  pagefacts*  wikitext  callform*
    ontology/  ontology  rules  filters  history  check  check_view  graph  graph_model  graph_view
               migrate  migrate_lines  migrate_links  migrate_model  migrate_view  query  query_view
    lint/      lint  model  view
    save/      save  merge  merge_rules
    sources/   sources  readers  reader_checks  install_source  sync_status
    ingest/    decode_download  expand_saved  file_snapshot  ocr
    session/   start  clone_state  cloud_update  filelib
    setup/     wiki_check  wiki_check_model  wiki_check_view  copilot_allows
```

`*` new in phase 1. The order above is the import order, lowest first.

| Folder | What it is |
|---|---|
| `guard/` | What the guard loads at each tool call |
| `shared/` | What several features use and none owns |
| `ontology/` | The data model, and finding pages by it |
| `lint/`, `save/` | One command each |
| `sources/` | Which sources a wiki has, whether they are valid, bound and due |
| `ingest/` | Helper commands for what a reader returned |
| `session/` | The hooks at session start |
| `setup/` | Checking or writing a wiki's setup on a machine |

**Where a module goes,** the first that fits:
1. The guard loads it: `guard/`.
2. It serves one feature: that feature's folder. A new command that fits no line above gets a folder of its own, even for one module.
3. Several features use it: `shared/`. If it is itself a command, or plainly part of one feature, it stays in that feature's folder, as long as everything that imports it is there or higher.

`scripts/` itself takes only what something outside starts by path or imports by name.

**Renamed** (the other modules keep their names):

| Old | New |
|---|---|
| `guard_copilot` | `guard/copilot` |
| `ontology_<x>` (13 modules) | `ontology/<x>` |
| `lint_model`, `lint_view` | `lint/model`, `lint/view` |
| `save_merge` | `save/merge` |
| `session_start` | `session/start` |

**Placements that need a reason:**
- `contract` and `hookjson` are in `guard/`, though commands use them too: the guard's rules bind them (no style rewrites, no `typing` at run time). One folder replaces three lists of their names.
- `query` is in `ontology/`. It reads pages by the model, and `migrate_view` uses its view, so two folders would import each other.
- `sync_status` is in `sources/`, because `sources.py` imports it. It also asks `save` about unsaved commits, so `save/` is below `sources/`.
- `install_source` is in `sources/`, not `setup/`: it checks a contract or an instance and writes it.

## The design

**One package.** A wiki's own wrapper runs with `scripts/` on its import path. With nine folders directly there, a wrapper's own module named `shared.py` would silently get the plugin's. Only `wikiplugin` and `wrapperlib` are visible now.

**Two small moves first.** Two loops would remain between folders. Each comes from shared knowledge kept in one feature's module, and each goes by moving functions down, bodies unchanged:
- `lint` imports `ontology_check`, which imports `lint_model`. The page facts (`REQUIRED`, `text_lines`, `_val`, `facts`, `missing_fields` and their patterns) move to `pagefacts.py`.
- `save` imports `session_start`, which reaches `save` through `sync_status`. `TYPO_QUOTES` and `unquotable` move to `callform.py`.

**Imports.** One form, absolute: `from wikiplugin.shared import sourcelib`, `from wikiplugin.shared.sourcelib import Die`. A renamed module keeps its old name inside the importing file (`from wikiplugin.ontology import check as ontology_check`), so bodies stay as they are. That alias is always `<folder>_<module>`, except the guard's `contract as C`. Every folder has an `__init__.py`, empty.

**`sys.path`.** Only `wiki.py` sets it. The `sys.path.insert(0, <own folder>)` lines in the other modules go: in a sub-folder they would load a second copy of a module, with its own cache. So a module can no longer be started as a file, which no hook, skill or document does. The 15 `__main__` blocks go with them; `wiki.py` and `guard.py` keep theirs. Without one, a direct start of `guard.py` would exit 0 and say nothing; with it, after the move, it fails.

**`wiki.py`.** Its command table holds dotted names, loaded with `importlib.import_module`. Its six imports inside functions change form. The version gate and the fail-closed `try` stay.

**Paths.** Five places compute the plugin's folder from `__file__` and go two levels up further: `contract.PLUGIN`, `session_start.PLUGIN`, `cloud_update.PLUGIN`, the hooks folder in `save.py`, `wiki_settings._TEMPLATE`.

**The check.** In `tests/test_structure.py`, `FOLDERS`, the ordered list, replaces `LAYERS`. It checks:
- no import goes up, in functions and for types too; `guard/` imports only itself;
- `wrapperlib.py` imports only `guard/` and `shared/`; the sources' wrappers, the `wiki-context` server and the repo's `scripts/` import nothing of `wikiplugin`;
- no import cycle at load time. Two inside functions stay and are listed: `ontology` with its subcommands, `save` with `merge`;
- `guard/copilot` never imports `guard/guard` at run time;
- pure modules: every `model`, `view`, `*_model` and `*_view`, and a short list of the others. Each one's test is `test_<folder>_<module>.py` or `test_<module>.py`; one with neither is listed;
- an empty `__init__.py` in every folder, one import form, no `sys.path` outside `wiki.py`.

The checks must not go quiet: `from wikiplugin.lint import model` counts as `lint.model`, the lists are keyed by folder and module (two folders may each have a `model.py`), a scan that finds too few modules fails, and each rule has a made-up case in the new import form.

Given up: the order of modules within a folder (`readers` below `reader_checks`), now only kept free of cycles.

## Protection and failures

- The guard protects `<plugin>/scripts` as a whole, so the sub-folders are covered. No guard rule changes. Its modules change only in import lines, the `sys.path` lines and the depth of `contract.PLUGIN`.
- A wrong depth there would make the guard protect the wrong folder. The guard's tests fail in the hundreds then.
- **A direct start of `guard.py`,** after the move, exits 1 instead of answering. No hook line does it, and the hook line turns any exit but 0 into a block. The commit message and `guard-internals.md` say so.
- **Cloud clones** update themselves while the other start hooks run. An import made after the update, in a process started before it, fails. In practice that is the status hook: the session starts without its status text. If it hits the guard, the guard refuses that call. Any change across files has this window today. Here it returns at each start from an old snapshot, until that is rebuilt (up to about seven days).
- A wiki's wrapper that imports `contract` or `sourcelib` itself breaks. `wrapperlib.py` has always forbidden it. Check the owner's wikis before the move.

## Delivery

No spike: a prototype ran all that could change the design.

**Phase 1, prepare** (built; flat names, three pull requests):
- The code: `pagefacts.py` and `callform.py`, each with its row in `LAYERS` and a test file; the `sys.path` lines, the 15 `__main__` blocks and the imports only they used go, with a check that neither comes back.
- The tests: those that list `scripts/*.py` recurse and fail when they find too few; helpers load modules by dotted name; lists are keyed by path. Unchanged, `test_shared_helpers.py` would read 2 files instead of all, and still pass.
- Alone, for the owner's review: `.github/workflows/claude-review.yml` says "the guard's modules" without file names. Here and not in phase 2, because the review doesn't run on a pull request that changes its workflow.

**Phase 2, the move** (built; one pull request, `--e2e`): the folders and names, import lines, `wiki.py`'s table, the five paths, `test_structure.py`, lists keyed by file name (`test_code_size.py`, `test_comments.py`, `test_source_neutral.py`, the copied mini-plugins), `ruff.toml` (its exemptions list the new paths, in the `{a,b}` form the test reads), sorted imports outside `guard/`, and the files under [Rules and docs](#rules-and-docs-this-changes). In one, because every half-moved state is another cloud window and needs a test that knows both layouts.

Found in phase 1, easy to miss because the tests would stay green:
- `output_places` in `test_structure.py` knows `sourcelib` and `wrapperlib` by their flat names: it must know `from wikiplugin.shared import sourcelib` too.
- The empty `__init__.py` files don't count toward `FEWEST_SCRIPTS`.
- `broken_guard` in `test_run_wrapper.py` must break the guard in its new folder: with the old path the guard still fails closed, but for a missing package.

Its description proves that it only moves:
1. A script compares each module's syntax tree before and after, import lines aside. Only the five paths and `wiki.py`'s dispatch may differ.
2. `git diff -M` shows each file as a rename.
3. The suite passes on both platforms, no expected message or exit code edited.

After the merge, the user: rebuilds the cloud snapshots; in one wiki per client runs `{wiki} wiki-check`, a refused write and a wrapper.

**Phase 3, `tests/`:** the same folders, under `tests/scripts/`, as `tests/sources/` already holds the fakes. Test files keep their names, since pytest needs them unique. It needs a short design first: only 37 of 115 test files match one module, and `AGENTS.md`, the review workflow and `run-tests.sh` name test paths.

**Then** `sourcelib.py`'s split. After the folders, so its new modules are made where they stay: `questions.py`, `connectors.py` and `validation.py` in `shared/`, because `lint` or `wrapperlib` needs them; `permissions.py`, `settings_json.py` and validation's command line in `sources/`. Measure again at the split: the names in that plan are from 2026-11-28.

**Size of phase 2:** about 180 files and 1,500 changed lines, nearly all import lines.

## Rules and docs this changes

The owner accepted each rule change (2027-01-01).

| Rule | Change | To keep it instead |
|---|---|---|
| `AGENTS.md`, editing rules | "in `guard*.py`, `contract.py` and `hookjson.py`" becomes "in `wikiplugin/guard/`". Nothing is added: with `CONTRIBUTING.md` it has 8,173 of at most 8,191 bytes, 8,148 after this | None: `guard*.py` doesn't match `guard/copilot.py` |
| `.claude/skills/new-source-type/SKILL.md` | The new paths of `contract.py`, `sourcelib.py` and `guard.py` | None |
| Decision 30 | `<command>_model.py` becomes "`model.py` or `*_model.py` in the command's folder", the same for views | Keep `lint/lint_model.py` and `lint/lint_view.py` |
| Decisions 16 and 29 | "The lowest layer names the pure modules" and "the layers" become the list of pure modules and the folders | Keep `LAYERS` beside `FOLDERS`: two lists to keep in step |
| Decisions 22 and 27 | The new names of `guard_copilot.py` and `save_merge.py` | None |
| New decision | Folders by feature over a guard folder and a shared folder, in one package | None |

Docs and comments that name a moved file:
- `docs/dev/`: `layout.md` (the tree and the rule above), `architecture.md` (its layers diagram draws the folders), `guard-internals.md`, `development.md`.
- `docs/guard.md`, `docs/skills.md`, and the plans that name renamed modules, `code-size.md` first.
- What wikis load: `sources/connectors.md`, `sources/copilot-reads.md`, `cloud/SETUP.md`.
- Comments in `wiki-context-mcp/server/wc_names.py` and `wc_pages.py`.

## Risks and open checks

- The guard's start on Windows: about 0.2 ms more on Linux, unmeasured there. Measured in phase 2.
- `wikiplugin/sources/` (code) and `plugins/wiki/sources/` (the source types) share a name. Accepted: the command is `sources`.
- Open branches conflict with the move. Merge or close them first.
- The review leans on the proof, not on reading 180 files.

## Rejected

Graded on maintenance (50%), requirements (30%), migration risk and size (20%), out of 10:

| Design | Maint. | Req. | Risk | Total |
|---|---|---|---|---|
| **This one:** features, in one package | 8.5 | 9 | 7 | **8.4** |
| A: features, nine folders directly in `scripts/` | 7.5 | 8.5 | 7 | 7.7 |
| B: folders are layers (`pure`, `guard`, `lib`, `commands`) | 6.5 | 8 | 7.5 | 7.2 |

- **A** is the backbone. Its folder names can clash with a wiki's own modules.
- **B** gave the one package and the test that reads folders. But `commands/` holds 21 modules, a feature is spread over two folders, and only the ontology's modules lose their prefix.
- **Only the large groups in folders:** the rest stays a flat list of about 25.
- **Code in `__init__.py`** (`import save` keeps working): `save/merge.py` would overwrite a function named `merge`.
- **Moving in steps:** see phase 2.

## Evidence

A prototype of this design, 2027-01-01, on Linux: 47 files show as renames; 203 import edges, none upwards, no cycle at load time; mypy clean; the guard refuses a write to `wikiplugin/guard/guard.py`. In the full suite only tests that name files or modules fail. Design A's prototype, the same folders without the package: old and new files mixed, both ways, make the guard refuse; `contract.PLUGIN` at the wrong depth fails 596 of the guard's tests; its start takes about 0.2 ms more on about 25.

## Review outcomes

**Round 1:** no blocker, seven major findings, all accepted. `filelib` broke the placement rule and moved to `session/`. A new one-module command had no home. A direct start of a module was lost unsaid. The new structure test could check less without failing. Two of `sourcelib`'s future modules were placed against the import order. The byte limit of `AGENTS.md` and several files that name moved modules were missing. Of the minor ones, the type-only exemption was dropped as unneeded, and the shared name `sources` was accepted. From checking them: the workflow edit moved to phase 1.

**Round 2:** ready. No blocker or major; six minor findings, all taken: the workflow edit is a pull request of its own, and wording.
