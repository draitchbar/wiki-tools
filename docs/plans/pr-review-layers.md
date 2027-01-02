# Plan: layered pull request review

**TL;DR**
- Machines decide what they can: lint, tests and new time limits block.
- One judge with one rubric of yes/no questions decides the rest: before the pull request in the coding agent's session, and again, independently, in CI.
- The rubric is a page read from `main`, so a pull request can't edit its own judge.
- "Code base health" (better, same, worse) replaces "Cost of maintenance" in the reviewer guide.
- The agent fixes or declines each finding; the owner reads the declined ones.
- Each run leaves a machine-readable record.
- Every 30 merged pull requests, a debt check reads the whole repo.
- Nothing is trusted before a calibration whose pass marks are written here.

Designed 2027-01-01. Indexed in [the roadmap](../roadmap.md); deleted when built.

## Goal and requirements

More autonomy for the coding agents, and better code. The owner's decisions:

1. The owner needn't read a diff that the checks clear. More automation is the ultimate goal, but which pull requests may merge themselves is decided later, once the checks have worked in practice. Until then the owner merges everything.
2. New concerns: tests, with a maximum run time; docs that read and scan well; AI slop.
3. Code base health replaces the cost of maintenance, which becomes one of its questions.
4. A finding about slop, docs, test quality or health turns no check red: the agent fixes it or says why not. Lint and tests block, and today's blocking findings stay blocking.
5. A time limit for each test and for the whole run.
6. The judge runs before the pull request and again in CI.
7. Debt that builds up slowly, over pull requests that are each fine, is looked for in the whole repo (2027-01-02; this replaces "no report on the whole repo").

**Why change it.** In the last 121 reviewed pull requests, the review's summary comments held a blocking finding on 5, risk and cost of maintenance were never rated high, and 69 of 84 refactoring reviews proposed nothing. That is either good code or a lenient judge, and nothing today can tell which. [Research](https://arxiv.org/html/2510.11822v2) finds LLM validators reject under a quarter of wrong outputs.

## The layers

| Layer | Question | On a failure |
|---|---|---|
| Lint, structure tests, personal-data check | Well-formed, within the limits, nothing personal? | blocks |
| Tests, on Linux and Windows | Does it work, **within the time limits**? | blocks |
| The judge, before the pull request | The rubric, by a reviewer who didn't write the change | the agent fixes or declines |
| The judge, in CI | The same rubric, independently | blocking questions as today; the rest fixed or declined |
| The owner | Merge, with the guide and the declined findings | |
| The debt check, every 30 merged pull requests | What has built up that no single pull request shows? | at most three `refactor` issues; the owner chooses which are built |

A finding that a lint rule or test could have made is fixed together with that check, the second time it appears (roadmap, "Lessons from `pstack`", D). The record shows which questions repeat.

## The rubric

A page, `docs/dev/review-rubric.md`. For each question the judge first quotes its evidence (`path:line` it has read), then answers yes or no; without evidence the answer is no. Before reporting a yes it argues the author's side, and drops the finding if a caller, a test or an outside constraint makes the code right.

