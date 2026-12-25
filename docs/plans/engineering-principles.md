# Plan: engineering principles, enforced

Indexed in [the roadmap](../roadmap.md); deleted when done. Measured on `main` at 152a747, 2026-12-23, ruff 0.17.6; the word and byte counts again at 6db7ff1, 2026-12-24.

**TL;DR**
- Three new decisions (28 short decisions and docs, 29 principles, 30 command shape), three rewritten (6, 16, 22), three with one clause changed (13, 14, 15).
- What a machine can check blocks a pull request: ruff rules, a structure test, a docs test, a word limit on decisions. The rest is review; a second CI review proposes refactorings.
- Checks cover all code from the start. Ruff hits are fixed; other older code sits on an exceptions list or under a ceiling that only goes down.
- One file per decision, in two groups; `docs/adr.md` is the index.
- Seven pull requests put it in force; later ones shorten long decisions and split two modules.

## Goal and requirements
The owner's decisions, 2026-12-23:
1. Lint and tests block what they can check; review covers the rest.
2. A separate, non-blocking CI review proposes refactorings (DRY, single responsibility, separation of concerns). The agent following the pull request fixes the small ones and files the rest as issues labelled `refactor`.
3. Descriptive names before comments; comments are the exception.
4. A command's model and controller are always separate; a view where there is a report to present.
5. No CLI framework until a command has several combinable options.
6. Functional by default, in substance; pure code is marked by module.
7. An expected outcome is a return value, not an exception.
8. One file per decision, general or wiki; a tested limit of about 200 words.
9. The agreed ruff rules; existing hits fixed as rules are switched on; the guard exempt from style-only rewrites.
10. Tests: a pyramid of unit, functional and end to end; fakes and mocks push cases down; real code first, then fakes, then mocks.
11. Refactor what you touch, an issue for the rest.
12. Docs that scan: a TL;DR on long pages, a diagram for each named complex part.

## The decisions
Each lands in the pull request that makes it true ("Delivery").

### 28. Short decisions, pages that scan, few comments (new, general)
**Decision.** A decision is one file of about 200 words under `docs/adr/general/` or `docs/adr/wiki/`, with a diagram where it helps; `docs/adr.md` is the index and the numbers never change. A decision says what holds now: its history is in git, its detail on the page where people look for it. A docs page over 1,500 words starts with a TL;DR. A named complex part has a Mermaid diagram, updated in the pull request that changes the part. In code, a descriptive name comes before a comment: a comment is for what a name can't carry (a hidden constraint, a platform quirk, a security reason), never for change history, which goes in the commit.

**Why.** The decisions had grown to 15,500 words in one file and were no longer read. A comment that restates the code or records an old change goes stale and hides the comments that matter. About a hundred files cite the numbers, so they stay.

**Consequences.**
- Tests check the word limit (older decisions have ceilings that only go down), the index, the TL;DRs or contents lists and the diagrams of the named parts (`tests/test_docs.py`).

### 29. Engineering principles, checked by machine first (new, general)
**Decision.** Three principles hold for all code. *Single responsibility:* gather what changes for the same reason, separate what doesn't. *Separation of concerns:* named layers with one import direction. *DRY:* one home for each piece of knowledge; code that only looks alike and changes for different reasons stays apart. Nothing is split for a number alone. Refactor what you touch; what doesn't fit the change becomes an issue labelled `refactor`. What lint or a test can check blocks the pull request; the rest is review. A refactoring review, a CI job of its own, reads beyond the diff once a pull request is ready and posts at most three ranked proposals; it never blocks.

**Why.** Rules kept only in prose were applied unevenly: one option parser was copied into eight modules. A machine check costs no attention. The wrong abstraction costs more than duplication. A reviewer with one task and a fresh context finds the helper a diff duplicates.

**Consequences.**
- The layers, the pure modules and the allowed exceptions, each with its reason, are in `tests/test_structure.py`.
- A check over older code starts from an exceptions list or a ceiling that only shrinks (22).
- The agent following a pull request handles the proposals (13).

