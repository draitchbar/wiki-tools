# 5. Codebase research
**Decision.** A codebase is not ingested. `/wiki:research <key> "<question>"` answers on demand from the user's own git clone, through `wiki:source-researcher` agents and with no code index. The main session never reads the code. Two wrappers keep it read-only: `git.py` reads at a pinned commit (the working tree only with `--worktree`) and `gh.py` reads pull requests and issues. `fetch` is their only write to the clone. The guard refuses shell commands that name the clone and writes into it (3).

**Why.** The code is too large for the main session's context and changes too fast to copy into the wiki. Agents keep that context small; citations at a pinned commit keep claims checkable. Refused: a code index, since scoped searches and leaving very large files out are the fix for slow searches; a smaller model or low effort, which gave thinner and some wrong answers.

**Consequences.**
- Findings merge into existing pages, cited by path, lines and commit. `drift` shows whether cited code has changed since.
- A machine without a clone of the repository can't research it: the plugin makes none. Reopen if a user has no clone, or cloud sessions need codebase research.
- What a cheaper setup or an index must show first, and what an index may be: `docs/dev/skills-design.md`, "Research". Limits per run: `docs/dev/source-reference.md`, "Research types".
