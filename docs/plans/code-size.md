# Plan: the long functions, and splitting `sourcelib.py`

The limits and the shared `main` (phases 1 and 2) are built: `docs/adr.md`, 22 and 30. Two phases are left. Each is its own pull request and changes no behaviour; the existing tests pass, and the edits a phase needs to them are listed with it. Line counts and lists of names are from 2026-11-28: re-measure first. The measurements and the review behind this are in the git history (this file at `7dc5f71`). Indexed in [the roadmap](../roadmap.md); deleted when both are done.

## Phase 3. The long functions outside `sourcelib.py`

Each split follows phase 2's boundary: the pieces are core functions that return findings, and the report wording stays in the command's output layer.

Items 1 and 2 are built: `wiki_check.py` and `lint.py`, each with a model and a view. Item 3 is left.

In this order, one pull request each or a few together:
1. `wiki_check.py` `Check.run`: one function per numbered step; `checks` calls them in order. Built.
2. `lint.py` `report`: one function per rule or group of rules. Built.
3. `sources.py` `op_settings`, `op_check_settings`; `install_source.py` `check`; `save.py` `run`; `file_snapshot.py` `run`.

When a long function becomes several, with their own signatures and docstrings, its module may pass 600 lines. Then the cohesive part moves into a module of its own in the same folder, not a ceiling: a ceiling is for code that predates the limits.

A function in a guard module isn't on this list. Where a split reads worse than the whole (an ordered validation that must stop at the first failure, say), the `noqa` stays, with a one-line reason after the ADR reference.

## Phase 4. Splitting `sourcelib.py`

The modules are in folders now (`docs/adr.md`, 34). The new ones go: `questions.py`, `connectors.py` and `validation.py` in `shared/`, because `lint` or `wrapperlib` needs them; `permissions.py`, `settings_json.py` and validation's command line in `sources/`. Their tests go in the same folders of `tests/scripts/`. Measure again at the split: the names below are from 2026-11-28.

First `sourcelib.py`'s `%` formatting is converted in place, output unchanged, and its name leaves `ruff.toml`'s `UP031` list (built): a new module is on no list. Then a pure move, reviewed as one: names move, bodies don't. Then, in their own pull requests, the splits of `validate_contract`, `validate_instance` and `settings_rules` (`settings_rules` last: a parser can stay one state machine, with its `noqa` and a comment saying so, if splitting it reads worse).

**By responsibility, function by function,** not along the file's comment sections: those depend on each other in a cycle (connector names call permission rules, which call validation, which calls connector names). The shared helpers stay in `sourcelib.py`, and everything else moves out. The scripts import those helpers at about 90 call sites (`out` 17, `err` 16, `words` 12, `quietly` 12, `toplevel` 10, `native` 9, `git` and `git_out` 9), against about 25 for validation. The other way round, keeping validation and the CLI in `sourcelib.py`, would rewrite the 90 and leave the helpers in a module named after what it no longer holds; this way `lib-source.sh`'s one `_pr_call sourcelib` line changes, which needs a green `--e2e`.

