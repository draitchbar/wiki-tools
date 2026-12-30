# Plan: wiki instances on Docker

Status: designed 2026-12-30; not built. Starts after the team wiki's trial ([team-wiki](team-wiki.md), step 5). Its step 6 items for the container, HTTP and the background fetch move here. Related: [`github-prs` in the cloud](github-prs-cloud.md), whose fallback this is.

**TL;DR**
- One locally built image; one wiki per deployment, set up with an agent's help.
- Service `ingest` holds one clone of the wiki. Once a day it pulls and runs `/wiki:ingest all --unattended`, as a cloud routine does. Service `context` serves the pages from that clone over HTTP on `127.0.0.1`.
- No unguarded run: the guard is proven before and during each run, and Claude refuses what isn't allowed.
- Success is read from git and the sync state. A notification tells the owner when something needs them.
- Claude Code and `github-prs` first; then the server, the other sources one by one, and Copilot CLI.
- Outbound network stays open: accepted.

## Goal and requirements
The owner's answers, 2026-12-30:
1. Two uses, as separate services: unattended, scheduled ingestion by an agent; hosting the `wiki-context` MCP server for other sessions, wiki or not.
2. The server is reached from the same machine only.
3. The host is an always-on machine the owner also codes on. It runs Docker Desktop; the design uses standard Docker only.
4. One wiki per deployment, from one shared image.
5. Claude Code and Copilot CLI in the end, the easier first.
6. Every standard source type, in steps, `github-prs` first. One that can't sign in unattended is documented with the reason.
7. Contained: non-root, no home folder or Docker socket mounted, credentials for this wiki only, no port on the ingest. Outbound isn't filtered.
8. Results are saved with `{wiki} save`; a holding branch is fine if the owner learns of it.
9. One clone, which starts by pulling; from there an ingest works as an unattended one in the cloud does.
10. A guide with which a local wiki session helps the owner set it up.

## How it works

```
        host 127.0.0.1:<port>                         GitHub, the model, the sources
                |                                                  |
  context: wiki_context.py serve --http        ingest: run.py loop (pull, daily run)
                |  read-only                            |  read-write        |
                +--------------- volume "wiki" ---------+          volume "home"
```

- **Volume `wiki`:** the one clone, at `/wikis/<name>`.
- **Volume `home`** (ingest only): sign-ins, git's identity, the source cache, `state.json`, the lock.
- **Pull** means: make the clone what the remote's base branch is: under the lock, remove git lock files a killed run left, fetch, `git checkout --force -B <base> origin/<base>`, `git clean -fd`. Ignored files, such as PDFs in `raw/`, stay. A cloud run starts on an empty machine, so nothing an earlier run left can be in its way; this gives the same start. What a crashed run left unsaved is dropped and reported, as the cloud loses it. Its state wasn't saved either, so the material is ingested again. (`ms-teams` keeps its file list in the cache: a pull that drops work deletes that list too.)
- **Nothing new in the wiki.** Ingest state is in git already (`raw/sync-log.md`, `raw/state/`), so host and container continue from each other.
- **Fresh pages:** the server reads the clone's remote-tracking base branch, never the working files, so a half-done ingest isn't served. `save` moves that ref after a push; between runs the loop fetches every 5 minutes.
- **The server alone:** with `INGEST_AT` empty, `ingest` only keeps the clone current, and needs no model or code-repository token.

## Files

| File | Lines | What |
|---|---|---|
| `docker/Dockerfile`, `compose.yaml`, `example/` | 130 | image, two services, the settings with comments |
| `docker/run.py`, `run_model.py`, `run_claude.py` | 450 | commands and loop; what to do and how it went (pure); starting Claude Code and reading its events |
| `docker/run_copilot.py` (phase 4) | 200 | the same for Copilot, over ACP |
| `plugins/wiki-context-mcp/server/wc_http.py` | 150 | the HTTP edge |
| `wc_mcp.py`, `wc_cli.py`, `wc_setup.py` | +60 | `serve --http`, `setup --url`, URL registrations in `check` |
| `plugins/wiki/scripts/sources.py` | +30 | `due --keys <date>`: due and skipped keys, one a line, with the reason |
| `plugins/wiki/docker/SETUP.md` | 220 | the guided setup, for the agent and the owner |
| `docs/setup.md`, `docs/sources.md` | +40 | the short form, linking the guide; a Docker column for the sources |
| Tests | 650 | below; Copilot +200 |

