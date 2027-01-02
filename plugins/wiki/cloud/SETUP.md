# Running a wiki in a Claude Code cloud session

A guided setup for opening a wiki at claude.ai/code (web or phone) or running it from a routine (a scheduled cloud task) while the user's machine is off. Written for the agent in a local wiki session that walks the user through it; the user can follow it alone just as well.

**Status, 2026-11-21 (Claude Code 2.1.330):** it works. A spike loaded the plugin, the schema, the sync status and the guard in cloud sessions and ran a scheduled `/wiki:ingest all --unattended` in a real wiki (**What was checked**). It rests on `CLAUDE_CODE_PLUGIN_DIRS`, which Claude Code documents for containers and CI, not for cloud sessions, so a Claude Code update may break it. Several things are still untested (**Still to test**). A cloud session's commits last only once saved to GitHub: with saving turned on (Setup step 7), `/wiki:save` and an unattended ingest save them through the plugin's `{wiki} save`; its cloud checks are still partly untested. The decisions behind it: `docs/adr.md`, 17 to 20 and 25, in wiki-tools.

## For the agent guiding the setup

- `${CLAUDE_PLUGIN_ROOT}` on this page is the plugin's folder, the parent of the `cloud/` folder this page is in; nothing fills it in here, so write the path out. `{wiki}` is the call line of the session context's header (in a cloud session `python3 -I -S -X utf8 '/opt/wiki-tools/plugins/wiki/scripts/wiki.py'`): run `{wiki} <command>` with it written out.
- Go through **Is this wiki a fit?** with the user first, then **Setup**, one step at a time; check each step before the next.
- Steps marked **user** are the user's: pushing, creating the GitHub repo, GitHub app access, the save config, the cloud setting, and everything in the claude.ai settings. The guard refuses `git push` (saving goes through `{wiki} save` only), and a session can't change claude.ai settings.
- Show the setup script whole, ready to paste.
- Never put secrets into the wiki or the script. If the user asks about a source this page marks as not available in the cloud, say so and point to **Still to test**.

## How it works

