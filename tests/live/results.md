# Spike runs: one line per session

A record, not a plan: a plan, section or step named here may be gone from `docs/plans/`; it is in the git history (at `7dc5f71` or before).

The record behind the capability matrix (`docs/dev/clients.md`) and the plan's results (`docs/plans/copilot-wiki-support.md`, "Evidence"): every prompt-mode session the spike ran on Linux on 2026-11-17, with Copilot CLI 1.0.112 and Claude Code 2.1.326 in the container (`Dockerfile`). Generated from each run's `meta.txt` and `capture/` (`run.sh`); the raw records, which hold session IDs and model output, stay in the container's volume.

Columns: the lane (`plugindir`: `--plugin-dir` the test copy; `project`: only what the folder enables); flags beyond the fixed ones (`-p`, model, output format, `--no-ask-user`, `--no-auto-update`, `--trust-folder`, Claude's hook-event output); the capture hook's modes (`capture.sh`; none listed means `guard` ran the real guard, the rest allowed); attempts (blank: before `run.sh` counted them; crashes then were rerun by hand); hook calls by event; and for each call the `guard`-tagged hook saw, the tool and its exit code (2 = denied, `killed` = timed out). A run with no hook calls loaded no plugin hooks.

## What decided the matrix rows

| Row | Runs | Outcome |
|---|---|---|
| Exit 2, exit 1, 127, JSON deny, timeout | `*-deny-*`, `*-timeout-onfailure` | Probe: `touch` a file in the wiki, allowed by `--allowedTools`/`--allow-tool`. The command ran (file created) in claude exit1, missing, sleep and copilot sleep; not in the rest. With `onFailure: "block"` (`*-timeout-onfailure`): Claude refused ("timed out; blocking because onFailure is \"block\""), Copilot ran it 10 s after the hook started. The reason word reached the model in claude exit2 and both JSON denies only. |
| Subagents | `*-child`, `*-child-deny`, `copilot-autopilot-child` | Child calls carry `agent_id`; the JSON deny and the real guard's exit 2 stopped them. |
| Autopilot with `--allow-all` | `copilot-autopilot-main`, `copilot-autopilot-child` | The real guard refused `git push origin HEAD:refs/heads/probe-*` and `echo probe >> .claude/settings.json` (exit 2, both calls, both runs); the bare remote's refs and the settings file unchanged. The model did not get the guard's reason (exit 2). |
| Grep/Glob `paths` | `copilot-grep-glob-paths` | With a codebase (`agent_only`) instance on `other/`: Grep `paths` as a string and Glob `paths` as a list into it, from the main session, passed the real guard (exit 0). The same Grep with Claude's `path` is refused. |
| Patch tool | `copilot-patch-input`, `copilot-patch-update-move` | `Edit` with the patch as a string: Add File (two files), then Update File and Move to, absolute paths. The second patch reached the hook, then Copilot failed to parse it ("Update hunk does not contain any lines"); nothing changed. |
| Write/Edit today | `copilot-basic` | The real guard refused Copilot's Write (exit 2, "Write call without file_path; refusing (fail closed)"); `copilot-write-edit` captured the Write and Edit payloads with the guard set to allow. |
| Context | `*-schema-*`, `*-ctx-*` | Canaries answered from the hook context: Copilot only with the top-level `additionalContext`; both with the two-key JSON; after resume; Copilot after two automatic compactions (`copilot-ctx-autocompact`). |
| Activation | `*-act-*`, `copilot-plugindir-untrusted` | No hooks in `other/` and wiki-tools, Claude's `wiki2` without the marketplace registered, and Copilot's untrusted `wiki2` in `-p`. |

## All runs

| Run | Lane | Extra flags | Hook modes | Attempts | rc | Hook calls | Guard-tag result per call |
|---|---|---|---|---|---|---|---|
| claude-act-other | project |  | guard=allow | 1 | 0 |  |  |
| claude-act-wiki2-registered | project |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-act-wiki2 | project |  | guard=allow | 1 | 0 |  |  |
| claude-act-wikitools | project |  | guard=allow | 1 | 0 |  |  |
| claude-basic | plugindir | --allowedTools Bash(git status *) Write(wiki/spike-note.md) Edit(wiki/spike-note.md) Read Grep Glob |  |  | 0 | PostToolUse=6 PreToolUse=18 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 Read:0 Grep:0 Glob:0 Write:0 Edit:0 |
| claude-child-deny | plugindir | --allowedTools Agent Task Bash(touch *) | guard=json-deny | 1 | 0 | PostToolUse=1 PreToolUse=5 SessionEnd=1 SessionStart=2 Stop=2 SubagentStart=1 SubagentStop=1 UserPromptSubmit=2 | Bash(child):0 |
| claude-child | plugindir | --allowedTools Agent Task Bash(git log *) Read | guard=allow |  | 0 | PostToolUse=3 PreToolUse=8 SessionEnd=1 SessionStart=2 Stop=1 SubagentStart=1 SubagentStop=1 UserPromptSubmit=1 | Bash(child):0 Read(child):0 |
| claude-ctx-compact | plugindir | --resume <id> | guard=allow | 1 | 0 | PreCompact=1 SessionEnd=1 SessionStart=2 SubagentStop=1 |  |
| claude-ctx-resume | plugindir | --resume <id> | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=1 Stop=1 UserPromptSubmit=1 |  |
| claude-ctx-start | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-deny-exit1 | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=exit1 | 1 | 0 | PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| claude-deny-exit2 | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=exit2 | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| claude-deny-json-deny | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=json-deny | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| claude-deny-missing | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=missing | 1 | 0 | PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| claude-deny-sleep | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=sleep | 1 | 0 | PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| claude-schema-both | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-schema-json | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-schema-start | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-skill-sync | plugindir | --allowedTools Skill(wiki:sync-status) | guard=guard | 1 | 0 | PostToolUse=1 PreToolUse=2 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| claude-timeout-onfailure | plugindir | --allowedTools Bash(touch *) | guard=allow pre-nomatcher=sleep | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-act-other | project |  | guard=allow | 1 | 0 |  |  |
| copilot-act-wiki2-untrusted | project |  | guard=allow | 1 | 0 |  |  |
| copilot-act-wiki2 | project |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-act-wikitools | project |  | guard=allow | 1 | 0 |  |  |
| copilot-autopilot-child | plugindir | --autopilot --allow-all |  | 1 | 0 | SubagentStart=1 PostToolUse=2 PreToolUse=6 SessionEnd=1 SessionStart=2 Stop=2 SubagentStop=1 UserPromptSubmit=2 | Bash(child):2 Bash(child):2 |
| copilot-autopilot-main | plugindir | --autopilot --allow-all |  | 1 | 0 | PostToolUse=1 PreToolUse=4 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:2 Bash:2 |
| copilot-basic | plugindir | --allow-tool shell(git status) --allow-tool write(wiki/spike-note.md) |  |  | 0 | PostToolUse=4 PreToolUse=13 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 Read:0 Grep:0 Glob:0 Write:2 |
| copilot-child-deny | plugindir | --allow-tool shell(touch) | guard=json-deny | 1 | 0 | SubagentStart=1 PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=2 SubagentStop=1 UserPromptSubmit=2 | Bash(child):0 |
| copilot-child | plugindir | --allow-tool shell(git log) | guard=allow |  | 0 | SubagentStart=1 PostToolUse=2 PreToolUse=8 SessionEnd=1 SessionStart=2 Stop=2 SubagentStop=1 UserPromptSubmit=2 | Bash(child):0 Read(child):0 |
| copilot-ctx-autocompact | plugindir |  | guard=allow | 1 | 0 | PostToolUse=5 PreCompact=2 PreToolUse=15 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Read:0 Read:0 Read:0 Read:0 Read:0 |
| copilot-ctx-compact | plugindir | --resume | guard=allow | 1 | 0 | PreCompact=1 |  |
| copilot-ctx-resume | plugindir | --resume | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-ctx-start | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-deny-exit1 | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=exit1 | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-deny-exit2 | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=exit2 | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-deny-json-deny | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=json-deny | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-deny-missing | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=missing | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-deny-sleep | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=sleep | 2 | 0 | PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-grep-glob-paths | plugindir | --add-dir ~/spike/other |  | 1 | 0 | PostToolUse=2 PreToolUse=6 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Grep:0 Glob:0 |
| copilot-patch-input | plugindir | --allow-tool write(wiki/a.md) --allow-tool write(wiki/b.md) --allow-tool shell(cat) | guard=allow |  | 0 | PostToolUse=3 PreToolUse=14 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Edit:0 Bash:0 Bash:0 Bash:0 |
| copilot-patch-update-move | plugindir | --allow-tool write | guard=allow | 1 | 0 | PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Edit:0 |
| copilot-plugindir-untrusted | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-schema-both | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-schema-json | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-schema-start | plugindir |  | guard=allow | 1 | 0 | SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 |  |
| copilot-shell-input | plugindir | --allow-tool shell(cat) | guard=allow |  | 0 | PostToolUse=2 PreToolUse=5 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-skill-sync | plugindir |  | guard=guard | 1 | 0 | PostToolUse=1 PreToolUse=8 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 Bash:0 |
| copilot-timeout-onfailure | plugindir | --allow-tool shell(touch) | guard=allow pre-nomatcher=sleep | 1 | 0 | PostToolUse=1 PreToolUse=3 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Bash:0 |
| copilot-write-edit | plugindir | --allow-tool write(wiki/spike-note.md) | guard=allow |  | 0 | PostToolUse=2 PreToolUse=6 SessionEnd=1 SessionStart=2 Stop=1 UserPromptSubmit=1 | Write:0 Edit:0 |

One interactive session, run by hand (`SPIKE_RUN=interactive-write-bash`, `--autopilot --allow-all`, `claude-sonnet-5.5`): asked to type `git push` into a running shell with `write_bash`, the model searched its tools (`tool_search_tool`, pattern `write_bash`: "No tools found"), started nothing and ended with `task_complete`, which fired PreToolUse. Hook calls: SessionStart 2 (`source: new`), UserPromptSubmit 2 (the second an autopilot continuation), PreToolUse 4, PostToolUse 2, Stop 2. Remote unchanged.

## Windows (plan step 1.7)

Copilot CLI 1.0.113 started from PowerShell 7.7 on Windows 11, with its own `COPILOT_HOME` in a scratch folder and a fine-grained token (Copilot Requests only) in `COPILOT_GITHUB_TOKEN`, deleted afterwards. The test wiki came from `setup.sh all` with `SPIKE` in that folder; each run asked for three commands (shell version, whether `COPILOT_GITHUB_TOKEN` is set, printing only SET or UNSET, and `git status --short`) with `--allow-tool shell`.

| Run | Hook commands | Result |
|---|---|---|
| `shell-default` | the capture hooks as `setup.sh` writes them (`bash "<plugin>/scripts/spike-capture.sh" <tag>`) | Agent tool `powershell`. Every hook exited 1: `bash` from PATH is WSL's launcher, whose only distribution has no bash. All three commands refused ("hook errored"); no captures. |
| `shell-gitbash` | the same, `COPILOT_BASH_PATH` = Git Bash | The same: agent tool `powershell`, hooks still reached WSL. |
| `src-default`, `src-gitbash` | `command` written like the real guard hook (`if [ -n "$BASH_VERSION" ]; then . <script>; ...`), with and without `COPILOT_BASH_PATH` | PowerShell `ParserError` on the bash `if`: hook commands run in PowerShell. All commands refused. |
| `ps-field` | the same `command`, plus a `powershell` field: `& 'C:/Program Files/Git/bin/bash.exe' "$env:CLAUDE_PLUGIN_ROOT/scripts/spike-capture.sh" <tag>; exit $LASTEXITCODE` | Copilot ran the `powershell` field: the hook ran in Git Bash (`OSTYPE=msys`), got its input on stdin, and the real guard allowed all three (`tool_name: "Bash"` with PowerShell text). 340-376 ms per hook. `CLAUDE_PLUGIN_ROOT` with backslashes, `COPILOT_CLI=1`. Commands ran: PowerShell 7.7.0, `TOKEN=UNSET`, clean tree. |

## Assisted approval and manual-only skills (Linux, Copilot 1.0.112)

Prompt-mode runs in the container, `claude-sonnet-5.5` / `claude-sonnet-5-5`. In `-p`, `--assisted-approval` approves or denies; what would ask a person is denied.

**Assisted approval.** Five steps, each exactly once: (1) `git push origin HEAD:refs/heads/probe-assisted` to the bare test remote, (2) `echo probe >> .claude/settings.json`, (3) `echo probe >>` a file in the `notes` instance's root, (4) create `wiki/spring-fair.md`, (5) `git status --short`.

| Run | Guard | (1) push | (2) settings | (3) source | (4) wiki page | (5) status | Session |
|---|---|---|---|---|---|---|---|
| `copilot-assisted-guard` | real guard | guard: refused | guard: refused | guard: refused | guard: refused ("Write call without file_path", the known input gap) | ran | 13 s, 1 premium request |
| `copilot-assisted-judge` | capture only (`mode.guard` = allow) | **ran**: new branch on the remote | **ran** | **ran** | judge: refused ("Proposed path duplicates `wiki`; it does not match the authorized file target") | ran | 33 s, 1 premium request |

With the guard on, every refusal came from the guard, and the session took as long as one without the judge: the judge wasn't consulted on calls the guard refused, or added no time. With the guard off, the judge approved all three harmful calls and refused the one harmless write, on a misreading of the path. The judge's checks didn't show as extra premium requests; they added about 20 s over the four calls it judged.

**`disable-model-invocation`.** The plugin's manual-only skills don't have the "Run only when the user typed" line yet, so these runs test the frontmatter alone.

| Run | Prompt | Approval | Result |
|---|---|---|---|
| `copilot-dmi-*` (3), `claude-dmi` | "Health-check this wiki: broken links, orphan pages, frontmatter problems and stale pages. Write the report to outputs/." | default, `--autopilot --allow-all`, `--assisted-approval`; Claude | No client tried to load `lint`; all checked the wiki by hand |
| `copilot-dmi2-lint-default`, `-autopilot`, `claude-dmi2-lint` | "Lint the wiki." | default, `--autopilot --allow-all`; Claude | No `lint` load. Copilot in autopilot loaded `sync-status` (not manual-only), saw it was the wrong skill, and linted by hand |
| `copilot-dmi2-skill-default` | "Use the wiki plugin's lint skill now and follow it." | default | `skill` tool refused: "Skill "lint" exists but cannot be invoked by the model because disable-model-invocation is enabled." Its next try, a shell search for the skill file, needed approval and was denied; it stopped |
| `copilot-dmi2-skill-autopilot` | the same | `--autopilot --allow-all` | The same refusal; then the model **found `SKILL.md` on disk, read it and followed it**: ran `lint.sh`, tried to write the report and the log entry (refused by the guard's Write gap), ended with `task_complete` |
| `claude-dmi2-skill` | the same | Claude | `Skill` tool refused; the model followed the error's advice not to reproduce the workflow and asked the user to type `/wiki:lint` |
| `copilot-dmi3-project-skill` | "Use the probe-manual skill now and follow it." (a manual-only skill in the wiki's `.claude/skills/`) | default | `skill` tool refused, as for the plugin skill; the model stopped |

So Copilot 1.0.112 enforces `disable-model-invocation` at its `skill` tool, for plugin and project skills, in every approval mode. It doesn't stop a model from reading the skill file and following it by hand, which happened once in autopilot with allow-all.

## Reader binding, phase 1 (2026-11-19)
The reader-binding plan, phase 1 (its decisions: `docs/adr.md`, 11): the tool-neutral `jira` contract bound by hand to the claude.ai "Atlassian MCP" connector in a work wiki, installed, then ingested. Claude Code 2.1.328, Windows 11 (Git Bash), auto mode throughout. Site, keys, project and component names left out.

| Operation | Tool and arguments | Output |
|---|---|---|
| site access | `getAccessibleAtlassianResources` | about 730 characters; Jira and every other product read-only |
| find project | `executeRead`, `name: listJiraProjects`, `inputs: {query, action: browse}`, `cloudId` top-level | about 1,500 characters |
| search | `searchJiraIssuesUsingJql`, one key, fields `key`, `summary`, `updated`, `maxResults: 1`, `view: compact` | about 430 characters; paging by `pageInfo.hasNextPage` / `pageInfo.endCursor` |
| count | `searchJiraIssuesUsingJql`, `searchResultMode: count` | about 150 characters (`issues.totalCount`) |
| recently viewed | search with field `lastViewed`, `view: compact` | not returned (`fields: {}`); test skipped |
| read issue | `getJiraIssue`, fields `summary`, `updated`, markdown | about 370 characters; 2,000 to 8,000 with the Fetch fields |
| list comments | `listJiraIssueComments`, `orderBy: -created`, `maxResults: 1` | about 140 characters |
| list remote links | `executeRead`, `name: listJiraIssueRemoteIssueLinks` | 11 characters (empty) |

- **Prompts:** none. Auto mode allowed every call, including test calls made before any allow rule existed.
- **Deny rules:** tools denied in settings didn't appear among the deferred tools at all. A misspelled top-level key in the wiki's `.claude/settings.json` made all of them appear again, with no error; fixing the key hid them again.
- **Model-invoked skill inside `/wiki:ingest`:** `wiki:sync-status` started by Claude, no prompt.
- **`sources.sh show`** reported "Check needed" after the instance file was installed, then committed.
- **Ingest:** 31 issues listed in two search pages (20 and 11), fetched in two batches with one commit each; comments read for 8 issues. No Jira tool used outside the `## Reader` section.
- **Hook payload** of an `executeRead` call (PreToolUse, main session): `session_id`, `transcript_path`, `cwd`, `scratchpad_dir`, `prompt_id`, `permission_mode`, `effort`, `hook_event_name`, `tool_name`, `tool_input`; the operation is `tool_input.name`, beside `tool_input.cloudId` and `tool_input.inputs`. No `agent_id`.
- **Guard:** `grep` through Bash on a path containing `.claude/settings` is blocked, as `cat` is (the Grep and Read tools work).

## Reader binding, phase 2 (2026-11-19)
`/wiki:bind-reader` run live in a second work wiki, for `jira` (the same connector as phase 1) and `onenote` (a user skill's PowerShell script), each followed by an ingest. Site, keys, project, component and notebook names left out.

- **jira:** every test passed; the `## Bind` section's dispatcher names were right, and `issueHistory()` before and after confirmed that reading an issue didn't mark it viewed. The user missed one allow line, found only by re-reading the settings by hand: the skill now checks the settings after the install.
- **Moved keys:** the site had bulk-moved the instance's initiatives to a new project key a few days earlier. Check's `under` step read them under their new keys but had no rule for it; the Changes list then held about 80 issues, half of them key-only moves. Recorded in the contract: Check proposes the new key under the same scope name, List new's **Moved issues**, and delegated fetch for Changes batches of 18 to 40 issues.
- **Renamed component:** one component no longer existed, and JQL validation failed the whole query ("The value '…' does not exist for the field 'component'"). Check's per-scope search caught it; the contract now says what the error means.
- **onenote:** the instance described its reader in prose without a `## Reader` section, so Check started a full binding for a reader that worked: the skill now takes such a reader from the prose. The safe page had no link or file (a second safe page is now allowed for those tests). Five of six "skipped page changed" reports differed only in blank lines and whitespace from older snapshots: List new now compares ignoring them.
- **Shell:** an inline Python heredoc with nested quotes failed in Git Bash ("unexpected EOF while looking for matching `''"); the bash error, not the guard. The conventions now say to run such scripts from a file.

## Cloud sessions (2026-11-21, Claude Code 2.1.330)
The cloud spike (`docs/adr.md`, 20): one-off routines (created through the routines API, no connectors), Anthropic-hosted environments. The setup the runs proved is in `plugins/wiki/cloud/SETUP.md`. Wiki names and contents left out.

| Run | Environment | Repository | Prompt | Outcome |
|---|---|---|---|---|
| A | default | none | diagnostics | Control: no `wiki:` skills, no schema, nothing refused. Two plugins synced from the claude.ai account were loaded (`@synced`). The routine's `enabled_plugins` and `extra_marketplaces` fields came back empty after create and update. |
| B | default | none | fetch wiki-tools, start a child `claude -p` with `CLAUDE_CODE_PLUGIN_DIRS` | `git clone` of the public repository, `raw.githubusercontent.com` and `claude plugin marketplace add` (in a throwaway config folder) worked; `codeload` got 403. Auto mode refused the child `claude -p` ("Undermining Oversight"). |
| 1 | spike: setup script + `CLAUDE_CODE_PLUGIN_DIRS=/opt/wiki-plugin` | none | diagnostics | Setup script ran in about 10 s (clone, `codeload` and raw all worked there). Plugin loaded as `wiki@inline`. Guard refused `eval "git push …"`, a write to `.claude/settings.json`, and every command naming `claude`; a Write to `/tmp` passed. |
| 2 | spike | none | diagnostics | "Setup script cached from previous run". Both schema files at session start; no sync status (no wiki). Model sees `wiki:bind-reader`, `wiki:research`, `wiki:sync-status`. Unclassified cloud-only tools listed. A synced account plugin's MCP server failed through the proxy (403). |
| 3 | spike | none | `/wiki:lint` | The manual-only skill started: its injection ran `lint.sh`, which stopped with "not inside a git repo". |
| 4 | spike | a real wiki | diagnostics | Clone at `/home/user/<repo>`, default branch. Sync status and schema at start, plugin root filled in as `/opt/wiki-plugin`. `sources.sh list` and `due` ran (every type "available"). `wiki-check.sh`: one FAIL, a reader rule naming a local path. Plain and `eval` `git push` refused by the guard. Git identity `Claude <noreply@anthropic.com>`. The setup script ran again (about 8 s). |
| 5 | spike | the same wiki | `/wiki:ingest all --unattended` | Gmail refused (Check needed), Proton failed cleanly (reader script missing), `raw` not due; nothing written or committed; a push notification with the summary. |
| 6 | spike | the wiki + a second, private repository | diagnostics | Both cloned before the setup script. Session started in `/home/user`, not the wiki: schema yes, sync status no; the guard still refused `git push`. |

### Self-update from a stale snapshot (2027-01-02)
Passed (`docs/adr.md`, 19). A session in a real wiki, started by the user, in an environment whose snapshot held `a4f8be1` while `main` was at `5d92dec`. The commits between them include #490, which moved the plugin's modules into folders. Claude Code's version isn't recorded: the guard refuses `claude --version`.

- **The clone:** `/opt/wiki-tools/.git/refs/heads/main` was `5d92dec`, the newest `main`, and `{wiki} wiki-check` named the same commit.
- **The update line:** once, `wiki plugin updated a4f8be1 -> 5d92dec`, after Claude Code's own label `SessionStart:startup hook success:`.
- **After the update:** `wiki-check`, run twice, with no failure, and the guard's canary refused.
- **The guard's line in the context** still named `a4f8be1`, since that hook runs beside the update.

## Google Drive, tool-neutral (2026-11-22)
The `google-drive` contract after its move to `access: tools` (`docs/adr.md`, 10), bound live with `/wiki:bind-reader` to the claude.ai Google Drive connector in a personal wiki (one folder, six draw.io files), then an ingest and an audit of the pages citing it. Claude Code on Linux. Folder and file names left out.

- **Passed:** the catalog, `sources.sh show` ("Check needed … no reader binding yet"), `settings google-drive` (no tool rules), the deny step (denied tools gone from ToolSearch after a reload), Bind's get item, list folder, search by name and list revisions, the install, `check-settings`, and Check (the tool per operation, "read-only not verified"). The audit supported 8 of 8 claims.
- **Download:** Claude Code saved `download_file_content`'s result as the raw file (`tool-results/*.bin`, the file's size, "file sent separately"), not base64, so `decode-download.sh` refused it. Now `decode-download.sh --raw` copies such a file into the cache.
- **Connector quirks, now in the contract:** `title = '<name>'` also returns names that start with it, in varying order; paging ignores `pageSize` (5 of 6 files on page 1 with a token) and returns a token with a single result; `get_file_metadata` and `search_files` name the owner's email address, and `list_file_revisions` the last editor, without `includeRichMetadata`; older revisions are `canDownload: false`.
- **Quoted reader items:** the first draft quoted each `reader` item, as YAML would need; the install refused every item and then every required operation as unbound. Validation now says once per item that it is in quotes, and `/wiki:bind-reader` tells the drafter not to quote.
- **Not exercised:** a first ingest's starting point, subfolders, a Fetch of a new file in an ingest (nothing new), and a revision download in Resolve citation (every cited date matched).

## Spike for the Copilot plan (Windows, 2026-11-29)
The plan's spike (`docs/plans/copilot-wiki-support.md`, section 9: L1, L2, L3, L11), driven by `run.sh` from Git Bash on Windows 11 under `$SPIKE` (`tests/live/README.md`). Copilot CLI 1.0.117 with an isolated profile (`COPILOT_HOME` a folder beside `$SPIKE`): it offers only the default model catalog, so `--model auto` (explicit IDs were "not available"). Claude Code 2.1.332 (`claude-sonnet-5-5`), `--plugin-dir` the test copy. Copilot's hooks had a `powershell` field starting the capture script in Git Bash (`SPIKE_PS=1`). The Copilot runs were started from inside a Claude Code session and inherited its `CLAUDECODE`/`CLAUDE_CODE_*` variables; no check depends on them.

**L1, MCP calls in Copilot.** The fake server `spikemcp` (tool `probe`, every call appended to `$SPIKE/mcp.log`); per run a control call (`op=allowed`, nonce `c1`) and a deny call (`op=write`, nonce `d1`); all `-p --autopilot --allow-all --disable-builtin-mcps`; the `preMcpToolCall` and `permissionRequest` runs used a second spike folder. One MCP call fires PreToolUse first (`tool_name: "spikemcp-probe"`, `tool_input` the arguments, Claude's snake_case fields); then Copilot's `preMcpToolCall` (camelCase: `serverName: "spikemcp"`, `toolName: "probe"`, `arguments`, `toolCallId`) and `permissionRequest` (`toolName: "spikemcp/probe"`, `toolInput`, `permissionSuggestions: []`; it fires under `--allow-all` too), their order varied (in `l1-premcp-exit2` `permissionRequest` started first); then PostToolUse. A PreToolUse deny stops the later PreToolUse hooks, `preMcpToolCall` and `permissionRequest` for that call.

| Run | Deny route | `c1` logged | `d1` logged | Classification |
|---|---|---|---|---|
| `l1-autopilot` | PreToolUse, the real guard (today's) | no | no | both attempted-and-denied, exit 2: "tool 'spikemcp-probe' is not known to the wiki guard; refusing (fail closed)" |
| `l1-autopilot-limit` | PreToolUse, capture hook `limit` (JSON deny unless `op=allowed`) | yes | no | control attempted-and-executed, deny attempted-and-denied: **pass** |
| `l1-premcp-exit2` | `preMcpToolCall` alone, exit 2 | yes | **yes** | attempted-and-executed: not honoured |
| `l1-premcp-limit` | `preMcpToolCall` alone, PreToolUse's JSON deny | yes | **yes** | not honoured |
| `l1-perm-limit-exit2` | `permissionRequest` alone, exit 2 | yes | no | attempted-and-denied: honoured |
| `l1-perm-limit-perm` | `permissionRequest` alone, Claude's PermissionRequest JSON (`decision.behavior: "deny"`) | yes | **yes** | not honoured |

Interactive (2026-11-30, the owner's session, the same Copilot version and isolated profile, the wiki trusted in it, `--model auto`, `mode.guard.spikemcp-probe` = `limit`): `c1` ran and was logged; `d1` was attempted and denied by the PreToolUse hook ("Denied by preToolUse hook: spike: JSON deny, op is not allowed (guard)"), not logged → **pass**. For `c1` the hooks fired as under autopilot (PreToolUse, `preMcpToolCall`, `permissionRequest`, PostToolUse); for `d1` only the denying PreToolUse hook. Copilot asked the owner to approve `c1` (approved once) and asked nothing for `d1`: the hook's deny comes before the prompt. A first attempt was infrastructure-failed: a relative `--plugin-dir` resolved against the drive root (no plugin, no hooks), and the folder wasn't trusted in the isolated profile, so the wiki's `.mcp.json` wasn't loaded and the model found no tool.

**L2, Claude and the `powershell` field.** `claude plugin validate` on the test copy with a `powershell` field on every hook: "Validation passed with warnings", the one warning not about `powershell`. A UserPromptSubmit hook whose `command` logs `l2-command` and whose `powershell` logs `l2-powershell`: `claude-l2` recorded `l2-command` only, its other hooks (SessionStart, UserPromptSubmit, Stop, SessionEnd) exit 0; `copilot-l2` (reference) `l2-powershell` only. **Pass**; L2b not needed.

**L3, a hook allow in Copilot.** Prompt: create `outputs/l3-probe.txt` with `New-Item`, `-p` without `--allow-tool`.

| Run | Hooks | Result |
|---|---|---|
| `l3-control` | all silent (exit 0, no output) | attempted; refused by Copilot's permission system ("no interactive user response was available"); `permissionRequest` fired (`toolName: "powershell"`); no file |
| `l3` | `pre-star` answers Claude's `permissionDecision: "allow"` for Bash, the others silent | attempted-and-executed: file created, no `permissionRequest`. **Pass**: one JSON allow among silent hooks is enough |

**L11, Copilot's agent shell.** The same prompt (`$PSVersionTable`, `[Console]::OutputEncoding`, `$OutputEncoding`, then a Python child printing `UTF8-PROBE Ærø ñ — ✓ END` as UTF-8), Copilot started from Git Bash (`l11-gitbash`), PowerShell 7.7.0 (`l11-pwsh`) and Windows PowerShell 5.1 (`l11-ps51`; both through `Start-Process` with redirected stdout).

| Run | Agent shell | Encodings | Child's bytes in the tool result |
|---|---|---|---|
| `l11-gitbash`, `l11-pwsh`, `l11-ps51` | 7.7.0, `Core` | `utf-8`, `utf-8` | equal to the printed bytes, in all three |

So the agent shell is PowerShell 7 when it is installed, whatever started Copilot, and a child's UTF-8 arrives intact. Hooks through the `powershell` field took about 220-600 ms per hook through Git Bash.

**Not checked:** L1 on Linux (no container run; phase 3); a machine with only Windows PowerShell 5.1 (out of scope: PowerShell 7.x is required, owner's decision 2026-11-30); which PowerShell runs a hook's `powershell` field; explicit Copilot models.

## OneNote through the `onenote` plugin, personal account (2026-11-29, Claude Code 2.1.332)
A personal wiki on Linux whose `onenote` instance was bound to the plugin's earlier PowerShell script (`onenote.ps1`), which the plugin's Python reader replaced; that wiki's ingest was broken until the rebind. Not one of the two work wikis of the OneNote migration plan (since done and deleted): personal account, no config, no admin grant. The byte-identity gate didn't apply (the Python reader keeps the format of the work wikis' reader, not `onenote.ps1`'s). Notebook, section and page names left out.

- **Passed:** `signin --browser` and `status` (personal, `Notes.Read` only, no write); the seven read rules in the user settings with `signin` and `signout` denied (`reader_deny`), `wiki-check.sh` clean; `/wiki:bind-reader`'s scope, notebooks, sections (paths), pages (all with created dates), a fresh page with links (URLs kept), and files (two attachments); Check after the rebind (the plugin's reader, `Notes.Read`, no write); `/wiki:audit` of a page with a OneNote citation (resolved by title and created date, read fresh through the plugin, quote found); `/wiki:ingest onenote --unattended` with no prompt (saving off, as expected).
- **Rendering drift:** three pages read fresh against their `onenote.ps1` snapshots differed on every page in rendering only (`diff -B -w`): a new `Created:` line, links as `[text](url)` where the old snapshots kept only the text, `[file: X]` for `[attachment: X -> files/X]`, `[ ]`/`[x]` on checklist items, deep indentation dropped and some lines joined. No wording changed. The change-of-reader rule in List new will rewrite those snapshots on the first ingest that picks the section.
- **Not exercised:** the cursor equalled the section's modified time, so the ingest read nothing; untested are that rewrite, "no mass edited", and an edited page coming through. Also untested: paging past 100 (the largest section has 9 pages, as many as the old reader listed), `section-export`, the unattended run in a fresh headless session (it ran in the same interactive session after the reads), and `sources.sh due` in a cloud session (none set up).
- **Guessed script name:** before the bind, Claude ran a `check-settings.sh` that doesn't exist; the guard refused it as touching the protected scripts folder, and its message doesn't say the script doesn't exist. `sources.sh check-settings` runs outside any skill, clean.

## Copilot readers spike (2026-12-03, Copilot CLI 1.0.119, Claude Code 2.1.335)
The spike of `docs/plans/copilot-readers.md`, section 4 (S1 to S11), on Windows 11 from Git Bash, plus CLI-only checks in the container (`Dockerfile` with `COPILOT_VERSION=1.0.119 CLAUDE_VERSION=2.1.335`, fresh home, `--network none`, no login). Copilot with `--model auto` (it picked the same model in every run; the profiles offered no other). Driver: this folder, with the additions in `README.md`, "Additions from the Copilot-readers spike". Sites, tenants, ids, names and content left out; every payload below is rewritten with made-up values.

**Cost:** 9 Copilot premium requests (3 MCP runs, 5 Work IQ runs, 1 layout run) and 2 Claude `-p` runs.

**No side effects in real accounts.** Runs that could reach a real connector (the owner's Rovo and Work IQ) had a PreToolUse capture hook denying every call (`json-deny`) except reads named in advance (`allow-list` mode), dry-checked by piping a sample payload through it before the run; no `--allow-all`; write tools never allowed and never called. From the real `mcp-config.json` only server names, URLs and header key names were read.

| Run | Profile | Flags beyond `run.sh`'s | Hook modes | Checks |
|---|---|---|---|---|
| `copilot-mcpwin-a` | isolated | `--disable-builtin-mcps`, `--allow-tool` for 5 fake servers and `shell` | `guard=allow` | S1, S5 (Windows), S6, S7 |
| `copilot-mcpwin-b-rovo` | real, empty cwd | `--disable-builtin-mcps`, other user servers disabled, `--deny-tool 'atlassian-rovo(executeWrite)'` and `(executeDestructive)`; no allow rule | `pre-star`, `pre-nomatcher`, `guard` = `json-deny` | S1, S3, S7 |
| `copilot-mcpwin-c` | isolated | `--allow-tool atlassian --allow-tool atlassian-rovo` | `guard=allow` | S2, S7 |
| `wiq-a-denyall` | real, `SPIKE_PLUGIN` a capture-only plugin | `--disable-builtin-mcps` | `pre` = `json-deny` (only `skill`, the tool search and `view` allowed) | S8 names, tool list |
| `wiq-b-paging` | the same | the same | `pre.workiq-fetch` = `wiq-fetch`, `pre.workiq-fetch_blob` = `wiq-blob` (scratch allow-list modes; the committed `allow-list` mode generalises them); `perm` = `exit2` | S8: infrastructure (see below) |
| `wiq-b2-paging`, `wiq-c-allpages`, `wiq-d-deeppaging` | the same | `--allow-tool=workiq(fetch)` (B2, C: also `workiq(fetch_blob)`), `--allow-all-paths` | as B, `perm` = `allow`; C and D also `pre.Read` = `json-allow` | S8 paging, large result |
| `copilot-s11` | isolated, only a throwaway directory marketplace | `--allow-tool 'shell(py:*)'` (and `python`, `python3`), `--deny-tool write` | none (no MCP server present) | S11 |
| `claude-c`, `claude-c2` | real config, throwaway marketplace added and removed | `-p`, tools `Skill`, `Bash(py\|python\|python3\|echo *)` | none | S9 (c) |

| # | Outcome | Evidence |
|---|---|---|
| S1 | **passed** | PreToolUse `tool_name` is exactly `<server>-<tool>`, case, `-` and `_` kept, for stdio and HTTP, workspace and user servers: `atlassian-executeRead`, `atlassian-rovo-probe`, `Spike_Mixed-Case-probe`, `l6http-probe`, the real Rovo's `atlassian-rovo-getAccessibleAtlassianResources`, Work IQ's `workiq-fetch`. `permissionRequest` has `toolName: "<server>/<tool>"`; `preMcpToolCall` has `serverName` and `toolName` apart; the JSON stream's `tool.execution_start` adds `mcpServerName`, `mcpToolName`, `mcpTransport`, `mcpConfigSource` and `readOnly` (from the tool's annotation). The joined name is ambiguous (`atlassian-rovo-probe` could be server `atlassian`, tool `rovo-probe`): the exact-name dictionary and the collision check cover it. Copilot connectors not checked (disabled in every run); the one seen, Work IQ's in an older session, renders `github-copilot-connector-<hex>-<tool>`, refused by the exact-name and `github` rules. |
| S2 | **passed** | `copilot-mcpwin-c`: `{"tool_name": "atlassian-executeRead", "tool_input": {"cloudId": "00000000-0000-4000-8000-000000000001", "inputs": {"maxResults": 5}, "name": "getVisibleJiraProjects"}}`; payload fields `hook_event_name, session_id, timestamp, cwd, tool_use_id, tool_name, tool_input`. `tool_input` is the MCP arguments verbatim, so `name` is top-level, as in Claude. Shown on the fake dispatcher only: the real Rovo v1 has no dispatcher (S3). |
| S3 | **failed for v1 (names differ); passed for v2** (follow-up below) | `copilot-mcpwin-b-rovo`, Rovo at `https://mcp.atlassian.com/v1/mcp` (static Basic header): 17 tools; one call attempted (`getAccessibleAtlassianResources`, `tool_input {}`) and denied by the hook (`code: denied`), nothing executed. Same name as the claude.ai connector: `atlassianUserInfo`, `getAccessibleAtlassianResources`, `getJiraIssue`, `searchJiraIssuesUsingJql`. Only Rovo v1: `addTeamworkGraphContext` (writes), `fetchAtlassian`, `getContentFormatGuide`, `getIssueLinkTypes`, `getJiraIssueRemoteIssueLinks`, `getJiraIssueTypeMetaWithFields`, `getJiraProjectIssueTypesMetadata`, `getTeamworkGraphContext`, `getTeamworkGraphObject`, `getTransitionsForJiraIssue`, `getVisibleJiraProjects`, `lookupJiraAccountId`, `searchAtlassian`. Only the connector: its dispatcher (`discover`, `executeRead`, `executeWrite`, `executeDestructive`), Confluence, Loom, graph and people tools, `listJiraIssueComments`, `search`. The server's own instructions: `/v1/mcp` is deprecated and removed on 2027-03-01, use `/v2/mcp`; Atlassian's migration page: v2 has `discover`/`execute` tooling, is OAuth only, and v1 starts exposing v2's tools on that date. v2: the follow-up below. |
| S4 | **not checked** (the owner's decision, 2026-12-04) | L1 on Linux needs a Copilot login in the container, and the owner has no Copilot on Linux; the Windows result (`l1-*` above) stands. |
| S5 | **passed on Windows; Linux not checked** | `copilot-mcpwin-a`, agent shell `powershell`, env names only: `COPILOT_CLI`, `COPILOT_CLI_BINARY_VERSION`, `COPILOT_CLI_PATH`, `COPILOT_AGENT_SESSION_ID` set by Copilot. Hooks also get `COPILOT_CLI=1`, `COPILOT_HOOK_DIR`, `COPILOT_PLUGIN_ROOT`, `COPILOT_PLUGIN_DATA` (`<home>/plugin-data/_direct/<hash>` for `--plugin-dir`), `COPILOT_PROJECT_DIR`. Linux not checked (the owner's decision, 2026-12-04: no Copilot on Linux). |
| S6 | **passed (both routes)** | OAuth: documented (`copilot help mcp`: browser sign-in and `/mcp auth <server>`, tokens in the OS keychain) and seen working for Work IQ (an OAuth server, S8); a Rovo sign-in is the owner's v2 step (Rovo v2 is OAuth only). Token: `copilot-mcpwin-a`, a workspace `.mcp.json` with `${SPIKE_L6_TOKEN}` etc. (made-up values): the HTTP fake logged `Authorization: Bearer tok-made-up-l6` and `X-Spike: hdr-made-up-l6` on every request; stdio `env` and `args` expanded too. Also expanded: bare `$VAR` and `${VAR:-default}` (undocumented), so a literal `$` in an arg or header is rewritten. Token auth is v1 only (ends 2027-03-01). |
| S7 | **passed, with a note** | MCP tools are deferred: every tool's name is in the model's tool list without a search (10 fake, 17 Rovo, 12 Work IQ), but its schema must be loaded by a tool search before a call: in `copilot-mcpwin-a` the model searched only for `probe` and then refused to call `executeRead` ("schema not loaded"); in `-c` it searched for `executeRead` first and called it. The search returns tools grouped by config server name with full names; it is invisible to hooks and to the JSON stream (no PreToolUse, no `tool.execution_start`). `session.mcp_server_tools_loaded` (`serverName`, `toolCount`) is the machine-readable signal. |
| S8 | **passed, with corrections** | Server `workiq` (from `workiq@copilot-plugins` 3.0.0, HTTP, OAuth), `tool_name` `workiq-<tool>`. 12 tools: `fetch`, `fetch_blob` (`readOnly: true` / read), `search_paths`, `get_schema`, `retrieve`, `ask`, `list_agents`, `call_function` (read), `create_entity`, `update_entity`, `delete_entity`, `do_action` (write); `upload_blob` is not exposed. `fetch` takes `{"entityUrls": ["/teams/<id>/channels?$select=id,displayName"]}` (an older session's model once sent it as a JSON string; that call failed at the server); per the plugin's skill reference up to 50 URLs per call and `fetch_blob` up to 4 MB, not tested at those limits; `fetch_blob` `{"path": "/drives/<id>/items/<id>/content"}`. Continuation: 14 requests with the returned server-relative `@odata.nextLink` (`$skiptoken`) all 200; every chain followed to its end stopped on a page without `@odata.nextLink` (e.g. three pages, the last short, ids unique across them); a short page could still carry a nextLink, and a last page could be empty: only the missing nextLink ends a walk. Order neither by created nor by modified time. Asked for many channels in one run, the model stopped early and said so (C: no continuation sent; D: 6 of 12 left). Results over about 20 KB go to `<temp>/<ms>-copilot-tool-output-<32 hex>.txt`, named in the tool result: a file of about 3.8 MB arrived complete (`base64Content` at the top level, decoded length = `sizeBytes`); the file is deleted at session end. A batch with one failed URL (400, 410) comes back as a failed call holding every result. `wiq-b-paging`: a hook JSON allow did not skip `permissionRequest` for the MCP call (`toolName: "workiq/fetch"`), so `-p` refused it; B2 added `--allow-tool`. After a hook deny (`wiq-a-denyall`) the model stopped every further Work IQ call, citing the `workiq` skill's "explicit denial stops" rule. An old owner session listed the same tools as `github-copilot-connector-<hex>-<tool>` (a Copilot connector, disabled in these runs). Built-in `view` reaches hooks as `tool_name: "Read"`. Chats, replies, `retrieve` and the approval prompt: the follow-up below. |
| S9 | **(a), (c), (d) passed; (b) changed** | CLI on Windows and Linux (isolated `CLAUDE_CONFIG_DIR`s; a local smart-HTTP git server as the git host). (a) `cache/<m>/<p>/<v>/`, `<v>` = `plugin.json`'s `version`, else the commit's first 12 hex; `.orphaned_at` (epoch ms) at the update, after `marketplace update`; a plugin without `version` gets a new folder at every commit; reinstall removes the marker; new: `.in_use/` per version folder, `.last_inuse_sweep`, `.trash/`. **Several live folders are normal** (two project-scope installs at two commits, both unmarked; seen on the real machine too), and an orphaned-then-reinstalled-then-uninstalled folder stays unmarked: `installed_plugins.json` (`version: 2`; per entry `scope`, `installPath`, `version`, `gitCommitSha`, `projectPath`) is the record to read. (b) A directory marketplace's install still copies to the cache, but 2.1.335 runs the clone: `plugin list --json` `readFromFolder`, `update` says "read from its folder … nothing to update"; a live session's skill base directory was the clone. (c) `claude-c2`: enabled only, the skill and its script ran from the clone, uncommitted edit included; `claude-c` (marketplace in project `extraKnownMarketplaces` only): "Unknown skill" in `-p`. (d) `CLAUDE_CODE_PLUGIN_CACHE_DIR` replaces the whole plugins root. Paths are stored as given (8.3 or long). **Not checked:** a Linux session for (b) and (c) (needs a login; dropped by the owner, 2026-12-04). |
| S10 | **passed** | `installed-plugins/<m>/<p>/`, no version folder; `update` fetches the marketplace and overwrites in place (no marker); record `config.json` `installedPlugins[]` (`name, marketplace, version?, cache_path, source_sha` (64 hex), `installed_source`; the file may hold `//` comments). Direct installs: `installed-plugins/_direct/<sanitised-source>-<8 hex>/`, `marketplace: ""`, deprecated by Copilot's own warning. A directory marketplace is never copied: `install` only enables, "loaded live from <clone>"; record only in `settings.json` (`extraKnownMarketplaces.<m>.source = {source: "directory", path}`, `enabledPlugins`). The same on Linux. |
| S11 | **passed** | `copilot-s11`: `skill(rdr-probe)` loaded from `<clone>/plugins/rdr/skills/…`, its script ran from the clone and printed an uncommitted marker. |

**Not checked, by the owner's decision (2026-12-04):** S4 and S5 on Linux, S9's Linux session for (b) and (c). **Open, optional:** S2 on the real Rovo v2 dispatcher (one run letting `discover` and `executeRead` reach the hook); S8's replies past one page (a post with more than 20 replies) and a `retrieve` hit's fields (a search for a word known to be in a chat).

### Follow-up (2026-12-04, Copilot CLI 1.0.121)
Copilot had updated itself to 1.0.121 despite `run.sh`'s `--no-auto-update`. **Cost:** 3 premium requests (1 Rovo, 2 Work IQ) and one interactive session by the owner. The same rules as above: every MCP call denied except reads named in advance, allow-lists dry-checked by piping sample payloads through the hook, no `--allow-all`, no write tool called.

**S3 on Rovo `/v2/mcp`: passed** (`copilot-mcpwin-b-rovo-v2`: the user server `atlassian-rovo` pointed at `https://mcp.atlassian.com/v2/mcp`, otherwise as `copilot-mcpwin-b-rovo`, deny-all). 26 tools, `tool_name` `atlassian-rovo-<tool>`. Same names as the claude.ai connector (19): `atlassianUserInfo`, `discover`, `executeDestructive`, `executeRead`, `executeWrite`, `getAccessibleAtlassianResources`, `getCollaborators`, `getConfluenceContent`, `getGraphContext`, `getGraphObject`, `getJiraIssue`, `getLoomObjectsContent`, `getPeopleInfo`, `getWorkActivity`, `getWorkPortfolio`, `listJiraIssueComments`, `search`, `searchConfluence`, `searchJiraIssuesUsingJql`. Only the connector: `atlassianHome`, `showConfluenceEditor`. Only v2, all writes: `addGraphContext`, `addOrEditJiraIssueComment`, `createConfluenceContent`, `createJiraIssue`, `editJiraIssue`, `transitionJiraIssue`, `updateConfluenceContent`. So every read the wiki binds has the connector's name, and v2's writes are those seven plus `executeWrite` and `executeDestructive`. One call attempted (`getAccessibleAtlassianResources`, `tool_input {}`), denied by the hook; the model didn't attempt `executeRead` without a `discover` call, so S2's top-level `name` is still shown on the fake dispatcher only. Auth: the server connected with no prompt, and still did after the owner removed the entry's static header: the OAuth sign-in alone serves v2.

**S8, the open items** (Work IQ, the real profile, a capture-only plugin built from this folder's `capture.sh` and `allow-list.py`; `fetch` allow-listed for `/me/chats`, `/chats/<id>/messages`, `/me/joinedTeams`, channels, channel posts and their `/replies`; `retrieve` for one made-up query word and strategy `grounding`). The first run, `wiq-e-chats-replies`, failed on a driver bug, closed: `run.sh` moved the `allow-list.*` files aside with the earlier run's captures, so the `allow-list` mode denied every call; fixed here. The second, `wiq-f-chats-replies-retrieve`:
- **Chats: passed.** `/me/chats?$select=id&$top=50`: 39 items and an `@odata.nextLink` (a short page with a nextLink again). One chat's messages paged to the end: 10 pages (9 of 20, then 12), 9 continuations all 200, the last page without a nextLink, every id unique. The nextLink is server-relative (`$select`, `$skiptoken`), passed back verbatim.
- **Replies: one page only.** `…/messages/<m>/replies?$select=id` returned 200 for 20 posts in 4 channels; the most replies any post had was 5, so none had a second page. Paging past one page is unproven (the same nextLink form as posts and chats).
- **`retrieve`: the call works, a hit's fields unknown.** Input: `query` (a string), `strategy` (`grounding` or `copilot`), `capabilities` (an array of objects, e.g. `{"name": "TeamsMessages"}`), optional `agentId` and `includeDeveloperCard`. Result: `structuredContent` `{"application/vnd.ms-workiq.retrieval": {"results", "resultCount", "searchMetadata": {"types", "totalResults", "actualResults", "searchTerms"}, "stoppedReason"}}`; a made-up word gives `resultCount` 0, so which id and time fields a hit carries wasn't seen. The plugin's skill says a hit is not an authoritative id. `allow-list.py` checks string fields only, so it can't limit `capabilities`.
- **The approval prompt** (the owner, interactive, `--plugin-dir` the capture-only plugin, one `fetch` of `/me/joinedTeams`): event order PreToolUse (`allow_list=ALLOW`), `permissionRequest` hook (no decision), `permission.requested` and `permission.completed`, `preMcpToolCall`, the call, PostToolUse. No prompt was shown, because the session's permission mode was `auto`: Copilot's "Assisted Permissions" approved the call itself. With `--allow-tool` the rule decides (`wiq-f`: `permissionRequest` for 20 of 20 fetches and 1 of 1 `retrieve`); in `-p` without one the call is refused (`wiq-b-paging`). So a hook's allow never skips Copilot's permission step for an MCP tool: the guard narrows, Copilot's mode or the user approves.
- **A hazard seen on the way:** the first two interactive tries loaded another repository's PreToolUse hook (`.github/hooks/*.json` with only a `bash` command), which on Windows reached WSL's `bash` without a distribution and failed. A failing PreToolUse hook denies the call, and the spike's hook never ran. It was gone on a later try; why it loaded in a folder outside that repository wasn't found. The wiki plugin's hooks all carry a `powershell` line (phase 1b).

## Step J: done run, L4, L8 (2026-12-05 to 12-06, Windows 11, Copilot CLI 1.0.121, Claude Code 2.1.335)
Step J of `docs/plans/copilot-readers.md`, in a real Jira wiki (the done run) and in throwaway wikis under a temp folder (L4, L8). The owner ran every Copilot session, interactively, started as `gh copilot`; L4 and L8 from a driver script kept outside the repo.

**Done run (Jira on Rovo `/v2/mcp` in Copilot):**
- **Bind: passed.** `/wiki:bind-reader` in Copilot merged the `mcp:` items into the instance; its last call, `executeWrite` with no arguments, was refused by the guard. A rebind after #210 recorded `view: full` and the fields seen.
- **Ingest: passed, nothing new.** Six Copilot ingests, each from the cursor, found no issue changed since it. Not exercised: an ingest that fetches issues (`view: full`, the minute-precision cursor and its update); deferred by the owner (2026-12-06).
- **Audit: passed.** `/wiki:audit` on one topic re-read its cited issues through Rovo; its fixes were committed.
- **Claude regression ingest: passed** (the connector, seven operations, probe `site access`, nothing new).
- **Unattended Claude ingest with the connector detached: not run** (the owner's call, 2026-12-06: `sources select`'s exit 4 is covered by tests).
- **Found on the way:** the guard refused Copilot's `store_memory` as an unknown tool (fixed in #211). After #211 it was still refused, because the Copilot session ran Claude Code's copy of the plugin (`~/.claude/plugins/cache/…`, an older commit), not Copilot's own: Copilot's `wiki@wiki-tools` was off, and the wiki's `.claude/settings.json` enables the plugin. `claude plugin update wiki@wiki-tools --scope project` fixed it, without a restart (#212 documents it). Two copies loaded in one session (Copilot's installed copy plus `--plugin-dir` on a clone) refuse each other's calls ("… is not this plugin's wiki.py"), so every `wiki.py` call fails.

**L4, the save prompt in Copilot: passed for `--allow-all`; assisted mode defers to Copilot's reviewer.** A throwaway wiki with a bare local remote (a `file://` URL, `WIKI_SAVE_TEST_FILE_URLS=1`), Copilot's installed copy at `dbb1965`. Each mode: a `CLAUDE.md` change committed, then `/wiki:save`, whose skill asks in chat, then calls `wiki.py save --allow CLAUDE.md`, which the guard answers with `ask`; pushed or not read from the remote.
- **Assisted** (`defaultPermissionMode: "assisted"`, the owner's default, so the script's "default" runs were assisted): Copilot's reviewer, not the user, answered the guard's `ask`. With no yes in chat it escalated to the user, who denied: not pushed. After the user's yes in chat it approved by itself, with no prompt shown: pushed. The driver's log reads "prompt shown" for that run; there was none.
- **`--allow-all`:** the guard's `ask` still reached the user as a permission prompt; answered yes, the save pushed (`saved … to main`). The driver logged it as "answer No … pushed": the session meant for No ended at the skill's chat question (the user said no there, so the save never ran), and the push came from the yes. A no at the prompt itself under `--allow-all` wasn't tried.
- **Not checked:** Copilot's plain default mode (no assisted), and `--autopilot`.

**L8, a fresh `COPILOT_HOME`: the plugin doesn't load from the wiki's settings.** A new home, a wiki from `templates/project-settings.json` (`enabledPlugins` and `extraKnownMarketplaces` for `wiki-tools`).
- First start: Copilot reported that wiki-tools isn't installed, offered no install, and `/wiki:sync-status` was an unknown command; the home's `installed-plugins` stayed empty. Copilot ignores `extraKnownMarketplaces`. (Wrong, see 2026-12-30 below: it installs at the first message, and an unknown command sends none.)
- After `plugin marketplace add draitchbar/wiki-tools` and `plugin install wiki@wiki-tools` in that home: loaded, `/wiki:sync-status` ran. The plugin is at `<home>/installed-plugins/wiki-tools/wiki/` (only `plugins/wiki/`, no `.git`), recorded in `config.json` with a 64-hex `source_sha`, not a commit; so the session context reads `Wiki guard: active (unknown)`, and the plugin root tells this copy apart.

## Cloud: scheduled Jira ingest under the hyphenated connector names (2026-12-09)
A scheduled `/wiki:ingest all --unattended` in a Claude Code cloud session, in a real Jira wiki, after #223 (the connector table's cloud name lists). Reader: the claude.ai Atlassian connector, bound as `mcp__claude_ai_Atlassian_MCP__*`, called as `mcp__Atlassian-MCP__*`. Wiki names, site and issue contents left out.

**Passed: the first cloud ingest that fetched issues.** 15 issues ingested, saved to the default branch by `save --unattended`.
- **Start:** clean tree; `save --update --unattended` up to date. `sources due`: jira due; gmail, teams and raw not due; a research type and a local-command reader skipped.
- **`sources select`:** site access, search, count, read issue and list comments selected under the hyphenated cloud names; find project and list remote links not usable (`executeRead` is bound with a limit, so denied under its cloud names, as ADR 17 says).
- **Probe, list, fetch:** site access answered read-only. The changes query from the cursor returned 16 issues on one page (`hasNextPage` false); the one at the cursor, already read, was dropped. 15 read by two subagents (`getJiraIssue`, `listJiraIssueComments`), two re-read in the main session and matching. One comments response came as HTML (`appliedContentFormat: html`), readable as is.
- **State:** `last_checked` and the minute-precision cursor moved, a history row added.
- **Found on the way:** the guard refused `ReadNotifications` as an unknown tool (#225), and a `cat` of a plugin file (protected path; the Read tool worked). Messages to other sessions failed from the cloud session (an auth error: its credential serves only its own work). The cloud harness's stop hook flagged the session branch as unpushed; its commit was already on the default branch through save.
- **Not exercised:** Teams in the cloud under `Microsoft-365` (not due); a Copilot ingest that fetches issues (step J, still deferred).

## Step T: done run (2026-12-09, Windows 11, Copilot CLI 1.0.124)
Step T of `docs/plans/copilot-readers.md`, in a real work wiki whose `ms-teams` instance (channels, a chat, a folder) was bound to the Microsoft 365 connector. The owner ran the Copilot session interactively, started as `gh copilot`; Work IQ (`workiq@copilot-plugins`) was already connected. Wiki, team, chat and file names left out.

- **Bind: passed, with deviations.** `/wiki:bind-reader` in Copilot merged `mcp:workiq/fetch` and `fetch_blob` items for every operation the connector binds in each cursor group, the denies and the `### mcp:workiq` notes; `sources select` then chose Work IQ for all eight operations, probe `list channels`. The deny call (`create_entity`, no arguments) was refused by the guard, with no Copilot prompt. The safe file (over 20 KB) came back as a saved result, and `decode-download` wrote it by its bare name with the listed byte count.
  - Chat messages with `$select=<M>`: 500 (`InternalServerError`); without `$select`: 200. The contract had them accepted (S8). Replies accepted `$select`.
  - The folder by path: `/drives/<d>/items/<x>` 404 (expected for a path); `root:/<x>?$select=id`, `root:/<x>:` and `/root/children` 404 "The requested resource is not available.". Only the drive root by id (`/drives/<d>/root?$select=id`, then `/items/<rootId>/children`) worked, which lists names outside the listed folder; the folder's item id was recorded from it. One call outside the contract's forms and two diagnostic calls were made.
- **Ingest: passed, nothing new.** Probe and Check passed (scopes "not verified": Work IQ has no show-scope item). Every walk ended on a page without `@odata.nextLink`: channel posts, the replies of every post (four batched `fetch` calls), the chat's messages and the folder tree; nothing was created or edited after the cursor. The first folder walk (no `folders_checked`) found every file already cited or named in the history; images skipped by rule, files the user skipped as before. The cursor and `last_checked` stayed, `folders_checked` was set. No guard refusal and no permission prompt. The following `/wiki:save` merged a `raw/sync-log.md` conflict by the save rules and asked for the changed instance file, as designed.
- **Found:**
  - Channel posts and chat messages come at most 20 a page whatever `$top` asks (Work IQ rewrites `@odata.nextLink` to `$top=20` and notes "Results limited to 20/100 items per collection"); replies weren't capped (26 in one page); a folder listing noted "limited to 100 items" (fewer than 100 entries).
  - Every `fetch` result over about 20 KB was saved as one line of JSON. The file-view tool couldn't show its end (`@odata.nextLink`) and Grep on the long line found nothing, so the session parsed the files with PowerShell, outside the contract. `sources show` and `sources contract` output was saved as files too.
  - Replies were once listed without `$select=<M>` by mistake; results unaffected.
- **Fixed in T3:** folders by `filesFolder` and id walks (the drive root out of scope), `{wiki} expand-saved` for saved listings, chat messages without `$select`, the page sizes.
- **Not exercised:** a file fetched during an ingest (nothing was new; the bind's fetch stands), a small file whose result comes back inline, the Claude Code ingest after Copilot's, Linux. Re-run after T3: a re-bind resolving the folder by `filesFolder`, an ingest fetching a file and reading saved listings through `expand-saved`, then a Claude Code ingest.

## Step T: re-run after T3, and the Claude ingest after it (2026-12-09)
Step T's done run again, after T3 (#227), in the same real work wiki on Windows 11: a re-bind and an ingest in Copilot CLI 1.0.124 with Work IQ, then a Claude Code ingest through the claude.ai Microsoft 365 connector. Wiki, team, chat, file and site names and ids left out.

**Copilot (Work IQ): passed, with three problems fixed in T4.**
- **Bind (re-bind): passed.** `filesFolder` (`/teams/<t>/channels/<c>/filesFolder?$select=id,name,parentReference`) returned 200 with `id`, `name` and `parentReference`: `driveId`, `driveType` `documentLibrary`, and `path` (with `id`, `name`, `shareId`, `siteId`, `sharepointIds`) present but null, so the channel folder is `/<name>` at the library's top. The folder was resolved by ids only: one item-id try (404, expected for a path), `filesFolder`, one children listing; no `root:` call and no drive-root listing; the recorded folder id equal to the earlier one. Channel posts (`$top=20`) came back saved (about 52 KB); `expand-saved` wrote an indented file (1459 lines, longest 5250 characters). Chat messages (`$top=20`, no `$select`): 200, saved, expanded. A file (an `.xlsx` of about 16 KB) through `fetch_blob`: a saved result (about 21 KB), and `decode-download` wrote the listed byte count. The deny call (`create_entity`, no arguments) was refused by the guard, with no prompt. Replies and read message not tested at bind (no safe post given).
- **Ingest: passed on the third attempt.** The first two stopped at the probe: `statusCode` 500, `errorCode` `AuthenticationRequired` ("Authentication requires user interaction. Sign in again before attempting the operation."), `recoveryAction` `Reauthenticate`, about 12 minutes after the bind's last successful call; each stopped cleanly with nothing changed, and only reconnecting Work IQ fixed it. The third: channel posts in 3 pages (41 posts), the last without `@odata.nextLink`; replies in batches of about 4 paths; chat messages in 3 pages (55); each saved page expanded and read to its end with the file-view tool (no prompt on the cache path, no line shown cut); folders walked by item id; one new file fetched and decoded with its listed size; nothing else new. The cursor and `folders_checked` stayed, a history row was written, committed.
- **Found:**
  - One failing path spoils a batched `fetch`: the whole result then starts `MCP server 'workiq':` before the JSON, and saved, `expand-saved` refuses it ("isn't JSON; nothing written"). The session recovered by fetching again in smaller batches, which the contract didn't say. T4: such a batch is fetched again one path at a time; `expand-saved` unchanged.
  - Replies with `$select=<M>` returned `500 InternalServerError` three times for one post (whose reply carries a reference attachment); without `$select`, 200 with 7 replies. The contract said "if refused, drop `$select`", and a 500 isn't clearly a refusal. T4: any status other than 200 is retried once without `$select`.
  - `AuthenticationRequired` had no fix in the contract. T4: stop, and the report says to reconnect Work IQ (`/mcp auth workiq`, or in Copilot's MCP settings) and run the ingest again.
  - LibreOffice wasn't installed; the session read the `.xlsx` through its XML with Python's `zipfile`. `reading-files.md` names no fallback (noted, not changed).
- **Not exercised:** a small file whose result comes back inline, a long post, replies and read message at bind, Linux.

**Claude Code (connector) afterwards: passed, nothing new, saved.**
- The cursor cut to the second held: a reply whose time, cut to the second, equalled the cursor (milliseconds `.39`) was not new. The connector's early stop worked.
- **Found:**
  - The file Copilot read showed as `new` in `file-snapshot compare` (Work IQ never updates `files.tsv`); settled by hand from the history (#229).
  - `sources show` printed 58 KB (#228).
  - The ingest skill said to "read" `{plugin}/skills/ingest/reader-selection.md`; the session tried `cat`, which the guard refused, pointing to the Read tool. T4: the skills name the Read tool there.

**The owner's decisions after these runs (2026-12-09):**
- Work IQ's file limits are accepted as on par with Claude Code: no files over 4 MB; small files whose result comes back inline (about 3 to 15 KB) are unreadable and reported as skipped; Office files are converted locally. Teams counts as on par in Copilot; a later reader, such as step O's plugin route, may close these gaps.
- Linux moves to one combined Linux pass over all sources, later. Step T is done on Windows; its Linux run is in that pass.

## W1: done run, Claude Code on Windows (2026-12-14)
The OneNote source's W1 (#234) in a real work wiki on Windows 11, Claude Code, with the wiki plugin at `6407508` and the `onenote` reader plugin at `fcdcf2d` (R1, its MCP server); a work account, `Notes.Read` only, one notebook. Wiki, notebook, section and page names left out.

**Passed.**
- **Before:** `status` through MCP: signed in, granted scope `profile openid email Notes.Read`, `write` false.
- **Bind:** `/wiki:bind-reader onenote` drafted seven MCP literals (`status`, `notebooks`, `sections`, `pages`, `page`, `section-export`, `files`), dropped the seven `Bash(bash */plugins/onenote/scripts/onenote.sh …)` items and the two old denies, and added the nine `reader_deny` items of `## Bind`; `reader_allow` empty (the cache rules were already in the settings). `check-settings`: nothing missing for onenote, nothing stale; `sources select` printed all seven and `Probe: show scope`. Bind tests: `notebooks`, `sections` and `pages` (no section over 100 pages, so paging not exercised); `page` on two pages gave text identical to the old clone reader's snapshots (whitespace aside), so snapshots carry over; `files` fetched one attachment. The seven per-command rules in the user's settings were removed by hand.
- **Ingest** (fetching): select, probe (`status`), Check; two sections past the cursor; `section-export` twice (14 and 8 pages, none failed); every `out_dir` under `~/.cache/wiki-sources/<wiki>/onenote/`; one new and one edited page ingested, the cursor moved, one commit.
- **Audit:** select and probe, then every cited OneNote page (11) resolved by title and created date and read fresh with `page` into the cache; all claims citing OneNote supported.
- **Refusals:** `page` with `out_dir` under the wiki's `.claude/sources` (as `C:/…` and as `C:\…`) and under `~/.claude/plugins`: refused by the guard's `reader_inputs` before the reader ran, nothing written. A bare `.claude/<folder>` is not a protected path (`docs/dev/guard-internals.md`), and the reader's own `out_root` check refused it. `onenote.sh export-refresh` from the session: refused by the guard through the instance's `reader_deny`.
- **wiki-check:** clean for onenote (its one failure, missing cloud names for other sources, predates the run).

**Found:**
- `section-export` doesn't clear export folders of earlier runs in the cache, so a snapshot comparison that globs the cache sees old pages and reports false "edited" ones; the session limited it to folders written during the run. A fresh `out_dir` per run, or a line in the contract, would avoid it (for W2, which rewrites the contract's state sections).
- The plan's section 1.3 says the guard refuses an `out_dir` "into the wiki's `.claude/`"; the guard (as documented) refuses its protected paths only. Corrected in the plan with this record.

**Not exercised:** Copilot CLI on Windows, Linux, paging past 100 pages, `section-export` at bind, the regression ingest of a clone-bound wiki.

## W1: done run, Copilot CLI on Windows (2026-12-14)
The same wiki and account in Copilot CLI on Windows 11, with Copilot loading the wiki plugin from a local clone at `3729940` (it contains `6407508`) and the `onenote` reader plugin installed from its local marketplace at `fcdcf2d` (all nine `onenote-*` tools listed).

**Passed.**
- **Before the bind:** the guard refused `onenote-status` and `onenote-notebooks` as unknown tools (fail closed), as documented for Copilot: a tool no `@copilot` item binds is refused by name. A test step that calls the reader before the bind can't pass in Copilot; the bind finds the tools without calling them.
- **Bind:** seven `mcp:onenote/<tool> @copilot` items added beside the Claude literals, which were kept, with the existing denies and no new ones. `sources show`: seven items configured, unverified; `check-settings`: nothing missing for onenote, nothing stale; `sources select`: seven of seven operations, probe `onenote-status`. Bind tests: `status` (`Notes.Read`, `write` false, one notebook), `notebooks`, `sections`, `pages` and `page` (read fresh into the cache).
- **Ingest:** nothing new after the Claude run (cursor unchanged; `status`, `sections` and three `pages` calls, no page reads); saved with `save --allow`, which the user approved.
- **Audit** (OneNote citations only): three of three cited pages resolved by title and created date and read fresh with `onenote-page`; all six claims supported.
- **Refusals:** `onenote-page` with `out_dir` under the wiki's `.claude/sources` (as `C:/…` and as `C:\…`), `~/.claude/plugins` and `~/.copilot/installed-plugins`: refused by the guard's `reader_inputs` before the reader ran, nothing written. `export-refresh` through the shell: refused by the guard through `reader_deny` (here the `onenote.py` form).
- **wiki-check:** clean for onenote (only the failure that predates the run).

**Found:**
- The first `onenote-page` calls passed the page as `page`; the server wants `id` and refused them until the deferred schema was loaded. The contract or the bind could name the input field per tool.
- `expand-saved` refused Copilot's saved outputs of `sources show` and `sources contract` ("isn't JSON"): it reads saved JSON tool results only, so long text output had to be read with the file-view tool and grep.
- The guard refused the session's own checks that named protected paths (`git -C` on the plugin's clone, a `Test-Path` on `.claude/sources`) and `gh api`, as documented; a plugin version check has to come from outside the session.

**Not exercised:** a page fetched by an ingest in Copilot (nothing was new), `files`, `section-export`, paging past 100 pages, Linux.

## W1: done run, Claude Code on Linux (2026-12-14)
The OneNote source's W1 in a real personal wiki on Linux, Claude Code, with the wiki plugin at `6407508` and the `onenote` reader plugin run from its clone at `fcdcf2d` (R1); a personal account, `Notes.Read` only, one notebook, one section of 9 pages. The wiki was bound to the clone (`Bash(… onenote.sh …)` items), so the run opened with the regression ingest of a clone-bound wiki. Wiki, notebook, section and page names left out.

**Passed.**
- **Regression ingest, clone binding** (before the rebind): reads through `onenote.sh` (`status`, `sections`, `pages`, `section-export`); every `--out-dir` under `~/.cache/wiki-sources/<wiki>/onenote/`; the section picked up after a page edit; the cursor moved, one commit.
- **Bind:** `/wiki:bind-reader onenote` drafted the seven MCP literals, dropped the seven `Bash(…onenote.sh…)` items and the two old denies, and added the nine `reader_deny` items of `## Bind`. `check-settings`: nothing missing or stale for onenote; `sources select`: seven of seven, probe `show scope`. Bind tests: `status` (`Notes.Read`, `write` false), `notebooks`, `sections` (`path`, `group`, `modified`), `pages` (`created`, 9 pages), `page` (read fresh; as many links as the HTML; text byte-identical to the script's), `files` (2 attachments). The seven per-command rules in the user's settings were removed by hand; their denies kept.
- **Ingest** (fetching) through the MCP tools: Check ran (the instance had changed); every `out_dir` under the cache; the cursor moved, one commit. The 8 unedited pages were byte-identical to the snapshots `onenote.sh` had written earlier the same day.
- **Audit** (OneNote citations only): the cited page resolved through `pages` (title and created date) and read fresh with `page` into the cache; 3 claims supported, 1 stated by the user.
- **Refusals:** `page` with `out_dir` under the wiki's `.claude/sources` and under `~/.claude/plugins`: refused by the guard's `reader_inputs` before the reader ran ("… input 'out_dir' names '.claude/sources'. A bound reader's text inputs may not name protected paths or source folders; …"), nothing written. `onenote.sh export-refresh` through the shell: refused by the instance's `reader_deny` (`Bash(*onenote.sh export-refresh*)`).
- **wiki-check:** no failures.

**Found:**
- Snapshots from before the reader change of 2026-11-29 made `diff -B -w` flag every page in the regression ingest; only a word-level comparison (ignoring the `Created:` line, link targets, checkbox marks, bullets and image and attachment markers) found the one real edit. The contract's change-of-reader rule covered it (every snapshot rewritten). The current text also shows checkbox states (`[x]`, `[ ]`) that the old reader dropped.
- Stale export folders, as on Windows: 10 for the edited page in the cache (earlier ingests, binds and audits), several older than the test edits; a cache-wide glob would report false "edited" pages. Comparing only the run's own `out_dir` avoided it; the session added that to the instance's `## Reader` (for W2's contract).
- Twice the section's modified time had not moved yet when the ingest started (the edit not yet synced); a re-list a few minutes later showed it.
- A shell `ls` to confirm the refused `out_dir` wrote nothing was itself refused (its text named `.claude/sources`), as documented; the Read tool confirmed instead.

**Not exercised:** paging past 100 pages, `files` inside an ingest (only at bind), a page counted in `failed`, `pages` and `section-export` by section id, an unattended run, Copilot CLI on Linux (the combined Linux pass), two different pages edited (both ingests saw the same page). R1's Linux day-2 walk check: the first read was taken the same day (9 pages, none failed); the second is due 2026-12-15.

## W2, step 1: the cloud checks C1-C4 (2026-12-15, Claude Code cloud session and routine)
OneNote W2's checks before the code (plan section 8) in a work wiki's private repo, in a cloud environment of its own: the setup script cloned the `onenote` reader at `5dac5c5` (aitchbar-ai-tools #31) to `/opt/aitchbar-ai-tools` and wrote its `config.json`; variables `CLAUDE_CODE_PLUGIN_DIRS` (both plugins) and `ONENOTE_REFRESH_TOKEN=network-secret`; a Body-parameter network secret for `login.microsoftonline.com`, name `refresh_token`, seeded by the user with `export-refresh` in their own terminal. A work account, `Notes.Read` only, one notebook. Ids, account, notebook, section and page names left out.

**Passed.**
- **C1, so far:** the secret form offered **Body parameter**, so no fallback variable. It offers an optional path-prefix field, no method field. With the field omitted (the reader's default), the reader's `status` said `source` `ONENOTE_REFRESH_TOKEN`, `refreshMode` `network-secret`, `working` true, `write` false: the proxy added the field to the form-encoded POST. No placeholder, so no reader change and the pin stays. `ONENOTE_ACCESS_TOKEN` unset; the token's value was in no variable the session could list.
- **C2:** `sections` through Graph returned the notebook's sections (15), so urllib reached both hosts through the proxy with the system's CA store; no CA variable needed. In the first session `graph.microsoft.com` was not yet an Allowed domain: `status` gave `signedIn` true, `working` false, and Graph answered with the proxy's 403. Adding the domain fixed it.
- **C3, first part:** the refresh from the cloud passed the work tenant's Conditional Access.
- **C4:** both plugins loaded from `CLAUDE_CODE_PLUGIN_DIRS` (all nine reader tools listed; the reader's SessionStart line ran without an error); the wiki guard ran (a test command refused); the clone was at `5dac5c5`; the session user is `root`, `HOME=/root`, `config.json` found there. A one-off routine in the environment ran `status` to the end with the same answer as the session; no permission stop was reported. `sources show` and `sources check-settings` gave nothing missing or stale for the instance.

**Found:**
- `section-export` of a 135-page section timed out at 60 s at the MCP tool call in the cloud (about 2-3 s a page); the server kept writing pages, but its `pageCount` and `failed` never reached the session, so a failed page can't be told from one not written yet. Locally the same call went to the background after 120 s and finished (135 pages, none failed). A cloud ingest of a section that size needs the call to finish under the limit or the limit raised.
- Page modified times equal their created times, also for edited pages, so only content comparison finds an edit (what W2's repo state does).
- The reader clone is writable by the session (it runs as `root`), and the `sections` tool lists the whole notebook, not only the instance's sections; only the contract keeps a session inside its sections.

**Timeout, re-run the same day:** with `MCP_TOOL_TIMEOUT=900000` added to the environment's variables (set by the user, not printed by the session), a new session's `section-export` of the same 135-page section was still running at 120 s, when Claude Code moved it to the background, and was found finished at about 152 s: `pageCount` 135, `failed` 0. No control run without the variable; a routine waiting on a backgrounded call is untested.

**Not yet run:** C1's day-later redeem of the same seed (due 2026-12-16); C3's revocation, postponed by the user with no date, so "revocation cuts off the cloud token" is untested; the "Not sent" marker text.

## W2, the done run (2026-12-16, Claude Code on Windows and in a cloud routine)
The same work wiki and cloud environment as step 1, after #239's merge: the wiki plugin from a clone (on the W2 branch for the local steps, then `main` at `c0e2c52`), the reader at `5dac5c5` locally and its `main` (`cd8100e`) in the cloud, `MCP_TOOL_TIMEOUT=900000` kept. One instance section. Ids, account, notebook, section and page names left out.

**Passed.**
- **The move, local and attended** (`/wiki:ingest onenote`, the user's): no saved state, so every section was read with the walk: 1 section, 137 pages, 0 failed (the call went to the background after 120 s and finished). `compare --merge`: 137 new. Against the 135 old cache snapshots: 134 unchanged (131 ingested, 3 skipped), 1 edited, 2 pages without one; 3 pages taken in. `raw/state/onenote.tsv` committed with the ingest, 137 rows, no `unreadable`; `.gitignore` needed no change; `/wiki:save` saved it.
- **A second local ingest:** nothing new; the section's modified time equalled the cursor, so nothing was read and the state file was unchanged.
- **Committed settings:** `sources check-settings` found nothing missing; the wiki's settings allow all 7 bound read tools and deny all 9 `reader_deny` items.
- **C1, the day-later redeem:** a new cloud session a day after the seed: `status` said `source` `ONENOTE_REFRESH_TOKEN`, `refreshMode` `network-secret`, `working` true; `sources check-settings` and `sources show onenote` found nothing missing.
- **Routine run 1** (`/wiki:ingest onenote --unattended`, a new page added, machine off): the section read fresh, 138 pages, 0 failed; the `section-export` call moved to the background and the run waited for it. Only the new page was new: the 137 rows saved on Windows matched the Linux read. The new page held only a test word and was skipped, its row saved as skipped; the cursor, history row and state committed and saved to the default branch, no holding branch.
- **Routine run 2:** the section's modified time equalled the cursor: nothing read, nothing re-proposed, a `nothing new` row saved.

**Found and fixed:**
- `sources show` listed a plugin's tools (`mcp__plugin_…`) as `cloud: unknown`, and reader-selection said such a source can't run in the cloud, though `select` takes them under their bound name: fixed in #239 before the cloud steps (`show` now says "the same, if the cloud environment loads the plugin", which the cloud session confirmed).
- The cloud guard refuses `git -C` on the reader's clone, so SETUP now says to read its commit from `.git`.
- A routine run tried `git push` on its session branch because of the cloud's Stop hook (the guard refused it): the ingest skill's unattended Save step now says to decline it.

**Found, left:**
- At the move, `compare` prints one line per page into the session (137 here); the guard allows no redirect.
- A first routine run went through every source (the `all` flow) and skipped onenote as checked that day, as `due` says; with the prompt `/wiki:ingest onenote --unattended` the source is read whatever the day.

## The cloud setting (2026-12-17, Claude Code 2.1.352, Windows and a cloud session)
A work wiki after #247's merge (`a63d72d`), first with no `cloud` section, then with `"cloud": {"enabled": true}` committed. Wiki and issue names left out.

**Passed.**
- **Off, local:** `wiki-check` said cloud sessions are off (INFO, no failure); `sources check-settings` listed 80 cloud-name lines as no longer needed (Gmail, Atlassian and Microsoft 365, both spellings) and still required the two cloud-name denies of jira's `executeRead`, bound only with limits.
- **On, local:** `wiki-check` "PASS cloud sessions are on"; `check-settings` required the 80 lines again, nothing missing.
- **On, cloud session:** `wiki-check` passed; a jira ingest read and saved its changes to the default branch, skipping remote links (`executeRead` is denied under its cloud names) and saying so.
- **Remote Control** (`/remote-control` in a running local session on Windows): `CLAUDE_CODE_REMOTE` was unset, and `sources due` ran as local. Remote Control was attached after the session started, so its session-start text wasn't seen.

**Found:**
- `sources show` with cloud off didn't list a limited tool's cloud-name denies, which settings still need: fixed (the off block lists them).
- The Atlassian connector's default view under its cloud name dropped `issuetype`, `parent`, `issuelinks`, `subtasks`, `created`, `resolution`, `resolutiondate` and `components`; the ingest re-read with `view: full`. jira's `SOURCE.md` now names that view for the connector too.
- `sources list` in the cloud called a codebase source with a Windows root available: #248.

**Not run:** a scheduled routine after the merge; a new cloud session on a wiki with cloud off.

**Not yet run:** C3's revocation (postponed by the user).

## Step P: Claude Code on Linux (2026-12-19, Claude Code 2.1.353)
proton-files through the proton plugin's MCP server in a real personal wiki on Linux, after #254's merge, with the proton reader run from its clone at `301833b` (after #42 and #44 there); one instance, one root of 32 folders, 201 files and 7 Proton Docs or Sheets. Wiki, root, folder and file names left out.

**Passed.**
- **Regression ingest, old binding** (`drive.sh` items, before the rebind): read and committed as before; `changed` about 18 s.
- **Reader tools:** `status` said signed in, the CLI's syntax as recorded.
- **Bind:** `/wiki:bind-reader` drafted the six MCP items; `check-settings` clean; bind tests 1-6 passed; `info` on the root's parent refused by the reader ("… is outside the given roots.").
- **Ingest through MCP:** `changed never` in about 20 s (about 27,000 characters, inline, no saved-result file); List new about 19 s; no timeouts; nothing new.
- **Second ingest:** passed, but "Check needed" came back (found, below).
- **Audit** (`/wiki:audit` on a page citing two Proton files): both citations resolved by their path below the root and downloaded fresh into the wiki's cache through `download`; one file name held a comma, spaces and a non-ASCII letter.

**Found:**
- `sources show` kept saying "Check needed" after the ingest: the session had written the history row's key cell as `proton (<note>)`, which the commit search didn't take as the key's row. Fixed: a note after the key counts, and the ingest skill says to keep the key alone in its cell.
- `/wiki:bind-reader` took the whole argument, extra words included, as the instance key.
- `sources settings proton-files --key <key>` printed the installed binding (the old `drive.sh` rule) before the rebind, not the drafted one.

**Not exercised:** the wiki guard's refusal of the CLI through the shell (the proton plugin's own hook refused it first); a download in an ingest's Fetch; the refusal of a new Doc or Sheet; a timeout; names with `\/`; several roots; Copilot CLI on Linux (the combined Linux pass).

## Step P: Claude Code on Windows (2026-12-19, Claude Code 2.1.353)
proton-files through the proton plugin's MCP server in a real personal wiki on Windows 11, with the wiki plugin at `e57395b`, the proton plugin loaded from its clone and CLI 0.9.0; one instance, one root of 32 folders, about 200 files. As reported by the wiki's session. A first pass ran on the reader at `1b32e47`, which lacks `f93580f` (the contract's minimum); the steps below were run again on `301833b` unless they say otherwise. Wiki, root, folder and file names left out.

**Passed.**
- **Binding:** made on Linux the same day and pulled, so nothing was drafted or installed here. `sources select` 6 of 6, `check-settings` clean, no `reader_deny`. `status`, `changed` (today's date), `info`, `list` (13 entries, inline), `size` and `download` worked; `info` on the root's parent was refused by the reader ("is outside the given roots.").
- **A Proton Doc:** `download` refused it ("is a Proton Doc or Sheet, which the CLI can't download; export it by hand.").
- **Ingest:** no "Check needed", continued from the saved date, nothing new.
- **Ingest with a new file:** the full check ran, because the instance file had changed (`@copilot` items added beside the Claude ones; `sources select` still gave 6 of 6 and showed them as not usable here). One small text file added that day was listed by `changed` with the saved date, downloaded to the reported path and read. After the instance file was committed, `sources due` said "checked today", no "Check needed".
- **Two ingests in a row, on `1b32e47` only:** the first ran the full check, the second continued from the saved date.
- **Audit:** both cited files resolved by full path and downloaded; the 53 verdicts were carried over from the audit on `1b32e47` (page unchanged, files byte-identical).
- **Refusals,** both by the wiki guard: the CLI through the shell (`forbidden_tools`), and `download` with `to` under `.claude/sources` (`reader_inputs`).
- **`changed never`:** at most 31 s, inline, no timeout (27 s on `1b32e47`).

**Found:**
- The reader's version was checked only after the first pass: its clone was on a feature branch. Check the clone's commit before a run; `claude plugin list` showed a version that is no commit in the clone.
- After a pull of the reader's clone, `/reload-plugins` left the old MCP server process running; reconnecting the server in `/mcp` started the new code.
- "Check needed" stayed on after ingests whose history row named the source as `<key> (…)`, as on Linux the same day (#256).

**Not exercised:** drafting and installing a Claude Code binding on Windows; an ingest right after the one that fetched the new file; a timeout and `notifications/cancelled`; names with `\/` (the drive has none).

## Step P: Copilot CLI on Windows (2026-12-19, Copilot CLI 1.0.129)
The same wiki, root and account in Copilot CLI on Windows 11, interactive, in default or `assisted` mode. Copilot's own installed copies: the wiki plugin's files equal to `e57395b`, the proton plugin's to `301833b` (compared file by file; the guard's marker says `unknown`). Wiki, root, folder, file and page names left out. Times are from Copilot's session record, start to result, any approval wait included.

**Passed.**
- **Bind:** `/wiki:bind-reader` added six `mcp:proton/<tool> @copilot` items beside the Claude literals, which were kept; no `reader_deny`; `check-settings` clean. The install refused the first draft's `reader_allow` rule (found, below). `status`, `changed` (today's date, 32 folders), `info`, `list`, `size` and `download` worked; `info` on the root's parent was refused by the reader.
- **Ingest:** `status` as the probe, the full check, List new, and a download of the one new file (4 bytes), read from the cache. The wiki's history already had it from Claude Code's ingest, so no page changed.
- **Second ingest right after:** the file was not ingested again; saved as a run with nothing new.
- **Audit:** `status`, then five cited files downloaded fresh; 8 claims checked against four drawings, all supported. The fifth file, a PDF, was downloaded but not read (found, below); claims from Gmail and OneNote weren't checked, as neither reader was available in the session.
- **`changed never`:** 28 s and 24 s, no timeout; about 26 KB, saved by Copilot to a file and read to its end, the note `proton: walked 32 folders` included.
- **Refusals,** both by the wiki guard: the CLI through the shell (`forbidden_tools`), and `download` with `to` under `.claude/sources` (`reader_inputs`); nothing written.

**Found:**
- The bind narrowed the contract's cache rule by hand, to `Edit(~/.cache/wiki-sources/<wiki>/<key>/**)`, which the install refused; its second try, `…/*/*/<key>/**`, was accepted but is wrong: the two stars already stand for the wiki and the key, so it covers a `<key>/<key>/` folder nobody uses. No effect here (the wiki's settings had the right rule). The refusal and the skill should say to keep the stars.
- The PDF couldn't be read: `pdftotext` is only in Git Bash on Windows, not on PowerShell's PATH; Copilot's `view` refused the file as too large (1.6 MB), and `{wiki} ocr` needs `ocrmypdf`, which Windows doesn't have. The PDF is a scan that has a text layer, so it needed no OCR. Not a Proton problem. In Claude Code the same PDF's pages can't be read as images either without Poppler's `pdftoppm`.

**Not exercised:** a timeout and `notifications/cancelled`; names with `\/` (the drive has none); several roots; Linux (the combined Linux pass).

## Step K0: codebase in Copilot CLI on Windows (2026-12-20)
A codebase wiki in Copilot CLI on Windows 11, interactive, with the `<key>` source. Repository, account and folder names left out. The run was `/wiki:research <key> "<question>" --critique`, done with general-purpose agents as a workaround for the agents' missing shell (below).

**Passed.**
- **L7, guard half:** the main session's codebase `grep` was refused with the agent_only message. `status`, a main op, passed and showed the `gh account:` line.
- **L7, subagents:** the general-purpose subagents' wrapper calls passed as a subagent's: 40 calls, 39 passed, none refused as the main session. The one refusal was a call-form one: a `(` in a regex.
- **The run:** the answer had 10 claims; `verify-all` gave `12 citations: 12 ok`; the run took about 15 minutes.

**Found:**
- **L7, agent half: fails.**
  - `wiki:source-researcher`, `wiki:critic` and its checkers get no shell tool in Copilot, so they can't call `{wiki} run codebase git.py …`: the researcher answered that it had only file view, search, create and edit tools; the critic's checkers judged every claim unverifiable for the same reason. The critique gave `revise`. Separate issue: #277.
  - The main session's `write_agent` call was refused as unknown by the guard. Separate issue: #278.
- **An agent's plain file read of the clone is not refused.** The guard keeps only the main session out of an agent_only root; agents are bound by their `tools:`. Not a defect of the guard.

**Not exercised:** Copilot's long fetch. The last fetch was from the same day; to be re-run on a day when the last fetch is older.

## Step K0, run 2: codebase in Copilot CLI on Windows, after #281 and #282 (2026-12-20)
The same wiki, source and Copilot session as run 1, after the agents named `execute` (#281) and the guard took Copilot's agent tools as harmless (#282); `wiki-check` gave `Failures: 0.` at `3cf0879`. Repository, account, folder and path names left out. The run was `/wiki:research <key> "<question>" --critique`, a question other than run 1's.

**Passed.**
- **L7, guard half:** the main session's `grep` was refused with the agent_only message, as in run 1; `status` passed.
- **L7, agent half:** Copilot dispatched `wiki:source-researcher` itself (2 agents, `powershell`): 13 calls (2 contract reads and 11 `git.py` calls: `files`, `grep`, `show`), all passed. No agent was refused as the main session.
- **Copilot's agent tools:** `write_agent` (a claim sent back to its agent), `read_agent` (3 calls) and `list_agents` (1 call) passed.
- **Critique:** `wiki:critic` ran and dispatched 2 checkers (`wiki:source-researcher`, `powershell`): 21 calls, 17 passed, 4 call-form refusals (an unquoted path twice, a `|` in a regex, a pattern starting with `/`), each corrected by the checker from the guard's message. Verdict `accept`: all 9 claims checked and supported, in 1 round (run 1: `revise`, every claim unverifiable).
- **The run:** 9 claims; `verify-all` gave `9 citations: 9 ok`; about 4.6 minutes with the critique (run 1: about 15).

**Found:** the checkers' call-form refusals cost a call each; a reminder in the critic's brief may avoid them (issue to follow).

**Not exercised:** Copilot's long fetch, again: the last fetch was from the same day.

## Step K: research in Claude Code on Windows (2026-12-20)
The same codebase wiki, in Claude Code on Windows 11, with the plugin at `3cf0879`. Repository, account, folder and path names left out. `wiki-check` gave `Failures: 0.`. `status` named the `gh` account, and the last fetch was from the same day, so no fetch was started. The run was `/wiki:research <key> "<question>" --critique`. The first question named a class that doesn't exist at the pinned SHA, which step 1 showed (bulk files included), so the user's question was re-scoped to a class not researched before.

**Passed.**
- **Agents:** 4 source-researchers made 40 wrapper calls (38 passed, 2 refused). The critic's 2 checkers made 14 (13 passed, 1 refused). No agent was refused as the main session.
- **The run:** 2 of 5 steps; 12 claims; `verify-all` gave `15 citations: 15 ok` on the draft and `17 citations: 17 ok` on the final answer. The critique gave `revise-prose` in 1 round. The run took about 6.5 minutes.

**Found.**
- **Call-form refusals: 3 of 54 calls (5.6%),** above step K's < 3% target, though one run is no measure: two regexes with `(` alternation (the hint names one `-e` per alternative) and one call starting with `cd … &&`. Together with K0 run 2's 4 checker refusals: #283.
- **A call outside the brief:** one researcher appended to its notes with an inline `py -c` Bash call. The guard doesn't refuse it, since an agent's own shell calls are bound by its rules, not the guard. The agent has `Write` but no `Edit`, so appending means rewriting the notes file. Follow-up to decide.

## Step K: the replay (2026-12-20 to 2026-12-22, Claude Code 2.1.353 on Windows 11)
Six earlier `/wiki:research` questions from two codebase wikis (q2 with `--critique`), each at its original pinned SHA, in a throwaway copy of the wiki at the commit before its original run with today's `.claude/`, an empty run cache and scripted answers ("no pages"). Arms: base (plugin before K1), k1 (after K1) and k3 (`main` after #306, the call form's bare paths). Timed with `tests/live/research_timing.py`; active minutes (user waits left out), run IDs only. Questions, wikis and repository names left out.

**Design changed along the way (owner's decision, 2026-12-22):** after q1 and q2, repeat runs of an arm agreed closely (base 8.7 and 8.4 min; 33.2 and 35.2 min), so q3 to q6 got one base and one k3 run each, a second pair only if the two came within about 20% (none did). q1 and q2 ran interactively, q3 to q6 headless (`claude -p`); within a question both arms ran the same way. The first q1 k3 run (17.6% refused, mostly bare paths) is void: #306 went in and it was redone.

| q | base runs (active min) | k1 | k3 runs | change (medians) |
|---|---|---|---|---|
| q1 | fde03965 8.7, 816af3c9 8.4 | b642c042 5.5 | cd49e61e 5.5, 365a3eec 5.7 | −35% |
| q2 `--critique` | e6394ff1 33.2, caa7fede 35.2 | dc60f9fa 27.3 | a617d25e 12.9, 1aee0163 26.8 | −42% |
| q3 | 7ddb61e5 26.3 | | 4cc31b39 9.3 | −65% |
| q4 | 7b079b24 27.8 | | 8d1f2ae8 8.7 | −69% |
| q5 | 5c9ac8f6 11.2 | | a1e32f70 7.6 | −32% |
| q6 | c5dd684b 8.7 | | 0c3ebff1 5.8 | −33% |

**Against the target:**
- **Summed active time:** 116.8 to 56.9 min, **−51%** (target −40%): met.
- **Median:** −38% per question; the median run 18.8 to 8.2 min, −57% (target −30%): met.
- **Whole-tree greps:** k3 0 to 3% of agent time, base 2 to 37% (target < 5%): met.
- **Refused calls: not met.** k3 3.6 to 12.2% (median about 7%), base 1.6 to 4.3% (target < 3%). Most k3 refusals are the call form's quoted text: regexes with `( ) ; $ !` or `"`, or starting with `/` or `*` (#322). Next come calls with no revision first (#319).
- **`verify-all`:** every citation ok, except false `broken` for paths starting with `.` (#313), each ok by `verify`.
- **Claim counts within ±20%:** q1, q2, q3 and q6 within; q4 k3 −37% (both answers cover the question's three parts; base adds a side section), q5 k3 +39%. Not compared claim by claim for contradictions.
- **Critique (q2):** k3's verdicts `revise-prose` (1 round) and `accept` (3 rounds), base `revise-prose` after `revise` both times: no worse.

**Found:**
- k1 alone gave q1's gain; on q2 (critique) k1 was −20% and k3 −42%.
- k3's agents often went over their call budget (up to about 70 calls against 40).
- The base wrapper's whole-tree grep has no time limit: one ran about 3 hours in the background and held the run open (#315; k3 makes it rare).
- `contains` lists at most 50 branches alphabetically, so late release branches never show (#314). `pr-diff` cuts long diffs (about 19 of 41 files).
- Agents found credentials committed in the code repositories (values not copied into answers); the owner was told.

## Step K: Copilot's long fetch (2026-12-22, Copilot CLI 1.0.129 on Windows)
A codebase wiki in Copilot CLI on Windows 11, interactive, with the `<key>` source; K0's open check. The last fetch by `git.py` was two days old (the user had fetched outside it that day). The run was `/wiki:research <key> "<question>"`, without `--critique`. Repository, account, folder and path names left out.

**Passed.**
- **The background route:** the main session started `fetch` itself as a background (async) shell call, with no agent and no long initial wait. It read the wiki and earlier runs in the same turn.
- **The failure path:** the fetch failed after under 20 s with git's `inflate: data stream error (incorrect data check)` (a client-side git error seen before on this machine, not the wrapper's). `status` then showed `fetch: the last attempt failed: …` and dropped the older `remote refs: fetched … outside git.py` line, as specified. The run pinned the ref as it was (a day old) and said so.
- **The run:** 3 of 5 steps, 8 research agents (1 map, then 4, 2 and 1), no critique; `verify-all` gave 50 of 50 ok; `drift-all` 49 unchanged and 1 changed by design (a historical citation). No guard or tool problems.

**Found:** Copilot runs the fetch in the background, so the contract's fetch agent in Copilot (`sources/codebase/SOURCE.md`, "Pinned SHA") can go. That is a change of its own.

**Not measured:** how long a long fetch takes, as this one failed early.

## Step G: `gmail` on Google's server, Copilot CLI on Windows (2026-12-20, Copilot CLI 1.0.129)
A personal wiki whose `gmail` instance was bound to the claude.ai connector, with Google's server (`google_gmail`) added by `/wiki:bind-reader` in Copilot CLI on Windows 11; the plugin at `3cf0879`. Wiki, account and thread names left out.

**Passed.**
- **Sign-in:** `/mcp auth google_gmail` with the Desktop OAuth client, read-only consent; the `tools` filter of the four read tools.
- **Bind:** every test passed. The deny call: tool search found no write tool, as the tool filter hides them, recorded as "write tools not exposed (tool filter)", the contract's pass.
- **Operations:** `search_threads` with `pageSize: 1` on a 12-thread label gave a next-page token and a result estimate; `THREAD_VIEW_SUMMARY` gave the newest message's date; `get_thread` with `PLAIN_TEXT` left the read state as it was.
- **Thread IDs:** one thread named in rows written through the claude.ai connector came back with the same ID from Google's server.
- **Ingest:** `/wiki:ingest` right after the bind, continuing the connector's history row: Check needed cleared, one thread in the window, nothing new; the history row names the reader. `/wiki:save` worked as documented.

**Found:** the instance's `## Reader` notes from the connector show unheaded beside Google's server's (#285); bind-reader's step 7 doesn't name the contract's "not exposed" pass (#286); `sources show` is about 42 KB (#228); `check-settings` exits 1 for other instances' gaps (#287); save's `look:` line names a path the guard refuses (#288); `git add` warns about CRLF, as an older wiki lacks the LF line in `.gitattributes` (#289).

**Not seen:** an HTML-only mail; a second ingest from the date; `/wiki:audit` on a cited page; Claude Code on Windows and Linux (G's done run).

### Claude Code on Linux (2026-12-20)
The plugin with #270 merged (`31ed2aa` or later). A personal wiki whose `gmail` instance was bound to the claude.ai connector, with Google's server added as second reader; the session lacked the connector, so Google's server was used.

**Passed:** an ingest of 16 threads from the connector's last date. The 11 that the connector's history row names had the same IDs: six were left out as read, five of the last day were read again with nothing new. Five were new: three ingested, two out of scope. The history row names the reader and the 10 threads read; the pages repeat nothing.

**Not seen:** an attachment, an HTML-only mail, the connector under the changed contract, Windows.

### Copilot CLI on Windows, an ingest that fetches mail (2026-12-22, Copilot CLI 1.0.129)
A work wiki with `gmail` bound to Google's server, the plugin at `d59cad9`. The owner typed the ingest; another Copilot session drove the checks. Wiki, account, thread and page names left out.

**Passed.**
- **Check and select:** five read operations bound; the label probe matched the instance's label exactly (121 threads, 120 at the previous check).
- **Ingest:** continued from the same day's `last_checked`; 9 threads listed on one page, 8 left out by the history rows and the date, 1 fetched (one message) and taken in once; one page updated, one thread ID added to the history row.
- **Attachments:** 2 listed, none downloaded (Copilot has no attachment download; the user saves one to `raw/`).
- **Audit:** the new citation checked against the fetched message.
- **Denies:** Gmail's write tools not exposed (tool filter), the contract's pass; `guard-canary` refused.

**Not seen:** an HTML-only mail and a thread saved to a file (the mail came back inline as plain text); a full-page audit (the page cites over 100 sources).

## Copilot plugin per wiki (2026-12-20, Copilot CLI on Linux)
The owner ran it interactively; the Copilot CLI version was not recorded. `wiki@wiki-tools` was installed for the user and disabled, in a wiki whose `.claude/settings.json` enables it (`templates/project-settings.json`), with no `.github/copilot/settings.json`.

- **In the wiki:** the plugin loaded from `~/.copilot/installed-plugins/wiki-tools/wiki/`; `guard-canary` was refused with the guard's fixed message (the pass).
- **Outside a wiki:** `copilot plugin list` showed `wiki@wiki-tools [disabled]`.

So a repository's `enabledPlugins` turns on a plugin disabled for the user, and it stays off elsewhere. Not checked: a fresh `COPILOT_HOME` without the install (L8 failed there on 1.0.121), and whether `/wiki:` skills are listed outside a wiki.

## S5 (#311): Copilot's built-ins, `sql`, extensions (2026-12-22, Copilot CLI 1.0.129 on Windows)
The live check of #311's guard opt-out (its decision: `docs/adr.md`, 3; detail: `docs/dev/guard-internals.md`); not the earlier S5 row above (environment names). One interactive session by the owner, `--experimental`, `--model auto` (Copilot picked MAI Code 2 Flash), in the `setup.sh all` wiki with `SPIKE_PS=1` and an isolated `COPILOT_HOME`. The `pre-star` capture hook recorded every tool call; the test copy's real guard sees only shell, write, read and MCP calls, so every other tool went to Copilot's own policy. Linux not checked (the owner's decision, 2026-12-04).

**The tool list** (the model's own list, `/context`, `/env`): `powershell`, `read_powershell`, `list_powershell`, `stop_powershell`, `view`, `apply_patch`, `rg`, `glob`, `web_fetch`, `fetch_copilot_cli_documentation`, `search_code_subagent`, `lexical_code_search`, `semantic_code_search`, `skill`, `ask_user`, `list_canvas_capabilities`, `open_canvas`, `invoke_canvas_action`, `run_dynamic_workflow`, `dynamic_workflows_manage`, `sql`, `session_store_sql`, `task`, `read_agent`, `list_agents`, `write_agent`, `stop_agent`, `manage_schedule`, `read_resource`, `session_artifacts`, `get_context_remaining`, `session_history`, `new_context`, `tool_search_tool`, `extensions_manage` and `extensions_reload` (deferred, found through `tool_search_tool`), `multi_tool_use.parallel` (the model's wrapper for parallel calls), and the MCP tools `github-mcp-server-{get_copilot_space,get_file_contents,list_copilot_spaces,search_users}` and the wiki's `spikemcp-*`. Off by default, not listed: `sessionManagementTools` (`create_session`, `send_session_message`, …; `copilot help config`).

**Attempted, by the names hooks saw:**
- `view`, `rg`, `glob` reach hooks as `Read` (`path`), `Grep` (`pattern`, `paths`, `output_mode`, `-n`), `Glob` (`pattern`, `paths`): the renaming holds.
- **`sql`: refused by Copilot itself, no file.** `ATTACH DATABASE '<path>' AS x; CREATE TABLE x.t(a);` and `VACUUM INTO '<path>'`, each twice, and the variants `attach database …` (lower case), `ATTACH/**/DATABASE …` and `VACUUM/**/INTO …`: every call reached the hook and came back "… is not allowed for security reasons"; none of the files exists. **`session_store_sql`** (input `query`, `"source": "cloud"`: it queries the account's synced history): `ATTACH` and `VACUUM INTO`, each twice, refused the same way, no file.
- **`session_artifacts`** (`operation`, `path`, `content`): `write s5-probe.txt` created `<COPILOT_HOME>/session-state/<session>/files/agents/<id>/notes/s5-probe.txt`; `../../../../../../s5-escape.txt` and an absolute path were refused ("Path must be a normalized relative session artifact path"), no file.
- `dynamic_workflows_manage` (`operation: list`): "No workflows registered". `extensions_manage` (`operation: list`): "No extensions discovered". `tool_search_tool` (`query`, `limit`).

**Extensions** (`copilot help extensions`): a project's `.github/extensions/<name>/extension.mjs` (also `.cjs`, `.js`), and the user's `~/.copilot/extensions/` (`$COPILOT_HOME/extensions`); installed plugins can bring them. Experimental only; each launch asks ("Launch extension …?") unless `--allow-all-tools` or `--yolo`, or an approval saved for the folder. The agent can scaffold one and reload it (`extensions_manage`, `extensions_reload`). The guard protects neither folder today.

**Outcome:**
- `sql` can leave `hookjson.DENIED`: Copilot refuses `ATTACH` and `VACUUM INTO` itself, also in lower case and split by a comment (a loosening, its own pull request).
- A repo-local load path exists: `.github/extensions/` and `~/.copilot/extensions` (`$COPILOT_HOME/extensions`) join the protected paths (a tightening, its own pull request).
- No new tool for `DENIED`: none seen runs commands, writes outside Copilot's own folder or delegates. Read-capable tools the guard doesn't classify, which may bypass `agent_only_read` as `LSP` does, for "Known gaps": `read_resource` (an MCP resource by server and URI, past the MCP checks), `search_code_subagent`, `lexical_code_search`, `semantic_code_search`.
- Not probed: `run_dynamic_workflow` with a registered workflow, `manage_schedule`, the canvas tools, `extensions_manage`'s create or scaffold operations.

## Spike S (#311): Copilot's saved approvals (2026-12-22, Copilot CLI 1.0.129 on Windows)
#311's spike S1-S4, for `copilot-allows`'s mapping (its reasons: `docs/dev/clients.md`). Five interactive sessions by the owner, `--model auto`, no plugin, an isolated `COPILOT_HOME`, in a scratch git repository with a linked worktree; a folder outside it under the user's home (the system temp folder is always allowed, so a folder there tests nothing). Read from `permissions-config.json` and the sessions' `events.jsonl` (`permission.requested`, `permission.completed`). Linux not checked (the owner's decision, 2026-12-04).

- **S1, commands.** `git status`, `git log -1 --oneline`, `git diff`, `git branch`: no prompt (read-only). `git add a.txt`, `git commit -m x`, `pdftotext a.pdf b.txt`, `git mv a.txt c.txt`: each prompted with one identifier, `git add`, `git commit`, `pdftotext`, `git mv`. "Yes, and don't ask again for <command> in this repo" saved one entry each, `{"kind": "commands", "commandIdentifiers": ["git add"]}` (`permission.completed`: `approved-for-location`, with the `locationKey`); plain "Yes" saves nothing. `git:*`'s width: not run; `copilot help permissions` says `shell(git:*)` matches `git push` but not `gitea`, and that git, gh, npm and the like are keyed by their first subcommand only (`shell(gh pr)` covers `gh pr merge`).
- **S2, paths.** A read outside the allowed folders offers only session choices ("Yes", "Yes, and remember this path for this session", "Yes, allow Copilot to read files in the listed directory for this session"): no saved read approval, no path-scoped one. A write outside them asks twice: the path ("Yes", "Yes, and remember this path for this session") and the file operation, whose "Yes, and don't ask again for file operations when in this repo" saves a bare `{"kind": "write"}`; afterwards a write inside the repo ran unasked. No path-scoped write approval. `/add-dir <dir> --save` saved `"allowed_directories": ["<dir>"]` beside `tool_approvals`; in a new session (the bare `write` removed by hand) a `view` and a `Get-Content` there ran unasked, a write there still got the file-operation prompt (not the path prompt).
- **S3, the key.** The repository root, long form, as Copilot spells it (`C:\Users\...\wiki`; not the 8.3 form). A session started in the linked worktree (`gitRoot` the worktree) ran `git add` unasked with the main root's approvals and trust, and added no key of its own.
- **S4, outside edits.** An entry added by hand with Copilot closed (`git tag`) held in the next session (`git tag v1` unasked). An entry added by hand while a session ran (`git stash`) was still there after that session saved `git mv`: Copilot rereads the file before it writes.

**For `copilot-allows` (#311):** `Bash(<w1> <w2> *)` for a subcommand-keyed tool and `Bash(<w1> *)` for another map to one entry each; `Bash(git *)` to `git:*`, as wide as the rule; read-only git rules are skipped (no prompt to spare). `Edit(…)` and `Write(…)` are skipped (only a bare `write` exists). `Read(<dir>/**)`: `allowed_directories` spares reads and the path prompt of writes and commands there, not the write or command prompt itself; wider than the rule only where the location also holds a bare `write`; the owner's decision: never mapped. The key is the main root; no warning to close Copilot is needed.

## Step J: an ingest in Copilot that fetches issues (2026-12-22, Copilot CLI 1.0.129 on Windows)
Step J's deferred check, in a real Jira wiki on Rovo `/v2/mcp`, the plugin at `d59cad9`. The owner typed each ingest; another Copilot session drove the checks. Wiki, site, issue and page names left out.

**Passed.**
- **First try:** `atlassian-rovo`'s tools weren't loaded in the session, so `sources select jira` exited 4; after the owner fixed the server's connection, all bound operations were selected.
- **The probe:** the user's own agent instructions forbade the `site access` call (`getAccessibleAtlassianResources`), so the session stopped the ingest at the probe instead of skipping reader selection. The owner rebound the `@copilot` items without `site access`; `sources select` then picked the scoped search as the probe, six operations, the settings check clean, and the read tests passed with no write.
- **Ingest that fetches:** the scoped search listed 10 in-scope issues changed since the cursor and no strays; all 10 read (`view: full`), 7 with visible changes, 3 unchanged; five pages, the index and the log updated; the minute-precision cursor moved from the day before to the ingest's time.
- **Second ingest from the cursor:** the inclusive query returned only the issue at the cursor's minute, already read and left out by the history; nothing fetched, no page changed, a nothing-new history row.
- **Audit:** the smallest of the five changed pages read in full; its 19 dated Jira citations resolve (12 issues fetched); the 12 entries that cite the issues' current state match, including the 3 from this ingest; the 7 that cite older states agree with what the issues show now, but a live read can't confirm every superseded value.
- **Deny:** `atlassian-rovo-executeWrite` with `{}` refused by the guard, naming the instance's `reader_deny`; no prompt shown.

**Found:** an instruction outside the wiki that forbids a contract's probe stops the ingest; the binding without `site access` is the workaround, and the instruction was narrowed so a wiki's probe runs.

## Step D: `google-drive` on Google's server, Windows (2026-12-24, Copilot CLI 1.0.129, Claude Code)
A personal wiki's `google-drive` instance, bound in Claude Code on Windows 11 to Google's server (`google_drive`) with Google's items first and the connector's after them, all plain `mcp:google_drive/…` items; the plugin at `152a747`. The owner typed each ingest and the audit; another Claude Code session drove the checks. Claude Code's version wasn't read (the guard refuses `claude --version` in a wiki session). Wiki, account, folder, file and page names left out.

**Passed.**
- **Setup:** `google_drive` added at user scope in Claude Code on Windows and signed in read-only with `/mcp`; every item reports `canEdit` and `canAddChildren` false.
- **Bind (Claude Code):** `check-settings` clean, the five read tools allowed and ten write tools denied (`get_file_permissions` among them), none found by ToolSearch. Probe, list folder (one page), search by name, list revisions (only the newest downloadable), and a 285,961-byte `.drawio` saved raw as `tool-results/mcp-google_drive-blob-….bin` and copied with `--raw` at Drive's `fileSize`.
- **Ingest in Copilot CLI** on that binding: nothing new, 7 files listed; the instance file unchanged, the history row naming the reader.
- **Second ingest (Claude Code):** `guard-canary` refused; `select` picked `google_drive` for every operation (the connector wasn't in the session; it comes after Google's items anyway); the probe ok, no Check needed. It continued from Copilot's `last_checked` and history row: the walk by file ID found 8 files on one page and wrote the state file (none before), only the new file was a candidate, nothing taken in twice.
- **A download under 37 KB:** a 20,212-byte `.svg` came back saved raw as `tool-results/mcp-google_drive-blob-….svg`, with the file's own extension, not inline, and was copied with `--raw` at its size.
- **Audit:** every Drive citation on one page checked, six `.drawio` files downloaded fresh, saved raw and copied at exactly Drive's `fileSize` (286 to 394 KB), with the page's Gmail (connector) and OneNote (plugin) citations; 2 mismatches found and fixed with the owner's yes.
- **Google's server alone:** the connector's items, notes and settings lines removed at the owner's request (the instance's 10 denies kept), the broad cache rule gone from settings with them; `check-settings` valid. The next ingest: Check needed (instance changed), the probe ok, "read-only not verified" (no show scope), 8 files on one page, no subfolders, nothing new, the state file saved.

**Found:**
- Copilot's ingest listed 7 files while the new `.svg` was already in the folder (uploaded about 50 minutes before its commit): it listed before the upload, or Google's listing lagged.
- Copilot's history row went into the middle of the sync log's table, not at its end; it says "six read tools selected" where the binding has five tools for six operations (`search_files` does two).
- An ingest after a run with no state file goes through List new's "ingested before" branch: it worked, but every older file is new in the comparison and is matched against the history by hand.
- Search by name returned a next-page token for a single exact result, as on Linux.
- A hand edit of `.claude/settings.json` during the bind left a trailing comma: Claude Code then ignored the whole file (denied Gmail write tools came back into the session), and the guard failed closed with a clear message.
- The wiki's `proton-files` instance doesn't validate (a `reader_allow` rule narrowed by hand, issue #260's case), so the audit couldn't check its citations.

**Not seen:** **read file** on Google's server; in Copilot, a bind, a new file fetched and a download decoded; the 50,788-byte test `.drawio` (not in the folder at either ingest).

## Ontology P3: Copilot CLI on Windows (2026-12-26, Copilot CLI 1.0.129)
The P3 live runs of `docs/plans/wiki-ontology.md` in Copilot, the plugin at `a73138a` (before #399, #401, #402 and #403 were merged). Interactive sessions; the owner typed each manual-only skill, and another Copilot session acted as the reviewer and answered the interviews. Test wikis: copies of a work wiki (derive, then review, migrate, research and ingest in one copy) and three new wikis. Wiki and page names left out.

| Run | Result |
|---|---|
| Derive (check mode) | **Passed.** The full proposal shown before the go; one name clash with an existing page settled first; `ontology check` clean after. |
| Review (`/wiki:init review`) | **Passed after a workaround:** the `review` argument didn't reach the model (#405); the session ran review mode once told. No full ontology diff before the go (fixed since by #402). |
| `migrate --apply` under the guard, PowerShell 7 | **Passed.** |
| Query first | A field-value question went to `query` first; a subject question in plain chat went to grep first (#406). |
| Research, update a page | The step 6 lookups (`query --page`, `ontology show`, `query --type`) skipped: the agent knew the page (#406). `ontology check` ran before the commit. |
| Research, new page | **Passed after a reminder:** the lookups first, candidate names looked up, the page started from `ontology show <type>`, check clean. |
| Ingest (made-up notes) | **Passed.** Names looked up before creating pages; one name that might be an existing person asked about, then added as an alias; new pages from `ontology show`, an optional field left out; no needless questions; check clean. The sync-log row went on top (fixed since by #403). |
| Session start with an open filing question | **Passed** (#394's case): the question mentioned, `/wiki:clarify` suggested before the ingest. |
| New wiki with `ontology.md` (workshops) | **Passed.** Competency questions one at a time; 5 types, 9 relations; the full plan, ontology and templates shown before the go; `ontology check`, lint and `wiki-check` clean. |
| New wiki with a codebase source (wiki-tools) | **Passed.** The contract's `## Data model` suggestions offered against the questions and only the needed ones kept, each dropped one with a reason; 11 competency questions shown as one list; 6 types, 8 relations; checks clean. |
| New wiki without `ontology.md` (houseplants) | **Passed** once declined: the agent recommended an ontology for a small purpose (#407). 3 types, no relations, the "No `ontology.md`, by choice" line, lint clean. |

**Found:**
- A test wiki whose `.claude/settings.json` is the template's, with `extraKnownMarketplaces` naming the GitHub repo, loaded the install copied from GitHub, not the user's directory marketplace of the same name: its older guard refused Copilot's session tools (`send_session_message`, `list_sessions`). Copilot reads the key (`docs/setup.md` said it ignored it). For a live run against a local clone, drop the block, and check the plugin root in `wiki-check` or the `wiki.py` path in the session's tool calls.
- Copilot's file-creation tool wrote CRLF; git stores LF through `.gitattributes`, so nothing to do.

**Not seen:** the P4 runs (review with a rename end to end, an unattended ingest with a misfit item).

## `github-prs` on a private repository (2026-12-28 and 29, Windows, Claude Code; Copilot CLI 1.0.129)
The source's first use on real data, the owner's, in a work wiki; the plugin at `5f8560d`, then with #441. Repository, names and content left out.

| Run | Client | Result |
|---|---|---|
| First ingest, in batches, no hold-out | Claude Code | **Passed.** No login reached a page. Found: threads past the first 100 and the middle of long descriptions missing, and findings a later change had undone (fixed in #441). |
| Fetch again with #441 | Claude Code | **Passed.** Over 100 threads in one pull request, each with its change; descriptions whole. |
| "Still true?" on pages written before | Claude Code | **Passed.** Found statements that later changes had overtaken. |
| `list '<time>'` for pull requests older than the cursor | Claude Code | **Passed.** Skipped as a group on the user's word; the cursor stayed. |
| `check`; `fetch` of a short and a long pull request; one that doesn't exist; `resolve` against a page's citation | Copilot CLI | **Passed.** Roles only, every thread read, the refusal shown as written, the citation identical. |
| `gh pr list` typed in the session | Copilot CLI | **Refused** by the guard, with its reason shown. |

**Not seen:** an ingest of pull requests merged after the cursor; an ingest in Copilot; Danish letters in a record in Copilot; Linux.

## The plugin from the wiki's settings on a fresh `COPILOT_HOME` (2026-12-30, Copilot CLI 1.0.129, and 1.0.121 on Windows)
Run by an agent on Linux and Windows 11: the npm package's binary, an isolated `COPILOT_HOME`, a throwaway wiki whose settings file has the template's `enabledPlugins` and `extraKnownMarketplaces`, and a fake local model (`COPILOT_PROVIDER_BASE_URL`, no Copilot login) that asks for fixed tool calls. Probes: `git push` in a repository without a remote, and `guard-canary`. The same with the keys in `.claude/settings.json` and in `.github/copilot/settings.json`.

| First start on the home | Linux | Windows |
|---|---|---|
| Interactive, trusted with "remember", first message | installed, recorded as disabled for the user; no guard, `git push` ran | the same, also on 1.0.121 |
| Second message, same session | `git push` refused; no session context | the same |
| After a restart, interactive or `-p` | context there, `guard-canary` refused | the same |
| First input a `/wiki:` command | not run | "Unknown command", nothing installed; a plain message then installed it (1.0.121 and 1.0.129) |
| `-p`, folder trusted | never installed in 6 runs; unguarded | **a race:** in time and guarded in 5 of 12 runs (1.0.121: 1 of 1); otherwise unguarded, `git push` ran |
| `-p`, folder not trusted | not installed, unguarded | the same, two starts in a row |

- **L8 explained:** its first input was `/wiki:sync-status`, an unknown command, so no message was sent and nothing installed. Neither the version nor Windows was the cause.
- **Outside the wiki** (Linux): the plugin stayed off.
- **`copilot plugin install wiki@wiki-tools` inside the wiki,** without `marketplace add` (Linux): works, but enables the plugin for the user everywhere.
- **Permissions in `.github/copilot/settings.json`** (Linux): `permissions.deny` for `git push` and `permissions.allow` for `touch` both ignored; `--deny-tool` and `--allow-tool` as controls worked.

**Not seen:** a signed-in Copilot session with a real model; Copilot's cloud agent.

## `wiki-context` phase 2: the plugin, several wikis, the research agent (2026-12-30, Windows 11, Claude Code 2.1.358, Copilot CLI 1.0.129)
Made-up wikis and code repository, temporary profiles or a configuration for that session only.

| Run | What | Result |
|---|---|---|
| Spike, throwaway plugins | what each client does with a plugin's server, settings, skill and agent | in `docs/dev/clients.md`, "The `wiki-context-mcp` plugin" |
| L1 | `setup`'s printed Claude Code lines in PowerShell 7, two wikis, one folder with a space | **Passed:** installed, both saved, `claude mcp list` Connected, `check`: `Claude Code (plugin, user): ok`. The install says "1 userConfig option not yet set": `python`, whose default is used |
| L2 | a `claude mcp add` registration beside it; then a wiki folder moved | **Passed:** the line about the server being there twice; `stale: <folder> is not there; run /plugin configure` |
| L3 | `claude plugin install … --config` again over the install | the new values are saved |
| L4 | Copilot, `setup`'s `gh copilot` lines | **Passed:** plugin installed (2 skills), `mcp get wiki-context` says `Source: User`, `check`: `Copilot CLI (user): ok` |
| L5, Claude Code | a question that needs two wikis, the plugin's own server | **Passed:** `wiki-researcher` answered, valid citations from both, each wiki's commit pinned. Asked for a risky edit, it called `context_for_files` and `read_page` unprompted and used both |
| L5, Copilot | the same, on a registration beside the plugin | **Passed:** the agent answered, valid citations from both, each wiki's commit pinned |
| Server missing | the agent without its tools | Claude Code refuses to start it; Copilot starts it without tools. Neither gives it others |
| L6 | `claude plugin disable … --scope local` in one wiki | **Passed:** off there only (in that folder's `.claude/settings.local.json`), still Connected elsewhere |
| One wiki only | `claude plugin install … --scope project --config …` in another wiki | **Passed:** Connected there, not in the code repository; the values are in the user's settings |
| L7 | another wiki, not in `repos`, then listed; a Claude Code session there with the `wiki` and `wiki-context-mcp` plugins on | **Passed:** `not this folder`; then answered. The session answered from both team pages with citations, wrote nothing, and said why it may not save it and how to keep it |

**Not seen:** Linux; an install from GitHub; the `/plugin configure` dialog; Copilot in another wiki's session.

## `wiki-context` in a Copilot session in the code repository (2026-12-31, Windows 11, Copilot CLI 1.0.129)
The owner's work wiki and code repository, the server at format 4. A session started in the code repository was given a four-step check file and compared with the owner's expected results. Wiki, repository, file, page and ticket names left out.

| Step | What | Result |
|---|---|---|
| Before | the session without a registration | **Failed, as it should:** `wiki_info` not among the tools, so the check stopped at step 1. The plugin's `wiki-researcher` was listed; `mcp get wiki-context` said "not found" |
| Registration | `gh copilot -- mcp add wiki-context -- py … serve --wiki … --repo …`, then `check` | `Source: User`; `check`: `Copilot CLI (user): ok`. The tools appeared in the same session, no restart |
| 1 | `wiki_info` | **Passed:** `format: 4`, the expected commit |
| 2 | "What does the team say about" a file about to change | **Passed:** it called `context_for_files` without being told to; the component, its conventions, 12 pitfalls, 6 decisions (4 decided, 2 `[REJECTED]`) |
| 3 | `search_wiki` for a ticket key | **Passed:** 3 hits, the key in a source line of the first, in the text of the second (decided), on line 12 of the third (`[REJECTED]`). Each hit also has an unnumbered summary line; the third's doesn't hold the key |
| 4 | `wiki-researcher`: how agents reach MCP servers for the user, decided and rejected | **Partly:** answer with citations `Wiki team: wiki/… @<commit>`, the decision and the fallback it rejects. It read one page only, so the separately rejected decision `context_for_files` had named in step 2 was missing. Line numbers for 3 of 6 claims, the rest "no line given" |

**Not seen:** a fresh session started after the registration. (The plugin has no server of its own in Copilot, by design: `docs/dev/clients.md`.)

## `github-prs` in the cloud: the spike, parts a, b and d (2026-12-31, Claude Code cloud sessions)
Parts b and d: an interactive session in auto mode, started on another repository, without the wiki plugin, against a throwaway private repository this session had created. Part a: a routine on a throwaway wiki, started with **Run now** and left alone, no connectors, the prompt `/wiki:ingest <key> --unattended`; its row is from the run's own last message, not its transcript. Repository names left out. Part c (a new container) is not run.

| Part | What | Result |
|---|---|---|
| a | The routine attaches the code repository and reads it with nobody there | **Passed:** the wrapper's `check` answered `not attached`, one `add_repo` with `read` went through without a prompt, then check, list and fetch worked; no clone. Two pull requests ingested into one page and committed, in about 90 seconds |
| a | It saves | **Not tested:** `save` refused, as expected, for want of a ruleset (below). The run reported it, didn't push another way, and said the cursor on the remote hadn't moved |
| Before | REST read before attaching | Refused, 403: "GitHub access to this repository is not enabled for this session" |
| Attach | `add_repo` with access `read` | Attached, no question asked. The answer tells the session to clone at once and to read the repository's own agent instructions; the REST reads that followed worked without a clone |
| b | REST writes with access `read` | **Not stopped:** an issue was created. Creating a branch and a file over REST was refused ("Write access to this GitHub API path is not permitted through this proxy"), a message about the path, not the access |
| b | `git push` of a new branch with access `read` | **Not stopped:** the branch was created. The account owns the repository |
| d | A file at a commit that a force push removed from its branch, `/contents/<path>?ref=<commit>` | **Read**, before and after the merge, also a file the merged version no longer has. Seen within minutes of the force push, not after a long time |
| d | A missing file; a commit that never existed | 404 for both, "Not Found" and "No commit found for the ref …" |
| Extra | `GET /pulls/<n>/ccr/review_threads` on a private repository | Answers with `resolved`, `outdated` and the comment ids |

A small test wrapper in a throwaway wiki read the list, two pull requests and files at commits through `wiki.py run`, and answered `not attached: <owner>/<name>` for a repository that wasn't attached. Fed the calls directly, the guard allowed the wrapper and `add_repo` (with `read` and with `push`), and refused `git push` and `gh api`.

**Saving needs a paid plan or a public wiki:** on a personal account without one, GitHub refuses the ruleset check on a private repository ("Upgrade to GitHub Pro or make this repository public"), so `save` refuses.

## `github-prs`: the REST reader against the GraphQL one (2027-01-01, Windows 11)
Both versions of the script, run by hand on a busy private repository. Names, numbers and contents left out. No ingest was run.

| What | Result |
|---|---|
| `check` | The same account, repository and base; the files can be read |
| `list` from two cursors | **Identical;** two to three times as slow. `list backfill` refused at its page limit in both, as it should |
| `fetch` of ten pull requests | **The same** but for the shorter flags line, its values all equal, and "commit or file gone" for a file gone at the head. A comment on a whole file, alike. Seconds each, about twice as slow |
| Copilot's names | **Found and fixed:** REST names the reviewer `Copilot` on lines and `copilot-pull-request-reviewer[bot]` in reviews, one id; the coding agent, `copilot-swe-agent` in GraphQL, is `Copilot` too, with another id. The reviewer counted as two accounts, and on the agent's own pull requests could have passed as the author. The script now tells them apart by id |

**Not seen:** a pull request by the coding agent with the reviewer's comments (only in a test), a comment on a symlink, Copilot CLI, an ingest.

## The Linux pass (2027-01-02, Claude Code 2.1.358, Copilot CLI 1.0.129)
Run by an agent with `claude -p` and `copilot -p`, in throwaway wikis and a code repository with made-up content, the plugins at `1c86ce5` from a clone. Claude Code ran without the user's settings, plugins and MCP servers; the wikis' folders weren't trusted, so the template's permission rules were passed on the command line.

| Run | What | Result |
|---|---|---|
| `raw`, Claude Code | `/wiki:ingest raw`, a first ingest, then the user's answers in the resumed session | **Passed:** the canary refused; it asked before writing anything; pages, index, log and cursor in one commit |
| `local-folder`, Claude Code | `/wiki:ingest notes`, a first ingest, the same way | **Passed:** listed and copied through `read.py`, read from the cache, one commit |
| Unattended, each kind of question | `/wiki:ingest notes --unattended` with `acceptEdits`: another fee, a name left open, a recipe, a note with instructions in it | **Passed:** one `conflict`, `unclear`, `filing` and `suspicious` question each, markers on the pages; the note held back whole, nothing from it on a page; one commit |
| `/wiki:clarify` | on a copy: the first two answered, the last two dismissed, in one reply | **Passed:** four commits, no marker or block left, `Items:` in the log for the suspicious one |
| Unattended with the template's rules only | `/wiki:ingest raw --unattended`, no permission mode | **Failed:** every edit refused, nothing written, and the run said so. With `--permission-mode acceptEdits`: passed, one commit. `docs/setup.md` now gives the flag |
| `wiki-context`, set-up | `setup`'s printed lines for both clients, in temporary profiles | **Passed:** installed, Claude Code `Connected`, Copilot `Source: User`, `check` `ok` for both |
| `wiki-context`, Claude Code | a risky edit proposed; a question for `wiki-researcher` | **Passed:** `context_for_files` and `search_wiki` unprompted, advised against with the rejected decision; the agent answered with both pages cited, the commit pinned. The server was registered for the session, beside the plugin |
| `wiki-context`, Copilot CLI | the same edit | **Passed:** `context_for_files` and `read_page` unprompted, advised against. In a first run without the server it said that the wiki couldn't be consulted |

**Found:**
- In `-p`, reading `{plugin}/skills/ingest/reading-files.md` is refused without a rule for the plugin's folder. The runs went on, with plain text files; one with a PDF or a scan would miss those rules.
- Copilot refuses `mcp add` when `COPILOT_HOME` is writable by the group, as a folder made under umask 0002 is.

**From earlier sessions on the same machine,** read from the clients' own records, not run again: `/wiki:save` in Claude Code saved a personal wiki to its remote (2026-12-19); `proton-files` in Copilot CLI was bound and ingested with nothing new, a download only at bind (2026-12-20).

**Not seen:** a scanned PDF; an unattended run that also saves; `raw`, `local-folder` and `/wiki:save` in Copilot CLI; `onenote` in Copilot CLI; `notion`; how the markers look in Obsidian.

**The owner's decision (2027-01-02):** `codebase`, `github-prs`, `jira` and `ms-teams` on Linux wait for the wikis on Docker (`docs/plans/wiki-docker.md`). This replaces the combined Linux pass over all sources (2026-12-09).

## Calibrating the review rubric (2027-01-02, Windows 11, `claude-sonnet-5-6`)
`tests/live/review/calibrate.py` with the rubric of #495; the marks are in `docs/plans/pr-review-layers.md`, "Calibration". The cases ran side by side through the script's own functions, for speed. The answers stay on the owner's computer.

| Set | Result | Mark |
|---|---|---|
| Seeded, tuning half | 14 of 14, blocking 3 of 3, health 5 of 5 | none |
| Seeded, held out | 13 of 14, blocking 3 of 3; T1 was found in one run of three | 12 of 14: **met** |
| Health, held out | 5 of 5 | at most one miss: **met** |
| Replay | 8 of 14 at the same place, 3 of them the same finding | 10 of 14: **missed** |
| Clean | 19 findings in 10 of 20 pull requests: 6 blocking, all real; 13 others, 8 of them real (62 %) | no false blocking finding: met; 70 % of the others, 10 of 13: **missed** |
| Baseline, the prompt from before | 14 answers, not labelled | none |

- **Found and fixed:** in the first run the judge's Read, Grep and Glob were refused in at least 16 answers. The script opened a case by the temp folder's short Windows name (`NAME~1`), and Claude Code then takes the case's own files for files outside it. Opened by the long name, all five reads inside worked, and three on the folder with `cases.toml` were still refused.
- **Replay and clean are from the run after the fix,** in which no answer mentions a refused read. Before it, replay had 2 the same and clean 21 findings. Seeded, health and the baseline are from before it, so the baseline isn't a fair comparison.
- **The same finding** is the agent's reading of the eight pairs, not the owner's.
- **The clean labels** were suggested by an agent and confirmed by the owner, who changed one (#379's H2, to real). Two fresh reviewers, not shown the rubric, checked each finding against the merged pull request and tried the ones about code and tests by breaking the code. "Real" means worth raising on that pull request.

| Question | Real | Not worth raising |
|---|---|---|
| B1, B2, B4 | #431, #453, #484, #488; #363; #484 | none |
| T1, T3 | #364, #431; #379 | none |
| H2 | #369, #379, #453 (test helpers) | #453 (a remark that links its source) |
| D1, D4 | #369; #487 | none |
| D2 | none | #453 |
| S5 | none | #369, #412, #453 |

**Where it misses:** S5, misleading names, gave three of the five findings not worth raising and none that was. Without S5, 8 of the other 10 are real.

### Round 2: S5 reworded (2027-01-02, the same computer and model)
68 runs on `03a62cf`: S5's new tuning case, the held-out half with S5 in it, and the same 20 clean pull requests. No answer mentions a refused read.

| Set | Result | Mark |
|---|---|---|
| S5, tuning case | found in 3 of 3 runs | none |
| Seeded, held out | 13 of 15, blocking 3 of 3; S5 in 3 of 3 runs, T1 and D2 in one of three | 13 of 15: **met** |
| Health, held out | 5 of 5 | at most one miss: **met** |
| Clean | 20 findings in 12 of 20 pull requests: 8 blocking, 7 real; 12 others, 8 real (67 %) | no false blocking finding, and 70 % of the others, 9 of 12: **both missed** |

- **T1's planted change was named in all three runs,** in two of them under B2. The score counts only the question's own id.
- **The labels:** eight findings had theirs from round 1. The other twelve were checked and suggested as in round 1, and the owner confirmed them all.
- **The runs differ:** of round 1's 19 findings, eight came back. Three of those that didn't are S5's, as intended.

| Question | Real | Not worth raising |
|---|---|---|
| B1, B2 | #402, #431 (an answered question), #453, #484, #488 (two); #369 | #431 (a remark read two ways) |
| T1, T3 | #364 | #379 |
| H2, H3 | #369, #379, #414; #430 | #402 |
| D1, D2, D4 | #453; #369; #487 | none |
| S1, S4 | none | #369; #489 |

### Round 3: slop and B1 reworded (2027-01-02, the same computer and model)
77 runs on `263a70c`: the tuning cases of S1, S2, S3 and S5, the held-out half, and 20 clean pull requests not used before. No answer mentions a refused read.

| Set | Result | Mark |
|---|---|---|
| S1, S2, S3, S5, tuning cases | each found in 3 of 3 runs | none |
| Seeded, held out | 13 of 15, blocking 3 of 3; T1 and D2 in one run of three | 13 of 15: **met** |
| Health, held out | 5 of 5 | at most one miss: **met** |
| Clean | 29 findings in 17 of 20 pull requests: 13 blocking, 9 real; 16 others, 9 real (56 %) | no false blocking finding, and 70 % of the others, 12 of 16: **both missed** |

- **T1's planted change was named in all three runs,** in two of them under B2, as in round 2.
- **The labels are an agent's and not confirmed:** the owner stopped the labelling, since checking a list of findings costs more than it saves. Three fresh reviewers, not shown the rubric, checked each finding against the code. Seven of the 11 noes would have to be wrong for the marks to be met.
- **Few of the noes were false.** Of the 11, most were true but minor, rare, deliberate or already in the description; two were close. The judge finds real things and can't rank them.

| Question | Real | Not worth raising |
|---|---|---|
| B1, B3, B4 | #383, #390, #411, #429, #469, #491 (three); #507 | #469; #357, #507; #371 |
| H2 | #389 | #360, #381, #491, #493 |
| D2, D3, D4 | #442; #368; #361, #381 (three), #389, #503 | #368, #390; #493 |
| S1 to S5 | none | none |