The commands, called `wiki-run` in the image: `loop`, `once`, `session`, `check`, `status`, `healthy`. Model, controller and view as in `docs/adr.md` 16 and 30. The plugin never imports them.

## Image and updates
- A slim Debian base with Node, Python 3.11 or later, `git`, `gh` (2.40 or later), `poppler-utils`, `tzdata`. A build argument adds OCR or LibreOffice.
- Agent CLIs at exact versions, self-update off.
- **The plugins are baked in** (`wiki`, and `wiki-context-mcp` for `context`), owned by root; the services run as another user, so the agent can't change its own guard. The self-update (`docs/adr.md`, 19) acts only in cloud sessions.
- Built from the owner's clone, published nowhere. Update: `git pull`, then `docker compose up -d --build`.
- Both services: read-only root file system with a tmpfs `/tmp`, no capabilities, `no-new-privileges`, memory and process limits, `restart: unless-stopped`.

## Settings
A private folder per wiki, outside any repository, e.g. `~/wiki-docker/<name>/`:

| File | Holds | Who writes it |
|---|---|---|
| `.env` | project name, Compose file, wiki URL, port, `TZ`, `INGEST_AT`, git name and email, the tokens' expiry dates | the agent, or the owner |
| `secrets.env` | the tokens, `NOTIFY_URL` | **the owner only**, from an empty template |
| `context.env`, optional | `CONTEXT_TOKEN` | the owner only |

Only `ingest` gets `secrets.env`. Keeping the tokens apart is what lets an agent help: it can write and check `.env` and never opens the others. A second wiki is a second folder.

Not Compose secrets: they'd add a file per token, and a process in the container can read them too.

`run.py` writes the git identity to git's global config in `home`: `save` drops `GIT_*` variables, so an identity there would fail at its first merge. The agent is started without the GitHub tokens and `NOTIFY_URL` in its environment.

## Credentials

| Credential | Rights | Used by |
|---|---|---|
| `GH_WIKI_TOKEN` | the wiki repository: contents and pull requests, write | git, `{wiki} save` |
| `GH_READ_TOKEN` | the code repository: contents, pull requests, issues, read | `github-prs`, `codebase` |
| `CLAUDE_CODE_OAUTH_TOKEN` | from `claude setup-token`, one year | Claude Code |

`run.py` writes both GitHub tokens into gh's `hosts.yml` under two labels, `wiki-writer` (active) and `code-reader`. The instance's `gh_user` lists `code-reader` as an alternative beside the owner's login. No plugin change (checked: `gh auth token -u <label>` returns each).

## Sources

| Type | Reader in the container | Sign-in | Renewal | Unattended? | Phase |
|---|---|---|---|---|---|
| `github-prs` | its script | `GH_READ_TOKEN` | by hand | expected; not run yet | 1 |
| `raw` | none | none | none | files in git only; put PDFs in a `local-folder` | 1 |
| `local-folder` | its script | one read-only mount | none | expected | 3 |
| `jira` | Atlassian's MCP server | API token in a header | by hand, at most a year | if the site's admin allows tokens | 3 |
| `google-drive`, `gmail` | Google's MCP servers | OAuth once in `session` | by itself | after a 9-day test: Google may end it after 7 | 3 |
| `onenote` | the `onenote` plugin, pinned | device code once | rotates, 90 days | if the tenant allows device codes | 3 |
| `proton-files` | the `proton` plugin and CLI | URL once | unknown | unproven; the sign-in can also write | 3, last |
| `ms-teams` | Work IQ | tenant consent | unknown | **no route found yet**; attended until a test passes | 4 |
| `codebase` | its scripts, a clone in `home` | `GH_READ_TOKEN` | by hand | **never:** it is researched, not ingested; usable in `session` | 3 |

