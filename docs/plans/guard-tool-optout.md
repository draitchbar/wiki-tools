# Built-in tools opt-out, and the wiki's allows for Copilot

Slug `guard-tool-optout`. Issue #311. Status: designed 2026-12-21 (two competing designs, distilled, six review rounds, the owner's decisions taken); phases 1, 1a and 1b built (#311's first pull request), their decisions in `docs/adr.md`; live check S5 done 2026-12-22 (`tests/live/results.md`) with its follow-ups; the spike done 2026-12-22 (`tests/live/results.md`, "Spike S"; Windows); phases 2a and 2b open. This file is deleted when the rest is built, the decisions going to `docs/adr.md` 3, 11, 22 and 23.

## As built (phases 1, 1a, 1b), where it differs from the text below
The text below is the design; `docs/adr.md` 3, 11, 22 and 23 and `docs/guard.md` describe what was built. The differences:
- `known_tool`'s order: `DENIED` (looked up ignoring case; Copilot's own `view`, `create`, `apply_patch` and `str_replace_editor` added, review of phase 1), another spelling of a tool the guard checks (`hookjson.other_spelling`: `bash`, `edit`), `github`, then the dash rule.
- Known servers: every `mcp:` item's server, listed or not (review of 1a, M1); a `copilot-reads.md` row's server even when the row doesn't parse, and every dashed name refused while the file or its list can't be read; matched ignoring case. A newer-form item, whatever its text, leaves its operation not bound for Copilot; an `access: tools` instance with neither `reader` nor `reader_deny` (added, not yet bound) is not bound (integration review).
- The prefix false positive: a known `google` also covers `google-x-…` (a server `google-x`), not `google_x-…`.
- Settings denies: a `*` glued to a word (`Bash(rm*)`) has no right boundary, as in Claude; a line is an MCP deny only when the whole rule is one; a broken file's valid lines still hold; NaN, an empty file or a lone surrogate break the file. `wiki_settings` reads the files again for `wiki-check`, with tests that keep the two readers equal.
- Size: `guard.py` grew instead of shrinking (2839 on main, 2866 built; ceiling 2866): the move took out 62 lines, the review fixes and 1b added more than planned. `guard_copilot.py` is about 180 lines.

## Spike S (2026-12-22, Windows), where it settles the text below
Results in `tests/live/results.md`, "Spike S".
- 2.3: identifiers are as the rows guess (`git add`, `git commit`, `pdftotext`; one entry per identifier); `Bash(git *)` maps to `git:*` (as wide as the rule, `copilot help permissions`); `git status/log/diff/branch` are unasked, so skipped. No path-scoped `read` or `write` approval exists: `Edit(…)`, `Write(…)` skipped. `allowed_directories` spares reads and the path prompt only, a write or command there still meets its own prompt; it is wider than `Read(<dir>/**)` only where the location holds a bare `{"kind":"write"}`. `Read(<dir>/**)` is never mapped (the owner's decision, 2026-12-22): skipped, "Copilot asks". A wiki soon holds a bare `write` (Copilot offers it at every write prompt), which would make a saved folder wider than the rule; the price is one prompt per session ("read files in the listed directory for this session").
- 2.4: the key is the main worktree's root in Copilot's long spelling; a linked worktree uses it. Copilot rereads the file before it writes and keeps outside edits (S4): the "close Copilot first" warning is not needed; the `.bak` and atomic write stay.

## Goal and requirements
- **Unknown tools pass.** The guard refuses every tool it doesn't classify (`hookjson.kind()` returns `unknown`, `known_tool` refuses it: `hookjson.py:146-154`, `guard.py:2016-2020`), so each new Claude or Copilot built-in is blocked until a release adds it to `HARMLESS` (#281, #282, #304, Copilot's `fetch_copilot_cli_documentation`). New default: the guard checks what it opts into (shell, write, read, MCP, a short named deny list of dangerous built-ins) and leaves every other tool to the client's own permission system. The same in both clients, no client switch (ADR 23).
- **Rules where rules can do it** (ADR 3). Copilot CLI reads deny rules only from `--deny-tool` (one run) or organization policy, never from `~/.copilot/permissions-config.json` or a repo file (`copilot help permissions`, 1.0.129: organization `permissions.deny/ask/allow` "come only from organization policy, not your settings.json"). So every deny that must hold in Copilot stays in the guard; Copilot's **allows** can live in its saved approvals.
- **The wiki's allows reach Copilot.** The wiki's Claude allows are written into the wiki's location entry of Copilot's `permissions-config.json`, so Copilot asks less for what Claude already allows. The user runs the command in a terminal; the session drafts the line, as it drafts settings lines today (`docs/sources.md:26`). The guard keeps protecting the file (`docs/guard.md`, "Copilot CLI's own files").
- **Innocuous-tool refusals** (not text-matching false positives) are decided here.
- Owner's answers (2026-12-21): unknown tools pass untouched (no `ask`, no input-shape check); scope is built-ins, allows and innocuous-tool refusals, no other guard check changes; grading maintenance 40%, requirements 25%, safety 20%, setup 15%.