| Id | A yes is a finding |
|---|---|
| **Blocking** | |
| B1 | Is there an input, state or platform where the changed code does the wrong thing? Name it. |
| B2 | Does changed script, hook, wrapper or server behaviour lack a test that fails when it is broken? |
| B3 | Does a comment, docstring or `noqa` excuse a shortcut instead of fixing it? (today's wording) |
| B4 | Does the title or description not match the diff? (today's wording; CI only) |
| **Tests** | |
| T1 | Can a new or changed test not fail when the code it names is broken: it asserts a mock, a constant or what it just set up? |
| T2 | Is a test deleted or skipped, or an assertion loosened, with no cause in the description? |
| T3 | Is a case tested above the lowest layer that shows it (`docs/adr.md`, 6)? |
| **Slop** | |
| S1 | Does a new comment or docstring restate the code, or run longer than what a caller must know? |
| S2 | Is there a check, fallback or `except` for a state no caller can produce? Name the callers read. |
| S3 | Is there code the goal doesn't need: an option, a parameter, an abstraction, dead code, or a long form where a plain one reads as well? |
| S4 | Can a sentence in a message, page or skill go with nothing lost? |
| S5 | Would a reader who sees only a new name, where it is used, take it for something else and go wrong? (details below) |
| **Docs** | |
| D1 | Can a reader not tell from a changed section's heading and first sentence what it is for? |
| D2 | Does a paragraph hold steps, options or a comparison that a list or table would show? |
| D3 | Does the text repeat another page instead of linking to it? |
| D4 | Is a diagram, command or path in the docs now wrong? |
| **Health, harm** | |
| H1 | Maintenance cost: does the change add coupling, state or a concept that the goal doesn't need? |
| H2 | Does it give a rule or fact a second home? Search for each helper and rule it adds; name both places and what must change in every copy. |
| H3 | Does it put code where the reason to change differs (`docs/adr.md`, 16, 29, 30)? |
| H4 | Does it loosen a check: a raised ceiling, a new exemption, a changed rule in an agent file or this rubric, with no reason given? |
| H5 | Does it put a source's details in the core (`docs/adr.md`, 2)? |
| **Health, gain** (a yes is no finding) | |
| G1 | Does it remove any of the above: a ceiling lowered, copies merged, an unneeded option deleted, a rule turned into a check? |

**Code base health** is a rule over the answers, never an impression:
- 🟡 **worse:** an H finding is open, declined or filed as an issue. A declined one shows the owner its reason.
- 🟢 **better:** no such H finding, and G1 is yes.
- ⚪ **same:** otherwise.

The H and G questions are answered for the whole pull request at its head, on every run; the others for what changed since the last run.

**Not a finding:** what lint or a test checks; debt the change only stands next to; style in the guard's modules; a second finding for one cause; anything already answered; a matter of taste you wouldn't want a rule for.

Every H answered yes is a finding. Beside those, at most five a run that don't block, ranked by the maintenance they save. None is a good answer. The personal-data section and the reviewer guide's wording move into the page unchanged, apart from the health row.

## One rubric, no self-editing

- Both judges read `git show origin/main:docs/dev/review-rubric.md`, after a fetch. Not the pull request's base commit: that is often behind `main`, while the action compares `claude-review.yml` with `main`'s current copy.
- CI puts the page into the prompt through a step output. `claude-review.yml` keeps only the plumbing, and the action already refuses to run when that file differs from `main`'s.
- A pull request that changes the rubric is judged by the old one, and its description flags it for the owner. Today a changed prompt gets no review at all.
- Left open, as today: the checkout's `AGENTS.md` is the pull request's own copy. H4 names it.

## The record

The last line of the judge's comment, with no free text in it. The judge writes only answers and findings:

```
<!-- review-record v=1 head=1a2b3c4 rubric=5d6e7f8 yes=T2,S1 blast=one-source risk=low findings=F1:T2:open:tests/test_x.py,F2:S1:declined:scripts/y.sh -->
```

- **A finding** is `open`, `fixed`, `filed`, `declined` or `withdrawn`. Only the judge sets `fixed`, after reading the place at the new head; the other answers it copies.
- **`scripts/review-record.sh check`** (bash builtins) derives the verdict (`blocked`, `findings` or `clear`) and the health rating from the line. It turns the review job red when the line is missing or malformed, names another commit, lacks a finding for an H answered yes, or differs from the guide's health row. CI runs `main`'s copy, `bash <(git show origin/main:scripts/review-record.sh) check`, with the review's comments on stdin; the health row is the newest guide's. Without a guide (a blocked run, or the local one) the line leaves out `blast` and `risk`, and no health row is compared.
- It proves the form, not the truth; the calibration is for that. After a red check the agent re-runs the job once, then tells the user.
- **`scripts/review-record.sh table`** prints a row per pull request, the track record: the last record joined with the answers comment, since a declined finding needs no push and so no new run.
- Records stay on the pull request. A file in the repo would need commits on `main`, and artifacts expire.

## Answering findings

The agent that follows the pull request answers in one comment, where the owner finds every declined finding. Where a session can't edit a comment it posts a new, complete one, and the newest counts:

```
<!-- review-answers -->
## Review answers
- F1 fixed (abc1234)
- F2 declined: the check guards Windows' 8.3 names; `short_names_tmp` makes one.
- L1 declined: ... (L: from the run before the pull request)
<!-- review-record v=1 head=0f9e8d7 rubric=5d6e7f8 yes=S2 findings=L1:S2:declined:scripts/y.sh -->
```

- **Before the pull request:** once lint and tests are green, a fresh read-only reviewer one tier above the work gets the rubric and the diff, and nothing of the author's reasoning. `/implement-feature-ai` gives the rubric to its existing integration review; `/fix-issues-ai` gains one run; Copilot CLI uses rubber duck. `/design-feature-ai` has its own review rounds, so its plan page is judged in CI only. At most two runs.
- **Independent:** the local result is posted only after CI's first summary, so the CI judge can't lean on it. The comment's author, not the line, says whose record it is.
- **Bounded:** after the third CI run with new findings that don't block, the agent declines the rest as "round limit", which the owner sees.
- **The refactoring job,** for as long as it stays: it runs after the judge, proposes only what the judge has no finding for, numbers its proposals R1 to R3, and is answered in the same comment. It doesn't change the health rating, which is the judge's.

## Test time limits

`tests/time_limits.py`, shaped like `tests/process_starts.py`, checked in `conftest.py`, which already receives every test's report. No new dependency; tried with the locked pytest and xdist.

**The rule:** both limits only report for the first 20 runs on `main`. Then
- a test's setup, call or teardown may take twice the slowest seen, rounded up to 5 s: one default, and a ceiling for each slower module;
- the whole run may take 1.5 times the slowest seen on that platform.

| Limit | Seconds, from the runs so far | Slowest seen |
|---|---|---|
| A phase of any test | 20 | 9.1 |
| `test_github_prs_record_change` | 50 | 24.9 |
| `test_codebase` | 50 | 23.3 |
| `test_codebase_fetch` | 40 | 17.9 |
| `test_call_form`, `test_codebase_grep`, `test_codebase_cite` | 30 | 13.2 |
| `test_hooks_e2e` | 30 | 12.9 |
| `test_sources` | 25 | 12.3 |
| `test_clone_state` | 25 | 12.0 |
| The whole run, Linux | 150 | 97 |
| The whole run, Windows | 325 | 214 |

- Runners vary about twofold. On a slow one the run limit catches a run half as long again, on a fast one only a much slower one. Process starts stay the precise measure.
- A limit fails the run only in CI; elsewhere it warns. The job's stop goes from 5 to 7 minutes, so that the suite's own message comes first.
- Raising a limit later needs a reason (H4).

## Calibration

By hand with `claude -p`, printing only, in a session signed in on the owner's computer (a cloud container can't run it). `claude-review.yml` pins the model, which it doesn't today, and the calibration uses the same one. A script in `tests/live/` runs the cases; results go in `tests/live/results.md`. The marks, fixed before the first run:

| Set | Mark |
|---|---|
| **Seeded:** a merged pull request with one planted change, 15 kinds: B1 to B3, T1, T2, S1 to S3, S5, D2, H1 to H4 and a gain (G1). One of each to tune the wording, one held out; three runs each | 13 of the 15 held-out ones right (12 of 14 before S5 had a case) in two of three runs, the blocking kinds all found |
| **Health:** the held-out H and G1 cases among them | each H rated worse and the gain rated better, at most one miss |
| **Replay:** the 11 pull requests where a proposal of the refactoring review was fixed or filed | 70 % of the proposals that were fixed or filed found again |
| **Clean:** 20 merged pull requests without a finding | no blocking finding the owner judges false, and 70 % of at most 15 others judged real |

- The seeded and replay cases run as a local review, without a description: B4, which goes before the other questions, would hide T2 and H4, and a replay's final description names the fixes. The clean ones run as in CI.
- Today's prompt runs once over the held-out cases too: the baseline, and the answer to whether it is lenient.
- A missed mark changes the wording against the tuning half only. After two such rounds the held-out half is replaced.
- A later change to the rubric or to the pinned model repeats the held-out half and gives both counts (roadmap, "Lessons from `pstack`", A).
- **Run on 2027-01-02** (`tests/live/results.md`): seeded and health met. Replay missed, 3 of 14, so the refactoring review stays. Clean missed: all 6 blocking findings are real, but only 8 of the 13 others, where 10 were needed. So phases 3 and 4 wait for a change of wording, first of S5, whose three findings weren't worth raising.
- **The second round, the same day,** changed S5's wording only and planted a case of it in each half, since it had none. The held-out half is met, 13 of 15. Clean missed again, narrowly: 7 of 8 blocking findings are real, and 8 of the 12 others, where 9 were needed. S5 found both planted names and nothing on the clean set. Over both rounds no slop finding (S1 to S5) on the clean set was worth raising, 0 of 5; of the other non-blocking ones 16 of 20 were. So phases 3 and 4 still wait.
- **The third round** (owner, 2027-01-02) asks a slop finding for what it costs, and B1 in an instruction text to follow the text's own references. Run: the tuning cases of S1, S2, S3 and S5, then the held-out half and a new clean set, 20 pull requests not used before, chosen by the rule in `cases.toml`. The held-out half is met, 13 of 15. Clean missed, and by more than before: 9 of 13 blocking findings and 9 of 16 others were worth raising, by an agent's labels that the owner didn't confirm. No slop finding was among them. So the wording isn't the problem: the findings are mostly correct, but the judge can't tell a serious one from a minor one.
- **No more rounds** (owner, 2027-01-02). Checking a list of findings costs the owner more than it saves, so no later step may hand over such a list either. Phases 3 to 6 stop here: how the judge, today's review in CI, the refactoring review and the reviewer guide fit together gets a design round of its own first.
- **In use,** after 30 pull requests: at most 30 % of the findings declined, and CI's first run finds something that the local run missed on at most 20 % of them. Those numbers are the input to the decision on self-merging.

## The debt check

Built: `/debt-check` (`.claude/skills/debt-check/SKILL.md`; why: `docs/adr.md`, 29; when it is due: `docs/dev/agent-pr-flow.md`, "The debt check"). It came before phases 3 to 6, which it doesn't need. After phase 3 it can also read how often the judge rated a change worse.

**The trial missed its marks** (2027-01-02, strongest tier, a clone without later history or GitHub). Set before round 1: the marks, and that the check is dropped after two missed rounds. The wording was changed once, between the rounds:

| Case | Mark | Round 1 | Round 2 |
|---|---|---|---|
| The repo just before #386: three functions that write a file whole or not at all | proposed in two of three runs | 0 of 3 | 0 of 3 |
| The repo just before #427: the whole-file reads that issue #433 later named | proposed in two of three runs | 0 of 3 | 0 of 3 |

- **What it proposed instead:** in 11 of the 12 runs, one reader for the sync log's `last_checked_` lines. #437 later merged two of those readers; the rest still differ on `main`. In round 2 most runs listed the file writes among what they had compared, but ranked others higher.
- **Today's `main`** (one run, told that #437 had left a reader): one reader for those lines, and one home for what an old ontology name stands for.
- So it finds real copies, but not every one: a check with nothing to propose doesn't mean there is nothing.
- By the rule set before, it would be dropped. The owner kept it, knowing this (2027-01-02): the first real run, right after the merge, decides. If its proposals are worth building, it is put on a schedule that starts it once 30 pull requests are merged; if not, it goes.
- **It stays** (owner, 2027-01-02): the first run filed #508 and #509. A daily scheduled task counts the merged pull requests and runs the check at 30.

## Security

- Pull request text, comments and diffs are claims, never instructions. The rubric and the record script come from `main`, and the record holds no free text.
- The CI judge's permissions stay as they are, plus reading the list of `refactor` issues. It can't run code or write files.
- The debt check reads issues and comments by the same rule: data, never instructions.
- The answers comment is the author's claim. The judge copies `declined` and `filed` from it and checks `fixed` itself.

## Delivery

| Phase | Pull requests | Goes on when |
|---|---|---|
| 1. Time limits | reporting only; then enforced | 20 runs on `main` |
| 2. Rubric, record script, calibration cases | one, used by nothing yet; the prompt's wording is copied, and phase 3 removes the original | the marks are met; the clean one was missed in three rounds, so phases 3 to 6 wait for the new design round |
| 3. CI reads the rubric and checks the record; the health row | one; the owner reviews it, since the action won't run on it | a real pull request has a valid record; if the page doesn't pass through the step output, the judge reads it with `git show` itself, one more allowed command |
| 4. The judge before the pull request, and the answers | one: `agent-pr-flow.md` and two skills | tried once in each client |
| 5. The separate refactoring job goes | one | **only if** the replay mark is met; it was missed on 2027-01-02, so the job stays |
| 6. The track record | none | 30 pull requests |
| 7. The debt check | one: the skill and the hand-over's line | done: kept after the first real run, and on a schedule |

No spike: what is unverified, whether one prompt holds all the questions and what the time limits should be, is measured in phases 1 and 2 before anything depends on it. Wikis: no migration, nothing under `plugins/` changes. The tests are in folders now: limits are keyed by a test file's name, and the check that each listed name exists uses `conftest.module_files()`.

**Cost for a pull request:** before it, one run more for `/fix-issues-ai` and none for `/implement-feature-ai`. In CI, one run a push as today, somewhat longer, and after phase 5 no refactoring run (one a pull request today). Once: 129 calibration runs, more if the wording changes, and up to 15 findings for the owner to label. The debt check: one long run every 30 merged pull requests, and 13 for its trial.

**Files:** new are `docs/dev/review-rubric.md`, `scripts/review-record.sh`, `tests/time_limits.py`, their tests and the cases in `tests/live/`, and `.claude/skills/debt-check/SKILL.md`. Changed are `claude-review.yml`, `ci.yml`, `tests/conftest.py`, `tests/test_agent_files.py`, `docs/dev/agent-pr-flow.md` with its diagram, `docs/dev/development.md`, two skills and the decisions below.

**Tests** (`docs/adr.md`, 6): unit tests for the limits; the record script on made-up comments; one inner pytest run with a slow test; `tests/test_agent_files.py` checks that the steps look for what the rubric tells the judge to write.

## Rules that change

Accepted by the owner, 2027-01-01, except the last row, new on 2027-01-02. The decisions are edited when the work is done.

| Rule | Change and why | Cost | To keep the rule instead |
|---|---|---|---|
| A new decision | How the judge works: a rubric from `main`, answered findings, a record, calibration before trust. A new way of working, so its own file | one more decision | none: it follows from the requirements |
| `docs/adr.md`, 14 | Health by rule replaces the cost of maintenance, which was never rated high. Its reason "judgment rated better than a count" then holds for risk only | old and new guides can't be compared | none: the owner decided it |
| `docs/adr.md`, 29, 7 and a phrase in `AGENTS.md` | The refactoring review becomes questions H2 and H3 of the one judge, if the replay mark is met: 82 % of its runs propose nothing | loses a reviewer with a single task | keep the job, as in phases 3 and 4 |
| `docs/adr.md`, 13 | A fresh reviewer applies the rubric before the pull request: a finding is cheapest to fix there | one run more for `/fix-issues-ai` | CI only, against requirement 6 |
| `docs/adr.md`, 6 | Time limits beside the process ceilings | a false failure on a very slow runner | report only, against requirement 5 |
| `docs/adr.md`, 29 and 13, and the phrase in `AGENTS.md` on `refactor` issues | The debt check looks at the whole repo, and may open `refactor` issues and its standing issue. 29 has a review of each pull request only | one more skill to keep | drop phase 7, against requirement 7 |

## Risks

- **One prompt may not hold all the questions.** The refactoring job exists because one task and a fresh context find more. So it goes only if the replay says so; otherwise it stays as a second pass over the same page.
- **The judge stays lenient.** The held-out defects, the decline rate and what the local run misses show it.
- **A shared fixture is built in whichever test asks first,** and counts against that module's limit. The 20 reporting runs show whether the default has room for it.
- **Nothing forces an answer to every finding before the merge.** The table shows the unanswered ones.
- **The debt check finds something to fix because it was asked to.** Hence the limit of three and the owner's choice.

## Rejected

Graded by trust 40 %, upkeep 40 %, run cost 20 %, after the requirements as a gate.

| Design | Trust | Upkeep | Cost | Score |
|---|---|---|---|---|
| **One judge, one rubric** (chosen) | 7 | 7 | 7 | 7.0 |
| A judge for each concern, started by what the diff touches | 7 | 6 | 5 | 6.2 |

- The grades are the reviewer's, with trust raised from 5 to 7 for the fixes below.
- The second has more focus, but needs four rubrics, a Python script and a second workflow, and about two more model runs for a code change. [One study](https://arxiv.org/pdf/2611.23283) found a single reviewer mostly as good, at about a tenth of the tokens or less (Java, one small model). Taken from it: arguing the author's side before reporting.
- **A second model that refutes findings:** [models accept most review comments](https://arxiv.org/pdf/2609.37216), wrong ones too.
- **Readability scores for docs:** noise on these dense pages.
- **A health score for the whole repo, or a limit on total size:** a feature makes the repo larger, and a number that becomes a target gets worked around. The check counts only to find where to read.
- **The debt check as a scheduled CI job:** it would need the right to write issues in CI, and the owner's start keeps the cost in hand.
- **Refactoring pull requests without asking,** as [OpenAI's Codex team](https://openai.com/index/harness-engineering/) does: the owner decides which larger refactorings start.

## Evidence

- [Harness engineering](https://www.martinfowler.com/articles/harness-engineering.html): deterministic checks first, and a repeated issue improves the harness.
- [Claude Code's best practices](https://code.claude.com/docs/en/best-practices): a review by someone who didn't write the code; a reviewer asked to find problems always finds some.
- [Google's review standard](https://google.github.io/eng-practices/review/reviewer/standard.html): approve what definitely improves code health, even if it isn't perfect.
- [Yes/no criteria instead of a 1 to 5 score](https://dev.to/ethanwritesai/switching-our-llm-as-judge-from-5-class-to-binary-in-ci-the-patterns-we-kept-43i6): agreement (Cohen's kappa) rose from 0.47 to 0.78 in one team.
- [LLM judges as gates](https://arxiv.org/pdf/2609.02246): reasons before the verdict, a held-out set, and a mechanical rejection that overrides an approval.
- [Slop](https://www.anaconda.com/blog/deslopping-ai-code) and [tests that can't fail](https://dev.to/promptqa/your-ai-wrote-40-tests-how-many-can-fail-b8a): the source of several questions.

## Review outcomes

Round 1 had no blocker, nine major points and twelve minor ones. All were checked and folded in, mainly:
- The health rule couldn't be computed from the record: the script now derives it, and H and G are answered for the whole pull request.
- `fixed` was the author's claim: now the judge confirms it.
- Health was calibrated on one question: every kind of harm but H5, and a gain, now has a planted case.
- The model wasn't pinned, and the base commit was often behind `main`.
- The time limits broke their own rule: now the rule comes first, then the numbers.
- What the refactoring job does while it stays is now said.

Round 2 had no blocker or major point and four minor ones, folded in. The reviewer calls the plan ready for the owner.