### 30. A command is a model, a controller and, for a report, a view (new, general)
**Decision.** A script command keeps its model and its controller apart. The model takes typed values and returns values; it knows no `argv`, printing or exit code. The controller (`main`) parses `argv`, calls the model and writes the result. A command that presents a report adds a view: a pure function from the model's data to text. One-line results and refusals need none. An expected outcome is a return value; an exception means the function couldn't do its job. Allowed: catching an OS or parser error where it occurs, one `Die` raised up to `main`, and a broad catch at an outer edge (the guard fails closed). No CLI framework: each `main` parses by hand, and `wiki.py` dispatches.

**Why.** A model that prints can't be reused, or tested without reading stderr. `argparse` would change usage text, exit codes and option abbreviation, which callers and the guard's call-form grammar rely on.

**Consequences.**
- A split-off `<command>_model.py` or `<command>_view.py` is a pure module (16).
- The scripts share `sourcelib.run_main`, one `Die` and `contract.plugin_arg`; `sync_status` and `save` keep their own `main`.
- Messages and exit codes are an interface: a split leaves them as they are.
- Reconsider a framework at the first command with several combinable options.

### 16. Functional by default (rewritten, general; was "Functional style where it fits")
**Decision.** The model is pure functions: values in, new values out. I/O, the clock and the environment stay at the edges and are passed in. New code keeps no mutable module state and doesn't change its parameters. Pure code is marked by module: the lowest layer in `tests/test_structure.py` names the pure modules, which do no I/O, don't print, don't read the clock and import only pure modules. A value built from an iterable is a comprehension, a generator expression or `any`/`all`; a loop stays for I/O, early exit, ordered validation or running state. Prefer higher-order functions, and method chains where a type already offers them; no fluent wrappers of our own; bash stays builtin-first.

**Why.** A pure function is tested with plain values and reused without side effects. Marking by module makes purity checkable through imports. Most loops here do I/O or validate in order, and read better as loops. The guard fails closed, so a changed evaluation order can wrongly allow or block a call.

**Consequences.**
- ruff enforces the simple cases, the structure test the rest; a cache or an older mutation is listed with its reason.
- Older code changes when touched, or through an issue.
- The guard's modules get no style-only rewrite: an older finding there carries a `noqa`.

### 22. Size and complexity limits (rewritten, general)
**Decision.** In the Python under `plugins/` and `scripts/`, ruff enforces pylint's and McCabe's defaults per function: complexity 10, 6 returns, 12 branches, 5 arguments, 50 statements. A test caps a module at 600 lines. Older code is held by a ratchet: a function over a limit carries a `noqa` on its `def` line with its reason, a module over the cap a ceiling in the test, within 20 lines of its size. A ceiling follows the file down; a pull request that raises one says why in its description. A module that passes 600 is split by responsibility (29), never for the number alone. `tests/` is exempt. The guard's modules meet the limits in new code only; `guard.py` is one file by design (3), its Copilot rules apart in `guard_copilot.py`.

**Why.** Nothing in the lint stopped a module from collecting concerns or a function from growing. The numbers are conventions readers know; complexity predicts defects better than length. Per-function `noqa`s, so a file with one old offender still checks its new code.

**Consequences.**
- `RUF100` flags a `noqa` no longer needed.
- Decisions use the same ratchet for their length (28).
- What is left to split: `docs/plans/code-size.md`.

### 6. Tests: unit, functional, end to end (rewritten, general)
**Decision.** Each case is tested at the lowest layer that can show it. *Unit:* one function or class, called with plain values. *Functional:* what a user does, a command or hook through its `main(argv)`, in-process, against a scratch wiki and fakes. *End to end:* the full flow through real processes (shells, hooks, the call form): a few chosen cases per boundary, each with its reason, the full matrices under `--e2e`. Live checks, a real agent session with a model, are not tests: they run by hand, with results in `tests/live/`. Use fakes and mocks to push cases down the pyramid: real code first, then fakes, then mocks.

**Why.** A rule of the model fails clearest as a unit test; the process boundary is the same for every case, so a few cover it. Pure models and passed-in dependencies (16, 30) push cases down. A model's answer isn't repeatable, so a live check can't gate a merge.

**Consequences.**
- A pure module's tests use no files, processes or patches (checked).
- An unsplit command keeps its cases at `main`; they move down when it is split.
- pytest from `.venv` (15), one module per xdist worker; plain and `--e2e` are separate required jobs.
- `--e2e` before a commit that touches a launcher, a `.sh` file, `hooks.json` or the call form.

