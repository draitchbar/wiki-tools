# 2. Source-neutral skills and pluggable sources
**Decision.** The core (skills, schema, scripts, guard, templates) knows no particular source or reader. A source is a **type**, whose contract `SOURCE.md` says how to read it, and **instances**, one file per source in a wiki. The core may act on any key of a contract or instance, but never branches on a type, server or tool name or holds a list of them. A type's details go in its `SOURCE.md`; a reader's there, in the instance's binding (11) or in a reader plugin.

**Why.** A new source shouldn't need changes to the skills or the guard, and a wiki must be able to add its own without a release.

**Consequences.**
- A wiki owns its instances and local types, in its protected `.claude/sources/`: Claude drafts, the user installs.
- Types are read-only by contract. Where permission rules can't ensure it, a wrapper allows only listed operations, and sends a POST only for a GraphQL query, a constant in it checked by a test.
- Exceptions: the server names in `connectors.md` (17) and `copilot-reads.md`; the guard's refusal of GitHub's tools (3); `save.py`'s calls to GitHub (18) and `wrapperlib.py`'s `gh` account choice, since hosts aren't sources.
- A reader with code is a plugin beside `wiki`, bound through its own MCP server.
- Details: `docs/dev/source-reference.md`, "What the core may know".
