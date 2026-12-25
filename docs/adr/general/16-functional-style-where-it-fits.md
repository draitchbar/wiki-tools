# 16. Functional style where it fits
**Decision.** In Python, a value built from an iterable with no side effects is a comprehension, a generator expression or `any`/`all`; a loop stays when its body does I/O, carries state, reports several different errors, or would need a nested or multi-condition comprehension. No fluent wrappers; bash stays builtin-first.

**Why.** Most loops here validate in order, track state, exit early or do I/O, and read better as loops (a 2026-11-23 survey found about 6 to 11% plain maps or filters). Python has no chainable collection API, and the standard-library rule (4) excludes libraries that add one. The guard fails closed, so a change in evaluation order can wrongly block or allow a call. In bash each pipeline stage is a process (4), no script sets `pipefail`, and a piped `while` loses its variables.

**Consequences.** ruff enforces the simple cases (`C4`, `PERF401`, `SIM`, `PIE`, `FURB`, `RUF`; `C408` off). The guard's modules aren't rewritten for style alone: they are exempt from `PERF401` and keep other such hits with a `noqa`. Which loops count as stateful stays a judgement for the author and the reviewer.
