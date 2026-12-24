# 26. Google through its own MCP servers
**Decision.** Wikis read Google Drive and Gmail, and ad hoc also Google Calendar and Tasks, through Google's official remote Workspace MCP servers, bound directly in Claude Code and Copilot CLI (10, 11), with a sign-in that holds read scopes only and, in Copilot, a tool filter per server. The claude.ai connectors stay an alternative in Claude Code, chosen per source by the order of the instance's items. No reader plugin for Google.

**Why.**
- The connectors exist only in Claude, so Copilot needs another route. Google runs servers for all four services; binding them costs contract text and tests, no reader code to maintain, as with Jira's and Teams' servers.
- Rejected (2026-12-19): a reader over the `gwscli` CLI (a closed binary that calls itself unstable, with a hook and a guard word in every wiki); a reader plugin of our own with a client to the same servers (code would do the paging and deduplication the model does now, but about 6,000 lines to own). The scores were close, and the deciding weight was maintenance. The plan, its grades and the reviewed plugin design are in the git history: `docs/plans/google-mcp.md` and `docs/plans/google-reader-fallback.md` at `7dc5f71`.

**Consequences.**
- Each user makes a Google Cloud project of their own, with a Desktop client, and signs in once per client and machine (`docs/google-setup.md`).
- No tool shows the granted scope, so Check reports read-only as not verified: it rests on the sign-in, the deny rules and, in Copilot, the tool filter.
- Defaults: Drive on Google's server in both clients; Gmail on the connector in Claude Code, since Google's server can't download attachments (in Copilot the user saves one to `raw/`). Cloud sessions use the connectors.
- The servers' limits, such as 10 MB per Drive download, and their quirks are notes in each type's `SOURCE.md`.
- Reopen when Copilot or Google drops the sign-in with a user's own client, or a needed read is missing from the servers.
