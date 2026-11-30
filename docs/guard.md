# Security model and guard

A wiki session lets Claude read your sources, write wiki pages and commit them. This page says what keeps that session from changing the sources, the guard machinery or the remote, what the guard blocks, and its known false positives and gaps. The reasons behind the design are in `docs/adr.md`, 3.

## The model

There is no OS sandbox: Claude runs with your file system and network access. What protects a wiki is four layers, each matching what a tool call says:

1. **Permission rules**, in the wiki's `.claude/settings.json` (from `templates/project-settings.json`, plus the deny rules `sources.sh settings` writes for each source's MCP write tools).
2. **The guard**, a PreToolUse hook (`guard.py`) that sees every tool call and refuses, asks or lets it pass.
3. **Claude Code's permission prompt**, for what the guard leaves to you, and for the guard's "ask" reply.
4. **The remote's ruleset**, which refuses force pushes and branch deletion (`docs/setup.md`, "Optional: the wiki on GitHub").

```mermaid
flowchart TD
    call["Claude's tool call"] --> gates
    subgraph gates["Must pass both"]
        guard["Guard hook (guard.py)<br/>refuse · ask · pass"]
        rules["Permission rules and prompt<br/>deny · ask · allow"]
    end
    gates --> local["Runs on your machine:<br/>reads, wiki pages, local commits"]
    local -->|"only through save.sh (/wiki:save)"| remote["Wiki remote<br/>ruleset: no force push, no deletion"]
    you["You, in a terminal"] -.->|"not checked"| local
```

