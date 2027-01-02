# Clients: Claude Code, Copilot CLI and cloud sessions

How the two clients differ, what was tested, and the routes rejected. For changing a hook, a skill or an agent file, or checking a new client version. The design in short: [architecture.md](architecture.md#clients-and-cloud); every live run, with its date: `tests/live/results.md`.

**Contents**
- [Writing a file for both clients](#writing-a-file-for-both-clients)
- [What agent files may use](#what-agent-files-may-use)
- [Copilot CLI's hooks](#copilot-clis-hooks)
- [The plugin in both clients](#the-plugin-in-both-clients)
  - [On Windows](#on-windows)
- [The `wiki-context-mcp` plugin](#the-wiki-context-mcp-plugin)
- [Checked live per source](#checked-live-per-source)
- [At each client upgrade](#at-each-client-upgrade)
- [Why `copilot-allows` works as it does](#why-copilot-allows-works-as-it-does)
- [Cloud sessions](#cloud-sessions)
  - [How the setting is read](#how-the-setting-is-read)
  - [What counts as a cloud session](#what-counts-as-a-cloud-session)
- [Rejected routes](#rejected-routes)

## Writing a file for both clients

The plugin is one set of files for both clients (`docs/adr.md`, 23), so a new plugin file is written for both:

- **Hooks:** each has a `command` line (bash: Claude everywhere, Copilot on Linux) and a `powershell` line (Copilot on Windows) with the same arguments (`docs/dev/development.md`, "Tests", "The hooks' own boundary").
- **Session context:** each part is one JSON object with the same text under both clients' keys; the first opens with the guard's marker, the plugin's folder and the `{wiki}` line. `tests/scripts/session/test_session_start.py` checks it.
- **Skills and agents** name the plugin as `{plugin}` and its call as `{wiki}`, never by a variable only one client fills in or a fixed path. A skill with an `argument-hint` has the `Arguments:` line ("What agent files may use").
- **A deny that must hold in both clients** is one the guard enforces: Copilot reads none of Claude's settings rules (`docs/dev/guard-internals.md`, "Source denies" and "Settings denies").

## What agent files may use

This repo's own agent files (`AGENTS.md`, `.claude/skills/`) use only what both clients support (`docs/adr.md`, 9). Copilot reads `AGENTS.md` and `CLAUDE.md` both, so it sees the rules twice; that is harmless. Tested with Copilot CLI 1.0.112, 2026-11-15:

| Feature | Claude Code | Copilot CLI |
|---|---|---|
| `@path` imports in `CLAUDE.md` and `AGENTS.md` | yes | yes |
| Skills in `.claude/skills/<name>/SKILL.md`, `name` and `description` | yes | yes |
| `$ARGUMENTS` in a skill | yes | only where the skill writes it: the model isn't shown the typed command (1.0.129). A skill with an `argument-hint` has an `Arguments:` line (`tests/test_agent_files.py`) |
| `argument-hint` | shown | not shown: say the arguments in `description` too |
| `disable-model-invocation: true` | enforced | enforced at the `skill` tool in 1.0.112, for plugin and project skills, in every approval mode (retested 2026-11-18; the earlier test found it ignored). In autopilot with allow-all the model once read the skill file and followed it by hand; the guard line (`AGENTS.md`, "Agents") covers that case |
| Hooks and permissions in `.claude/settings.json` | yes | hooks read in a trusted folder; a deny's reason reaches the model only with Claude's JSON reply (below); permissions not read |
| A plugin agent's `tools:` (comma list) | its tool names; a name it has no tool for is skipped while another resolves | Claude's names for read, search, write and agent; `Bash` means only the `bash` tool, absent on Windows (#277): name `execute` too, the alias for both shells. Not `powershell`: Claude Code would grant its PowerShell tool (1.0.129's alias table and GitHub's custom-agent docs; a live run is open) |

## Copilot CLI's hooks

Tested with a `PreToolUse` hook in `.claude/settings.json` (1.0.112 on Windows, a throwaway repo, one shell command per run):

| Hook | Result |
|---|---|
| Folder not trusted | Repo hooks skipped, with a warning; the command ran. |
| `"shell": "bash"`, command `bash hook.sh` | `shell` is ignored: `bash` came from PATH, on the test machine WSL's, with no distro. The hook failed and the call was denied as "hook errored". |
| Git Bash named explicitly, hook exits 2 | The hook ran, but the wrapping shell turned exit 2 into exit 1: denied only as an error. |
| The same, exit code passed through | Denied, "hook exited with code 2"; the hook's stderr reason doesn't reach the model. |
| Exit 0 with Claude's JSON (`hookSpecificOutput.permissionDecision: "deny"` and a reason) | Denied, and the reason reaches the model. |
| Exit 0, no output | The command ran. |

Also seen: the input has Claude's field names (`hook_event_name`, `session_id`, `cwd`, `tool_use_id`, `tool_name`, `tool_input`), and a PowerShell command arrives as `tool_name: "Bash"`; the main session sends no `agent_id`; a hook that errors denies the call even without `onFailure: "block"` (fail-closed). So a guard hook for both agents needs the JSON deny reply rather than exit 2 alone, Git Bash named explicitly on Windows, and a trusted folder. The Linux results, subagents included, are under [The plugin in both clients](#the-plugin-in-both-clients).

## The plugin in both clients

From the first Copilot spike (`tests/live/results.md`): Copilot CLI 1.0.112 and Claude Code 2.1.326 on Linux, 2026-11-17, in a disposable container (`tests/live/`) with a capture hook beside the real guard. The container has none of the dev tools and stays outside `uv.lock`: the repo's own tests and lint are not run there (with tools installed by hand, `WIKI_TOOLS_DEV_VENV=off` runs them from PATH). The payloads, normalized, are in `tests/fixtures/clients/` (the Copilot PreToolUse payloads run as guard fixtures, `tests/fixtures/guard/*-copilot-*`, with the parity test in `tests/scripts/guard/test_guard_parity.py`), one line per run in `tests/live/results.md`. Copilot CLI 1.0.113 reviewed it; rows marked "(review)" come from that review and Copilot's docs, not from a run. Windows was not part of it.

| | Claude Code | Copilot CLI |
|---|---|---|
| Discovery (`--plugin-dir`) | 8 skills as `wiki:<name>`, 2 agents, all hook events | 7 skills, named without `wiki:`: `research` is rejected (its description's `mode: research` is invalid YAML; quoted since #145); agents load, `effort:` ignored with a warning. 1.0.117 on Windows (2026-11-28) names plugin skills `<plugin>:<skill>` |
| Activation from the wiki's `.claude/settings.json` (`enabledPlugins`, `extraKnownMarketplaces` with a directory source) | only once the marketplace is registered for the user (`claude plugin marketplace add`); in `-p` the project file alone loads nothing | the project file alone, in a trusted folder, but on a machine without the plugin only from the second start: installed at the first message, which runs unguarded; a `/wiki:` command as the first input installs nothing; `-p` as the first start is a race (1.0.121 and 1.0.129, 2026-12-30, `tests/live/results.md`). `-p` in a folder not saved as trusted: the plugin silently doesn't load, no hooks, no warning; an interactive start asks, and No exits (review). `--plugin-dir` hooks run without trust |
| `permissions` in the repository's settings | `.claude/settings.json`: allow, ask and deny rules | not among the keys its help lists for `.claude/settings.json`; ignored in `.github/copilot/settings.json`: a denied `git push` ran, an allowed `touch` still asked (1.0.129, 2026-12-30) |
| Unrelated folder, wiki-tools itself | no plugin hooks | no plugin hooks |
| Plugin files; plugin data | the directory itself; `~/.claude/plugins/data/<plugin>-<marketplace>` | the directory itself; `~/.copilot/plugin-data/<marketplace>/<plugin>` (`--plugin-dir`: `_direct/<hash>`) |
| Hook environment | `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CLAUDE_PROJECT_DIR`; command run by `/bin/sh -c` (dash) | the same three, plus `COPILOT_PLUGIN_ROOT`, `COPILOT_PLUGIN_DATA`, `COPILOT_PROJECT_DIR`, `PLUGIN_ROOT`, `COPILOT_HOOK_DIR`, `COPILOT_CLI=1`; command run by bash |
| Tool names in hooks | `Bash`, `Read`, `Grep`, `Glob`, `Write`, `Edit`, `Agent`, `Skill` | the same names for its bash, view, grep, glob, create, edit, apply_patch and task tools; also `skill`, `stop_bash`, `tool_search_tool`. `read_bash` fires no hook; on Windows `read_powershell` and `list_powershell` fired PreToolUse while a backgrounded command ran (a live denial, #304); `write_bash` (input to a running shell) isn't offered, neither in `-p` nor in an interactive autopilot session (the model's tool search found none); `task_complete` (autopilot's end) fires PreToolUse. Also `list_bash`, `web_fetch`, `web_search`, `sql`, `store_memory`, `ask_user`, `read_agent`/`write_agent`, `task_complete` and MCP tools as `<server>-<tool>`. One MCP call fires PreToolUse first, then `preMcpToolCall` (`serverName`, `toolName`) and `permissionRequest` (`<server>/<tool>`, also under `--allow-all`), their order varied; under `-p --autopilot --allow-all` only PreToolUse's deny, and `permissionRequest`'s exit 2, are honoured (1.0.117 on Windows, 2026-11-29, `tests/live/results.md`; interactively too, 2026-11-30) |
| `tool_input` fields | `file_path`; Write `content`; Edit `old_string`/`new_string`; Grep `path` | `path`; Write `file_text`; Edit `old_str`/`new_str`; Grep and Glob `paths`, a string or a list. A multi-file patch arrives as `Edit` with `tool_input` a string (the patch, absolute paths; Add, Update and Move seen), before Copilot parses it. Async shell: `mode: "async"`, `shellId` |
| Today's guard on those | as designed | every Write and Edit refused: "Write call without file_path" (fail closed). Grep and Glob `paths` into a source only subagents may read (`agent_only`) **passed** from the main session, where Claude's `path` is refused. The guard after #24 (every tool checked, unknown names refused) also refuses Copilot's `skill`, `stop_bash` and `tool_search_tool`, and its patch as unparseable (run against the recorded payloads). Since phase 1a (2026-11-30) the guard reads Copilot's spellings and patch, checks `paths`, and lets `skill`, `stop_bash` and `tool_search_tool` pass, and `task_complete` since an unattended ingest under `--autopilot` could not end without it (2026-12-02); its background-shell read, list and stop tools since #304; since #311 every tool the guard doesn't classify passes to the client's own policy but `hookjson.DENIED`'s (`write_bash`, `write_powershell`, `sql`, and Copilot's own `view`, `create`, `apply_patch`, `str_replace_editor`), other spellings of the tools it checks (`bash`, `edit`), and Copilot's unopened MCP names |
| Several hooks on one call | run in parallel | run one after another, in order; the first deny stops the rest |
| Subagents | no `agent_id` in the main session; a child's calls carry `agent_id`, `agent_type` | the same (a synchronous child; background and nested not tried), plus `parent_agent_id`, and the child's `session_id` is its `agent_id`. SubagentStart is camelCase (`sessionId`, `transcriptPath`, `agentName`) without `hook_event_name` |
| Hook exits 2 (the command allowed by `--allowedTools`/`--allow-tool`) | denied; stderr reaches the model | denied; the reason doesn't reach the model |
| Hook exits 1, or its script exits 127 (a missing hook interpreter not tried) | **the command runs** | denied ("hook errored") |
| Claude's JSON deny | denied; the reason reaches the model | the same |
| Hook timeout (killed at its `timeout`) | **the command runs**; with `onFailure: "block"` denied | **the command runs**, `onFailure: "block"` or not |
| JSON deny of a subagent's call | denied; the reason reaches the model | the same |
| `--autopilot --allow-all` | | the plugin's hooks still run: the real guard refused `git push` and a write to `.claude/settings.json`, main session and subagent; refs and file unchanged |
| `--assisted-approval` (a safety judge approves instead of asking) | | the guard still refuses first, and the judge doesn't overrule it. Without the guard, the judge approved `git push`, a write to `.claude/settings.json` and a write into a source root, and refused a harmless wiki page; no extra premium requests, about 5 s per judged call (`-p`, `tests/live/results.md`) |
| SessionStart context | plain stdout, or `hookSpecificOutput.additionalContext` | only a top-level `additionalContext`. One JSON object with both keys works in both |
| Resume | SessionStart again (`source: resume`); old context stays in the history | SessionStart again (`source: resume`), `startup`-matcher hooks too (whether matchers are ignored or mapped is open; a new session's `source` is `new`, Claude's `startup`); the new context replaces the old. `--resume` refuses `--trust-folder` |
| Compaction | PreCompact, then SessionStart (`source: compact`) (`/compact`; automatic not tried) | PreCompact, no SessionStart; the SessionStart context survived two automatic compactions |
| Skill bodies | `` !`cmd` `` runs, `${CLAUDE_PLUGIN_ROOT}` filled in (since 1c the skills use neither; they name `{wiki}` and `{plugin}`, filled in from the session context) | loaded as written: no `` !`cmd` ``, no substitution (the model found the scripts from the skill's own path). `allowed-tools` ignored, not an error: the wrapper still asks |
| Cost per tool call | capture hook ~7 ms, guard 20-33 ms | the same per hook, added up (serial) |
| Reliability | | 5 of about 45 starts crashed before any hook (4 SIGSEGV, 1 "Failed to load package index"); rerun, once by `run.sh`, the others by hand |

### On Windows

With Copilot CLI 1.0.113, started from PowerShell, 2026-11-17: the agent's shell is PowerShell (tool `powershell`, sent to hooks as `Bash`), and plugin hook commands run in PowerShell too; `"shell": "bash"` and `COPILOT_BASH_PATH` change neither, and a command starting with `bash` gets WSL's `bash.exe` from PATH. So today's guard hook, written in bash, fails to parse and Copilot refuses every tool call there. A hook's `powershell` field, which Copilot runs instead of `command`, can start Git Bash by its path (about 340 ms per hook). `COPILOT_GITHUB_TOKEN` doesn't reach the agent's shell. With Copilot CLI 1.0.117 and Claude Code 2.1.332 (the plan's spike, 2026-11-29): the agent shell is pwsh 7.7 whether Copilot was started from Git Bash, pwsh or Windows PowerShell, and a child's UTF-8 output arrives intact; in `-p`, a hook's JSON `allow` let a call run that the permission system otherwise refused, with no `permissionRequest` (interactive prompting not tested); Claude validates the `powershell` field and runs `command`.

Also seen: a claude.ai login applies its organization's synced plugins and settings even to a fresh configuration folder; Copilot connects its GitHub MCP server by default, whose tool calls the spike didn't exercise.

## The `wiki-context-mcp` plugin

Claude Code 2.1.358 and Copilot CLI 1.0.129 on Windows 11, 2026-12-30, throwaway plugins and temporary profiles (`tests/live/results.md`).

| | Claude Code | Copilot CLI |
|---|---|---|
| A server declared in the plugin's manifest | `mcpServers` inline with `userConfig`; `${user_config.KEY}` is filled in in `command`, `args` and `env`, `${CLAUDE_PLUGIN_ROOT}` in `args` | reads `.claude-plugin/plugin.json` too, and starts the server with the `${user_config…}` text unfilled, ahead of the user's own server of that name |
| Settings | per user, in `settings.json` (`pluginConfigs`), whatever scope enables the plugin. A list arrives as one argument joined by commas; an unset optional one as an empty argument; with a required one unset the server is silently not listed | none for plugins, and no command per operating system: the user registers the server (`setup`) |
| Tool names | `mcp__plugin_<plugin>_<server>__<tool>`; a server the user added: `mcp__<server>__<tool>`. Both run, so the tools are there twice | `<server>-<tool>` in hooks, `<server>/<tool>` in agent files |
| The agent's `tools:` line | only the listed tools it has; with none of them it doesn't start | the same tools; with none of them it starts without any |

- **`plugins/wiki-context-mcp/.plugin/plugin.json`** is Copilot's manifest. Its `"mcpServers": {}` hides the server; without the field Copilot falls through to the other manifest's. It is a file of the shipped plugin, not instructions for developing this repo, so it is not one of the one-agent files `AGENTS.md` forbids. A test keeps the two manifests' name, description and author equal.
- The manifest sets `VIRTUAL_ENV` to empty for the server: `py` would otherwise run an activated virtual environment's Python.

## Checked live per source

Where each source ran (`tests/live/results.md`; the dates are there):

| Source | Copilot CLI | Claude Code |
|---|---|---|
| `jira`, `ms-teams`, `onenote`, `proton-files`, `codebase` | Windows: bound and ingested (`codebase`: researched) | a regression run each |
| `google-drive`, on Google's server | Windows: ingested on the binding made in Claude Code; Linux: ingest and downloads | Windows and Linux: bound, ingested, downloads |
| `gmail`, on Google's server | Windows: bound and ingested | Linux: ingested; Windows not run |

Accepted as they are: Work IQ's file limits in Copilot (nothing over 4 MB, small files that come back inline skipped); Copilot CLI on Linux not checked per source, but for Drive, `proton-files` (bound and ingested, nothing new to download) and Gmail's sign-in, search and paging. Not seen: in Copilot on Windows, a Drive file fetched and its download decoded; Drive's **read file** on Google's server; Gmail through the claude.ai connector, since its contract became tool-neutral, with an attachment, an HTML-only mail or a thread saved to a file.

## At each client upgrade

Claude Code or Copilot CLI, when the live tests run (`tests/live/`). The guard lets every tool it doesn't classify pass to the client's own policy, which may not ask (`docs/dev/guard-internals.md`, "Built-in tools"), so list the new version's built-in tools as hooks see them (a live session's PreToolUse payloads; Copilot's tool list) and compare them with `docs/dev/guard-internals.md`, "Built-in tools". Check that Copilot still sends Claude's names (`Bash`, `Read`, `Write`, `Edit`, `Grep`, `Glob`) for its bash, powershell, view, create, edit, apply_patch, grep and glob tools: the guard refuses their own names (`DENIED`, other spellings), so a release that stops renaming them is refused, not passed; record the new payloads. For `wiki-context-mcp`, check that Claude Code still fills in `${user_config…}` and that Copilot still reads `.plugin/plugin.json` first. A new one that runs commands, writes files, pushes, or starts an unguarded session or delegation goes on `hookjson.DENIED` with its reason, a recorded payload in `tests/fixtures/clients/` and a refused guard fixture; one that reads files is named under "Known gaps" (it bypasses `agent_only`) until the guard classifies it.

## Why `copilot-allows` works as it does

What it does: `docs/setup.md`, "Copilot only", step 6.

- The user runs it in a terminal, not a hook or the session: Copilot's `permissions-config.json` is protected from the session, so the command refuses to run inside one.
- MCP approvals come from the bindings, not from the settings' `mcp__` lines: an `@copilot` item gives no Claude rule, and a plugin reader's Claude name (`mcp__plugin_x_x__<tool>`) would split into a wrong server name.
- `Read(…)` never becomes an allowed directory: Copilot has no approval for reading or writing one path, and beside the bare `write` approval a wiki soon holds, a saved folder would be wider than the rule. The price is one prompt per session.
- Copilot needn't be closed: it rereads the file before it writes and keeps outside edits (`tests/live/results.md`, "Spike S").
- The file's format is undocumented, so one of another shape is refused, nothing written. `wiki-check` reports missing approvals, or a file it can't compare, as INFO: lost approvals cost prompts, not protection.

## Cloud sessions

How a user sets them up: `docs/setup.md`, "Cloud sessions".

### How the setting is read

- One module, `wiki_settings.py`, reads it for every script, from HEAD.
- It is also off when the file isn't a UTF-8 JSON object of at most 64 KiB, or when `enabled` isn't `true`.
- `{wiki} wiki-check` reports on, or off with the reason. It also reports a malformed section or too large a file (FAIL), and a working-tree copy that says something else than HEAD's.

### What counts as a cloud session

A session is a cloud session when `CLAUDE_CODE_REMOTE` is `true`, in upper or lower case (`wiki_settings.in_cloud()`). Remote Control doesn't set the variable, so such a session is a local one and isn't gated.

Two scripts read the variable themselves:

- `readers.session()` looks for Copilot first ([source-reference.md](source-reference.md#session-surface)).
- The plugin's self-update acts only on exactly `true`, whatever the setting, since it touches only the plugin's clone.

## Rejected routes

**Start commands for a wiki session** ([decision 21](../adr.md)). They were built, with a check before the start and a live test that the guard refuses a call, and removed: about 2,000 lines, and a profile function and an environment variable on each machine, all for unattended Copilot runs. Every start, Claude Code's with `--dangerously-skip-permissions` included, relies on the guard's marker and canary in the session (`docs/dev/guard-internals.md`, "How the guard works").

**For the cloud setting** ([decision 25](../adr.md)):

- **On by default:** cloud use by accident, and cloud-name rules in every wiki.
- **Read from the working tree:** a session could change it more easily, and local output would differ from what the cloud enforces.
- **The guard refusing:** it would have to know the surface, and can't tell wiki work from the setup's checks.
- **A hook in each wiki:** it can't name the plugin's folder, which differs per machine, and Copilot wouldn't run it.
- **A key in `.claude/settings.json` or its `env`:** Claude Code's own file, the wrong shape for a feature flag.
- **A list of allowed wikis in the environment:** it is outside the wiki's history and review, and matched against an `origin` a session can change. It is also no help for what `sources settings` prints locally.

**For bringing the plugin to the cloud** ([decision 20](../adr.md)):

- **Server-managed settings:** a personal wiki has no organisation.
- **`claude plugin marketplace add` in the setup script:** it worked in a trial and was not taken further, since the guard refuses commands naming `.claude/plugins`. The call form passes there now, but the self-update follows only a git clone.
- **GitHub Copilot's cloud agent:** its docs speak against plugin hooks running in its sandbox, and a hook that times out lets the call through. It has no manual-only skills and no Gmail or Drive connectors.

**For the plugin's self-update** ([decision 19](../adr.md)):

- **A copy of the plugin refreshed from the clone:** about three times the code, for what a fast-forward does.
- **A commit pinned in each environment:** a manual step per release and environment, for a plugin that changes often.
- **Following another branch:** dropped for now.
- **A hook in each wiki:** upkeep per wiki, and a project hook would write outside the wiki.
- **A check on every tool call:** a network call would slow and destabilise each one, and swap files under a running session.

**For OneNote in a routine** ([decision 24](../adr.md)):

- **GitHub Actions with the state in `actions/cache`:** a second cloud runtime, more setup, a credential in a cache.
- **A script with OIDC and Azure Key Vault:** an Azure subscription and four resources.
- **A token broker you host:** later (`docs/roadmap.md`).
- **Its state in a top-level `state/` folder:** it isn't content, so every unattended save would wait on a holding branch.
- **Its state in `.claude/sources/state/`:** protected, so a session can't write it.
