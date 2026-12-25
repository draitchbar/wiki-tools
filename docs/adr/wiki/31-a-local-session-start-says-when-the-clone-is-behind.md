# 31. A local session start says when the clone is behind
**Decision.** At the start of a local session in a wiki, and after `/clear`, the status part fetches the checked-out branch from its own upstream, for at most 5 s, and says in one line, first, when the clone is behind, ahead or both (`clone_state.py`). It only reports. A failed or stopped fetch never blocks: the last-fetched ref is compared and the line says so. No line for a detached HEAD, no upstream or a cloud session.

**Why.** Cloud sessions and routines move the remote (25), so a local session could work on old pages and sync state. A comparison without a fetch misses exactly that. Git changes stay the user's (18). Rejected: pulling; fetching in `sync-status`, which stays offline (27); sharing `cloud_update.py`'s fetch, which must stand alone (19).

**Consequences.**
- One network call per start or `/clear`: about 6 s at worst, 9 s on Windows.
- The fetch moves one remote-tracking ref, runs no hook and can't prompt; an ssh agent that asks for approval itself still can, until the limit.
- A stopped fetch keeps nothing and leaves a partial pack until git's gc, so with nothing else to say the line asks for a `git fetch` by the user.
- Git before 2.29 can't run this fetch: the last-fetched ref is compared.