- **claude.ai connectors** don't load with a `setup-token` login, so a source bound to one needs its reader above. `/wiki:bind-reader <key>` in `session` adds it as an alternative. The owner then commits the lines `{wiki} sources settings` prints for the container's server names: without them `dontAsk` refuses the reader.
- **`local-folder`:** the owner makes a folder for it outside the home folder; an extra Compose file mounts it read-only at `/sources/<name>`, one more item in `roots`.
- **One owner per source:** a source the container can read isn't ingested elsewhere. Documented, not enforced; two machines on one source stays unsolved (roadmap). So `github-prs` runs either here or in a [cloud routine](github-prs-cloud.md), not both. That plan's REST reader works here with the same read token; until it is built, today's reader does.

## A run
The loop is one process and wakes every minute. A machine that was off catches up at start.

1. **Time:** the latest `INGEST_AT` has passed without a success since. At most 3 tries, an hour apart; one only after the time limit, since the skill saves after its last source and a killed run is redone in full.
2. **Lock,** shared with `session`. An open session that holds up a run for 3 hours is reported.
3. **Pull,** as above.
4. **Guard proof 1:** the guard, started by the baked `hooks.json` line, refuses a `git push`; and `claude -p "/cost"` with the run's flags, which calls no model, shows `Wiki guard: active` from the baked plugin. Otherwise no run.
5. **The agent:** `claude -p "/wiki:ingest all --unattended" --permission-mode dontAsk`, with JSON events, and a 3-hour limit on the whole process group. The skill does the rest, unchanged from the cloud: it stops at a holding branch, ingests each due source with its own commit, saves and reports. Allowed beside the wiki's own rules: editing `save`'s content paths and the source cache, and reading the plugin's folder, whose instructions the skill sends the agent to.
6. **Guard proof 2:** the same line must be in this run's events by the first `init`, before the model's first answer. Otherwise the group is killed.
7. **Outcome,** from git and `{wiki} sources due --keys <date>`, with the run's start date, so that crossing midnight changes nothing:

| Outcome | When |
|---|---|
| failed | guard not proven, agent error, time limit, commits not on the remote |
| held | a holding branch waits on the remote (each such day costs a short agent start, as in the cloud) |
| needs you | a source was skipped: never ingested, or "Check needed" |
| incomplete | the run ended, but a source is still due |
| ok | none of these |

A holding branch the owner has merged or deleted needs no clean-up here: the next pull takes what the remote says.

The container's log gets the outcome and the agent's report, not its events, which hold source text. Those, and the client's own transcripts, stay in `home` for 30 days.

**Why `dontAsk`** (checked with a scripted model): Claude Code exits 0 and sends the prompt to the model even when the plugin is missing or hooks are off. In `dontAsk` the guard itself is what allows `{wiki}` calls. So without it no source script runs and nothing is saved; the agent could still edit and commit in the clone until proof 2 kills it, and the next pull drops that. `auto` and `bypassPermissions` lose this. The wiki's own allow rules count only in a trusted folder, so `run.py` marks the clone's folder as trusted.

**First ingests** need the owner (`docs/adr.md`, 12): on the host as today, or in the container with `docker compose exec ingest wiki-run session`, which opens the agent in the clone, with the same plugin and lock. End with `/wiki:save`: the next pull drops what isn't saved, and `session` says so when it closes, and asks before it pulls over such work.

## Telling the owner
- `NOTIFY_URL` gets one plain-text POST (ntfy and similar): deployment name, outcome, source keys, number of open questions. No page or source text.
- Sent on the last failed try, incomplete, held and needs you (daily until settled), unsaved work dropped by a pull, new open questions, a token 14 days from expiry, and recovery.
- Also when the wiki's base branch gains a change to files that later sessions run or follow (`.claude/`, `CLAUDE.md`, `.mcp.json`): see Risks.
- Required, or `off` by choice. The draft pull request isn't enough: it is made with the owner's own token.
- The container shows `unhealthy` after 48 hours without success.

