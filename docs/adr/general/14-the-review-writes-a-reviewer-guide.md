# 14. The review writes a reviewer guide
**Decision.** The Claude review (`claude-review.yml`) judges a pull request by the yes/no questions in `docs/dev/review-rubric.md`, read from `main`. Its summary starts with a reviewer guide for the approver: what changes, the choices that are theirs, an assessment table (blast radius from a fixed set, risk of a bug, code base health), what was and wasn't tried, and steps to try it. It approves nothing. A title or description that doesn't match the diff is a blocking finding.

**Why.** One person approves what agents write, and needs the open choices and the gaps, not a second description or a list of findings. Blast radius and risk are kept apart, since a wide change can be unlikely to break. Risk is judged with named reasons, which beat counting factors; health follows a rule, since judgment never rated it bad. A wrong description blocks because the squash merge makes it the commit on `main`.

**Consequences.**
- The guide is derived from the diff, holds no findings or merge advice, and is rewritten only when a push changes it. It is written also while a blocking finding is open, and says so: an answer without a push starts no new run.
- The review leaves duplicated and misplaced code to the refactoring review (29), and flags a raised ceiling (22) or new exception without a reason.
- A pull request that changes `claude-review.yml` gets no review, so the owner reviews it; one that changes the rubric is judged by the old one. Trying out a prompt: `docs/dev/development.md`, "Pull requests and CI".