This settles the clash between today's 6 (every case through `main(argv)`) and 22 (tests call the core). `--e2e`, the markers and the CI check names keep their names.

### One clause each
- **13:** a session without `gh` may also open issues labelled `refactor`, for the refactoring review's proposals only; the following agent handles refactoring proposals.
- **14:** the review leaves duplication and responsibility to the refactoring review, and flags a raised ceiling or a new exception without a reason.
- **15:** mypy runs on the folders, not a list of files.

In 13 and 14 the clause is paid for by a cut, so their word ceilings don't rise.

### Other files
- **`AGENTS.md`** (8,190 of at most 8,191 bytes today, `tests/test_agent_files.py`): the list of module names in the first rule becomes "the modules in `plugins/wiki/scripts/`", which pays for a "Principles" line in place of "Python style and size": *Principles (`docs/adr.md`, N; `docs/development.md`, "Principles"): a command is a model returning values, a thin controller (`main`) and a view for a report; pure functions by default, I/O at the edges; an expected outcome is a return value, not an exception; names over comments, history in the commit; refactor what you touch, a `refactor` issue for the rest. Comprehensions, higher-order functions and method chains for pure transforms; loops for I/O, state or ordered validation. Bash: builtins first. Guard: no style-only rewrites.* (N is "16, 22 and 28-30", left out here because a test refuses a reference to a decision not yet written.) In "Agents": *MCP tools may open PRs and the refactoring review's `refactor` issues, comment and close issues, nothing more*. In "Plans": *Decisions behind what is built: one file each under `docs/adr/`, added when the work is done*, and the list after "lists every plan" goes. With exactly these words the file ends at 8,171 bytes, 20 below the limit, so a longer wording needs a cut.
- **`docs/development.md`:** a section "Principles" (about 500 words): each principle with a good and a bad example from the repo, the table below, how to list an exception, and why some rule families are left out. "Tests" opens with the three layers and live checks; "Recording a decision" gets the file format.
- **`.claude/skills/fix-issues-ai/SKILL.md`:** its triage closes "a refactor no user would see" as won't fix (line 53), so it would close the filed proposals. A `refactor` issue is weighed by the maintenance it saves instead.
- **`.claude/skills/design-feature-ai/SKILL.md`:** a plan over 1,500 words starts with a TL;DR, so new plans pass the docs test.
- **`docs/plans/code-size.md`:** its items 1 and 2 point here; what it says of `mypy.ini`'s list, `AGENTS.md`'s list and 22's text is brought up to date.

## Rule changes, all accepted by the owner
Each was put to the owner on its own, 2026-12-24. Their changes: mocks named as a way to push cases down (6), higher-order functions and method chains preferred (16, `AGENTS.md`), and the limit to `refactor` issues (row 4).

| # | Change | What a no would have meant |
|---|---|---|
| 1 | New decisions 28, 29 and 30 | The principles stay in `docs/development.md`; the checks still run |
| 2 | 6, 16 and 22 rewritten | They keep their text; 6 and 22 still disagree on where a case is tested |
| 3 | `AGENTS.md`: the "Principles" line replaces "Python style and size", and the module list goes | A pointer to 29 only; the list stays |
| 4 | `AGENTS.md` and 13: a session without `gh` may open issues labelled `refactor`, from the refactoring review only | It lists the proposals in its hand-over |
| 5 | 14 and the code review's prompt: duplication and responsibility move to the refactoring review | Both reviews look for them, with double findings |
| 6 | `/fix-issues-ai`: a `refactor` issue is weighed by the maintenance it saves | It may close filed proposals as won't fix |
| 7 | 15: mypy by folder | Two names are added to its list |
| 8 | `/design-feature-ai`: long plans start with a TL;DR | Plans are left out of the docs test |