## The server over HTTP
`wiki_context.py serve --http 0.0.0.0:8765 --wiki /wikis/<name> --ref origin/HEAD`, published on `127.0.0.1`. The loop sets `origin/HEAD` to the wiki's `save.base` after the first clone. Standard library, one path, one JSON reply per POST, no sessions.

- **Protocol:** the older handshake (2025-11-25 and before), which `wc_mcp.py` already speaks. Claude Code 2.1.358 and Copilot CLI 1.0.129 ask for 2026-07-28, get `Method not found`, and fall back (both checked, with tool calls). To add when a supported client drops the fallback.
- **State:** `wc_serve.Server` keeps things per session: the client's name, its folder. So each POST gets a new `Server`, with the client from `User-Agent`, no folder and no roots; the opened wiki is shared behind a lock. `initialize` writes no start line to the call log, which gets a small volume of its own.
- **Checks:** `Host` must be loopback or listed; any `Origin` is refused; 1 MB and 30 s limits. Docker Engine 28 or later, since older ones let the local network reach such ports.
- **No sign-in by default:** other accounts and containers on the machine can read the wiki. `CONTEXT_TOKEN` turns on a bearer token.
- **What HTTP loses,** since the server no longer runs in the session's folder:
  - `--repo`: register it in the code repository instead (`claude mcp add --scope local`). Copilot registers per user, so it answers in every folder there.
  - Branch and commit in the call log. The trial, which uses them, is over by then.
  - Absolute paths: refused, with "give it relative to the repository's top".
- The stdio server stays as it is.
- **Another wiki** reads it through the `wiki-context` source type, whose wrapper gains a `url` once that type exists. From another container: a shared Docker network, `CONTEXT_HOSTS` and `CONTEXT_TOKEN`.

## Copilot CLI
`-p` still can't start a manual-only skill, but `copilot --acp` can, with the plugin's hooks active (checked with a scripted model). `run_copilot.py` passes the plugin folder, checks that `/env` lists the guard's hook and that `/wiki:ingest` is offered, sends the prompt, approves edits in the content paths and a short command list, and rejects the rest. A rejection ends Copilot's turn, so the run counts as failed. A guard that times out lets the call through in Copilot; it then meets that same list.

## When something fails

| Failure | Effect |
|---|---|
| A client update breaks the plugin's loading | the image check in CI fails; at run time, proof 1 stops the run |
| A token expired | failed after 3 tries; the last error in the log |
| A source's reader is down | incomplete, naming the key; the others go on |
| Host and container both saved | the agent merges by the save skill's rules; if it can't, the next run ingests again |
| Container killed mid-run | the next run pulls and ingests again |
| `ingest` is down | `context` serves the last fetched pages; each answer names its commit and date |

## Setup, with an agent's help
`plugins/wiki/docker/SETUP.md`, written like `cloud/SETUP.md`: for the agent in a local session of the wiki, which goes through it one step at a time and checks each before the next; an owner can follow it alone. It ships in the plugin, so every wiki session has it; `/wiki:init`'s text points to it, as it does for the cloud. Compose calls name the wiki's folder (`docker compose --project-directory <folder> … exec -T`), which passes the guard in bash and in PowerShell. The owner asks "help me set up Docker for this wiki".

