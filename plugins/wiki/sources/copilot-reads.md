---
servers:
  - server=workiq tools=ask,fetch,fetch_blob,get_schema,list_agents,retrieve,search_paths connector=github-copilot-connector-<hex>-
  - server=browser-use tools=list_browser,list_tabs
  - server=google_drive tools=search_files,get_file_metadata,read_file_content,download_file_content,list_file_revisions
  - server=google_gmail tools=search_threads,get_thread,get_message,list_labels
  - server=google_calendar tools=list_calendars,list_events,get_event
  - server=google_tasks tools=list_task_lists,list_tasks,get_task
---

# Copilot read tools passed unbound

In Copilot CLI the guard refuses an MCP tool (`<server>-<tool>`) that no source binds when its server is a known one (a source's, a deny's in the wiki's settings, or a row's below) or the wiki isn't bound for Copilot yet (a source added but not yet bound counts as not bound); another server's tool goes to Copilot's own prompt, as an unbound MCP tool goes to Claude's (O1, `docs/dev/guard-internals.md`). The tools listed above are the exception: read tools of a listed server a wiki session may call ad hoc, outside a source run (the schema's rule in `wiki-conventions.md`: answer the user only, write nothing from it into the wiki); a row also makes its server known, so its other tools stay refused. Claude Code needs no list: its guard lets an unbound MCP tool through to the settings and the prompt.

Each item is one server: `server=<key>` (the server's key in Copilot's MCP configuration: lowercase letters, digits, `_` and `-`) and `tools=<tool>,<tool>,...` (exact names, lowercase letters, digits and `_`). A tool passes as Copilot names it, `<key>-<tool>`, and is checked as Claude's `mcp__<key>__<tool>`, so a source's denies (`reader_deny`, `forbidden_tools`), the GitHub refusal and the reader-input check (`reader_inputs`: no protected path or source folder in a string input) hold. `connector=<prefix><hex>-` also passes the row's tools under that prefix, a hexadecimal id and `-` (`github-copilot-connector-0a1b2c3d-fetch`), checked as the row's server's.

How it is used (`docs/adr.md`, 2):

- Read by the guard (`scripts/wikiplugin/guard/copilot.py`) at each MCP call and each unclassified one with a dash in its name (a Copilot MCP name) and by `scripts/wikiplugin/shared/connectors.py` for `{wiki} wiki-check`. Fail closed, per row: a row that doesn't parse, or names a server an earlier row names, opens none of its tools (one that starts with a well-formed `server=<key>` still makes that server known, so its other tools stay refused); the other rows still do, and the wiki isn't broken. A file without the list opens nothing, and in a wiki every Copilot MCP name no binding opens is refused until it is fixed. `{wiki} wiki-check` reports each such row.
- **Admission rule:** read tools only (never one that sends, creates, changes, shares or deletes), exact names, each seen live in Copilot CLI. A row is added or changed by pull request to wiki-tools. Tools a source reads are bound in its instance instead (`mcp:<server>/<tool>`); a row here is only for ad hoc reads.
- The clients' own tools and the GitHub MCP refusal are the guard's code, not rows here. This file is not a source type.

## Rows

- **workiq** (Work IQ): its read tools; the Microsoft 365 connector Copilot shows as `github-copilot-connector-<hex>-<tool>` has the same tools, checked as Work IQ's. Seen live in a wiki session's denials (#253).
- **browser-use** (Copilot Browser): `list_browser` and `list_tabs`; `manage_tab`, `manage_user_tab` and `run_javascript` stay refused. Seen live (#253).
- **google_drive**, **google_gmail**, **google_calendar**, **google_tasks** (Google's Workspace MCP servers): their read tools, from the servers' `tools/list` (`readOnlyHint: true`; `tests/fixtures/google-mcp/tools.json`), leaving out `get_file_permissions` (people's addresses), `list_recent_files`, `list_shared_drives`, `get_shared_drive_metadata`, `list_drafts`, `get_draft`, `list_filters`, `search_events` and `suggest_time` (others' free/busy). Seen live in Copilot CLI 1.0.129 on Linux (2026-12-19): every listed tool under its `<key>-<tool>` name, one read per server.
