# Sources

What a source is, how to add one to your wiki, and how to set up each kind.

**Contents**
- [What a source is](#what-a-source-is)
- [Adding a source](#adding-a-source)
- [Setting up each source](#setting-up-each-source)
  - [Connect a claude.ai connector](#connect-a-claudeai-connector)
  - [Install a reader plugin](#install-a-reader-plugin)
  - [raw](#raw)
  - [local-folder](#local-folder)
  - [codebase](#codebase)
  - [github-prs](#github-prs)
  - [gmail](#gmail)
  - [google-drive](#google-drive)
  - [ms-teams](#ms-teams)
  - [jira](#jira)
  - [notion](#notion)
  - [onenote](#onenote)
  - [proton-files](#proton-files)
- [When a reader is missing](#when-a-reader-is-missing)
- [Going further](#going-further)

## What a source is

A source is where a wiki's facts come from: a mailbox, a drive, an issue tracker, a folder of files. The agent reads it and writes what it learns into the wiki's pages. The design in short:

- **Type and instance.** A type says how to read one kind of source. An instance is one wiki's use of it, under a key such as `work-mail`.
- **The contract.** Each type has one file, `SOURCE.md`. The skills follow it and know no particular source themselves.
- **Read-only.** No standard type changes what is in its source. For an online service, a read-only sign-in where there is one, the reader's own limits and deny rules for its write tools keep it so.
- **Readers.** A type for an online service names no tools. You bind it to a **reader**: a connector, an MCP server or a plugin you have.
- **Ingested or researched.** Most sources are ingested: new material goes into the pages. A codebase is too large for that, so `/wiki:research` answers questions from it.
- **Every claim is cited.** Each one names the message, file or issue it came from.
- **State.** The wiki records what it has read, so the next run knows what is new.

From a type to a source the wiki can read:

```mermaid
flowchart TD
    %% part: source
    type["Type: SOURCE.md<br/>operations, parameters, state"] -->|"/wiki:add-source"| draft["Claude drafts the instance:<br/>this wiki's parameters"]
    draft --> install["You install it: install_source.py<br/>checks it and shows the diff"]
    install --> access{"access: tools?"}
    access -->|"no"| own["The contract's own tools<br/>or wrapper script"]
    access -->|"yes: /wiki:bind-reader"| bind["Claude adds the binding to the draft:<br/>reader items, write tools denied"]
    bind --> again["You install it the same way:<br/>reader_checks.py checks the items"]
    again --> test["Each operation tested<br/>with one small read-only call"]
    test --> select["Each run, sources.py picks<br/>the items this session has"]
    select -->|"found"| read["The source is read"]
    select -->|"no reader"| skip["The source is skipped,<br/>nothing changed"]
    own --> read
```

## Adding a source

`raw` needs none of this: it is built in, and every wiki has it. For every other type, in the wiki:

1. **Draft it.** Type `/wiki:add-source <type> <key>`. Claude asks for the parameters and drafts the instance file and the settings lines.
2. **Install the drafted file** in a separate terminal, from inside the wiki's folder. Review the diff and answer `y`. The skill prints the line with `<plugin>` filled in:
   ```powershell
   # Windows, PowerShell
   py -3 -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>
   ```
   ```bash
   # Linux
   python3 -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>
   ```
3. **Paste the settings lines** it gives you into the wiki's `.claude/settings.json`.
4. **Get the reader ready,** if the type needs one: see the type's section below.
5. **Bind the reader.** Type `/wiki:bind-reader <key>`, once in each client you use. It drafts the instance file again, now with the reader. Install that file as in step 2 and, for Claude Code, paste the new settings lines. The skill then tests each operation.
6. **If you use Copilot CLI,** save the wiki's allows as its approvals: [What `copilot-allows` saves](setup.md#what-copilot-allows-saves).
7. **Commit** the files, then type `/wiki:ingest <key>`. For a codebase, use `/wiki:research` instead.

`raw`, `local-folder`, `codebase` and `github-prs` need no reader, so skip steps 4 and 5 for them.

**Installing a drafted file,** step 2:

- Use a terminal of its own, not a client's `!` prefix.
- The installer checks the file first and lists missing settings rules. It never commits.
- In Git Bash, always pass the file as an argument, as above. PowerShell and Windows Terminal also let you paste the content at the prompt, but a paste can break long lines.

**Material with no source type,** such as pages you read on the web: `/wiki:add-source manual <key>` lets the wiki cite it and track when you last checked. You put the files in `raw/`, or tell Claude the facts.

## Setting up each source

First add the source: [Adding a source](#adding-a-source), steps 1 to 3. The sections below are its steps 4 and 5, getting the reader ready and binding it.

| Type | The wiki reads | Reader | Cloud session |
|---|---|---|---|
| [`raw`](#raw) | files in the wiki's `raw/` | none | committed text only |
| [`local-folder`](#local-folder) | a folder on your machine | none | no |
| [`codebase`](#codebase) | a git clone | none | no |
| [`github-prs`](#github-prs) | merged pull requests and reviews | none | built, not tested |
| [`gmail`](#gmail) | mail threads | connector or Google's server | with the connector |
| [`google-drive`](#google-drive) | files in Drive folders | Google's server or connector | not yet |
| [`ms-teams`](#ms-teams) | channels, chats, files | connector or Work IQ | with the connector |
| [`jira`](#jira) | issues | connector or Atlassian's server | with the connector |
| [`notion`](#notion) | pages and databases below root pages | connector or Notion's server | not yet |
| [`onenote`](#onenote) | sections of a notebook | `onenote` plugin | work account only |
| [`proton-files`](#proton-files) | files in Proton Drive | `proton` plugin | no |

- **Linux and Windows** need the same.
- **The readers are examples.** Another one with the same operations works too. The full list for a type is under **Caveats** in its contract, `plugins/wiki/sources/<type>/SOURCE.md`.
- **The tables of tested readers:** ✅ means seen working in a live run; **partly**, that some of it was; **not tested**, that no run is recorded; **no**, that it can't run there. The runs, with dates and versions: [`tests/live/results.md`](../tests/live/results.md).
- **Filters** are parameters in the instance file, `.claude/sources/instances/<key>.md`. `/wiki:add-source` asks for them. To change one later, ask Claude for a new version of the file and install it ([Adding a source](#adding-a-source), step 2). For one run only, add words after the key: `/wiki:ingest gmail alice@example.com`.
- **A cloud session** also needs the wiki's [cloud setting](setup.md#cloud-sessions). Which sources run there: [cloud/SETUP.md](../plugins/wiki/cloud/SETUP.md).

### Connect a claude.ai connector

For `gmail`, `google-drive`, `ms-teams`, `jira` and `notion` in Claude Code. You connect once in claude.ai; it then works on every platform.

1. Open claude.ai, Settings → Connectors, and connect the service ([Claude's guide](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)). On a Team or Enterprise plan, an Owner enables the connector first.
2. Go back to the type's section and bind it there.

The bind drafts settings lines for you to paste. They allow the read tools and deny these:

| Type | Connector | Deny |
|---|---|---|
| `gmail` | Gmail | its write and draft tools |
| `google-drive` | Google Drive | its write tools, `get_file_permissions` |
| `ms-teams` | Microsoft 365 | its write, Outlook and people tools |
| `jira` | Atlassian MCP | its write tools |
| `notion` | Notion | its write tools, calendar and meeting writes included |

### Install a reader plugin

For `onenote` and `proton-files`. Their readers are plugins in [`draitchbar/aitchbar-ai-tools`](https://github.com/draitchbar/aitchbar-ai-tools). Each ships an MCP server, which the wiki binds.

1. **Install [uv](https://docs.astral.sh/uv/getting-started/installation/).** The client starts the plugin's server with it.
2. **Add the marketplace and install the plugin,** in each client you use. For Proton Drive, write `proton` in place of `onenote`:
   ```bash
   # Claude Code
   claude plugin marketplace add draitchbar/aitchbar-ai-tools
   claude plugin install onenote@aitchbar-ai-tools
   ```
   ```bash
   # Copilot CLI
   copilot plugin marketplace add draitchbar/aitchbar-ai-tools
   copilot plugin install onenote@aitchbar-ai-tools
   ```
3. **Restart the client.**

A marketplace added from a clone's folder works too. The binding needs no clone, no script path and no per-command rule in your user settings.

### raw

**The wiki reads** the files you put in its own `raw/` folder: PDFs, notes, exports.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| none needed | Claude Code | ✅ | ✅ | not tested |
| none needed | Copilot CLI | ✅ | not tested | no |

**Set up:** nothing. `raw` is built in and its name is reserved, so don't run `/wiki:add-source` for it. Put files in `raw/` and type `/wiki:ingest raw`.

**Limits**

- **Scanned PDFs** need OCR, which runs on Linux only ([Prerequisites](setup.md#prerequisites)). On Windows, ingest a new scan on Linux first, or Claude reads its pages as images. Claude Code needs Poppler's `pdftoppm` for that; without it, the file is listed as unread.
- **In a cloud session** only what is committed is there: Markdown, text and `raw/ocr/*.txt`. PDFs, Office files and images are gitignored, so they stay on your machine.

### local-folder

**The wiki reads** the files below one or more folders outside the wiki, listed as `roots`.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| the type's own script | Claude Code | ✅ | ✅ | no |
| the type's own script | Copilot CLI | ✅ | not tested | no |

**Filters:** `roots`, one or more folders or single files. There is no filter on file type or name.

**Set up:** the steps in [Adding a source](#adding-a-source). Give the absolute path of the folder on each machine that uses the wiki.

**Limits**

- **New files are found by modification time.** A file copied in with an old date may be missed: name its folder when you ingest.
- **Links and junctions** aren't followed.
- **Not in a cloud session:** the folder is only on your machine.

### codebase

**The wiki reads** a git clone of a repository, and its pull requests and issues if you want. It is researched per question, not ingested: `/wiki:research <key> "<question>"`. Its contract also suggests a data model for code (components, interfaces, decisions), which `/wiki:init` may offer.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| the type's own scripts | Claude Code | ✅ | not tested | no |
| the type's own scripts | Copilot CLI | partly | not tested | no |

**Partly:** a long fetch has not been seen to its end.

**Filters**

- `roots`: the whole clone, or only a folder in it.
- `ref`: the branch that counts as "the code", such as `origin/main`. Default: the remote's default branch.

**Set up**

1. Clone the repository on each machine that uses the wiki. `~/src/<repo>` is recommended.
2. **Only for pull request and issue context:** install the [GitHub CLI](https://github.com/cli/cli#installation) and sign in with an account that can read the repository:
   ```bash
   gh auth login
   ```
3. Add the source ([Adding a source](#adding-a-source)). When Claude asks for the parameters, give:
   - `roots`: one path per machine; they are alternatives.
   - `gh_user`: the account from step 2, if you want pull requests and issues.

**Limits**

- **Without `gh_user`,** pull requests and issues are off. The code itself needs no `gh`.
- **Several accounts** may stand in `gh_user`; they are tried in order. The scripts name the account per call and never switch the active one.
- **A shallow clone** works, with history only from its boundary.
- **Copilot on Windows** needs no Git Bash for it: the scripts are Python.
- **Not in a cloud session:** it needs a clone, which would be a second repository, and its scripts use only a local `gh` sign-in.

### github-prs

**The wiki reads** the merged pull requests of one GitHub repository, with their reviews, into pages about the parts of the code and the decisions behind them. It keeps:

- a design decision that a review thread or the description states or settles: how the part is meant to work, also when no code changed;
- a lesson from a review comment that was fixed in the code, if it holds beyond that case and is likely to come up again;
- a follow-up that was agreed but not yet done, as a known pitfall;
- a proposal a person declined with a reason, as a rejected decision.

Everything else is dropped, also small details of one fix, general good practice and features that are simply not built yet. Pages name no authors or reviewers.

**Rules for the whole repository** belong in its own guidelines, such as `AGENTS.md` or `CONTRIBUTING.md`. The wiki keeps one only while it is missing there. They all stand on one page, `Rules to add to <owner>/<name>`, grouped by subject, so you can add them to the repository in one go; the next ingest that finds new pull requests then removes them from the page. This comparison needs a [`codebase`](#codebase) source for the same repository, and isn't done in a cloud session.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| the type's own script | Claude Code | partly | not tested | not tested |
| the type's own script | Copilot CLI | not tested | not tested | no |

**Filters**

| Parameter | Picks |
|---|---|
| `repo` | the repository, as `owner/name` |
| `team` | pull requests written by these GitHub logins, and no others |
| `base` | the branch merged into. Default: the repository's default branch |
| `backfill` | how many pull requests the first ingest takes. Default: 30, at most 100 |

**Set up**

1. On each machine that uses the wiki, install the [GitHub CLI](https://github.com/cli/cli#installation) and sign in with an account that can read the repository's pull requests and contents:
   ```bash
   gh auth login
   ```
2. Add the source ([Adding a source](#adding-a-source)). Claude asks for the parameters above and for `gh_user`, the account from step 1. For several machines or people, list several; the first that is signed in is used. For cloud sessions, also list the account of Claude's GitHub connection.
3. Type `/wiki:ingest <key>`. The first time, stay with it: Claude shows the list of pull requests, and settles with you which parts of the code get a page. Finish this first round in one go: until it is done, each newly merged pull request pushes out the oldest on the list.

**To change the team,** ask Claude for a new version of the instance file and install it ([Adding a source](#adding-a-source), step 2). Ingest what is waiting before you remove someone. A new member's pull requests count from the newest pull request already ingested on. Raising `backfill` later brings in nothing older.

**An older instance file** may have a `merged_before` line, which no longer does anything. Delete it the same way; with a date in it, the source refuses to run until you do.

**Limits**

- **What is worth keeping** is the agent's judgement, and the rule for it has been calibrated on only a small sample of real comments. Read the first pages closely.
- **Each pull request is read once.** Comments added later are missed.
- **A lesson may be out of date** when a later change undid it. With a [`codebase`](#codebase) source for the same repository in the wiki, Claude checks each one against the code first.
- **Reviews that are only a summary** give few conventions and pitfalls from fixes: a fix shows only near a comment on a line of code. Design decisions, agreed follow-ups and reasoned refusals in them still count.
- **The account's token can usually write.** The script only reads, and it warns when the token could push.
- **In Copilot CLI** you are asked once per session to allow reading the cache folder, where long pull requests are saved.
- **Only github.com,** one repository per source.

**In a cloud session or routine** (built, not yet tested live)

- The session starts with the wiki as its only repository. Claude then attaches the code repository itself, with read access and without a clone. The guard allows no other repository.
- Claude's GitHub connection must reach the code repository, and its account must be in `gh_user`. Otherwise the source stops with a message.
- Read access doesn't stop writes there, so an account that can only read the code repository is safer. The script warns when the account can push.
- Claude can't check lessons against the code there, since `codebase` doesn't run in the cloud. If the wiki has a `codebase` source for the repository, do the first round on your own machine.
- Whether a review thread was resolved or outdated isn't shown. Nothing Claude keeps depends on it.

### gmail

**The wiki reads** the mail threads under the instance's `labels`, `senders` and `recipients`. It starts 7 days before the last ingest and skips a thread its sync log names, unless a message came on or after that run's date.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| Gmail (claude.ai connector) | Claude Code | partly | partly | partly |
| `google_gmail` (Google's MCP server) | Claude Code | not tested | ✅ | no |
| `google_gmail` (Google's MCP server) | Copilot CLI | ✅ | partly | no |

**Partly:** the connector without an attachment, an HTML-only mail or a scheduled cloud run; Copilot CLI on Linux without an ingest.

**Filters.** A thread is read when it matches any of the first three:

| Parameter | Matches | Example |
|---|---|---|
| `labels` | threads with the label | `Receipts` |
| `senders` | mail from a name or address | `alice@example.com` |
| `recipients` | mail to an address | `bob@example.com` |
| `exclude` | leaves threads out, by Gmail search terms | `-category:promotions` |

**Set up in Claude Code**

1. Connect the Gmail connector: [Connect a claude.ai connector](#connect-a-claudeai-connector). It is the one to choose if you need attachments.
2. Or use Google's server: create the sign-in client ([step 1](google-setup.md#1-google-cloud-create-your-project-and-sign-in-client)), then add `google_gmail` ([step 3](google-setup.md#3-claude-code)).
3. Type `/wiki:bind-reader <key>`. With both readers there, it asks which one to use.

**Set up in Copilot CLI**

1. Create the sign-in client: [step 1](google-setup.md#1-google-cloud-create-your-project-and-sign-in-client) of the Google setup.
2. Add `google_gmail` and sign in: [step 2](google-setup.md#2-copilot-cli). Keep the server's name as it is.
3. Type `/wiki:bind-reader <key>`.

**Limits**

- **Attachments** can't be downloaded through Google's server. Save the ones the wiki needs to `raw/`, or use the connector in Claude Code, which takes files up to 12 MB.
- **An error at sign-in,** such as HTTP 403: [If it fails](google-setup.md#if-it-fails).
- **No drafting:** the deny rules include the draft tools, so a wiki session can't draft mail.
- **Calendar and Tasks** have servers too, on the same page. They answer questions but aren't source types.

### google-drive

**The wiki reads** the files below the instance's `folders`, subfolders included. Each folder is written `<folder path> (<folder id>)`. Every run walks every folder and compares it by file ID with the state in the repo, so a file moved in with an old date is found.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| `google_drive` (Google's MCP server) | Claude Code | ✅ | partly | no |
| `google_drive` (Google's MCP server) | Copilot CLI | partly | partly | no |
| Google Drive (claude.ai connector) | Claude Code | not tested | partly | not yet |

**Partly:** ingests ran, but none of them fetched a new file.

**Filters:** `folders`, one or more, each with all its subfolders. There is no filter on file type or name.

**Set up in Claude Code**

1. Create the sign-in client: [step 1](google-setup.md#1-google-cloud-create-your-project-and-sign-in-client) of the Google setup.
2. Add `google_drive` and sign in: [step 3](google-setup.md#3-claude-code). Keep the server's name as it is.
3. Type `/wiki:bind-reader <key>`.

You can use the connector instead ([Connect a claude.ai connector](#connect-a-claudeai-connector)). Which one fits your files: [Use it in a wiki](google-setup.md#5-use-it-in-a-wiki).

**Set up in Copilot CLI:** the same three steps, but add the server with [step 2](google-setup.md#2-copilot-cli) of the Google setup.

**Limits**

- **Formats it can't read as text** are downloaded into the cache. Google's server refuses files over 10 MB.
- **Small files that aren't text** (`.drawio`, `.svg`, archives) under about 37 KB may be skipped with Google's server.
- **A large folder** costs many calls, since every run lists every file.
- **Files Google leaves out** of its server's listings aren't counted: download-restricted, client-side encrypted and malware-flagged ones.
- **Not in a cloud session yet:** the connector's cloud name isn't known.

### ms-teams

**The wiki reads** the `channels`, `chats` and SharePoint `folders` you list, and nothing else in Teams.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| Microsoft 365 (claude.ai connector) | Claude Code | ✅ | not tested | partly |
| Work IQ (`workiq@copilot-plugins`, an MCP server) | Copilot CLI | ✅ | not tested | no |

**Partly:** listing and reading in a cloud session, not an ingest.

**Filters.** List at least one channel, chat or folder:

| Parameter | Picks |
|---|---|
| `channels` | channels, with all posts and replies |
| `chats` | group or meeting chats; a 1:1 chat only when you name it |
| `folders` | SharePoint folders, or a whole library |
| `exclude_senders` | leaves out messages from these senders, such as bots |

**Set up in Claude Code**

1. Have a Microsoft Entra Global Administrator approve the Microsoft 365 connector for your organisation: [set up the Microsoft 365 connector](https://support.claude.com/en/articles/12542951-set-up-the-microsoft-365-connector).
2. Check that it was granted these Graph permissions:
   - `ChannelMessage.Read.All`, `Channel.ReadBasic.All` and `Chat.Read`;
   - `Files.Read.All` or `Sites.Read.All`.
3. Connect it: [Connect a claude.ai connector](#connect-a-claudeai-connector).
4. Type `/wiki:bind-reader <key>`.

**Set up in Copilot CLI**

1. Have your tenant administrator set up consent and billing for Work IQ. [Microsoft's Work IQ page](https://github.com/microsoft/work-iq) says both must be in place first.
2. Install the Work IQ plugin. This command is not yet checked live; Microsoft's page installs the plugin from its own marketplace instead:
   ```bash
   copilot plugin install workiq@copilot-plugins
   ```
3. Restart `copilot` and sign in when it asks.
4. Type `/wiki:bind-reader <key>` and bind the server `workiq`. Don't bind a Copilot connector: the guard refuses those.
5. Allow `workiq(fetch)` and `workiq(fetch_blob)` once, at their first prompt.

**Limits**

- **A team's id:** take it from the `groupId=` part of a channel link. `Team.ReadBasic.All`, which would list the teams, is usually missing and not needed.
- **Files through Work IQ:** nothing over 4 MB, and small files that come back inline are skipped.
- **Folders through Work IQ** must be a listed channel's files folder or below it, or be given as an item id. A whole library works only when it is a listed channel's files folder, as for some private channels.
- **An expired Work IQ sign-in** stops the ingest. Reconnect with `/mcp auth workiq` and run it again.
- **With the connector,** an edit to an older chat message goes unseen. So does a file edited without a change of size, unless a message links to it or you name it.

### jira

**The wiki reads** the issues its `scopes` match, into project pages.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| Atlassian MCP (claude.ai connector) | Claude Code | ✅ | not tested | ✅ |
| Atlassian's MCP server, `/v2/mcp` | Copilot CLI | ✅ | not tested | no |

**Filters.** Each scope is a name and one or more clauses. An issue must match every clause in a scope, and is read when it matches any scope:

| Clause | Picks |
|---|---|
| `under: ABC-100` | an initiative or epic, and everything below it |
| `project: ABC` | a project |
| `team: <team id> (Team Blue)` | a team's issues |
| `component: Search` | a component |
| `type: Epic, Story` | issue types |
| `jql: <clause>` | anything else, in Jira's own query language |
| `except: <scope name>` | leaves out what another scope covers; that scope may use only `under`, `project` and `type` |

For example, two epics, and one team's work on a component:

```
scopes:
  - help-search | under: ABC-100, ABC-80
  - team-blue | team: 11111111-2222-3333-4444-555555555555 (Team Blue) | component: Search
```

- `exclude_types` leaves out issue types, such as `Sub-task`.
- `skip_comment_authors` skips comments from automation accounts.
- **To change a scope later,** give it a new name. Older issues come in only for a new name.

**Set up in Claude Code**

1. Connect the "Atlassian MCP" connector: [Connect a claude.ai connector](#connect-a-claudeai-connector).
2. Type `/wiki:bind-reader <key>`.

**Set up in Copilot CLI**

1. Add [Atlassian's MCP server](https://github.com/atlassian/atlassian-mcp-server) to `~/.copilot/mcp-config.json`, or to a project `.mcp.json`. The entry, inside `"mcpServers"` (the live runs didn't record theirs, so this exact form is not yet checked):
   ```json
   "atlassian": {
     "type": "http", "url": "https://mcp.atlassian.com/v2/mcp",
     "tools": ["*"]
   }
   ```
   - **URL:** `https://mcp.atlassian.com/v2/mcp`. Not `/v1/mcp`: it has other tool names and, says the server itself, is removed 2027-03-01.
   - **Server key:** any name of letters, digits, `_` and `-`, with no `__`, no `_` at its end and no `github` in it.
   - **No literal `$`** in its args and headers: Copilot expands `$VAR`.
2. Start `copilot` again and sign in (OAuth): `/mcp auth <server>`.
3. Type `/wiki:bind-reader <key>` and bind that server. Don't bind a Copilot connector: the guard refuses its tools.

**Limits**

- **Comments and remote links** are read only when needed. Attachments aren't downloaded.
- **In a cloud session,** finding a project and listing remote links are unavailable.
- **If you leave out `site access`** from the binding, `search` is the first call of each run instead.

### notion

**The wiki reads** the pages below the root pages you name, the pages in their databases included. An edited page comes back at the next ingest, and pages that were never read are reported.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| Notion (claude.ai connector) | Claude Code | not tested | not tested | not yet |
| Notion's MCP server | Copilot CLI | not tested | not tested | no |

**Not tested:** before it became a standard type, a wiki-local version ingested pages from a database through the connector. Reading attached files and comments, and finding a renamed page, have not been seen working.

**Filters**

- `pages`: the root pages, each as `<page title> (<page id>)`, such as `Garden notes (11111111-2222-3333-4444-555555555555)`. Without the id, the first ingest looks it up and proposes it.
- `skip`: pages to leave out, in plain words, such as "everything in the database Recipes". Claude asks when a page is borderline.

**Set up in Claude Code**

1. Connect the Notion connector: [Connect a claude.ai connector](#connect-a-claudeai-connector).
2. Type `/wiki:bind-reader <key>`.

**Set up in Copilot CLI**

1. Add Notion's own server to `~/.copilot/mcp-config.json`, inside `"mcpServers"` (not yet checked live):
   ```json
   "notion": {
     "type": "http", "url": "https://mcp.notion.com/mcp",
     "tools": ["*"]
   }
   ```
2. Start `copilot` again and sign in: `/mcp auth notion`.
3. Type `/wiki:bind-reader <key>`.

**A stronger limit (not tested):** Notion's docs say that a connection owned by the workspace offers only the tools an admin selects. With only read tools selected, nothing can write. Such a connection can't read attached files.

**Limits**

- **Read-only rests on the deny rules,** by tool name. Notion can add a write tool that no rule names yet; the ingest warns about one it sees, and binding again adds it.
- **The guard doesn't keep a read inside the root pages.** The contract tells Claude to stay there, but the connection can reach all you can see in the workspace.
- **Databases:** on plans other than Business and Enterprise, listing rows uses a limited allowance that the whole workspace shares. When it is used up, or a database can't be listed in full, the report says so and the next ingest looks again. If the first ingest can't list a database in full, unattended runs skip the source until one can, or until a `skip` rule leaves the database out.
- **A large root** costs many calls, since every run opens every page.
- **An unattended ingest** lists attached files without reading them, and they aren't raised again unless the page changes. It only reports pages never read, and pages edited on the day they were last read.
- **Not in a cloud session yet:** the connector's cloud name isn't known.

### onenote

**The wiki reads** the pages of the sections (tabs) you name, as `Notebook > [Group > …] Section`. An edited page comes back at the next ingest.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| `onenote` plugin (MCP server) | Claude Code | ✅, work account | ✅, personal account | ✅, work account |
| `onenote` plugin (MCP server) | Copilot CLI | partly, work account | not tested | no |

**Partly:** an ingest ran, but had no page to fetch.

**Filters**

- `sections`: the sections to read, such as `Garden > Meetings`.
- `skip`: pages to leave out, in plain words, such as "1:1 meeting pages". Claude asks when a page is borderline.

**Set up**, on each machine. The reader's own page has the details: [Setting up the onenote reader](https://github.com/draitchbar/aitchbar-ai-tools/blob/main/plugins/onenote/docs/setup.md).

1. Install the `onenote` plugin: [Install a reader plugin](#install-a-reader-plugin).
2. **Work or school account only:** create an app registration that has only `Notes.Read`, and write the config file ([how](https://github.com/draitchbar/aitchbar-ai-tools/blob/main/plugins/onenote/docs/setup.md#work-or-school-account)). A personal account needs neither.
3. Sign in, in your own terminal: use the line under [Sign in](https://github.com/draitchbar/aitchbar-ai-tools/blob/main/plugins/onenote/docs/setup.md#3-sign-in) there, with `--browser` for a work account. The reader's `status` prints the line too.
4. Type `/wiki:bind-reader <key>` in each client.

**In a cloud session or routine,** the reader needs an environment of its own: [cloud/SETUP.md](../plugins/wiki/cloud/SETUP.md#reader-plugins), "Reader plugins".

**Limits**

- **Shared notebooks:** one shared personally from someone else's OneDrive isn't listed, whichever tool is used.
- **Ink drawings** aren't read, and embedded videos come back as links at most.
- **Keep the wiki's repository private:** its state file holds a hash of each page's text.

### proton-files

**The wiki reads** the files below the instance's `roots`, remote paths that start `/my-files/`.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| `proton` plugin (MCP server) | Claude Code | ✅ | partly | no |
| `proton` plugin (MCP server) | Copilot CLI | ✅ | partly; the plugin doesn't claim it yet | no |

**Partly:** an ingest ran, but had no file to download.

**Filters:** `roots`, one or more folders or single files, such as `/my-files/Receipts`. There is no filter on file type or name.

**Set up**, on each machine. The reader's own page has the details: [the `proton` plugin](https://github.com/draitchbar/aitchbar-ai-tools/blob/main/plugins/proton/README.md).

1. Install the `proton-drive` CLI, as that page's step 1 says. It must be on the PATH your client starts with; check in that terminal:
   ```bash
   proton-drive version
   ```
2. Sign in, in your own terminal. It opens a browser:
   ```bash
   proton-drive auth login
   ```
3. Install the `proton` plugin: [Install a reader plugin](#install-a-reader-plugin).
4. Type `/wiki:bind-reader <key>` in each client.

**Limits**

- **Proton Docs and Sheets** can't be downloaded. Export them by hand.
- **A large root takes minutes,** since every run walks every folder. If the client gives up waiting, raise its tool timeout (Claude Code: `MCP_TOOL_TIMEOUT`, in milliseconds) and restart it.
- **The plugin's own hook** refuses commands that name `proton-drive`, in every session where the plugin is enabled.
- **Not in a cloud session:** the CLI and its sign-in are on your machine.

## When a reader is missing

An ingest first checks that the session has the tools the source is bound to. If one it needs is missing, the ingest stops, or skips the source, and changes nothing. What to do depends on where you are:

| Session | Do this |
|---|---|
| Claude Code on your machine | Reconnect the reader. If it is gone or has other tool names, bind again: `/wiki:bind-reader <key>` |
| Claude Code cloud session | Attach the connector to the session or the routine |
| Copilot CLI | Configure the server or sign in: `/mcp auth <server>`. Bind only if the source was never bound in Copilot |

**If the state file can't be committed:** `onenote` and `google-drive` keep their state in the wiki, in `raw/state/<key>.tsv`. When `.gitignore` hides `raw/`, the run stops and names the line. Change `raw/` to `raw/*`, and add `!raw/state/` and `!raw/state/*.tsv` after it.

**Several machines:** run `{wiki} save --update` before an ingest, so that it starts from the state the last one left.

## Going further

- **A source type of your own:** `/wiki:add-source <type>` with a name that doesn't exist drafts one with you, kept in the wiki's `.claude/sources/types/`.
- **Research a codebase:** [skills.md, "Research"](skills.md#research).
- **How contracts, instances and bindings work,** in detail: [dev/source-reference.md](dev/source-reference.md).
