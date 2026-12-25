---
servers:
  - local=claude_ai_Gmail cloud=Gmail
  - local=claude_ai_Microsoft_365 cloud=Microsoft_365,Microsoft-365
  - local=claude_ai_Atlassian_MCP cloud=Atlassian_MCP,Atlassian-MCP
---

# Connector names per surface

A claude.ai connector's tools have one name in a local Claude Code session, on Linux and Windows alike, and another in a Claude Code cloud session: `mcp__claude_ai_<Connector>__<tool>` locally, `mcp__<Connector>__<tool>` in the cloud. Each item above pairs the server names (the part between `mcp__` and the next `__`) of one connector: its local name, and after `cloud=` its cloud name, or a comma-separated list of them when the cloud has used more than one spelling (`Microsoft_365` and `Microsoft-365`). Every name in the list is used alike, each matched exactly; a server appears only once in the whole table.

How it is used (`docs/adr.md`, 17):

- A reader binding (an instance's `reader` and `reader_deny`) is made locally, with the local names. When cloud sessions are on for the wiki (the committed `.claude/settings.wiki.json`, `cloud`), `{wiki} sources settings` gives each of its rules under each cloud name too, so the wiki's committed `.claude/settings.json` serves both surfaces. A tool bound only with a limit is denied under its cloud names, where the limit can't hold, whatever the setting: the guard has no such deny. Cloud-name rules count only from the wiki's own `.claude/settings.json`: a cloud session reads no other settings file.
- The server name matches exactly, never as a prefix. The mapping goes one way, local to cloud; a binding written in cloud names is taken as it is, and serves only the cloud. A binding may not name one connector under both names.
- `{wiki} sources show <key>` prints each bound tool with its cloud names (when cloud sessions are on for the wiki; off, one line says so), and whether this session is local or cloud.
- Read by `scripts/sourcelib.py` and by the guard. The guard's source denies (`docs/adr.md`, 3) refuse a denied MCP tool under its local name, each of its cloud names (from this table) and Copilot's `<server>-<tool>`, so a table it can't read makes the wiki broken: every shell and write call is refused until it is fixed. This file is not a source type.

A pair is added by pull request to wiki-tools, only after the connector was seen live on both surfaces with the same short tool names, compared in both directions. The first three pairs were added before the local side of that comparison, on the cloud side's match and the documented local names; a mismatch found there is fixed by pull request. A connector not listed keeps one name, as bound. An `mcp:<server>/<tool>` item renders through this table like a literal; `@copilot` marks a server only Copilot has, which has no row here. Cloud names play no part in Copilot.

## Why both names stand in the committed settings

A cloud session reads no other settings, a deny beats an allow, and a rule can't look at a call's input (so a tool bound only with a limit is denied in the cloud). Not taken:

- **A binding per environment:** it copies the same mapping into every instance.
- **A binding changed by the environment's setup script:** a second source for the binding, which nobody reviews.
- **Settings generated in the cloud** (`settings.local.json`, user settings): not read there.
- **A settings file per environment:** nothing writes it reliably, and one that is missing denies nothing.
- **A deny for a tool on every server** (`mcp__*__<tool>`): not tested in the cloud, and it hits servers it isn't meant for.
- **A guard that maps names:** a second layer over what rules can express.

Accepted: an allow under a cloud name holds locally too, so a local MCP server with that name gets it. If a cloud-name deny turns out not to hold, `docs/adr.md`, 17 is revised.

## Sightings

- **Gmail:** local 2026-11-22 (Linux, Windows). Cloud 2026-11-22 (a wiki's `/wiki:ingest gmail` stopped at Check: the tools there are `mcp__Gmail__*`) and 2026-11-25: the cloud tool set equals the gmail contract's short names exactly, every read and every listed write and deny tool.
- **Microsoft 365:** cloud 2026-11-25 offers only read tools (no `teams_send_*`, no `outlook_create_event`), whose short names match the ms-teams contract.
- **Atlassian:** cloud 2026-11-25 offers, among them, `getJiraIssue`, `searchJiraIssuesUsingJql`, `listJiraIssueComments`, `executeRead`, `getAccessibleAtlassianResources`, and also `executeWrite`, `executeDestructive`, `showConfluenceEditor` (these three not offered 2026-11-24).
- **Hyphen spellings:** in a scheduled cloud run on 2026-12-09, the Microsoft 365 and Atlassian tools came as `mcp__Microsoft-365__*` and `mcp__Atlassian-MCP__*` (cloud runs through 2026-12-05: `Microsoft_365`, `Atlassian_MCP`); Gmail was unchanged as `mcp__Gmail__*`. Both spellings are listed.
- **Not paired:** Google Drive (`mcp__claude_ai_Google_Drive__*` locally; its cloud name not seen yet: not attached in the 2026-11-25 cloud session). The Desktop app's `mcp__<uuid>__*` names differ per user and can't be paired.
- **Still open:** the local side of the comparison (each connector's local short tool names against the cloud lists above).
