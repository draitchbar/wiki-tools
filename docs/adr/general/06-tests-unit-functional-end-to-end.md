# 6. Tests: unit, functional, end to end
**Decision.** Each case is tested at the lowest layer that can show it. *Unit:* one function or class, called with plain values. *Functional:* what a user does, a command or hook through its `main(argv)`, in-process, against a scratch wiki and fakes. *End to end:* the full flow through real processes (shells, hooks, the call form): a few chosen cases per boundary, each with its reason, the full matrices under `--e2e`. Live checks, a real agent session with a model, are not tests: they run by hand, with results in `tests/live/`. Use fakes and mocks to push cases down the pyramid: real code first, then fakes, then mocks.

**Why.** A rule of the model fails clearest as a unit test; the process boundary is the same for every case, so a few cover it. Pure models and passed-in dependencies (16, 30) push cases down. A model's answer isn't repeatable, so a live check can't gate a merge.

**Consequences.**
- A pure module's tests use no files, processes or patches (checked).
- An unsplit command keeps its cases at `main`; they move down when it is split.
- pytest from `.venv` (15), one module per xdist worker; plain and `--e2e` are separate required jobs.
- `--e2e` before a commit that touches a launcher, a `.sh` file, `hooks.json` or the call form.
