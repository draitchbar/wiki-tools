# 28. Short decisions, pages that scan, few comments
**Decision.** A decision is one file of about 200 words under `docs/adr/general/` or `docs/adr/wiki/`, with a diagram where it helps; `docs/adr.md` is the index and the numbers never change. A decision says what holds now: its history is in git, its detail on the page where people look for it: `docs/` for people using a wiki, `docs/dev/` for people changing wiki-tools. A docs page over 1,500 words starts with a TL;DR, or with a table of contents that lists every `##` heading. A named complex part has a Mermaid diagram, updated in the pull request that changes the part. In code, a descriptive name comes before a comment: a comment is for what a name can't carry (a hidden constraint, a platform quirk, a security reason), never for change history, which goes in the commit.

**Why.** The decisions had grown to 15,500 words in one file and were no longer read. A comment that restates the code or records an old change goes stale and hides the comments that matter. About a hundred files cite the numbers, so they stay.

**Consequences.**
- Tests check the word limit and the index (`tests/test_adr_refs.py`), the TL;DRs, the tables of contents and the diagrams of the named parts (`tests/test_docs.py`).
