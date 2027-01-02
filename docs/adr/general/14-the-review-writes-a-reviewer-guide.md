# 14. The review writes a reviewer guide
**Decision.** Once a pull request has no blocking finding open, the Claude review (`claude-review.yml`) starts its summary with a reviewer guide for the approver: the goal, a description, an assessment table (blast radius from a fixed set, risk of a bug, code base health), what to focus on, and a demo. It approves nothing. A title or description that doesn't match the diff is a blocking finding.

**Why.** One person approves what agents write, and needs to know where a few minutes of attention should go. Blast radius and risk are kept apart, since a wide change can be unlikely to break. Risk is judged with named reasons, which beat counting factors; health follows a rule, since judgment never rated it bad. A wrong description blocks because the squash merge makes it the commit on `main`.

**Consequences.**
- The guide is derived from the diff, says what it did not assess, holds no findings or merge advice, and is rewritten only when a push changes it.
- The review leaves duplication and responsibility to the refactoring review (29), and flags a raised ceiling (22) or new exception without a reason.
- It judges by `docs/dev/review-rubric.md` on `main`.
- A pull request that changes `claude-review.yml` gets no review, so the owner reviews it. Trying out a prompt: `docs/dev/development.md`, "Pull requests and CI".
