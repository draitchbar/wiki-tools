# Plan: one reconciled pull request review

**TL;DR**
- Two reviewers in CI with separate questions: the review asks the rubric's, the refactoring review only about duplicated and misplaced code.
- The refactoring review runs beside the review, once, and only when a script or module changed.
- The reviewer guide gets shorter: what changes, your decision, assessment, tried and not tried, try it.
- Code base health replaces cost of maintenance.
- Nothing extra runs before the pull request, and the owner gets no list of findings.
- One pull request builds it; ten pull requests later, its cost and strictness are checked.

Designed and approved by the owner 2027-01-02, rule changes included. Indexed in [the roadmap](../roadmap.md); deleted when built. Replaces phases 3 to 6 of [the layered review's plan](pr-review-layers.md); its time limits and debt check stand.

## Goal and requirements
1. One set of review questions and one summary, each rule in one place. No two reviews answer the same question.
2. The owner never gets a list of complaints to judge.
3. The summary helps a human decide on a pull request that an agent wrote. Code base health replaces cost of maintenance.
4. As few runs and as little text as meet 1 to 3.
5. Agents still never merge, and no check is weakened.

## What there is today

| Review | For | Runs | Cost for a pull request | Found |
|---|---|---|---|---|
| The review in CI | bugs, tests, slop, description; the summary | every push, 1.5 on average | $0.19 | over the last 120 merged: about 25 remarks, hardly any blocking |
| The refactoring review in CI | duplicated and misplaced code | once | $0.09 | 23 proposals in 20 of 111 pull requests; 17 fixed or filed |
| The rubric | the same as the first, sharper, plus tests, docs and health | not in use; #548 would run it before each pull request | not measured | 13 of 15 planted defects; on 20 merged pull requests the first review had passed, 13 blocking findings in 9 of them, 9 worth raising (round 3, its current wording) |
| The review inside `/implement-feature-ai` | does it do what was asked? | once for each task, once for the whole | not measured | |

- Costs are list prices from the logs of 196 CI runs on 80 pull requests (`claude-sonnet-5-5`). They count against the subscription; they aren't a bill.
- "Worth raising" is an agent's label, not confirmed by the owner.
- The refactoring review made 2 of its proposing runs in the 61 that had no script or module to read, and 18 in the 50 that had.
- The rubric found only 3 of 14 of the refactoring review's accepted proposals. A reviewer with one task finds duplicates better.

## The design

**Two reviewers in CI with separate questions, and one summary. Nothing extra before the pull request.**

1. **The review** asks the rubric's questions, on every push. A workflow step puts `main`'s copy of `docs/dev/review-rubric.md` into the prompt, so a pull request can't change the rules it is judged by. The blocking questions are the same four as today. The model, for both reviews, is pinned to the one the rubric was tested on, `claude-sonnet-5-6`.
2. **The refactoring review** asks only about duplicated and misplaced code, once, when a `.py` or `.sh` file outside `tests/` changed. The review leaves those two questions (H2, H3) to it, and asks about duplicates only in docs, skills and contracts.
3. **They run side by side.** Today the second waits until the first has no blocking finding. That is the more complicated half of the workflow. The price: now and then it reads code that a fix then changes.
4. **The summary is always written.** If the run found something blocking, it starts with one line: "1 blocking finding at this commit; the answer is below." Today it is withheld, and an answer without a push would leave it withheld for good; with the stricter questions that would happen often.
5. **The agent** fixes each finding, files it or declines it with a reason on the pull request, as today. The owner gets no list. If the agent declined a blocking finding, its hand-over says so in one line with the reason, about one pull request in six. A finding about security or a weakened guard still goes to the owner.
6. **Code base health** follows the rubric's rule: worse while a health finding or a refactoring proposal is open or filed, or a health finding was declined. The refactoring comment comes after the first summary, so the rating counts a proposal from the next push on.
7. **The review inside `/implement-feature-ai`** stays: it compares with the request, which CI can't see. With a single task, the task's review is enough and the second one goes.

A pull request someone writes by hand gets the same findings, and its author answers them.

**What goes away**
- #548, the rubric run before each pull request.
- The review questions and the guide's text in `claude-review.yml` (about 150 lines), and the steps that tie the two jobs together.
- From the rubric: the local run, the record line and the answers comment. The record's format and script move to `tests/live/review/`, for the calibration only; the script's `table` command goes.
- The refactoring review on changes without scripts. Of 61 such runs, 2 proposed something, both about repeated prose, which the review now asks about.

## The summary the owner reads

Today's guide averages 290 words and repeats the description that stands right above it. Risk was never rated high in 115 guides, nor was cost of maintenance. What the sources say, and what follows:

| Source | Finding | So |
|---|---|---|
| [239 practitioners on agents' pull requests](https://arxiv.org/pdf/2610.21144) (survey) | passing tests alone convince few; they want evidence for the risky behaviour and what is unresolved | say what was tried and what wasn't |
| [Information needs in review](https://arxiv.org/pdf/2611.40622) (a proposal, not tested) | leave out what the diff already shows; short enough to read beside it | drop the description section |
| [29 developers, 72 reviews](https://arxiv.org/html/2411.11401v3) (experiment) | given an automated review, they stayed on the lines it named, were no faster and found no more serious problems | drop the focus list; name choices, not lines |
| [GitHub on agents' pull requests](https://blog.github.com/ai-and-ml/generative-ai/agent-pull-requests-are-everywhere-heres-how-to-review-them/) (advice) | purpose in one sentence; weakened checks and duplicates are the red flags | both show under "Your decision" or health |

None of them tests a summary like this one. The new sections, at most about 200 words:

| Section | Holds | Was |
|---|---|---|
| **What changes** | one or two plain sentences: before and after | Goal; Description goes |
| **Your decision** | at most three choices a person may want otherwise, each with its alternative: a trade-off, something removed, a loosened check, a step for the owner. Or "Nothing beyond the merge." The description is a lead; the review checks each in the diff | new; Focus goes |
| **Assessment** | blast radius, risk, code base health | the same, cost of maintenance replaced |
| **Tried and not tried** | what the tests exercise (read, not taken from the description), and what neither they nor the description's checks cover | was at the end of Risk |
| **Try it** | at most three steps | Demo |

### Example: #526
Today (334 words):

> **Goal.** A wiki that runs in a cloud session now refuses every tool call when the wiki plugin (and so its guard) didn't get installed. Before, a session that started after a failed setup script ran with no guard.
>
> **Description.** Three bullets: the new hook file and its condition, `wiki-check`'s new model, the setup docs.
>
> **Assessment.** Blast radius 🟡 all wikis. Risk 🟢 low. Cost of maintenance 🟡 medium: "Copies of the hook live in each wiki and must match the template; a hook change means a migration for every cloud wiki."
>
> **Focus.** "Hook shell line → check quoting, `IFS=:` leakage, exit 2 on refusal, exit 0 outside the cloud." Two more.
>
> **Demo.** Two steps.

(Shortened here; the whole is on the pull request.) New, written by hand:

> ## Reviewer guide
> ### What changes
> A wiki in a cloud session now refuses every tool call when the wiki plugin, and so its guard, is missing. Before, such a session ran unguarded.
> ### Your decision
> - **Each cloud wiki gets its own copy of the hook,** so a later change means updating every one. Kept in the plugin, it would be missing exactly when needed.
> - **It checks that the plugin's files are there,** not that Claude Code loaded them. That would need a marker in every session.
> - **Yours to do:** paste the hook into each cloud wiki. Until then `wiki-check` fails there.
> ### Assessment
> | | Rating | Why |
> |---|---|---|
> | **Blast radius** | 🟡 all wikis | A wrong hook line blocks every cloud session. Others only get a new check. |
> | **Risk** | 🟢 low | One shell line, tested in each case. |
> | **Code base health** | 🟡 worse | New coupling: each cloud wiki's copy must follow the template (question H1). |
> ### Tried and not tried
> - **Tried by tests:** local session, wrong environment, failed setup, plugin in second place.
> - **Not tried:** a real cloud session after a failed setup; Copilot CLI on Windows.
> ### Try it
> 1. In a scratch wiki with cloud sessions on and no hook, run `{wiki} wiki-check`. Expect a FAIL.
> 2. Paste the hook and run it again. Expect a PASS.

## Cost for a pull request

| | Today | With #548 | This design |
|---|---|---|---|
| Review runs in CI | 1.5 | 1.5 | 1.5 to 2: about half of the pull requests get a blocking finding, and a fix is a push |
| Refactoring runs in CI | 0.9 | 0.9 | about 0.45 |
| Runs before the pull request | the skills' own | one more for each issue, on a stronger model | the skills' own |
| Cost in CI | $0.28 | $0.28, plus the run before | about $0.25 to $0.32 if a review run costs what it does today ($0.13) |

The rubric makes the review read more, so a run will probably cost more than today. The first ten pull requests show how much.

## Options compared
Trust 40 %, upkeep 40 %, run cost 20 %, as the owner set for the earlier design. The grades are the designer's; a fresh reviewer put the first two within noise of each other.

| Option | Trust | Upkeep | Cost | Score |
|---|---|---|---|---|
| **Two reviewers, separate questions, one summary** (this design) | 7 | 8 | 7 | 7.4 |
| One reviewer for everything, no refactoring review | 6 | 8 | 8 | 7.2 |
| Today's two reviews, with only the summary renewed; drop the rubric | 4 | 8 | 9 | 6.6 |
| The rubric before the pull request, today's reviews after (#548) | 7 | 4 | 4 | 5.2 |

- **One reviewer for everything** is the close second. It loses most of what the refactoring review finds, 17 accepted proposals in 111 pull requests, to save about $0.06 a pull request. The debt check wouldn't make up for it: in its trial it missed the planted cases.
- **The review after large changes only** would save about $0.13 a skipped run, for a rule on what "large" is. Not worth it.

## Delivery
1. **One pull request:** the workflow, the rubric with the new summary, `agent-pr-flow.md` and its diagram, `/implement-feature-ai`, the moved script, tests, decisions. It starts from the unused branch `claude/pr-review-layers-guide`, which already passes the page to the prompt. `test_review_steps_look_for_what_the_prompts_write` reads the rubric too, since the guide's text moves there. The owner reviews it: the action doesn't run on a change to its own workflow. #548 is closed.
2. **After ten pull requests:** read the cost from the logs, and count the blocking findings declined as not worth raising. It was 4 of 13 in the test. More than half: reword, or revert the one pull request.

No new calibration round without the owner's yes. The questions keep their tested wording, but H2 is narrowed and H3 removed, and the summary's wording is new: the ten pull requests are their test. No migration for wikis.

## Rules that change
Accepted by the owner, 2027-01-02. The decisions are edited when the work is done.

- **Decision 14:** the guide's new sections, and it is always written instead of withheld while a blocking finding is open. Health by rule was accepted before.
- **Decisions 7 and 29:** the refactoring review runs beside the review instead of after it, and only for changed scripts.
- **Accepted before, now dropped:** the judge before the pull request (13), and the machine-readable record in CI.

## Risks
- **Too strict:** 4 of 13 blocking findings weren't worth raising, where the mark was none. The agent declines those, with the reason on the pull request.
- **The agent declines a real finding.** Nobody checks that but the next review run.
- **The summary repeats the description.** Its choices and gaps are the same facts, picked and checked. If the ten pull requests show only copies, those sections go.

## Review outcomes
Two rounds, by a fresh reviewer on the strongest model. The first had one blocker and seven major points, the second one major point; all are folded in, and the reviewer calls the design ready. Mainly: the strictness was understated by mixing test rounds; the review re-judging refactoring proposals was the very overlap to remove; running the jobs in sequence broke when one was skipped; duplicates in prose were dropped silently; the example broke its own rules; what the owner sees of a declined blocking finding wasn't said.