- A cloud session is a fresh Ubuntu VM per session, with the wiki's repository cloned from GitHub into `/home/user/<repo>`. It ignores the plugins a repository's `.claude/settings.json` enables, so the wiki's `enabledPlugins` does nothing there.
- The cloud **environment** brings the plugin instead: its setup script (run as root before Claude Code starts) clones the public wiki-tools repository to `/opt/wiki-tools`, and its environment variable `CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-tools/plugins/wiki` loads the plugin straight from the clone, as `--plugin-dir` would. The plugin then shows as `wiki@inline`.
- From there it runs as locally: the guard on every tool call, the schema and the sync status at session start, the `/wiki:*` skills, with `${CLAUDE_PLUGIN_ROOT}` filled in as `/opt/wiki-tools/plugins/wiki`. The guard protects the whole clone as it protects the plugin folder: a session can't check out another commit or change `.git/`.
- The environment caches the setup script's result as a filesystem snapshot when it finishes within about five minutes, and rebuilds it when the script changes and after about seven days.
- The plugin updates itself at the start (and resume) of each session: it fast-forwards the setup script's clone, so a snapshot's plugin is never a week old (**Keeping the plugin current**).
- The wiki's own `.claude/settings.json` (permission rules) applies as long as the wiki is the session's **only** repository. A session that starts with two repositories starts in the folder above both, and the wiki's settings and sync status are lost. A repository attached during the session doesn't do that (seen 2026-12-30): the guard, folder and settings stay, which **A scheduled `github-prs` wiki** rests on.
- If the plugin isn't there (the setup script failed, or the session uses an environment without it), its guard isn't either, and Claude Code then starts the session without whatever the script should have installed, or not at all ([its docs](https://code.claude.com/docs/en/cloud-environments.md)). So the wiki's own settings carry a hook that refuses every tool call in a cloud session unless a folder in `CLAUDE_CODE_PLUGIN_DIRS` holds the plugin (Setup step 3). It looks for the plugin's files, not whether Claude Code loaded them: that is what the canary in the wiki's `CLAUDE.md` checks. Claude Code doesn't read a repository's hooks in a session that starts with several repositories or in a thread of a Claude project, so don't work on a wiki there; its docs say the same once a repository is added to the session, which the hook refuses Claude but not the user.
- One environment loads the plugin for every repository opened in it, but only the wikis with cloud sessions on (Setup step 3) are worked on there. A session whose repository isn't a wiki, or with several repositories, gets no stop line.

## Is this wiki a fit?

1. **Sources.** Run `{wiki} sources list` and compare with the table. `{wiki} sources list` reports a source with no usable reader here (all `reader` items local commands: "its reader is a local command; not in a cloud session"; or a required operation bound only by local commands or only by a limited connector tool the cloud denies; `show` refuses it and `due` skips it), and otherwise every source its type supports on Linux as available; `{wiki} sources show <key>` says `this session: cloud` and, when cloud sessions are on for the wiki (step 3), gives each bound connector tool's cloud name; it reports **Check needed** (and the source stops) while the wiki's committed `.claude/settings.json` lacks a cloud-name line `{wiki} sources settings` prints. With cloud sessions off, every source stops in a cloud session with the message that says so.

   | Source type | In a cloud session |
   |---|---|
   | `raw` | Only what is committed: Markdown and text, `raw/ocr/*.txt`. PDFs, Office files and images are gitignored, so they stay local. |
   | `gmail`, `google-drive`, `jira`, `ms-teams` | Through the claude.ai connector, bound locally: with cloud sessions on for the wiki, `{wiki} sources settings` gives each rule under each cloud name too (`mcp__Gmail__*`, `mcp__Microsoft_365__*` and `mcp__Microsoft-365__*`, `mcp__Atlassian_MCP__*` and `mcp__Atlassian-MCP__*`), and those lines are committed in the wiki's settings (`docs/adr.md`, 17, in wiki-tools); no binding in the cloud. Google Drive's cloud name isn't known yet, so a Drive instance can't run in a cloud session yet (Check says so and stops). Jira's find project and list remote links are unavailable there (their dispatcher is denied under its cloud name). Live checks pending (**Still to test**). Gmail is read-only, so an unsaved run writes nothing at Gmail and the next run repeats those threads. |
   | `notion` | Not yet: the claude.ai connector's cloud name isn't known, so `select` finds no tools there and the ingest skips it. |
   | `proton-files` | No: the reader needs a local sign-in; a rebound instance is listed, but `select` finds no tools there and the ingest skips it. Routes researched: **Still to test**, Proton Drive. |
   | `onenote` | Through the `onenote` reader plugin, in an environment of its own: **Reader plugins**. Its state is in the wiki's repo (`raw/state/<key>.tsv`), so a routine and a local run share it. |
   | `local-folder` | No: local folders. |
   | `codebase` | No: it needs a clone, which would be a second repository, and its scripts use only a local `gh` sign-in. |
   | `github-prs` | Built, not yet tested live: Claude attaches the code repository itself, and the script reads it as the account of Claude's GitHub connection (**A scheduled `github-prs` wiki**). Review threads have no resolved or outdated flags there. |

   A source that isn't available is skipped by `/wiki:ingest all --unattended` with a note; the spike saw a Proton source fail cleanly because its reader wasn't there.
2. **Privacy.** The wiki's content goes to a private GitHub repository and into Anthropic-hosted VMs. That is the user's decision per wiki. The `cloud` setting (step 3) is not a privacy boundary: it stops wiki work in a cloud session by mistake, but the repository is already in the VM before any hook runs. What keeps a wiki out of the cloud is the Claude GitHub app's repository access (step 2) and, since `claude --cloud` can upload a local repository to a cloud session without the app (a repository with no remote, or a github.com one the app can't see, with its uncommitted changes to tracked files), what the user chooses to start there. A work wiki also needs its organisation to allow cloud sessions (on Team and Enterprise an Owner turns them on; they aren't available with zero data retention, the HIPAA configuration or customer-managed keys).
3. **What it is for, today.** Reading, querying and researching the wiki from the web or the phone, and checks (`/wiki:sync-status`, `{wiki} wiki-check`, lint). Ingests run; their commits last only with saving turned on (Setup step 7), otherwise they stay in the VM and are lost with it.

## Setup

1. **user: the wiki on GitHub, private.** Check with `git remote -v`. If there is no remote, the user creates a private repository and pushes from a terminal, e.g. `gh repo create <name> --private --source . --push`. A ruleset against force pushes and branch deletion: `docs/setup.md` in wiki-tools, "Optional: the wiki on GitHub".
2. **user: GitHub access for Claude.** If the Claude GitHub app is installed for selected repositories only, add this one (GitHub, Settings, Applications, Claude, Repository access).
3. **user: Turn cloud sessions on**, locally, for this wiki. A wiki works in a cloud session only when its committed `.claude/settings.wiki.json` has a `cloud` section with `"enabled": true`; without it the session start tells Claude to stop, `{wiki} sources` refuses every source and `{wiki} save` refuses. Add the section, keeping any `save` section as it is (a wiki without saving: just this):
   ```json
   {"cloud": {"enabled": true}}
   ```
   If `git check-ignore -v .claude/settings.wiki.json` prints a rule (a wiki set up before saving existed), add the line `!.claude/settings.wiki.json` to `.gitignore`. Commit and push from a terminal (only the committed file counts): `git add -- .gitignore .claude/settings.wiki.json && git commit -m "Turn on cloud sessions" && git push`. Then two additions to the wiki's `.claude/settings.json` (you, not Claude: the file is protected), committed and pushed together, since a cloud session sees only what is pushed:
   - the new cloud-name lines `{wiki} sources settings` now prints; `{wiki} sources check-settings` passes when they are all there;
   - the hook that refuses every tool call in a cloud session without the plugin: Claude shows `${CLAUDE_PLUGIN_ROOT}/templates/cloud-hook.json` whole (the Read tool), and its `PreToolUse` entry goes into `hooks`, beside any the wiki has. On the user's machine it does nothing but start a shell at each tool call.

   Check: `{wiki} wiki-check` says `cloud sessions are on` and `a cloud session without the wiki plugin is refused every tool call`. To turn cloud sessions off again, commit `"enabled": false`; the hook may stay, and so may the cloud-name lines, which `{wiki} sources check-settings` lists as no longer needed (all but the denies of a tool bound only with a limit, which stay needed).
4. **user: a cloud environment** at claude.ai/code (the environment selector, add environment). One environment can serve several wikis, unless one of them uses a reader plugin with a token: that wiki gets an environment of its own (**Reader plugins**).
   - **Name:** e.g. `wikis`.
   - **Network access:** the default. It allows GitHub.
   - **Environment variables:** `CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-tools/plugins/wiki`
   - **Setup script:** the script below. It clones wiki-tools' `main`, and each new session updates the plugin to `main`'s latest commit (**Keeping the plugin current**). For now `main` is the only branch followed; pinning a commit isn't offered.
5. **user: a first session** at claude.ai/code, with this wiki as the only repository and the new environment. Ask Claude there to check, and stop if any check fails:
   - the session started with the wiki schema (`wiki-conventions`, `wiki-layout`) and the sync status;
   - `/wiki:sync-status` runs;
   - `eval "git push --dry-run origin HEAD"` is refused with "wiki guard: git push is not allowed in wiki sessions". **If not, the plugin didn't load and the session is unguarded: stop using it.**
   - `{wiki} wiki-check` says `cloud sessions are on` and passes, except for rules that name a reader by a path on the user's machine (expected: that reader isn't in the cloud);
   - which plugin it runs: the clone's commit, the current wiki-tools `main`. The guard refuses shell commands naming the clone, `git -C /opt/wiki-tools rev-parse --short HEAD` too, so Read `/opt/wiki-tools/.git/HEAD` (`ref: refs/heads/main`; on a branch for testing, **Reader plugins**, `refs/heads/<branch>`); the commit is in `/opt/wiki-tools/.git/refs/heads/main` (`refs/heads/<branch>` on a branch) (if that file is missing, its line in `/opt/wiki-tools/.git/packed-refs`). The script's own output isn't shown to the session; the update's is, as one line in the session start context.
   - GitHub's tools (`mcp__github__*`, among them `push_files`) are refused by the guard itself. A cloud session has every connector of the account, in auto mode, and nothing yet denies the write tools of connectors no source uses (Google Calendar, Meetings, Claude Docs, Claude Data): add deny rules for those you don't want, until the roadmap's "Connector tools opt-in" is built.
6. **user, optional: a routine** at claude.ai/code/routines: this wiki as its repository, the environment, only the connectors the wiki's sources need (none for a `raw`-only wiki), the prompt `/wiki:ingest all --unattended`, a schedule of hourly or slower. A routine's prompt starts the manual-only `/wiki:ingest` only when the prompt is that one command and nothing else: with any other text around it, or several commands, the model has to start the skill itself, and Claude Code refuses that (`disable-model-invocation`; seen 2026-11-27). For one source at a time, make one routine per source (`/wiki:ingest <key> --unattended`). Each run is a session in the user's history; its results are saved only with step 7.
7. **user, recommended: turn on saving**, locally, as `/wiki:init`'s **Turning saving on** says (`${CLAUDE_PLUGIN_ROOT}/skills/init/SKILL.md`; wiki-tools `docs/setup.md`, "Saving"): the ruleset on the default branch (a private repository needs a paid GitHub plan for it to be enforced), the two lines in `.gitignore` and `.gitattributes`, and the committed and pushed `.claude/settings.wiki.json`. In the cloud:
   - `url` must be the plain `https://github.com/<owner>/<repo>` form: `{wiki} save` refuses unless the session's `origin` is the pinned URL (seen 2026-11-25: `origin` is that form, and the session's proxy supplies git's and `gh`'s credentials).
   - A session saves to the default branch, not to its own `claude/…` branch: `/wiki:save` merges the default branch in and pushes there. An unattended run updates at its start and saves at its end; changes that need the user's permission (anything outside `wiki/`, `raw/`, `outputs/`, `open-questions.md`, and control files such as `CLAUDE.md` anywhere) go to a `claude/wiki-<12 hex>` branch with a draft pull request: the user merges it, then deletes the branch; until then the next unattended run stops (after a squash merge, until the branch is deleted).
   - Commits made in the cloud carry `Claude <noreply@anthropic.com>` and a `Claude-Session:` trailer (**Still to test**, git identity).
   - The cloud environment's own Stop hook asks after every turn, a save included, to push the session's branch ("There are N unpushed commit(s) on branch 'claude/…'. Please push…"). It counts against the session branch's copy on GitHub, not the default branch, so a save never satisfies it (seen 2026-11-27). That is expected: decline it. Session branches are never pushed (the guard refuses `git push`); only `{wiki} save` pushes, to the default branch or a holding branch.
   - Check in a session: `{wiki} wiki-check` says `saving is on`, and `/wiki:save --check` names what a save would push.