## Principle to enforcement
| Principle | Blocks the pull request | Stays judgement |
|---|---|---|
| Single responsibility | `C901`, `PLR09xx`, the 600-line cap (exist) | What changes for the same reason (refactoring review) |
| Separation of concerns | Structure test: layers and import direction; `SLF001` | Whether a module's layer is right |
| DRY | `test_no_copies`, with the two new helpers | A helper the pull request duplicates (refactoring review) |
| Model, controller, view | Structure test: `*_model.py` and `*_view.py` are pure; in a new module only the controller writes output | Whether a result is a report; work left in `main` |
| Functional by default | Structure test: purity, module state, changed parameters; `PLW0603`, `PLW2901`, `C4`, `PERF401`, `SIM`, `FURB` | Which loops are stateful; higher-order functions and method chains where they read well |
| Exceptions | `TRY201`, `TRY203`, `TRY301`, `BLE001`, `S110`, `S112` | Whether an outcome was expected |
| Names before comments | `ERA001`, `N`, `FBT003` | A comment that restates code or tells history (code review) |
| Test pyramid | A pure module's tests are unit tests | The layer of any other case; fakes before mocks |
| Refactor what you touch | None | Refactoring review and the following agent |
| Short decisions, docs that scan | Word limit, index, TL;DRs, diagrams present and naming real files | Whether a diagram is still right |

