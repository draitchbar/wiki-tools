---
name: ms-teams
description: "Reader notes for an ms-teams source instance read through teams-reader: which tools of the claude.ai Microsoft 365 connector do each operation, which to deny, and their arguments, paging, limits and quirks. Loaded by /wiki:bind-reader, by /wiki:ingest once per source before Check (its Reader plugin step), and by /wiki:audit and /wiki:clarify; not for direct use."
user-invocable: false
---

# Reader notes: ms-teams

The `ms-teams` contract (in the `wiki` plugin) says what to read and names no tools; these notes say which tools of a known reader do it. `/wiki:bind-reader` loads them by name, before it maps the operations, and follows them for the mapping, the fixed arguments and the tools to deny; the contract's `## Bind` keeps the tests and the settings lines, and its steps for the parameters the instance uses decide which operations to bind and test: bind only those, not every operation mapped here. For an instance whose `reader_plugin` is `teams-reader`, `sources.sh show` checks this plugin's manifest at every use, `/wiki:ingest` loads them once per source, in its **Reader plugin** step before the contract's Check, and `/wiki:audit` and `/wiki:clarify` load them before they read a cited item. Follow them with the contract's sections of the same names: **List new**, **Fetch**, **Resolve citation** and **Caveats** below. If one of these loaded you, go on with its next step.

## Bind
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

What the contract's Bind steps meet with this connector:
- Step 3: the paging field is `nextCursor`.
- Step 4: replies come as 1000-character previews, so bodies are cut short.
- Step 8: `chat_message_search` covers the whole tenant, and no filter narrows it to one chat (a sender filter still returns that sender's other chats; a one-day test with a sender filter returned 25 results from many other chats, 2026-11-22). Hence the small page and no sender.
- The safe file: `sharepoint_search` for the exact name of a `.md` file in a listed library found nothing (2026-11-22), perhaps an index gap for `.md`; an Office file is more likely indexed (not yet verified). Hence an Office file.

`teams_list_channel_messages` and `read_resource` are each one tool for several operations, bound unlimited. `read_resource` also reads Outlook mail and calendar items, and the binding can't limit it: the ms-teams contract's rule (only this instance's channels, chats and folders) applies to it in particular. `teams_list_teams` and `sharepoint_folder_search` are not used; bind and deny neither. Deny (`reader_deny`), always:
- its write tools: `teams_send_channel_message`, `teams_reply_channel_message`, `teams_send_chat_message`, `teams_create_chat`, `outlook_create_event`, and any other write or outward tool the connector shows (send, reply, create, update, delete, upload, share);
- its Outlook and people tools, which this source never needs: `outlook_email_search`, `outlook_calendar_search`, `outlook_find_available_time`, `find_meeting_availability`, `search_people`, `get_me`.

## List new
- Times: the connector's times have fractions of a second (milliseconds) and `C` doesn't, so the contract's rule applies: cut them to the second before comparing with `C`.
- Channels: `teams_list_channel_messages` with `limit: 50`, following `nextCursor`.
- Chats: `read_resource` on a chat's messages gives only its 50 most recently updated messages, system events included. To search for more, use `chat_message_search` with query `*`, `afterDateTime` = the date of `C`, paging by `offset`, and keep only results whose `chatUri` equals that chat's URI. Messages have no modified time ("chat messages: modified times no").
- Folders: `read_resource` gives 200 entries per page; `startPage` for more. The listings carry no modified dates ("list folder: modified times no"), so it uses the file snapshot; a file edited without a size change is only caught when a message links to it, or when the user names it.
- Files to propose to skip: `.drawio` (the connector can't read it).

## Fetch
- A top-level post's URI is a `teams:///` URI, which `read_resource` takes for the full body. Channel replies carry a body preview of at most 1000 characters and no `teams:///` URI (verified 2026-10-29): say in the report when a reply looks cut off.
- Read file: `read_resource` on the file's `file:///` URI, with `startPage`/`endPage` for long documents.
- `.drawio` is returned as `application/octet-stream`: report it and suggest the user save it to `raw/` or `work/`.
- Images inside messages (`hostedContents`) are not read.

## Resolve citation
The drop rule: keep only results whose chat URI (`chatUri`) is one of the instance's listed chats or channels (for a cited chat message, that chat's), and for files only those under a listed folder's `driveId` and path; drop every other result unread. Don't quote, summarise, count or report a dropped result.
- Chat: `chat_message_search` with query `*`, `sender`, `afterDateTime` and `beforeDateTime` for a one-day range, under the drop rule.
- File: `read_resource` on `file:///<driveId>/<path>`, the folder's URI with the path below it. A first folder name with a space is refused (see **Caveats**): then take the URI from the parent's listing.

## Caveats
- **Readers seen working** (bound in the instance's `reader` list): the claude.ai Microsoft 365 connector (`mcp__claude_ai_Microsoft_365__*` locally, `mcp__Microsoft_365__*` in a cloud session; its operation names and the tools to deny are under **Bind**). Its quirks:
  - `teams_list_teams` needs `Team.ReadBasic.All`, often not granted, and this type doesn't use it. Take a team's id from the `groupId=` part of a "Get link to channel" URL.
  - A chat gives only its 50 most recently updated messages directly, and system events (member added, chat renamed) count among them, so a busy chat needs `chat_message_search` sooner than the number suggests. That search spans every chat and channel.
  - Chat messages read through `read_resource` have `createdDateTime` but no `lastModifiedDateTime` (2026-11-22), so an edit to an older chat message isn't found; `chat_message_search` results do carry it.
  - System messages (member added, chat renamed) come with `messageType` `unknownFutureValue` and no sender (verified 2026-10-29).
  - Channel replies carry a body preview of at most 1000 characters and no `teams:///` URI (verified 2026-10-29).
  - A channel listing with no more pages has no final `nextCursor` item (verified 2026-10-29: 47 top-level posts in one page).
  - The early stop in the contract's **List new** relies on the connector's statement that top-level messages come "by last activity in each conversation"; 47 posts in a work wiki fit that order (2026-10-29). If a conversation with a late reply ever turns up below one with older activity, the contract's rule applies: say so in the ingest report.
  - `chat_message_search` has no chat filter: with a sender filter, a one-day test returned 25 results from many other chats (2026-11-22). Hence the small page and no sender in **Bind**.
  - `sharepoint_search` for the exact name of a `.md` file in a listed library found nothing (2026-11-22), perhaps an index gap for `.md`; an Office file is more likely indexed (not yet verified). Hence an Office file as the safe file.
  - `sharepoint_search` with query `*` returns the whole tenant (verified 2026-10-29: the hits included personal OneNote pages, and none of the first 36 came from the listed library). Hence the drop rule, and the folder walk for listing files.
  - A `file:///<driveId>/<path>` URI whose first folder name has a space is refused (400 `invalidRequest`: the segment is taken for an item id), though deeper names with spaces work (2026-11-22). The URIs that listings return always work: walk by them, and take a folder parameter's URI from its parent's listing when its name has a space.
  - Folder listings carry no modified dates, so it uses the file snapshot; a file edited without a size change is only caught when a message links to it, or when the user names it.
  - `read_resource` can also read Outlook mail and calendar items, and permissions can't narrow it. With this type, call it only on `teams:///` URIs of listed channels and chats and `file:///` URIs under listed folders (or a file the user approved, see **Fetch** in the contract).
  - Its write tools (send, reply, create chat, create event) are write-gated; deny them anyway (see **Bind**), in case they get enabled.