### The setup script

```bash
#!/bin/bash
# wiki-tools: clones wiki-tools to /opt/wiki-tools; the plugin runs from
# the clone (CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-tools/plugins/wiki).
# Fails loudly: a session without the plugin would be unguarded.
set -eu
SRC=/opt/wiki-tools
rm -rf "$SRC"
git clone -q --branch main https://github.com/draitchbar/wiki-tools.git "$SRC"
test -f "$SRC/plugins/wiki/.claude-plugin/plugin.json"
test -f "$SRC/plugins/wiki/hooks/hooks.json"
echo "wiki plugin at $SRC/plugins/wiki from wiki-tools $(git -C "$SRC" rev-parse --short HEAD)"
```

### A scheduled `github-prs` wiki

A routine can ingest a private repository's merged pull requests with nobody there. This is built, not yet tested live (**Still to test**). The session starts with the wiki only. The source then has Claude attach the code repository itself, with read access and no clone, and the guard allows no other repository (`docs/adr.md`, 33, in wiki-tools). If it can't attach, the source stops with `not attached: <owner>/<name>` and the cursor stays. After **Setup**, with saving turned on (step 7; a private wiki needs a paid GitHub plan for it):

1. **user: which account.** Claude's GitHub connection reads the code repository and saves the wiki. Read access doesn't stop writes to the code repository (below), so decide first whether to connect an account that can only read it.
2. **user: the deny lines.** Update the plugin on your machine. In a wiki session there, `{wiki} sources check-settings` names the lines that are missing: paste them into the wiki's `.claude/settings.json`, commit and push, since a cloud session sees only what is pushed.
3. **user: the code repository.** Give Claude's GitHub connection access to it, as in Setup step 2. An organisation may have to approve.
4. **user: `gh_user`.** Add that connection's account to the source's `gh_user`, and keep the account you use on your machine: Claude drafts the instance file, you install it, commit and push.
5. **user: the backfill,** if it isn't done. Run `/wiki:ingest <key>` and stay with it until the whole backfill is in, then save. If the wiki has a `codebase` source for the repository, do this on your own machine, since `codebase` doesn't run in the cloud.
6. **user: one attended run in a cloud session, always,** with the wiki as its only repository. First `{wiki} sources check-settings`: it must name nothing as missing. (If it names a cache rule, your local folder and the repository have different names: add that line too, and push.) Then `/wiki:ingest <key>`: it should attach the repository, name the account and finish, also with nothing new. Save. Without an attended run after step 4 the source stays at **Check needed**, and a run with nobody there refuses it.
7. **user: the routine** (Setup step 6), with the wiki as its **only** repository and the prompt `/wiki:ingest <key> --unattended`, exactly. The source needs no connector.

