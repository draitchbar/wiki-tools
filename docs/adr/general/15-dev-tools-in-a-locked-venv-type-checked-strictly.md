# 15. Dev tools in a locked venv, type-checked strictly
**Decision.** The dev tools (pytest, pytest-xdist, ruff, mypy 2.x, shellcheck-py) are the `dev` group in `pyproject.toml`, pinned with hashes in a committed `uv.lock`, and installed into a gitignored `.venv` only by an explicit `uv sync --locked`; never `uv run`. Every module behind a launcher and `scripts/pii_check.py` pass `mypy --strict`, and ruff's `ANN` rules keep every function annotated.

**Why.**
- The same tool versions on laptops, in CI and in agent sessions, and nothing installed into the user's or the system's Python. `[dependency-groups]` with a `uv.lock` is the common layout; one lock serves Linux, Windows and CI.
- `uv run` installs whatever a changed script declares (`docs/kfchou-security-review.md`, finding 3); a sync from a committed, hashed lock does not. Wheels only (`no-build`), so no package's build code runs; uv never downloads a Python.
- A stale venv that only warned would give "green locally, red in CI", so the scripts stop instead.
- Wrong shapes had shipped unseen (`None` reaching a string method, `bytes | str` used as `str`). Strict, because a checker that skips unannotated code checks little; `ANN` checks that annotations exist, mypy that they are right.

**Consequences.**
- uv 0.13.7 or later is a prerequisite for developing the repo, not for the wikis; without it, `WIKI_TOOLS_DEV_VENV=off` takes the tools from PATH and the run is reported as outside the lock. Setup and lock bumps: `docs/development.md`, "Dev environment".
- CI pins `setup-uv` by commit SHA at `required-version` (a test checks). Lock bumps are a collaborator's pull request; Dependabot security updates stay off, since their pull requests get no secrets and their notes carry third parties' names.
- mypy and ruff check against 3.11 (4); CI tests on 3.13 only, and a test job on the floor is parked (`docs/roadmap.md`). A new module in scope goes into `mypy.ini` strict from its first line; `tests/` is out of scope.