| Step | Who |
|---|---|
| 1. Is the wiki a fit? Saving on, everything pushed, each source against the Docker column, first ingests done, Docker 28 or later running | agent checks |
| 2. Clone wiki-tools to `~/wiki-docker/wiki-tools`, or pull it there. Always a clone of its own: an installed plugin has no `docker/` folder, and the guard refuses commands that name a clone the session's own plugin runs from | agent |
| 3. Make the folder and `.env` from the wiki's own facts (URL, name, a free port), and the empty `secrets.env` | agent, showing `.env` |
| 4. Make the two GitHub tokens, with the exact rights listed; run `claude setup-token`; paste all into `secrets.env` in an editor | **owner** |
| 5. `code-reader` in the `github-prs` instance's `gh_user`, then save | agent drafts, owner installs as today |
| 6. Build and start, then `wiki-run check`: guard, tokens, git identity, saving, sources, a test notification | agent; the owner confirms the notification came |
| 7. A first ingest or a sign-in that needs a person: `wiki-run session` | **owner**, in a terminal |
| 8. `wiki-run once --detach`, since a run outlasts a shell call; then `wiki-run status`, and read the outcome together | agent |
| 9. The server's registration line, in the code repository | agent prints it, **owner** runs it |

The guide also covers updating, a token that expires, what each outcome asks for, adding a source, and removal.

**Rules in the guide for the agent:** never ask for a token in the chat; never open `secrets.env` or `context.env`; never run what prints them (`docker compose config`, `docker inspect`, `env` in the container). `wiki-run check` says "set", "missing" or "refused" per token, never a value, also when a command fails (tested with a planted token). These are instructions: the guard doesn't enforce them, and doesn't change. It was checked to let `docker compose`, the clone and the folder through to the client's own permission prompt, and to refuse any `claude` command, which is why steps 4 and 9 are the owner's.

Docker Desktop must start at sign-in; after a restart nothing runs until then. Existing wikis need no change but the `gh_user` item. To go back: save, then `docker compose down`.

## Tests
- **Unit and functional, Linux and Windows:** scheduling, the guard check on recorded event streams (good, no plugin, hooks off, broken Python, a second `init` from a background subagent), each outcome with a fake agent and a scratch remote, `due --keys`, the HTTP checks over a real loopback socket.
- **End to end, Linux:** the time limit, the lock, and a pull over each leftover: a stale `index.lock`, a merge in progress, loose edits, unsaved commits, a deleted holding branch.
- **CI:** one Linux job, when `docker/` or a plugin changes: build, `wiki-run check --offline` (no login needed), one request to `context`. No Docker job on Windows.
- **Live,** by hand: `tests/live/`.

## Delivery
0. **Spike, a day, plain container on Docker Desktop.** Each could change the design:
   - A real `github-prs` ingest in `dontAsk`: which calls are refused? `git rm`, `git restore` and `mkdir -p` are known to be. The allow list grows; the mode doesn't change.
   - Does `save`'s ruleset check pass with a fine-grained token, and does it open the draft pull request? If not, a classic token or a GitHub App.
   - Do both clients work on a read-only root file system, does `/cost` call no model with a `setup-token` login, are fresh volumes writable, does `context` wait for its first clone, and does the `Host` check hold through Docker's port, from Windows and from WSL?
1. **Ingest:** the image, the runner, Claude Code, `github-prs`, `raw`, and the guide. Done when a local wiki session has set up a deployment with it, on Windows with Docker Desktop.
2. **Server:** `wc_http.py`, `context`, `setup --url`, the guide's step 9.
3. **Sources,** one pull request each, in the table's order, each with its section in the guide, once the owner has accepted its sign-in (Rule changes, 24).
4. **Copilot:** `run_copilot.py` after a live full ingest that counts rejections; then `ms-teams` through Work IQ, if its sign-in lasts.

**Goes away:** team-wiki step 6's items for the container and HTTP. The roadmap's parked "Headless or `/loop` ingest" row is folded into this plan.

## Rule changes
All four accepted by the owner, 2026-12-30. The decisions' texts change with the phase that builds them.

