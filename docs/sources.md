# Sources

How the wikis read their sources: what a source is, how to set up each one, and the rules behind them.

**Contents**
- [What a source is](#what-a-source-is)
- [Adding a source](#adding-a-source)
- [Setting up each source](#setting-up-each-source)
  - [Connect a claude.ai connector](#connect-a-claudeai-connector)
  - [Install a reader plugin](#install-a-reader-plugin)
  - [raw](#raw)
  - [local-folder](#local-folder)
  - [codebase](#codebase)
  - [gmail](#gmail)
  - [google-drive](#google-drive)
  - [ms-teams](#ms-teams)
  - [jira](#jira)
  - [onenote](#onenote)
  - [proton-files](#proton-files)
- [Types and instances](#types-and-instances)
- [Commands](#commands)
- [What the core may know](#what-the-core-may-know)
- [Reader binding](#reader-binding)
  - [Selection](#selection)
  - [Cloud names](#cloud-names)
  - [Session surface](#session-surface)
- [OneNote reader](#onenote-reader)
- [Proton Drive reader](#proton-drive-reader)
- [Upgrading an existing wiki](#upgrading-an-existing-wiki)
  - [Moving to repo state](#moving-to-repo-state)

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

Why it is built this way: [decisions](adr.md) 2, 5 and 11.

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

`raw`, `local-folder` and `codebase` need no reader, so skip steps 4 and 5 for them. What these steps do in detail: [Commands](#commands).

## Setting up each source

First add the source: [Adding a source](#adding-a-source), steps 1 to 3. The sections below are its steps 4 and 5, getting the reader ready and binding it.

| Type | The wiki reads | Reader | Cloud session |
|---|---|---|---|
| [`raw`](#raw) | files in the wiki's `raw/` | none | committed text only |
| [`local-folder`](#local-folder) | a folder on your machine | none | no |
| [`codebase`](#codebase) | a git clone | none | no |
| [`gmail`](#gmail) | mail threads | connector or Google's server | with the connector |
| [`google-drive`](#google-drive) | files in Drive folders | Google's server or connector | not yet |
| [`ms-teams`](#ms-teams) | channels, chats, files | connector or Work IQ | with the connector |
| [`jira`](#jira) | issues | connector or Atlassian's server | with the connector |
| [`onenote`](#onenote) | sections of a notebook | `onenote` plugin | work account only |
| [`proton-files`](#proton-files) | files in Proton Drive | `proton` plugin | no |

- **Linux and Windows** need the same.
- **The readers are examples.** Another one with the same operations works too. The full list for a type is under **Caveats** in its contract, `plugins/wiki/sources/<type>/SOURCE.md`.
- **The tables of tested readers:** ✅ means seen working in a live run; **partly**, that some of it was; **not tested**, that no run is recorded; **no**, that it can't run there. The runs, with dates and versions: [`tests/live/results.md`](../tests/live/results.md).
- **Filters** are parameters in the instance file, `.claude/sources/instances/<key>.md`. `/wiki:add-source` asks for them. To change one later, ask Claude for a new version of the file and install it ([Adding a source](#adding-a-source), step 2). For one run only, add words after the key: `/wiki:ingest gmail alice@example.com`.
- **A cloud session** also needs the wiki's [cloud setting](setup.md#cloud-sessions). Which sources run there: [cloud/SETUP.md](../plugins/wiki/cloud/SETUP.md).

### Connect a claude.ai connector

For `gmail`, `google-drive`, `ms-teams` and `jira` in Claude Code. You connect once in claude.ai; it then works on every platform.

1. Open claude.ai, Settings → Connectors, and connect the service ([Claude's guide](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)). On a Team or Enterprise plan, an Owner enables the connector first.
2. Go back to the type's section and bind it there.

The bind drafts settings lines for you to paste. They allow the read tools and deny these:

| Type | Connector | Deny |
|---|---|---|
| `gmail` | Gmail | its write and draft tools |
| `google-drive` | Google Drive | its write tools, `get_file_permissions` |
| `ms-teams` | Microsoft 365 | its write, Outlook and people tools |
| `jira` | Atlassian MCP | its write tools |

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
| none needed | Claude Code | ✅ | not tested | not tested |
| none needed | Copilot CLI | ✅ | not tested | no |

**Set up:** nothing. `raw` is built in and its name is reserved, so don't run `/wiki:add-source` for it. Put files in `raw/` and type `/wiki:ingest raw`.

**Limits**

- **Scanned PDFs** need OCR, which runs on Linux only ([Prerequisites](setup.md#prerequisites)). On Windows, ingest a new scan on Linux first, or Claude reads its pages as images.
- **In a cloud session** only what is committed is there: Markdown, text and `raw/ocr/*.txt`. PDFs, Office files and images are gitignored, so they stay on your machine.

### local-folder

**The wiki reads** the files below one or more folders outside the wiki, listed as `roots`.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| the type's own script | Claude Code | ✅ | not tested | no |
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
- **Not in a cloud session:** the clone would be a second repository, and `gh` has no login there.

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
- **Folders through Work IQ** must be a listed channel's files folder or below it, or be given as an item id.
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
- **Keep the wiki's repository private:** its state file holds a hash of each page's text ([Moving to repo state](#moving-to-repo-state)).

More on the binding: [OneNote reader](#onenote-reader).

### proton-files

**The wiki reads** the files below the instance's `roots`, remote paths that start `/my-files/`.

| Reader | Agent harness | Windows | Linux | Cloud session |
|---|---|---|---|---|
| `proton` plugin (MCP server) | Claude Code | ✅ | partly | no |
| `proton` plugin (MCP server) | Copilot CLI | ✅ | not tested; the plugin doesn't claim it yet | no |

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

More on the binding: [Proton Drive reader](#proton-drive-reader).

## Types and instances

The rest of this page is reference. The wiki skills know no particular source. They talk to every source through its **contract**.

- **Source type**: a `SOURCE.md` contract. The template, `plugins/wiki/templates/source-type/SOURCE.md`, explains each field.
  - **Frontmatter** (flat, bash-parseable): access kind, platforms, the parameters an instance must supply, the state it needs, `cite_prefix`, allowed read and bookkeeping tools, forbidden tools, guard words and wrapper scripts. A tool-neutral one may add `probe` (what a session tests first) and `cursor_groups` (operations that stand or fall together).
  - **Body:** one section per operation, **Check**, **List new**, **Fetch**, **Mark ingested**, **Cite**, **Resolve citation**, plus **Caveats**. Optional: **Data model**, page types, relations and competency questions that `/wiki:init` may offer; they are suggestions, not the wiki's model.
- **Standard types** live in `plugins/wiki/sources/<type>/`: `gmail`, `google-drive`, `ms-teams`, `jira`, `proton-files`, `local-folder`, `codebase`, `onenote`.
- **Local types** live in a wiki's `.claude/sources/types/<type>/`. They have no test harness, and can't reuse a standard type's name.
  - They may ship wrapper scripts. New ones are Python, stdlib only, using the shared checks of `wrapperlib.py`, and are run as `wiki.py run <type> <wrapper>.py`, as the standard `local-folder`'s `read.py` is.
  - A wiki's existing bash wrappers stay in their plain form. One that sources the plugin's old bash library (removed 2026-12-20) no longer runs, and `wiki-check` fails it until it is ported to Python.
- **Source instance**: a wiki's use of a type, `.claude/sources/instances/<key>.md` (type, parameters, agreed state fields).
  - The key is the `/wiki:ingest <key>` argument and names the state lines (`last_checked_<key>`, ...) in `raw/sync-log.md`.
  - One wiki may have several instances of one type. `raw` (built in) and `all` (`/wiki:ingest all`) are reserved and can't be instance keys.
  - `folders_checked_<key>` (`ms-teams`, folder listings with modified times): its own state field, the UTC date a folder walk started, written only by a "list folder: modified times yes" reader (the snapshot mode leaves it alone). The next bind adds it to an instance; missing counts as never, so the first run walks every folder in full.
- **Manual key**: a `last_checked_<key>` line with no instance file (e.g. `web`). Its material enters via `raw/` or as user statements; sync-status and `wiki.py sources list` show it, `/wiki:ingest` can't read it, and lint accepts citations starting `<key>:`. Add one with `/wiki:add-source manual <key>`.
- **Read-only by contract** (except `access: tools`, below). The only writes a type may declare are narrow bookkeeping; no standard type declares one, and a wiki-local type may. The guard reads every contract and instance at hook time; `.claude/sources/` and `plugins/wiki/sources/` are protected, so Claude drafts these files and you save and commit them.

### Research types

A type with `mode: research`, e.g. `codebase`, is for a source too large or too fast-moving to ingest. `/wiki:ingest` refuses it and sync-status leaves it out. `/wiki:research <key> "<question>" [--critique] [--worktree]` researches it on demand:

- **The main session** plans and dispatches up to 10 `wiki:source-researcher` agents per step (at most 5 steps), with notes in `~/.cache/wiki-sources/<wiki>/<key>/runs/`.
- **Every brief** is scoped by the run's search paths, from the contract's **Research**, e.g. `codebase`'s 2 to 6 pathspecs in `plan.md`.
- **A long operation** the contract names (`codebase`'s `fetch`) is started by the main session itself.
- **An optional `wiki:critic`** checks every claim through its own agents (at most 3 rounds).
- **Findings** are merged into existing pages, cited at a pinned commit. The shared schema tells wiki sessions to check such citations for drift before answering from them.
- **With `agent_only: yes`** the main session can't read the source at all; only subagents can. The guard blocks its Read, Grep and Glob there, and every wrapper operation outside the contract's `main_ops`.

### Tool-neutral types

A type with `access: tools` (`onenote`, `proton-files`, `jira`, `google-drive`, `ms-teams`, `gmail`) names no tools. It lists the operations it needs (list sections, list pages, read a page, ...), and the session uses whatever this machine supplies for them: a CLI, a skill or an MCP server. The contract allows no tools (only its own cache folder may be allowed); the allow and deny rules come from each instance's binding ([Reader binding](#reader-binding)).

How read-only is kept is in each contract's Caveats:

| Type | What keeps it read-only |
|---|---|
| `onenote` | **The connection's scope** (Graph `Notes.Read`). Check reports the scope and warns if it can write. |
| `proton-files` | **The reader's read-only operations**, since Proton has no read-only sign-in: the `proton` plugin's MCP server, read commands only, and its own hook. The contract still denies and guards the `proton-drive` CLI itself (`forbidden_tools`, `guard_words`), so only the reader reaches it. |
| `jira`, `google-drive`, `ms-teams`, `gmail` | **The connection's access or scope** (`drive.readonly` for Drive and `gmail.readonly` for Gmail, where the reader can have them; the Graph read permissions for Teams) **and the deny rules for the reader's write tools** (the instance's `reader_deny`). |

What some of them keep as state, and how they stay inside their parameters:

- **`google-drive`** keeps a date state beside its state in the repo (`raw/state/<key>.tsv`, `snapshot: repo`).
- **`onenote`** has a cursor on the section modified time and a row per page (id, path, hash) in the wiki's `raw/state/<key>.tsv`. So edited pages come back, and local and cloud runs share what was seen. Page modified times from Graph can't be trusted.
- **`proton-files`:** the session passes the instance's `roots` to the reader on every call that takes them, and the file's root as download's base. This is a reader-side check, weaker than the wrapper that read them from the instance before 2026-11-07.

## Commands

### What `/wiki:add-source` does

`/wiki:add-source <type> [key]` reads the contract, asks for the parameters and agrees the state. Then:

- It drafts the instance file, the CLAUDE.md line, the sync-log line and the settings rules (`{wiki} sources settings <type> --key <key>`; cache rules come narrowed to `~/.cache/wiki-sources/<wiki>/<key>/`).
- It checks your edited settings with `{wiki} sources check-settings`.
- For a wiki used from Copilot CLI, it gives the line that saves those allows as Copilot's approvals (`{wiki} copilot-allows --write`, run in a terminal; `docs/setup.md`, "Copilot only", step 6).
- For a type that doesn't exist, it drafts a local type with you.

### Installing a drafted file

You install each drafted file yourself, one at a time, in a separate terminal (PowerShell 7, bash or Git Bash), not with a client's `!` prefix. The line, with `<py>` as `py -3` on Windows and `python3` elsewhere, is `<py> -I -S -X utf8 '<plugin>/scripts/wiki.py' install-source-file instances/<key>.md <file>`.

- **It checks the file first** and lists missing settings rules. It never commits.
- **With the file as an argument,** the answer is read from the terminal or stdin.
- **On Windows** a pipe or redirect without a file argument is refused.
- **Pasting at the prompt** works in a console such as PowerShell or Windows Terminal, not in Git Bash's mintty, where you pass the file as an argument. A paste can break long lines.

### Adding or promoting a standard type

In a session in wiki-tools, `/new-source-type <type>` or `/new-source-type promote <wiki path> <type>`. It researches the connector or CLI read-only, fills the contract, writes the wrapper, tests and guard fixtures, and ends with a green `run-tests.sh`. Promotion is your call, when a local type has proved useful.

### The `sources` commands

`{wiki} sources list|show <key>|select <key> [<name>...]|due|catalog|contract <type> [--section <name>]...|settings [<type>... [--key <key>]]|check-settings`, run in a wiki, shows what the skills see.

- **`due`** is what `/wiki:ingest all` ingests: every source last checked before today, oldest first (`raw` only when sync-status doesn't find it unchanged). The rest is under Not due (checked today, nothing new in `raw/`) or Skipped, with the reason:
  - research, `never`, **Check needed**, invalid, not available on this platform, manual key, unreadable date;
  - no reader in this session (e.g. a local command in a cloud session);
  - no root on this machine: an `access: filesystem` instance none of whose `roots:` exists here. `show` and `select` refuse it, saying to add this machine's path to `roots:`.
- **`show <key>`** prints the instance's state, reader lines and instance file, then the contract's path and section names (`top` first) with the command to read them, not the contract.
- **`contract <type>`** prints the whole contract. With `--section <name>` (repeatable) it prints only those parts, in contract order: `top` (the frontmatter and the text before the first `##` heading) or a `## <name>` section (a heading inside fenced code isn't one). An unknown name exits 1 with the list.

The ingest, audit and clarify skills read a contract by section as each step comes (`/wiki:ingest`), so none of their reads is long enough to spill to a file (issues #165, #228). `/wiki:bind-reader` and `/wiki:add-source` still read the whole contract.

## What the core may know

The core (skills, schema, scripts, guard, templates) knows no particular source or reader (`docs/adr.md`, 2).

- **The rule:** the core may read any key of a contract or an instance and act on it. It may not branch on a type, server or tool name, or hold a list of them; an example after "e.g." is fine. `tests/test_source_neutral.py` checks the code, review the prose. User guides may name types.
- **Two data files hold server names,** and are read like a contract: `connectors.md` ("Cloud names", below) and `copilot-reads.md`, the read tools a Copilot session may call without a binding, for a question you ask. What such a read returns only answers you: the schema keeps it out of pages and citations, which the guard can't check.
- **Other exceptions:** the limit on a dispatcher's tool ("Reader binding", below) is generic, but has one user today, so it could move to a reader plugin. The folder snapshot (`{wiki} file-snapshot`) is generic and stays in the core (`docs/layout.md`): it compares a walk with the saved one by a version token per item (a size, a time or a hash). The guard's refusal of GitHub's MCP tools is a protection, not a reader. Hosts are outside the rule: `save.py` calls GitHub's REST API when the remote is on GitHub.
- **Read-only without permission rules:** where these can't keep a type read-only, its wrapper allows only listed operations.
- **A reader with code** is a plugin beside `wiki`, bound through the MCP server it ships, like any connector. The core has no lookup, runtime or guard opening for such plugins. Such a reader may write the rows `{wiki} file-snapshot` reads, a documented format, as the `onenote` reader does.
- **Not taken: a plugin that holds only a reader's notes,** so that a contract names no connector. Built for `ms-teams`, it took about 430 lines in the core, six mechanisms and a migration in each wiki, to move about 25 lines of prose. Until a type has a second reader or a reader brings code, a type's `SOURCE.md` names the readers seen working (`docs/roadmap.md`, **Reader plugins for connector workarounds**).

## Reader binding

How a tool-neutral instance names its reader, and why it is done this way: `docs/adr.md`, 11.

- **The bind:** `/wiki:add-source` records which reader the user means to use; `/wiki:bind-reader <key>`, run in the main session of the client being bound (Claude Code local or Copilot CLI), then drafts the instance's binding, has you install it and tests it, in that order in both clients, following the contract's `## Bind` section. The bind is merged: it keeps the other client's items and adds this session's. It ends with the line that updates the other client's copy of the plugin, since an older copy can't use an item form it doesn't know ("Newer forms", below). A copy from before the `mcp:` form does worse: its guard ignores an `mcp:` deny item, so update it before the other client's next session.
- **Until the bind** the guardrail is weaker: the rules for a reader's tools, its write denies included, come from the instance, so `{wiki} sources settings <type>` prints none of them. An unbound instance can't ingest.
- **During the tests:** in Copilot a tool no installed binding names is refused, or left to Copilot's prompt, so no test can count on a call before the install. Read-only during the tests rests on the installed denies and on your answers at the prompts: a plain "Yes" in Claude Code; in Copilot "don't ask again" for a bound read tool, never for a write tool.
- **`reader`** (a frontmatter list): `<operation>: <item>`, the operation as the contract's `operations` names it. Frontmatter lists are read literally, not as YAML, so a quoted item is refused. An item is
  - a literal, `mcp__<server>__<tool>`: the tool's Claude name, never usable in Copilot;
  - `mcp:<server>/<tool>`: for both clients, when both have the server under that key (no `__` in it, no `_` at its end). For the settings and the guard it is its literal too. With ` @copilot` at the end, a server only Copilot has, with no Claude rule;
  - a shell rule, `Bash(…)` or `PowerShell(…)`.
- **Alternatives:** several items for one operation are alternatives; it is usable when any of them is. One tool may serve two operations, but not stand twice under one. Refused across the wiki: one tool bound with and without `@copilot`, and an `mcp:` item whose Copilot name (`<server>-<tool>`) another bound or denied tool has too.
- **Limits:** an MCP item may end in one `<field>=<value>` (before `@copilot`), such as a dispatcher's `name=listJiraProjects`. The guard refuses a limited tool called with another value, which no settings rule can express. One item without a limit, anywhere in the wiki, frees the tool for every instance; within one instance the two together are refused.
- **`reader_deny`:** the reader's write tools, in the same forms, without limits. Each becomes a deny rule in Claude's settings (none for `@copilot`), and the guard refuses it in both clients (`docs/guard.md`, "Source denies").
- **Newer forms:** an unknown `<word>:` form or `@<word>` marker in `reader` is valid but never used ("needs a newer wiki plugin": INFO in `wiki-check`, a `Note:` at install), and the guard refuses the tools it names unless another item binds them. In `reader_deny` it makes the wiki broken, since a deny the guard can't read must not be dropped; any other invalid deny item is refused by validation only.
- **`copilot_names: <server>[,<server>...]`:** the servers whose plain `mcp:` items were bound or checked in Copilot (validation refuses a listed server no `mcp:` item of `reader` names). The guard takes those items' Copilot names as known, and once every instance is bound, each MCP operation with such an item or an `@copilot` one, the wiki is bound for Copilot and other servers' tools go to Copilot's prompt there (`docs/guard.md`); `wiki-check` names an instance that isn't, as INFO. It lists servers, not the whole instance, so a line kept by mistake can't vouch for a server added later. `/wiki:bind-reader` keeps it up to date; the instance file is protected, so a session can't forge it.
- **`reader_allow`** (unquoted): allow rules the binding needs beyond its operations, only a cache rule (`Edit(~/.cache/wiki-sources/**)` or `Edit(~/.cache/wiki-sources/*/*/<path>)`; an older core helper script item, `Bash(bash */scripts/<script>.sh *)`, stays valid but is never rendered, and `wiki-check` reports it as no longer needed: the call form needs no rule). Only these shapes, because a rule `check-settings` verifies looks legitimate. The guard ignores the list, and a `reader_allow` alone doesn't make an instance bound.
- **`recommended_tools`** (in the contract): `<rule> (<operation>)`, a cache rule that spares a prompt, never one that protects; `gmail`, `google-drive` and `proton-files` name the cache `Edit` rule for their download. It is drafted as a `reader_allow` item, copied as written: validation then refuses any other cache item but the broad one, since a rule narrowed by hand can cover a folder nothing writes to. Until an instance has it, in `reader_allow` or in the wiki's settings (`sources settings <type> --key <key>` prints it), `check-settings` and `wiki-check` report it, WARN when the instance binds the operation it serves, INFO otherwise, never a failure.
- **`## Reader`** (a section in the instance's body): the fixed arguments. Notes for one reader go under `### mcp:<server>` or `### mcp__<server>` and are shown only where that reader is usable.
- **Checks:** instance validation checks the binding against the contract. `{wiki} sources settings` and `check-settings` give its allow and deny rules, `reader_allow` included, met in the wiki's or your user settings, except the cloud names below, which count only from the wiki's own `.claude/settings.json`. `check-settings` notes a `reader_allow` rule met only in your user settings as enough locally but not for a cloud session or routine, lists under `stale` every helper-script allow, and flags misspelled settings keys, since one can make Claude Code ignore the whole file, denies included. `install-source-file` refuses a new item that names a GitHub server; one already installed stays valid, but the guard refuses its tools.

### Selection

An ingest (unattended too), audit, research run or clarify re-read first picks its reader (`plugins/wiki/skills/ingest/reader-selection.md`; `docs/adr.md`, 11 and 12):

1. It looks up the bound tools in the session's tool list and runs `{wiki} sources select <key> [<name>...]` with the names it found.
2. `select` picks per operation the first item in binding order the session has, applies required operations and cursor groups, and prints the selection and the probe call. Exit 4, no reader in this session, skips the source with nothing changed.
3. The run makes the probe call before any state, cursor or cache change. A probe error is a failed Check.

**When a tool is missing.** Selection, not Check, finds a bound tool missing from the session: `select` exits 4 for a required operation with no item there. The fix depends on the surface:

- **Locally** a tool is gone, so the ingest stops and starts `/wiki:bind-reader <key>`.
- **In a cloud session,** attach the connector to the session or routine (a tool `show` lists as `cloud: unknown` can't run there yet).
- **In Copilot,** configure or sign in to the `mcp:` server (`/mcp auth <server>`), with `/wiki:bind-reader` only when the instance has no Copilot items.

A recommended or optional operation with no item is unbound in that session, and Check says so and goes on. Check starts `/wiki:bind-reader` when there is no `reader` list (for `ms-teams` also when an operation a parameter the instance uses needs has no item). A new connector or reader is therefore a new instance file, not a new contract.

### Cloud names

A claude.ai connector's tools have other names in a Claude Code cloud session, which reads only the committed settings. `plugins/wiki/sources/connectors.md` lists the connectors whose cloud names are known: Gmail, Microsoft 365, Atlassian (`docs/adr.md`, 17).

**With cloud sessions on** for the wiki (`docs/adr.md`, 25):

- **The rules** of such a connector come under each of its cloud names too (`mcp__Gmail__…` for `mcp__claude_ai_Gmail__…`), so a wiki bound locally also runs in a cloud session. Microsoft 365 and Atlassian have two each, with an underscore and with a hyphen, each matched exactly.
- **A tool bound only with a limit** is denied under its cloud names.
- **Selection** uses the cloud names first and the bound one when the session lacks it, and exits 4 when neither is there (attach the connector).
- **`{wiki} sources show <key>`** prints each tool's cloud names.

**With cloud sessions off** (no `cloud` section in the committed `.claude/settings.wiki.json`, the default):

- **`sources settings`** prints local names only but the cloud-name denies of a tool bound only with a limit.
- **`check-settings`** asks for no other cloud-name lines and lists those of its bindings still present as no longer needed (INFO).
- **`show`** lists no cloud names but those denies.
- **In a cloud session no source runs:** `list` says so, `show` and `select` refuse, `due` skips every source, `raw` included.
- **A `reader_deny` rule's cloud-name deny** then holds in the guard only, which denies it under every cloud name.
- **A tool bound only with a limit** stays denied under each of its cloud names by a settings rule whatever the setting: `sources settings` prints it, `check-settings` and `wiki-check` require it, `install-source-file` lists it when it is missing. The guard's limits hold only under the bound name (`docs/adr.md`, 25).

**In a cloud session** an operation whose tool is denied there (`cloud: denied`) is unbound. A bound instance whose cloud-name rules the wiki's settings lack gets **Check needed: cloud rules missing from .claude/settings.json** from `show` (and `due` skips it). Its contract stops the source until the lines are added and committed, so an ingest never runs there with the reader's write tools undenied.

- **Accepted gap:** while a source file is broken, the guard refuses a reader's tools under their bound names only, so a bound read tool passes under its cloud name. Write tools stay denied: by the settings with cloud sessions on, and by the guard's own cloud-name denies while it can read `connectors.md`.

### Session surface

`{wiki} sources` reads `COPILOT_CLI` (non-empty: Copilot) and `CLAUDE_CODE_REMOTE=true` (Claude cloud), else Claude local. It judges each `reader` item for that surface by the item's form, never by the source type: available, configured but unverified, not usable, or "needs a newer wiki plugin". The guard reads neither variable (`docs/guard.md`).

- **In a cloud session** a shell rule is not usable, nor is a paired connector tool bound only with a limit. Every other MCP item is configured, unverified, a connector without a pair and a reader plugin's tools (`mcp__plugin_…`) too, so `due` doesn't skip them.
- **`@copilot` items** are for Copilot alone.
- **In Copilot** a literal MCP item is not usable and an `mcp:` item is configured, unverified (the guard knows its exact Copilot name, `docs/guard.md`), so an instance bound only by literals is "no reader in this session" there.
- **In Copilot on Windows,** which runs PowerShell, a `Bash(bash …)` item is not usable, and an instance bound only by such items is "no reader in this session".

An instance with no usable item, or a required operation with none (a cursor group is all or nothing), is **no reader in this session**: `list` says "no" with the reason, `show` refuses (exit 1) and `due` skips it.

- **An all-local cloud binding** says "no (its reader is a local command; not in a cloud session)".
- **A required operation** bound only by local commands, or only by a paired limited-only item, is out in the cloud too (a connector alternative for it keeps the instance available).
- **`show` prints item states** only for a binding with `mcp:` or newer-form items (a `plugin:` item is a newer form since W1), a contract with `probe:` or `cursor_groups:`, or in a Copilot session.

### Build steps

The steps that built this, as comments and tests name them: **J1** the item forms and the session surface, **J2** the guard's exact Copilot names (`docs/guard.md`), **J3** the merged bind, `sources select` and the probe, **O1** `copilot_names` and what it opens, **W1** the `plugin:` form and its two keys withdrawn ("OneNote reader", below): a reader plugin is bound through its MCP server.

## OneNote reader

The reader for the `onenote` type, its setup (sign-in, the config file for a work account) and its tests live in the `onenote` plugin of `draitchbar/aitchbar-ai-tools` (`plugins/onenote/docs/setup.md` there). Here: the contract (`plugins/wiki/sources/onenote/SOURCE.md`), whose Caveats list the tools the wiki uses and the rules for allowing them; sign-in is the user's, never an allow rule.

The wiki binds the plugin through the MCP server it ships, key `onenote`, as it binds a connector:

- **Bound tools:** `status`, `notebooks`, `sections`, `pages`, `page`, `section-export` and `files`.
- **The steps:** install the plugin, sign in in a terminal (the line `status` prints), then `/wiki:bind-reader onenote` in each client.
- **What it drafts:** a Claude literal (`mcp__plugin_onenote_onenote__<tool>`) and an `mcp:onenote/<tool> @copilot` item per operation, and the contract's nine shell denies.
- **Checks:** the guard checks the tools' text inputs (`reader_inputs`, `docs/guard.md`); the reader's `out_root` confines its writes.
- **No clone route:** a plugin with no MCP server can't be bound from its install; there is no clone route for OneNote and none is drafted.

An instance bound before the MCP server: [OneNote, rebind once](#onenote-rebind-once).

## Proton Drive reader

The reader for the `proton-files` type, its CLI's recorded syntax, the CLI's setup and the reader's tests live in the `proton` plugin of `draitchbar/aitchbar-ai-tools` (`plugins/proton/README.md`; its design, the decisions and the hardening backlog in `docs/proton-design.md` there), since 2026-11-07. Here: the contract (`plugins/wiki/sources/proton-files/SOURCE.md`) and the guard word `proton-drive`.

The plugin is installed in each client and bound through the MCP server it ships, key `proton`, in both clients:

- **Bound tools:** six (`status`, `changed`, `list`, `info`, `size`, `download`), each with a Claude literal (`mcp__plugin_proton_proton__<tool>`) and an `mcp:proton/<tool> @copilot` item.
- **No denies:** the server has no write or sign-in tool.
- **Checks:** the guard checks a bound tool's text inputs (`reader_inputs`: `path`, `to`, `base`, `since`; not the `root` array), and the reader's own cache check confines `download`'s `to` to the user's cache folder.
- **Not bound:** the skill's shell route (`proton:drive`). The source doesn't run in a cloud session either (the CLI and its sign-in are local).

An instance bound to the plugin's script: [Proton Drive, rebind once](#proton-drive-rebind-once).

## Upgrading an existing wiki

For a wiki set up before a change. A new wiki needs none of this.

| Your wiki has | Since | Do this |
|---|---|---|
| `google-drive`, `ms-teams` or `gmail`, not bound | 2026-11 | Bind it: [Drive](#google-drive-the-tool-neutral-contract), [Teams](#teams-the-tool-neutral-contract), [Gmail](#gmail-the-tool-neutral-contract) |
| `google-drive` with no state in the repo | 2026-12 | [One attended ingest](#google-drive-state-in-the-repo) |
| `onenote` with its state in the cache | 2026-12 | [Moving to repo state](#moving-to-repo-state) |
| `onenote` or `proton-files` bound to a script | 2026-11 | [OneNote](#onenote-rebind-once), [Proton Drive](#proton-drive-rebind-once) |
| `ms-teams` folders bound to Work IQ | 2026-12 | [Teams folders](#teams-folders-through-work-iq) |
| cloud sessions | 2026-11, 2026-12 | [Cloud names](#cloud-names-for-connector-rules), [the cloud setting](#cloud-sessions-opt-in-per-wiki) |

### Moving to repo state

The `onenote` instance keeps its state (which pages were seen, ingested or skipped) in the wiki's repo, in `raw/state/<key>.tsv`, instead of the local cache, so a local run and a cloud routine share it (`plugins/wiki/cloud/SETUP.md`, "Reader plugins"). Each instance moves once:

1. **Update the wiki plugin on every machine that ingests the wiki first** (`docs/setup.md`, "Per machine"). A machine on an older plugin keeps the cache snapshots and would propose pages again. The reader too: only a copy at or after aitchbar-ai-tools `fcdcf2d` writes the walk rows the move needs (a cloud environment needs `5dac5c5`); with an older one the ingest stops until the reader is updated.
2. `{wiki} save --update`, so the repo is current.
3. **You** run `/wiki:ingest <key>` in the wiki, locally and attended (a skill only you can start), on the machine whose cache holds the old snapshots (`<cache>/ingested/`): on another machine, pages skipped before would be proposed again. With no saved state it reads every section once (a one-time cost), compares each page with the old cache snapshots one last time, and commits `raw/state/<key>.tsv` with the ingest. Then `/wiki:save`.
4. Run `/wiki:ingest <key>` again: it should find nothing new.

After the move the old `<cache>/ingested/` snapshots may be deleted. The state file holds URIs, section paths and text hashes only: no titles, no text. Anyone with the repository can still test a guess of a page's whole text against a hash, so keep the repository private.

If the wiki's `.gitignore` hides `raw/`, the file can't be committed and the call refuses. `file-snapshot` says which line hides it and what to add: change `raw/` to `raw/*`, then add `!raw/state/` and `!raw/state/*.tsv` after it (git can't re-include a file below an ignored folder).

Two machines share the state once both are on the same commit; `{wiki} save --update` before an attended ingest. A merge conflict in the file keeps both sides' rows; two rows for one URI with different tokens both stay (the next ingest that reads that page's section checks it again).

### OneNote, rebind once

1. Run `/wiki:bind-reader onenote`, install the instance file it drafts and paste the settings lines it gives.
2. **Remove the old seven per-command rules (`Bash(… onenote.sh …)`) from `~/.claude/settings.json` by hand.** `check-settings` doesn't list them as stale.

Snapshots, cursor and citations carry over. An older instance with `reader_plugin` or `reader_script` keys stays valid: both keys are ignored, and a `plugin:<command>` item (never drafted) reads as "needs a newer wiki plugin".

### Proton Drive, rebind once

An instance bound to the plugin's script from a clone keeps working until rebound.

1. Install the plugin in each client the wiki uses, or update it there, at `f93580f` or later on each machine (`uv` on the machine, the CLI on the PATH the client starts with).
2. Run `/wiki:bind-reader <key>` once in each. The old items are dropped, and a leftover cache `Edit` item in `reader_allow` is harmless.
3. Remove the old rule for the script from your user settings by hand (`Bash(bash */plugins/proton/scripts/drive.sh *)` or the like); `check-settings` doesn't report it.

### Google Drive, the tool-neutral contract

Since 2026-11. `folders`, the state and the citations are unchanged. Until the instance is bound, Check stops and starts `/wiki:bind-reader <key>`.

1. Install the instance file it drafts (with `reader`, `reader_deny` and `## Reader`).
2. Before its tests, add a deny for the connector's `request_access` (new). Keep the other write-tool denies and `get_file_permissions`, which now come from `reader_deny`.
3. Remove the old allow for `list_recent_files`, which nothing uses (`check-settings` lists it under `stale` when it is in the wiki's settings).

### Google Drive, state in the repo

Since 2026-12, List new walks every folder and compares the walk by file ID with `raw/state/<key>.tsv`. So a file uploaded, moved or copied into a folder with an old modified time is found (it used to be missed).

1. **Update the plugin on every machine that ingests the wiki first:** an older one lists by date and saves no state.
2. **Run one attended ingest.** It builds the state, takes its candidates by date as before, and reports the older files neither a page nor the sync-log history names as "not seen by an earlier ingest". You pick.

- **Unattended,** the run ingests the files by date, only reports those older ones, and saves no state. So each unattended run reports them again until an attended run builds the state.
- **If the wiki's `.gitignore` hides `raw/`,** the save refuses until it is fixed ([Moving to repo state](#moving-to-repo-state)).

### Teams, the tool-neutral contract

Since 2026-11. `channels`, `chats`, `folders`, the state and the citations are unchanged. Until the instance is bound, Check stops and starts `/wiki:bind-reader <key>`.

1. Install the instance file it drafts (with `reader`, `reader_deny` and `## Reader`).
2. Before its tests, add denies for the connector's Outlook and people tools (new). Keep the five write-tool denies, which now come from `reader_deny`.
3. Keep the connector's read allows, which now come from the binding (`check-settings` lists any that are missing), and the `walk.tsv` Edit allow.
4. Remove the old allow for `snapshot.sh` (`check-settings` lists it under `stale`).
5. Remove the allows for the connector tools no longer bound: `get_me`, now denied, `teams_list_teams` and `sharepoint_folder_search`.

The folder snapshot is the core's `{wiki} file-snapshot`, used only when the reader's folder listing has no modified times. It needs no rule: a helper-script allow added when this move was made is a legacy shape, and `check-settings` reports it as no longer needed.

**Snapshot allow in `reader_allow`** (2026-11, no longer drafted): an `ms-teams` instance bound then holds a `reader_allow` item for the old helper script `file-snapshot.sh`. It stays valid. `wiki-check` reports it, and a matching settings rule, as INFO "no longer needed" (`check-settings` lists the rule under `stale`), and it can be dropped at the next `/wiki:bind-reader <key>`.

### Teams folders through Work IQ

Since 2026-12 (T3):

- **Still valid:** a recorded `folder <label>: /drives/<d>/items/<id>`.
- **No longer readable through Work IQ:** a recorded `/drives/<d>/root` (the whole library), or a listed folder given by path outside every listed channel's files folder.
- **What happens:** in Copilot the folders group is out (Claude unaffected) until the folder is a listed channel's files folder or below it, or given as an item id, and is re-bound in Copilot (or it is unlisted).

### Gmail, the tool-neutral contract

Since 2026-11. `labels`, `senders`, `recipients`, `exclude`, `last_checked` and the citations are unchanged; Gmail is now read-only (`docs/adr.md`, 10). Until the instance is bound, Check stops and starts `/wiki:bind-reader <key>`.

1. Install the instance file it drafts (with `reader`, `reader_deny` and `## Reader`).
2. Before its tests, remove the old allows for the connector's `create_label` and `label_thread` (`check-settings` fails "in both allow and deny" while one stays beside its deny).
3. Add denies for `create_label`, `label_thread`, `label_message`, `apply_sensitive_message_label`, `apply_sensitive_thread_label`, `list_drafts` and `get_draft`.
4. Keep the old denies and the read allows, which now come from the binding.
5. Add the allow for `download_gmail_attachment` if it is bound.

**No state moves:** `last_checked_<key>` stays. Searches don't use the `wiki-ingested/<wiki>` label. A thread read before the move counts as ingested up to the dates the pages' `sources:` cite, and is read again when its newest message is on the newest cited day or later. Nothing new is labeled, and you may delete the label in Gmail whenever you like.

### Cloud names for connector rules

Since 2026-11, a wiki with cloud sessions on (below) already bound to Gmail, Microsoft 365 or Atlassian fails `check-settings` and wiki-check until the cloud-name lines are in its `.claude/settings.json`. `check-settings` marks the missing lines `(cloud name)`; wiki-check reports `source permission rules missing` and its fix says where they go.

1. Run `{wiki} sources settings` in the wiki.
2. Paste the new lines into `.claude/settings.json`, also when the local rules are in `~/.claude/settings.json`: user settings don't count for cloud names.
3. Run `check-settings` until clean, and commit.

The bindings stay as they are; nothing is re-bound. Google Drive has no cloud name yet.

### Cloud sessions opt-in per wiki

Since 2026-12, a wiki works in a cloud session only with `{"cloud": {"enabled": true}}` in its committed `.claude/settings.wiki.json` (`docs/adr.md`, 25).

- **A wiki that runs in the cloud** (claude.ai/code, a routine) adds it once, as `plugins/wiki/cloud/SETUP.md`, step 3, "Turn cloud sessions on" says, keeping its `save` section and its cloud-name lines. Until then its cloud sessions are told to stop, run no source and don't save.
- **That step's check** (`{wiki} wiki-check` says `cloud sessions are on`) works once the local plugin is updated, after this change is merged; before it, `git show HEAD:.claude/settings.wiki.json` shows the committed section.
- **A wiki that stays local** does nothing: `check-settings` lists its cloud-name lines as no longer needed (never a failure). You may remove them from `.claude/settings.json`, but not the denies of a tool bound only with a limit, which stay needed.