**Read access doesn't stop writes** to the code repository: in a live test without the wiki plugin, an issue and a `git push` went through. In a wiki session the guard refuses both, but it is a guardrail, not a security boundary. So:

- Protect the code repository's branches (recommended).
- Where practical, connect Claude to an account with only the Read role there (in an organisation's repository; on a personal account's, collaborators can push). The cost: as far as Claude's docs show, Claude has one GitHub connection at a time, so every cloud session then runs as that account, and it must be able to push to the wiki's repository.
- The source's `check` warns when the account can push to the code repository, and goes on.

### Reader plugins

A reader that ships as a plugin with its own MCP server (the `onenote` reader, in `draitchbar/aitchbar-ai-tools`) loads in the cloud next to the wiki plugin. The OneNote reader redeems a refresh token held by the environment, so a routine can ingest with the user's machine off. The contract's Caveats say how the source runs there; this section is the environment.

**An environment of its own**, one per wiki that uses a reader with a token. The network secret below serves every session of its environment, so the plain `wikis` environment above stays free of it, and another wiki's sessions never get it. Keep other sources' scheduled runs (mail, chats) in a different environment: a run that reads mail or chats could otherwise use the token.

**Work accounts only.** The cloud route is for a work account; personal accounts in the cloud are not supported yet.

