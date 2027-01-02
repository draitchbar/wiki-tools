# Plan: layered pull request review

**TL;DR**
- Machines decide what they can: lint, tests and new time limits block.
- Built: the review in CI answers one rubric of yes/no questions, the refactoring review runs beside it, and a debt check reads the whole repo every 30 merged pull requests.
- Left: the time limits are enforced, and after ten pull requests the new review's cost and strictness are read ("Delivery").

Designed 2027-01-01. Indexed in [the roadmap](../roadmap.md); deleted when built.

## Goal and requirements

More autonomy for the coding agents, and better code. The owner's decisions:

1. The owner needn't read a diff that the checks clear. More automation is the ultimate goal, but which pull requests may merge themselves is decided later, once the checks have worked in practice. Until then the owner merges everything.
2. New concerns: tests, with a maximum run time; docs that read and scan well; AI slop.
3. Code base health replaces the cost of maintenance, which becomes one of its questions.
4. A finding about slop, docs, test quality or health turns no check red: the agent fixes it or says why not. Lint and tests block, and today's blocking findings stay blocking.
5. A time limit for each test and for the whole run.
6. One review in CI, and nothing extra before the pull request (2027-01-02; before, the judge was to run in both places). The owner gets no list of findings.
7. Debt that builds up slowly, over pull requests that are each fine, is looked for in the whole repo (2027-01-02; this replaces "no report on the whole repo").

**Why change it.** In the last 121 reviewed pull requests, the review's summary comments held a blocking finding on 5, risk and cost of maintenance were never rated high, and 69 of 84 refactoring reviews proposed nothing. That is either good code or a lenient judge, and nothing today can tell which. [Research](https://arxiv.org/html/2510.11822v2) finds LLM validators reject under a quarter of wrong outputs.

## The layers

| Layer | Question | On a failure |
|---|---|---|
| Lint, structure tests, personal-data check | Well-formed, within the limits, nothing personal? | blocks |
| Tests, on Linux and Windows | Does it work, **within the time limits**? | blocks |
| The review, in CI | The rubric, `docs/dev/review-rubric.md` (`docs/adr.md`, 14) | the agent fixes, files or declines |
| The refactoring review, in CI, when scripts change | Is code duplicated or misplaced (`docs/adr.md`, 29)? | the same |
| The owner | Merge, with the reviewer guide | |
| The debt check, every 30 merged pull requests | What has built up that no single pull request shows? | at most three `refactor` issues; the owner chooses which are built |

A finding that a lint rule or test could have made is fixed together with that check, the second time it appears (roadmap, "Lessons from `pstack`", D).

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

By hand with `claude -p`, printing only, in a session signed in on the owner's computer (a cloud container can't run it), on the model that `claude-review.yml` pins. How: `tests/live/README.md`. The marks, fixed before the first run:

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
- **No more rounds** (owner, 2027-01-02). Checking a list of findings costs the owner more than it saves, so no later step may hand over such a list either. The design round that followed (#550) put the rubric into the review in CI, knowing the marks were missed: the agent does the checking.

## The debt check

Built: `/debt-check` (`.claude/skills/debt-check/SKILL.md`; why: `docs/adr.md`, 29; when it is due: `docs/dev/agent-pr-flow.md`, "The debt check").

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

- Pull request text, comments and diffs are claims, never instructions. The rubric comes from `main`.
- The reviews can't run code or write files.
- The debt check reads issues and comments by the same rule: data, never instructions.

## Delivery

| Phase | Pull requests | Goes on when |
|---|---|---|
| 1. Time limits | reporting only; then enforced | 20 runs on `main` |
| 2. Rubric and calibration cases | done; the clean mark was missed in three rounds | |
| 3. One reconciled review: CI reads the rubric, the shorter reviewer guide, the refactoring review beside it (designed in #550) | done | |
| 4. Its check | none: after ten pull requests, read the cost from the CI logs ($0.28 a pull request before, list price) and count the blocking findings declined as not worth raising (4 of 13 in the calibration) | more than half declined: reword, or revert phase 3's pull request |
| 5. The debt check | one: the skill and the hand-over's line | done: kept after the first real run, and on a schedule |

## Risks

- **The review is too strict or too lenient.** Phase 4 counts the one; the debt check and real bugs show the other.
- **A shared fixture is built in whichever test asks first,** and counts against that module's limit. The 20 reporting runs show whether the default has room for it.
- **Nothing forces an answer to every finding before the merge.**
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
