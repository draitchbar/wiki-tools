---
name: ms-teams
description: Reader notes for an ms-teams source instance read through teams-reader: which tools of the claude.ai Microsoft 365 connector do each operation, and which to deny. Loaded by /wiki:bind-reader and by the ms-teams contract's Check; not for direct use.
user-invocable: false
---

# Reader notes: ms-teams

The `ms-teams` contract (in the `wiki` plugin) says what to read and names no tools; these notes say which tools of a known reader do it. `/wiki:bind-reader` loads them by name, before it maps the operations, and follows them for the mapping, the fixed arguments and the tools to deny; the contract's `## Bind` keeps the tests and the settings lines, and its steps for the parameters the instance uses decide which operations to bind and test: bind only those, not every operation mapped here. The contract's Check loads them for an instance whose `reader_plugin` is `teams-reader`, to confirm the plugin is loaded and fits: if Check loaded you, go on with its next step.

**Known reader: the Microsoft 365 connector** (claude.ai's). Its tools are named here by their short names; the full name's prefix differs by surface (`mcp__claude_ai_Microsoft_365__` in a local Claude Code session, `mcp__Microsoft_365__` in a cloud session). Binding is done locally, with the local names (`mcp__claude_ai_Microsoft_365__`); `sources.sh settings` adds the cloud names (`mcp__Microsoft_365__`) from the wiki plugin's `sources/connectors.md`. Its operations:
- **show scope**: `get_granted_scopes`;
- **list channels**: `teams_list_channels` with `teamId`;
- **list channel posts**: `teams_list_channel_messages` with `teamId`, `channelId`, `limit: 50`, following `nextCursor` (passed as `cursor`) while the response has one;
- **list replies**: `teams_list_channel_messages` with `teamId`, `channelId` and `parentMessageId` = the post's id;
- **read message**: `read_resource` on the message's `teams:///` URI (a top-level post's URI from its listing; a chat message's `teams:///chats/<chatId>/messages/<messageId>`);
- **list chats**: `teams_list_chats`, following `nextCursor`;
- **list chat messages**: `read_resource` on `teams:///chats/<chatId, percent-encoded>/messages` (the 50 most recently updated messages); messages have no modified time, so "chat messages: modified times no";
- **search chat messages**: `chat_message_search` with query `*` (no keyword), `limit`, `afterDateTime` (and `beforeDateTime` for a range), `sender` when one sender is sought, paging by `offset` (from `nextOffset`, starting at 0); results carry `chatUri`;
- **list folder**: `read_resource` on the folder's `file:///` URI (200 entries per page, `startPage` for more), a subfolder's from its entry; entries have no modified time, so "list folder: modified times no";
- **read file**: `read_resource` on the file's `file:///` URI, `startPage`/`endPage` for long documents;
- **search files by name**: `sharepoint_search` with the exact file name as query.

It is one tool for several operations (`teams_list_channel_messages`, `read_resource`), bound unlimited. `read_resource` also reads Outlook mail and calendar items, and the binding can't limit it: the ms-teams contract's rule (only this instance's channels, chats and folders) applies to it in particular. `teams_list_teams` and `sharepoint_folder_search` are not used; bind and deny neither. Deny (`reader_deny`), always:
- its write tools: `teams_send_channel_message`, `teams_reply_channel_message`, `teams_send_chat_message`, `teams_create_chat`, `outlook_create_event`, and any other write or outward tool the connector shows (send, reply, create, update, delete, upload, share);
- its Outlook and people tools, which this source never needs: `outlook_email_search`, `outlook_calendar_search`, `outlook_find_available_time`, `find_meeting_availability`, `search_people`, `get_me`.
