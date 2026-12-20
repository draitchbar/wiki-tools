# Plan: OneNote, what is left

The OneNote source is built: the reader plugin bound through its MCP server in both clients, the state in the wiki repo, and an unattended ingest in a Claude Code cloud routine (`docs/adr.md`, 2, 11 and 24; `plugins/wiki/sources/onenote/SOURCE.md`; setup, the token's risk and its revocation in `plugins/wiki/cloud/SETUP.md`, "Reader plugins"; live runs in `tests/live/results.md`). The design and its reviews are in the git history (this file at `7dc5f71`). Indexed in [the roadmap](../roadmap.md); deleted when the two work wikis are moved.

## Phase M: the two work wikis
**Waits on** the work tenant's admin grant of `Notes.Read`. Then, per wiki:
1. Register the app and write the reader's `config.json`; install the `onenote` plugin; sign in in a terminal (the line the server's `status` prints).
2. `/wiki:bind-reader onenote`, in Claude Code and once in Copilot CLI.
3. `/wiki:ingest onenote`, attended and local: with an empty cursor it writes the state too.
4. Retire the older PowerShell skill's OneNote part.

**Live check,** in one of them: bind with paging past 100, no mass "edited", an audit, an `--unattended` run.

**Then** the contract's **Legacy readers** clause goes (cache snapshots for a reader that writes no walk rows), once no wiki uses one. If the grant never comes, the clause stays.

## Open checks
- **Revocation:** that a refresh from the cloud fails after "Sign out everywhere". Postponed by the owner: it signs the user out everywhere, and Microsoft documents the effect.
- **Copilot CLI on Linux:** in the combined Linux pass ([copilot-readers.md](copilot-readers.md)).

## Optional: personal Microsoft accounts in the cloud
Not built. Personal accounts sign in through Microsoft's public "Graph Command Line Tools" app, not an app of the user's own that holds only `Notes.Read`, so the rule for a token the model can reach (`docs/adr.md`, 24) can't hold. It would take:
1. The user registers an app for personal accounts (a free Entra tenant, `Notes.Read` and `offline_access` only), about 15 minutes once.
2. The reader accepts `{"tenant": "consumers", "client_id": …}` as a personal account with its own app (about 10 lines and tests, in `aitchbar-ai-tools`).
3. The same environment lines and secret as for a work account. Nothing changes in wiki-tools.

Unknown: whether Microsoft refuses refreshes from a datacenter for personal accounts. Revocation there: remove the app at https://account.live.com/consent/Manage.
