# 29. Engineering principles, checked by machine first
**Decision.** Three principles hold for all code. *Single responsibility:* gather what changes for the same reason, separate what doesn't. *Separation of concerns:* named layers with one import direction. *DRY:* one home for each piece of knowledge; code that only looks alike and changes for different reasons stays apart. Nothing is split for a number alone. Refactor what you touch; what doesn't fit the change becomes an issue labelled `refactor`. What lint or a test can check blocks the pull request; the rest is review.

**Why.** Rules kept only in prose were applied unevenly: one option parser was copied into eight modules. A machine check costs no attention. The wrong abstraction costs more than duplication.

**Consequences.**
- The layers, the pure modules and the allowed exceptions, each with its reason, are in `tests/test_structure.py`.
- A check over older code starts from an exceptions list or a ceiling that only shrinks (22).
