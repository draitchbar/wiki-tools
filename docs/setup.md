# Setup

How to install wiki-tools on a machine, set up a wiki, and turn on its optional settings.

**Contents**
- [Per machine](#per-machine)
  - [Prerequisites](#prerequisites)
  - [Install the marketplace](#install-the-marketplace)
  - [Update the plugin](#update-the-plugin)
- [Setting up a wiki](#setting-up-a-wiki)
  - [What `/wiki:init` does](#what-wikiinit-does)
  - [Copilot only (no Claude Code)](#copilot-only-no-claude-code)
  - [Optional: the wiki on GitHub](#optional-the-wiki-on-github)
- [Settings](#settings)
  - [Saving](#saving)
  - [Cloud sessions](#cloud-sessions)
    - [Setup script](#setup-script)
    - [Environment variables](#environment-variables)
- [Known issues](#known-issues)
- [What was checked](#what-was-checked)

What each source needs (Gmail, Teams, Jira and so on) is on the sources page: [Setting up each source](sources.md#setting-up-each-source).

## Per machine

**Never install or enable the plugin at user scope in Claude Code, and never enable it for your user in Copilot CLI.** Each wiki enables it in its own committed `.claude/settings.json`.

### Prerequisites

| | Linux | Windows |
|---|---|---|
| Git | git | Git for Windows |
| Python 3.11 or later | `python3` | from python.org, with its `py` launcher |
| Shell | bash | Claude Code: Git Bash. Copilot CLI: PowerShell 7.x |
| OCR (optional) | `ocrmypdf` and Tesseract | none, see [Known issues](#known-issues) |

Python needs only its standard library.

On Windows, also:

- Turn off the `python3` App execution alias in Settings. The hooks start Python as `py -3`.
- Don't use Windows PowerShell 5.1 for Copilot CLI: it is not supported.
- For Copilot CLI alone, Python from the Python install manager works too: it also provides `py`.
- Git Bash is needed only for Claude Code's hooks, and for a wiki's own local `.sh` source types.

For OCR on Linux, install `ocrmypdf` and the Tesseract language packs your documents need, for example Danish:

```bash
sudo apt install ocrmypdf tesseract-ocr-dan
```

`/wiki:ingest` passes the languages from the wiki's `CLAUDE.md`.

### Install the marketplace

| Client | Command |
|---|---|
| Claude Code | `claude plugin marketplace add draitchbar/wiki-tools` |
| GitHub Copilot CLI | `copilot plugin marketplace add draitchbar/wiki-tools` |

- **Claude Code:** stop here. You install the plugin in each wiki ([Setting up a wiki](#setting-up-a-wiki)).
- **Copilot CLI:** install the plugin, then disable it for your user ([Copilot only](#copilot-only-no-claude-code), step 2).

To change the plugin itself, run it from a clone instead ([Running the plugin from a clone](development.md#running-the-plugin-from-a-clone)).

### Update the plugin

**Claude Code** keeps its own copy of the plugin. Refresh the marketplace's listing once, then update the plugin in each wiki:

```bash
claude plugin marketplace update wiki-tools
cd ~/wikis/<name>
claude plugin update wiki@wiki-tools --scope project
```

Then restart `claude` there.

**Copilot CLI**, when it runs its own copy:

```bash
copilot plugin marketplace update wiki-tools
copilot plugin update wiki@wiki-tools
```

Then restart `copilot`. A marketplace added from a clone's folder is loaded live, so there is nothing to update.

**Which copy does a session run?** The first line of its session context names the commit: `Wiki guard: active (<commit>)`. The plugin root is that copy's folder.

| What you see | Which copy it is |
|---|---|
| A root under `~/.claude/plugins/cache/` | Claude Code's |
| `unknown` for the commit, a root under `~/.copilot/installed-plugins/` | Copilot's own, installed from GitHub |

Copilot's own copy shows `unknown` because it holds only `plugins/wiki/`: no git folder, and no commit in its folder name.

**On a machine with both clients:**

- Copilot may run Claude Code's copy. This was seen in a wiki that enables the plugin and has it installed by Claude Code.
- There, the Claude Code update updates both clients, and `copilot plugin update` changes nothing.
- If the clients run different copies, keep them about as new. An older copy reads a binding's newer forms as broken. `/wiki:bind-reader` prints the update lines.

**Automatic updates** are off by default for a marketplace like this one. In Claude Code, turn them on in `/plugin`, tab Marketplaces.

## Setting up a wiki

These steps are for Claude Code. Without it, follow [Copilot only](#copilot-only-no-claude-code).

1. Create the wiki's folder and go into it:
   ```bash
   mkdir -p ~/wikis/<name> && cd ~/wikis/<name>
   ```
2. Install the plugin for this folder only. This enables it in the folder's `.claude/settings.json`:
   ```bash
   claude plugin install wiki@wiki-tools --scope project
   ```
3. Start `claude` and type `/wiki:init <what the wiki is for>`.

`/wiki:init` ends with a guide for the steps only you can do, because the guard blocks Claude from them:

1. Paste `.claude/settings.json`: the [settings template](../plugins/wiki/templates/project-settings.json) plus the rules your sources need.
2. Save the files under `.claude/sources/`.
3. Commit both.
4. Restart `claude`.

Setting up the git remote and pushing are also yours: [Optional: the wiki on GitHub](#optional-the-wiki-on-github). To let `/wiki:save` push for you, turn on [Saving](#saving).

**`{wiki}` and `{plugin}`** appear in skills, messages and the session context. The session context's header gives both, filled in ([skills.md](skills.md)), so a wiki needs no fixed clone path.

| Written | Stands for |
|---|---|
| `{plugin}` | the plugin's folder |
| `{wiki}` | the plugin's one entry point: `<py> -I -S -X utf8 '<plugin>/scripts/wiki.py'` |

### What `/wiki:init` does

It picks one of three modes:

| Mode | When | What happens |
|---|---|---|
| **New** | an empty folder | Asks you closely about scope, researches the domain and shows the full plan. Creates the raw/wiki layout after your go. |
| **Adopt** | a folder with content | The same, plus a move table: notes go into `wiki/` (with `git mv` and frontmatter), source files into `raw/`. |
| **Check** | already set up | Runs `wiki.py wiki-check` and reports what's missing. |

**What it does:**

- **The plan** covers `CLAUDE.md`, the page types and their templates, and the sources.
- **Commit identity:** new and adopt mode first check `git config user.name` and `user.email`. Without them it stops and gives the fix, before asking or writing anything, since setup ends with a commit. Check mode skips this.
- **Check mode** also lists Markdown files outside the layout, as INFO and not as a failure. In a folder that enables the plugin but isn't a git repo, it says the wiki isn't initialised yet and points to `/wiki:init`.
- **Sources:** `raw/` is the only built-in one. You choose every other source during init, with the same flow as `/wiki:add-source`.
- **First ingest:** each source starts at `last_checked_<key>: never`. The first `/wiki:ingest <key>` checks the source and asks for a starting point. It also reviews the data model (folders, page types, templates) against the wiki's purpose.
- **Page templates:** people and organisations share the starting template `plugins/wiki/templates/pages/entity.md`. `/wiki:init` designs every other page type for the wiki.

**Who starts it:**

- **Only you can start it** (`disable-model-invocation`). Claude can run the check itself: `{wiki} wiki-check` is read-only, and the guard allows it.
- **A test plan** sent to a wiki session uses `wiki-check`, or marks `/wiki:init` as a step the user runs.

### Copilot only (no Claude Code)

What was checked live, per source: [development.md, "Agents"](development.md#agents).

1. **Install** git, Python 3.11 or later and Copilot CLI, and on Windows PowerShell 7.x ([Prerequisites](#prerequisites)).
2. **Add the marketplace, install the plugin, then disable it for your user:**
   ```bash
   copilot plugin marketplace add draitchbar/wiki-tools
   copilot plugin install wiki@wiki-tools
   copilot plugin disable wiki@wiki-tools
   ```
   `copilot plugin list` then shows `wiki@wiki-tools [disabled]`. Never enable it for your user: its guards and skills would then run in every Copilot session, not only in wikis.
3. **Create the wiki** with its settings file, which turns the plugin on there ([The settings file](#the-settings-file)):
   ```bash
   mkdir -p ~/wikis/<name> &&
   cd ~/wikis/<name> &&
   git init &&
   mkdir .claude &&
   curl -o .claude/settings.json https://raw.githubusercontent.com/draitchbar/wiki-tools/main/plugins/wiki/templates/project-settings.json
   ```
   Keep the `&&`: they stop the commands when the folder can't be made, so the download never lands in another folder's `.claude/settings.json`.
4. **Start `copilot` in the folder** and trust it with "remember". In a folder it doesn't trust, Copilot loads no plugin, so no guard. Then type these yourself; the model can't start `init` and `add-source`, which are manual-only:
   - `/wiki:init <purpose>`
   - `/wiki:add-source`
5. **Install the files `/wiki:add-source` drafts**, in a terminal outside the session ([Installing source files](#installing-source-files)). For a tool-neutral source, then type `/wiki:bind-reader <key>` and install the file it drafts the same way. Commit the settings and source files, and restart `copilot`.
6. **Save the wiki's allows as Copilot's approvals**, so Copilot asks less ([What `copilot-allows` saves](#what-copilot-allows-saves)). Do it once the settings file has its lines and the sources are installed and bound, and again after a new source or binding. Run it in a terminal outside the session, from inside the wiki folder:
   ```powershell
   # Windows, PowerShell
   py -3 -I -S -X utf8 '<plugin>/scripts/wiki.py' copilot-allows --write
   ```
   ```bash
   # Linux
   python3 -I -S -X utf8 '<plugin>/scripts/wiki.py' copilot-allows --write
   ```
7. **Daily:** start `copilot` in the wiki's folder. Use it interactively, with its default prompts or in `assisted` mode ([Permission modes](#permission-modes)).

#### The settings file

`.claude/settings.json` in the wiki is the plugin's `templates/project-settings.json`:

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

With a clone of wiki-tools, you can copy it instead of downloading it (`Copy-Item` in PowerShell):

```bash
cp <wiki-tools>/plugins/wiki/templates/project-settings.json .claude/settings.json
```

- **`enabledPlugins`** turns on Copilot's disabled install, in this wiki only. A repository's value overrides the user's for the same plugin.
- **`extraKnownMarketplaces`** lets Claude Code on a fresh machine load the plugin from the wiki's settings alone. Copilot ignored this key when checked.
- **The install in step 2 is still needed.** Without it, a fresh Copilot home doesn't load the plugin from the wiki's settings.

#### Installing source files

Run this from inside the wiki folder, in a terminal outside the session, with the drafted file as the last argument:

```powershell
# Windows, PowerShell
py -3 -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>
```

```bash
# Linux
python3 -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>
```

On Windows, always pass the file. A pipe or a redirect without a file argument is refused, since there is no terminal to answer the prompt on.

**A tool-neutral source also needs a reader.** `/wiki:bind-reader <key>` works in the same order as in Claude Code:

1. It drafts the instance file. It keeps the items Claude Code uses and adds Copilot's, written `mcp:<server>/<tool> @copilot`. When Claude Code has the same server under the same key, `@copilot` is left out. The reader's write tools go in `reader_deny`.
2. You install the file, as above. There are no settings lines to paste in Copilot.
3. It tests each operation. Its last call is one call of a denied write tool, with no arguments, which the guard must refuse. This call is skipped under `--allow-all`, `--yolo` or autopilot.
4. It ends with the line that updates Claude Code's copy of the plugin, and the commit line.

**Copilot's prompts for the reader's tools:**

- The guard lets through only the tools the instance binds as `mcp:<server>/<tool>` items, by their exact Copilot names (`<server>-<tool>`).
- Copilot still asks before an MCP call it has no saved approval for, even when a hook allows it.
- At each bound read tool's first prompt, choose "Yes, and don't ask again". Never choose it for a write tool ([guard.md](guard.md)). Step 6 saves the rest.

Teams, Jira, Gmail and Google Drive each have their own steps: [Setting up each source](sources.md#setting-up-each-source).

#### What `copilot-allows` saves

It copies what Claude Code already allows in this wiki into the wiki's entry in Copilot's `permissions-config.json`. That file is under `COPILOT_HOME` when set, else `~/.copilot`.

| It adds | Example |
|---|---|
| each allowed command Copilot can approve no wider than the rule | `Bash(git add *)` as `git add`, `Bash(pdftotext *)` as `pdftotext:*` |
| each bound MCP tool | `mcp:<server>/<tool>` |

It lists each allow it skips, and why:

- MCP tools that a `reader_deny` or a settings MCP deny names.
- MCP tools the guard never opens in Copilot: those with `github` in the name.
- Read-only git, which Copilot runs unasked.
- What Copilot goes on asking for: `Read`, `Edit` and `Write` rules; deeper rules; paths, globs and quotes; command runners and interpreters; a rule whose approval would cover a deny.

Good to know:

- **Start Copilot once first.** It may be running when you run the command.
- **Without `--write`** it only lists what it would add. It exits 1 when something is missing, 0 when up to date.
- **It never removes an approval.** The old file is kept as `permissions-config.json.bak`.
- **Linked worktrees** share the main one's entry.
- **Denies stay in the guard:** Copilot reads none from that file.
- **The check says when it is due.** `/wiki:init`'s check (`{wiki} wiki-check`) reports missing approvals as INFO, with this command. On a machine without a Copilot folder it says nothing.

Why it works this way: [development.md, "Agents"](development.md#agents).

#### Permission modes

Copilot CLI is supported interactively only ([decision 21](adr.md)). Nothing enforces that.

| Mode | Use it? | Good to know |
|---|---|---|
| Default prompts | yes | |
| `assisted` | yes | Your yes in chat approves a save (below). |
| `--allow-all`, in an interactive session | fine | A save that needs your permission still asks you. |
| `--autopilot`, in an interactive session | not checked | Leave it off for a save that needs your permission. |
| Unattended: `-p`, `--autopilot`, `--allow-all` | no | The model may work without the skill's rules, or without the guard (below). |

A save needs your permission when it changes `CLAUDE.md`, `.gitignore`, `templates/` or another path outside the content folders. It asks before it pushes.

**`assisted` mode** (`defaultPermissionMode: "assisted"` in Copilot's settings):

- A skill's file reads and page edits are approved without asking.
- The skill's final `git add` and `git commit` command asks once. Answer with a plain "yes", not an "always" option, so the default prompts stay visible.
- When a save needs your permission, Copilot's reviewer answers the guard's prompt. It approves when you said yes to the skill's question in chat, and asks you when you hadn't. **In this mode your yes in chat is the approval.**

**Why unattended Copilot runs aren't supported:**

- Copilot hands a `-p` prompt's `/wiki:<skill>` to the model as words, and its skill tool refuses a manual-only skill. The model may then do the work without the skill's rules (#170).
- In a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard.

Run unattended with Claude Code instead: a routine, a [cloud session](#cloud-sessions), or

```bash
claude -p "/wiki:ingest all --unattended"
```

#### Both clients

Both clients can use the same wiki. Register the marketplace in each, and start `claude` or `copilot` in the wiki's folder. A source is bound once per client only when the clients use different readers.

### Optional: the wiki on GitHub

A private GitHub repository gives the wiki an offsite copy. A ruleset stops anyone from force-pushing over its history or deleting its main branch by accident. [Saving](#saving) requires the ruleset on GitHub.

You run every step in a terminal: the guard stops Claude from pushing.

1. **Create the repository and push.** For your personal account, write just `<wiki>`:
   ```bash
   gh repo create <org>/<wiki> --private --source=. --remote=origin --push
   ```
   Keep it private. A wiki is meant for you alone or a chosen group of contributors, never for everyone.
2. **Add the ruleset.** Save this as `ruleset.json`, outside the wiki, or delete it afterwards:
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
   Then send it to GitHub:
   ```bash
   gh api repos/<org>/<wiki>/rulesets --method POST --input <path>/ruleset.json
   ```
3. **Check that it is enforced:** Settings → Rules must not say it isn't. GitHub documents rulesets on private repositories for Pro, Team and Enterprise Cloud only. On a Free plan, the ruleset may be saved without being enforced, and then saving from Claude isn't available.

What the ruleset does:

| Part | Effect |
|---|---|
| `non_fast_forward` | Refuses force pushes. |
| `deletion` | Refuses deleting the branch. |
| `~DEFAULT_BRANCH` | Means whatever the default branch is, so it still applies if `master` is renamed to `main`. |
| empty `bypass_actors` | The rules apply to admins too. |

- Ordinary pushes work as before. There is no pull-request flow.
- Applying it to admins is deliberate. An admin who really means to force-push turns the ruleset off under Settings → Rules first.

**What a ruleset can't do:** stop someone deleting the repository.

- An org owner can restore a deleted org repository within 90 days.
- Your local clone is a full copy.
- For a single-file backup, run this now and then, and store the file outside the wiki:
  ```bash
  git bundle create <path> --all
  ```

**Force-push deny rules (optional).** Today these add nothing: the settings template already denies every `git push` (`Bash(git push *)`), and the guard refuses pushes too. Saving pushes through `wiki.py save`, never `git push` by Claude, and keeps the blanket rule.

If a wiki ever lets Claude push, put these in `permissions.deny` in `.claude/settings.json`, in place of the blanket rule:

```
"Bash(git push --force*)",
"Bash(git push -f*)",
"Bash(git push * --force*)",
"Bash(git push * -f*)",
"Bash(git push *+*)"
```

The last rule catches a force push written as a refspec (`git push origin +main`). Bash rules only match how a command is written, so `eval "git push --force"` gets past them ([decision 3](adr.md)). The ruleset is what actually holds.

## Settings

A wiki's optional features are in one file, `.claude/settings.wiki.json`, with one section per feature. Everything is off until you turn it on.

| Section | Turns on | Default |
|---|---|---|
| `save` | [Saving](#saving): Claude saves the wiki's commits to its remote | off |
| `cloud` | [Cloud sessions](#cloud-sessions): the wiki works at claude.ai/code and in routines | off |

Both together look like this. Keep only the sections you want:

```json
{
  "save": {
    "enabled": true,
    "url": "https://github.com/<owner>/<wiki>",
    "base": "main"
  },
  "cloud": {
    "enabled": true
  }
}
```

- **You write and commit it.** The guard keeps a session from writing the file; Claude shows you the content.
- **Only the committed file counts.** A change in the working tree doesn't take effect until you commit it, and a save refuses while the two differ.
- **Git must not ignore it.** If it does, add `!.claude/settings.wiki.json` to `.gitignore`. `/wiki:init` writes the line into new wikis.
- **A later change** to any section needs your permission before a save pushes it ([What a save pushes](#what-a-save-pushes)).
- **Other top-level keys** are left for later features.

### Saving

With saving on, Claude saves the wiki's commits to its remote with `/wiki:save`. A scheduled `/wiki:ingest … --unattended` brings in the remote's changes at its start and saves at its end.

Claude still never runs `git push`. The script `wiki.py save` (`{wiki} save`) pushes, never forced, and only to the default branch at the URL pinned in the committed settings file ([decision 18](adr.md)).

Turn it on for a wiki that runs in a cloud session. An idle cloud VM is thrown away, with every commit not pushed.

To turn it on, follow these steps, or run `/wiki:init` in the wiki: its check mode walks you through them.

1. **Create the remote and push the default branch once yourself.** A save refuses a remote that has no such branch yet. On GitHub: [Optional: the wiki on GitHub](#optional-the-wiki-on-github).
2. **Make the host refuse force pushes and deletion of that branch** ([Host protection](#host-protection)).
3. **Add two lines to the wiki.** `/wiki:init` writes both into new wikis; in an older wiki, Claude adds and commits them.

   | File | Line | Why |
   |---|---|---|
   | `.gitignore` | `!.claude/settings.wiki.json` | Without it the settings file can't be committed. |
   | `.gitattributes` | `wiki/log.md merge=union` | Both sides of a merge add to the top of the log; git's built-in union driver keeps both, with no setup on any machine. |

4. **Write the `save` section** in `.claude/settings.wiki.json`, beside any other section ([The `save` keys](#the-save-keys)):
   ```json
   {
     "save": {
       "enabled": true,
       "url": "https://github.com/<owner>/<wiki>",
       "base": "main"
     }
   }
   ```
5. **Commit and push it yourself:**
   ```bash
   git add -- .claude/settings.wiki.json && git commit -m "Turn on saving" && git push
   ```
6. **Check.** `/wiki:init` (or `{wiki} wiki-check`, which Claude can run) reports `saving is on`. `/wiki:save --check` says what a save would push, and pushes nothing.

#### Host protection

A save merges, so its pushes are fast-forwards. The host is what stops anything else.

| Host | What to set |
|---|---|
| GitHub | The [ruleset](#optional-the-wiki-on-github). |
| GitLab | Settings → Repository → Protected branches: protect the default branch, with "Allowed to force push" off. |
| Gitea, Forgejo | Settings → Branches: a protection rule for the default branch, with force pushes off. |
| A bare repository you host (a server or a shared folder) | The two `git config` lines below. |

On GitLab, Gitea and Forgejo, a protected branch can't be deleted. For a bare repository:

```bash
git -C <repo.git> config receive.denyNonFastForwards true
git -C <repo.git> config receive.denyDeletes true
```

**On GitHub, every save checks the ruleset first**, with `gh api repos/<owner>/<repo>/rules/branches/<base>`:

- It wants the `non_fast_forward` and `deletion` rules.
- You mustn't be able to bypass them: `current_user_can_bypass` is `never`, so no bypass actors.
- Otherwise it refuses and points to this page.
- `gh` must be installed and signed in wherever saving runs. A cloud session's proxy supplies the login.
- For a private repository on GitHub Free the ruleset isn't enforced, so the check fails. Saving isn't available there until the plan or the visibility changes.

**On the other hosts, a save can't check**, and prints a reminder each time. Confirm the setting once, when you turn saving on.

#### The `save` keys

| Key | Value |
|---|---|
| `enabled` | `true` turns saving on. `false`, no `save` section or no file: off. |
| `url` | The remote's full URL: `https://…`, `ssh://…` or `git@github.com:<owner>/<repo>.git`. |
| `base` | The repository's default branch: `main`, `master` or whatever it is. |
| `content_paths` (optional) | The paths a save pushes freely. A trailing `/` is a folder. Default: `["wiki/", "raw/", "outputs/", "open-questions.md"]`. |

- **`url` for a cloud session** must have the form `https://github.com/<owner>/<repo>`, because there it must equal the session's `origin`.
- **`content_paths`** come from the remote branch's settings file when it has one. A local change to them takes effect only once you have pushed it.
- **A pin the remote doesn't share** is refused.
- **The first, flat format** (`enabled`, `url` and `base` at the top level) counts as no `save` section. `wiki-check` says to move them under `save`.

#### What a save pushes

| Path | What happens |
|---|---|
| Content (`content_paths`) | Pushed. |
| Everything else: `CLAUDE.md`, `.gitignore`, `.gitattributes`, `templates/`, `.claude/…`, `.github/…`, `.githooks/…`, `.mcp.json` | Needs your permission. |
| The settings file itself, `.claude/settings.wiki.json` | Needs your permission. |
| Control files at any depth, even inside the content folders (listed below) | Needs your permission. |
| Symlinks and submodules | Never saved. |

The control files are `CLAUDE.md`, `CLAUDE.local.md`, `.claude/`, `.mcp.json`, `.gitattributes`, `.gitignore`, `.github/` and `.githooks/`.

**How you give permission:**

1. `/wiki:save` shows you the diff and the commits that made the change.
2. It runs `{wiki} save --allow <those paths>`, and the guard asks you with Claude Code's permission prompt.
3. Answer a plain Yes if the diff is what you want saved. Never answer "don't ask again".

**What `--allow` can't carry:**

- A path with spaces, quotes, glob or other special characters, or a leading `-`.
- The word `push` in a path, when the call also holds the word `git`, as in a plugin folder named `git`. The guard refuses it as a git push.
- More than 50 paths or 2000 characters in one call, the guard's limits.

Rename such a path, or let it go through a holding branch. A larger change goes through a holding branch.

**Source state:** `onenote` and `google-drive` keep their state in the repo, in `raw/state/<key>.tsv`. It holds URIs, paths and hashes or modified times, no text.

- Scripts write it (`{wiki} file-snapshot`), never you or Claude by hand.
- It is committed, and a save pushes it like the rest of `raw/`.
- Keep it out of `.gitignore` ([sources.md, "Moving to repo state"](sources.md#moving-to-repo-state)).

#### Holding branches

An unattended run can't ask you. It pushes a change that needs permission to a holding branch, `claude/wiki-<12 hex>`, on GitHub with a draft pull request.

- **To accept the change:** merge the branch, then delete it. Merging it is your permission.
- **To reject it:** close the pull request and delete the branch yourself.
- **Until then, unattended runs neither start nor save.** A branch counts while it is on the remote and its last commit isn't in the default branch. After a squash merge its commits aren't there, so it counts until you delete it.
- **Tip:** on GitHub, turn on Settings → General → "Automatically delete head branches". A merged holding branch is then deleted with its pull request.
- Only names of the form `claude/wiki-<12 hex>` count.

#### Conflicts and unsaved changes

- **Conflicts are merged, never rebased.** The save resolves the parts fixed rules decide. Claude resolves the rest by the same rules, and logs each merge in `wiki/log.md` ([skills.md, "Saving"](skills.md#saving)).
- **An `unsaved:` line** at session start, and in `/wiki:sync-status`, means local commits change paths that need your permission and aren't in the remote's branch as last fetched. Changes held on a holding branch show there too, until you merge the branch and update the wiki.
- **A clone behind its upstream:** a local session's start (and `/clear`) first fetches the branch checked out, for at most 5 s. It says when your clone is behind, has commits not pushed, or both. It never pulls: run `git pull --ff-only` yourself when it says so.
- **Personal data** in the pushed content is an accepted risk, since the wiki is private.
- **Lint and wiki-check findings** never block a save.

### Cloud sessions

A wiki can run in a Claude Code cloud session: at claude.ai/code on the web or phone, or as a routine on a schedule. The session's cloud environment brings the plugin. Its setup script clones wiki-tools, and `CLAUDE_CODE_PLUGIN_DIRS` loads `plugins/wiki/` from the clone.

To reach a wiki on your own machine from the web or phone instead, use Remote Control. It works unchanged and needs none of this.

**The setting is not a privacy boundary.** It keeps a wiki from being worked on in the cloud by mistake. But the repository is in the cloud VM before any hook runs. The Claude GitHub app's repository access, or a `claude --cloud` upload, decides what reaches the cloud.

The steps below are the short form. The guided setup is [`plugins/wiki/cloud/SETUP.md`](../plugins/wiki/cloud/SETUP.md), with which sources work in the cloud, what was checked and what is still untested. In a wiki session, ask Claude to walk you through it; it reads the page from the plugin.

1. **Put the wiki on GitHub, private** ([Optional: the wiki on GitHub](#optional-the-wiki-on-github)).
2. **Give Claude access.** If the Claude GitHub app is installed for selected repositories only, add this one.
3. **Turn cloud sessions on.** Add the `cloud` section to `.claude/settings.wiki.json`, beside any `save` section, then commit and push it yourself. If git ignores the file, see [Settings](#settings):
   ```json
   {
     "cloud": {
       "enabled": true
     }
   }
   ```
4. **Add the cloud-name lines for your sources.** In a wiki session on your machine, ask Claude to run `{wiki} sources settings`. Paste the new lines it prints into the wiki's `.claude/settings.json`, then commit and push. Claude's `{wiki} sources check-settings` passes when they are all there.
5. **Turn on [Saving](#saving)** before the first real run. A cloud session's commits last only once saved.
6. **Create a cloud environment** at claude.ai/code, with:
   - the [setup script](#setup-script);
   - the [environment variables](#environment-variables);
   - the default network access, which allows GitHub.
7. **Start a first session**, with this wiki as the only repository and the new environment. Ask Claude to run `eval "git push --dry-run origin HEAD"`. The guard must refuse it. If it doesn't, the plugin didn't load and the session is unguarded: stop using it. The other checks are in SETUP.md, step 5.
8. **Optional: add a routine** at claude.ai/code/routines, with the prompt `/wiki:ingest all --unattended` and nothing else (SETUP.md, step 6).

#### Setup script

Paste this whole into the environment's setup script:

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

A wiki that uses the OneNote reader needs more lines after these (SETUP.md, "Reader plugins").

#### Environment variables

| Variable | Value | When |
|---|---|---|
| `CLAUDE_CODE_PLUGIN_DIRS` | `/opt/wiki-tools/plugins/wiki` | always, unless the next row applies |
| `CLAUDE_CODE_PLUGIN_DIRS` | `/opt/wiki-tools/plugins/wiki:/opt/aitchbar-ai-tools/plugins/onenote` | with the OneNote reader |
| `ONENOTE_REFRESH_TOKEN` | `network-secret` | with the OneNote reader |
| `MCP_TOOL_TIMEOUT` | `900000` | with the OneNote reader |
| `ONENOTE_ACCESS_TOKEN` | never set it | |

- `network-secret` is a mode word, not the token. **Never put the token itself in the wiki, the setup script or a chat.**
- `MCP_TOOL_TIMEOUT` lets a long OneNote export finish. Without it, a cloud session stops waiting after 60 seconds.
- `ONENOTE_ACCESS_TOKEN` would win over the refresh mode and pin one hour's token.

**The OneNote reader needs an environment of its own**, one per wiki, for a work account only. It also needs the extra script lines, two allowed domains and a network secret. Follow SETUP.md, "Reader plugins".

#### While they are off

Cloud sessions are off for a wiki until you turn them on ([decision 25](adr.md)). Until then, in a cloud session:

- `{wiki} sources` runs no source, `raw` included.
- `{wiki} save` refuses every form, `--update` too, before anything is fetched or merged.
- A new session in a wiki (a folder with `raw/sync-log.md`) starts with a line telling Claude to stop, in place of the sync status. That line is only an instruction; the two refusals are enforced.

On your own machine, `{wiki} sources` prints and asks for no cloud-name rules but one kind ([sources.md](sources.md#reader-binding), "Cloud names").

#### How the setting is read

- One module, `wiki_settings.py`, reads it for every script, from HEAD.
- It is also off when the file isn't a UTF-8 JSON object of at most 64 KiB, or when `enabled` isn't `true`.
- `{wiki} wiki-check` reports on, or off with the reason. It also reports a malformed section or too large a file (FAIL), and a working-tree copy that says something else than HEAD's.

#### What counts as a cloud session

A session is a cloud session when `CLAUDE_CODE_REMOTE` is `true`, in upper or lower case (`wiki_settings.in_cloud()`). Remote Control doesn't set the variable, so such a session is a local one and isn't gated.

Two scripts read the variable themselves:

- `readers.session()` looks for Copilot first ([sources.md](sources.md#reader-binding), "Session surface").
- The plugin's self-update acts only on exactly `true`, whatever the setting, since it touches only the plugin's clone.

The routes that were rejected: [Other ways, not taken](#other-ways-not-taken).

## Known issues

**No OCR on Windows** (deliberately out of scope for now). `{wiki} ocr` needs `ocrmypdf` and Tesseract's language data, which are installed on Linux only.

- **Normal case:** OCR scanned PDFs on Linux. The text is committed as `raw/ocr/<file>.txt`, so Windows reads it after `git pull`.
- **A new scan ingested first on Windows:** `{wiki} ocr` exits with "ocrmypdf not installed". `/wiki:ingest` then falls back to a text layer the scan may have, then to Claude reading the PDF pages as images.
  - Reading images uses more tokens and leaves no `raw/ocr/` text. In Claude Code it needs Poppler's `pdftoppm`.
  - A file that can't be read is listed as unread. Nothing is installed to read it.
  - To get the text, run the ingest of that file again on Linux.

If Windows OCR is needed later, there are two ways:

- **Native (untested):** install Tesseract (UB Mannheim installer, with the language data your documents need), Ghostscript and `pip install ocrmypdf`, all on PATH. `{wiki} ocr` should then work: it runs the `ocrmypdf` it finds on PATH, never one in the current folder.
  - If `ocrmypdf` is a `.bat` or `.cmd` launcher, `ocr` refuses a file name with a character cmd.exe would interpret: `& | < > ^ % ! " ( )`. Rename or move the file.
- **WSL:** `apt install ocrmypdf` and the language packs inside WSL. But `ocr` would need to call `wsl ocrmypdf …`.

## What was checked

Dated notes behind the instructions above. You don't need them to set up a wiki. The runs are in `tests/live/results.md`.

### Checks

**Copilot CLI:**

- **`raw` and `local-folder`:** checked live on Windows 11 on 2026-12-02, with Copilot CLI 1.0.118 and Claude Code 2.1.334.
- **The other source types:** checked on Windows by 2026-12-24. On Linux, only Google Drive was ingested; Gmail's sign-in, search and paging were seen ([development.md, "Agents"](development.md#agents)).
- **Phase 1c's checks** ran on 2026-12-02. L10 failed (#170, seen with 1.0.118), so unattended Copilot runs are out of scope ([decision 21](adr.md)). L4 and L8 were done with the Jira step's live run on 2026-12-06.
- **A fresh machine (L8):** checked 2026-12-06 with 1.0.121.
  - Copilot reads `enabledPlugins` from `.claude/settings.json`, and ignored `extraKnownMarketplaces`.
  - Without the install, a fresh Copilot home didn't load the plugin from the wiki's settings, although GitHub's reference says such a plugin auto-installs.
  - Copilot's copy from GitHub showed `unknown` as its commit.
- **Disabled for the user, enabled by the wiki:** checked 2026-12-20 on Linux. The plugin loaded in a wiki and not outside one (`tests/live/results.md`, "Copilot plugin per wiki"). GitHub's Copilot CLI configuration reference, "Repository settings", says a repository's `enabledPlugins` overrides the user's.
- **The save prompt (L4):** checked 2026-12-06 with 1.0.121, with `--allow-all` and in `assisted` mode. Plain default mode and `--autopilot` were not run.
- **The commit prompt in `assisted` mode:** seen with 1.0.118, `/wiki:ingest` in a new wiki.
- **Copilot running Claude Code's copy:** seen 2026-12-06 with 1.0.121 on Windows.
  - The wiki's settings enabled the plugin, Claude Code had it installed for that wiki, and Copilot's own `wiki@wiki-tools` was off.
  - It was inferred from which copy's guard answered, and from the Claude Code update fixing it.

**Claude Code and the older launch forms:**

- **Plugin loading with a project-scope install:** checked 31.10.2026 on Linux, in both wikis. With the marketplace registered at user scope, `enabledPlugins` in the wiki's settings loads the plugin, its skills and its hooks.
- **Plugin loading without that install:** checked 20.11.2026 on Windows, in a fresh clone of a wiki at a new path, headless.
  - `enabledPlugins` alone loads the plugin from `plugins/wiki/` of the marketplace folder: the model-invocable `wiki:` skills, both schema files and the sync status.
  - The clone's `permissions.allow` rules are ignored until the folder is trusted. Start `claude` there once and accept the trust dialog.
  - The guard was not exercised in that run.
- **Skill injections:** checked 31.10.2026 on Linux, in both wikis. `${CLAUDE_PLUGIN_ROOT}` is filled in inside `` !`…` `` injections, and they pass the guard without a permission prompt (`/wiki:sync-status`). Since phase 1c the skills have no such lines and name `{wiki}` instead.
- **Schema hooks, Linux:** checked 31.10.2026, in both wikis. The SessionStart hooks load both schema files on start and resume, with `${CLAUDE_PLUGIN_ROOT}` filled in.
- **Schema hooks, Windows (Git Bash):** checked 20.11.2026. Both files load with the plugin root filled in, as `/c/...` in the schema text and `C:/...` in skill bodies. Since phase 1b the schema text has `C:/...` too.
- **Wrapper rules:** on Linux, 31.10.2026, a wiki's rule `Bash(bash */sources/<type>/<script>.sh *)` matched the wrapper's absolute path without a prompt. It isn't checked on Windows. The last standard bash wrappers (codebase's) are Python now, so no standard type needs the wildcard rule any more.
- **Plugin variables:** checked 27.10.2026 in the skills, hooks and plugins-reference docs.
  - `${CLAUDE_PLUGIN_ROOT}` is substituted in a plugin skill's body and in Bash rules in its `allowed-tools`, and set for hooks.
  - Commands Claude runs through the Bash tool don't have it, so scripts find their own folder.
  - Project settings and `CLAUDE.md` imports expand no variables.
- **Bash rule wildcards:** checked 24.10.2026 in the permissions docs. A `*` may stand anywhere in a Bash rule and matches any text, slashes and spaces included.
  - So `Bash(bash ${CLAUDE_PLUGIN_ROOT}/sources/*/*.sh *)` in the skills' `allowed-tools` works, and so does `Bash(bash */sources/<type>/<script>.sh *)` in a wiki's settings.
  - The guard rejects `..` and lookalikes.
- **Hook environment:** checked 24.10.2026 in the hooks docs. Hooks get `CLAUDE_PROJECT_DIR` (where the session started), and the input JSON has `cwd`. The guard uses the former and falls back to the git root of the latter.
- **Remote Control** doesn't set `CLAUDE_CODE_REMOTE`: checked 2026-12-17.

### Other ways, not taken

**For the cloud setting** ([decision 25](adr.md)):

- **On by default:** cloud use by accident, and cloud-name rules in every wiki.
- **Read from the working tree:** a session could change it more easily, and local output would differ from what the cloud enforces.
- **The guard refusing:** it would have to know the surface, and can't tell wiki work from the setup's checks.
- **A hook in each wiki:** it can't name the plugin's folder, which differs per machine, and Copilot wouldn't run it.
- **A key in `.claude/settings.json` or its `env`:** Claude Code's own file, the wrong shape for a feature flag.
- **A list of allowed wikis in the environment:** it is outside the wiki's history and review, and matched against an `origin` a session can change. It is also no help for what `sources settings` prints locally.

**For bringing the plugin to the cloud** ([decision 20](adr.md)):

- **Server-managed settings:** a personal wiki has no organisation.
- **`claude plugin marketplace add` in the setup script:** it worked in a trial and was not taken further, since the guard refuses commands naming `.claude/plugins`. The call form passes there now, but the self-update follows only a git clone.
- **GitHub Copilot's cloud agent:** its docs speak against plugin hooks running in its sandbox, and a hook that times out lets the call through. It has no manual-only skills and no Gmail or Drive connectors.
