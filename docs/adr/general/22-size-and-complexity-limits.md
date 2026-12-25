# 22. Size and complexity limits
**Decision.** In the Python under `plugins/` and `scripts/`, ruff enforces pylint's and McCabe's defaults per function: complexity 10, 6 returns, 12 branches, 5 arguments, 50 statements. A test caps a module at 600 lines. Older code is held by a ratchet: a function over a limit carries a `noqa` on its `def` line that names this decision, a module over the cap a ceiling in the test, within 20 lines of its size. A ceiling follows the file down; a pull request that raises one says why in its description. A module that passes 600 is split by responsibility (29), never for the number alone. `tests/` is exempt. The guard's modules meet the limits in new code only; `guard.py` is one file by design, its Copilot rules apart in `guard_copilot.py`.

**Why.** Nothing in the lint stopped a module from collecting concerns or a function from growing. The numbers are conventions readers know; complexity predicts defects better than length. Per-function `noqa`s, so a file with one old offender still checks its new code.

**Consequences.**
- `RUF100` flags a `noqa` no longer needed.
- Decisions use the same ratchet for their length (28).
- What is left to split: `docs/plans/code-size.md`.
