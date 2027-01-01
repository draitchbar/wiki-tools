# Security model and guard

A wiki session lets Claude read your sources, write wiki pages and commit them. This page says what keeps that session from changing the sources, the guard itself or the remote, what gets refused, and what to do when a harmless call is.

**Contents**
- [The model](#the-model)
- [What you notice in a session](#what-you-notice-in-a-session)
- [What the guard blocks](#what-the-guard-blocks)
- [Known false positives](#known-false-positives)
- [What it doesn't stop](#what-it-doesnt-stop)

## The model

There is no OS sandbox: Claude runs with your file system and network access. What protects a wiki is four layers, each matching what a tool call says:

1. **Permission rules**, in the wiki's `.claude/settings.json` (from `templates/project-settings.json`, plus the deny rules `wiki.py sources settings` writes for each source's MCP write tools). Copilot CLI reads none of them; the guard enforces their shell and MCP deny rules in both clients.
2. **The guard**, a PreToolUse hook (`guard.py`) that sees every tool call and refuses, asks or lets it pass.
3. **Claude Code's permission prompt**, for what the guard leaves to you, and for the guard's "ask" reply.
4. **The remote's ruleset**, which refuses force pushes and branch deletion (`docs/setup.md`, "Optional: the wiki on GitHub").

```mermaid
flowchart TD
    %% part: guard
    call["Claude's tool call"] --> gates
    subgraph gates["Must pass both"]
        guard["Guard hook (guard.py)<br/>refuse · ask · pass"]
        rules["Permission rules and prompt<br/>deny · ask · allow"]
    end
    gates --> local["Runs on your machine:<br/>reads, wiki pages, local commits"]
    local -->|"only through wiki.py save (/wiki:save)"| remote["Wiki remote<br/>ruleset: no force push, no deletion"]
    you["You, in a terminal"] -.->|"not checked"| local
```

**What is protected:**
- the sources stay read-only;
- the guard machinery (the plugin, the wiki's settings and source files) can't be changed by the session it guards;
- nothing reaches the remote except through `/wiki:save`;
- files that run code later (git hooks and config, MCP servers, the wiki's skills and agents) stay as you made them;
- no nested Claude or Copilot session runs without the guard;
- git's own settings (`-c`, `git config`) can't be used to run a program in a later git call (`core.hooksPath`, a `!` alias): under Copilot's `--allow-all` no prompt would stop it.

**Against what:** Claude's accidental or straightforward misuse. The guard matches command text, so it is a guardrail, not a security boundary: a deliberately obfuscated command can get through.

**Not covered:** anything you run by hand, sessions outside a wiki, and reads in general (only `agent_only` sources are kept from the main session). If a change to a source slips through, recover it there, e.g. with Proton's Trash and version history.

## What you notice in a session

- **A refusal** starts with `wiki guard:` and says why. Claude sees it too, and usually finds the allowed way itself.
- **A question** comes up when a save would push something outside the content folders. Read the diff before you answer.
- **The plugin's own scripts** run without a prompt, but only in one exact form, which the skills use.
- **At the start** the session's context says `Wiki guard: active`. Without that line the plugin didn't load and nothing is guarded: stop, and check the setup.

**Everything is refused?** When the guard can't do its work, it blocks rather than lets through:

| Cause | Fix |
|---|---|
| No Python 3.11 or later as `py -3` (Windows) or `python3` | Install it: [Prerequisites](setup.md#prerequisites) |
| A file in `.claude/sources/` that can't be used | The message names it. Fix it in an editor or with `wiki.py install-source-file` |
| `.claude/settings.json` or `settings.local.json` that isn't valid JSON | Fix it in an editor. In Claude Code this is urgent: it ignores a broken `settings.json`, the guard's hook included |
| In Copilot CLI: a source not yet bound there | `/wiki:bind-reader <key>` in Copilot. Until then other MCP servers' tools are refused |

`{wiki} wiki-check`, or `/wiki:init` in an existing wiki, finds most of these.

## What the guard blocks

The exact matching is in [dev/guard-internals.md](dev/guard-internals.md#what-each-check-matches).

| Kept safe | Refused | Allowed instead |
|---|---|---|
| **The sources** | | |
| Online sources | the write tools of a source's reader, in both clients | its read tools |
| Folders outside the wiki | a shell command naming the folder, or a write into it | the way its `SOURCE.md` says: a script, or Read, Grep and Glob |
| A codebase | the main session reading it directly | `/wiki:research`, which sends subagents |
| What a source's session tool may reach | a tool its contract limits, called with other values than the source's own (another repository, say, or write access) | the call with the source's values |
| Command-line tools that can write to a source, such as `proton-drive` | a command or script text naming one | the source's reader |
| **The guard itself** | | |
| The plugin, its clone and other installed plugins | a write, or a shell command naming the folder | Read, Grep and Glob; you edit |
| The wiki's `.claude/settings*` and `.claude/sources/` | the same | Claude drafts, you install |
| **The remote** | | |
| Pushing | `git push`, every GitHub MCP tool, and `gh api`, `pr`, `repo`, `release`, `workflow`, `secret`, `variable` and `gist` | `/wiki:save` when saving is on; otherwise you push |
| **Files that run code later** | | |
| Git's hooks and config, `.mcp.json`, the wiki's skills and agents, Copilot's hook, skill and settings files | a write, or a shell command naming one | you edit and commit them |
| Git's settings | `git -c`, `git config` other than a plain read | you run it in a terminal |
| **No unguarded session** | | |
| Nested sessions | `claude` or `copilot` as a command | you start it in a terminal |
| **Your own rules** | | |
| `permissions.deny` in the wiki's settings | shell commands and MCP tools they match, in Copilot too | rephrase, or change the rule yourself |

In Copilot CLI, a deny rule for `Read`, `Edit`, `WebFetch` or a bare tool name doesn't hold; only Claude Code reads those. `{wiki} wiki-check` lists them.

**Speed:** the guard starts for every tool call. That takes about 28 ms on Linux and 100 to 250 ms on Windows.

## Known false positives

| Blocked | Why | Do this instead |
|---|---|---|
| A commit message containing "push", a guard word or `save.sh`, or a line starting `gh pr …`, `claude …` or `copilot …`; or naming `git -c …` or a `git config` write after `;`, `(` or the like, e.g. `git commit -m "Document (git config core.hooksPath .githooks)"` | the guard matches the whole command's text, and finds a command word after `(` | rephrase the message |
| In a wiki with a source that denies `gh api`, `gh auth` or `proton-drive` (the `codebase`, `github-prs` and `proton-files` types do): any commit message, `echo` or other command whose text names it, e.g. `git commit -m "read it through gh api"` | the source denies match text at a word boundary, whatever the command; the refusal says to write the pattern without it (`gh.api`). The arguments of a plain script call or a valid `wiki.py` call are data and pass | rephrase |
| A command a deny of the wiki's settings matches anywhere in its text: `Bash(rm *)` refuses `git rm`, `Bash(curl *)` refuses `grep curl` and a commit message naming curl, and `Bash(*)` refuses every shell call, the `wiki.py` call form and the read-only diagnostics included | the guard matches a settings deny as a source deny's pattern, not anchored on the whole command as Claude does | rephrase; or narrow the rule (you edit the settings) |
| Any other command with a token ending `/scripts/wiki.py` (a commit message, `cat`) | a lookalike is told from the real call by that token | Read, or leave the path out |
| A `.sh` script call with an unquoted `{ }`, or a parenthesis escaped with a backslash, also inside double quotes after an escaped `"` (`fetch.sh key list a\(b\)`, `"foo\"(bar)"`) | PowerShell would run what is in them (Copilot's shell tool may carry PowerShell text), and it reads `\` as no escape | put the argument in single quotes |
| `git -c core.quotepath=off log` | every `git -c` is refused, a harmless one too (`-c core.pager=…` runs a program) | run it without `-c` |
| `git config --bool --get k`, `--default`, `--type <t>`, `--get-color`, `--no-includes` (reads the guard doesn't list), `git -C $dir log`, `git "$x" …`, `git config` with a variable or a glob | only a read with plain words passes; a variable, glob or substitution among git's options or subcommand can't be checked | a plain read; write the folder out |
| `git -C <dir> stash push` | `git -C stash push` is a real push | `git stash`, or `cd` first |
| `git add .claude/settings.json` (or `.claude/sources`, the wiki's `.claude/skills`, `.claude/agents`, `.mcp.json`) | a protected path in the command | commit those files yourself |
| `cat .claude/settings.json`, `cat .git/config`, `ls .claude/skills`, `cat ~/.copilot/config.json`, `ls .github/hooks` | the same; there is no exception for commands that only read | Read, Grep or Glob |
| `git log -- plugins/wiki/scripts/wikiplugin/lint/lint.py`, `git -C /opt/wiki-tools rev-parse HEAD`, or `git show` or `git diff` naming a protected path | the guard can't tell a harmless `git log` from `git log --output=…`, `git -c core.pager=…` or `git diff --ext-diff` | Read, Grep or Glob; for the plugin's history, a terminal or a session in the wiki-tools clone |
| `git commit -m "…" && {wiki} sources due` | a script call must be plain, one per Bash call | run the script as a Bash call of its own |
| A wiki's or an enclosing repo's own `scripts/<name>.sh` named like a former core script (`lint`, `sources`, `ocr`, `wiki-check`, `sync-status`, `decode-download`, `file-snapshot`, `save`), e.g. `bash scripts/lint.sh`, from any shell tool | the guard refuses every `…/scripts/<name>.sh` with such a name, wherever it is, and names the call form | rename the script, or run it from a terminal |
| A script of your own at `…/sources/<type>/<name>.sh`, `<type>` named like a standard type (`sources/codebase/build.sh`), from any shell tool | the guard refuses every such path, wherever it is, and names the call form | run it from a terminal, or from its own folder (`cd` first, as a call of its own) |
| `grep -E "(gh api\|gh pr)"` | `gh` after `(` looks like a command | search for the words separately |
| `ls ~/Scans-old`, for root `~/Scans` | the path starts with a root | Read, Grep or Glob |
| A shell call that runs a reader plugin's script, installed with `claude plugin install` | it runs from `~/.claude/plugins/cache/…`, and `.claude/plugins` is protected; likewise from the plugins folder `CLAUDE_CONFIG_DIR` or `CLAUDE_CODE_PLUGIN_CACHE_DIR` moves, when `wiki` is installed there | the plugin's MCP tools, once bound (`/wiki:bind-reader`) |
| In Copilot, a tool of a server whose key starts with a known server's key and a dash (`google-x-get_thread`, server `google-x`, when `google` is bound) | a known server matches as a prefix of the dashed name, since a dashed name can't be split into server and tool (fails closed) | bind the other server too (`/wiki:bind-reader`) |
| In Copilot, another MCP server's tool in a wiki with a source not bound for Copilot | until every source is bound for Copilot, every unopened dashed name is refused, as before O1 (`wiki-check` names the source) | `/wiki:bind-reader <key>` in Copilot, for that source |
| A bound MCP reader tool called with a search or query text that names a protected path or a source root, e.g. a Jira `jql` naming a filesystem instance's root | `reader_inputs` reads every top-level string input of every bound reader tool, not only a path field (the stated false positive of the tightening) | write the text without the path |

## What it doesn't stop

The guard matches the text of a call, so some things get past it, beyond what [the model](#the-model) leaves out:

- **A command built from pieces** when it runs, such as a variable that holds `git`, or an unusual spelling of a path.
- **Tools the guard doesn't know.** A client's new built-in tool, or in Copilot an MCP server no source uses, falls under the client's own prompts. With `--allow-all`, autopilot or bypassed permissions, nothing asks.
- **A guard that hangs, in Copilot CLI.** It lets a call through when the hook times out after 30 seconds; Claude Code blocks it.

The full list: [dev/guard-internals.md](dev/guard-internals.md#known-gaps). Why it is built this way: [decision 3](adr.md).