## Ruff
```toml
[lint]
select = [
  "E", "F", "W", "B", "ANN", "C4", "PERF401", "I", "N", "UP", "RUF",
  "C901", "PLR0911", "PLR0912", "PLR0913", "PLR0915",
  "TRY201", "TRY203", "TRY301", "BLE001", "S110", "S112",
  "PLW0603", "PLW2901", "T20", "SLF001", "ARG", "FBT003",
  "ERA001", "ISC004", "PLW1510", "PLE", "S602", "S604", "S605",
  "RET", "SIM", "PIE", "FURB",
]
ignore = ["E501", "C408", "UP036"]  # UP036: the version gates are deliberate (4)

[lint.per-file-ignores]
# Parsed by an old Python up to the version gate, or the guard's (4, 16): kept for good.
"plugins/wiki/scripts/{wiki,guard,guard_copilot,contract,hookjson}.py" = ["UP031"]
"plugins/wiki/scripts/{guard,guard_copilot,contract,hookjson}.py" = ["PERF401"]
"scripts/pii_check.py" = ["T20", "UP031"]  # stand-alone: prints its own report
# From before UP031: % formatting stays. Names only leave these lists.
"plugins/wiki/scripts/{...}.py" = ["UP031"]
"plugins/wiki/sources/{...}.py" = ["UP031"]
```
- **`tests/ruff.toml`** (new): `extend = "../ruff.toml"` `select = ["E", "F", "W", "B", "C4", "PERF401", "I", "PLE", "ISC004", "RUF100"]` and `ignore = ["E501", "C408"]` (a nested `select` drops the parent's `ignore`). All of `RUF` would give the tests about 150 hits, mostly style. It replaces the `tests/**` line.
- **Hits:** 223 in `plugins/` and `scripts/` without `UP031`, and 83 in the tests (join lines in lists, import order); all fixed, or given a `noqa` with a reason where deliberate: `Die`, `Refused`, `Conflict` and `GitBashPath` keep their names (`N818`, 5), two lines handle typographic characters (`RUF001`), and the outer edges catch everything (`BLE001`).
- **`N812`:** `import contract as C` becomes `import contract` in `copilot_allows.py` and `wiki.py` (17 uses). In the guard's two modules (91 uses) it is style only, so it gets a `noqa`.
- **`SLF001` (35):** names other modules use become public, under names that collide with nothing: `contract._lines` becomes `read_lines` (`lines` is a local there), `_bytes_key` `bytes_key`, `_SHELL_RULE` `SHELL_RULE`, `_home` `raw_home` (`home` is `sourcelib`'s, `test_no_copies`), `sourcelib._unquoted` `unquoted`; the rest likewise (`lint._lines` becomes `text_lines`). Also in the guard's modules: a rename, not a change of logic.
- **The guard's modules** otherwise get `noqa`s (about 23) and two reworded comments (`ERA001`'s hits there are prose), nothing else. The pull request shows that each module's syntax tree is unchanged but for the listed renames.
- **`UP031` for new modules:** a new file is on no list, so it is checked. The structure test fails a listed file that is gone, and holds the number of names (26) as a ceiling that only goes down.
- **Three batches**, each on for the whole repo; one pull request with everything would touch about 30 files at once:
  - R1, bugs and imports: `I`, `ISC004`, `PLW1510`, `PLE`, `S602`, `S604`, `S605`, `ERA001`, `PLW0603`, `PLW2901`, `ARG`, `FBT003`, `T20`, `RET`, `UP`.
  - R2, exceptions: `TRY201`, `TRY203`, `TRY301`, `BLE001`, `S110`, `S112`.
  - R3, simpler forms and names: `SIM`, `PIE`, `FURB`, `RUF`, `N`, `SLF001`.
- `save.py` and `sourcelib.py` are exactly at their size ceilings: a fix there adds no lines.

## The structure test
`tests/test_structure.py`, about 250 lines, reading the syntax tree of every tracked `.py` under `plugins/` and `scripts/`.

1. **Layers.** `LAYERS`, lowest first; a module imports only its own layer or lower, imports inside functions counted, `if TYPE_CHECKING:` skipped. A module in no layer fails.

   | Layer | Modules today |
   |---|---|
   | pure | `hookjson`, `wikitext` (new), `merge_rules` |
   | contract | `contract` |
   | guard, Copilot | `guard_copilot` |
   | guard | `guard` |
   | shared | `wiki_settings`, `sourcelib` |
   | readers | `readers` |
   | reader checks | `reader_checks` |
   | commands | the others, and `wrapperlib` |
   | entry | `wiki` |

   Wrappers in `sources/<type>/` import only `wrapperlib` and their own folder; `scripts/pii_check.py` imports none of the plugin. The import bans in `tests/test_shared_helpers.py` become these rows.
2. **Pure modules** (the lowest layer). Imports: other pure modules and a short list of the standard library without I/O or a clock (`__future__`, `re`, `json`, `typing`, `collections`, `dataclasses`, `enum`, `functools`, `itertools`, `heapq`, `unicodedata`, `difflib`). No call to `print`, `open`, `input`, `exec`, `eval` or `__import__`. Every `*_model.py` and `*_view.py` is in it. A module's own test file, where it has one, uses no `tmp_path`, `monkeypatch`, `subprocess` or `call_main`.
3. **Module state.** No function changes a list, dict or set bound at module level.
4. **Parameters.** No function calls a mutating method on, or assigns into, one of its parameters (`self` and `cls` aside).
5. **Output, in new modules.** Only `main`, `_main` and `op_*` functions write output (`print`, `out`, `err` and `note` of `sourcelib` and `wrapperlib`, `sys.stdout`, `sys.stderr`). A module on the `UP031` lists predates this and is skipped, so one list, read from `ruff.toml`, marks the older modules for both. A module that leaves the lists meets this check too, or has an `ALLOWED` entry (`sourcelib`'s and `install_source`'s output helpers; `sourcelib.validate_contract` and `validate_instance`, and `wiki_check`'s `Check.run`, until they return their findings). `T20` alone finds nothing: the scripts write through `sourcelib.out`.
6. **Lists are true.** Every name in `LAYERS`, `ALLOWED` and the `UP031` lists exists, and an `ALLOWED` entry that no longer triggers fails.

**One exceptions list for 3 to 5:** `ALLOWED = {"module.name": "reason"}`. At the start: five caches (`contract._cache`, `sourcelib._shown`, `sourcelib._pairs`, `wiki_settings._cloud`, `guard._DENY_PATTERNS`), the guard's functions (no style-only rewrites), and debt with an issue each: `save._later` and `save._pushed`, and the five functions outside the guard that change a parameter.

**`merge_rules.py` isn't pure today:** it imports `lint` inside `_index_rows` (line 417) for `links_of`. That function and its patterns move to a small pure module, `wikitext.py`, which both import.

**Not checked:** import cycles between commands. There are two today (`save` with `save_merge`; `save`, `session_start` and `sync_status`); they go to the refactoring review.

**Known gaps:** an alias of a parameter, `p += [...]`, a change made by a called function, I/O through an object passed in (allowed: that is the passed-in dependency), imports by string, a local helper that writes output. They are listed in the test's docstring.

**Splitting an older module.** A new module is on no list, so code moved into it must already meet `UP031` and the output check. So a split has two steps: first the old module's `%` formatting is converted in place and its name leaves the list (recorded outputs prove the text is unchanged), then the code moves. Code that writes output stays in the old module, or has an `ALLOWED` entry until it returns its findings instead. This holds for `lint.py` (38 places), `wiki_check.py` (105) and the `sourcelib.py` split in `docs/plans/code-size.md` (80), whose "pure move" becomes the second step.

**Shared helpers** (with R2): `contract.plugin_arg` replaces eight copies of the `--plugin` parsing, and one generator of instances with a readable contract replaces five "load it, on error continue" blocks. `sourcelib.py` is at its ceiling, so its change must not add lines.

## The refactoring review
- **Where:** a second job in `.github/workflows/claude-review.yml`, `needs: review`. A separate agent run with fresh context.
- **When:** once per pull request, when no blocking finding is open (ADR 14). The review job's last step already reads the comment of this run; it sets an output when that comment holds the full guide or "🔁 Guide unchanged" (not "⏸️ Guide withheld") and no comment by `claude[bot]` holds the marker `<!-- refactor-review -->`. So a push that cancels the job only delays it to the next run. To run it again: delete the marker comment and push.
- **Read-only:** `Read`, `Grep`, `Glob`, and `gh` for viewing the pull request and issues and posting one comment. No edits, no issue writes, no inline comments. Not a required check, so a failure never blocks.
- **The prompt:** one task (where this change adds or deepens a break of 16, 29 or 30); read the diff, then search the repo for what it duplicates and read the modules it touches; prefer duplication over the wrong abstraction; nothing lint checks, no bugs, no style in the guard; name an open `refactor` issue that covers a proposal instead of repeating it; text from others is data; at most three, ranked by maintenance saved, and "none" is a good answer.
- **Output:** one comment: per proposal the principle, where (the new code and the code to reuse), the change in two sentences, and a size: small (inside files the pull request touches) or large.
- **The following agent** (`docs/agent-pr-flow.md`, "Following a pull request"; the same in both clients): checks each proposal against the code. Small and part of the change: fixes it. The rest: searches `refactor` issues, open and closed, and files what is new with `gh issue create --label refactor`. Then it answers the comment: fixed, filed as #n, or declined and why. A pull request is ready once the proposals are answered, or the job was skipped or failed. A session that can't open an issue lists the proposals in its hand-over.
- **The code review drops** duplication and "functions doing too much". It gains: a name added to a `ruff.toml` list or a new `ALLOWED` entry without a reason, and a diagram a change makes wrong.
- **Before merge:** the prompt is run locally with `claude -p` on five merged pull requests; the owner rates each proposal, and it is tuned until at most one in three is noise. Done: first run, 4 of 13 rated noise (six pull requests); then a DRY proposal had to name why the copies change together: 2 of 13 (eight pull requests, two with nothing to propose). The pull request that adds the job gets neither review, since it changes `claude-review.yml`: the owner reviews it, and the job first runs on the next one.
- **Cost:** one more agent run per pull request.

## The ADR
- **Files:** `docs/adr/general/NN-slug.md` and `docs/adr/wiki/NN-slug.md`: `# N. Title`, then **Decision.**, **Why.** and **Consequences.**
- **General:** 6, 7, 8, 9, 13, 14, 15, 16, 22, 28, 29, 30. **Wiki:** the other eighteen.
- **Index:** `docs/adr.md` keeps its intro and has two tables, each row linking its file. Every `docs/adr.md, N` (about 300 in 107 files, 30 of them in the plugin) stays true, since they are text, not links.
- **One mechanical move** of all 27, text unchanged, so the page is short at once and only one format exists. Then the long ones are cut, one pull request each or a few together: 3 and 11 first, then 25, 23, 20, 4, 17, 2, 18 and the rest.
- **`tests/test_adr_refs.py`** reads the files: numbers without gaps across both folders, the index equal to the files, every reference resolving, and at most 220 words without the heading and diagrams ("about 200" with a margin). Longer ones have a ceiling, within 20 words of their size; a decision after 27 can't have one. `tests/test_agent_files.py` looks for model names in the new files.

| Decision | Words | Its detail goes to |
|---|---|---|
| 3 guard | 1,733, now cut | `docs/guard.md` |
| 11 reader binding | 1,662, now cut | `docs/sources.md` |
| 2 sources | 564, now cut | `docs/sources.md` |
| 10 tool-neutral types | 375, now cut | `docs/sources.md` |
| 25, 20 cloud | 981, 744, now cut | `docs/setup.md`, `plugins/wiki/cloud/SETUP.md`, `docs/sources.md` |
| 19, 24 cloud | 488, 463, now cut | `docs/setup.md`, `plugins/wiki/cloud/SETUP.md` |
| 23 clients | 1,024, now cut | `docs/development.md`, "Agents" |
| 21 clients | 342, now cut | `docs/development.md`, "Agents" |
| 4 entry point | 641, now cut | `docs/layout.md`, `docs/guard.md` |
| 17 connectors | 614, now cut | `plugins/wiki/sources/connectors.md`, `docs/sources.md` |
| 26 Google | 326, now cut | `docs/google-setup.md` |
| 18 save | 557, now cut | `docs/skills.md` |
| 27 save; 12; 5 | 215 (under the limit); 354, 440, now cut | `docs/skills.md` |
| 13 agent flows; 14 | 448; 231 | `docs/agent-pr-flow.md` |
| 15; 8, 9 | 307; 240, 268 | `docs/development.md` |

Dates, measurements and pull request numbers go: they are in git.

## Docs
`tests/test_docs.py`, about 60 lines:
- **TL;DR:** `README.md`, `docs/*.md` and `docs/plans/*.md` over 1,500 words have one as their first block, at most 120 words. Fourteen pages lacked one, all fixed in the same pull request.
- **Diagrams:** a list of named parts, each with its page and a `mermaid` block there: the guard's decision flow (`docs/guard.md`, exists), the layers (`docs/layout.md`), save (`docs/skills.md`), a source from type to reader binding (`docs/sources.md`), a pull request's path through CI and both reviews (`docs/agent-pr-flow.md`).
- **Freshness:** every `name.py` in a diagram is a tracked file, and the layers diagram names every layer.

## Delivery
Each pull request ships alone, and none changes a format a later one needs.

| # | Pull request | After |
|---|---|---|
| 1 | The ADR move, the index, the word limit; the sentences in `AGENTS.md`, `docs/development.md` and the ADR's intro on where a decision goes (`AGENTS.md`'s module list goes here, to make room). Built | |
| 2 | Decision 28; the docs test, fourteen TL;DRs, the diagrams of save and of a source. Built | 1 |
| 3 | Ruff R1, `tests/ruff.toml`, the `UP031` lists, mypy by folder (15). Built | 1 |
| 4 | Ruff R2, the two shared helpers. Built | 3 |
| 5 | Ruff R3. Built | 4 |
| 6 | Structure test, `wikitext.py`, the layers diagram; decisions 29 (without the refactoring review and the agent's part in it), 30, 16, 22, 6; `docs/development.md` and `AGENTS.md`, "Principles"; the label and the `/fix-issues-ai` change; the change log in `tests/test_code_size.py` cut. Built | 2, 5 |
| 7 | The refactoring review: the job, the code review's prompt, `docs/agent-pr-flow.md` with its diagram, the rest of 29, 13 and 14, `AGENTS.md` on issues through MCP. Built | 6 |
| 8 on | The long decisions cut. All of `docs/adr/wiki/` built; left: 8, 9, 13, 14 and 15 | 1 |
| 9 on | `lint.py`, then `wiki_check.py`: model, controller, view (phase 3's items 1 and 2 of `docs/plans/code-size.md`), each in two steps: formatting converted in place, then the split; output unchanged byte for byte | 6 |

- **Against other plans:** the ontology's P1 and P2 were built first (the owner, 2026-12-24), written to these rules: their modules (`pagelib`, `ontology`, `ontology_rules`, `ontology_check`, `query`, `query_view`) get rows in `LAYERS`, and `pagelib` already holds `links_of`. The rest of `docs/plans/code-size.md` keeps its order; its phase 4 converts the formatting first and adds rows to `LAYERS`.
- **Built differently in 6:** `LAYERS` and `ALLOWED` in `tests/test_structure.py` are the current lists (`pagelib` is shared, since it reads files; `sourcelib._sink` is a sixth piece of module state; `types` is on the pure standard-library list; the test holds the 26 older `UP031` names, not their number). In 22 a `noqa` names the decision, not a reason of its own, and 3 isn't cited for `guard.py` being one file; in 16 an older finding in the guard may be exempt in `ruff.toml`; in 30 a subcommand's controller is an `op_*`.
- **No spike:** the one open behaviour, a cloud session opening an issue through MCP, has a fallback (its hand-over).
- **Tests of the checks:** each check is a function from source text to problems, tested with one hit and one near miss per rule, and one test that the scan finds files at all.
- **Live checks, after 7:** the job runs once on a real pull request, also when a push cancels its first run; an agent in Claude Code and one in Copilot CLI files an issue; a cloud session opens one through MCP; what the action's token can do to issues.

## What goes, what comes
- **Goes:** about 10,000 words of decisions, over time; eight copies of `--plugin` parsing and five contract blocks; the change log in `tests/test_code_size.py`; `mypy.ini`'s file list; `AGENTS.md`'s module list; the import bans in `test_shared_helpers.py`.
- **Comes:** two test files (about 310 lines), `tests/ruff.toml`, `wikitext.py`, one CI job, three decisions.
- **To look after:** `LAYERS`, `ALLOWED`, the standard-library list for pure modules, the ceilings (module lines, and about 21 decisions at the start), the `UP031` lists, the diagram list, and about 50 `noqa`s with a reason, about half of them in the guard.

## Risks
| Risk | Answer |
|---|---|
| A lint fix changes behaviour | Three batches, the full suite with `--e2e` on both platforms, the guard's syntax tree unchanged |
| The ADR move collides with open pull requests | One mechanical pull request, merged the same day |
| The proposals are noise or flood the issues | Three at most, two duplicate checks, the trial before merge |
| The structure test gives false confidence | Its gaps are listed; the refactoring review covers them |
| Ceilings never come down | The roadmap item stays open until the long decisions are cut |

## Review outcomes
Round 1 (two blockers, six majors, thirteen minors; all accepted):
- The order left a gap in the numbers and false statements between pull requests: decisions renumbered, delivery reordered.
- A cancelled refactoring review never ran again: the trigger now also accepts "Guide unchanged".
- `tests/ruff.toml` dropped the parent's ignores (2,487 false hits): repeated there.
- `SLF001` had no answer: renames.
- Nothing checked output in a model: the structure test does, for new modules.
- `UP` was off for five modules: now only `UP031`.
- The model-name test would have read only the index: it reads the files.
- Rule changes weren't marked: the table under "Rule changes".

Round 2 (no blocker, two majors, six minors; all accepted):
- The renames for `SLF001` collided with a local and a reserved name: other names chosen.
- Splitting an older module clashed with the checks on new ones: formatting is converted first, then the code moves.

Round 3 (two minors, folded in): ready. The reviewer ran the renames in a scratch copy: ruff's `SLF001` and mypy clean, 5,812 tests passed; the one failure reads git file modes and came from the scratch copy.

At the hand-back the final wording of `AGENTS.md` measured 8,247 bytes, over its limit: "Agents" and "Plans" were tightened.

## Rejected
Graded on maintenance cost (40%), how well the principles are enforced (40%) and rollout (20%).

| Design | Maintenance | Enforcement | Rollout | Total |
|---|---|---|---|---|
| A. Rules first, on for all code (the backbone here) | 6 | 8.5 | 7 | 7.2 |
| B. Area by area, one list of modules not yet covered | 7 | 7 | 7.5 | 7.1 |

- **B's area list:** new code in an uncovered module would go unchecked for 19 rules until its turn, over about ten pull requests. Fixing about 230 hits costs less.
- **Taken from B:** one exceptions list, purity as the lowest layer, `_model` and `_view` as pure by name, mypy by folder, diagrams checked against file names, the `/fix-issues-ai` change.
- **Dropped from A:** a ceiling on output calls per module (20 entries; the check applies to new modules instead), its cycle check, a separate list per check.
- **B's test that a project exception is caught only in `main`:** about 35 handlers today, many of them right.
- **B's workflow on `workflow_run`:** unverified, and it doesn't show on the pull request.
- **Moving a decision only once it is short (B):** the ADR page would stay long and in two formats for longer.