**What is protected:**
- the sources stay read-only;
- the guard machinery (the plugin, the wiki's settings and source files) can't be changed by the session it guards;
- nothing reaches the remote except through `/wiki:save`;
- files that run code later (git hooks and config, MCP servers, the wiki's skills and agents) stay as you made them;
- no nested Claude session runs without the guard.

**Against what:** Claude's accidental or straightforward misuse. The guard matches command text, so it is a guardrail, not a security boundary: a deliberately obfuscated command can get through.

**Not covered:** anything you run by hand, sessions outside a wiki, and reads in general (only `agent_only` sources are kept from the main session). If a change to a source slips through, recover it there, e.g. with Proton's Trash and version history.

## How the guard works

- **Every tool call goes through it** (hook matcher `*`). `hookjson.py` sorts each tool into shell (Bash, PowerShell, Monitor), write (Write, Edit, MultiEdit, NotebookEdit), read (Read, Grep, Glob), harmless (its `HARMLESS` list, passed unread) and MCP (`mcp__*`, passed unless the table below says otherwise). **Any other tool is refused**, LSP included, until it is added to that list. Copilot CLI's tools use the same classes: its `Agent`, `Bash`, `Read`, `Write`, `Edit`, `Grep` and `Glob` are Claude's; `skill`, `tool_search_tool` and `stop_bash` are harmless, each added once a recorded payload showed it (`tests/fixtures/clients/`); its other tools (`write_bash`, `list_bash`, `read_agent`, `web_fetch`, `sql`, …) and its MCP names (`<server>-<tool>`) are refused.
- **One parser for both clients' spellings:** a path is `file_path` or `path`, a Write's content `content` or `file_text`, an Edit's new text `new_string` or `new_str` (MultiEdit's edits too); Grep and Glob take Claude's `path` or Copilot's `paths`, a string or a list, every entry checked (a read checks every path it names). A field given in both spellings, or a `paths` that isn't a string or a list of strings, is refused as input it can't parse.
- **Copilot's patch** (an `Edit` whose input is the patch text, `*** Begin Patch` … `*** End Patch`): every target, `*** Add File`, `*** Update File`, `*** Delete File` and `*** Move to`, is a write path, each checked as a Write to it would be, so one protected target refuses the whole patch; the added `+` lines are the content written, checked as one Write's content (so guard words count unless every target is Markdown). Context and removed lines aren't. A target is taken exactly as written after the header's `: `. A patch the guard can't parse is refused: a missing marker, a header it doesn't know, an empty target or one starting or ending with whitespace or a control character, text outside the markers, no file section, or a line break other than `\n` and `\r\n` (a lone `\r`, U+2028, U+2029, U+0085, vertical tab, form feed).
- **Checks run in order; the first refusal wins.** `git push` is checked first, so no exception can let one through.
- **Its reply is exit 0 with JSON on stdout** (`hookjson.py`): allow is exit 0 with no output; a refusal is the PreToolUse `deny` reply, the reason (`wiki guard: …`) in `permissionDecisionReason`, nothing on stderr; a question is the `ask` reply. Any other exit is a failure, which `py-launch.sh` turns into exit 2, a block, with its message on stderr: no Python 3.11 or later, or a crash of the guard.
- **It fails closed:** input it can't parse, a shell call without a command, or a write call without a path is refused (the `deny` reply); a crash of the guard itself blocks the call (exit 2). While any source contract or instance can't be used (no frontmatter, an unknown type, a local type shadowing a standard one, a filesystem instance without roots, a reader binding that doesn't parse, a name that isn't kebab-case, a folder that can't be listed), every shell and write call is refused except plain `git status`/`log`/`diff`/`show` (no `--output`) and `sources.sh list`/`show`/`contract`, and so is every MCP tool a reader list names. Read still works. The message names the file; you fix it with `install-source-file.sh` or an editor.
- **Script calls are the way through.** A plain `bash <plugin>/scripts/<script>.sh <args>` (a core script) or a call of a wrapper a contract lists under `scripts` passes the path, word and root checks: one call per Bash call, no `; & | < > $`, backtick or `..`. The message for a chained call says so.
- **Shells:** the wiki's scripts run only through the Bash tool (Git Bash on Windows). PowerShell gets the same checks without the script exceptions. Monitor's command is checked as a Bash command; a Monitor WebSocket watch (no command) passes.
- **Left to the permission prompt:** `git config` and `git -c` (a key such as `core.hooksPath` or a `!` alias can run commands), and a Monitor WebSocket watch.

## What the guard blocks

"Shell" means the command's text: a path is matched in every spelling (`~/…`, `$HOME/…`, `$env:USERPROFILE/…`, `C:/…`, `C:\…`, `/c/…`). "Write" resolves the path, `..` included, before checking it, and checks it again with each name's trailing dots and spaces dropped (as Windows opens `mcp.json.`: `mcp.json`) and as its realpath (`os.path.realpath`: symlinks, junctions and Windows 8.3 short names resolved), with a Windows device spelling (`\\?\C:\…`, `\\?\UNC\…`) or a local administrative share (`\\localhost\c$\…`) taken as the plain path first, for every path the call names (every target of Copilot's patch). "Read" is Read, Grep and Glob, every path they name, resolved the same way. The folders a path is compared with (the plugin's, its clone, the filesystem and `agent_only` roots, the moved plugins folder, `COPILOT_HOME`) count in their realpath forms too, also in a command's text, so an 8.3 `CLAUDE_PLUGIN_ROOT` and the long path are one folder; a realpath form that is a drive root, your home folder, the wiki or a folder above either (each also by its realpath) is left out. Home's realpath counts as home, for `~` and your own `~/.claude/skills`.

| Guard | Tools | Blocks | Allowed instead |
|---|---|---|---|
| **The sources stay read-only** | | | |
| Guard words | shell, write | a command containing any contract's guard word (e.g. `proton-drive`); non-Markdown content containing one | the source's wrapper script, as its `SOURCE.md` says |
| Filesystem roots | shell, write | a command naming a filesystem instance's root (e.g. `~/Documents/Scans`); a write inside it | as its `SOURCE.md` says: a wrapper script, or Read, Grep and Glob |
| `agent_only` sources (e.g. `codebase`) | read, shell | in the main session: Read, Grep or Glob on the root, a command naming it, and a wrapper operation not in the contract's `main_ops` | a subagent, as `/wiki:research` dispatches |
| Reader limits | MCP | a tool a reader binding names only with limits (`name=listJiraProjects`), called without one of their values | the operations the binding names |
| Lookalike scripts | Bash, Monitor | a core-script name or `*/sources/<type>/*.sh` outside the plugin (the settings allow wrappers by wildcard) | the plugin's own copy |
| **The guard machinery** | | | |
| Plugin and source files | shell, write | a command naming the plugin's folder (as given or as its realpath), `plugins/wiki/scripts`, `hooks` or `sources`, `.claude/sources`, `.claude/settings` or `.claude/plugins` (every installed plugin, so a reader plugin beside `wiki` too), or the plugins folder that `CLAUDE_CONFIG_DIR` or `CLAUDE_CODE_PLUGIN_CACHE_DIR` moves outside `.claude`, when the plugin is installed there (its path exactly `<folder>/cache/<marketplace>/<plugin>/<version>` or `<folder>/<marketplace>/<plugin>/<version>`; also written with `~`, `$HOME`, `$USERPROFILE` or `$env:USERPROFILE`, or with the variable that names it, each as `$X`, `${X}` or `$env:X`, bare or in double quotes; never your home folder, the wiki, or a folder above either (by name: `/srv/cc` is above `/srv/cc wikis`, not above `/srv/cc-wikis`), or a drive root such as `/c`, which also rules out a one-letter folder at the filesystem root, `/x`); a write anywhere in the plugin folder (skills, schema and templates too) | Read, Grep and Glob; you edit these files |
| The plugin's clone | shell, write | when the plugin is `plugins/wiki` of a git clone (a cloud session's `/opt/wiki-tools`, a local checkout), a command naming or a write anywhere in that clone, so a session can't check out another commit or change `.git/` (`docs/adr.md`, 19) | Read, Grep and Glob |
| **The remote** | | | |
| `git push` | shell | a command with the word `git` followed by `push` (only `git stash push`, written exactly so, passes) | `/wiki:save` when saving is on (the message says so); otherwise you push |
| GitHub MCP tools | MCP | every tool of a server whose name contains `github` (`push_files`, `merge_pull_request` push past git) | as for `git push` |
| `gh` writes | shell | `gh api`, `pr`, `repo`, `release`, `workflow`, `secret`, `variable` or `gist` as a command, reads included | other `gh` subcommands (`gh issue list`); a source's `gh` wrapper |
| `save.sh` | shell | any command naming `save.sh` other than a plain call of the plugin's copy; `--allow` from Monitor or PowerShell, or with anything but 1 to 50 plain paths; any command naming `WIKI_SAVE_TEST_*` | `save.sh --check`, `--update`, `--unattended`; `save.sh --allow <paths>` from Bash, which asks you, listing the paths |
| **Files that run code later** | | | |
| Git, MCP, skills, agents | shell, write | a command naming or a write to `.git/hooks`, `.git/config`, `.mcp.json`, the wiki's `.claude/skills` or `.claude/agents`; Copilot CLI's `.github/copilot`, `.github/hooks`, `.github/skills`, `.github/agents` and `.github/mcp.json` (in any folder, up to the end of the name: `.github/copilot-instructions.md` and `.github/workflows` pass) | your own `~/.claude/skills` (a reader may live there); you edit and commit these files |
| Copilot CLI's own files | shell, write | a command naming or a write to `installed-plugins`, `plugin-data`, `config.json`, `settings.json`, `hooks` or `mcp-config.json` under `~/.copilot` (matched as `.copilot/<name>` anywhere, so in every home spelling) and under `COPILOT_HOME` when it is set (both, so setting it can't unprotect the default; a relative value, one with `.` or `..`, a filesystem root, your home folder, the wiki or a folder above either is ignored), also written with `~` or a home variable, or as `$COPILOT_HOME`, `${COPILOT_HOME}`, `$env:COPILOT_HOME` or `${env:COPILOT_HOME}`, bare or in double quotes, set or not | other files there (`session-state`); you edit these files |
| **No unguarded session** | | | |
| Nested Claude | shell | `claude` as a command word (paths such as `.claude/` and text pass) | you run `claude` in a terminal |

