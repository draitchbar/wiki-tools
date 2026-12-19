# Fallback design: Google Drive and Gmail through a `google` reader plugin (design C)

Status: **fallback, not planned.** Design C of [google-mcp.md](google-mcp.md), reviewed in three rounds (2026-12-19) by a fresh-context reviewer and the aitchbar-ai-tools session, both judging it ready; the owner then chose design B, binding Google's servers directly. It is picked up only if google-mcp.md's spike shows Copilot's side can't sign in to Google's servers (that plan's section 10, "Exit"), and then only on the owner's go-ahead: Part 1 becomes aitchbar-ai-tools' own plan, with no wiki references, and starts with its own spike (A1-A3). Deleted together with google-mcp.md. The text below is as reviewed; its owner decisions (section 13) were taken for C and carry over where B took the same ones. Two parts: **Part 1**, a generic read-only reader plugin `google` in aitchbar-ai-tools; **Part 2**, the wiki side here.

## Goal and requirements
Read Google Drive and Gmail into wikis through Google's official routes, in Claude Code and Copilot CLI, Linux and native Windows; and let a wiki session read Drive, Gmail, Calendar or Tasks ad hoc. Owner's answers (2026-12-19) marked (o), the coordinator's decisions (c):

1. **Sources (o):** `google-drive` and `gmail` bind and ingest through the reader in both clients on Windows and in Claude Code on Linux (step P's bar); Copilot CLI on Linux in the combined Linux pass. The claude.ai connectors stay allowed readers, alternatives per operation. (c) In Claude, Gmail ingests through the connector by default and the reader is its fallback (section 3: the connector's attachment download needs the connector's own reads); G's done run proves the fallback with the connector detached.
2. **Ad hoc reads (o):** in both clients the user may ask a wiki session to read any of the four services without a source. **Answer only:** nothing from it is written into pages or cited.
3. **Calendar and Tasks source types (o):** later, after G (decision A). This plan builds Drive and Gmail; Calendar and Tasks types follow with no rework (section 9).
4. **Read-only everywhere**, through guardrails (`docs/adr.md` 3).
5. **Backend (o, then c):** Google's official routes only; the community `gws` is out. Of Google's two routes, gwscli and the remote MCP servers it wraps, the reader speaks to the servers itself, gwscli the spike's fallback (section 1; owner decision D).
6. **The reader (o, in the reader repo):** generic, nothing wiki-specific, built as `onenote` and `proton` (an MCP server shipped by the plugin; aitchbar ADR 5: a versioned interface that only grows); all four services in its first complete version, one skill per service.
7. The repos' rules. **Grading (o):** gate first, then maintenance 50, requirements 30, setup 20.

## The design in ten lines
1. **One plugin `google`, one local MCP server `google`, 18 task-level read tools** over Drive, Gmail, Calendar and Tasks (`mcp__plugin_google_google__<tool>` in Claude, `google-<tool>` in Copilot); each tool is also a command of the reader's CLI, whose stdout is the tool's result (aitchbar ADR 5 and 13). No write tool, no sign-in tool.
2. **Backend: Google's remote Workspace MCP servers**, spoken to by the reader in stdlib Python with its own OAuth, as onenote speaks to Graph. gwscli wraps the same servers and is the spike's fallback behind one module.
3. **The reader owns** paging, deduplication, lenient shape checks, privacy filtering, input checking and escaping, and downloads decoded from base64 to disk below the cache.
4. **Read-only in three layers:** a fixed table of 15 remote read tools (the only names the reader sends, each checked for `readOnlyHint`); a reader-owned token with read scopes only, any write scope refused (decision B); Google refusing what the scopes don't allow.
5. **Sign-in:** a Personal-mode Cloud project (no 7-day expiry), a Desktop OAuth client, `signin` in the user's own terminal; the token stored as onenote stores its own.
6. **Wiki side, ingest:** contract text only, as `proton-files`: per operation a Claude literal and an `mcp:google/<tool> @copilot` item, in a fixed order per client. No guard word: nothing on `PATH` can write.
7. **Wiki side, ad hoc:** Copilot's guard lets the reader's 18 read tools through unbound, listed in a new data file `copilot-reads.md` (an amendment of ADR 2, decision C); `reader_inputs` checks them too; a schema rule makes ad hoc reads answer-only and read-only.
8. **Gmail attachments:** no official route has a download. The connector keeps it in Claude; in Copilot the user saves an attachment to `raw/` (the operation is optional).
9. **Calendar and Tasks:** reader tools and ad hoc reads now; source types later as contracts only.
10. **Delivery:** a spike run by the owner; P0 and R1 to R4 in aitchbar-ai-tools (installable only from R4); W1, D and G here.

---

## 1. The backend
**Key fact:** gwscli is a client of Google's remote MCP servers: each command wraps one remote tool, with schemas fetched at runtime ([gwscli guide](https://developers.google.com/workspace/guides/workspace-cli); [comparison](https://justin.poehnelt.com/posts/gws-vs-gwscli/)). Both routes run the same tools and gaps, with one possible exception: gwscli's download takes `--destinationPath` and `--acknowledgeAbuse`, which the remote `download_file_content` (inputs `fileId`, `exportMimeType`, `revisionId`) lacks, so gwscli may avoid a base64 size cap (spike A8).

| | Remote servers, own client (recommended) | gwscli backend |
|---|---|---|
| On the machine | Python stdlib and `uv` (already needed for onenote and proton) | a closed npm package (`UNLICENSED`) whose launcher downloads a binary; telemetry on by default |
| A write-capable program on `PATH` | none | `gwscli` itself: a PreToolUse hook (proton's: ~550 lines with its guard script) and a guard word `gwscli` in every wiki, with false positives; a read-only gwscli sign-in would make Google refuse its writes too |
| Errors | JSON-RPC, HTTP status and OAuth codes | every error exits 1; classified by message text |
| Token | the reader's own, read scopes only, storage known | storage undocumented; login merges scopes (`logout` first) |
| Speed | one HTTPS POST per call; the servers are stateless JSON (`StatelessServer`, no session id; captured 2026-12-19) | 250-420 ms per process for `--help`; the command list fetched every call |
| Who absorbs auth and protocol churn | us (OAuth and the client, ~600-650 lines) | Google |
| Google's terms ([AI tools terms](https://workspace.google.com/terms/ai-tools), [tools safety](https://developers.google.com/workspace/tools-safety)) | tools must "use a Google MCP", defined as "a model context protocol server, endpoint, or tool interface (such as Google Workspace CLI)" made available by Google: a client of those servers fits the plain reading | named |
| Hosts Google tested | Antigravity and claude.ai ("Claude Code and Codex aren't yet verified") | Google's own client |

Both backends sit behind one module (`svc_remote.py` or `svc_gwscli.py`); the interface, the wiki side and the tests' fake boundary don't change. **The spike decides** (section 11: A1-A3, then A4 and A8 as its exit says). Binding Google's servers directly in the wiki, with no reader (design B), fails requirement 6 and is graded below.

## 2. The reader (aitchbar-ai-tools; the summary P0 expands)
**Parts:** `scripts/google.py` (the CLI and core: config, token, scope gate, input checks, `out_dir` confinement, errors, privacy), `svc_drive.py`, `svc_gmail.py`, `svc_calendar.py`, `svc_tasks.py` (prefixed: a module named `calendar.py` on `sys.path` breaks `time.strptime`, `datetime.strptime`, `http.cookiejar` and `ssl`, tested by the reader session on Python 3.9 to 3.15; a test asserts no script shadows a standard module), `svc_remote.py` (JSON-RPC over HTTPS POST; `initialize` only if the spike shows it's needed; no capabilities declared; an elicitation request declined, the call failing with its message), `auth.py` (browser sign-in with PKCE, refresh, `write_secret` from onenote), `scripts/mcp_server.py` (onenote's, adapted: aitchbar ADR 16 cancel, progress, ping), `scripts/google.sh` and onenote's SessionStart header (aitchbar ADR 13: the reader is callable without MCP as `<py> -I -S -X utf8 google.py <command>`, each MCP tool being that command, its first text item the command's stdout; values passed as `--opt=value`, repeated options for arrays, as proton's `argv_for`; the CLI prints `signinCommand` too, so there is no parity exception). Skills `google:drive`, `google:gmail`, `google:calendar`, `google:tasks`, each saying it is the preferred route for reading its service and that it only reads. **No PreToolUse hook** (nothing on `PATH` to keep away).

**Network:** `https`, port 443, exactly `drivemcp|gmailmcp|calendarmcp|tasksmcp.googleapis.com` (`/mcp/v1` always, never `/mcp/v1self`, whose list and search tools "return only the subset of results accessible without approval": [elicitation](https://developers.google.com/workspace/guides/mcp-elicitation); a call needing approval fails with `MissingRequiredClientCapability`, which the reader reports as a failed call) and `oauth2.googleapis.com`; no redirects; one `http_request` (onenote's `_NoRedirect`), the test seam; 429, 5xx and network errors retried 3 times honouring `Retry-After` up to 30 s; a 401 refreshes the token once.

**The read table** (aitchbar ADR 4, amended: the Google reader's calls are POSTs of a fixed `tools/call` name table, not GET-only): Drive `search_files`, `get_file_metadata`, `read_file_content`, `download_file_content`, `list_file_revisions`; Gmail `search_threads`, `get_thread`, `get_message`, `list_labels`; Calendar `list_calendars`, `list_events`, `get_event`; Tasks `list_task_lists`, `list_tasks`, `get_task`. Left out: reads exposing people (`get_file_permissions`, `suggest_time`), drafts, filters. A test asserts no other name reaches the wire. At the first call per server, `tools/list` (it answers without sign-in) must show each table tool with `readOnlyHint: true` and the inputs the reader sends, or that service stops: "Google changed `<tool>`; the reader needs an update".

**Caller text** (aitchbar ADR 4: caller text reaches Google only checked): an ID that goes into a query string (`folder`, `parent`, `roots`) matches `[A-Za-z0-9_-]{1,256}` or the alias `root`; an ID sent in its own JSON field (file, thread, message, calendar, event, task list, task, revision) needs only a length limit (512) and no control characters (Calendar IDs hold `@`, `.` and `#`); Drive names are escaped (`\` and `'`) inside `title = '…'`. **Gmail's query** is built by the reader: each label quoted (`label:"…"`, a label holding `"` refused), each address and `exclude` term checked against a pattern, the caller's `query` sent as one group `(<query>)` after refusing unbalanced parentheses or double quotes (apostrophes are fine; a subject search passes the subject as one quoted phrase), so a raw `a OR b` can't escape its group; Calendar's `query` is free text in its own field; dates and times validated. Tests for each, including a query that tries to escape its group.

**Files:** `out_dir` is absolute or starts with `~/`, and after resolving links must lie strictly below `out_root`, else `~/.cache`, in the CLI and the MCP server alike (onenote's CLI is unconfined without `out_root`, `onenote.py:821-830`; this reader isn't), and never in the reader's state folder. `path` is relative; an absolute path, a drive letter, `..`, a backslash, control characters and Windows device names are refused, and the resolved target must still lie below `out_dir`. A Drive file ID used as a file name (`<id>.txt`) keeps the strict pattern `[A-Za-z0-9_-]{1,256}`. Files are written under a temporary name and renamed when complete, so a failed or cancelled call leaves no partial file. Downloads get a longer timeout than other calls (a 20 MB file is about 27 MB of base64 in one response). Tests for each, symlinks included.

**Results:** the live `tools/list` check also requires every output field the reader uses, at every level, in each table tool's published output schema (all but `download_file_content` publish one), so a renamed `nextPageToken` or `files` stops the service instead of reading as "last page" or "no results". Within that schema, lenient on absence, strict on type (Google: `{}` "represents zero matching items, not an error"): an absent list is empty, absent booleans and counts take defaults, only IDs inside returned items are mandatory; a wrong type or a missing ID fails the call: "the reply for `<tool>` changed; the reader needs review". A download with no content is always an error; `read_file_content` answering `textFormattingNotSupported` refuses, naming `drive-download`.

**Interface 1** (aitchbar ADR 5; pinned by `tests/google/mcp-tools.json` and `interface.golden`; **stable from R4**, so R1 to R3 aren't published: no marketplace entry until R4; no backend name in tools or fields but `status.backend`):

| Tool | Inputs | Remote | Result (no owners, editors, attendees or recipients unless asked) |
|---|---|---|---|
| `status` | — | token refresh, then one small authenticated read per granted service (short timeout, no long retries) | `{"interface":1,"backend","signedIn","services":{"drive","gmail","calendar","tasks"},"problems":{<service>: reason},"grantedScopes","write","signinCommand"}`; a service is true only when its read succeeded; `problems` says why not (no scope, not enabled, network); `write` true with the refusal when the token holds a write scope, as onenote's |
| `drive-get` | `id` | `get_file_metadata` | id, name, mimeType, parent, modifiedTime, size, trashed |
| `drive-list` | `folder`, `since?`, `folders_only?` | `search_files` `parentId = '<id>'` (+ modifiedTime, mimeType), `orderBy modifiedTime asc` (a file edited during paging moves towards the end, not to a page already read), `excludeContentSnippets`, all pages, deduped | files[], pages, `allPagesRead: true` |
| `drive-find` | `name`, `parent?`, `folders_only?` | `search_files` `title = '<escaped>'` | exact names only (Google matches prefixes) |
| `drive-changed` | `roots[]`, `since` | one paged query for every folder below the roots, then `'<root>' in ancestors and modifiedTime >= …` | files[] with paths built from the folder map (a null path where a parent folder isn't visible); a file under two roots once, at its first root; shortcuts listed as shortcuts, not followed; recently moved files may be missing; `allPagesRead` |
| `drive-read` | `id`, `out_dir?`, `comments?` | `get_file_metadata`, then `read_file_content` | id, name, mimeType, modifiedTime; with `out_dir`: the text written to `<out_dir>/<id>.txt`, path and chars; without: inline below 16,000 characters, else refused naming `out_dir`; `comments` as content, modified time, status (open or resolved) and replies, `authorName` dropped (Google also inlines comments in the text, names possibly included: A7); always `mayBeIncomplete: true` (Google warns large files may be cut; no flag says when) |
| `drive-download` | `id`, `out_dir`, `path`, `revision?`, `export_mime?`, `max_bytes?` | `get_file_metadata` (type and size: a file above `max_bytes` is refused before downloading), then `download_file_content`, base64 decoded to disk | saved (absolute path), bytes, mimeType. A Google-native file without `export_mime` is refused (Google would default to plain text). A single request: cancel waits for it (aitchbar ADR 16) |
| `drive-revisions` | `id` | `list_file_revisions` (no paging field) | id, modifiedTime, mimeType; no completeness claim |
| `gmail-labels` | — | `list_labels` | id, name, type, threads |
| `gmail-search` | `label[]`, `from[]`, `to[]`, `exclude[]`, `after?`, `before?`, `query?` | `search_threads` `THREAD_VIEW_SUMMARY`, pageSize 50, through empty pages that carry a token | threads [{id, subject, newest?, messages?}], `omittedAtLeast`, `allPagesRead`. **Semantics, fixed now:** OR within a field, AND across fields; `exclude` terms negated by the reader (Google still returns a thread if one of its messages matches, so another message may hold an excluded term); `query` ANDed as one group. `after` and `before` are UTC dates, `after` inclusive, `before` exclusive; sent as epoch seconds if A6 shows Google takes them, else as dates widened by a day each side, the result documented as possibly a day wider. `newest` and `messages` only if A6 shows Google gives them reliably |
| `gmail-thread` | `id`, `dates_only?`, `recipients?` | `get_thread` plain text | messages [{id, date, from, subject, body, bodyEmpty, attachments [{part, filename, mimeType}]}]; `bodyEmpty` true when Google gave no plain text (an HTML-only message, A6) |
| `gmail-message` | `id`, `recipients?` | `get_message` plain text | one message |
| `calendar-calendars` | — | `list_calendars`, all pages | id, summary, timeZone |
| `calendar-events` | `calendar`, `start`, `end` (both required, RFC 3339 with an offset, else refused; the reader converts to what Google takes, A6), `query?` | `list_events`, every event type requested, all pages | id, summary, start, end (all-day as dates), location, updated, status, eventType, recurringEventId |
| `calendar-event` | `calendar`, `id`, `attendees?` | `get_event` | as above plus description |
| `tasks-tasklists` | — | `list_task_lists` (`hasMoreItems` true fails the call) | id, title, lastModified |
| `tasks-list` | `tasklist?` (all lists when absent), `state?` (`open`, `completed`, `all`), `scheduled_from?`, `scheduled_to?` (inclusive dates) | `list_tasks`, all pages | id, taskListId, title, completed (boolean), scheduledDate, scheduledTime, deadlineDate, lastModified, parentTaskId, description (Google's names) |
| `tasks-task` | `id` | `get_task` | one task |

**Completeness:** listings say `allPagesRead`, never `complete`: Drive leaves out ineligible files (download-restricted, client-side encrypted, flagged as malware) with no count ([eligibility](https://developers.google.com/workspace/drive/api/guides/drive-mcp-server-file-eligibility)); Gmail leaves out spam, confidential, encrypted and suspicious mail (`omittedAtLeast`, a lower bound). A failed page, or more than 2,000, fails the call; never a partial list. `gmail-attachment` is not in interface 1 (no remote tool); growth if Google adds one.

**Sign-in and scope gate.** `config.json` in the reader's state folder (`%LOCALAPPDATA%\google-reader`, else `$XDG_CONFIG_HOME/google-reader` or `~/.config/google-reader`): `client_id`, `client_secret`, `out_root?`. `signout` revokes the token at Google and deletes the local token even if the revoke call fails (onenote's only deletes it). `signin` (refused inside a client session, as onenote's `export-refresh`; over SSH it needs the loopback port forwarded): PKCE S256, loopback on a free port, `access_type=offline`, `prompt=consent`, no `include_granted_scopes`; the five read scopes `drive.readonly`, `gmail.readonly`, `calendar.calendarlist.readonly`, `calendar.events.readonly`, `tasks.readonly` (`--services` narrows; each accepted by its tools' protected-resource metadata, checked 2026-12-19). **Gate (decision B):** a token with any other scope but `openid`/`email`/`profile` is refused, as onenote's `assert_read_only`; a service without its read scope refuses only its own tools. *Alternative keeping the 2026-12-04 decision (superset accepted):* accept and report `write: true`; read-only then rests on the read table alone.

## 3. Wiki side, ingest: the contracts (steps D and G)
No core change. As `proton-files`: a Claude literal `mcp__plugin_google_google__<tool>` and `mcp:google/<tool> @copilot` per operation, merged by `/wiki:bind-reader` in each client (J3); the connector's `reader_deny` stays; nothing denied for the plugin ("deny any it shows"); `reader_inputs` checks `out_dir`. **Order, fixed in each contract's `## Bind`** (`select` takes the first item present per operation, `skills/ingest/reader-selection.md`):
- **Gmail in Claude: connector first** for every operation, the plugin's literal second: the reader is Claude's fallback, used only where the connector isn't attached (requirement 1's (c) note; accepted with the design). The connector's **download attachment** needs the connector's own attachment ID from a connector read just before (`gmail/SOURCE.md`, Bind), so its reads must be the connector's. **Copilot:** the plugin's items.
- **Drive in Claude: plugin first**, the connector second: the plugin's downloads land in the cache (no `decode-download`), its listings are complete per page and its search is exact. **Copilot:** the plugin's items.

**`google-drive` (D):** `probe: show scope, get item` (a connector binding, with no show scope, probes with get item).

| Operation | Tool | Fixed inputs |
|---|---|---|
| show scope (opt.) | `status` | Check: `services.drive` true; an `interface` other than 1 stops (the reader replaced its interface; aitchbar ADR 5) |
| get item (req.) | `drive-get` | id |
| list folder (req.) | `drive-list` | folder, `since: <last_checked>T00:00:00Z`; `folders_only` for the walk |
| search by name (rec.) | `drive-find` | name, parent |
| read file (req.) | `drive-read` | id, `out_dir: ~/.cache/wiki-sources/<wiki>/<key>/<folder path>`; then read `<id>.txt` |
| download file (req.) | `drive-download` | id, `out_dir: ~/.cache/wiki-sources/<wiki>/<key>`, `path: <folder path>/<path below>` |
| list revisions (opt.) | `drive-revisions` | id |

- `drive-changed` is not bound in D: it filters on `modifiedTime`, which misses files moved or copied into a folder (roadmap "List new by file IDs", issue #196), as `list folder` with `since` does today. That item decides later, possibly listing folders unfiltered and comparing IDs with `{wiki} file-snapshot`.
- In `## Bind` and Caveats only (ADR 10): this reader's text may be cut for large files (`mayBeIncomplete`), so PDFs go through **download file** and the core reading rules; Docs, Sheets, Slides and Office files through **read file** (Google renders them; no LibreOffice need). Listings leave out ineligible files without a count.
- Caveats: "Readers seen working" gains the plugin after D's done run; the "Planned: … `gws`" sentence goes. D's pull request also rewrites `docs/plans/copilot-readers.md`'s steps D and G (still on `gws`, `plugin:` items and `guard_words: gws`).

**`gmail` (G):** `probe: show scope, list labels`.

| Operation | Tool | Notes |
|---|---|---|
| show scope | `status` | `services.gmail` |
| search threads | `gmail-search` | the contract's whole query (its OR of labels, senders and recipients, its `exclude` terms, the user's filter) as `query`, the window as `after`; Resolve citation's subject search as `query`. **Full pages** and **thread dates** stay unless spike A6 confirms `nextPageToken` past 50 threads, a `newest` date and a true `messages` count for this reader |
| read thread | `gmail-thread` | plain text, attachments by part |
| thread dates | `gmail-thread` with `dates_only` | |
| list labels | `gmail-labels` | |
| read message | `gmail-message` | |
| download attachment | — | the connector's `download_gmail_attachment` in Claude (connector first, above); unbound in Copilot, where Check's fallback holds (the user saves an approved attachment to `raw/`) |

- Caveat: "complete" means every page read; the ingest report gives `omittedAtLeast`.
- Thread IDs must equal the connector's, so either reader continues the other's history row (`; thread IDs:`): spike A6; if not, the first run through the other reader re-reads the window once.
- `tests/fixtures/sources/edge.out` re-recorded where it holds contract text.

## 4. Wiki side, ad hoc reads (requirement 2)
- **Claude Code:** the plugin's tools pass the guard unbound; settings and the prompt decide (`docs/guard.md:40`); read-only by construction. The claude.ai connectors also pass unbound with their write tools, as today; mitigations: the schema rule below, the skills naming the plugin as the preferred route, and a setup step adding deny rules for the Google connectors' write tools to **each wiki's own** `.claude/settings.json`, never the user's (the gmail contract keeps its denies there "so drafting from a session in any other folder still works"): Gmail's and Drive's lists are in their contracts, Calendar's four (`create_event`, `update_event`, `delete_event`, `respond_to_event`) in `docs/setup.md`. Remaining gap, closed by the roadmap's "Connector tools opt-in".
- **Copilot CLI:** the guard refuses an unbound `<server>-<tool>` except `_COPILOT_READS` (`guard.py:2701-2716`: Work IQ, Copilot Browser; #253). W1 lets the reader's 18 names through, exact names only, checked as `mcp__google__<tool>` (source denies and limits hold); a tool later added to the reader stays refused until listed. **This amends ADR 2** ("no lookup, runtime or guard opening for plugins", `docs/adr.md:55`; `docs/roadmap.md:16`) **wherever the list lives**, and the option that truly keeps the rule (no Copilot ad hoc reads in wikis) fails requirement 2. **Decision C, where the list lives (the owner: the data file):** a new data file `plugins/wiki/sources/copilot-reads.md`, read like a contract, failing closed on a broken row, holding Work IQ's (with its connector pattern), browser-use's and google's rows; a broken row refuses that row's reads only and says so (`wiki-check` reports it), it doesn't break the wiki; `tests/test_source_neutral.py`'s `SERVERS` gains `workiq` and `google`, so a name added back to `guard.py` fails; ADR 2's known exceptions gain it. Not taken: a `copilot_reads:` key in `connectors.md` (it would also amend ADR 17, "the guard reads it only to deny", `docs/adr.md:236`), or one line in `guard.py` with an ADR 2 exception. **Admission rule for a row:** read tools only, exact names, seen live in Copilot. About 60-80 core lines (the connector regex becomes a row with a pattern; the table read on Copilot's unknown-tool path; parsing in `guard.py` and `sourcelib.py`; docstrings).
- **Dashed names:** `google-drive-get` reads as server `google`, tool `drive-get`, or server `google-drive`, tool `get`; `copilot_read` resolves by prefix, so a user's own Copilot server `google-drive` with a tool named like ours would pass. All such tools are reads of this reader's names; named, with a test that pins the resolution.
- **`reader_inputs`** also checks the listed ad hoc tools (a tightening, ~3 lines): an ad hoc `out_dir` naming `.claude/sources` is refused in Copilot as for a bound tool; the reader's `out_root` confines it in both clients.
- **Schema rule** in `wiki-conventions.md`, reader-neutral: *"Reading a service outside a source run (an ingest, research, audit or clarify, which start with `{wiki} sources select`) is ad hoc: use only read tools, never one that sends, creates, changes, shares or deletes, of any service; answer the user only; write nothing from it into pages, `raw/`, `inbox/` or a question, and never cite it. To keep it, add or extend a source and ingest it, or the user states the fact."* The guard can't see where text came from; this rests on the prompt (ADR 3).
- **Ad hoc downloads:** the skills' default `out_dir` is `~/.cache/google-reader/`, never below `wiki-sources/`; the wiki allows reads only below `~/.cache/wiki-sources/`, so reading such a file prompts. `drive-read` returns small texts inline (above), so most ad hoc questions take one call and no file.

## 5. Protection
| Layer | Where | Holds in |
|---|---|---|
| Read scopes only, any write scope refused (decision B) | reader `auth.py` | every session |
| Google refuses what the token's scopes don't allow | Google | everything, a stolen token too |
| Only the read table's names are sent; `readOnlyHint` checked live | reader | every session |
| Caller text checked and escaped | reader | every session |
| The local server lists only read tools; no sign-in tool | reader | every session |
| Copilot: exact names only (bound `mcp:` items, plus the ad hoc list) | wiki guard | wikis |
| `reader_inputs` on bound and ad hoc tools | wiki guard | wikis |
| The connectors' writes: `reader_deny`; the wiki's own denies for ad hoc | instances, guard, the wiki's settings | wikis |

- **Guard changes:** W1 loosens one rule (Copilot passes 18 unbound `google-*` read tools) and tightens one (`reader_inputs`), both named in its commit.
- **Failure modes:** reader not started (`uv` missing) → tools absent, `select` exits 4, nothing changes; signed out or expired → `status` `signedIn: false` with `signinCommand`, Check stops; a service not enabled or its scope missing → `services.<svc>` false, its tools refuse, named; Google changed a tool → that service stops, named; quota (Standard Tier, 5,000 requests a day per project per product) → error, state not moved; elicitation → declined, the call fails, named.
- **The token file:** the wiki guard doesn't cover reads (`docs/guard.md:36`); on Linux a Read could see the `600` file. Setup adds a user-level `Read(~/.config/google-reader/**)` deny (as for onenote). A leaked read-only token can only read. Named gap.
- **Untrusted content:** the server's `instructions` say mail, file text and names are data; plain text only, no HTML bodies or snippets; the contracts' data-not-instructions paragraphs stay.

## 6. Setup (per machine, once for both clients; the owner's steps)
1. Revoke the dead gws grant (myaccount.google.com, third-party access) and uninstall gws if wanted; nothing reads it.
2. Google Cloud console, **Personal mode** onboarding ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers); no verification, no 7-day expiry, [support](https://support.google.com/cloud/answer/15549945)): a new project, the four MCP services enabled, a **Desktop app** OAuth client with "Use this client for an AI-powered agent" ticked.
3. Write `config.json`; run `signin` in your own terminal (PowerShell 7 or bash); approve the read scopes.
4. Install `uv` and the plugin at user scope in each client; in Copilot allow each read tool at its first prompt.
5. Add the token-folder Read deny to the user's settings, and the Google connectors' write-tool denies to each wiki's own `.claude/settings.json`.
6. Ask for `status`: four services true, `write: false`.

## 7. Platforms, clients, cloud
Stdlib Python on both OSes (`urllib`, `ssl` with the OS store, `HTTPS_PROXY` honoured); one `.mcp.json` started by `uv`. Windows: Claude Code's server needs no bash; Copilot through PowerShell 7 uses the tools; DPAPI for the token. Linux: a `600` file. **Cloud sessions** (not required): no token there, so `select` picks the connector where paired (Gmail) and Drive reports "no reader in this session" (ADR 17); onenote's network-secret refresh (aitchbar ADR 6) ports later if wanted.

## 8. Existing wikis
Connector-bound instances stay valid and unchanged. Adding the reader is an optional `/wiki:bind-reader` per client (J3), in the order of section 3. No format change; no guard word, so no new false positives. In Copilot, after W1, ad hoc Google reads work in every wiki once the plugin is installed.

## 9. Calendar and Tasks (requirement 3)
Built now: the reader's six Calendar and Tasks tools, their scopes, skills and ad hoc names. Later each type is a new standard contract (`/new-source-type`), no core or reader change:
- **`google-calendar`:** parameter `calendars` (`<name> (<id>)`); state `last_checked`; operations list calendars, list events (a window), read event, show scope; `probe: show scope, list calendars`. No updated-since filter or deleted events on Google's side, so **List new** re-reads a window (`last_checked` − 30 days to a horizon) and records event IDs in the history row, as Gmail records thread IDs, or uses `file-snapshot` by id and `updated`. Cite `Google Calendar: <summary> (<start date>)`. Readers: the plugin, and the claude.ai Calendar connector in Claude with its writes denied.
- **`google-tasks`:** parameter `tasklists`; operations list task lists, list tasks (state all), read task (`tasks-task`); no updated-since filter on Google's side, so each run lists every task of the instance's lists and finds changes by `lastModified` (A6 checks it changes on completing or editing a task), or `file-snapshot`. Cite `Google Tasks: <list>/<title> (<lastModified date>)`. Reader: the plugin only.

## 10. Tests (fakes only)
- **aitchbar-ai-tools:** an in-process fake of the four endpoints and the token endpoint behind `http_request` (`tools/list` from public captures; `tools/call` per table tool from fixtures written by hand with made-up values, from the shapes the spike observed; `{}` empty answers; 401, 429, `MissingRequiredClientCapability`; empty pages with tokens; duplicates; base64; an elicitation to decline; schema drift); scope gate, token storage, the read table, host allowlist, input patterns and escaping, lenient results, paging, privacy, `out_dir`, cancel and progress, the CLI and MCP parity (ADR 5), no shadowed standard modules, `mcp-tools.json`, `interface.golden`; `tests/live-test.py` gains `google` (aitchbar ADR 15).
- **wiki-tools:** W1: the ad hoc list's parsing and fail-closed rows; `google-<tool>` unbound passes in Copilot, `google-send_message` and unknown names refused, the dashed-name resolution pinned, denies still apply; Work IQ and browser-use cases unchanged; `reader_inputs` refuses an ad hoc `out_dir` naming `.claude/sources`; `test_source_neutral`'s new names. D and G: `tests/test_google_contracts.py` after `test_proton_contract.py` (instances with both readers validate; `probe:`; `select` per client gives the order of section 3; Bind names only in Bind and Caveats).

## 11. Delivery
| Phase | Repo | Pull requests | Depends on | Live |
|---|---|---|---|---|
| S spike (≤ 1 day; a throwaway stdlib script in a git-ignored folder; the owner runs it, the agent reads redacted output, aitchbar ADR 9; the token deleted afterwards; no write tool called) | aitchbar | results in its plan; `tools/list` captures (public); `tools/call` fixtures written by hand from the observed shapes with made-up values, never redacted real captures (the repo is public) | the owner's Personal-mode project and Desktop client | A1-A8 |
| P0 plan | aitchbar | `docs/plans/google-reader.md` rewritten, standing alone; ADR 8 marked as replaced by the new plan (final text with R4, its ADR 11) | S | — |
| R1 core | aitchbar | CLI, `auth.py`, `svc_remote.py` (or `svc_gwscli.py`), `status`, server, header, README setup; not in the marketplace | P0 | — |
| R2 Drive, R3 Gmail | aitchbar | the tools | R1 each | — |
| R4 Calendar and Tasks | aitchbar | the tools; marketplace entry; interface 1 stable; ADR 8's text; README claims per ADR 15, `live-test.py` (run with `--ref <branch>` before merging, so the claim ships with R4) | R2, R3 | live claim: both clients on Windows, Claude on Linux |
| W1 | wiki-tools | the ad hoc list (decision C), `reader_inputs`, schema rule, `docs/guard.md`, tests | R4's `mcp-tools.json` | an ad hoc read per service in Copilot on Windows |
| D | wiki-tools | `google-drive` contract, `copilot-readers.md` steps D and G, tests | R4 | D's done run (below) |
| G | wiki-tools | `gmail` contract and tests | D | G's done run |
| later | wiki-tools | `google-calendar`, `google-tasks` (decision A) | G | their done runs |

**Done runs (D and G):** Claude Code on Windows and on Linux, Copilot CLI on Windows: `/wiki:bind-reader` and `/wiki:ingest` (the user's steps), a second ingest from the date, `/wiki:audit` on a cited page (the user's), the `select` order per client, a connector-bound instance still ingesting; for G also a Claude ingest with the connector detached (the reader as fallback) and a Copilot ingest continuing a Claude-written history row (thread-ID continuity); Copilot on Linux in the combined pass.

**The spike's checks** (only what could change the design): **A1** a Personal-mode Desktop client with loopback PKCE from a stdlib script gets a refresh token for exactly the five read scopes, and needs the agent tick (the error when it's off); **A2** `tools/call` works with our Bearer token on all four servers; whether `initialize` is needed; results as structured content or text; **A3** whether any read elicits on `/mcp/v1`; the error when a service isn't enabled; on a Workspace (work) account, a listing that includes an externally shared file (Google may require approval and fail the call); **A4** `download_file_content`'s result shape (no output schema is published) and the largest file it returns, against a **target of 20 MB** (owner may change it); **A5** error shapes (tool `isError`, JSON-RPC, HTTP 401/403/429, missing scope), latency per call; **A6** Gmail: `nextPageToken` on a search of more than 50 threads, a search past one page with no gaps, a date on the newest message in summary view, `messageCount` against `get_thread`, the time zone of `after:` and whether it takes epoch seconds, thread IDs equal to the connector's, an HTML-only message's `plaintextBody`; Tasks: `lastModified` changes when a task is completed or edited; Calendar: recurring events expanded or not, and whether `list_events` takes times with an offset or wants local times; **A7** Drive: `orderBy modifiedTime asc` paging with no gaps, owner fields present (to drop); **A8** (only when the exit calls for it, and with the owner's OK to install gwscli) gwscli with a read-only sign-in: the same download, its error text, token location, the native Windows binary. **Exit:** A1-A3 pass → the remote-server backend. If only A4 falls short, A8 runs and the owner chooses, with both numbers: keep the remote servers with a stated cap, files above it skipped with their size (recommended), or switch to gwscli. If A1-A3 fail, A8 decides: gwscli (its hook from proton's, the guard word `gwscli` and `forbidden_tools: Bash(gwscli *)` in both contracts come back, and the owner sees that before R1), or stop and report. A6's Gmail outcome sets the contract text whichever backend wins.

## 12. Removed, size, ADRs, rule changes
- **Removed:** `docs/plans/gws-reader.md` (replaced) and its roadmap item (rewritten); the parked row's `gws` trigger; the gws plan's guard word, W0 line, hook, `.env` walk and `@file` arguments, never built. On this route: `decode-download` for Drive, "read-only not verified", the LibreOffice need.
- **Size:** aitchbar ~3,000-3,800 product and prose lines (onenote alone is ~2,860 for one service: `onenote.py` 1,566, `mcp_server.py` 431, docs 638) and ~3,000-4,000 test lines (onenote's ~3,490 plus fixtures); A carries a similar total (its hook ~550 lines in place of OAuth and the client). wiki-tools ~60-80 core lines for W1 (data file) or 1 (code line), ~40 contract lines each, ~250 test lines, one schema rule, doc rows.
- **ADRs, accepted by the owner (written when the work is done):** wiki-tools ADR 2 amended (a guard opening for listed reader read tools in Copilot, and `copilot-reads.md` as a known exception); ADR 10 one clause ("a reader with code ships its own MCP server in a generic plugin; the contract keeps the notes"). aitchbar ADR 8 rewritten, ADR 4 (Google's layers: a fixed `tools/call` table of POSTs, checked caller text), its `AGENTS.md` read-only line gains `google`: the owner's there.
- **No change** to wiki-tools' `AGENTS.md`, `CONTRIBUTING.md` or agent files.

## 13. Owner decisions (2026-12-19, at the hand-back)
- **A.** Calendar and Tasks source types: **later**, after G, as contracts only (section 9).
- **B.** The reader's sign-in: **read scopes only**, any write scope refused; replaces the 2026-12-04 "superset accepted" (`gws-reader.md` decision 1).
- **C.** Copilot's ad hoc list: **a new data file** `plugins/wiki/sources/copilot-reads.md`, holding reader read tools only (Work IQ, Copilot Browser, google). The clients' own built-in tool classes (`hookjson.py`'s harmless list, Copilot's refused built-ins) and the refusal of GitHub's MCP tools stay in code: they are the guard's model of the client, not reader data. ADR 2 amended accordingly; ADR 17 unchanged.
- **D.** Backend: **the remote servers with the reader's own client**, gwscli the spike's fallback (with the owner's OK to install it).
- **E.** Google's retention clause 2(d): **accepted by the owner, no change to the docs.**
- **Rule changes:** ADR 2 amended (decision C) and ADR 10's clause, both accepted; written into `docs/adr.md` when the work is done.

## 14. Risks and open checks
1. **Our client may not be accepted** (Google hasn't verified non-Antigravity hosts; the agent tick; a later attestation step): A1, A2; fallback A8.
2. **Terms:** retention (decision E); a custom client fits the definition's plain reading.
3. **Protocol and schema churn:** the shape gate stops a service cleanly; each change is a reader pull request.
4. **Large downloads:** base64 in one result, cap unknown (A4); above it, skipped with its size (Teams' precedent), or A8.
5. **Gmail paging and dates** may be as weak as the connector's (no next-page field, no message date, `messageCount` undercounting, `gmail/SOURCE.md`): A6; the contract keeps Full pages and thread dates until shown otherwise.
6. **No Gmail attachment download** in Copilot on any route.
7. **Drive List new misses moved-in files** (issue #196), unchanged.
8. **Claude's ad hoc connector writes** stay reachable behind settings and the prompt (section 4).
9. **Token file readable** on Linux by a Read (deny rule; read-only scopes).
10. **Live:** Copilot on Linux (combined pass); a saved `drive-list` over 20 KB in Copilot.

## Rejected alternatives (graded)
Gate first, then maintenance 50 / requirements 30 / setup 20. Grades after the review's size correction.

| Design | Gate | Maint. | Req. | Setup | Score |
|---|---|---|---|---|---|
| **A** reader over gwscli (subprocess per call, hook from proton, guard word `gwscli`) | passes | 5.5: closed, self-declared unstable binary; errors by message text; a hook and a guard word with false positives in every wiki; a similar line total | 7.5: attachments missing in Copilot; Claude's ad hoc connector writes | 6: Cloud project, npm, uv, two clients | 6.2 |
| **B** bind Google's servers directly, no reader | **fails 6**: the owner's generic reader with per-service skills isn't built | 8: no code; a small guard change | 5: paging and dedup by the model, small files' base64 copied inline, addresses reach the model, Drive cap ~11 MiB in Claude | 5: four Copilot servers per machine, each with its secret via `/mcp edit` and a sign-in (its designer gave 6, before counting these) | (6.5) |
| **C** reader with its own client to Google's servers | passes | 6: ~3,000 product lines to own, OAuth and protocol churn included; no hook, guard word or closed binary; structured errors | 7.5 | 6.5 | 6.55 |

**Distilled:** C as the backbone; from A, the backend behind one module with gwscli measured as the fallback, PDFs through download, the Check stop on another interface; from B, Copilot's ad hoc list as data with `test_source_neutral` catching names in code, the thread-ID equality check, the public tool captures. Not taken: A's `drive-changed` bound in D (it shares issue #196's miss); B's per-client server configuration.

## Review outcomes
Round 1, two reviews: a fresh-context reviewer on the strongest tier (0 blocker, 7 major, 9 minor; `R`), and the aitchbar-ai-tools session (0 blocker, 11 major, 8 minor; `X`), which changed its recommendation from gwscli to C. All taken:
- **R-M1** decision C doesn't keep ADR 2 (its "no guard opening for plugins") nor ADR 17 ("only to deny"): restated as an ADR 2 amendment wherever the list lives, a separate data file recommended, an admission rule (section 4).
- **R-M2** per-operation selection broke the connector's attachment download: the order is fixed per contract and client (section 3).
- **R-M3** Claude's ad hoc connector writes: the schema rule says read tools only; skills prefer the plugin; user-level connector denies in setup; the gap named.
- **R-M4, X size:** re-estimated against onenote's measured size; grades recomputed.
- **R-M5** CLI against MCP: each tool is a CLI command whose stdout is its result; `google.sh` and the header kept (aitchbar ADR 5 and 13).
- **R-M6** the connector's Gmail quirks (same tool names): A6 checks them; Full pages and thread dates stay until shown.
- **R-M7, X-M9** search semantics: OR within a field, AND across, fixed in interface 1; the contract passes its own query as `query`. Tasks dates, Calendar offsets, event types and `location` fixed.
- **X-M1** the spike couldn't decide: a 20 MB download target and A8 (gwscli) before R1.
- **X-M2** `/mcp/v1self` withholds results silently: always `/mcp/v1`.
- **X-M3** Drive filters ineligible files silently: `allPagesRead`, never `complete`; `drive-revisions` makes no claim.
- **X-M4** `status` could report a dead sign-in: one authenticated read per service.
- **X-M5** strict shapes fail on `{}`: lenient on absence, strict on type.
- **X-M6** `incomplete` and attachment `size` had no source: `mayBeIncomplete` always; `size` dropped.
- **X-M7** `drive-read` file names could collide: `<id>.txt`.
- **X-M8** caller text in queries: ID patterns per service, name escaping, free text in its own field; aitchbar ADR 4 amended (POSTs, free text).
- **X-M10** `calendar.py` shadows the standard library: `svc_` modules and a test.
- **X-M11** publishing at R1 froze the interface: no marketplace entry until R4; stable from R4.
- **X, decision E** Google's retention clause 2(d): an owner decision.
- **Minors:** 15 remote read tools, `tasks-task` added (R-m1, R-m5, X-m1); B's score 6.5 (R-m1, X-m2); stateless JSON client (R-m2); dashed-name collision named and tested (R-m3); ad hoc prompts, `drive-read` inline (R-m4); the PDF rule in Bind and Caveats (R-m6); D depends on R4, not W1, and rewrites `copilot-readers.md`'s steps D and G (R-m7); done-run matrix, user's steps, owner runs the spike with redacted output (R-m8); W1 at 60-80 lines (R-m9); `orderBy modifiedTime` (X-m3); `drive-changed` folder map, shortcuts, two roots (X-m4); `omittedAtLeast` (X-m5); `signin`, SSH forwarding (X-m6); R3 depends on R1 (X-m7); ADR 8 marked in P0, written in R4 (X-m8); `live-test.py` (X, ADR 15); the spike's added checks (X).

Round 2, both reviewers (R: 0 blocker, 3 major, 8 minor; X: 0 blocker, 5 major, 10 minor); all round-1 fixes verified but three that needed one more step; all taken:
- **R-N1** Gmail in Claude used the reader only without the connector: stated as the fallback (requirement 1's note), and G's done run detaches the connector and crosses readers.
- **R-N2** user-level connector denies would block drafting everywhere: they go in each wiki's own settings.
- **R-N3, X-M4** the spike exit swapped the backend over the download target alone: A1-A3 decide; a short A4 leads to the owner's choice, skipping large files recommended; A8 needs the owner's OK to install gwscli.
- **X-M1** lenient results could hide a renamed field: the live check requires the output fields used; unsupported formats and empty downloads refuse.
- **X-M2** Gmail query building: labels quoted, addresses and terms checked, the raw query one checked group.
- **X-M3** epoch dates unverified: A6 tests them, a widened-date fallback; `before` exclusive.
- **X-M5** the Tasks tools didn't match Google's: `tasks-task` by `id` only, `completed` boolean, `tasklist` optional with each task's list returned, inclusive `scheduled_from`/`scheduled_to` (R-n5).
- **Minors:** IDs in their own field need only a length limit, `#` allowed (X-m1, R-n3); `modifiedTime asc` (X-m2); `status` `problems`, short timeouts, `write` reported (X-m3); `signinCommand` from the CLI too (X-m4); `--opt=value` and repeated options (X-m5); `signout` (X-m6); `drive-read` metadata, comments without authors (X-m7); `parent`, paged calendars, `drive-changed` null paths and moved files, native files need `export_mime` (X-m8); hand-written fixtures, the spike folder git-ignored and the token deleted (X-m9); HTML-only bodies (X-m10); six Calendar and Tasks tools (R-n1); Workspace external shares in A3 (R-n2); Calendar offsets in A6 (R-n4); size from 3,000 (R-n6); decision E covers the connector route (R-n7); a broken data-file row refuses its reads only (R-n8).

Round 3 (R: 0 blocker, 0 major, 5 minor, ready; X: 0 blocker, 1 major, 7 minor, ready with the paragraph); all taken:
- **X-M1** no rules for where files are written: the **Files** paragraph in section 2 (confinement in the CLI and the server alike, `path` rules, Drive file IDs strict, temporary names, a longer download timeout).
- **Minors:** the spike decides on A1-A3 (R1); hand-written fixtures in section 10 too (R2, X-m5); ADR 17 only for the `connectors.md` option (R3); Google's Tasks field names, and A6 checks `lastModified` (R4); only double quotes counted, subjects as one phrase (R5); comments' real fields and names inlined in the text (X-m1); `get_file_metadata` before `drive-read` and `drive-download`, `max_bytes` (X-m2); the negated-search caveat (X-m3); `signout` deletes the local token whatever the revoke gives (X-m4); a longer download timeout (X-m6); R4 live-tested with `--ref` (X-m7).

Both reviewers judged the design ready after round 3.

## Evidence
- wiki-tools: `docs/adr.md` 2 (`:55`), 3, 10, 17 (`:236`); `docs/guard.md:36,40,41`; `plugins/wiki/scripts/guard.py:2398-2416` (`reader_inputs`), `:2701-2716` (`_COPILOT_READS`, `copilot_read`); `plugins/wiki/skills/ingest/reader-selection.md`; `docs/plans/copilot-readers.md` steps J, P, D and G; `docs/plans/gws-reader.md`; `docs/roadmap.md` ("List new by file IDs", "Connector tools opt-in", line 16); `plugins/wiki/sources/google-drive/SOURCE.md`, `gmail/SOURCE.md`, `proton-files/SOURCE.md`.
- aitchbar-ai-tools: `docs/adr.md` 4, 5, 8, 9, 11, 13, 15, 16; `plugins/onenote/` (`onenote.py`, `mcp_server.py`, `.mcp.json`, `hooks/hooks.json`), `plugins/proton/`; `tests/live-test.py`; `docs/plans/google-reader.md`.
- Web: [configure the Workspace MCP servers](https://developers.google.com/workspace/guides/configure-mcp-servers); [elicitation](https://developers.google.com/workspace/guides/mcp-elicitation); [Drive file eligibility](https://developers.google.com/workspace/drive/api/guides/drive-mcp-server-file-eligibility); [tools safety](https://developers.google.com/workspace/tools-safety); [AI tools terms](https://workspace.google.com/terms/ai-tools); [gwscli guide](https://developers.google.com/workspace/guides/workspace-cli); [quota tiers](https://developers.google.com/workspace/guides/quota-usage-tiers); [Personal mode](https://support.google.com/cloud/answer/15549945); the four servers' live `tools/list`, `initialize` and protected-resource metadata, captured 2026-12-19 without sign-in.
