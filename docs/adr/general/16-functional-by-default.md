# 16. Functional by default
**Decision.** The model is pure functions: values in, new values out. I/O, the clock and the environment stay at the edges and are passed in. New code keeps no mutable module state and doesn't change its parameters. Pure code is marked by module: the lowest layer in `tests/test_structure.py` names the pure modules, which do no I/O, don't print, don't read the clock and import only pure modules. A value built from an iterable is a comprehension, a generator expression or `any`/`all`; a loop stays for I/O, early exit, ordered validation or running state. Prefer higher-order functions, and method chains where a type already offers them; no fluent wrappers of our own; bash stays builtin-first.

**Why.** A pure function is tested with plain values and reused without side effects. Marking by module makes purity checkable through imports. Most loops here do I/O or validate in order, and read better as loops. The guard fails closed, so a changed evaluation order can wrongly allow or block a call.

**Consequences.**
- ruff enforces the simple cases, the structure test the rest; a cache or an older mutation is listed with its reason.
- Older code changes when touched, or through an issue.
- The guard's modules get no style-only rewrite: an older finding there carries a `noqa` or is exempt in `ruff.toml`.