| Module | Holds | About |
|---|---|---|
| `sourcelib.py` | The helpers: `native`, `show`, `_shown`, `out`, `err`, `_sink`, `_b`, `quietly`, `words`, `names`, `_IFS`, `_NAME_CUT`, `_grep_file`, `read_text`, `replace_file`, `git`, `git_out`, `toplevel`, `GitBashPath`; `run_main`, `Die`, `home`, `cache_dir` (2) | 160 lines |
| `questions.py` | Deferred questions: `Question`, `QID`, `QUESTIONS`, `KINDS`, `MARKER`, `MARKER_ANY`, the `_Q_*` patterns, `_q_date`, `open_questions`, `read_questions` | 90 |
| `settings_json.py` | The settings.json parser: `_ParseState`, `settings_rules`, `settings_key_typos`, `SETTINGS_KEYS`, `PERMISSION_KEYS` | 170 |
| `connectors.py` | The pair table (17): `CONNECTORS`, `_PAIR`, `Pairs`, `_SERVER`, `_SERVERS_KEY`, `_pairs`, `TABLE_ERR`, `ConnectorsError`, `BindingMixError`, `connector_pairs`, `server_of`, `cloud_names`, `is_cloud`, `_quoted`, `unquoted`, `binding_rules`, `_has_mcp`, `_both_forms`, `tools_instances`, `wiki_pairs` (the cloud-name wording, `CLOUD_NOTE` and `SETTINGS_CLOUD`, now lives in `wiki_settings.py`) | 150 |
| `permissions.py` | Permission rules: `_PATH_RULE`, `_SOURCE_SCRIPT`, `reader_rules`, `type_rules`, `narrow_rules`, `Needed`, `needed`, `needed_rules`, `user_rules`, `rules_check`, `stale_rules`, `covers`, `_fields`, `_by_list`, `missing_rules`, `blocked_rules`, `settings_check`, `_free_of`, `free_cloud`, `wiki_binding_error`, `cloud_setup` | 300 |
| `validation.py` | Contract and instance validation: `PLACEHOLDER_RE`, `SECTIONS`, `_CACHE_RULE`, `_SCRIPT`, `_OP`, `validate_contract`, `validate_instance`, `reader_errors`, `has_body_section` (with `from questions import _Q_FENCE`), `instance_fields`, `FIELD_ARG_RE`, `manual_keys`; the CLI `lib-source.sh` calls (`_main`, `main`) | 320 |

Every top-level name in `sourcelib.py` is in the table (checked 2026-11-28; `TYPE_CHECKING` is the import idiom each module has its own of); the phase's first step regenerates this list from the file and fails on any name left out. Imports go one way, checked with an AST pass over the current file: `sourcelib` ← `questions`, `settings_json`, `connectors` ← `permissions` ← `validation`. Callers and tests import from the new modules directly; no re-exports. The names were checked against the reviewer's own AST pass; `rules` and `shared` were rejected as too generic.

**Edits beyond import paths:**
- `tests/test_source_neutral.py`: `ALLOWED`'s entry for `sourcelib.py` splits by where each allowed word lands: `claude_ai_`, the docstring example of a pair, goes with `connectors.py`; re-check the rest against the file at phase 4 (`codebase_instance` became `instance_fields` in #118).
- `tests/scripts/sources/test_sync_status.py`: `SS_FILES`, the files of its minimal plugin, adds the modules `sync_status.py` now reaches (`questions.py`, `validation.py` for `manual_keys` and `instance_fields`, and what they import).
- `tests/conftest.py`: the reset of module state moves with it: `sourcelib._shown` and `_sink` stay, `_pairs` becomes `connectors._pairs`. A reset left on the old module would do nothing, silently.
- `tests/test_structure.py`: the folders hold the import direction and keep the guard off the new modules. The entries of `ALLOWED` move with their functions, and a function that writes its findings (`validate_contract`, `validate_instance`) needs one until it returns them, as `sourcelib.py`'s output helpers do for good once it is off the `UP031` list.
- Docs that name `sourcelib.py` for what moves: `plugins/wiki/sources/connectors.md` (line 17) and `docs/dev/layout.md` (lines 30, 40, 42).

Measure a script's start before and after on Windows (Git Bash): five more imports should cost little, but ADR 4 exists because process time there matters.

Open: whether `connectors.py` and `permissions.py` are one module (connector names exist for the rules) or two (ADR 17's table changes for other reasons than the rules). Two is proposed; the grouping works either way.

## Not planned

- `guard.py`: no split, no refactor for size (16, 22). Its `noqa`s are permanent; its ceiling only shows growth.
- `save.py` stays one module: one feature, and 919 lines with a ceiling. Phase 3 shortens `run`; a split is for when it grows.
- Tests: no limits. `test_save.py` (1191 lines) mirrors `save.py`; it splits if `save.py` does.

## The decisions in phase 4
Edited in place when it lands: 12 names `questions.py` as the parser of the deferred questions, 17 names `connectors.py` as the only reader of the pair table. 22, 29 and 34 stay as they are.
