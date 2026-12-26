# 27. Save resolves rule-shaped conflicts and lists the commits it asks about
**Decision.** Save's merge resolves the hunks of content files that fixed rules decide (`merge_rules.py`, git glue in `save_merge.py`), stages the files it resolved whole and never commits the merge; a permission refusal lists the commits behind it; sync-status warns of unsaved local commits to protected paths, read-only and without network (18).

**Why.**
- Editing long table rows by hand glued two history rows together, and finding the commits took a `git log` by hand every time (#168).
- One code path covers every merging form, attended or not. A `merge-resolve` command would widen the guard's `MODEL_CALLABLE` and the skill's allowed calls; here the guard is unchanged and reads no git output.
- A protected change sat unsaved for days; sync-status runs at every session start.

**Consequences.**
- Exit 3 as before: the model logs and commits. It still resolves page bodies, index summaries or link spellings that differ, a moved index row, a history row edited on both sides, newest-first or unreadable history tables, `open-questions.md`, `raw/state/`, control files, and files with CRLF (Windows without `eol=lf`) or irregular markers.
- A row one side deleted inside a conflict comes back.
- `origin/<base>` now moves before the merge, so merged remote commits don't count as unsaved.
- sync-status makes one git call with saving off, at most five.
- No migration.
