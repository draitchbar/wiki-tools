# Plan: Google Drive and Gmail through Google's remote MCP servers (steps D and G), with ad hoc reads of all four Google services

Status: design 2026-12-19, from three competing designs (graded below), designed with the aitchbar-ai-tools session. The owner chose design B at the hand-back: bind Google's servers directly, as Jira binds Rovo and Teams binds Work IQ, instead of design C's reader plugin (reviewed in three rounds, kept as the fallback). Replaces `docs/plans/gws-reader.md` (design 2026-12-03 on the community `gws`, never built). All the work is in wiki-tools; nothing is built in aitchbar-ai-tools unless the spike's fallback (section 10) calls for it. Steps D and G of [Copilot readers, source by source](copilot-readers.md#steps-d-and-g-google-drive-then-gmail). Indexed in [the roadmap](../roadmap.md). Deleted when step G is done, with its fallback design `google-reader-fallback.md`.

## Goal and requirements
Read Google Drive and Gmail into wikis through Google's official routes, in Claude Code and Copilot CLI, Linux and native Windows; and let a wiki session read Drive, Gmail, Calendar or Tasks ad hoc. The owner's answers and decisions (2026-12-19) are marked (o), the coordinator's (c):

1. **Sources (o):** `google-drive` and `gmail` bind and ingest in Copilot CLI on Windows through Google's servers, and keep ingesting in Claude Code on Windows and Linux (step P's bar); Copilot CLI on Linux in the combined Linux pass. The claude.ai connectors stay allowed readers. **In Claude, either reader per source (o):** Google's servers or the connector, chosen at `/wiki:bind-reader`; defaults: Drive on Google's server in both clients, Gmail on the connector in Claude (its attachment download needs a connector read just before), cloud sessions on the connector.
2. **Ad hoc reads (o):** in both clients the user may ask a wiki session to read any of the four services without a source. **Answer only:** nothing from it is written into pages or cited.
3. **Calendar and Tasks source types (o):** later, after G, as contracts only (section 8).
4. **Read-only everywhere**, through guardrails (`docs/adr.md` 3). The sign-in holds **read scopes only** (o).
5. **Backend (o):** Google's official remote Workspace MCP servers, bound directly; no reader plugin. A reader in aitchbar-ai-tools that speaks to the same servers (design C, `google-reader-fallback.md`) is the fallback if the spike shows Copilot's side can't sign in with a fixed client.
6. **Google's retention clause** (AI tools terms 2(d)): accepted by the owner, no doc change (o).
7. The repos' rules. **Grading (o):** gate first, then maintenance 50, requirements 30, setup 20.

## The design in ten lines
1. **Google's servers, bound like Rovo:** `gmailmcp`, `drivemcp`, `calendarmcp`, `tasksmcp` `.googleapis.com/mcp/v1`, configured per client under fixed server keys `google_gmail`, `google_drive`, `google_calendar`, `google_tasks` (no dash, so Copilot's `<server>-<tool>` splits one way).
2. **Copilot:** in `~/.copilot/mcp-config.json`, each server with a pre-registered OAuth client, pinned read-only scopes and a `tools` filter listing only its read tools. **Claude:** the same servers at user scope with pinned read-only scopes (Drive by default, Gmail and Calendar optional, Tasks for ad hoc), beside the claude.ai connectors; a source uses one or the other.
3. **Read-only in four layers:** read-only scopes (Google refuses writes); Copilot's `tools` filter; the guard's exact names; `reader_deny` and settings denies for the write tools.
4. **Sign-in:** one Personal-mode Cloud project (no 7-day expiry) with a Desktop OAuth client; each client signs in itself and keeps its own token.
5. **Contracts:** `mcp:google_drive/<tool>` and `mcp:google_gmail/<tool>` items per operation (untagged where Claude has the same server, else `@copilot`, as bind drafts them) beside the connector's literals, the instance's order choosing the reader, a `## Bind` paragraph, per-reader notes, `probe:`, the write tools in `reader_deny`.
6. **Downloads:** Drive's `download_file_content` returns base64; only results the client saves to a file go through `{wiki} decode-download`, as Teams' do; the model never retypes base64, so a small file that comes back inline is read with `read_file_content` where it supports the type, else skipped; a stated cap.
7. **Paging and privacy** rest on the model under contract rules (one search at a time, to the last page, deduplicated; addresses never copied), as for Jira and Teams.
8. **Ad hoc reads in Copilot:** Google's read tools listed in a new data file `plugins/wiki/sources/copilot-reads.md` (with Work IQ's and Copilot Browser's rows, moved out of `guard.py`): an ADR 2 amendment the owner accepted. One schema rule keeps ad hoc reads answer-only and read-only.
9. **Gmail attachments:** Google's server has no download; the connector keeps it in Claude, and in Copilot the user saves an approved attachment to `raw/` (an optional operation).
10. **Delivery:** a spike (sign-in in both clients, names, downloads, paging), then W1 (the data file and schema rule), D and G.

