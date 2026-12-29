# wiki-tools

## What is an LLM wiki?

An LLM wiki is a knowledge base that an AI agent writes and keeps up to date for you. You don't ask the agent to search your documents afresh for every question. It reads your sources once, as new material arrives, and turns what it learns into a set of linked Markdown pages: one page per person, project or topic, each claim citing where it came from. The wiki grows with each source it reads, and you can read, search and correct it like any other notes.

The main inspiration is Andrej Karpathy's [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) gist, which describes the pattern. wiki-tools is one implementation of it.

## What wiki-tools is

An agent plugin for LLM-managed wikis. Your coding agent, **Claude Code** or **GitHub Copilot CLI**, builds and maintains a wiki of Markdown pages from your own sources, with every claim cited.

- **Agents:** Claude Code and GitHub Copilot CLI, the same plugin and the same wiki in both
- **Platforms:** Linux, and Windows
- **Sources:** Gmail, Google Drive, Microsoft Teams, Jira, Proton Drive, OneNote, GitHub pull requests, local folders and git codebases, all read-only

## What you get

The plugin, `wiki`, gives each wiki:

| Part | What it does |
|---|---|
| **Skills** | Set up a wiki, add sources, ingest, research, check and commit ([below](#use-it)) |
| **Source types** | Read-only access to each kind of source |
| **Guard hooks** | Keep the sources read-only and block `git push` |
| **Shared schema** | The wiki's conventions and layout, loaded into every session |

## Quick start

Follow your agent's section: [Claude Code](#claude-code) or [Copilot CLI](#copilot-cli). Then [use it](#use-it): add sources, ingest, commit.

The plugin is active only in wikis that turn it on.

## Claude Code

### 1. Install (once per machine)

Prerequisites ([downloads](docs/setup.md#prerequisites)):

- Claude Code, git, Python 3.11 or later.
- **Windows, also:** Git for Windows (the hooks run in Git Bash); Python from python.org with its `py` launcher.

Add the marketplace:

```bash
claude plugin marketplace add draitchbar/wiki-tools
```

Install no plugin yet. Never install it at user scope.

### 2. Create a wiki

```bash
mkdir -p <wiki-folder> &&
cd <wiki-folder> &&
claude plugin install wiki@wiki-tools --scope project &&
claude
```

The install enables the plugin for this folder only, in `.claude/settings.json`. Then, in the session, type `/wiki:init <what the wiki is for>`.

### 3. Update

`git pull` doesn't reach the copy of the plugin Claude Code runs. Update it there:

```bash
claude plugin marketplace update wiki-tools
cd <wiki-folder>
claude plugin update wiki@wiki-tools --scope project
```

Then restart `claude` in the wiki, or run `/reload-plugins`. Automatic updates are off for this marketplace; turn them on in `/plugin`, tab Marketplaces.

## Copilot CLI

### 1. Install (once per machine)

Prerequisites ([downloads](docs/setup.md#prerequisites)):

- Copilot CLI, git, Python 3.11 or later.
- **Windows, also:** PowerShell 7.x (Windows PowerShell 5.1 is not supported). Copilot CLI runs its shell and the plugin's hooks in PowerShell on Windows. Python from python.org or the Python install manager (either provides `py`).
- **Linux:** no PowerShell needed; the hooks run in bash.

Add the marketplace, install the plugin, then disable it for your user:

```bash
copilot plugin marketplace add draitchbar/wiki-tools
copilot plugin install wiki@wiki-tools
copilot plugin disable wiki@wiki-tools
```

`copilot plugin list` should show `wiki@wiki-tools [disabled]`. Never enable it for your user: its guards and skills would then run in every Copilot session.

### 2. Create a wiki

```bash
mkdir -p <wiki-folder> &&
cd <wiki-folder> &&
git init &&
mkdir .claude &&
curl -o .claude/settings.json https://raw.githubusercontent.com/draitchbar/wiki-tools/main/plugins/wiki/templates/project-settings.json &&
copilot
```

**This settings file enables the plugin for this wiki.** Its `enabledPlugins` entry turns on `wiki@wiki-tools` in this folder only, though it stays disabled for your user. Don't run `copilot plugin enable`: that enables it everywhere.

When Copilot asks, trust the folder with "remember": in an untrusted folder it loads no plugin, so no guard. Check that the session context starts with `Wiki guard: active`. Then type `/wiki:init <what the wiki is for>`.

### 3. Update

`git pull` doesn't reach the copy of the plugin Copilot runs. Update it there:

```bash
copilot plugin marketplace update wiki-tools
copilot plugin update wiki@wiki-tools
```

Then restart `copilot` in the wiki. On a machine with both agents, Copilot may run Claude Code's copy; then the Claude Code update updates both. The session context's first line, `Wiki guard: active (<commit>)`, and the plugin root below it tell which copy runs.

## After `/wiki:init`

`/wiki:init` agrees the wiki's purpose, page types and sources with you and creates the layout. A folder with existing notes is adopted rather than started fresh. It ends with a few steps only you can do: saving `.claude/settings.json` and the source files, committing them, and restarting the agent.

What each source needs: [Setting up each source](docs/sources.md#setting-up-each-source). OCR: [`docs/setup.md`](docs/setup.md), "Per machine". Full walkthrough: "Setting up a wiki" (Claude Code) and "Copilot only" there.

## Sources

A **source** is where the wiki's facts come from: a mailbox, a drive, a project tracker, a folder of files. The agent reads a source and writes what it learns into the wiki's pages, each claim citing the message, file or issue it came from. It never writes back to a source: every source is read-only.

The plugin comes with these source types:

| Source type | What the wiki reads |
|---|---|
| `raw` (always there) | Files you put in the wiki's own `raw/` folder: PDFs, notes, exports |
| `local-folder` | A folder elsewhere on your machine |
| `gmail` | Mail, filtered by labels or senders |
| `google-drive` | Files in Drive folders |
| `ms-teams` | Teams channels, chats and their files |
| `jira` | Jira issues |
| `github-prs` | Merged GitHub pull requests with their reviews |
| `onenote` | OneNote notebooks |
| `proton-files` | Files in Proton Drive |
| `codebase` | A git repository, researched per question (`/wiki:research`) instead of ingested |

A wiki can have several sources of one type, each with its own key, e.g. `work-mail` and `home-mail`, both `gmail`. You add one with `/wiki:add-source <type> <key>`, then bring its new material in with `/wiki:ingest <key>`. For a type read through an online service, the agent also needs a **reader**: the connector or MCP server that reaches the service. `/wiki:bind-reader <key>` sets it up; what each type needs: [Setting up each source](docs/sources.md#setting-up-each-source). A wiki can also define a source type of its own ([`docs/sources.md`](docs/sources.md)).

## Use it

Start `claude` or `copilot` in the wiki's folder. Same commands:

| Command | What it does |
|---|---|
| `/wiki:sync-status` | How stale each source is, and what to ingest next (also shown at session start, with a line when your clone is behind GitHub) |
| `/wiki:add-source <type> [key]` | Add a source; you install the files it drafts with `wiki.py install-source-file`, in a separate terminal |
| `/wiki:bind-reader <key>` | Bind a source to the reader (MCP server or connector) this agent uses |
| `/wiki:ingest <source>` | Bring new material from a source into the pages; `all` does every due source in turn |
| `/wiki:research <source> "<question>"` | Research a codebase (or another research source) with parallel agents |
| `/wiki:clarify` | Answer or dismiss the open questions in `open-questions.md` |
| `/wiki:lint` | Check the wiki's health |
| `/wiki:audit <page>` | Fact-check a page against its sources |
| `/wiki:commit-themes` | Commit the changes as one commit per theme |
| `/wiki:save` | Push the wiki's commits to its remote, once you have [turned saving on](docs/setup.md#saving) |

Good to know:

- **Pushing:** the agent can't run `git push`. Push the wiki yourself, or turn on saving and use `/wiki:save`, which pushes through a script pinned to the wiki's own remote.
- **Unattended runs** (`--unattended`, a schedule, a cloud session) are Claude Code only, e.g. `claude -p "/wiki:ingest all --unattended"`. Use Copilot CLI interactively, with its default prompts or in `assisted` mode.
- **One wiki, both agents:** register the marketplace in each. A source is bound once per agent only when the agents use different readers.

## Documentation

**Using a wiki**

| Read | For |
|---|---|
| [`docs/setup.md`](docs/setup.md) | Prerequisites in full (with OCR), setting up a wiki in detail, Copilot specifics, settings (saving, cloud sessions) |
| [`docs/google-setup.md`](docs/google-setup.md) | Gmail, Drive, Calendar and Tasks, step by step, for both agents |
| [`docs/skills.md`](docs/skills.md) | Every skill in detail |
| [`docs/sources.md`](docs/sources.md) | Adding a source and setting up each kind |
| [`docs/guard.md`](docs/guard.md) | What keeps a wiki safe, what gets refused and what to do then |
| [`docs/wiki-context.md`](docs/wiki-context.md) | A team wiki for coding agents |

**Changing wiki-tools**

| Read | For |
|---|---|
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Who can contribute, and the ground rules |
| [`docs/dev/architecture.md`](docs/dev/architecture.md) | How it is built; the other developer pages |
| [`docs/dev/development.md`](docs/dev/development.md) | Setting up, testing and sending a change |
| [`docs/adr.md`](docs/adr.md), [`docs/roadmap.md`](docs/roadmap.md) | The design decisions; plans and parked work |

License: MIT ([`LICENSE`](LICENSE)).
