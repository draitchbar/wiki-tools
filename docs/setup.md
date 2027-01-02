# Setup

How to install wiki-tools on a machine, set up a wiki, and turn on its optional settings.

**Contents**
- [Per machine](#per-machine)
  - [Prerequisites](#prerequisites)
  - [Install the marketplace](#install-the-marketplace)
  - [Update the plugin](#update-the-plugin)
- [Git and GitHub](#git-and-github)
  - [Set up git](#set-up-git)
  - [Optional: the wiki on GitHub](#optional-the-wiki-on-github)
- [Setting up a wiki](#setting-up-a-wiki)
  - [What `/wiki:init` does](#what-wikiinit-does)
  - [Copilot only (no Claude Code)](#copilot-only-no-claude-code)
- [Settings](#settings)
  - [Saving](#saving)
  - [Cloud sessions](#cloud-sessions)
    - [Setup script](#setup-script)
    - [Environment variables](#environment-variables)
- [What was tested](#what-was-tested)

What each source needs (Gmail, Teams, Jira and so on) is on the sources page: [Setting up each source](sources.md#setting-up-each-source).

## Per machine

**Never install or enable the plugin at user scope in Claude Code, and never enable it for your user in Copilot CLI.** Each wiki enables it in its own committed `.claude/settings.json`.

### Prerequisites

| Tool | Needed for | Linux | Windows |
|---|---|---|---|
| Claude Code or GitHub Copilot CLI | running the wiki | [Claude Code](https://code.claude.com/docs/en/setup), [Copilot CLI](https://github.com/github/copilot-cli#installation) | the same |
| Git | every wiki | [git](https://git-scm.com/downloads) | [Git for Windows](https://git-scm.com/downloads/win) |
| Python 3.11 or later | every wiki | `python3`, from your distribution or [python.org](https://www.python.org/downloads/) | [python.org](https://www.python.org/downloads/windows/), with its `py` launcher |
| PowerShell 7.x | Copilot CLI on Windows | not needed | [PowerShell](https://github.com/PowerShell/PowerShell#get-powershell) |
| GitHub CLI, `gh` (optional) | [the wiki on GitHub](#optional-the-wiki-on-github), [Saving](#saving) there; `/wiki:research` on a [`codebase`](sources.md#codebase) source, only to read its pull requests and issues; a [`github-prs`](sources.md#github-prs) source | [gh](https://github.com/cli/cli#installation) | the same |
| OCR (optional) | scanned PDFs | [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF#installation) and Tesseract | none: OCR runs on Linux only |

- **Python** needs only its standard library. On Windows the hooks start it as `py -3`, so the launcher must be there. For Copilot CLI alone, the Python install manager works too: it also provides `py`.
- **Git Bash,** part of Git for Windows, runs Claude Code's hooks and a wiki's own local `.sh` source types. Copilot CLI doesn't need it.
- **Windows PowerShell 5.1** is not supported for Copilot CLI.

For OCR on Linux, install `ocrmypdf` and the Tesseract [language packs](https://github.com/tesseract-ocr/tessdata) your documents need, for example Danish:

```bash
sudo apt install ocrmypdf tesseract-ocr-dan
```

`/wiki:ingest` passes the languages from the wiki's `CLAUDE.md`.

### Install the marketplace

- **Claude Code:** run `claude plugin marketplace add draitchbar/wiki-tools`. You install the plugin in each wiki ([Setting up a wiki](#setting-up-a-wiki)).
- **Copilot CLI:** nothing to run. It adds the marketplace and installs the plugin from the wiki's settings file, at the first start in a wiki ([Copilot only](#copilot-only-no-claude-code), step 3).

To change the plugin itself, run it from a clone instead ([Running the plugin from a clone](dev/development.md#running-the-plugin-from-a-clone)).

### Update the plugin

**Claude Code** keeps its own copy of the plugin. Refresh the marketplace's listing once, then update the plugin in each wiki:

```bash
claude plugin marketplace update wiki-tools
cd <wiki-folder>
claude plugin update wiki@wiki-tools --scope project
```

Then restart `claude` there.

**Copilot CLI**, when it runs its own copy:

```bash
copilot plugin marketplace update wiki-tools
copilot plugin update wiki@wiki-tools
```

Then restart `copilot`. A marketplace added from a clone's folder is loaded live, so there is nothing to update.

**Which copy does a session run?** The plugin gives Claude or Copilot two lines at the session start; they aren't shown to you. To see them, ask in the wiki's session:

```
Show the "Wiki guard: active" and "Plugin root" lines from your session context.
```

The answer looks like this:

```
Wiki guard: active (<commit>)
Plugin root: '<folder>'
```

No such lines means the plugin didn't load, so the guard isn't running. Otherwise the folder tells which copy it is; the commit is there only when the plugin can work it out:

| Plugin root | Commit shown | Which copy it is |
|---|---|---|
| under `~/.claude/plugins/cache/` | when the folder is named after one, else `unknown` | Claude Code's |
| under `~/.copilot/installed-plugins/` | `unknown, installed <date> by Copilot's record`, or `unknown` when no date is found | Copilot's own, installed from GitHub |
| a clone's `plugins/wiki/` | the clone's | the clone |

The date shows roughly how old Copilot's copy is. It comes from Copilot's own `config.json`, and it isn't known whether an update changes it. If in doubt, [update the plugin](#update-the-plugin).

## Git and GitHub

Every wiki is a git repository. Putting it on GitHub is optional.

### Set up git

Do this once per machine, before `/wiki:init`: it makes a commit, so git must know who you are. `/wiki:init` stops and tells you if it doesn't.

```bash
git config --global user.name "<your name>"
git config --global user.email "<your email>"
```

To set them for one wiki only, leave out `--global` and run the commands in its folder, once it is a git repository. You don't need to create the repository: `/wiki:init` runs `git init` if the folder isn't one.

### Optional: the wiki on GitHub

A private GitHub repository gives the wiki an offsite copy. A ruleset stops anyone from force-pushing over its history or deleting its main branch by accident. [Saving](#saving) requires the ruleset on GitHub.

Do this once `/wiki:init` has set up the wiki and made its first commit. You need the GitHub CLI ([Prerequisites](#prerequisites)), signed in with `gh auth login`. You run every step in a terminal, in the wiki's folder: the guard stops Claude from pushing.

1. **Create the repository and push.** For your personal account, write just `<wiki>`:
   ```bash
   gh repo create <org>/<wiki> --private --source=. --remote=origin --push
   ```
   Keep it private. A wiki is meant for you alone or a chosen group of contributors, never for everyone.
2. **Add the ruleset,** in the repository's settings or from the terminal.

   **In the settings:** Settings → Rules → Rulesets → New ruleset → New branch ruleset. Set the enforcement status to Active, leave the bypass list empty, add the default branch as target, and choose "Restrict deletions" and "Block force pushes".

   **From the terminal:** save this as `ruleset.json`, outside the wiki, or delete it afterwards:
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

## Setting up a wiki

These steps are for Claude Code. Without it, follow [Copilot only](#copilot-only-no-claude-code).

Git must know your name and email first: [Set up git](#set-up-git).

1. Create the wiki's folder, anywhere you like, and go into it. `<wiki-folder>` stands for its path:
   ```bash
   mkdir -p <wiki-folder> && cd <wiki-folder>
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

**On another machine,** clone the wiki, start `claude` in it once and accept the trust dialog. Until then Claude Code ignores the wiki's allow rules.

**`{wiki}` and `{plugin}`** appear in skills, messages and the session context. The session context's header gives both, filled in, so a wiki needs no fixed clone path.

| Written | Stands for |
|---|---|
| `{plugin}` | the plugin's folder |
| `{wiki}` | the plugin's one entry point: `<py> -I -S -X utf8 '<plugin>/scripts/wiki.py'` |

### What `/wiki:init` does

It picks one of four modes:

| Mode | When | What happens |
|---|---|---|
| **New** | an empty folder | Asks you closely about scope, researches the domain and shows the full plan. Creates the raw/wiki layout after your go. |
| **Adopt** | a folder with content | The same, plus a move table: notes go into `wiki/` (with `git mv` and frontmatter), source files into `raw/`. |
| **Check** | already set up | Runs `wiki.py wiki-check` and reports what's missing. Without `ontology.md`, offers to derive one once the wiki has about 30 pages, unless you chose to go without; with it, checks the pages against it. |
| **Review** | `/wiki:init review` | Goes over `ontology.md` with you: the questions it must answer, its types and relations. |

**What it does:**

- **The plan** covers `CLAUDE.md`, the data model, the templates and the sources. With an `ontology.md` you also get a picture of the data model to open in your browser before you say go. In a folder that isn't a git repo yet, it asks to run `git init` first.
- **`ontology.md` is your choice** ([what it is](skills.md#what-an-ontology-is)). `/wiki:init` asks early, with a recommendation. With one, the data model is drafted from the questions the wiki must answer. Without one, the page types are in `CLAUDE.md` "Pages" and `templates/`, and the interview is shorter.
  - **Later** is the usual advice for a new wiki: a model derived from pages that exist fits better than one drafted before them. Once the wiki has 30 pages and every source has had its first ingest, or 50 pages regardless, Claude tells you at the session start to run `/wiki:init`, which offers to derive one. Answer "not now" and `CLAUDE.md` notes it: the session start is quiet until the wiki has twice as many pages.
  - **Yes** when ingests run unattended from day one, a similar wiki has a model worth copying, or you adopt a folder that already has that many pages.
  - **No** for a small subject with one or two page types. `CLAUDE.md` notes the choice, so it isn't offered again; `/wiki:init review` can still derive one.
- **Git identity:** new, adopt and review mode check it before asking or writing anything ([Set up git](#set-up-git)). Check mode does so only before it derives a data model, notes that you want none, or not now, or finishes a migration.
- **Derive and review need you.** A non-interactive run only reports the offer.
- **Check mode** also lists Markdown files outside the layout, as INFO and not as a failure. In a folder that enables the plugin but isn't a git repo, it says the wiki isn't initialised yet and points to `/wiki:init`.
- **Sources:** `raw/` is the only built-in one. You choose every other source during init, with the same flow as `/wiki:add-source`.
- **First ingest:** each source starts at `last_checked_<key>: never`. The first `/wiki:ingest <key>` checks the source and asks for a starting point. It also reviews the data model (`ontology.md`, or without one CLAUDE.md "Pages" and `templates/`) against the wiki's purpose.
- **Page templates:** with `ontology.md`, `templates/<type>.md` holds only a page's body and `{wiki} ontology show <type>` prints its frontmatter; without it, the template holds both. People and organisations start from the body of `plugins/wiki/templates/pages/entity.md`; `/wiki:init` designs the others for the wiki.

**Who starts it:**

- **Only you can start it** (`disable-model-invocation`). Claude can run the check itself: `{wiki} wiki-check` is read-only, and the guard allows it.
- **A test plan** sent to a wiki session uses `wiki-check`, or marks `/wiki:init` as a step the user runs.

### Copilot only (no Claude Code)

What was tested: [What was tested](#what-was-tested).

1. **Install** git, Python 3.11 or later and Copilot CLI, and on Windows PowerShell 7.x ([Prerequisites](#prerequisites)). Then [set up git](#set-up-git).
2. **Create the wiki** with its settings file, which installs the plugin and turns it on there ([The settings file](#the-settings-file)):
   ```bash
   mkdir -p <wiki-folder> &&
   cd <wiki-folder> &&
   git init &&
   mkdir .claude &&
   curl -o .claude/settings.json https://raw.githubusercontent.com/draitchbar/wiki-tools/main/plugins/wiki/templates/project-settings.json
   ```
   Keep the `&&`: they stop the commands when the folder can't be made, so the download never lands in another folder's `.claude/settings.json`.
3. **Install the plugin,** once per machine ([The first start on a machine](#the-first-start-on-a-machine)):
   - Start `copilot` in the folder and trust it with "remember". In a folder it doesn't trust, Copilot loads no plugin, so no guard.
   - Send a plain `hello`, nothing else.
   - Quit, start `copilot` there again, and check that the plugin loaded ([Which copy does a session run?](#update-the-plugin)).
4. **Set up the wiki.** Type these yourself; the model can't start `init` and `add-source`, which are manual-only:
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

#### The first start on a machine

Also for a wiki you cloned to a new machine. When Copilot has no copy of the plugin, it installs it from the wiki's settings at the first message, and only partly uses it until a restart:

| | Guard | Session context | `/wiki:` commands |
|---|---|---|---|
| First message | **off** | missing | unknown |
| Later messages, same session | on | missing | restart first |
| After a restart | on | there | work |

- **Keep the first message harmless,** and Copilot in its default prompts: nothing is guarded yet.
- **Don't start with a `/wiki:` command.** Copilot answers "Unknown command", sends no message and installs nothing. Send a plain message, then restart.
- **Never make `copilot -p` the first start.** Whether the plugin is installed in time varies from run to run; when it isn't, the whole run is unguarded.
- **It stays off elsewhere.** `copilot plugin list` shows `wiki@wiki-tools [disabled]`. Never enable it for your user: its guards and skills would then run in every Copilot session, not only in wikis.

To have the guard on from the first message, install by command before you start `copilot`:

```bash
copilot plugin marketplace add draitchbar/wiki-tools
copilot plugin install wiki@wiki-tools
copilot plugin disable wiki@wiki-tools
```

#### The settings file

`.claude/settings.json` in the wiki starts as a copy of the plugin's [settings template](../plugins/wiki/templates/project-settings.json).

- **`enabledPlugins`** turns the plugin on in this wiki only. In Copilot, a repository's value overrides the user's for the same plugin.
- **`extraKnownMarketplaces`** says where the plugin comes from, so a machine without it can install it from the wiki's settings alone. In Copilot, a wiki with this entry loaded the install from GitHub over a directory marketplace of the same name (2026-12-26, `tests/live/results.md`).
- **`permissions`** is Claude Code's. Copilot takes no allow or deny rules for tools from a repository's settings files, `.github/copilot/settings.json` included: the guard enforces the wiki's limits there, and step 6 saves the allows.
- **Updates stay manual** ([Update the plugin](#update-the-plugin)).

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

Why it works this way: [dev/clients.md](dev/clients.md#why-copilot-allows-works-as-it-does).

#### Permission modes

Copilot CLI is supported interactively only ([decision 21](adr.md)). Nothing enforces that.

| Mode | Use it? | Good to know |
|---|---|---|
| Default prompts | yes | |
| `assisted` | yes | Your yes in chat approves a save (below). |
| `--allow-all`, in an interactive session | fine | A save that needs your permission still asks you. |
| `--autopilot`, in an interactive session | not checked | Leave it off for a save that needs your permission. |
| Unattended: `-p`, `--autopilot`, `--allow-all` | no | The model may work without the skill's rules, or without the guard (below). |

A save needs your permission when it changes `CLAUDE.md`, `ontology.md`, `.gitignore`, `templates/` or another path outside the content folders. It asks before it pushes.

**`assisted` mode** (`defaultPermissionMode: "assisted"` in Copilot's settings):

- A skill's file reads and page edits are approved without asking.
- The skill's final `git add` and `git commit` command asks once. Answer with a plain "yes", not an "always" option, so the default prompts stay visible.
- When a save needs your permission, Copilot's reviewer answers the guard's prompt. It approves when you said yes to the skill's question in chat, and asks you when you hadn't. **In this mode your yes in chat is the approval.**

**Why unattended Copilot runs aren't supported:**

- Copilot hands a `-p` prompt's `/wiki:<skill>` to the model as words, and its skill tool refuses a manual-only skill. The model may then do the work without the skill's rules (#170).
- In a folder Copilot doesn't trust, `-p` silently loads no plugin, so no guard.

Run unattended with Claude Code instead: a routine, a [cloud session](#cloud-sessions), or

```bash
claude -p "/wiki:ingest all --unattended" --permission-mode acceptEdits
```

Without `acceptEdits`, or a rule of your own that allows the edits, every page edit is refused and the run ends with nothing written.

**Let it read the plugin's own files.** The skills read some of their rules from files in the plugin's folder, which is outside the wiki. A `claude -p` session has nobody to approve that, so without a `Read` rule for the folder the read can be refused. The ingest then fails the source that needs the file. Without the rules for PDFs, scans, Office files and images, plain text still goes in.

Add the rule to your own settings on that machine, `~/.claude/settings.json`, not to the wiki's committed `.claude/settings.json`: the folder differs per machine, and between an installed copy and a clone. For Claude Code's installed copy:

```json
{
  "permissions": {
    "allow": ["Read(~/.claude/plugins/cache/wiki-tools/wiki/**)"]
  }
}
```

| The plugin runs from | Rule |
|---|---|
| Claude Code's installed copy | `Read(~/.claude/plugins/cache/wiki-tools/wiki/**)`; it ends above the version's folder, so it holds after an update |
| a clone, Linux | `Read(//home/<you>/wiki-tools/plugins/wiki/**)` |
| a clone, Windows | `Read(//c/Users/<you>/wiki-tools/plugins/wiki/**)` for `C:\Users\<you>\wiki-tools` |

An absolute path starts with two slashes; with one, Claude Code looks below the settings file's own folder. [Which copy does a session run?](#update-the-plugin) shows the folder. Claude Code's documentation has the [rule syntax](https://code.claude.com/docs/en/permissions).

#### Both clients

Both clients can use the same wiki. Install the plugin for each ([Install the marketplace](#install-the-marketplace)), and start `claude` or `copilot` in the wiki's folder. A source is bound once per client only when the clients use different readers.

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
- **A later change** to any section needs your permission before a save pushes it ([Saving](#saving)).
- **Other top-level keys** are left for later features.

### Saving

With saving on, Claude saves the wiki's commits to its remote: when you type `/wiki:save`, and at the end of an `--unattended` ingest. A script does the push, never forced, and only to the URL and branch in the settings file. Claude itself never runs `git push`.

Turn it on for a wiki that runs in a cloud session: commits that aren't pushed are lost with the session's machine.

**Turn it on.** `/wiki:init` walks you through these steps:

1. **Push the default branch once yourself.** On GitHub: [Optional: the wiki on GitHub](#optional-the-wiki-on-github).
2. **Protect that branch against force pushes and deletion.** On GitHub this is the ruleset, and every save checks it with `gh`. On another host, do it yourself, since a save can't check it: on GitLab, Gitea or Forgejo, protect the branch with force push off; in a bare repository, run `git config receive.denyNonFastForwards true` and `git config receive.denyDeletes true`.
3. **An older wiki only:** add `!.claude/settings.wiki.json` to `.gitignore` and `wiki/log.md merge=union` to `.gitattributes`.
4. **Add the `save` section** to `.claude/settings.wiki.json`, as in the example under [Settings](#settings). `url` is the remote's URL (for a cloud session, in the `https://github.com/<owner>/<repo>` form), and `base` is the default branch.
5. **Commit and push the file yourself.**
6. **Check** with `/wiki:save --check`. It says what a save would push, and pushes nothing.

**What a save pushes:**

| Changed | `/wiki:save` | Unattended |
|---|---|---|
| `wiki/`, `raw/`, `outputs/`, `open-questions.md` | pushed | pushed |
| Anything else, such as `ontology.md` or `templates/`, and control files in any folder, such as `CLAUDE.md`, `.gitignore` or `.claude/` | shows you the diff, then asks. Answer a plain Yes, never "don't ask again" | the whole save, pages included, goes to a holding branch |

A new or changed symlink or submodule stops the save.

**A holding branch** (`claude/wiki-…`, on GitHub with a draft pull request) waits for you. Merge it to accept the change, or close the pull request to reject it, pages included. Then delete the branch: until you do, unattended runs stop.

How a save works, and how it resolves conflicts (one in `ontology.md` is yours to decide): [skills.md, "Saving"](skills.md#saving).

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
4. **Add the cloud-name lines for your sources.** In a wiki session on your machine, ask Claude to run `{wiki} sources settings`. Paste the new lines it prints into the wiki's `.claude/settings.json`. Claude's `{wiki} sources check-settings` passes when they are all there.
   Add the `PreToolUse` entry of [`cloud-hook.json`](../plugins/wiki/templates/cloud-hook.json) to `hooks` in the same file. If the setup script fails, the plugin and its guard are missing, and this hook then refuses every tool call. `{wiki} wiki-check` fails until it is there.
   Then commit and push the file: a cloud session sees only what is pushed.
5. **Turn on [Saving](#saving)** before the first real run. A cloud session's commits last only once saved.
6. **Create a cloud environment** at claude.ai/code, with:
   - the [setup script](#setup-script);
   - the [environment variables](#environment-variables);
   - the default network access, which allows GitHub.
7. **Start a first session**, with this wiki as the only repository and the new environment. Ask Claude to run `eval "git push --dry-run origin HEAD"`. The guard must refuse it with "git push is not allowed in wiki sessions". If anything else happens, the plugin didn't load: stop using the session. "The wiki plugin isn't in this cloud session" comes from the hook of step 4: check the environment. The other checks are in SETUP.md, step 5.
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

**With the OneNote reader,** add these lines after the script above. Replace `<tenant>` and `<client-id>` with those of the reader's app registration ([`onenote`](sources.md#onenote)):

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

#### Environment variables

Without OneNote, set only the first row. The other rows depend on the [`onenote`](sources.md#onenote) source and its reader plugin. No other source needs a variable.

| Variable | Value | Depends on a source? |
|---|---|---|
| `CLAUDE_CODE_PLUGIN_DIRS` | `/opt/wiki-tools/plugins/wiki` | no: every wiki needs it |
| `CLAUDE_CODE_PLUGIN_DIRS` | `/opt/wiki-tools/plugins/wiki:/opt/aitchbar-ai-tools/plugins/onenote` | `onenote`: this value in place of the one above |
| `ONENOTE_REFRESH_TOKEN` | `network-secret` | `onenote` |
| `MCP_TOOL_TIMEOUT` | `900000` | `onenote` |
| `ONENOTE_ACCESS_TOKEN` | never set it | `onenote` |

- `network-secret` is a mode word, not the token. **Never put the token itself in the wiki, the setup script or a chat.**
- `MCP_TOOL_TIMEOUT` lets a long OneNote export finish. Without it, a cloud session stops waiting after 60 seconds.
- `ONENOTE_ACCESS_TOKEN` would win over the refresh mode and pin one hour's token.

**The OneNote reader needs an environment of its own**, one per wiki, for a work account only. Besides the extra script lines and variables, it needs two allowed domains and a network secret. Follow SETUP.md, "Reader plugins".

#### While they are off

Cloud sessions are off for a wiki until you turn them on ([decision 25](adr.md)). Until then, in a cloud session:

- `{wiki} sources` runs no source, `raw` included.
- `{wiki} save` refuses every form, `--update` too, before anything is fetched or merged.
- A new session in a wiki (a folder with `raw/sync-log.md`) starts with a line telling Claude to stop, in place of the sync status. That line is only an instruction; the two refusals are enforced.

On your own machine, `{wiki} sources` prints and asks for no cloud-name rules but one kind ([dev/source-reference.md](dev/source-reference.md#cloud-names)).

How the setting is read, and why it works this way: [dev/clients.md](dev/clients.md#cloud-sessions).

## What was tested

✅ means seen working in a live run; **partly**, that some of it was; **not tested**, that no run is recorded.

| Feature | Claude Code, Windows | Claude Code, Linux | Claude Code, cloud session | Copilot CLI, Windows | Copilot CLI, Linux |
|---|---|---|---|---|---|
| Plugin on in the wiki only | ✅ | ✅ | from the environment | ✅ | ✅ |
| Guard refuses what it should | ✅ | ✅ | ✅ | ✅ | ✅ |
| Ingest of `raw` and `local-folder` | ✅ | ✅ | not tested | ✅ | not tested |
| Saving, `/wiki:save` | ✅ | ✅ | ✅ | partly: `--allow-all` and `assisted` mode | not tested |
| Unattended ingest | not tested | ✅ | ✅ | not supported | not supported |

- **The other sources,** reader by reader: [Setting up each source](sources.md#setting-up-each-source).
- **The runs themselves,** with dates and versions: `tests/live/results.md`.
