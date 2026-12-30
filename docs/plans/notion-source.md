# Notion as a standard source type

Promote a wiki-local, tool-neutral `notion` type to `plugins/wiki/sources/notion/`, so any wiki can ingest Notion pages. One pull request, then a planned switch and live checks in the wiki that has the local type.

## Goal

**Decided with the owner:**

- **Scope:** a generalised promotion. Same operations, date-based change detection. No page state in the repo, no design for unattended cloud runs.
- **Name:** `notion`, with a planned switch for the existing wiki.
- **Evidence:** automated checks gate the release. Live checks follow it, and the contract says what hasn't been seen working.

**Requirements:** the existing instance file validates unchanged and its citations still resolve; both clients, Linux and Windows; no core or guard change; nothing from the private wiki (names, page titles, connector id) in this repo.

## What exists

The local type is one `SOURCE.md`, `access: tools`, no scripts. Its logged first ingest read six notes from a database.

| Operation | Need | Seen working |
|---|---|---|
| search | required | yes |
| fetch page | required | yes |
| list rows | recommended | yes |
| show scope | optional | yes |
| read file | recommended | no |
| list comments | optional | no |

Finding a renamed page from its citation isn't recorded as tried either.

## Contract changes

**Kept as they are,** since the existing instance and citations depend on them: the parameters `pages` and `skip`, the state `last_checked`, `cite_prefix: Notion`, the operation names, the probe, the recommended cache rule and the citation format.

| Section | Change | Why |
|---|---|---|
| Bind | Give the tool names per surface: `mcp__claude_ai_Notion__notion-<tool>` in local Claude Code (to be confirmed live), `mcp__<uuid>__notion-<tool>` in the Desktop app, `mcp:notion/notion-<tool>` for Notion's own server. Bind from the session's tool list | The local text gives only the id form. `connectors.md` records that form as the Desktop app's: it differs per user |
| Bind | List the write tools to deny by exact name, taken from the existing binding | `reader_deny` takes exact names, not patterns |
| Bind, Caveats | Drop the claim that rows mode avoids the plan quota | Notion's docs say rows mode shares the SQL allowance, limited per workspace on lower plans |
| Check, List new | A failed or refused **list rows** is reported as "not listed", never as an empty database, and `last_checked` stays put | A used-up quota would otherwise hide pages for good |
| List new | Skip an already named page only when its edited date is before the day it was ingested. On that same day, read it again and compare it with the pages citing it | An edit made later on the ingest day is missed today |
| List new | Report pages older than `last_checked` that neither the sync-log history nor any `sources:` names. Attended, the user picks; a page never wanted goes in `skip` | Pages left unread at a first ingest, or moved in with an old date, never come back today |
| List new, Fetch | Unattended: the two cases above are only reported, borderline pages are left out and reported, and files are listed, not read | The local text asks the user in these places |
| All | Made-up examples; no rule about how much weight notes get, which is the wiki's `CLAUDE.md` | The text was written for one wiki |
| Caveats | A "not seen working yet" list; "Local type" line removed | Release comes before the live checks |

The two new **List new** rules go slightly beyond a plain promotion. They need no saved state, because the walk already lists every page.

## Protection

- **Read-only rests on `reader_deny`:** the claude.ai connector has no known read-only sign-in. The denies cover its tools that create, update, move, duplicate, delete, restore, upload, convert, sync or comment, and its calendar and meeting writes.
- **New write tools:** Notion can add one that no deny names. The bind compares the list with **show scope** and the session's tools, and Check warns about any that isn't denied. It warns, it doesn't block.
- **Outside the roots:** the contract tells the session to stay below the instance's root pages. The guard can't enforce it. Search always carries the root's id, except when looking up a root's own id.
- **Possible stronger route:** Notion's docs say a workspace-owned connection exposes only the tools an admin selects. Name it in the setup docs as untested.

## Files

- **New:** `plugins/wiki/sources/notion/SOURCE.md`, `tests/test_notion_contract.py`.
- **Tests:** `tests/test_bind_reader.py` (the list of tool-neutral types, the reader words), `tests/test_sources.py` (`catalog` and `settings` rows).
- **Docs:** `README.md`; `docs/sources.md` (contents, both tables, the connector steps, a `notion` section); `docs/skills.md`; `docs/dev/source-reference.md`; the list of types in decision 10, whose decision doesn't change.
- **Not touched:** scripts, guard, skills, `connectors.md`. A cloud name is added there only once seen on both surfaces.

About 150 lines of contract, 100 of tests and 50 of docs.

## Tests

In-process, with made-up ids, reading the names from the contract's own text:

- the contract validates and names no tool outside **Bind** and **Caveats**;
- an instance in the existing one's shape (a uuid server, its operations, denies and cache rule) validates;
- an instance for Notion's own server validates and selects in Copilot;
- no tool is both bound and denied, and every denied name becomes a deny rule;
- the same-day, never-ingested and failed-listing rules are in **List new**.

Then `bash tests/run-tests.sh` and `bash scripts/dev-lint.sh`.

## Delivery

1. **The pull request:** contract, tests and docs, built with `/new-source-type promote <wiki path> notion`. No spike: no open check would change the design, only the text.
2. **The switch,** at a time the wiki's owner picks.
3. **Live checks** in that wiki. Results go to `tests/live/results.md`, fixes to a follow-up pull request.

### The switch

While a wiki has both types, its guard refuses writes and most shell commands. This was tried on a copy: with the local folder removed, the unchanged instance was valid again. So merge only when the owner knows about it, and do this in one sitting, with every session of the wiki closed.

In a terminal in the wiki's folder, the same on Linux and Windows:

```bash
claude plugin marketplace update wiki-tools
```

```bash
claude plugin update wiki@wiki-tools --scope project
```

```bash
git rm -r .claude/sources/types/notion
```

```bash
git commit -m "Use the standard notion source type"
```

Start a new session and run `/wiki:sync-status`; `notion` must show as a standard, valid type. If the wiki is also used in Copilot CLI, update the plugin there too.

**Going back:** restoring the folder alone brings the clash back. Restore it under another name, such as `notion-local`, with that name on the `type:` line of both the contract and the instance. Citations stay valid.

### Live checks

The user types the skills; Claude can't start them.

1. `/wiki:ingest notion` with nothing new: the never-ingested report names the notes left unread.
2. Edit a page on the day it was ingested, then ingest again: it comes back.
3. Read one attached image and one other file.
4. Rename a cited page, then `/wiki:audit` a page that cites it: the new path is reported.
5. `/wiki:bind-reader notion` in a terminal session of Claude Code: note the connector's tool names.
6. Optional: bind Notion's own server, `https://mcp.notion.com/mcp`, in Copilot CLI.

## Risks

- **The switch is missed:** the wiki stops accepting writes after a plugin update. The guard's message gives the fix.
- **Large workspaces:** every run fetches every page below the roots to see its edited time. If rows carry that time, a later change can skip those fetches.
- **Notion's docs were read through web search only;** their site is blocked in the session that wrote this. Check the allowance and the tool names against them before the pull request.

## Not taken

- **Page state in the repo,** as `google-drive` has: it finds every move and edit, but costs more upkeep and a transition for the existing wiki. Take it up if the date rules miss pages in practice.
- **Another type name:** no switch needed, but a less obvious name for every later wiki.
- **Live checks first:** surer, but the owner chose to release first.
