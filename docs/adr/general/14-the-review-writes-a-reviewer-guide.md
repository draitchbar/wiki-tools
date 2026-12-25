# 14. The review writes a reviewer guide
**Decision.** Once a pull request has no blocking finding open, the Claude review (`claude-review.yml`) starts its summary with a reviewer guide for the approver: the goal, a description, an assessment table (blast radius from a fixed set, risk of a bug, cost of maintenance), what to focus on, and a demo. A title or description that doesn't match the diff is a blocking finding.

**Why.** Most pull requests are written by an agent and approved by one person, who needs to know where a few minutes of attention should go. Blast radius and risk are kept apart, since a wide change can be unlikely to break. Judgment with named reasons rated better than a count of risk factors. A wrong description blocks because the squash merge makes it the commit on `main`.

**Consequences.**
- The guide is derived from the diff, says what it did not assess, holds no findings and no advice on merging, and is rewritten only when a push changes it.
- A fixed set of emojis marks ratings and status. The exact wording is in the workflow's prompt.
- The review leaves duplication and responsibility to the refactoring review (29), and flags a raised ceiling or new exception without a reason.
- A pull request that changes `claude-review.yml` gets no review, so a change to a prompt is tried locally first (`claude -p` on merged pull requests).
