# Setup

Installing wiki-tools on a machine, setting up a wiki, and the known limits.

**TL;DR**
- Per machine: git, Python 3.11 or later (Windows: more, see the table), and this marketplace added to Claude Code or Copilot CLI. Enable the plugin per wiki, never for your user.
- A new wiki in Claude Code: `claude plugin install wiki@wiki-tools --scope project` in its folder, then `/wiki:init <what the wiki is for>`. Without Claude Code, follow "Copilot only".
- You install and commit `.claude/settings.json` and the files under `.claude/sources/`: the guard keeps Claude from them.
- Saving to a remote and cloud sessions are off until you turn each on in the wiki's committed `.claude/settings.wiki.json`.
- Unattended runs use Claude Code; Copilot CLI is supported interactively only.
- OCR: Linux only.

## Per machine

Install from GitHub: `claude plugin marketplace add draitchbar/wiki-tools` (Claude Code) or `copilot plugin marketplace add draitchbar/wiki-tools` (GitHub Copilot CLI; see Copilot only, below). Claude Code keeps its own copy of the plugin. To update it, run `claude plugin marketplace update wiki-tools` (refreshes the marketplace's listing), then `claude plugin update wiki@wiki-tools --scope project` in each wiki, and restart `claude` there. Copilot CLI may run Claude Code's copy: in a wiki whose `.claude/settings.json` enables the plugin, on a machine where Claude Code has it installed for that wiki, a Copilot session ran the copy under `~/.claude/plugins/cache/` (seen 2026-12-06, Copilot CLI 1.0.121 on Windows, with Copilot's own `wiki@wiki-tools` off; inferred from which copy's guard answered, and from the claude update fixing it). There `claude plugin update wiki@wiki-tools --scope project` updates both clients, and `copilot plugin update` changes nothing. Copilot's own copy, where it runs one: `copilot plugin marketplace update wiki-tools`, then `copilot plugin update wiki@wiki-tools`, and restart `copilot` (a marketplace added from a clone's folder is loaded live: nothing to update). Which copy a session runs: the first line of its session context, `Wiki guard: active (<commit>)`, names its commit, and the plugin root is its folder. Copilot's copy installed from GitHub shows `unknown`: it holds only `plugins/wiki/`, with no git folder and no commit in its folder name; its root is under `~/.copilot/installed-plugins/` (live check L8). If the two clients run different copies, keep them about as new: an older copy reads a binding's newer forms as broken (`/wiki:bind-reader` prints the update lines). Automatic updates are off by default for a marketplace like this one; `/plugin`, tab Marketplaces, turns them on. To change the plugin, run it from a clone instead (`docs/development.md`, "Running the plugin from a clone").

