# 24. OneNote unattended in a cloud routine; source state in the repo
**Decision.** A source whose reader signs in locally can run in a Claude Code cloud routine, when the environment loads the reader's plugin and holds its credential. OneNote does: its refresh token is a network secret, which the cloud's proxy adds to requests to Microsoft's sign-in host. A contract may keep its state in the wiki's repo, `raw/state/<key>.tsv`, committed with the ingest: ids, paths and version tokens, never content.

**Why.** OneNote had to be ingested with the user's machine off, and routines already ran the connector sources. Each cloud machine starts with an empty cache, while `raw/` is saved (18). Refused: GitHub Actions (a second cloud runtime, a credential in a cache); Azure Key Vault (a subscription and four resources); a OneNote-only state command (against 2).

**Consequences.**
- A token the model can reach is accepted only for a dedicated app that holds only `Notes.Read` and `offline_access`, with the risk written down.
- Accepted: any process in the session can redeem the token through the proxy and get a new one; the token-endpoint deny is only a guardrail (3).
- Accepted: the reader isn't pinned. What is merged to its `main` handles the token from the environment's next rebuild.
- Untested: revoking the token.
- Details: `plugins/wiki/cloud/SETUP.md`, "Reader plugins"; state: `docs/sources.md`, "OneNote reader"; other routes: `docs/development.md`, "Cloud sessions".