## The design in brief
1. `hookjson.HARMLESS` (39 names) is deleted; `hookjson.DENIED`, a dict of a few dangerous built-ins to their reasons, takes its place. `known_tool` refuses a `DENIED` name, an unopened tool whose name holds `github`, and an unopened Copilot MCP name (`<server>-<tool>`, today's J2 rule unchanged). Any other tool passes with no reply.
2. A terminal-only `wiki.py copilot-allows [--write]` turns the wiki's Claude allows into Copilot approvals for the wiki's location: add-only, never wider than the Claude rule, atomic, a `.bak` kept.
3. `wiki-check` reports when Copilot's entry lacks allows the wiki has, and the skills draft the terminal line where they draft settings lines today.

## 1. The guard: opt-out for built-ins (phase 1)

### 1.1 `hookjson.py`
```python
# Built-in tools refused in wiki sessions, with the reason the guard gives:
# each runs a command or writes past every check the guard has. Any other
# tool the guard doesn't classify passes to the client's permission system.
DENIED = {
    "write_bash": "it types into a running shell, a command the guard never sees whole",
    "write_powershell": "it types into a running shell, a command the guard never sees whole",
    # Until live check S5 (1.4) shows SQLite's ATTACH and VACUUM INTO
    # can't create files outside Copilot's session database.
    "sql": "it may create files at any path (SQLite ATTACH, VACUUM INTO), past the write checks",
}
```
`sql` is refused today (unknown), so keeping it refused changes nothing; S5 may move it to pass.
- `HARMLESS` goes (`hookjson.py:98-127`). `kind()` keeps `shell|write|read|mcp|unknown`, and `harmless` only for Monitor's WebSocket watch (`hookjson.py:391-394`), so `no_push` and the shell checks still skip it. Docstring (`hookjson.py:43-53`): `unknown` now means "unclassified: passes unless `known_tool` names it".
- A plain dict, no `typing` (guard-side module rules, AGENTS.md).

### 1.2 `guard.py`: `known_tool`, same slot in `CHECKS` (`guard.py:2681`)
```python
def known_tool(call, ctx):
    """A built-in on hookjson.DENIED; an unopened tool naming github; for
    an unopened Copilot MCP name <server>-<tool> (decide opens bound ones):
    every one while a source file can't be used or the wiki isn't bound
    for Copilot, and one of a known server. Refused. Any other tool passes
    to the client's permission system (O1, owner's decision)."""
    why = hookjson.DENIED.get(call.tool)
    if why:
        return "%s is not allowed in wiki sessions: %s." % (call.tool, why)
    if call.kind != "unknown":
        return None
    if "github" in lower(call.tool):
        return <no_push's GitHub message>
    if "-" not in call.tool or not ctx.wiki_root:
        return None
    s = ctx.sources
    if s.broken:
        return s.broken
    if not s.copilot_bound:                # an MCP-bound source has no Copilot names yet
        return <today's message> + " (bind %s for Copilot to open other servers' tools)" % s.unbound_for_copilot[0]
    srv = next((p for p in s.servers | ctx.read_servers() if call.tool.startswith(p + "-")), None)
    return None if srv is None else <today's message for an unbound tool, naming srv>
```
- **`Sources.copilot_bound` (owner's decision, 2026-12-21: "option 1 with a marker").** True when, in every `access: tools` instance, each operation the `reader` list binds with an MCP tool has a Copilot-supplied item: an `@copilot` item, or a plain `mcp:` item whose server the instance marker lists (below). An operation bound only by Claude literals, or by plain items of unlisted servers, leaves the instance not bound for Copilot. Instances that fail to parse make the wiki broken, which refuses every dashed name first; an instance whose only MCP items are of a newer form counts as not bound (fails closed); MCP items only in `reader_deny` don't make an instance MCP-bound. Set while the instance files are read, with `unbound_for_copilot` listing the instances that fail it. While false, every unopened dashed name is refused, exactly as today, so a source bound in Claude only can't have its tools opened in Copilot. A wiki with no MCP-bound source is bound for Copilot.
- **Known servers** come only from Copilot-supplied names: the server of each `@copilot` item, and of each plain `mcp:` item in a marked instance (plain items of unlisted servers and literal items never count: `copilot_name` would give Claude's server, `mcp__plugin_onenote_onenote__…` → `plugin_onenote_onenote`); plus each deny's server, collected in `add_tool_names` as it is stored (not split from the dashed keys: a tool name may hold a `-`), once phase 1b is merged the settings denies' too; plus `copilot-reads.md` rows (`Context.read_servers()`). Known servers only close: a deny's Claude-literal server (`claude_ai_Gmail`) refuses Copilot names that don't exist, harmless, and never sets `copilot_bound`.
- **The marker** (round 5: it lists servers, so a marker kept by mistake can't vouch for a server added later). `copilot_names: <server>[,<server>...]` in an instance's frontmatter says the plain `mcp:` items of those servers were bound or checked in Copilot, so their keys are Copilot's. Validation refuses a listed server that no `mcp:` item names. `/wiki:bind-reader` in Copilot adds the servers of the plain items it writes in that session (the user said Claude has the same key, `bind-reader/SKILL.md:55`); in Claude Code it adds only the servers whose `@copilot` items it turns into plain ones (`bind-reader/SKILL.md:55`, step 4: the names came from Copilot), and keeps the rest of the list; in both clients it drops from the list the servers of the items it removes, so validation doesn't refuse a dangling entry. The instance file is protected (`.claude/sources`), so a session can't forge it; the user installs it like the rest of the binding. An older plugin ignores the key (`validate_instance` has no unknown-key check) and has no O1, so it stays closed. `wiki-check` (INFO) names each instance in `unbound_for_copilot`: "bind it in Copilot (`/wiki:bind-reader`) to open other servers' tools there". A different server in Copilot for the same service is bound in Copilot under its own name (`@copilot`), so it is known. A server added later in Claude as an alternative for an operation already bound for Copilot isn't known in Copilot; if Copilot has it under another key, its tools prompt there: the accepted risk (O1).
- `Sources.servers` and `copilot_bound` are filled in the loop over reader items (`guard.py:1793-1822`), about 12 lines; `Context.read_servers()`: each `copilot-reads.md` row's `server` and connector prefix less its trailing `-` (`guard.py:2741-2757`), about 4 lines. Outside a wiki root, dashed names pass (consistent with source denies, which don't hold there either).
- `source_denies` and `copilot_unread` still run first on an unknown call (`decide`, `guard.py:2787`), so their messages win; opened dashed names still become kind `mcp` and run every check under their canonical name (`guard.py:2776-2799`).
- **Which dashed names stay refused** (from design A's analysis): three protections ride on "unknown is refused" for Copilot's MCP names: every tool of a `github` server (`no_push` sees only `mcp__` names, `guard.py:1903-1913`), reader limits and literal-only bindings (`tests/test_onenote_contract.py:227`), and the unbound tools of source servers (`tests/test_copilot_reads.py:130-139`). The `github` rule keeps the first; the known-server rule the other two (a literal-only or limited binding names its server, so the server is known and its unopened names stay refused). A server no source and no row names is not a source: its tools go to Copilot's prompt, as an unbound `mcp__` tool goes to Claude's (O1). `source_denies` still runs first on every dashed name. No built-in of either client has a dash so far (Claude's are CamelCase, Copilot's snake_case, `tests/fixtures/clients/`); Copilot's MCP names always do (`contract.copilot_name`, `contract.py:315-319`).
- **Cost per call, the short cut:** deleting `HARMLESS` makes the most frequent calls (`Agent`, `Skill`, `TodoWrite`, `ToolSearch`, `Task*`) kind `unknown`, and `decide` would load every contract and instance and read `copilot-reads.md` for each (`copilot_names` on its first line, `guard.py:2720`; `copilot_read`, 2764; `source_denies` before `CHECKS`, 2787, and again inside them, 1979). So the **first statement of `decide`** is: `if call.kind == "unknown" and "-" not in call.tool: r = known_tool(call, ctx); return (known_tool, r) if r else (None, None)`. Safe (verified in review 1): every `deny_tools` / `deny_servers` key starts with `mcp__` or holds a `-` (`guard.py:1723-1730`); `add_deny` takes only MCP names and shell rules (`1687-1700`); `Sources.copilot` keys are `copilot_name()` forms, always dashed (`contract.py:315-319`); a `copilot-reads.md` match needs `server-` or a connector prefix ending in `-` (`2764-2773`); no other check in `CHECKS` acts on kind `unknown`.
- **Fail closed** unchanged: unparseable input is refused (`guard.py:2803-2805`), a crash or broken `hookjson.py` exits 2 (`guard.py:2826-2835`), a broken wiki still refuses shell and write except diagnostics (`guard.py:2373`); every unopened dashed name is refused while a source file can't be used; an undashed unknown passes, since it can't be a source's tool.
- Size: `hookjson.py` about -25 lines; `guard.py` net about -70 (1.6 moves about 90 lines out; the short cut and `github` rule stay), so its ceiling (2840, `tests/test_code_size.py:41`) goes down; `guard_copilot.py` about 120 lines.

### 1.3 What passes, what stays refused
| Tool | Today | After |
|---|---|---|
| Former `HARMLESS` (39 names) | pass | pass |
| `LSP` (Claude) | refused | Claude's own policy (rules, prompt, or none) |
| `web_fetch`, `fetch_copilot_cli_documentation` (Copilot) | refused | Copilot's own policy |
| Any new undashed built-in, a Copilot extension or custom tool with an undashed name | refused | the client's own policy, which may not ask |
| `write_bash`, `write_powershell`, `sql` (until S5) | refused (unknown) | refused (`DENIED`) |
| Unopened name holding `github` (an opened one, as Work IQ's `github-copilot-connector-*` row, passes as today) | refused | refused |
| Unopened `<server>-<tool>` of a known server, or any while a source file can't be used or the wiki isn't bound for Copilot | refused | refused |
| `<other server>-<tool>` in a wiki bound for Copilot | refused | Copilot's own policy (O1) |
| Unparseable input, guard crash | refused | refused |

No Claude tool goes on `DENIED`: Claude's command and write tools are classified; its agent and session tools (`Agent`, `Workflow`, `RemoteTrigger`, `SendMessage`, `CronCreate`) passed by the owner's earlier calls and still do. A Claude name added to `DENIED` later also goes into the template's `permissions.deny` (ADR 3: a rule where it can be expressed), with a test that keeps the two equal.

**O1 (owner's decision, 2026-12-21): in phase 1, in wikis bound for Copilot.** The tools of Copilot MCP servers that no source binds and no `copilot-reads.md` row names (`acme-get_page`) go to Copilot's prompt, as Claude's unbound `mcp__` tools go to Claude's, once the wiki is bound for Copilot (`copilot_bound`); until then the wiki behaves as today. Review round 4 found that without that condition a source bound in Claude only would have its own write tools, denied ones included, opened in Copilot. Accepted risk (owner): a new MCP server with write tools, not yet bound anywhere, reaches Copilot's prompt until it is bound, and runs unasked under `--allow-all`; a second server for a source's service that no binding names likewise, as in Claude today. The prefix match's false positive (a server `google` also covers `google-x-…`, a server `google-x`) fails closed. The parked roadmap item "Connector tools opt-in" (`docs/roadmap.md:14`) goes the other way; if it is built, it closes both clients alike.

### 1.4 Keeping `DENIED` current
A new tool now passes until it is denied, where it was refused until allowed. A dangerous one (runs commands, writes, pushes, starts an unguarded session or delegation) is caught by:
1. the client's own policy: it prompts for a tool it treats as acting (shell, write), but not for one it treats as internal (Copilot's `report_intent`, `fetch_copilot_cli_documentation`; Claude's `LSP`), and not under `--allow-all`, autopilot, assisted mode or Claude's bypass: the named risk;
2. a step in `docs/development.md` "Agents" at each client upgrade the live tests run: list the client's built-in tools, compare with `docs/guard.md` "Built-in tools", and add each dangerous one to `DENIED` with a recorded payload in `tests/fixtures/clients/`;
3. tests that pin each `DENIED` name refused and a list of recorded names (from `tests/fixtures/clients/`) plus made-up ones passing.

**Live check S5, the owner's, after phase 1 merges:** an agent run can't open a live Copilot session, and phase 1 doesn't wait for it, since `sql` stays refused either way; S5 decides only follow-ups (`sql` passing; delegate or extension tools joining `DENIED`). One interactive Copilot 1.0.129 session in a scratch wiki, Linux and Windows: the list of built-in tool names as hooks see them (delegation or cloud-agent tools by name: AGENTS.md bans `/delegate` for bypassing the push hook); whether `sql` can create a file outside its session database (`ATTACH DATABASE '<path>'`, `VACUUM INTO '<path>'`): if not, `sql` leaves `DENIED`; where Copilot loads extension and custom tools from and their name form: a repo-local load path joins the protected paths in a separate tightening PR, else the gap is named. Results in `tests/live/results.md`.

### 1.5 Docs and ADR wording (phase 1)
- `docs/guard.md:40` becomes "Built-in tools": the classes, `DENIED` with its reasons, "any other tool passes to the client's own policy", the dash and `github` rules; the long list of Copilot harmless names goes. "Left to the permission prompt" (line 65) lists unclassified tools. "Known gaps" gains: a new built-in runs under the client's own policy, which may not ask, until it is denied; any read-capable built-in other than Read, Grep and Glob (`LSP` today) bypasses `agent_only_read`; a future built-in with a dash is refused (a false positive), a future MCP form without one would pass; S5's answer on extension tools.
- ADR 3, consequence rewritten (pending acceptance, step 7): "A built-in tool the guard doesn't classify passes to the client's own permission policy, which may not ask, unless `hookjson.DENIED` names it, or it is an unopened tool whose name holds `github`, or an unopened Copilot MCP name of a server a source or `copilot-reads.md` names, or any unopened one while a source file can't be used (J2). Copilot's MCP tools of other servers go to its prompt, as Claude's do (O1). A loosening (#311): a new tool runs under the client's policy until it is denied, where it was refused until allowed." Replaces "A new built-in tool is refused until `hookjson.py` classifies it" and the last clause of "Copilot CLI's tools are sorted …"; J2's consequence "an unbound one stays refused there, where Claude prompts" becomes "an unbound tool of a known server stays refused there; other servers' tools prompt, as in Claude"; `sources/copilot-reads.md`'s first paragraph says the same; and the git-config consequence's "Only a Monitor WebSocket watch is left to the permission prompt" becomes "… and the tools the guard doesn't classify".
- The commit message names the loosening (AGENTS.md).


### 1.6 Code layout: a Copilot module (owner's decision, 2026-12-21; the rule change pending acceptance)
The checks run in both clients (no client switch); the code that exists because of Copilot moves out of `guard.py` into a guard-side module, `guard_copilot.py`. Phase 1 moves only the existing functions and the dash rule; phase 1a adds `copilot_bound`, the known-server rule and the marker there (about 120 lines once 1a is in). What moves: Copilot's MCP names (`copilot_names`, `copilot_unread`, `copilot_reads`, `copilot_read`, `guard.py:2716-2773`), the dash and known-server rules of `known_tool`, `copilot_bound`, (the `github` rule stays in `guard.py`, its message calling `save_hint`; `_UNREAD`, `guard.py:2401`, moves; the `Sources` fields stay in the class, only functions move). It imports only `contract` and `hookjson`, takes `ctx` as an argument, types only under `TYPE_CHECKING`, so no circular import. The move-only commit keeps the tests green by importing the moved names into `guard.py` (tests call `guard.copilot_read`, `guard.copilot_reads`); `tests/test_shared_helpers.py:137-146`'s import bans extend to it; a fails-closed test for a broken import, as `tests/test_run_wrapper.py:118-122` has for `guard.py`. The settings-deny read of phase 1b applies to both clients, so it stays in `guard.py`, not here. `guard.py` imports it as it imports `hookjson`; it follows the guard-side module rules (`typing` only under `TYPE_CHECKING`, no `sourcelib`), and is listed in AGENTS.md's module list. About -90 lines in `guard.py`, so its ceiling goes down, not up. Done in phase 1's PR, moving the existing functions first (a move-only commit), then the changes. **Rule change:** ADR 22 says `guard.py` "is one file by design"; this splits it by concern. Alternative if declined: the same code stays in `guard.py` as its own section, and its ceiling is raised.

## 1b. The wiki's settings denies in the guard (phase 1b; owner's decision, 2026-12-21)

**Goal.** The user's own `permissions.deny` rules in the wiki's settings hold in Copilot too, which reads no rules (gap A: in Copilot the guard is the only deny layer). ADR 3's rule, a protection in the permission rules where they can express it, then holds in both clients: the rule is written once in `.claude/settings.json`; Claude enforces it, and the guard enforces it for both.

**Mechanism.** `Sources` (the guard's per-call view of the wiki, `guard.py:16xx-18xx`) also reads `<wiki>/.claude/settings.json` and `<wiki>/.claude/settings.local.json` when they exist, and after the instances (so a source deny keeps its own message: `setdefault` keeps the first reason), feeds each `permissions.deny` line to the existing `add_deny(rule, why, mcp)`; the read is the guard's own `json` load (no `sourcelib`, ADR 22), with a parity test against `sourcelib.settings_rules` and a BOM treated as `settings_rules` treats it (`guard.py:1687-1700`), the reason naming the file: "denied by the wiki's settings (`.claude/settings.json`: `<rule>`)". So the same machinery as for source denies:
- `Bash(...)` / `PowerShell(...)`: a command pattern matched in every shell tool (`deny_pattern`; a prefix, or with `*` inside its literal parts in order; wider than Claude's anchored match, so it may refuse more, never less: a deny written for Claude's anchored match is matched anywhere, so `Bash(rm *)` also refuses `git rm`, `Bash(curl *)` refuses `grep curl` and a commit message naming curl, and `Bash(*)` refuses every shell call, the call form and the diagnostics included; these examples go into `docs/guard.md` and the `check-settings` INFO line).
- MCP rules (`mcp__<s>__<t>`, `mcp__<s>`): under every name the tool can have, the Claude local name, the claude.ai cloud names of `connectors.md` and Copilot's `<server>-<tool>` (`add_tool_names`, `guard.py:1704-1731`); their dashed servers join the known servers of O1.
- Any other rule (`Read(...)`, `Edit(...)`, `WebFetch(...)`, a bare tool name): Claude's alone, as for source denies today. Named in `docs/guard.md`: in Copilot such a deny doesn't hold; `check-settings` lists the wiki's deny lines the guard doesn't enforce, as INFO.
- Not read: `~/.claude/settings.json` (the user's own file, outside the wiki, may hold rules for other projects; and it isn't protected by the guard as the wiki's are); `allow` and `ask` lines (allows go to Copilot through phase 2).

**Protection.** Both files sit under `.claude/settings`, which the guard already protects in shell text and writes (`docs/guard.md`, "Plugin and source files"), so a session can't drop a deny. The guard reads them only from the wiki's root, as it reads `.claude/sources`.

**Failure.** A settings file that isn't UTF-8 JSON, or whose `permissions.deny` isn't a list of strings, makes the wiki **broken** (`set_broken`), as an unusable instance file does: every shell and write call is refused except the read-only diagnostics (`broken_sources`, `guard.py:2370-2377`), and every unopened dashed name too; `wiki-check` names the file. Fail closed (ADR 3: a check that can't read its input must not wave calls through); Claude, which ignores a broken file, would otherwise run with neither its rules nor the guard's.

**Cost.** One open and parse per call that loads `Sources` (0.03 ms measured for a 4.4 KB file with about 120 rules, against about 43 ms for a whole guard run, 2026-12-21); calls that don't load `Sources` (the undashed short cut) don't read it; main-session reads do load it (`agent_only_read`). A bare-tool deny stays Claude's alone: checking it in the short cut would bring the read back to every call.

**Claude.** A deny already held by Claude now also holds in the guard: a second layer, and the guard's wider shell match may refuse a command Claude's anchored rule lets through (named as a false positive; the fix is the same as for source denies, rephrase). No client switch.

**Tests.** `tests/test_guard_denies.py`: a settings `Bash(...)` deny refused in Bash and PowerShell; an `mcp__s__t` deny refused under its local, cloud and Copilot names; `mcp__s` refuses every tool of `s` and Copilot's `s-*`; `settings.local.json` read too; a `Read(...)` deny not enforced; no settings file, no change; a broken file makes the wiki broken (shell refused, diagnostics pass); the file outside the wiki root is not read. `test_code_size.py`: the guard ceiling. The INFO line for unenforced denies goes to `wiki_settings.report` (`sources.py` is at its 788 ceiling). Also: `mcp__s__*`, `Bash(git push:*)`, `Bash(git push)` forms; the parity cases; a source deny and a settings deny for the same tool give the source's message.

**Also named:** reading `settings.local.json` while Claude Code writes it can refuse one call (rare); a broken `settings.json` in Claude usually means no guard runs at all (Claude ignores the file's hooks too).

**Size.** About +25 lines in `guard.py` (the read, the loop, the broken case), +5 in `sources.py` or `wiki_settings.py`; tests about +120.

## 2. The wiki's allows for Copilot (phases 2a, 2b)

### 2.1 Command
`wiki.py copilot-allows [--write]`, run by the user in a terminal from inside the wiki, in the call form's shape (`python3 -I -S -X utf8 '<plugin>/scripts/wiki.py' copilot-allows --write`; `py -3 …` on Windows), as `install-source-file` is (`docs/setup.md:62`). New module `copilot_allows.py` (core and thin `main`, ADR 22), about 220 lines, importing `sourcelib` and `contract`; listed in AGENTS.md's module list.
- Without `--write`: prints the location key, the file, the entries it would add and the Claude allows it skips and why; writes nothing; exit 0 when up to date, 1 when something would be added.
- With `--write`: the same, then merges and writes; up to date: no write.
- Terminal only, twice over: `_NOT_CALLABLE["copilot-allows"]` (`guard.py:494`, "the user writes Copilot's saved approvals, in a terminal outside the session"), and the command refuses when `CLAUDECODE` or `COPILOT_CLI` is set (`install_source.SESSION_VARS`, `install_source.py:307`).

### 2.2 Source of truth: the wiki's Claude allows, and its bindings for MCP
Two sources, split by kind:
- **MCP approvals** come from the bound `mcp:<server>/<tool>` items of every instance's `reader` list, `@copilot` or not, minus `reader_deny` (`contract.reader_entry`): exactly the names the guard opens in Copilot (`copilot_open`). Not from `mcp__` lines in settings.json: an `@copilot` item gives no Claude rule (`contract.py:250-251`, `reader_item` returns None, `contract.py:363-369`), and a reader plugin is bound in Copilot exactly that way (`docs/guard.md`, "Readers from plugins"), while its Claude literal `mcp__plugin_onenote_onenote__page` would split into a wrong `serverName`.
- **Command and path approvals** come from the wiki's `.claude/settings.json` `permissions.allow` (parsed by `sourcelib.settings_rules`, `sourcelib.py:1250`), plus each rule `sourcelib.needed_rules` asks for that is met only in `~/.claude/settings.json` (`sourcelib.user_rules`, `sourcelib.py:1009`), as `check-settings` counts it met; and its `permissions.deny` for the cover rule below. Local names only (Copilot has no cloud names). This mirrors the settings file the user already keeps, "along the same line as `.claude/settings.json`"; the settings file is protected from the session (`docs/guard.md:82`) and the user runs the command, so a session can't widen Copilot through it. (Design B's computed need set is used for MCP, above; for commands and paths it was rejected: it would leave Copilot asking for allows the user chose for Claude.)

### 2.3 Mapping: never wider than the Claude rule
| Claude allow | Copilot entry | Condition |
|---|---|---|
| `Bash(<w1> <w2> *)` (also `PowerShell(…)`, `:*` forms) | `{"kind":"commands","commandIdentifiers":["<w1> <w2>"]}` | `<w1>` keyed by first subcommand in Copilot (git, gh, npm, …: spike S1), plain words |
| `Bash(<w1> *)` | `{"kind":"commands","commandIdentifiers":["<w1>:*"]}` (spelling S1) | plain word; for a subcommand-keyed `<w1>` (`Bash(git *)`) the same, if S1 shows `git:*` is that wide and no wider, else skipped |
| A deeper rule (`Bash(gh issue view *)`), a path, glob or quote, a local `.sh` wrapper rule | skipped, "Copilot asks" | Copilot would match it wider (`gh issue` approves `gh issue close`; a wrapper's identifier is `bash`) |
| An allow whose Copilot match covers a `permissions.deny` rule | skipped, naming the deny | Copilot holds no deny |
| A bound `mcp:<s>/<t>` item (2.2) | `{"kind":"mcp","serverName":"<s>","toolName":"<t>"}` | the guard's own test (no `github` in the Copilot name before its last `-`, `guard.py:1816-1817`), so no approval is written for a name the guard never opens; a tool bound with limits keeps them in the guard |
| `mcp__…` lines in settings.json | skipped | MCP comes from the bindings |
| `Read(<dir>/**)` | skipped, "Copilot asks" (spike S2: no path-scoped `read`; `allowed_directories` not used, the owner's decision 2026-12-22) | an allowed directory may be path access for every file tool, wider than the rule |
| `Edit(…)`, `Write(…)` | skipped unless S2 finds a path-scoped `write` | a bare `{"kind":"write"}` approves every write in the location |
| Cloud names, `WebFetch(…)`, anything else | skipped | no Copilot counterpart |

Template rules: `git status/diff/log` are read-only, already unasked in Copilot (S1 confirms; then skipped); `git add`, `git commit`, `pdftotext` map. Every bound `mcp:` item, `@copilot` ones included, maps to an `mcp` approval. An item bound for Claude may name a server Copilot doesn't have: that approval does nothing and costs nothing. The command's value is where no prompt has been answered yet: after `init` and `add-source`, and on a new machine; in `bind-reader`, the user's "don't ask again" answers during the tests already save the read tools.

### 2.4 File, location key, merge
- File: `$COPILOT_HOME/permissions-config.json` when `COPILOT_HOME` is set (absolute, the guard's validity rule, `guard.py:1061-1070`), else `<home>/.copilot/permissions-config.json` (the `home()` of `sourcelib`). The folder must exist ("start Copilot once first").
- Location key: the main worktree's root (`git rev-parse --path-format=absolute --git-common-dir`, its parent when it ends in `.git`, else `--show-toplevel`; `wiki_settings.clean_env()`), so linked worktrees share it. An existing key is matched by `normcase(normpath())` and kept as Copilot wrote it; a new one is written in Copilot's own spelling (S3).
- Merge: missing file → `{"locations": {}}`. Not UTF-8 JSON, or `locations`, the entry or its lists of the wrong type: refused, nothing written. An identifier counts as present when any `commands` entry lists it (Copilot saves a compound command's identifiers in one entry); the missing ones are appended as one entry; other approvals by dict equality, directories by `normcase`. Append only; keep every other key, entry and location in order; never remove. Idempotent.
- Write: the old bytes to `permissions-config.json.bak`, a temp file in the folder, `os.replace`. Every run warns: close Copilot sessions in this wiki first (Copilot may rewrite the file from its own copy, S4); the drift report shows a lost write.

### 2.5 Drift and skills (phase 2b)
- `copilot_allows.report(root, plugin)`, levels like `wiki_settings.report` (`wiki_settings.py:144-171`): nothing when no Copilot folder exists (a Claude-only machine); OK; INFO "N of the wiki's allows aren't in Copilot's saved approvals; Copilot will ask for them", fix: the terminal line; INFO when the file can't be read. Never FAIL (prompts lost, not protection). It reports only this location's counts and entries.
- `wiki-check` gets that line (about +4; the ceiling raised again, with the reason "#311: Copilot's saved approvals"). `check-settings` stays Claude's only (`sources.py` at its 788 ceiling).
- Skills: `init` step 6 (`init/SKILL.md:121`), `add-source` after the settings lines (`add-source/SKILL.md:62-75`), `bind-reader` at its end, after the verify step (`bind-reader/SKILL.md:79,84-92`), not in the settings round, which would stop a Copilot session mid-flow; step 6's advice stays, reworded: "in Copilot, at each bound read tool's first prompt choose 'Yes, and don't ask again' (never for a write tool); the line at the end saves the rest": "after the settings lines are in `.claude/settings.json`, if the wiki is used from Copilot: close Copilot, and run in a terminal: <line>". The line is the `{wiki}` call line with `copilot-allows --write`; the skill gives it, ready to paste.
- `docs/setup.md` "Copilot only": one step after the settings file; `docs/sources.md:26`: one clause.

## 3. Platforms, clients, existing wikis
- Linux, Git Bash, PowerShell: the guard change is pure Python, no `hooks.json` or launcher change. `copilot_allows.py`: `os.replace`, `os.path`, `CONIN$` not needed (no prompt; the dry run is the confirmation).
- No client switch: the same `DENIED` and name rules whichever client sent the call; Claude never sends dashed names.
- Existing wikis: phase 1 needs nothing. Phase 2b: `wiki-check` tells a Copilot user to run the line once per wiki (and after a new binding). Claude users see the LSP change only.

## 4. Tests (ADR 6: in-process, fakes only)
- Phase 1: the kind tables change from `harmless` to `unknown` (`tests/test_guard_input.py:222-235`, `tests/test_guard.py:347-422` `hookjson/parse-*` and the `HARMLESS` subset asserts); `test_guard.py:1170-1176`, `test_proton_contract.py:181`, `test_guard_denies.py:224,655-660` pin `known_tool` for dashed names and stay. `tests/test_guard.py` `test_harmless_*` become `test_denied_list` (no `_KINDS` tool on it; `write_bash`, `write_powershell`, `sql` refused) and `test_unknown_passes` (former `HARMLESS` names, `LSP`, `web_fetch`, `fetch_copilot_cli_documentation`, `NoSuchTool`; no wiki and a broken wiki). Fixtures: `block-unknown-tool` → `pass-unknown-tool`, `block-lsp` → `pass-lsp`, `write_bash` and `write_powershell` refused with the new message, `create_github_pr` refused, Monitor ws watch passes, a string `tool_input` for an unknown tool still refused as unparseable. The dashed-name tests (`test_copilot_reads.py:130-203`, `test_guard_copilot_names.py:225-320`, `test_google_contracts.py:327`, `test_onenote_contract.py:227`) stay for known servers: the MCP regression set; the one intended flip is an unknown server (`google_x-get_thread`, `test_copilot_reads.py:134`), now passing. New fixtures: `pass-copilot-other-server` (`acme-get_page`), `block-copilot-unknown-broken` (a dashed name in a broken wiki), `block-copilot-github-mcp-server`, a prefix case (`google` bound, `google-x-…` refused, `google_x-…` passes). A test that an undashed unknown touches neither `.sources` nor `copilot_reads()` (a Context whose both raise), for a former `HARMLESS` name and `NoSuchTool`, in a wiki with instances.
- Phase 2a: `tests/test_copilot_allows.py` against a fake `COPILOT_HOME` in `tmp_path`: one case per mapping row, the deny cover, the never-wider skips; merge keeps other locations, other keys and the user's entries, appends only what is missing, is idempotent (bytes equal), leaves a `.bak`; a malformed file stays byte-for-byte; a missing file is created; the key in a linked worktree (real `git worktree add`) is the main root; Windows key matching by normcase (Windows CI); refused with `CLAUDECODE` set; an invalid `COPILOT_HOME` refused. A guard fixture: `copilot-allows` from a tool call is refused with its `_NOT_CALLABLE` reason. `bash tests/run-tests.sh --e2e` (a call-form list changes).
- Phase 2b: `tests/test_wiki_check.py`: no Copilot folder, no line; complete, OK; missing, INFO with the line; unreadable, INFO.

## 5. Delivery
| Step | Content | Ships alone because |
|---|---|---|
| Phase 1 (one PR) | `DENIED`, `HARMLESS` gone, the short cut as `decide`'s first statement, `known_tool` with the `github` and dash rules (every unopened dashed name still refused), `guard_copilot.py` as a move-only commit first (1.6), tests, `docs/guard.md`, `docs/development.md` upgrade step, ADR 3 wording | fixes the #281/#282/#304 kind by itself; `DENIED` holds everything refused today that may be dangerous; if the ADR 22 change is declined, the same PR without the move |
| Phase 1a (one PR) | O1: `copilot_bound`, known servers, the `copilot_names` marker (contract validation, `bind-reader` in both clients), the `wiki-check` INFO line (`wiki_check.py` ceiling 675 raised here with the reason), the dashed-name fixtures, ADR 3 and 23 wording for O1, `copilot-reads.md` text | needs phase 1; a further loosening, named in its commit |
| Live check S5 (the owner's, after phase 1; 1.4) | Copilot's tool list, `sql`, extension tools | follow-ups only: a `DENIED` change is its own PR |
| Phase 1b (one PR) | 1b: the settings denies in the guard, tests, `docs/guard.md`, ADR 3 and 23 wording | independent of phase 1 and 2; a tightening |
| Spike S (before 2a, parallel with phase 1) | live on Copilot 1.0.129, Linux and Windows, a scratch wiki; results in `tests/live/results.md`. S1: `commandIdentifiers` saved for `git commit -m x`, `git add a`, `pdftotext a b`, `git:*`'s width, and which commands are read-only unasked; S2: what is saved for a read or write outside the wiki (path-scoped `read`/`write`), and which kinds (read, write, shell) an `allowed_directories` entry spares; S3: the key's spelling on Windows and for a linked worktree; S4: whether Copilot rereads the file at start and overwrites outside edits | S1-S2 decide mapping rows (an unsafe row becomes "skipped", nothing else changes) |
| Phase 2a (one PR) | `copilot_allows.py`, `wiki.py` dispatch, `_NOT_CALLABLE`, tests, `docs/setup.md`, ADR 23 consequence | usable by hand without reports |
| Phase 2b (one PR) | `report`, the `wiki-check` line, the skills, `docs/sources.md` | needs 2a |

## 6. Removed, simplified, size, ADRs
- Removed: `HARMLESS` and its tests, the "added to the guard's list" refusal, the per-tool PRs, most of `docs/guard.md:40`'s name list, nothing in bind-reader (its first-prompt advice stays, reworded).
- Added: `DENIED` (3 names), `known_tool`, `decide` and the known-server sets about +22, `copilot_allows.py` about 220, `wiki.py` and `wiki_check.py` about +10, skills about +3 lines each, tests about +350.
- ADR 3 consequence (1.5; accepted 2026-12-21). ADR 3, new consequence (phase 1b; pending acceptance): "The guard also enforces the wiki's own `permissions.deny` rules (`.claude/settings.json` and `settings.local.json`) as it enforces source denies: shell patterns and MCP names under every name; other rule forms are Claude's alone. A broken settings file makes the wiki broken. A tightening." ADR 23's "In Claude a source deny holds twice…; with them off … as every deny does in Copilot" extends to the wiki's settings denies. ADR 23 consequence (phase 2a): "The wiki's allows reach Copilot through its saved approvals: `wiki.py copilot-allows`, run by the user in a terminal, adds the wiki's Claude command and path allows, none wider than its rule, and its bound `mcp:` items, to the wiki's location in `permissions-config.json`, never removing one; denies stay in the guard, since Copilot reads none."

## 7. Risks and open checks
1. A new dangerous built-in runs under the client's own policy until it is on `DENIED`: unprompted when the client treats it as internal, even in default mode, and under auto approval (Copilot `--allow-all`, autopilot, assisted; Claude bypass or auto mode). The price of the owner's choice, stated in ADR 3; caught by the upgrade step.
2. The dash rule rests on naming conventions: a future dashed built-in is refused (fixable), a future dashless MCP form would pass (S5 and the upgrade step watch).
3. Copilot rewrites the file and drops the additions (S4): prompts only; `wiki-check` shows it.
4. A mapping wider than the Claude rule (S1, S2): such rows are skipped.
5. Read-capable built-ins other than Read, Grep and Glob (`LSP` today) bypass `agent_only_read`: a named gap; a follow-up can classify one as a read once its input is recorded.
6. Copilot extension and custom tools with undashed names now pass (S5 records where they load from).
7. The approvals file format is undocumented: the command refuses what it doesn't recognise and writes nothing.
8. O1 trusts the Copilot names a binding supplies: a `@copilot` item or a marked plain item with a wrong key leaves the source's real Copilot server unknown, so its tools prompt. The binding is made in Copilot from the names Copilot sends, so a wrong key means a hand edit. The prefix match: a known server that is a prefix of another's key refuses the other's tools too (fails closed).

## Rejected alternatives (graded)
| Design | Gate | Maintenance 40% | Requirements 25% | Safety 20% | Setup 15% | Score |
|---|---|---|---|---|---|---|
| A: smallest change (flip in place, settings.json as source, known-server rule for dashed names) | pass | 3.5: three ceilings, a prefix rule in the guard | 4.5: also opens other servers' dashed tools | 3: other servers' tools to the prompt | 4 | 3.73 |
| B: one need set rendered for both clients | pass | 4: smallest guard diff, but two commands | 3.5: user's own allows not mirrored | 3.5: every dashed name stays closed | 4 | 3.78 |
| Distilled: B's guard (with A's known-server rule, O1) and MCP source, A's command and path source and single command | pass | 4.5 | 4 | 3.5 | 4 | 4.05 |

Also rejected: a shared data file for the built-in list (read at every call, a new fail-closed mode that blocks every new tool again, nothing outside the guard reads it); an `ask` reply or an input-shape check for unknown tools (owner's answer); writing Copilot's file from the session-start hook or the session (the file is protected; Copilot is running then); deny rules in `permissions-config.json` (Copilot reads none there).

## Evidence
- Copilot CLI 1.0.129: `copilot help permissions`, `copilot help config`; https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/allowing-tools ; https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference . A real file's structure (values hidden): `locations.<path>.tool_approvals[]` with kinds `commands` (`commandIdentifiers`), `mcp` (`serverName`, `toolName`), `write` (no path).
- Code: as cited per section.

## Review outcomes
Round 1 (0 blocker, 6 major, 8 minor; all checked against the code, all folded in):
- M1 short cut placed vaguely, would load the sources for every former `HARMLESS` call: now `decide`'s first statement, with the safety proof and a test that nothing is loaded (1.2, 4).
- M2 settings.json misses `@copilot` bindings and maps plugin readers to a wrong server: MCP approvals now come from the bound `mcp:` items (2.2, 2.3).
- M3 `DENIED` shipped before the spike that decides it: `sql` on `DENIED` until S5 clears it (1.1, 1.4, 5); round 2 moved S5 after phase 1, as the owner's live check.
- M4 "the client's prompt" overstated: wording is "the client's own policy, which may not ask" (1.3, 1.4, 1.5, risk 1).
- M5 Copilot extension and custom tools: S5 records their load path; a repo-local path is a separate tightening, else a named gap (1.4, risk 7).
- M6 `allowed_directories` may be wider than `Read`: mapped only if S2 shows read-only, else skipped (2.3).
- m1 identifier coverage across entries (2.4); m2 `Bash(git *)` row (2.3); m3 both ceilings raised, with reasons (1.2, 2.5); m4 the missed tests (4); m5 ADR 3 wording, "unopened", and the Monitor sentence (1.5); m6 bind-reader line at the end (2.5); m7 the "unaccounted approvals" listing dropped (2.1); m8 pass-list from recorded names (1.4).

Round 2 (0 blocker, 1 major, 5 minor; all folded in):
- M1 bind-reader contradiction: step 6's first-prompt advice stays, reworded; the command's value is stated as init, add-source and a new machine (2.3, 2.5, 6).
- m1 `sql` moved from the pass test to the deny test (4); m2 the mapping uses the guard's own `github` test (2.3); m3 an approval for a server Copilot lacks is harmless, said (2.3); m4 S5 is the owner's live check after phase 1, which doesn't wait for it (1.4, 5); m5 stale counts, the ADR 23 wording, risk numbering and the grade row fixed.

Round 3: ready; two wording fixes (the `sql` comment, the bind-reader advice naming Copilot's option) folded in.

Owner's decisions at the hand-back (2026-12-21): the ADR 3 change accepted; O1 in phase 1.
Post-review change for O1 (coordinator, not reviewed by the design reviewer; phase 1's PR review covers it): known servers include deny items' dashed servers; the literal-only binding case is risk 8.

Owner's decision (2026-12-21, after the hand-back): Copilot's allows stay in `permissions-config.json` (phase 2); the guard also enforces the wiki's settings denies (phase 1b). Post-review addition, sent to the reviewer as round 4.

Round 4 (0 blocker, 1 major, 9 minor): M1 O1 could open a source's own write tools when its Copilot server is unknown: the owner chose "option 1 with a marker" (`copilot_bound`, 1.2); m1 deny servers collected in `add_tool_names`; m2 outside a wiki root, said; m3 false-positive examples; m4 read order; m5 own JSON read with a parity test; m6 two cases named; m7 cost wording; m8 bare-tool denies stay Claude's; m9 the INFO line in `wiki_settings.report`, ceilings per PR, the 1b tests. Owner also chose a separate guard-side module for the Copilot code (1.6; rule change pending).

Round 5 (0 blocker, 1 major, 6 minor): M1 a whole-instance marker could vouch for a server added later in Claude: the marker lists servers, and `copilot_bound` is per operation (1.2); m1 newer-form and deny-only instances (1.2); m2 known servers only close (1.2); m3 confirmed; m4 module details (1.6); m5 one size figure; m6 phase 1 split into 1 (opt-out and the move) and 1a (O1), the settings-deny read stays in `guard.py`, the `wiki_check.py` ceiling raised in 1a.

Round 6: ready (0 blocker, 0 major); m1 bind-reader drops removed servers from the marker; m2 1.6 says what phase 1 and 1a each put in the module. Reviewer's grades: maintenance 4, requirements 4.5, safety 3.5, setup 3.5, weighted 3.95.

## Owner's acceptances (2026-12-21)
- ADR 3, unknown built-ins pass (a loosening): accepted.
- ADR 3, the wiki's settings denies enforced by the guard (a tightening; a broken settings file makes the wiki broken): accepted.
- ADR 22, `guard_copilot.py` split from `guard.py`: accepted.
- AGENTS.md module list, `guard_copilot.py` (guard-side) and `copilot_allows.py`: accepted.
- ADR 11 / ADR 3 (J2), the `copilot_names` instance key and O1 in wikis bound for Copilot: accepted.