| Rule | Change | The alternative, not taken |
|---|---|---|
| `docs/adr.md`, 21 | Phase 1: unattended runs in Docker start through a command that proves the guard first; 21 removed such a start command as too much code. Phase 4: unattended Copilot is supported, only this way, over ACP; `-p` stays out of scope | Claude Code starts with the bare command, which can run unguarded; Copilot stays interactive and requirement 5 is dropped |
| `docs/adr.md`, 24 | It accepts a token the model can reach only for an app that just reads notes. In Docker, also: the wiki's write token, the code repository's read token, the Claude login, named one by one in the new decision. Each later source's sign-in is the owner's decision when that source is added | tokens kept from the agent by separate services (Rejected, below) |
| `docs/adr.md`, 4 and `AGENTS.md` (Python) | `docker/*.py`: standard library, 3.11 or later, only run in the image, never imported by the plugin. `wiki_context.py` may also be started by a container | a bash runner, which would read JSON with `grep` |
| `docs/adr.md`, 7, 15, 22 and `AGENTS.md` (tests) | `docker/` joins the type check, the size limits and the tests rule; its image job runs on Linux only | `docker/` stays unchecked |

New decision when built: a wiki in Docker. The bare `claude -p` lines in `README.md` and `docs/setup.md` will say that nothing checks the guard there, and point to Docker.

## Risks
1. **Injected text can use what the container holds.** It could send out the wiki, the code repository or the tokens, or misuse them until revoked. Limits: two repositories, no host access, `dontAsk`, the guard. A wiki with mail or chats should have its own deployment.
2. **The way back to the host.** The agent holds a token that can push to the wiki, so injected code could skip `save` and change files the owner's next session runs with the owner's rights. The same is accepted for cloud sessions (`docs/adr.md`, 18). Here: the notification above, and look before pulling. The stronger answer, a separate service that alone may push, is under Rejected.
3. **Undocumented behaviour** the design leans on: gh's labels, the trust entry, `/cost` calling no model. CI checks all three at each version change.
4. **Sign-ins** for five source types are unproven unattended.

## Rejected
Three designs were graded (maintenance 50%, requirements 30%, setup 20%):

| Design | Score | Not taken |
|---|---|---|
| A, the smallest change | 7.7 | the base of this plan, with `dontAsk` in place of `auto` |
| B, a runner inside the plugin | 7.2 | larger, for uses nobody asked for (bare host, CI); its guard proofs and permission mode are taken |
| C, existing parts, credentials apart | 6.7 | `mcp-proxy` (29 packages for about 150 lines of ours), sidecars per source; its check of what is due before a model call is taken |

- **A separate push service** (C): the agent then can't push at all. Costs a third service, a third GitHub token, a change to `save` and to decision 18. The first thing to add if risk 2 weighs more.
- **`docker exec` as a stdio server:** no HTTP, but every client needs Docker access, and another container can't use it.
- **supercronic, ofelia, host schedulers:** no catch-up, the Docker socket, or a set-up per system.
- **A fresh clone per run or per source, and a separate one for the server:** an earlier version. The owner chose one clone that starts by pulling; the reset gives the same clean start with less code.

## Review outcomes
Round 1, 2026-12-30: gate passed, one blocker and five majors, all accepted.
- A conflict in the runner's own `save` left a merge that blocked every later run; a stash took files it shouldn't; a deleted holding branch came back: solved by starting each run from what the remote has.
- A source that needs the owner counted as success: the outcome "needs you".
- `dontAsk` refused the plugin's own instruction files: a read rule.
- Rule changes for 21 (phase 1) and 24 were missing: added.
- Minor, accepted: midnight, a second `init`, per-session server state, logs, sizes, the checks only Docker can show.

Round 2, same day: no blocker, two majors, both accepted.
- The git identity must be in git's global config.
- One source that is killed or leaves edits stops the later ones in that run, and is first again next time. Accepted, as in the cloud: it shows as failed or incomplete, by name.
- Minor, accepted: `origin/HEAD`, pruning transcripts.

Round 3, after the owner's change below: ready, with two majors, accepted: a stale git lock file blocked every later pull; the guard refuses commands on the clone the plugin runs from, so Docker gets a clone of its own.

The owner's change: one clone, a pull at the start, and the cloud's own command for all sources.

And the owner's addition: the guided setup, with settings and tokens in separate files.