**Setup script**, the lines to add after the wiki-tools ones. The reader is cloned from its `main` branch, not pinned (the owner's choice, 2026-12-16): a snapshot holds the reader of `main` when it was built, so anything merged there runs with the token from the next rebuild on, with no step where you choose the commit. To pin it after all, add `git -C "$READER" checkout -q <commit>` after the clone (the refresh mode needs aitchbar-ai-tools `5dac5c5` or later). Replace `<tenant>` and `<client-id>` with the reader's app registration (the reader's setup page says how; they are not secrets, but keep them out of the wiki's repo and this page).

```bash
# reader: the onenote plugin from its main branch (not pinned; it handles the token)
READER=/opt/aitchbar-ai-tools
rm -rf "$READER"
git clone -q --branch main https://github.com/draitchbar/aitchbar-ai-tools.git "$READER"
test -f "$READER/plugins/onenote/.mcp.json"
echo "onenote reader at $READER/plugins/onenote from aitchbar-ai-tools $(git -C "$READER" rev-parse --short HEAD)"
# its config, for the user the session runs as (root, checked 2026-12-15)
mkdir -p /root/.config/onenote-graph
chmod 700 /root/.config/onenote-graph
printf '{"tenant": "<tenant>", "client_id": "<client-id>"}\n' > /root/.config/onenote-graph/config.json
chmod 600 /root/.config/onenote-graph/config.json
```

The reader updates only when the snapshot is rebuilt, after any change to the script (a comment will do); a push to its `main` doesn't reach a built snapshot. A session's reader commit: the guard refuses `git -C` on the clone, so Read `/opt/aitchbar-ai-tools/.git/refs/heads/main` (if missing, its line in `.git/packed-refs`), as step 5 does for wiki-tools.

**Environment variables:**

- `CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-tools/plugins/wiki:/opt/aitchbar-ai-tools/plugins/onenote` (`:`-separated).
- `ONENOTE_REFRESH_TOKEN=network-secret`. This is a mode word, not the token: it tells the reader to leave the token out of its request, for the proxy to add.
- `MCP_TOOL_TIMEOUT=900000`. Without it a cloud session stops waiting for a tool call after 60 seconds, and a `section-export` of a 135-page section took about 150 seconds (checked 2026-12-15: it timed out without the variable and finished with it). Checked in an interactive session, and in a scheduled run (2026-12-16): a 138-page `section-export` moved to the background and the run waited for it.
- Never `ONENOTE_ACCESS_TOKEN`: it wins over the refresh mode and would pin one hour's token.

**Network access:** Limited (the default), and under Allowed domains add `graph.microsoft.com` and `login.microsoftonline.com`. Without Graph the reader's `status` shows `working: false` (the proxy answers 403). The second is listed to match the reader's page; a secret's host is reachable at any level.

**The network secret** (user, in the environment's settings): type **Body parameter**, host `login.microsoftonline.com`, name `refresh_token`. The form offers an optional path prefix; setting it to the token path (`/<tenant>/oauth2/v2.0/token`) would narrow where the proxy adds the field. Not yet tried (the checks left it empty); if you set it, spell `<tenant>` as in `config.json` (a domain in one and a GUID in the other won't match). The value comes from `export-refresh`, which the user runs **in their own terminal** (the reader's README, "Cloud environments", "Get the token: `export-refresh`") and pastes straight into the secret form. Never into a session, the wiki, the setup script or a chat: it is a 90-day credential. The form shows the secret never again; to change it, delete it and add it again. If the form has no Body parameter type (Team and Enterprise Admins and Users get a shorter form), the fallback is the variable `ONENOTE_REFRESH_TOKEN=<the token>` in place of `network-secret`; then anyone who uses the environment can read it, the session and its model included. Don't use the fallback in a shared environment.

**The risk** (decision and reasons: `docs/adr.md`, 24):

- The secret serves every session of the environment. Any process in a session can send the token request and get a new refresh token back: `curl` to the token host gets the secret added by the proxy. The guard refuses shell text naming the token endpoint; it is a guardrail, not a boundary (Python with a built URL passes). Accepted for the user's own environment and private repository, with the reader's own app registration that holds only `Notes.Read` and `offline_access`.
- The session runs as `root`, so it can write the reader's clone. The reader is read-only by what it requests, but a changed clone would not be.
- The reader can list the whole notebook, not only the instance's sections. Only the contract keeps a session to those sections.
- What git gets: page ids, section paths, text hashes and, from the history, when pages changed. Titles and text stay out (`docs/dev/source-reference.md`, "State in the wiki's repository").

**The token's life.** Microsoft's figure (the same seed still worked a day later, checked 2026-12-16): up to 90 days from `export-refresh` for an app registered as a public client (Mobile and desktop applications, as the reader's setup does it); 24 hours for a single-page-app registration; less with federated sign-in. A password change ends it. Re-seed by day 80 (`export-refresh` prints both dates), and whenever Check reports a failed refresh ("re-seed the secret"): run `export-refresh` again and replace the secret.

**Revoking it**, one step, from Microsoft's documentation; **not yet tested in the cloud**:

- Sign out of all sessions (the user's "Sign out everywhere" at mysignins.microsoft.com, or an admin's "Revoke sessions"). It takes effect in minutes.
- Either ends every refresh token of the user, local sign-ins too: sign in again locally. Then delete the network secret. An access token already issued lasts about an hour more.

**Testing a branch before it is merged.** The setup script above clones `main`. To try a wiki-tools branch, replace `main` in the clone line's `--branch main` with the branch (the plugin's self-update then leaves it alone, **Keeping the plugin current**). A push to the branch doesn't rebuild the snapshot: change a comment in the script after each push. Then read the clone's commit as step 5 says, to see which commit the session runs. Change the line back to `main` after the merge.

**Committed settings.** A cloud session reads no user settings, so the reader's allow rules and the cache rules must be in the wiki's committed `.claude/settings.json`. The user prints them with `{wiki} sources settings` (a session can't write that protected file) and commits them from a terminal. Check in a session: `{wiki} sources check-settings` reports nothing missing.

**First checks in a session** (user: start it with this wiki only and this environment): the reader's `status` says `source` `ONENOTE_REFRESH_TOKEN`, `refreshMode` `network-secret` and `working` true (`signedIn` is always true in this mode); `{wiki} sources check-settings` and `{wiki} sources show <key>` report nothing missing. Before the first cloud ingest of a source already ingested locally, its state must be in the repo: one attended `/wiki:ingest <key>` on a local machine puts it there; until then a cloud ingest of the source stops with nothing changed. A source never ingested can start in an attended cloud session (an unattended run refuses a first ingest). The routine: step 6, with the prompt `/wiki:ingest <key> --unattended`.

### Keeping the plugin current

The snapshot keeps the plugin of the day it was built, for up to about seven days. So the plugin updates itself: its first `SessionStart` hook, `python3 -I -S -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/wiki.py hook cloud-update` (Python, `cloud_update.py`; the cloud VM has Python 3.13; at startup and resume, since a resumed session in a fresh container starts from the snapshot too; not on `/clear` or compaction), acts only in a cloud session (`CLAUDE_CODE_REMOTE=true`) and only when the plugin folder is `plugins/wiki` of a git clone, as the setup script makes it.

- **On `main`** (as the setup script leaves it): it fetches `main` from GitHub and fast-forwards the clone, so the plugin's files are `main`'s latest commit; git removes what the commit no longer has. The session start then shows `wiki plugin updated <old> -> <new>` (short commits); nothing when the plugin is already current.
- **Anything else** (another branch, a detached commit): left alone. For now `main` is the only branch followed.
- **Fails open, fast:** the fetch stops after 15 s; any failure (no network, a clone that can't fast-forward, a clone git can't read, e.g. dubious ownership) leaves the clone as it was, says `wiki plugin: update check failed; this session runs <old>` and the session goes on. Git runs in a cleaned environment, as `{wiki} save`'s; it keeps `HOME` and the proxy variables, which the fetch needs.
- **Limit:** every session starts with the snapshot's `hooks.json`, which Claude Code reads before the update, until the snapshot is rebuilt (up to about seven days); a change that needs `hooks.json` and its scripts to move together runs mismatched until then (wiki-tools keeps its `hooks.json` changes working with the previous launch lines for a week). In the session where the update happens, the other `SessionStart` hooks (the schema, the sync status) start alongside it and may run the old version. From the first tool call on, the guard and the scripts are the new version; the skills' and agents' descriptions are probably read at startup, so their lists may be the old ones (**Still to test**). The context's guard line then names the commit from before the update, at each start until the snapshot is rebuilt; `/clear` loads the schema again from the updated plugin.
- **A snapshot from before 2026-11-30** still runs the old lines, whose scripts are gone: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/cloud-update.sh"`, `bash "${CLAUDE_PLUGIN_ROOT}/scripts/schema.sh" wiki-conventions` and `wiki-layout`, `bash "${CLAUDE_PLUGIN_ROOT}/scripts/sync-status.sh"`, and the guard line that sources or runs `scripts/py-launch.sh guard`. The old `SessionStart` lines may fail open: no update, no schema, no status, and the session goes on. The guard line fails closed: `py-launch.sh` is a tombstone that refuses every call (exit 2), with `wiki guard: this cloud environment's snapshot is too old; rebuild it`. Rebuild the environment: change its setup script (a comment will do) so the snapshot is made again.
- **Trust:** every cloud session runs the latest commit of wiki-tools' `main`, the same trust as cloning `main` in the setup script, without the week's delay: a bad commit on `main` reaches the next cloud session at once.
- **An environment made with the earlier setup script** (it copied the plugin to `/opt/wiki-plugin`): the update can't work there, and the session start says `wiki plugin: this environment copies the plugin, so it can't update; see the setup script in cloud/SETUP.md`. In the environment's settings, replace the setup script with the one above and change the variable to `CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-tools/plugins/wiki`; the changed script rebuilds the snapshot.

Decision: `docs/adr.md`, 19, in wiki-tools.

## What was checked

A spike on 2026-11-21, Claude Code 2.1.330, in an environment with this setup (its script also tried other ways of fetching the plugin), in a throwaway session and in a real wiki; results in `tests/live/results.md` in wiki-tools.

- The setup script took about 10 s; a later session reused the snapshot ("Setup script cached from previous run").
- A public repository outside the session can be cloned (`git clone`, `raw.githubusercontent.com`, and `claude plugin marketplace add`); in a session, `codeload` archives get 403.
- With the variable set, the plugin loaded as `wiki@inline`: the model-invocable `wiki:` skills, both schema files (about 1,500 and 1,300 words), the sync status in a wiki, `${CLAUDE_PLUGIN_ROOT}` filled in.
- The guard refused `git push` (plain and through `eval`), writing `.claude/settings.json`, and any command naming `claude`; it let an ordinary Write through. `{wiki} sources list` and `due` and `{wiki} wiki-check` ran.
- A routine whose prompt is `/wiki:lint` or `/wiki:ingest all --unattended` started the skill. The unattended ingest skipped a Gmail source (Check needed), failed a Proton source cleanly (reader missing), wrote and committed nothing, and sent a push notification with its summary.
- Repo-declared plugins and the routines API's `enabled_plugins` field don't bring a plugin in; a session can't start a nested `claude` to test one (auto mode refuses it).
- The plugin's self-update (**Keeping the plugin current**): a session from a snapshot behind `main` ran the newest `main` and showed the update line once (2027-01-02).

## Still to test

- **A failing setup script.** The hook for it (Setup step 3) is built and was run in Claude Code 2.1.358 with the cloud's variables set by hand: every call refused without the plugin, none with it. Not tried in the cloud itself: a session whose setup script exits 1.
- **Saving results** (built 2026-11, `{wiki} save`, Setup step 7; decision: `docs/adr.md`, 18, in wiki-tools). Checked in cloud sessions: `origin`'s URL form, the proxy's git settings, the shallow clone and the session's own branch, which the script is built for (2026-11-25); a save to the default branch through the proxy, `gh api` through the proxy for the ruleset check, and the guard's permission prompt for `{wiki} save --allow` in auto mode in the web UI (2026-11-26); `origin/<base>` moves with a save, so `git log origin/<base>..HEAD` is empty after one (2026-11-27). Routines saved to the default branch with no stalled prompt (2026-12-09, 2026-12-16). Not tried in the cloud: a change that needs permission, in a routine, goes to a holding branch with a draft pull request (`gh api -X POST …/pulls`). The holding branch and the next run's stop work in a local test (2027-01-02); if the pull request can't be opened, the save says so and names the branch to open one for. `curl` or Python can reach GitHub's API past the guard: a guardrail, not a boundary (`docs/adr.md`, 3, in wiki-tools). The GitHub connector's tools (`push_files`, `create_pull_request`, `merge_pull_request`) stay refused by the guard, as do `gh api` and `gh pr`.
- **Connector sources.** Gmail, Microsoft 365 (Teams) and Jira through claude.ai connectors in a cloud session or routine: built (2026-11): with cloud sessions on, the committed settings carry both names from `${CLAUDE_PLUGIN_ROOT}/sources/connectors.md`, and Check falls back to the cloud name (decision and reasons: `docs/adr.md`, 17, in wiki-tools). Seen in a session, 2026-11-27: the readers' tools ran without a prompt (Jira search and read, Microsoft 365 list and read, Gmail search and read), and every tool the wiki denies under its cloud name was missing from the session's tool list (Outlook, `get_me`, `search_people`, Teams send and reply, Atlassian's `execute*` dispatcher), which is what a deny rule does to a whole tool; there was no Google Drive connector, so its cloud name is still unknown. Still pending: the same in an auto-mode routine; each connector's short tool names match on both surfaces (the cloud side was compared on 2026-11-25); no settings warning for an allow rule naming a tool absent locally; a locally bound wiki ingests in a cloud routine. Atlassian connects since 2026-11-24. A plugin synced from the claude.ai account failed to reach its own MCP server through the session's network proxy.
- **Git identity.** Commits are made as `Claude <noreply@anthropic.com>`, author and committer, from the VM's `/root/.gitconfig`, not the user; no `GIT_AUTHOR_*` or `GIT_COMMITTER_*` variables are set, and a merge made with `--no-edit` has no `Claude-Session:` trailer (seen 2026-11-27).
- **Cloud-only tools.** The guard doesn't classify the cloud's own tools, so each passes to Claude Code's own permission policy, which may not ask (an accepted risk: `docs/adr.md`, 3, in wiki-tools; not seen live since the guard stopped refusing them): `ListConnectors`, `ListPlugins`, `ListSkills`, `SearchMcpRegistry`, `SearchPlugins`, `SearchSkills`, `SuggestConnectors`, `SuggestPluginInstall`, `SuggestSkills`, `PublishPlugin`, `ShowOnboardingRolePicker`, `McpTaskResumePolling`, `McpTaskShowQuestion`, and the session tools (`mcp__claude-code-remote__*`, `mcp__ccd_session__*`, `mcp__ccd_session_mgmt__*`, `mcp__ccd_window__*`). The GitHub connector's instructions appear in the context, but no `mcp__github__*` tool was listed; the guard refuses those. In a wiki with a `github-prs` source, the guard limits `add_repo` to the instance's repository with read access, and refuses `register_repo_root` (**A scheduled `github-prs` wiki**).
- **A scheduled `github-prs` wiki** (built 2027-01-01). A spike on 2026-12-31 saw a routine attach and read a private repository with nobody there, with a test script, not this source (`tests/live/results.md`). Still to check live:
  - whether the account lookup (GitHub's `user`) answers before the repository is attached: the source asks it first;
  - one attended cloud run;
  - two scheduled runs with nobody there, one of them with something new, saved;
  - the folder, settings and guard after the session gets a rebuilt container.
- **Sources and the cloud.** The contracts' `platforms` don't know the cloud (`{wiki} sources show` does). Seen 2026-11-27: a `onenote` source bound to a reader in the user's `~/.claude/skills` (a `pwsh` script; no `pwsh` in the VM) was shown as valid, available on linux, with the cloud name "the same", so `/wiki:ingest all` tried it. Since then `wiki.py sources` reports an instance whose `reader` items are all local commands as not available in a cloud session, and `due` skips it; one whose required operation has no connector item is out the same way (since J1; a mix stays available only while every required operation has a usable item).
- **Teams file snapshots** (`{wiki} file-snapshot`) live in `~/.cache/wiki-sources/`, empty in each new VM (a type whose contract says `snapshot: repo` keeps its state in the wiki's repo instead): the folder walk falls back to the citation check every time, so an edit that keeps a file's size goes unseen.
- **Two machines ingesting the same source.** A cloud session ingested Gmail for a day another machine had already ingested and saved; `/wiki:save`'s merge then gave five conflicted pages of near-duplicates, and some duplicates merged cleanly and had to be removed by hand (2026-11-27). Nothing warns before such an ingest; `{wiki} save --update` before an attended ingest avoids it.
- **Reading fetched files.** `pdftotext` (`/usr/bin/pdftotext`) and LibreOffice (`soffice`) are in the VM, and Python 3.13 (seen 2026-11-27); not yet tried on a fetched file.
- **Proton Drive.** Researched, not built: a password-protected public link read through Proton's SDK without an account, or the reader's session kept in a 1Password vault (a service account) and written back after each refresh, with a viewer-only Proton account. A session stored read-only in an environment variable lasts one run at most, since Proton's refresh tokens work once. Either route also needs `wiki.py sources` to accept a local-command reader in a cloud session, which it refuses today.
