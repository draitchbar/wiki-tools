# 33. The guard limits a tool's inputs to what a contract states
**Decision.** A contract's `limited_tools` names an MCP tool and the values its inputs must have, each a literal or a parameter of the instance. In a wiki with an instance of the type, the guard refuses a call of that tool unless every input of one entry has its value. A missing input, an item that doesn't parse and a broken source file refuse too, and no reader binding frees the tool. What the limit leaves open is accepted (owner, 2027-01-01).

**Why.** A source may need a session tool that reaches past it: one that attaches a repository can attach any, with write access. No settings rule can look at an input (3), and contract text alone is an instruction. The reader binding's limit (11) is one pair in an instance; this one belongs to the type, so every wiki using the type gets it. Rejected: naming the tool in the core (2).

**Consequences.**
- Access `read` doesn't stop writes through the session's account: seen in a cloud session (`tests/live/results.md`).
- Text rules can be got around (`docs/dev/guard-internals.md`, "Known gaps").
- So an account with only the Read role on the repository is recommended, not required.
- The limit holds under the tool's written name only.
- Syntax: `docs/dev/source-reference.md`, "Limited tools".