---

## 1. Why bind directly (the owner's choice)
Jira and Teams already work this way: a remote server's read tools bound per operation, its writes denied per instance (`jira/SOURCE.md`, `ms-teams/SOURCE.md`; `copilot-readers.md` steps J and T). Proton and OneNote needed readers of their own only because they have no remote server. Google now has GA servers for all four services ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers)); gwscli is itself a client of them. Binding them directly costs no reader code in either repo. What a reader would add, and this design gives up (graded below): downloads written to disk instead of base64 in a tool result (in Copilot, small binary files `read_file_content` can't read are skipped); paging, deduplication and privacy filtering in code instead of in the model; one sign-in for both clients instead of one per client and server.

## 2. The servers and their tools
From the live `tools/list` (captured 2026-12-19 without sign-in; it and `initialize` answer unauthenticated; the servers are stateless JSON). Read tools carry `readOnlyHint: true`; every other tool writes.

| Server key | URL | Read tools bound or listed | Read tools left out | Write tools (denied) |
|---|---|---|---|---|
| `google_drive` | `https://drivemcp.googleapis.com/mcp/v1` | `search_files`, `get_file_metadata`, `read_file_content`, `download_file_content`, `list_file_revisions` | `get_file_permissions` (people's addresses), `list_recent_files`, `list_shared_drives`, `get_shared_drive_metadata` | `create_file`, `copy_file`, `update_file`, `upload_file_revision`, `trash_file`, `share_file`, `request_access`, the comment tools |
| `google_gmail` | `https://gmailmcp.googleapis.com/mcp/v1` | `search_threads`, `get_thread`, `get_message`, `list_labels` | `list_drafts`, `get_draft` (denied today), `list_filters` | send, reply, forward, the draft, label, sensitive-label, trash, spam and filter tools |
| `google_calendar` | `https://calendarmcp.googleapis.com/mcp/v1` | `list_calendars`, `list_events`, `get_event` | `search_events`, `suggest_time` (others' free/busy) | `create_event`, `update_event`, `delete_event`, `respond_to_event` |
| `google_tasks` | `https://tasksmcp.googleapis.com/mcp/v1` | `list_task_lists`, `list_tasks`, `get_task` | — | every other tool |

The exact write lists come from the fixture (section 9), so a test, not this table, keeps them complete.

- **Always `/mcp/v1`, never `/mcp/v1self`:** v1self's list and search tools "return only the subset of results accessible without approval" ([elicitation](https://developers.google.com/workspace/guides/mcp-elicitation)), a silent shortfall; on v1 a call needing approval fails with `MissingRequiredClientCapability` unless the client supports form elicitation. Whether each client does, and whether any read asks, is spike check S2.
- **Ineligible files and mail:** Drive's listings leave out download-restricted, client-side encrypted and malware-flagged files with no count ([eligibility](https://developers.google.com/workspace/drive/api/guides/drive-mcp-server-file-eligibility)); Gmail's search leaves out spam, confidential, encrypted and suspicious mail (`omittedContent`). The contracts say "every page read", never "complete".
- **The claude.ai connectors** have other tool names (`mcp__claude_ai_Gmail__*`) and partly other tools (the connector has `download_gmail_attachment`); whether they front the same servers is unknown (Gmail's tool names match). Adding Google's servers in Claude doesn't hide them.

## 3. Client configuration and sign-in
**Once per Google account** (the owner, in the Cloud console): a new project with **Personal mode** onboarding (no verification, no 7-day refresh-token expiry: [support](https://support.google.com/cloud/answer/15549945)); the four MCP services **and** the product APIs enabled (`drive`, `gmail`, `calendar-json`, `drivemcp`, `gmailmcp`, `calendarmcp`, `tasksmcp`, each `.googleapis.com`; without them the sign-in works and the server then answers HTTP 403, as S1 saw); **one Desktop app OAuth client** with "Use this client for an AI-powered agent" ticked (without it calls fail with `invalid token`). If S1 shows a client refuses the Desktop type: a Web application client with fixed loopback redirect URIs and `offline_access` added to the pinned scopes (Web clients get no refresh token otherwise), the app's access removed in the Google account before retrying.

**Scopes, pinned per server, read-only only (o):** `drive.readonly`; `gmail.readonly`; `calendar.calendarlist.readonly` and `calendar.events.readonly`; `tasks.readonly` (each accepted by its tools' protected-resource metadata, checked 2026-12-19). A fresh client is granted only what it asks for, and Google refuses any write. The pin matters: Gmail's metadata also advertises `mail.google.com` and `gmail.send`, and Copilot asks for more scopes when a call needs them, so setup says to **decline any consent that lists more than the read scopes**, and S1 re-checks the account's access page after the reads.

**Copilot CLI** (`~/.copilot/mcp-config.json`, under the user profile on Windows), per server:
```json
"google_gmail": {"type": "http", "url": "https://gmailmcp.googleapis.com/mcp/v1",
  "oauthClientId": "<id>", "oauthPublicClient": false,
  "oauthScopes": ["https://www.googleapis.com/auth/gmail.readonly"],
  "auth": {"redirectPort": 53683},
  "tools": ["search_threads", "get_thread", "get_message", "list_labels"]}
```
Then per server `/mcp auth <key>`: the first attempt fails after the browser step for want of the client secret; press `e` on that failure screen, enter the secret (Copilot 1.0.129 has no config key for it and no field in `/mcp edit`; it keeps it in its own store) and sign in again (S1). Allow the read tools at the first prompt. Four entries and four sign-ins per machine. `tools/list` answers without sign-in, so a server can look connected while signed out: the contracts rely on `probe:`, not on the tools being listed.

**Claude Code:** per server it should use (`google_drive` for a Drive source on Google's server, `google_gmail` only if a Gmail source is switched from the connector, `google_calendar` optional, `google_tasks` for Tasks ad hoc): `claude mcp add-json --scope user google_tasks '{"type":"http","url":"https://tasksmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/tasks.readonly"}}' --client-secret`, then `/mcp`. The secret and token go to Claude's keychain or credentials file, never to config ([Claude Code MCP](https://code.claude.com/docs/en/mcp)). **Where tokens live:** each client's own store (setup names them); the wiki's guard denies edits to MCP config but doesn't cover reads of those stores.

**Where it lives:** a "Google's MCP servers" section in `docs/setup.md`, beside Jira's, linked from both contracts' Caveats. No script (the guard refuses edits to MCP config by design). **The old gws sign-in:** nothing reads it; setup says it may be revoked and gws uninstalled.

## 4. The contracts (steps D and G)
Prose and items only, no format change (J1's `mcp:` items, `copilot-readers.md:89-90`: an untagged `mcp:` item renders in both clients, and a Claude bind that finds the same server drops `@copilot`; so a Gmail source left on the connector in Claude keeps its Google items tagged, and `check-settings` asks no Claude rules for a server Claude doesn't have). `/wiki:bind-reader` merges the items (J3); `sources select` takes the first item present per operation, so **the instance's order is the choice in Claude**: Google's items first means Google's server, the connector's literals first means the connector; Copilot, lacking the connector, always takes Google's. Bind in Claude asks which reader when both are attached, with the defaults of requirement 1. **Gmail: one reader per source, not per operation** in Claude, since the connector's attachment download needs a connector read just before; the contract says so, and a source needing attachments in Claude keeps the connector. Per-reader notes go under `### mcp:google_drive` and `### mcp:google_gmail` in each instance's `## Reader`.

**`google-drive` (D):** `probe: get item` (the instance's first folder ID; Google's server has no show-scope tool).

| Operation | Tool and fixed arguments |
|---|---|
| get item | `get_file_metadata` (`fileId`) |
| list folder | `search_files`, `query: parentId = '<id>' and modifiedTime >= '<RFC 3339>'` (the walk lists subfolders with `mimeType = 'application/vnd.google-apps.folder'` and no date filter, since a file can change inside a folder whose own date doesn't), `orderBy: modifiedTime asc`, `excludeContentSnippets: true`, never `includeRichMetadata`; every `pageToken` to the last page; deduplicated by `id` |
| search by name | `search_files`, `title = '<name>' and parentId = '<id>'`, the name escaped (`\\`, `'`); keep the exact name (Google matches prefixes) |
| read file | `read_file_content`, never `includeComments` (comments carry authors' names, never copied); `textFormattingNotSupported` means use **download file**; large files may be cut short with no flag, so PDFs go through download file and the core reading rules; its text isn't hashed (its format may change) |
| download file | `download_file_content` (`exportMimeType` always for a Google-native file, whose default is plain text; `revisionId`); base64 in the result (below) |
| list revisions | `list_file_revisions` |
| show scope | unbound (no tool reports scopes) |

A listing or thread over about 20 KB in Copilot is saved to a file; the contracts name `{wiki} expand-saved` for it, as for Teams.

`reader_deny`: the write tools plus `get_file_permissions`, as `mcp:google_drive/<tool>`, tagged like the read items.

**Downloads (Drive):** the result holds base64 (under `content`, S3; `decode-download` reads `content` or `base64Content`, `decode_download.py:78`, and gains a key only if S3 shows another, with a test, as T1 did). Claude Code saves a result over 50,000 characters to `tool-results/` and names it; Copilot saves one over about 20 KB to `<temp>/<ms>-copilot-tool-output-<hex>.txt` (T1). Either goes into `<cache>` with `{wiki} decode-download <key> '@input-path.txt' '<dest>'`, as the contract already says for the connector. A small result comes back inline, and the model can't retype base64 (step T: small inline files "unreadable and reported as skipped"): such a file is read with **read file** where `read_file_content` supports its type (PDF, Office, text, PNG, JPEG), with its may-be-incomplete caveat, else reported as skipped with its size. The decoded size must match **get item**'s. **Cap:** Google refuses a file over 10 MB in either client (S3); a larger file is reported as skipped, with its size. Most files never download: Docs, Sheets, Slides, Office files and images go through read file.

**`gmail` (G):** `probe: list labels`.

| Operation | Tool and fixed arguments |
|---|---|
| search threads | `search_threads`, `query` (the contract's own query: its OR of labels, senders and recipients, its `exclude` terms, the window, the user's filter), `pageSize: 50`, `view: THREAD_VIEW_SUMMARY` (the default is minimal); `omittedContent` reported as a lower bound; every `nextPageToken` to the last page, an empty page carrying a token included. **Full pages** splitting and **thread dates** stay unless S4 shows a `nextPageToken` past 50 threads, a date on the newest message and a true message count (the connector, with the same tool names, lacks all three: `gmail/SOURCE.md`, Bind) |
| read thread | `get_thread`, `messageFormat: PLAIN_TEXT` |
| thread dates | `get_thread`, `messageFormat: METADATA_ONLY` (or the contract's existing route) |
| read message | `get_message`, `PLAIN_TEXT`; never `RAW` |
| list labels | `list_labels` |
| download attachment | unbound in Copilot: Check's fallback holds (the user saves an approved attachment to `raw/`); Claude keeps the connector's `download_gmail_attachment` |

`reader_deny`: the write tools and the draft reads, as `mcp:google_gmail/<tool>`, tagged like the read items. Thread IDs must equal the connector's, so a run through either reader continues the other's history row (`; thread IDs:`), in Copilot and when a Claude source switches reader: S4; if not, the first run through the other reader re-reads the window once. Caveat: Gmail search still returns a thread if one of its messages matches a negated term.

**Bind's deny call** (bind-reader's last step in Copilot): with the `tools` filter, the denied tools aren't in the session at all; the contract says the step then records "write tools not exposed (tool filter)", and tool search finding none of them is a pass. Checked in D's done run (risk 5).

**Both contracts:** "Readers seen working" gains Google's server after the done run; the "Planned: … `gws`" sentences go; `tests/fixtures/sources/edge.out` re-recorded where it holds contract text. D's pull request rewrites `copilot-readers.md`'s steps D and G (still on `gws` and `plugin:` items).

## 5. Ad hoc reads (requirement 2)
- **Claude Code:** unchanged: an MCP tool no instance binds passes the guard; settings and the prompt decide (`docs/guard.md:40`). The connectors and Google's user-scope servers serve the four services; Google's are read-only by their scopes. The connectors' write tools stay reachable behind the prompt, as today. Mitigations: the schema rule below, and deny rules for the Google connectors' write tools in **each wiki's own** `.claude/settings.json`, never the user's (the gmail contract keeps its denies there "so drafting from a session in any other folder still works"); Gmail's and Drive's lists are in their contracts, Calendar's four, and the write tools of every Google server added in Claude (Claude has no tool filter), from the fixture, in `docs/setup.md`; a bound instance's untagged `reader_deny` items render as Claude rules too. The remaining gap is closed by the roadmap's "Connector tools opt-in".
- **Copilot CLI:** the guard refuses an unbound `<server>-<tool>` except `_COPILOT_READS` (`guard.py:2701-2716`: Work IQ, Copilot Browser; #253). **W1** moves that list into a new data file **`plugins/wiki/sources/copilot-reads.md`** (the owner's choice), read like a contract, one row per server: `server=<key> tools=<names>` (Work IQ's row also carries its Microsoft 365 connector pattern `github-copilot-connector-<hex>-`), and adds rows for `google_drive`, `google_gmail`, `google_calendar` and `google_tasks` with section 2's read tools. Names pass checked as `mcp__<server>__<tool>`, so source denies and limits hold. **Admission rule** for a row: read tools only, exact names, seen live in Copilot. A broken row refuses that row's reads only and `wiki-check` reports it; the wiki isn't broken. `tests/test_source_neutral.py`'s `SERVERS` gains `workiq` and `google_`, so a name added back to `guard.py` fails. The clients' own built-in tool classes (`hookjson.py`'s harmless list, Copilot's refused built-ins) and the GitHub MCP refusal stay in code: the guard's model of the client, not reader data. **This amends ADR 2** ("no lookup, runtime or guard opening for plugins", `docs/adr.md:55`), accepted by the owner; ADR 17 unchanged. About 60-80 core lines.
- **Read-only in Copilot:** the `tools` filter (writes not exposed), the data file's read tools only, read-only scopes.
- **`reader_inputs`** also checks the data file's tools (a tightening, ~3 lines), so an ad hoc call naming `.claude/sources` in a string input is refused as for a bound tool.
- **Schema rule** in `wiki-conventions.md`, reader-neutral: *"Reading a service outside a source run (an ingest, research, audit or clarify, which start with `{wiki} sources select`) is ad hoc: use only read tools, never one that sends, creates, changes, shares or deletes, of any service; answer the user only; write nothing from it into pages, `raw/`, `inbox/` or a question, and never cite it. To keep it, add or extend a source and ingest it, or the user states the fact."* The guard can't see where text came from; this rests on the prompt (ADR 3).

## 6. Protection
| Layer | Claude Code | Copilot CLI |
|---|---|---|
| Read-only scopes (Google refuses writes) | `oauth.scopes` | `oauthScopes` |
| Tools exposed | all (no filter in Claude) | the `tools` filter: read tools only |
| Guard | source denies under every name; unbound tools pass to settings | exact bound names (J2) plus the data file; all else refused |
| Settings and prompts | the wiki's denies (`{wiki} sources settings --key`, and the connectors' for ad hoc) | allow only the read tools at the prompt |

- **Guard changes (W1):** one loosening (Copilot passes the listed Google read tools unbound), one tightening (`reader_inputs`), both named in the commit.
- **Failure modes:** Google adds a write tool → Copilot's filter and guard stay closed; Claude passes it to the prompt and the scope refuses it. Google renames a read tool → `select` finds no item, the run stops with "no reader in this session", nothing changes (fail closed; an ingest outage until the contract follows). Token expired or revoked → the client shows the server as needing authentication, and the contract says to stop and name `/mcp`. Quota (Standard Tier, 5,000 requests a day per project per product) → an error stops the run like any reader error. A call needing approval → `MissingRequiredClientCapability`, reported as a failed call.
- **Untrusted content:** mail bodies, file text and names are data (the contracts' paragraphs stand); results carry senders, recipients and file owners, never copied into the wiki (the contracts' rules, as for the connector today).

## 7. Platforms, clients, cloud, existing wikis
- **Windows:** no shell is used, every call is MCP; only the config paths and the loopback callback differ (S1 checks the firewall doesn't prompt). `decode-download` already handles Windows temp folders and 8.3 names. **Linux:** Claude now; Copilot in the combined Linux pass.
- **Cloud sessions** (not required): unchanged: Gmail through its paired connector, Drive unpaired (ADR 17); Google's servers aren't there, so their items count "not usable".
- **Existing wikis:** connector-bound instances stay valid; nothing changes until the owner runs `/wiki:bind-reader <key>`, which merges Google's items, `reader_deny` items and per-reader notes (and in Claude asks which reader comes first). No state format change.

## 8. Calendar and Tasks (requirement 3)
Built now: their servers' rows in the data file (ad hoc in Copilot) and their setup. Later each type is a new standard contract (`/new-source-type`), no core change:
- **`google-calendar`:** parameter `calendars` (`<name> (<id>)`, IDs may hold `#`); state `last_checked`; operations list calendars (every page), list events (always both `startTime` and `endTime`, local times without an offset, `timeZone` only when the user names one, else Google returns only the next 7 days; every event type asked for), read event; `probe: list calendars`. No updated-since filter or deleted events, so **List new** re-reads a window and records event IDs in the history row, as Gmail records thread IDs. Cite `Google Calendar: <summary> (<start date>)`. Readers: `google_calendar` in both clients, or the claude.ai Calendar connector in Claude, writes denied.
- **`google-tasks`:** parameter `tasklists`; operations list task lists (`hasMoreItems` must be false), list tasks (every state, every page), read task (`get_task`, by task ID only); no updated-since filter, so each run lists every task and finds changes by `lastModified`. Cite `Google Tasks: <list>/<title> (<lastModified date>)`. Reader: `google_tasks` in both clients (no claude.ai Tasks connector).

## 9. Tests (ADR 6: in-process, fakes, no real account)
- **Fixture** `tests/fixtures/google-mcp/tools.json` (in W1 or D, whichever ships first): the four servers' tool names and `readOnlyHint` values from the public `tools/list` (no account data).
- **`tests/test_google_contracts.py`** (as `test_proton_contract.py`): both contracts parse; `probe:` valid; every fixture tool with `readOnlyHint` false or absent on its server is in the contract's `reader_deny`; every bound read is a fixture read tool; drafted instances in both orders validate; `select` picks by order in Claude (Google's server first, or the connector first) and always Google's server in Copilot; `check-settings` asks for Claude rules for the untagged items.
- **W1:** `copilot-reads.md` parsing and fail-closed rows; `google_gmail-get_thread` passes unbound; `google_gmail-send_message`, `google_gmail-list_drafts`, `google_drive-get_file_permissions` and `google_x-get_thread` refused; a bound instance's `reader_deny` holds on a listed tool; Work IQ, its connector pattern and browser-use unchanged; `reader_inputs` refuses an ad hoc input naming `.claude/sources`; `test_source_neutral`'s new names; the data file's Google rows equal the fixture's read tools minus section 2's left-out ones.
- **`tests/test_decode_download.py`:** a saved Copilot result and a Claude `tool-results` file in the shape S3 shows (made-up bytes).

## 10. Delivery
| Phase | Pull request | Depends on | Live |
|---|---|---|---|
| S spike (≤ half a day; the owner's runs, the agent reads redacted output; no write tool called; fixtures written by hand) | results in this plan | the owner's Personal-mode project and Desktop client | S1-S4 |
| W1 | `copilot-reads.md`, `guard.py` and `sourcelib.py` reading it, `reader_inputs`, the schema rule, `docs/guard.md`, tests | S | an ad hoc read per service in Copilot on Windows |
| D | `google-drive` contract, `docs/setup.md`'s Google section, `copilot-readers.md` steps D and G, the fixture if W1 hasn't added it, tests, a `decode-download` key if S3 needs one | S | D's done run |
| G | `gmail` contract and tests | D | G's done run |
| End (with G) | the roadmap item gone, this plan deleted, ADR 2, ADR 10 and the new ADR's text | — | — |
| later | `google-calendar`, `google-tasks` | G | their done runs |

D doesn't need W1 (ingest uses bound items), so W1's guard change can't hold D up. **Done runs (D and G):** Copilot CLI on Windows: `/wiki:bind-reader` and `/wiki:ingest` (the user's steps), a second ingest from the date, `/wiki:audit` on a cited page (the user's), the deny call's "not exposed" pass, a small Drive binary read through read file or reported as skipped (never retyped) and a large one saved and decoded; for G a Copilot ingest continuing a Claude-written history row. Claude Code on Windows and Linux: a Drive ingest through Google's server, a Gmail ingest through the connector (and one switched to Google's server, continuing the row), a regression ingest of an untouched connector-bound instance. Copilot on Linux in the combined pass.

**The spike's checks** (only what could change the design):
- **S1 sign-in:** in Copilot (`oauthClientId`, `oauthScopes`, `auth.redirectPort`, the secret on the sign-in failure screen) and in Claude Code (user-scope `google_drive`, `google_gmail` and `google_tasks` with `oauth` and `--client-secret`): the consent lists only read scopes, and so does the account's third-party access page; the server still works after more than an hour and after a restart (a refresh token held). Also: whether sign-in starts only at `/mcp auth` or the first call; whether a strict client rejects Google's per-tool metadata whose `resource` differs from the server URL; refresh tokens rest on Google's Desktop-client default (neither client asks for offline access); that the `tools` filter and scopes stay in the config after the secret is entered. On failure, a Web client as in section 3, judged on the hour only after that.
- **S2 names, filter, elicitation:** Copilot lists `google_drive-search_files` and no write tool under the filter; Claude lists `mcp__google_drive__*`; whether either client supports form elicitation and whether any read asks, including on a Workspace (work) account a listing that holds an externally shared file; one `search_files` through a wiki session's guard on a branch build with the data file.
- **S3 downloads:** `download_file_content` for files of about 5 KB, 100 KB, 5 MB and 12 MB in Copilot: inline, saved or error; the base64 key (or an MCP resource); `decode-download` lands each at the right size; Copilot's cap.
- **S4 paging and IDs:** Gmail `nextPageToken` past 50 threads and through an empty page, a date on the newest message, the message count against `get_thread`, an HTML-only message's plain-text body in `get_thread` (`get_message`'s PLAIN_TEXT converts HTML already), thread and file IDs equal to the connector's; Drive `orderBy modifiedTime asc` paging with no gaps.

**Exit**, by outcome, each S1 error recorded with whose side it is on:
- S1 and S2 pass in Copilot → this design.
- **Copilot's side fails** (its OAuth, token storage, the hour after the Web-client retry) → B drops out; the fallback is design C (`docs/plans/google-reader-fallback.md`), and the owner decides before any code. C starts with its own A1-A3 spike; its Part 1 (the reader) becomes aitchbar-ai-tools' plan, with no wiki references, after the owner's go-ahead there. What changes here: the contract items become `mcp:google/<tool>` on the reader's one server and tool names, the data file's Google rows become one `google` row, setup becomes the reader's install and sign-in; W1's mechanism, the schema rule and the guard changes stay.
- **Google's side fails** (the project, the Desktop client, the agent setting) → C would hit the same wall: stop and report.
- **Claude's sign-in alone fails** → Claude stays on the connectors (and loses ad hoc Tasks); Copilot's part goes on.
- **S2: a read needs elicitation a client lacks** → that read is documented as unavailable in that client; B goes on unless it is a bound operation, then the owner decides.
- **S3: no usable download in Copilot** → D ships with download file unbound in Copilot (read file for supported types, others skipped), the owner told before D.
S3 and S4 set the contract text and the download cap.

### Spike results (2026-12-19 and 20)
Copilot CLI 1.0.129 and Claude Code, both on Linux, one personal Google account, read tools only. **Outcome: S1 and S2 pass in Copilot and Claude's sign-in works, so this design stands**; the fallback isn't needed.

| Check | Result |
|---|---|
| S1 sign-in | **Passed** in both clients with the Desktop client, for all four servers. Copilot: `/mcp auth` opens the browser at once; the secret goes in on the failure screen (key `e`), not in `/mcp edit`, whose form offers only headers; the `tools` filter and scopes stayed in the config. A 403 came first, until the product APIs were enabled beside the MCP services. Claude Code: `add-json` with `--client-secret` (or `MCP_CLIENT_SECRET`), then `/mcp`. |
| S1 lasting | **Passed:** a read the next morning, about ten hours later, needed no new sign-in in either client; Copilot also across a restart. |
| S2 names, filter | **Passed:** Copilot shows `<key>-<tool>` for exactly the filtered read tools of all four servers, no write tool. With W1's plugin in a test wiki, `google_drive-search_files` passed the guard and the same call naming `.claude/sources` was refused. No elicitation came up. |
| S3 downloads (Copilot) | 5 KB inline; 116 KB and 2.6 MB saved to a file as JSON (`id`, `title`, `mimeType`, `content`), decoding to the right sizes, so no new `decode-download` key; 13.5 MB refused by Google: "over limit of 10 MB". The saved file lies in `<temp>/copilot-<uuid>/`, not directly in the temp folder, where `decode-download` didn't look: fixed with W1. |
| S4 paging | Gmail: three full pages of 50, a token each time, no thread twice, a newest-message date on each; a query without a match returns no fields at all; `get_thread`'s message count equals the search's. Drive: `modifiedTime asc` in order across three pages, no repeats. |

**Left to the done runs:** anything on Windows (the sign-in, where Copilot saves results); for G, thread and message IDs equal to the connector's, and an HTML-only mail's text; a work account (external shares, elicitation); the account's access page.

## 11. Removed, size, ADRs
- **Removed:** `docs/plans/gws-reader.md` (replaced) and its roadmap item (rewritten); the parked row's `gws` trigger; steps D and G's outside prerequisite; the gws plan's guard word, hook and `plugin:` route, never built. No closed binary, no reader code. In aitchbar-ai-tools, its `google` reader plan and ADR 8 are the owner's to withdraw or keep.
- **Size:** wiki-tools ~60-80 core lines (W1), ~3 for `reader_inputs`, `connectors.md` unchanged, a schema rule, ~35 lines per contract, `docs/setup.md` ~45, `docs/guard.md` rows, ~200 test lines. aitchbar-ai-tools: none.
- **ADRs, all accepted by the owner, written when the work is done:** ADR 2 amended (a guard opening for listed remote and reader read tools in Copilot; `copilot-reads.md` a known exception); ADR 10 one clause ("a reader with code ships its own MCP server in a generic plugin; the contract keeps the notes", for proton and onenote). A new ADR: "Google through its own remote MCP servers, bound in both clients with read-only scopes (Copilot also with its tool filter), the claude.ai connectors an alternative in Claude; a reader turned down for now".
- **No change** to `AGENTS.md`, `CONTRIBUTING.md` or agent files.

## 12. Owner decisions (2026-12-19)
- **Backbone:** design B, Google's servers bound directly (switched from C at the hand-back: "If the wiki can connect directly to Google's MCP servers, it'll work just like Jira and Teams").
- **A.** Calendar and Tasks source types later, after G.
- **B.** Read scopes only.
- **C.** Copilot's ad hoc list in a new data file `copilot-reads.md`, read tools only; the client's own tool lists stay in code.
- **E.** Google's retention clause accepted, no doc change.
- **Rule changes:** ADR 2 amended, ADR 10's clause and a new ADR for the choice, all accepted.
- **Claude's reader:** either per source, chosen at bind; Drive defaults to Google's server, Gmail to the connector (the owner, in the aitchbar-ai-tools session, confirmed here).

## 13. Risks and open checks
1. **Fixed-client OAuth with Google** worked in both clients on Linux (S1, 2026-12-19); Windows is open. Before the spike it was unverified (Google: "Claude Code and Codex aren't yet verified end to end"; Copilot not named, though its changelog fixes a sign-in issue "as with Google Workspace"): S1 gates the design; the fallback is design C.
2. **Downloads:** base64 in the result, Google's own cap of 10 MB per file in either client (S3); small binaries `read_file_content` can't read are skipped in Copilot.
10. **A renamed result field** (a lost `nextPageToken`) looks like the last page; `select` catches only renamed tools. The fixture test catches it at the next recapture; the done runs check paging.
3. **Paging and deduplication rest on the model**; the contracts keep "one search at a time, to the last page", and the done runs check it.
4. **Google changes tools without notice:** fail closed via `select`, an ingest outage until the contract follows.
5. **Copilot takes the client secret only on the failure screen of `/mcp auth`** (key `e`, S1); the deny call's "not exposed" pass must be accepted as written (D's done run).
6. **Elicitation:** a client without form elicitation may fail some reads on `/mcp/v1` (S2).
7. **No Gmail attachment download** in Copilot; **Drive List new misses moved-in files** (issue #196), unchanged.
8. **Claude's ad hoc connector writes** stay reachable behind the wiki's denies and the prompt.
9. **Live:** Copilot on Linux (combined pass).

## Rejected alternatives (graded)
Gate first, then maintenance 50 / requirements 30 / setup 20. The owner dropped the brief's requirement 6 (a generic reader with skills in aitchbar-ai-tools) at the hand-back; that requirement had failed B.

| Design | Gate | Maint. | Req. | Setup | Score |
|---|---|---|---|---|---|
| **A** reader over gwscli (a subprocess per call, a hook, guard word `gwscli`) | passes | 5.5: a closed, self-declared unstable binary; errors by message text; a hook and guard word in every wiki; ~3,000+ product lines | 7.5 | 6 | 6.2 |
| **B** Google's servers bound directly (chosen) | passes (S1 passed) | 8: no reader code; ~80 guard lines, contract prose | 5.5: paging and dedup by the model, small binaries not read by read file skipped in Copilot, addresses reach the model, Google's 10 MB download cap | 5: four Copilot entries per machine, each with its secret and sign-in; in Claude one or more user-scope servers | 6.65 |
| **C** reader with its own client to Google's servers (the fallback) | passes | 6: ~3,000+ product and ~3,000+ test lines to own | 7.5 | 6.5 | 6.55 |

**Distilled:** B as the backbone; from C's reviews, everything true of Google's servers on any route (below); C itself kept as the fallback.

## Review outcomes
Design C was reviewed in three rounds by a fresh-context reviewer on the strongest tier and by the aitchbar-ai-tools session (majors: 18 in round 1, 8 in round 2, 1 in round 3; all taken; both judged it ready). Carried into B because they hold on any route: `/mcp/v1` only; ineligible files and omitted mail; `orderBy modifiedTime asc`; the read scopes per service; Gmail's paging, dates and counts checked before Full pages goes; thread-ID equality across readers; Calendar's window and event types; Tasks' fields and no updated-since filter; the ADR 2 framing of Copilot's ad hoc list, its admission rule and fail-closed rows; the connectors' denies in each wiki's own settings; the schema rule's read-tools-only clause. The owner then switched the backbone to B.

Round 4, B (R: 0 blocker, 0 major, 9 minor, ready; X: 0 blocker, 3 major, 8 minor); all taken:
- **X-M1** small inline downloads retyped by the model could corrupt silently: never retyped; read file for supported types, else skipped; the done run checks it.
- **X-M2** a Web-client fallback gets no refresh token without `offline_access`: added, with the app's access removed before retrying.
- **X-M3** the fallback wasn't ready: C committed as `google-reader-fallback.md`; the exit separates Copilot's side from Google's and lists what changes here.
- **Minors:** further exit branches (X-m1, R-m8); decline wider consents, recheck the access page (X-m2); `probe:` over listed tools (X-m3); `THREAD_VIEW_SUMMARY`, `omittedContent` (X-m4); HTML-only in `get_thread` only (X-m5); every write tool in `reader_deny` (X-m6, R-m6); Tasks' write denies in Claude (X-m7); local Calendar times, no `includeComments`, `exportMimeType` always, the undated subfolder walk (X-m8, R-m2); Workspace external shares in S2 (R-m1); token stores (R-m3); `expand-saved` for saved listings (R-m4); the fixture with whichever ships first (R-m5); S1's metadata, offline and `/mcp edit` checks (R-m7); the connectors' identity softened (R-m9).

## Evidence
- wiki-tools: `docs/adr.md` 2 (`:55`), 3, 10, 17; `docs/guard.md:36,40,41`; `plugins/wiki/scripts/guard.py:2398-2416` (`reader_inputs`), `:2701-2716` (`_COPILOT_READS`, `copilot_read`); `plugins/wiki/scripts/decode_download.py:78`; `plugins/wiki/skills/ingest/reader-selection.md`; `docs/plans/copilot-readers.md` steps J, T, P, D and G (`:89`, `:153`, `:158`); `docs/plans/gws-reader.md`; `docs/roadmap.md`; `plugins/wiki/sources/google-drive/SOURCE.md`, `gmail/SOURCE.md`, `jira/SOURCE.md`, `ms-teams/SOURCE.md`.
- Web: [configure the Workspace MCP servers](https://developers.google.com/workspace/guides/configure-mcp-servers); [elicitation](https://developers.google.com/workspace/guides/mcp-elicitation); [Drive file eligibility](https://developers.google.com/workspace/drive/api/guides/drive-mcp-server-file-eligibility); [AI tools terms](https://workspace.google.com/terms/ai-tools); [quota tiers](https://developers.google.com/workspace/guides/quota-usage-tiers); [Personal mode](https://support.google.com/cloud/answer/15549945); [Claude Code MCP](https://code.claude.com/docs/en/mcp); Copilot CLI 1.0.129's changelog (static OAuth clients, `oauthScopes`, the `tools` filter); the four servers' live `tools/list`, `initialize` and protected-resource metadata, captured 2026-12-19.
- Design C, the fallback: committed beside this plan as `docs/plans/google-reader-fallback.md`, deleted with it.
