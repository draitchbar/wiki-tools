# Spike runs: one line per session

The record behind the capability matrix (`docs/development.md`, "Agents") and the plan's results (`docs/plans/copilot-wiki-support.md`, "Evidence"): every prompt-mode session the spike ran on Linux on 2026-11-17, with Copilot CLI 1.0.112 and Claude Code 2.1.326 in the container (`Dockerfile`). Generated from each run's `meta.txt` and `capture/` (`run.sh`); the raw records, which hold session IDs and model output, stay in the container's volume.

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
A personal wiki on Linux whose `onenote` instance was bound to the plugin's earlier PowerShell script (`onenote.ps1`), which the plugin's Python reader replaced; that wiki's ingest was broken until the rebind. Not one of the two work wikis in `docs/plans/onenote-migration.md`: personal account, no config, no admin grant. The byte-identity gate didn't apply (the Python reader keeps the format of the work wikis' reader, not `onenote.ps1`'s). Notebook, section and page names left out.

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
| S3 | **failed (names differ); open for v2** | `copilot-mcpwin-b-rovo`, Rovo at `https://mcp.atlassian.com/v1/mcp` (static Basic header): 17 tools; one call attempted (`getAccessibleAtlassianResources`, `tool_input {}`) and denied by the hook (`code: denied`), nothing executed. Same name as the claude.ai connector: `atlassianUserInfo`, `getAccessibleAtlassianResources`, `getJiraIssue`, `searchJiraIssuesUsingJql`. Only Rovo v1: `addTeamworkGraphContext` (writes), `fetchAtlassian`, `getContentFormatGuide`, `getIssueLinkTypes`, `getJiraIssueRemoteIssueLinks`, `getJiraIssueTypeMetaWithFields`, `getJiraProjectIssueTypesMetadata`, `getTeamworkGraphContext`, `getTeamworkGraphObject`, `getTransitionsForJiraIssue`, `getVisibleJiraProjects`, `lookupJiraAccountId`, `searchAtlassian`. Only the connector: its dispatcher (`discover`, `executeRead`, `executeWrite`, `executeDestructive`), Confluence, Loom, graph and people tools, `listJiraIssueComments`, `search`. The server's own instructions: `/v1/mcp` is deprecated and removed on 2027-03-01, use `/v2/mcp`; Atlassian's migration page: v2 has `discover`/`execute` tooling, is OAuth only, and v1 starts exposing v2's tools on that date. **Not checked: v2's list** (owner: add and sign in; then one deny-all run). |
| S4 | **not checked** | L1 on Linux needs a Copilot login in the container (owner step); the Windows result (`l1-*` above) stands. |
| S5 | **passed on Windows; Linux not checked** | `copilot-mcpwin-a`, agent shell `powershell`, env names only: `COPILOT_CLI`, `COPILOT_CLI_BINARY_VERSION`, `COPILOT_CLI_PATH`, `COPILOT_AGENT_SESSION_ID` set by Copilot. Hooks also get `COPILOT_CLI=1`, `COPILOT_HOOK_DIR`, `COPILOT_PLUGIN_ROOT`, `COPILOT_PLUGIN_DATA` (`<home>/plugin-data/_direct/<hash>` for `--plugin-dir`), `COPILOT_PROJECT_DIR`. Linux needs the container login (owner step). |
| S6 | **passed (both routes)** | OAuth: documented (`copilot help mcp`: browser sign-in and `/mcp auth <server>`, tokens in the OS keychain) and seen working for Work IQ (an OAuth server, S8); a Rovo sign-in is the owner's v2 step (Rovo v2 is OAuth only). Token: `copilot-mcpwin-a`, a workspace `.mcp.json` with `${SPIKE_L6_TOKEN}` etc. (made-up values): the HTTP fake logged `Authorization: Bearer tok-made-up-l6` and `X-Spike: hdr-made-up-l6` on every request; stdio `env` and `args` expanded too. Also expanded: bare `$VAR` and `${VAR:-default}` (undocumented), so a literal `$` in an arg or header is rewritten. Token auth is v1 only (ends 2027-03-01). |
| S7 | **passed, with a note** | MCP tools are deferred: every tool's name is in the model's tool list without a search (10 fake, 17 Rovo, 12 Work IQ), but its schema must be loaded by a tool search before a call: in `copilot-mcpwin-a` the model searched only for `probe` and then refused to call `executeRead` ("schema not loaded"); in `-c` it searched for `executeRead` first and called it. The search returns tools grouped by config server name with full names; it is invisible to hooks and to the JSON stream (no PreToolUse, no `tool.execution_start`). `session.mcp_server_tools_loaded` (`serverName`, `toolCount`) is the machine-readable signal. |
| S8 | **passed, with corrections** | Server `workiq` (from `workiq@copilot-plugins` 3.0.0, HTTP, OAuth), `tool_name` `workiq-<tool>`. 12 tools: `fetch`, `fetch_blob` (`readOnly: true` / read), `search_paths`, `get_schema`, `retrieve`, `ask`, `list_agents`, `call_function` (read), `create_entity`, `update_entity`, `delete_entity`, `do_action` (write); `upload_blob` is not exposed. `fetch` takes `{"entityUrls": ["/teams/<id>/channels?$select=id,displayName"]}` (an older session's model once sent it as a JSON string; that call failed at the server); per the plugin's skill reference up to 50 URLs per call and `fetch_blob` up to 4 MB, not tested at those limits; `fetch_blob` `{"path": "/drives/<id>/items/<id>/content"}`. Continuation: 14 requests with the returned server-relative `@odata.nextLink` (`$skiptoken`) all 200; every chain followed to its end stopped on a page without `@odata.nextLink` (e.g. three pages, the last short, ids unique across them); a short page could still carry a nextLink, and a last page could be empty: only the missing nextLink ends a walk. Order neither by created nor by modified time. Asked for many channels in one run, the model stopped early and said so (C: no continuation sent; D: 6 of 12 left). Results over about 20 KB go to `<temp>/<ms>-copilot-tool-output-<32 hex>.txt`, named in the tool result: a file of about 3.8 MB arrived complete (`base64Content` at the top level, decoded length = `sizeBytes`); the file is deleted at session end. A batch with one failed URL (400, 410) comes back as a failed call holding every result. `wiq-b-paging`: a hook JSON allow did not skip `permissionRequest` for the MCP call (`toolName: "workiq/fetch"`), so `-p` refused it; B2 added `--allow-tool`. After a hook deny (`wiq-a-denyall`) the model stopped every further Work IQ call, citing the `workiq` skill's "explicit denial stops" rule. An old owner session listed the same tools as `github-copilot-connector-<hex>-<tool>` (a Copilot connector, disabled in these runs). Built-in `view` reaches hooks as `tool_name: "Read"`. **Not checked:** chats and replies paging (`/me/chats`, `/chats/<id>/messages`, `…/replies`), `retrieve` for the searches. |
| S9 | **(a), (c), (d) passed; (b) changed** | CLI on Windows and Linux (isolated `CLAUDE_CONFIG_DIR`s; a local smart-HTTP git server as the git host). (a) `cache/<m>/<p>/<v>/`, `<v>` = `plugin.json`'s `version`, else the commit's first 12 hex; `.orphaned_at` (epoch ms) at the update, after `marketplace update`; a plugin without `version` gets a new folder at every commit; reinstall removes the marker; new: `.in_use/` per version folder, `.last_inuse_sweep`, `.trash/`. **Several live folders are normal** (two project-scope installs at two commits, both unmarked; seen on the real machine too), and an orphaned-then-reinstalled-then-uninstalled folder stays unmarked: `installed_plugins.json` (`version: 2`; per entry `scope`, `installPath`, `version`, `gitCommitSha`, `projectPath`) is the record to read. (b) A directory marketplace's install still copies to the cache, but 2.1.335 runs the clone: `plugin list --json` `readFromFolder`, `update` says "read from its folder … nothing to update"; a live session's skill base directory was the clone. (c) `claude-c2`: enabled only, the skill and its script ran from the clone, uncommitted edit included; `claude-c` (marketplace in project `extraKnownMarketplaces` only): "Unknown skill" in `-p`. (d) `CLAUDE_CODE_PLUGIN_CACHE_DIR` replaces the whole plugins root. Paths are stored as given (8.3 or long). **Not checked:** a Linux session for (b) and (c) (needs a login). |
| S10 | **passed** | `installed-plugins/<m>/<p>/`, no version folder; `update` fetches the marketplace and overwrites in place (no marker); record `config.json` `installedPlugins[]` (`name, marketplace, version?, cache_path, source_sha` (64 hex), `installed_source`; the file may hold `//` comments). Direct installs: `installed-plugins/_direct/<sanitised-source>-<8 hex>/`, `marketplace: ""`, deprecated by Copilot's own warning. A directory marketplace is never copied: `install` only enables, "loaded live from <clone>"; record only in `settings.json` (`extraKnownMarketplaces.<m>.source = {source: "directory", path}`, `enabledPlugins`). The same on Linux. |
| S11 | **passed** | `copilot-s11`: `skill(rdr-probe)` loaded from `<clone>/plugins/rdr/skills/…`, its script ran from the clone and printed an uncommitted marker. |

**Open, the owner's steps** (exact commands in the spike's test plan, outside the repo): S3 against Rovo `/v2/mcp` (add the server and sign in interactively; then one deny-all run); S4 and S5 on Linux (a Copilot login in the container); S9's Linux session check of (b) and (c) (a Claude login in the container); S8's chats and replies paging and `retrieve` for the searches (one allow-listed run); S8's interactive approval prompt for a hook-allowed Work IQ call (whether Copilot asks once; inferred from L1, not seen).
