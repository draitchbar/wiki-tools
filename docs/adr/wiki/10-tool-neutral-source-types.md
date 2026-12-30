# 10. Tool-neutral source types
**Decision.** A tool-neutral type (`access: tools`) names the operations it needs, such as "list pages" or "read a page", not the tools that do them. Each wiki's instance binds those operations to a reader the user has (11). The standard types `jira`, `google-drive`, `ms-teams`, `gmail`, `notion`, `onenote` and `proton-files` are tool-neutral.

**Why.** The contracts used to name one connector's tools. When that connector was replaced, every wiki with the source stopped until the contract changed; another connector, server, CLI or reader plugin would each have needed a new type. What a type defines (scopes, cursor, citations) doesn't depend on the tool.

**Consequences.**
- The guardrail is weaker until an instance is bound: the denies for a reader's write tools come from the instance, not the type. An unbound instance can't ingest, and binding installs its denies before the reader's first test call.
- Read-only rests on the connection's scope and those denies. Where no tool shows the scope, a source's Check reports read-only as not verified.
- Such a contract can't declare a write to its source. So Gmail is read-only: the wiki records what was ingested, instead of a label in Gmail.
- One exception names a tool: the `proton-files` contract denies and guards the `proton-drive` CLI.
- Details: `docs/dev/source-reference.md`, "Types and instances" and "Reader binding".
