# 11. Reader binding: a skill and a machine-readable binding
**Decision.** `/wiki:bind-reader <key>` binds a tool-neutral instance (10) to the reader the session has. The binding is machine-readable and lives in the instance: `reader` lists a tool per operation, several being alternatives, a dispatcher with a `<field>=<value>` limit; `reader_deny` lists the reader's write tools. The skill installs nothing itself: it drafts, the user installs, then it tests each operation with a read-only call.

**Why.** A binding in prose went unchecked. The plugin's agents have no MCP tools and can't ask the user, so the skill runs in the main session. No settings rule can limit an MCP tool's input, and a dispatcher such as Atlassian's `executeRead` reaches every product, so the guard enforces the limits. Installing first puts the denies in force before the first test.

**Consequences.**
- The binding is validated against the contract and becomes settings rules, in the wiki's settings or the user's; the guard repeats the denies (3).
- `sources select` picks the first item the session has, per operation; a required operation without one: no reader (12).
- An unknown item form is never ignored: in `reader` its tools are refused, in `reader_deny` the wiki is broken.
- A machine with other tool names needs a new bind.
- A wrong first mapping costs a second install.
- Item forms, `copilot_names`, `reader_allow`: `docs/dev/source-reference.md`, "Reader binding".
