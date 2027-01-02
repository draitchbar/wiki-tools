# 14. The review writes a reviewer guide
**Decision.** The Claude review (`claude-review.yml`) answers the yes/no questions in `docs/dev/review-rubric.md` and starts its summary with a reviewer guide for the approver: what changes, the choices that are theirs, an assessment (blast radius from a fixed set, risk of a bug, code base health), what was and wasn't tried, and how to try it. It approves nothing. A title or description that doesn't match the diff is a blocking finding.

**Why.** One person approves what agents write, and needs the open choices and the gaps, not a second description. A wide change can be unlikely to break, so blast radius and risk are apart. Risk is judged with named reasons; health follows a rule, since judgment never rated it bad. The description blocks because it becomes the commit on `main`.

**Consequences.**
- The guide is derived from the diff, holds no findings or merge advice, and is written also while a blocking finding is open, saying so: an answer without a push starts no new run.
- Duplicated and misplaced code is the refactoring review's (29).
- The rubric is `main`'s copy, so a change to it is judged by the old one. A change to `claude-review.yml` gets no review: the owner reviews it. Trying a prompt: `docs/dev/development.md`, "Pull requests and CI".
