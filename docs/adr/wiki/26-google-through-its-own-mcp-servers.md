# 26. Google through its own MCP servers
**Decision.** Wikis read Google Drive and Gmail as sources, and Calendar and Tasks for a question, through Google's own MCP servers, bound in Claude Code and Copilot CLI (10, 11). The sign-in holds read scopes only. In Claude Code the claude.ai connectors stay an alternative, chosen per source. Default: Drive on Google's server in both clients; Gmail on the connector in Claude Code, since Google's server can't download attachments. No reader plugin for Google.

**Why.** The connectors exist only in Claude, so Copilot needs another route. Google runs servers for all four services, and binding them adds no reader code to maintain. Refused, mostly for the maintenance: a reader over the `gwscli` CLI, closed and by its own word unstable; a reader plugin of our own.

**Consequences.**
- Each user makes a Google Cloud project and signs in once per client and machine.
- No tool shows the granted scope, so Check reports read-only as not verified. It rests on the sign-in, the deny rules and, in Copilot, a tool filter per server.
- Cloud sessions read Gmail through the connector. Drive can't run there yet: its connector's cloud name isn't known.
- Reopen when Copilot or Google drops the sign-in with a user's own client, or the servers lack a needed read.
- Details: `docs/google-setup.md`; quirks: each type's `SOURCE.md`.
