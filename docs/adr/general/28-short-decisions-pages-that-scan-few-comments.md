# 28. Short decisions, pages that scan, few comments
**Decision.** A decision is one file of about 200 words under `docs/adr/general/` or `docs/adr/wiki/`, with a diagram where it helps; `docs/adr.md` is the index and the numbers, cited in about a hundred files, never change. A decision says what holds now: its history is in git, its detail in `docs/` (for using a wiki) or `docs/dev/` (for changing wiki-tools). A docs page over 1,500 words starts with a TL;DR or a table of contents. A named complex part has a Mermaid diagram. In code, a name comes before a comment. A comment or docstring states a constraint from outside (a platform, a protocol, an attacker), an interface, or the reason for a lint exception. A surprise in our own code is fixed or filed as an issue, never excused. No section banners; history goes in the commit.

**Why.** One 15,500-word file went unread. Nothing fails when a comment goes stale, and an agent uses one to justify a shortcut, which the next agent copies.

**Consequences.**
- `tests/test_adr_refs.py` checks the decisions, `tests/test_docs.py` the pages.
- `tests/test_comments.py` caps them at a fifth of a module and refuses banners and history; older modules have ceilings, raised only with a stated reason. The review blocks a comment that excuses a shortcut.
