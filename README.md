# wiki-tools

An agent plugin for LLM-managed wikis. Your coding agent, **Claude Code** or **GitHub Copilot CLI**, builds and maintains a wiki of Markdown pages from your own sources, with every claim cited.

- **Agents:** Claude Code and GitHub Copilot CLI, the same plugin and the same wiki in both
- **Platforms:** Linux, and Windows
- **Sources:** Gmail, Google Drive, Microsoft Teams, Jira, Proton Drive, OneNote, local folders and git codebases, all read-only

## What you get

The plugin, `wiki`, gives each wiki:

| Part | What it does |
|---|---|
| **Skills** | Set up, add sources, ingest, research, check and commit (`/wiki:init`, `/wiki:ingest`, … [below](#use-it)) |
| **Source types** | Read-only access to each kind of source |
| **Guard hooks** | Keep the sources read-only and block `git push` |
| **Shared schema** | The wiki's conventions and layout, loaded into every session |

## Quick start

1. [Install](#1-install-once-per-machine) the prerequisites and the marketplace, once per machine.
2. [Create a wiki](#2-create-a-wiki) and run `/wiki:init`.
3. [Use it](#use-it): add sources, ingest, commit.

## 1. Install (once per machine)

### Prerequisites

| | Claude Code | Copilot CLI |
|---|---|---|
| **Both platforms** | Claude Code, git, Python 3.11 or later | Copilot CLI, git, Python 3.11 or later |
| **Windows, also** | Git for Windows (the hooks run in Git Bash); Python from python.org with its `py` launcher, and the `python3` App execution alias turned off in Settings | PowerShell 7.x (5.1 is not supported); Python from python.org or the Python install manager (either provides `py`) |

OCR and what each source needs: [`docs/setup.md`](docs/setup.md), "Per machine".

### Add the marketplace

<table>
<tr><th>Claude Code</th><th>Copilot CLI</th></tr>
<tr><td>

```bash
claude plugin marketplace add draitchbar/wiki-tools
```

</td><td>

```bash
copilot plugin marketplace add draitchbar/wiki-tools
copilot plugin install wiki@wiki-tools
copilot plugin disable wiki@wiki-tools
```

</td></tr>
</table>

The plugin is never active outside a wiki. Each wiki turns it on for itself in the next step.

- **Claude Code:** install no plugin yet. Never install it at user scope.
- **Copilot CLI:** install it, then disable it for your user. `copilot plugin list` should show `wiki@wiki-tools [disabled]`. Never enable it for your user.

## 2. Create a wiki

<table>
<tr><th>Claude Code</th><th>Copilot CLI</th></tr>
<tr><td>

```bash
mkdir ~/wikis/<name>
cd ~/wikis/<name>
claude plugin install wiki@wiki-tools --scope project
claude
```

</td><td>

```bash
mkdir ~/wikis/<name>
cd ~/wikis/<name>
git init
mkdir .claude
curl -o .claude/settings.json https://raw.githubusercontent.com/draitchbar/wiki-tools/main/plugins/wiki/templates/project-settings.json
copilot
```

**This settings file enables the plugin for this wiki.** Its `enabledPlugins` entry turns on `wiki@wiki-tools` in this folder only, though it stays disabled for your user. Don't run `copilot plugin enable`: that enables it everywhere.

When Copilot asks, trust the folder with "remember": in an untrusted folder it loads no plugin, so no guard. Check that the session context starts with `Wiki guard: active`.

</td></tr>
</table>

Then, in the session, type:

```text
/wiki:init <what the wiki is for>
```

`/wiki:init` agrees the wiki's purpose, page types and sources with you and creates the layout. A folder with existing notes is adopted rather than started fresh. It ends with a few steps only you can do: saving `.claude/settings.json` and the source files, committing them, and restarting the agent.

Full walkthrough, both agents: [`docs/setup.md`](docs/setup.md), "Setting up a wiki" and "Copilot only".

## Use it

Start `claude` or `copilot` in the wiki's folder. The commands are the same in both:

| Command | What it does |
|---|---|
| `/wiki:sync-status` | How stale each source is, and what to ingest next (also shown at session start) |
| `/wiki:add-source <type> [key]` | Add a source; you install the files it drafts with `wiki.py install-source-file`, in a separate terminal |
| `/wiki:bind-reader <key>` | Bind a source to the reader (MCP server or connector) this agent uses |
| `/wiki:ingest <source>` | Bring new material from a source into the pages; `all` does every due source in turn |
| `/wiki:research <source> "<question>"` | Research a codebase (or another research source) with parallel agents |
| `/wiki:clarify` | Answer or dismiss the questions an unattended ingest left in `open-questions.md` |
| `/wiki:lint` | Check the wiki's health |
| `/wiki:audit <page>` | Fact-check a page against its sources |
| `/wiki:commit-themes` | Commit the changes as one commit per theme |
| `/wiki:save` | Push the wiki's commits to its remote, once you have [turned saving on](docs/setup.md#optional-saving-from-claude) |

Good to know:

- **Pushing:** the agent can't run `git push`. Push the wiki yourself, or turn on saving and use `/wiki:save`, which pushes through a script pinned to the wiki's own remote.
- **Unattended runs** (`--unattended`, a schedule, a cloud session) are Claude Code only, e.g. `claude -p "/wiki:ingest all --unattended"`. Use Copilot CLI interactively, with its default prompts or in `assisted` mode.
- **One wiki, both agents:** register the marketplace in each. A source is bound once per agent only when the agents use different readers.

## Update

`git pull` doesn't reach the copy of the plugin an agent runs. Update it there:

<table>
<tr><th>Claude Code</th><th>Copilot CLI</th></tr>
<tr><td>

```bash
claude plugin marketplace update wiki-tools
cd ~/wikis/<name>
claude plugin update wiki@wiki-tools --scope project
```

</td><td>

```bash
copilot plugin marketplace update wiki-tools
copilot plugin update wiki@wiki-tools
```

</td></tr>
</table>

Then restart the agent in the wiki (in Claude Code, `/reload-plugins` also works).

- **Which copy runs:** the session context's first line, `Wiki guard: active (<commit>)`, names it. On a machine with both agents, Copilot may run Claude Code's copy; then the Claude Code update updates both.
- **Automatic updates** are off for this marketplace; turn them on in `/plugin`, tab Marketplaces.

## Documentation

| Read | For |
|---|---|
| [`docs/setup.md`](docs/setup.md) | Prerequisites in full (OCR, each source's needs), setting up a wiki in detail, Copilot specifics, cloud sessions, known issues |
| [`docs/google-setup.md`](docs/google-setup.md) | Gmail, Drive, Calendar and Tasks, step by step, for both agents |
| [`docs/skills.md`](docs/skills.md) | Every skill in detail |
| [`docs/sources.md`](docs/sources.md) | Source types and instances, adding a source or a source type |
| [`docs/guard.md`](docs/guard.md) | The security model, what the guard blocks, known false positives |
| [`docs/development.md`](docs/development.md) | Changing wiki-tools: tests, lint, pull requests |
| [`docs/layout.md`](docs/layout.md) | What lives where in this repository |
| [`docs/adr.md`](docs/adr.md), [`docs/roadmap.md`](docs/roadmap.md) | Design decisions; plans and parked work |
| [`CONTRIBUTING.md`](CONTRIBUTING.md), [`LICENSE`](LICENSE) | Contributing (by invitation); MIT license |