Every tool call launches the guard: about 28 ms on Linux, mostly starting Python. Windows is slower. A write or shell call also resolves each filesystem root (realpath), so a root on a network drive costs I/O on every such call.

## Known false positives

| Blocked | Why | Do this instead |
|---|---|---|
| A commit message containing "push", a guard word or `save.sh`, or a line starting `gh pr …` or `claude …` | the guard matches the whole command's text | rephrase the message |
| `git -C <dir> stash push` | `git -C stash push` is a real push | `git stash`, or `cd` first |
| `git add .claude/settings.json` (or `.claude/sources`, the wiki's `.claude/skills`, `.claude/agents`, `.mcp.json`) | a protected path in the command | commit those files yourself |
| `cat .claude/settings.json`, `cat .git/config`, `ls .claude/skills`, `cat ~/.copilot/config.json`, `ls .github/hooks` | the same; there is no exception for commands that only read | Read, Grep or Glob |
| `git log -- plugins/wiki/scripts/lint.sh`, `git -C /opt/wiki-tools rev-parse HEAD`, or `git show` or `git diff` naming a protected path | the guard can't tell a harmless `git log` from `git log --output=…`, `git -c core.pager=…` or `git diff --ext-diff` | Read, Grep or Glob; for the plugin's history, a terminal or a session in the wiki-tools clone |
| `git commit -m "…" && bash <plugin>/scripts/sources.sh due` | a script call must be plain, one per Bash call | run the script as a Bash call of its own |
| `grep -E "(gh api\|gh pr)"` | `gh` after `(` looks like a command | search for the words separately |
| `ls ~/Scans-old`, for root `~/Scans` | the path starts with a root | Read, Grep or Glob |
| A reader from a plugin installed with `claude plugin install` | it runs from `~/.claude/plugins/cache/…`, and `.claude/plugins` is protected; likewise from the plugins folder `CLAUDE_CONFIG_DIR` or `CLAUDE_CODE_PLUGIN_CACHE_DIR` moves, when `wiki` is installed there | load it from a local clone (below) |

**Readers from plugins:** add the plugin's marketplace as a directory (`claude plugin marketplace add <clone>`) and enable the plugin in `~/.claude/settings.json` (`"enabledPlugins": {"<plugin>@<marketplace>": true}`) without `claude plugin install`. Claude Code then runs it from the clone, as it does `wiki` (observed, not documented); check in a session that the skill's folder is the clone. Binding a reader from a plain plugin install, through a core operation instead of a guard exception, is planned (`docs/plans/installed-plugin-readers.md`).

## Known gaps

What gets past a guard, beyond a command the shell assembles from pieces (a variable, `eval` of a built string):
- **Nested Claude:** `claude` inside a string another shell runs (`bash -c 'claude …'`), after `sudo` or `npx`, or after a wrapper option that takes a value (`timeout -s kill 10s claude`).
- **`gh` writes:** `gh` after `npx`, `watch`, `find -exec`, `cmd /c`, `Start-Process` or `iex`, after a leading redirection or a wrapper option that takes a value (`env -u X`, `sudo -u x`); a `gh` alias or extension; the GitHub API without `gh` (`curl`).
- **`save.sh`:** the script's or a test setting's name built from pieces; a test setting that reaches the session another way (the settings' `env`). The test settings only redirect a save to a local `file://` repository.
- **`git config` and `git -c`:** not checked; your permission prompt decides.
- **A plugin folder not in a git clone:** the clone is protected only when it has `.git`; a `plugins/wiki` copied without it leaves the plugin folders beside it (a reader plugin's) open.
- **A moved config folder:** with `CLAUDE_CONFIG_DIR` outside `.claude`, only its plugins folder is protected (when `wiki` is installed there); its `settings.json`, `agents` and the like are not.
- **Short and long Windows paths, symlinks, in a command:** a write's or read's path and the folders it is compared with are resolved (realpath), but a shell command is text: a spelling that is neither a folder's given form nor its realpath (an 8.3 or symlinked spelling of a protected path inside the wiki, or of a root) isn't matched.
- **Copilot's folder itself:** only the named entries under `~/.copilot` and `COPILOT_HOME` are protected, not the folders (`rm -rf ~/.copilot` passes), as for `~/.claude`.
- **UNC spellings of local paths:** a write or read path through a share other than `\\localhost\<drive>$` or `\\127.0.0.1\<drive>$` (a share of a local folder, the machine's own name) isn't resolved: the guard makes no network lookups, so it compares such a path as text only.
- **A config folder on a network share:** a UNC `CLAUDE_CONFIG_DIR` or `CLAUDE_CODE_PLUGIN_CACHE_DIR` (`\\server\share\cc`) loses its leading `//` when the guard reads it, so its plugins folder isn't protected.
- **Path spellings the guard doesn't normalise in a shell command:** `//`, `/./` or `x/..` inside a protected path (a write tool's path is resolved first), a relative path after `cd` (`cd <dir> && rm -rf plugins`), and on Windows a trailing dot or space (`plugins./x` opens `plugins/x`; a write tool's path is checked with them dropped, on every system). The `.claude/plugins` segment has the same gaps.