| | Linux | Windows |
|---|---|---|
| Prerequisites | git, bash, Python 3.11 or later (`python3`; standard library only) | Git for Windows (Git Bash), Claude Code runs hooks in Git Bash; Python 3.11 or later from python.org (installed with its `py` launcher: the hooks start `py -3`), with the `python3` App execution alias turned off in Settings; PowerShell 7.x for Copilot CLI (Windows PowerShell 5.1 is not supported); Git Bash is needed only for Claude Code's hooks and for a wiki's own local `.sh` source types |
| OCR | `sudo apt install ocrmypdf` plus the Tesseract language packs your documents need (e.g. `tesseract-ocr-dan`); `/wiki:ingest` passes the languages from the wiki's CLAUDE.md | none; scans are read as page images where Poppler's `pdftoppm` is installed, else listed as unread ("Known issues") |
| Sources | whatever the wikis' source types need, listed in each type's Caveats; e.g. codebase: a git clone of the repository, and `gh auth login` for the account in `gh_user`; Proton Drive: a Proton Drive reader, e.g. the `proton` plugin from `aitchbar-ai-tools`, installed and bound through its MCP server (`uv` on the machine, the `proton-drive` CLI on the PATH the client starts with, signed in by you in a terminal with `proton-drive auth login`, as its README says; `/wiki:bind-reader` drafts the rules); a reader plugin that ships an MCP server (`onenote`, `proton`): install it (`claude plugin install onenote@aitchbar-ai-tools`, or `copilot plugin install …`), sign in in a terminal as its setup page says, then `/wiki:bind-reader <key>` in each client (the wiki binds the plugin's MCP tools; no clone, script path or per-command rule in your user settings, and an old OneNote or Proton binding is rebound once, `docs/sources.md`); Jira: a Jira reader, e.g. the claude.ai "Atlassian MCP" connector connected, its read tools allowed and its write tools denied in your settings, and in Copilot CLI Atlassian's remote MCP server on `https://mcp.atlassian.com/v2/mcp` (Copilot only, below); Google Drive: a Drive reader, Google's own MCP server ([google-setup.md](google-setup.md); both clients) or, in Claude Code, the claude.ai Google Drive connector connected, its read tools allowed and its write tools denied in your settings (`/wiki:bind-reader` drafts the rules); Gmail: a Gmail reader, in Claude Code the claude.ai Gmail connector connected, its read tools allowed and its write and draft tools denied in your settings (`/wiki:bind-reader` drafts the rules), or in both clients Google's own MCP server ([google-setup.md](google-setup.md); no attachment download); Microsoft Teams: a Microsoft 365 reader, e.g. the claude.ai Microsoft 365 connector connected (Graph permissions in `docs/sources.md`), its read tools allowed and its write, Outlook and people tools denied (`/wiki:bind-reader` drafts the rules); in Copilot CLI, Work IQ (Copilot only, below); OneNote: a OneNote reader, e.g. the `onenote` plugin from `aitchbar-ai-tools`, installed and bound through its MCP server (for a work account a config file with an app registration that has only `Notes.Read`; signed in by you in a terminal with the line its `status` prints, as its setup page says; `/wiki:bind-reader` drafts the rules) | the same |

Don't install or enable the plugin at user scope. Each wiki enables it in its own committed `.claude/settings.json` (see `plugins/wiki/templates/project-settings.json`).

## Setting up a wiki

1. Create the folder (e.g. `mkdir ~/wikis/<name>`) and `cd` into it.
2. `claude plugin install wiki@wiki-tools --scope project`. This enables the plugin for this folder only, in `.claude/settings.json`.
3. Start `claude` and run `/wiki:init <what the wiki is for>`.

In skills, messages and the session context, `{wiki}` stands for the call of the plugin's one entry point (`<py> -I -S -X utf8 '<plugin>/scripts/wiki.py'`) and `{plugin}` for the plugin's folder; the session context's header gives both, filled in (`docs/skills.md`). So a wiki needs no fixed clone path.

### Copilot only (no Claude Code)

Checked live on Windows 11 with Copilot CLI 1.0.118 and Claude Code 2.1.334 (2026-12-02) for `raw` and `local-folder`; the other source types were checked on Windows by 2026-12-24, and Copilot CLI on Linux per source not at all (`docs/development.md`, "Agents"). A fresh machine (L8) and the save prompt with `--allow-all` and in `assisted` mode (L4; plain default mode and `--autopilot` not run) were checked live on 2026-12-06 with Copilot CLI 1.0.121 (`tests/live/results.md`). A save that needs your permission (one that changes `CLAUDE.md`, `.gitignore`, `templates/` or another path outside the content folders) asks before it pushes: with `--allow-all` the prompt still comes to you; in `assisted` mode Copilot's reviewer answers it (below).

1. Install git, Python 3.11 or later (Windows: from python.org or the Python install manager, either provides `py`), PowerShell 7.x on Windows (5.1 is not supported) and Copilot CLI.
2. `copilot plugin marketplace add draitchbar/wiki-tools`, `copilot plugin install wiki@wiki-tools`, then `copilot plugin disable wiki@wiki-tools`: `copilot plugin list` shows `wiki@wiki-tools [disabled]`. Never enable it for your user: its guards and skills would then run in every Copilot session, not only in wikis. The wiki's settings turn it on there (step 3): Copilot CLI reads `enabledPlugins` from `.claude/settings.json` (it ignored `extraKnownMarketplaces` in live check L8), and a repository's `enabledPlugins` overrides the user's value for the same plugin (GitHub's Copilot CLI configuration reference, "Repository settings"). Checked live on 2026-12-20 on Linux (`tests/live/results.md`, "Copilot plugin per wiki"): disabled for the user, the plugin loaded in a wiki and not outside one. Without the install, a fresh Copilot home doesn't load it from the wiki's settings (live check L8), although GitHub's reference says such a plugin auto-installs. Reader plugins are added as directory marketplaces from their clones.
3. New wiki: `git init`, then save this (the plugin's `templates/project-settings.json`) as `.claude/settings.json` in the wiki; if you have a clone of wiki-tools, copy it instead (`cp <wiki-tools>/plugins/wiki/templates/project-settings.json .claude/settings.json`, or `Copy-Item` in PowerShell). It enables `wiki@wiki-tools` and has `extraKnownMarketplaces` for it, so Claude Code on a fresh machine can load the plugin from the wiki's settings alone, and Copilot CLI turns on its disabled install (step 2).
   ```json
{
  "permissions": {
    "allow": [
      "Bash(git status *)",
      "Bash(git diff *)",
      "Bash(git log *)",
      "Bash(git add *)",
      "Bash(git commit *)",
      "Bash(pdftotext *)",
      "Read(~/.cache/wiki-sources/**)"
    ],
    "deny": [
      "Bash(git push *)"
    ]
  },
  "enabledPlugins": {
    "wiki@wiki-tools": true
  },
  "extraKnownMarketplaces": {
    "wiki-tools": {
      "source": {
        "source": "github",
        "repo": "draitchbar/wiki-tools"
      }
    }
  }
}
   ```
4. Start `copilot` in the folder and trust it with "remember" (in a folder it doesn't trust, Copilot loads no plugin, so no guard), then `/wiki:init <purpose>`, `/wiki:add-source`, then `/wiki:bind-reader <key>` for a tool-neutral source. The model can't start `init` and `add-source` (they are manual-only); you type them.
5. Install the files `/wiki:add-source` drafts in a terminal outside the session, run from inside the wiki folder, with the file as an argument: `py -3 -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>` (PowerShell; `python3 ...` on Linux). On Windows, a pipe or a redirect without a file argument is refused (no terminal to answer the prompt on): pass the file. A tool-neutral source's MCP reader: the guard lets through only the tools the instance binds as `mcp:<server>/<tool>` items (their exact Copilot names, `<server>-<tool>`), but Copilot still asks before an MCP call it has no saved approval for, a hook's allow notwithstanding. At each bound read tool's first prompt choose "Yes, and don't ask again" (never for a write tool, `docs/guard.md`); step 6 saves the rest.
   `/wiki:bind-reader <key>` binds in the same order as in Claude Code: it drafts the instance file, keeping the items Claude Code uses and adding Copilot's (`mcp:<server>/<tool> @copilot`, without `@copilot` when Claude Code has the same server under the same key), with the reader's write tools in `reader_deny`; you install it (there are no settings lines to paste in Copilot); then it tests each operation, and its last call is one call of a denied write tool, with no arguments, which the guard must refuse (skipped under `--allow-all`, `--yolo` or autopilot). It ends with the line that updates Claude Code's copy of the plugin and the commit line.
   Teams: install the Work IQ plugin (`copilot plugin install workiq@copilot-plugins`; this command not yet checked live), sign in when it asks; bind its server `workiq`, not a Copilot connector (the guard refuses those); allow `workiq(fetch)` and `workiq(fetch_blob)` once at their first prompt. Teams in Copilot is to be confirmed by step T's done run.
   Jira: add Atlassian's remote MCP server, `https://mcp.atlassian.com/v2/mcp`, to `~/.copilot/mcp-config.json` (or a project `.mcp.json`), under a server key with no `__` and no `github`, and sign in with `/mcp auth <server>` (OAuth). Not `/v1/mcp` (other tool names, removed 2027-03-01), and not a Copilot connector (the guard refuses its tools). Keep a literal `$` out of its args and headers: Copilot expands `$VAR`.
   Google Drive and Gmail: add Google's server `google_drive` or `google_gmail` and sign in ([google-setup.md](google-setup.md)), then bind it. Gmail attachments can't be fetched in Copilot: save the ones the wiki needs to `raw/`.
6. Save the wiki's allows as Copilot's approvals, so Copilot asks less for what Claude Code already allows: once the wiki's `.claude/settings.json` has its lines and the sources are installed and bound (and again after a new source or binding), run in a terminal outside the session, from inside the wiki folder, `py -3 -I -S -X utf8 '<plugin>/scripts/wiki.py' copilot-allows --write` (PowerShell; `python3 ...` on Linux). Without `--write` it only lists what it would add (exit 1 when something is missing, 0 when up to date). It adds to the wiki's entry in Copilot's `permissions-config.json` (under `COPILOT_HOME` when set, else `~/.copilot`; start Copilot once first) and never removes one (linked worktrees share the main one's entry; Copilot may be running): each allowed command Copilot can approve no wider than the rule (`Bash(git add *)` as `git add`, `Bash(pdftotext *)` as `pdftotext:*`), and each bound `mcp:<server>/<tool>` item but those a `reader_deny` or a settings MCP deny names and those the guard never opens in Copilot (`github` in the name); it lists each allow it skips and why: read-only git, which Copilot runs unasked, and what Copilot goes on asking for (`Read`, `Edit` and `Write` rules, deeper rules, paths, globs and quotes, command runners and interpreters, a rule whose approval would cover a deny). Why it works this way: `docs/development.md`, "Agents". The old file is kept as `permissions-config.json.bak`. Denies stay in the guard: Copilot reads none from that file. `/wiki:init`'s check (`{wiki} wiki-check`) says when the wiki's entry lacks some (INFO, with this line), and nothing on a machine without a Copilot folder.
7. Daily: start `copilot` in the wiki's folder (`claude` for Claude Code). Copilot is supported interactively, with its default prompts or in `assisted` mode. Unattended Copilot runs (`-p`, `--autopilot`, `--allow-all`) are not supported (`docs/adr.md`, 21), and nothing enforces that: Copilot CLI (1.0.118) hands a `-p` prompt's `/wiki:<skill>` to the model as words, its skill tool refuses a manual-only skill, and the model may then do the work without the skill's rules (#170); in a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard. In an interactive session `--allow-all` is fine: a save that needs your permission still asks you (L4). `--autopilot` wasn't checked: leave it off for such a save. Run unattended with Claude Code: `claude -p "/wiki:ingest all --unattended"`, a routine, or a cloud session.

In Copilot CLI's `assisted` permission mode (`defaultPermissionMode: "assisted"` in its settings), a skill's file reads and page edits are approved without asking, but its final `git add` and `git commit` shell command asks for confirmation once (seen with Copilot CLI 1.0.118, `/wiki:ingest` in a new wiki). Answer with a plain "yes", not an "always" option, so the default prompts stay visible. A save that needs your permission: the reviewer answers the guard's prompt itself, approving it when you said yes to the skill's question in chat and asking you when you hadn't (L4, Copilot CLI 1.0.121). In this mode your yes in chat is the approval.

Both clients can use the same wiki: register the marketplace in each; a source is bound once per client only when the clients use different readers.

`/wiki:init` works in three modes:
- **New** (empty folder): grills you on scope, researches the domain, shows the full plan (CLAUDE.md, page types and templates, sources) and creates the raw/wiki layout after your go.
- **Adopt** (folder with content): the same, plus a move table that brings existing notes into `wiki/` (with `git mv` and frontmatter) and source files into `raw/`.
- **Check** (already set up): runs `wiki.py wiki-check` and reports what's missing; it also lists Markdown files outside the layout (INFO, not a failure). Run outside a git repo in a folder whose settings enable the plugin, it says the wiki isn't initialised yet and points to `/wiki:init`.

In new and adopt mode, before asking or writing anything, `/wiki:init` checks that git has a commit identity (`git config user.name`, `user.email`) and stops with the fix if not, since setup ends with a commit. Check mode skips this.

Only you can start `/wiki:init` (`disable-model-invocation`). Claude can run its check itself: `{wiki} wiki-check` (read-only; the guard allows it). A test plan sent to a wiki session therefore uses `wiki-check`, or marks `/wiki:init` as a step the user runs.

`raw/` is the only built-in source. Every other source is chosen during init with the same flow as `/wiki:add-source`.

It ends with a guide for the steps only you can do, because the guard blocks Claude from them: pasting `.claude/settings.json` (from `plugins/wiki/templates/project-settings.json` plus the sources' rules) and the files under `.claude/sources/`, committing them and restarting `claude`. Setting up the git remote and pushing is also yours (Optional: the wiki on GitHub, below), unless you turn on saving, which lets `/wiki:save` push for you (Optional: saving from Claude, below).

Sources start at `last_checked_<key>: never`. The first `/wiki:ingest <key>` of each source checks it, asks for a starting point and reviews the data model (folders, page types, templates) against the wiki's purpose.

The shared starting template for people and organisations is `plugins/wiki/templates/pages/entity.md`; every other page type is designed per wiki by `/wiki:init`.

### Optional: the wiki on GitHub

A private GitHub repository gives the wiki an offsite copy, and a ruleset stops anyone from force-pushing over its history or deleting its main branch by accident. You run every step in a terminal; the guard stops Claude from pushing. The ruleset is also what saving from Claude requires on GitHub (below).

1. **Create the repository and push:** `gh repo create <org>/<wiki> --private --source=. --remote=origin --push` (just `<wiki>` for your personal account). Private, because a wiki is meant for you alone or a chosen group of contributors, never for everyone.
2. **Add the ruleset.** Save this as `ruleset.json`, outside the wiki or deleted afterwards:
   ```json
   {
     "name": "protect-default-branch",
     "target": "branch",
     "enforcement": "active",
     "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
     "rules": [ { "type": "deletion" }, { "type": "non_fast_forward" } ],
     "bypass_actors": []
   }
   ```
   Then: `gh api repos/<org>/<wiki>/rulesets --method POST --input <path>/ruleset.json`.
   - `non_fast_forward` refuses force pushes, and `deletion` refuses deleting the branch. Ordinary pushes work as before; there's no pull-request flow.
   - With an empty `bypass_actors`, the rules apply to admins too. That's deliberate: an admin who really means to force-push turns the ruleset off under Settings → Rules first.
   - `~DEFAULT_BRANCH` means whatever the default branch is, so it still applies if `master` is renamed to `main`.
   - **Plan:** GitHub documents rulesets on private repositories for Pro, Team and Enterprise Cloud only. On a Free plan, the ruleset may be saved without being enforced, so check that Settings → Rules doesn't say it isn't enforced. Saving from Claude checks it, so it isn't available for such a repository.
3. **Force-push deny rules (optional).** The settings template already denies every `git push` (`Bash(git push *)`), and the guard refuses pushes too, so today these add nothing (saving from Claude pushes through `wiki.py save`, never `git push` by Claude, and keeps the blanket rule). If a wiki ever lets Claude push, keep these in `permissions.deny` in `.claude/settings.json`, in place of the blanket rule:
   ```
   "Bash(git push --force*)",
   "Bash(git push -f*)",
   "Bash(git push * --force*)",
   "Bash(git push * -f*)",
   "Bash(git push *+*)"
   ```
   The last rule catches a force push written as a refspec (`git push origin +main`). Bash rules only match how a command is written, so `eval "git push --force"` gets past them (`docs/adr.md`, 3). The ruleset is what actually holds.

**What a ruleset can't do:** stop someone deleting the repository. An org owner can restore a deleted org repository within 90 days. Your local clone is a full copy, and an occasional `git bundle create <path> --all` (stored outside the wiki) is a single-file backup.

### Optional: saving from Claude

With saving on, Claude saves the wiki's commits to its remote with `/wiki:save`, and a scheduled `/wiki:ingest … --unattended` brings in the remote's changes at its start and saves at its end. Claude still never runs `git push`: the core script `wiki.py save` (`{wiki} save`) pushes, only to the default branch at the URL pinned in the wiki's committed `.claude/settings.wiki.json`, never forced (`docs/adr.md`, 18). In a cloud session it is what keeps a session's work: an idle VM is thrown away with every commit not pushed. In a wiki session, `/wiki:init` (check mode) walks you through these steps.

1. **The remote, with the default branch on it.** Create it and push once yourself (`wiki.py save` refuses a remote that has no such branch yet).
2. **The host refuses force pushes and deletion of that branch.** `wiki.py save` relies on it: a save merges, so its pushes are fast-forwards, and the host is what stops anything else.
   - **GitHub:** the ruleset above. `wiki.py save` checks it before every save with `gh api repos/<owner>/<repo>/rules/branches/<base>`: it wants the `non_fast_forward` and `deletion` rules, and you mustn't be able to bypass them (`current_user_can_bypass` is `never`, so no bypass actors); otherwise it refuses and points here. `gh` must be installed and signed in wherever saving runs (a cloud session's proxy supplies the login). A private repository on GitHub Free: the ruleset isn't enforced, the check fails, and saving isn't available there until the plan or the visibility changes.
   - **GitLab:** protect the default branch (Settings → Repository → Protected branches) with "Allowed to force push" off; a protected branch can't be deleted.
   - **Gitea, Forgejo:** a branch protection rule for the default branch (Settings → Branches), with force pushes off; a protected branch can't be deleted.
   - **A bare repository you host** (a server or a shared folder): `git -C <repo.git> config receive.denyNonFastForwards true` and `git -C <repo.git> config receive.denyDeletes true`.
   - On these other hosts `wiki.py save` can't check and prints a reminder with each save: confirm the setting once, when you turn saving on.
3. **Two lines in the wiki.** `.gitignore`: `!.claude/settings.wiki.json` (without it the config can't be committed); `.gitattributes`: `wiki/log.md merge=union` (both sides of a merge prepend to the log; git's built-in union driver keeps both, with no setup on any machine). `/wiki:init` writes both into new wikis; in an older wiki Claude adds them and commits them.
4. **The config,** which you write (it is protected; Claude shows the content): the `save` section of `.claude/settings.wiki.json`, the wiki's settings file (one section per feature: `save` here, `cloud` for cloud sessions, below; other top-level keys are left for later features)
   ```json
   {
     "save": {
       "enabled": true,
       "url": "https://github.com/<owner>/<wiki>",
       "base": "main"
     }
   }
   ```
   Here `main` stands for the repository's default branch: write `master` (or whatever it is) if that is the default branch.
   - `url`: the remote's full URL, `https://…`, `ssh://…` or the scp-like form (`git@github.com:<owner>/<repo>.git`). A wiki that runs in a cloud session needs the `https://github.com/<owner>/<repo>` form: there it must equal the session's `origin`.
   - `base`: the default branch (`main`, `master`, …).
   - `content_paths` (optional): the paths a save pushes freely, default `["wiki/", "raw/", "outputs/", "open-questions.md"]`; a trailing `/` is a folder. A save takes them from the remote branch's config when it has one, so a local change to them takes effect only once you have pushed it.
   - `enabled: false`, no `save` section, or no file turns saving off. A file in the first, flat format (`enabled`, `url`, `base` at the top level) counts as no `save` section; wiki-check says to move them under `save`.
5. **Commit and push it yourself:** `git add -- .claude/settings.wiki.json && git commit -m "Turn on saving" && git push`. The script reads the config from the commit, never from the working tree, and refuses a working-tree copy that differs; a later change to the file, to any of its sections, is a path that needs your permission, and a pin the remote doesn't share is refused.
6. **Check:** `/wiki:init` (check mode, or Claude runs `{wiki} wiki-check`) reports `saving is on`; `/wiki:save --check` says what a save would push and pushes nothing.

What a save does with each path, and how you give permission:
- **Content** (`content_paths`): pushed.
- **Everything else** (`CLAUDE.md`, `.gitignore`, `.gitattributes`, `templates/`, `.claude/…`, `.github/…`, `.githooks/…`, `.mcp.json`), and these control files at any depth even inside the content folders (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/`, `.mcp.json`, `.gitattributes`, `.gitignore`, `.github/`, `.githooks/`), and the save config itself: needs your permission. `/wiki:save` shows you the diff and the commits that made the change, and runs `{wiki} save --allow <those paths>`; the guard then asks you, with Claude Code's permission prompt. Answer a plain Yes if the diff is what you want saved, never "don't ask again". An unattended run can't ask: it pushes to a holding branch `claude/wiki-<12 hex>` instead (on GitHub with a draft pull request), and merging it is your permission. While such a branch is on the remote and its last commit isn't in the default branch, unattended runs neither start nor save: merge it, then delete the branch (after a squash merge its commits aren't in the default branch, so it still counts until deleted). Tip: on GitHub, turn on Settings → General → "Automatically delete head branches", so a merged holding branch is deleted with its pull request; rejecting a change still means closing the pull request and deleting the branch yourself. Only `claude/wiki-<12 hex>` names count. A path `--allow` can't carry (spaces, quotes, glob or other special characters, a leading `-`; the word `push` when the call also holds the word `git`, as in a plugin folder named `git`, which the guard refuses as a git push) can't be allowed interactively: rename it, or let it go through a holding branch. One `--allow` call carries at most 50 paths and 2000 characters (the guard's limits); a larger change goes through a holding branch.
- **Symlinks and submodules:** never saved.
- **Source state in the repo:** a source type that keeps its state in the repo (`onenote`, `google-drive`) has a file `raw/state/<key>.tsv`: URIs, paths and hashes or modified times, no text. It is committed content written by scripts (`{wiki} file-snapshot`), never by hand; a save pushes it like the rest of `raw/`. Keep it out of `.gitignore` (`docs/sources.md`, "Moving to repo state").

Conflicts are merged, never rebased: save resolves the parts fixed rules decide, Claude resolves the rest by the same rules and logs each merge in `wiki/log.md` (`docs/skills.md`, "Saving"). A session start (and `/wiki:sync-status`) shows an `unsaved:` line when local commits change paths that need your permission and aren't in the remote's branch as last fetched. A local session's start (and `/clear`) first fetches the branch checked out, for at most 5 s, and says when your clone is behind its upstream, has commits not pushed, or both; it never pulls, so run `git pull --ff-only` yourself when it says so. Changes an unattended run held on a holding branch show there too until you merge that branch and the wiki is updated. Personal data in the pushed content is an accepted risk (the wiki is private); lint and wiki-check findings never block a save.

## Google's MCP servers

Gmail, Drive, Calendar and Tasks through Google's own servers, in Copilot CLI and Claude Code: [google-setup.md](google-setup.md), step by step.

## Cloud sessions

A wiki can run in a Claude Code cloud session (claude.ai/code on the web or phone, or a routine on a schedule) when its environment brings the plugin: a setup script clones wiki-tools and `CLAUDE_CODE_PLUGIN_DIRS` loads `plugins/wiki/`. The guided setup, what was checked and what is still untested: `plugins/wiki/cloud/SETUP.md`. In a wiki session, ask Claude to walk you through it; it reads the page from the plugin. A cloud session's commits last only once saved: turn on saving (Optional: saving from Claude, above). To reach a wiki on your own machine from the web or phone instead, Remote Control works unchanged.

Cloud sessions are off for a wiki until you turn them on (`docs/adr.md`, 25): `{"cloud": {"enabled": true}}` in the wiki's committed `.claude/settings.wiki.json`, beside any `save` section, written and committed by you (it is protected), with `!.claude/settings.wiki.json` in `.gitignore` if git ignores the file (`plugins/wiki/cloud/SETUP.md`, step 3, "Turn cloud sessions on").

- **While they are off, in a cloud session:** `{wiki} sources` runs no source, `raw` included, and `{wiki} save` refuses every form, `--update` too, before anything is fetched or merged. A new session in a wiki (a folder with `raw/sync-log.md`) starts with a line telling Claude to stop, in place of the sync status. That line is only an instruction; the two refusals are enforced.
- **Locally, while they are off:** `{wiki} sources` prints and asks for no cloud-name rules but one kind (`docs/sources.md`, "Cloud names").
- **How the setting is read:** by one module, `wiki_settings.py`, for every script, from HEAD: only the committed file counts. Off is also a file that isn't a UTF-8 JSON object of at most 64 KiB, or an `enabled` that isn't `true`. `{wiki} wiki-check` reports on, off with the reason, a malformed section or too large a file (FAIL), and a working-tree copy that says something else than HEAD's.
- **Changing it:** the guard keeps a session from writing the file, and a save pushes a commit that changes it only with your permission ("Optional: saving from Claude", above).
- **What it isn't:** a privacy boundary. It keeps a wiki from being worked on in the cloud by mistake, but the repository is in the cloud VM before any hook runs, through the Claude GitHub app's repository access or a `claude --cloud` upload, so those decide what reaches the cloud.
- **What counts as a cloud session:** `CLAUDE_CODE_REMOTE` is `true`, in any case (`wiki_settings.in_cloud()`). Two scripts read the variable themselves: `readers.session()`, which looks for Copilot first (`docs/sources.md`, "Session surface"), and the plugin's self-update, which acts only on exactly `true`, whatever the setting, since it touches only the plugin's clone. Remote Control doesn't set the variable (checked 2026-12-17), so such a session is a local one and isn't gated.

Other ways, not taken:

- **For the setting:** on by default (cloud use by accident, and cloud-name rules in every wiki); the working tree (a session could change it more easily, and local output would differ from what the cloud enforces); the guard refusing (it would have to know the surface, and can't tell wiki work from the setup's checks); a hook in each wiki (it can't name the plugin's folder, which differs per machine, and Copilot wouldn't run it); a key in `.claude/settings.json` or its `env` (Claude Code's own file, the wrong shape for a feature flag); a list of allowed wikis in the environment (outside the wiki's history and review, matched against an `origin` a session can change, and no help for what `sources settings` prints locally).
- **For the plugin** (`docs/adr.md`, 20): server-managed settings (a personal wiki has no organisation); installing it with `claude plugin marketplace add` in the setup script (it worked in a trial and was not taken further, since the guard refuses commands naming `.claude/plugins`; the call form passes there now, but the self-update follows only a git clone); GitHub Copilot's cloud agent (its docs speak against plugin hooks running in its sandbox, a hook that times out lets the call through, and it has no manual-only skills and no Gmail or Drive connectors).
- **For the plugin's self-update** (`docs/adr.md`, 19): a copy of the plugin refreshed from the clone (about three times the code, for what a fast-forward does); a commit pinned in each environment (a manual step per release and environment, for a plugin that changes often); following another branch (dropped for now); a hook in each wiki (upkeep per wiki, and a project hook would write outside the wiki); a check on every tool call (a network call would slow and destabilise each one, and swap files under a running session).
- **For OneNote in a routine** (`docs/adr.md`, 24): GitHub Actions with the state in `actions/cache` (a second cloud runtime, more setup, a credential in a cache); a script with OIDC and Azure Key Vault (an Azure subscription and four resources); a token broker you host (later: `docs/roadmap.md`). For its state: a top-level `state/` folder (it isn't content, so every unattended save would wait on a holding branch); `.claude/sources/state/` (protected, so a session can't write it).

## Known issues

- **No OCR on Windows (deliberately out of scope for now).** `{wiki} ocr` needs `ocrmypdf` and Tesseract's language data, which are installed on Linux only.
  - **Normal case:** OCR scanned PDFs on Linux. The text is committed as `raw/ocr/<file>.txt`, so Windows reads it after `git pull`.
  - **A new scan ingested first on Windows:** `{wiki} ocr` exits with "ocrmypdf not installed", and `/wiki:ingest` falls back to a text layer the scan may have, then to Claude reading the PDF pages as images. That uses more tokens, leaves no `raw/ocr/` text, and in Claude Code needs Poppler's `pdftoppm`; a file that can't be read is listed as unread, and nothing is installed to read it. Re-run the ingest of that file on Linux to produce it.
  - **If Windows OCR is needed later:**
    - *Native:* Tesseract (UB Mannheim installer, with the language data your documents need), Ghostscript and `pip install ocrmypdf`, all on PATH. `{wiki} ocr` should then work (it runs the `ocrmypdf` it finds on PATH, never one in the current folder). Untested. If `ocrmypdf` is a `.bat` or `.cmd` launcher, `ocr` refuses a file name with a character cmd.exe would interpret (`& | < > ^ % ! " ( )`); rename or move the file.
    - *WSL:* `apt install ocrmypdf` and the language packs inside WSL, but `ocr` would need to call `wsl ocrmypdf …`.

## Open checks

These dated checks are about Claude Code and the older launch forms; the Copilot checks of phase 1c ran on 2026-12-02 (L10 failed, #170, so unattended Copilot runs are out of scope, `docs/adr.md`, 21; L4 and L8 done with the Jira step's live run, 2026-12-06, `tests/live/results.md`), and the support claim is under "Copilot only".

- **Plugin loading (checked 31.10.2026 on Linux, both wikis):** with the marketplace registered at user scope and a project-scope install in the wiki (Setting up a wiki, step 2), `enabledPlugins` in the wiki's settings loads the plugin, its skills and its hooks. **Without that install (checked 20.11.2026 on Windows, a fresh clone of a wiki at a new path, headless session):** `enabledPlugins` alone loads it, from `plugins/wiki/` of the marketplace folder: the model-invocable `wiki:` skills, both schema files and the sync status. The clone's `permissions.allow` rules are ignored until the folder is trusted (start `claude` there once and accept the trust dialog). The guard was not exercised in that run.
- **Skill injections (checked 31.10.2026 on Linux, both wikis; since phase 1c the skills have no `` !`…` `` lines and name `{wiki}` instead):** `${CLAUDE_PLUGIN_ROOT}` is filled in inside `` !`…` `` injections, and they pass the guard without a permission prompt (`/wiki:sync-status`).
- **Schema hook and wrapper rules (checked 31.10.2026 on Linux, both wikis):** the SessionStart hooks load both schema files on start and resume, with `${CLAUDE_PLUGIN_ROOT}` filled in. A wiki's settings rule `Bash(bash */sources/<type>/<script>.sh *)` matched the wrapper's absolute path without a prompt. **Windows (Git Bash), 20.11.2026:** the schema hooks load both files with the plugin root filled in (as `/c/...` in the schema text, `C:/...` in skill bodies; since phase 1b the schema text has `C:/...` too). The wrapper rule isn't checked there; the last standard bash wrappers (codebase's) are Python now, so no standard type needs the wildcard rule any more.
- **Plugin variables (checked 27.10.2026 in the skills, hooks and plugins-reference docs):** `${CLAUDE_PLUGIN_ROOT}` is substituted in a plugin skill's body and in Bash rules in its `allowed-tools`, and set for hooks. It is not available to commands Claude runs through the Bash tool, so scripts find their own folder. Project settings and CLAUDE.md imports expand no variables.
- **Bash rule wildcards (checked 24.10.2026 in the permissions docs):** a `*` may stand anywhere in a Bash rule and matches any text, slashes and spaces included, so `Bash(bash ${CLAUDE_PLUGIN_ROOT}/sources/*/*.sh *)` in the skills' `allowed-tools` and `Bash(bash */sources/<type>/<script>.sh *)` in a wiki's settings work; the guard rejects `..` and lookalikes.
- **Hook environment (checked 24.10.2026 in the hooks docs):** hooks get `CLAUDE_PROJECT_DIR` (where the session started) and the input JSON has `cwd`; the guard uses the former and falls back to the git root of the latter.
