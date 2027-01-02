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

The move is built: `questions.py`, `connectors.py` and `validation.py` in `shared/`; `permissions.py`, `settings_json.py` and `validation_main.py` (the tests' command line) in `sources/`; the shared helpers stayed (`docs/dev/layout.md`). Two steps are left, a pull request each:

1. `validate_contract` and `validate_instance` (`validation.py`) split into functions that return their findings, as in phase 3. Their callers (`sources/reader_checks.py`, `wrapperlib.py`, `validation_main.py`) write or drop them, output unchanged. `validate_contract`'s and `validate_instance`'s entries in `ALLOWED` (`tests/test_structure.py`) and the `noqa`s go, and the "Not yet" example in `docs/dev/development.md`, "Principles", changes.
2. `settings_rules` (`settings_json.py`) last: a parser can stay one state machine, with its `noqa` and a comment saying so, if splitting it reads worse. This plan's phase 4 and its roadmap item go with it.

## Not planned

- `guard.py`: no split, no refactor for size (16, 22). Its `noqa`s are permanent; its ceiling only shows growth.
- `save.py` stays one module: one feature, and 919 lines with a ceiling. Phase 3 shortens `run`; a split is for when it grows.
- Tests: no limits. `test_save.py` (1191 lines) mirrors `save.py`; it splits if `save.py` does.
