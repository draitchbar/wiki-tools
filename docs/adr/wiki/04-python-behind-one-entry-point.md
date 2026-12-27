# 4. Python behind one entry point
**Decision.** The guard and the scripts are Python 3.11 or later, standard library only. The hooks, the skills, the source contracts and the user start them through `wiki.py`, which runs the plugin's modules in its own process. A source's wrapper also starts through it, as a separate process, never imported; a Python wrapper imports only `wrapperlib.py` and its own folder's modules.

**Why.** Starting a process is slow on Windows, so pipelines in bash took seconds per call. Copilot CLI runs hooks in PowerShell there, where a bash hook fails. No venv for packages: the guard fails closed, so a half-built one would block every call.

**Consequences.**
- The guard's hook fails closed: no Python, too old a Python or a crash blocks every call. The session-start hooks don't (19).
- One exception: a source type's folder may hold an MCP server entry point, `plugins/wiki/sources/wiki-context/wiki_context.py`: the same Python rules, its own version gate, started by an MCP client, its own wrapper or the user in a terminal; never in `scripts:`, never imported by the core.
- The only `.sh` left to run is a wiki's own wrapper; `py-launch.sh` is a tombstone (19).
- Wikis depend on `wrapperlib.py`'s functions: they are kept and only added to.
- Any other Python needs a decision.
- Details: `docs/dev/architecture.md`; `docs/dev/guard-internals.md`.
