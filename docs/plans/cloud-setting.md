# Plan: a per-wiki setting that turns cloud sessions on or off

Status: design, 2026-12-16, from the decisions D1 to D21 (section 12) (taken with the owner and the coordinator; not reopened here), with one design review folded in (section 11). Indexed in [the roadmap](../roadmap.md) by the item **A setting that turns cloud sessions on or off for each wiki**, which gets a link here and is removed when the last task is done. This file is deleted with it; the decisions land in `docs/adr.md` (section 5).

## 1. Goal

Two purposes:

1. **Cloud use is a choice per wiki.** A wiki does wiki work in a Claude Code cloud session (`CLAUDE_CODE_REMOTE=true`: claude.ai/code on the web or phone, a routine) only when its committed `.claude/settings.wiki.json` says `{"cloud": {"enabled": true}}`. Today any cloud environment that loads the plugin runs any wiki it is given, and one environment serves several wikis (`plugins/wiki/cloud/SETUP.md`, Setup step 3).
2. **Clean settings for wikis that stay local.** ADR 17 has `{wiki} sources settings` print every rule of a paired connector under its local name and again under each cloud name (three times for Microsoft 365 and Atlassian), `check-settings` asks for those lines, and `sources show` lists the cloud names. With cloud sessions off, none of them do (D4, D17).

It is a guardrail against work there by mistake, not a privacy boundary (D6, D15): the repository is in the VM before any hook runs, through the Claude GitHub app's repository access or a `claude --cloud` upload.

## 2. The design

### 2.1 The setting
In `.claude/settings.wiki.json` (one JSON object, one section per feature; `save` is the other):

```json
{"cloud": {"enabled": true}}
```

- Read **from HEAD only** (D2), never the working tree. A change counts once committed; a session can't write the file (the guard protects `.claude/settings*`) and a change reaches the remote only with the user's permission (ADR 18).
- **On** only when the blob is UTF-8 JSON, an object, whose `cloud` is an object with `"enabled": true` (D3). **Off** in every other case.
- **Malformed** (D12): `cloud` present but not an object, or `cloud.enabled` present but not a boolean. Off, and a FAIL in `wiki-check`. Unknown keys in `cloud`: ignored, INFO.
- A blob over 64 KiB counts as malformed (off), as the guard caps its read of the file.

### 2.2 The one reader: `plugins/wiki/scripts/wiki_settings.py` (new)
Every script that touches the setting goes through this module; the guard doesn't read it (D5, D12). A new module because the modules that would hold it are at their ceilings (`tests/test_code_size.py`: `save.py` 1025, `sourcelib.py` 1418, `sources.py` 741, `wiki_check.py` 634), and it is the cloud setting's one home: about 120 lines with the wording moved in. It imports no plugin module (so `sourcelib.py` can import it without a cycle). Core style (ADR 22): typed arguments, a result, no printing; it never raises for a bad file (fail closed means off, not a crash).

```python
CONFIG = ".claude/settings.wiki.json"            # moved from save.py; save.CONFIG stays as an alias
MAX_BYTES = 65536
CLOUD_NOTE, SETTINGS_CLOUD = ...                  # moved from sourcelib.py (the cloud wording, D21)
CLOUD_OFF = "cloud sessions are off for this wiki (%s); turn them on in a local session: the plugin's cloud/SETUP.md, \"Turn cloud sessions on\""

class Cloud(NamedTuple):
    on: bool
    why: str            # "" when on; else the reason (below)
    errors: list[str]   # malformed values, for wiki-check's FAIL
    unknown: list[str]  # unknown keys, as `cloud.<key>`

def clean_env() -> dict[str, str]: ...           # moved from save.py unchanged; save imports it
def cloud_of(blob: bytes | None) -> Cloud: ...   # pure: the setting from the file's bytes at HEAD (None: no file at HEAD)
def cloud(root: str) -> Cloud: ...               # HEAD's blob in root (_head_blob), cached per root
def in_cloud(env: Mapping[str, str] | None = None) -> bool: ...  # CLAUDE_CODE_REMOTE, case-insensitive "true"
def off_here(root: str, env: Mapping[str, str] | None = None) -> str | None: ...  # in a cloud session with cloud off: CLOUD_OFF % why
def report(root: str) -> list[tuple[str, str, str]]: ...  # wiki-check's lines (level, text, fix), from HEAD's blob
```

- **Reading HEAD, reused not duplicated:** `save.py` reads the file through its own `Git` (cleaned environment, hooks off) and keeps doing so, since it also checks the working tree against it. What moves is what both need: `CONFIG` and `clean_env()` (about 17 lines out of `save.py`, which pay for its gate). `cloud(root)` reads through a private `_head_blob(root)` (not named `git`, `git_out` or `read_text`, which `test_no_copies` reserves for `sourcelib`): `git -C <root> cat-file blob HEAD:<CONFIG>`, stdin closed, `env=clean_env()` (so an inherited `GIT_DIR` or `GIT_INDEX_FILE` can't point it elsewhere), `timeout=10` as `session_start.commit()` uses; any failure is "no file at HEAD". `cat-file` runs no hook and no filter.
- **Cache:** one read per process and root (`_cloud: dict[str, Cloud]`); `tests/conftest.py`'s `reset_modules` clears it, and the tests' `cloud_on(w)` helper clears it too.
- **One predicate for the gates:** `in_cloud()` replaces `sources.remote()` and `save.py`'s exact `== "true"`, for every gate of this plan (sources, save, session start). `save.py`'s origin check then also fires for `TRUE`, a tightening named in T1's commit. Two others stay as they are and are named in the new decision: `readers.session()` (the surface, Copilot first; unchanged) and `cloud_update.py`'s exact check (ADR 19, a hook that fails open; unchanged, D13).
- **Why-texts** (`Cloud.why`, in `CLOUD_OFF` and `wiki-check`):
  - `no committed .claude/settings.wiki.json`
  - `the committed .claude/settings.wiki.json is not UTF-8 JSON` (a BOM or a UTF-16 file from a Windows editor lands here; `save` refuses such a file too)
  - `the committed .claude/settings.wiki.json is not a JSON object`
  - `no \`cloud\` section in the committed .claude/settings.wiki.json`
  - `\`cloud.enabled\` isn't true in the committed .claude/settings.wiki.json`
  - `the committed .claude/settings.wiki.json is invalid: <first error>` (`\`cloud\` must be a JSON object`, `\`cloud.enabled\` must be true or false`, `over 64 KiB`)
- `test_no_copies` gains `wiki_settings.py` as the one home of `clean_env` and `CONFIG`, and checks the guard doesn't import it.

### 2.3 The cloud-name rules
`sourcelib.cloud_setup(root, plugin)` gains `cloud: bool | None = None` (None: `wiki_settings.cloud(root).on`); `needed_rules` takes and passes the same keyword. When off, after the pair table is read and `wiki_binding_error` has run (a binding mix stays an error, D18), it returns `({}, set())`, so no rule gets cloud names. That covers `needed_rules`, hence `sources settings`, `check-settings`, `settings_check` (which `wiki-check` and `install-source-file` call), `sources settings <type> --key`, and `cloud_missing`.

Paths that read the pair table directly, and what each does when off:
- `sources._cloud_lines`: finds no cloud line in the rules, since none are generated; the `SETTINGS_CLOUD`/`CLOUD_NOTE` note isn't printed. Moves to `readers.py` (2.6).
- `wiki_check.source_rules` (`wiki_check.py:220`) and `install_source.py:291`: add `CLOUD_NOTE` only when a missing rule is a cloud name; with none missing when off, no note. Unchanged code.
- `readers._cloud` (`readers.py:166-171`): used only in a `claude-cloud` session, where an off wiki is stopped before it is reached (2.4). Unchanged.
- `readers._names_block` (`readers.py:348-373`, `sources show`): changed (D17, below).

**A binding written in a cloud name** (`connectors.md`: "taken as it is, and serves only the cloud"; `_free_of`, `reader_rules`): when off, its line stays (it is the binding, rendered as written), no cloud name is added and no cloud note is printed. It keeps counting only from the wiki's own settings: today `needed_rules` excludes such lines from the `reader` set with `is_cloud(rule, pairs)`, which would be false with the empty pairs of the off case. So `needed_rules` classifies with the table it read (`wiki_pairs`), not with the rendering pairs: `cloud_setup` returns the table alongside, or `needed_rules` keeps its own `table = wiki_pairs(...)` for `is_cloud`. Tested.

**Stale rules.** `stale_rules(need, have)` would call every present cloud-name allow stale when `need` has none, with wording ("no source uses them") that is false. Both callers (`check-settings`, `wiki-check`'s `stale`) compute stale against `needed_rules(..., cloud=True)`, so cloud-name lines appear only in the D11 block.

Size: `sourcelib.py` gains about 6 lines and loses the two cloud-wording constants (about 9 lines, moved to `wiki_settings.py`; their users import them from there), so it stays within its ceiling (D21).

### 2.4 Behaviour per command

| Command | Off | On |
|---|---|---|
| `sources settings` (any form) | Local-name rules only; no cloud note (D4) | As today |
| `sources check-settings` | Cloud-name lines not required; present ones listed as no longer needed (INFO, never a failure, D11) | As today |
| `sources show`, local | No cloud names; one line saying cloud sessions are off (D17) | As today |
| `sources list/select/due`, local | Unchanged | Unchanged |
| `sources list/show/select/due`, cloud session | Every source stops, `raw` included (D18) | As today |
| `save` (every form), local | Unchanged | Unchanged |
| `save` (every form, `--update` included), cloud session | Refused before anything else (D20) | As today |
| session start `status`, cloud session, in a wiki | The stop line replaces the sync status (D18, D19) | As today |
| session start `status`, cloud session, not a wiki | As today (D19) | As today |
| `wiki-check` | Reports the setting (OK/INFO/FAIL) | Reports it |
| guard, `cloud-update`, `sync-status` | Unchanged (D5, D13) | Unchanged |

**`check-settings`, off.** When the wiki's bindings name a paired connector (`wiki_pairs` non-empty), one line after `misspelled keys`:
```
cloud sessions: off for this wiki, so its cloud-name rules aren't needed (.claude/settings.wiki.json, `cloud`)
```
and when the settings hold cloud-name lines the bindings would need with cloud on (lines of `needed_rules(..., cloud=True)` that are cloud names, present in `have`):
```
no longer needed (cloud sessions are off for this wiki; remove them, or keep them for when you turn cloud sessions on):
  deny: mcp__Gmail__send_message
  ...
```
Only lines the wiki's own bindings would generate are named; a hand-written cloud deny for a connector no source uses (SETUP step 4's advice) is never listed. With cloud on, `cloud sessions: on for this wiki` on the same spot, again only with a non-empty table, so wikis without paired connectors get no new line. Exit code as today (the block never fails). `wiki-check` doesn't repeat the D11 block: its `stale` INFO leaves cloud names out (2.3) and its cloud line (below) points to `check-settings`.

**`sources show`, local, off (D17).** `_names_block` takes a `cloud: bool` (from `wiki_settings.cloud(root).on`): off, it prints `Reader tools (cloud sessions are off for this wiki, so no cloud names):` and each item without its `; cloud: …` part. On, as today. The `Reader surface (this session: local)` line stays.

**`sources`, in a cloud session with cloud off: one gate, early.** `Wiki.__init__` sets `self.cloud_off = wiki_settings.off_here(self.root)` (None locally: no git call outside the cloud). Then, before any per-key work:
- `list`: after the heading, `Cloud sessions are off for this wiki: no source runs here (<CLOUD_OFF>).`; `raw` and every instance (unknown type, invalid, other platform or not) end with `available here: no (cloud sessions are off for this wiki)` in place of today's availability; manual keys unchanged.
- `show <key>` and `show raw`: first statement after the usage check, `Die("source '<key>' isn't available in this session: " + CLOUD_OFF % why)`, exit 1, before `_instance` (so no "invalid" or "isn't available on" refusal comes first).
- `select`: the same refusal, first, before any reader call.
- `due`: every key, `raw` included, under **Skipped** with `cloud sessions are off for this wiki`, in today's order; nothing due, nothing under Not due. The first line of the output is the `list` line above.
- `catalog`, `contract`, `settings`, `check-settings`: unchanged (they read; SETUP's checks use them).
- So `cloud_blocked`'s "Check needed: cloud rules missing" is never reached when off (D4).

**`save`, in a cloud session with cloud off (D20).** `run()` reads `blob = g.blob("HEAD:" + CONFIG)` once, right after `Git()`, and passes it to the gate and to `load_config(g, blob)` (which loses its own read), so the git call counts pinned in `tests/test_save.py` (17 in `test_cloud_origin`) don't change. The gate, before the merge-in-progress check, every form:
```
save: refused: cloud sessions are off for this wiki (<why>)
Nothing was merged or pushed. Turn them on in a local session (you, not Claude): the plugin's cloud/SETUP.md, "Turn cloud sessions on".
```
Exit 1. An unattended ingest's Clean start (`save --update --unattended`) is refused, so a routine on an off wiki stops at its start (it would anyway: `due` skips everything). `save.py` gains `import wiki_settings` after a `sys.path.insert(0, <its folder>)` as `sources.py` has (`-I` leaves the folder off `sys.path` when run directly; `wiki.py` already inserts it).

**Session start `status` (D18, D19).** In a cloud session, `session_start.main(["status"])` finds the root as `invalid()` does (`sync_status.project_root`), and treats it as a wiki only by the marker sync-status already uses: `raw/sync-log.md` exists (`sync_status.report` prints nothing without it). The guard has no wiki marker (`Context.wiki_root` is just the project folder or the git top level), so sync-status's is the one to reuse; a `CLAUDE.md` alone is not a wiki. In a wiki with cloud off it emits only:
```
Cloud sessions are off for this wiki (<why>). Do no wiki work in this session: stop and tell the user. Cloud sessions are turned on in a local session (the plugin's cloud/SETUP.md, "Turn cloud sessions on"); a new cloud session then picks it up.
```
No root, no marker, cloud on, or a local session: today's output. Never fails: an error reading the setting gives the off line with its reason, exit 0 (a soft stop). Resume and compact print nothing, as today.

**`wiki-check`.** A step 5c after the save config: `for lvl, text, fix in wiki_settings.report(root)` (about 4 lines in `wiki_check.py`), from HEAD's blob:
- on: `OK cloud sessions are on (the committed .claude/settings.wiki.json)`
- off: `INFO cloud sessions are off (<why>); turn them on only for a wiki that runs at claude.ai/code or in a routine (the plugin's cloud/SETUP.md); {wiki} sources check-settings lists cloud-name rules no longer needed`
- malformed: `FAIL .claude/settings.wiki.json is invalid: \`cloud.enabled\` must be true or false`, fix `correct it (you, not Claude); until then cloud sessions are off`
- unknown keys: `INFO .claude/settings.wiki.json has unknown key(s) \`cloud.x\`; cloud sessions ignore them`
- the working tree's value differs from HEAD's: `INFO the working-tree .claude/settings.wiki.json turns cloud sessions on, the committed one doesn't: commit it (you, not Claude); only the committed file counts` (or `off`). The existing FAIL for uncommitted changes stays.
- in a cloud session with cloud off, one more `INFO no source runs in this session: cloud sessions are off for this wiki`. The per-source lines (`wiki_check.py:502`, `readers.view`) are left as they are: they describe the binding, and the INFO says none runs. JSON and object errors of the file stay `save_config`'s to report (no second FAIL).

### 2.5 Unchanged
- **The guard** (D5): it never reads `CLAUDE_CODE_REMOTE` (ADR 20, 23) and denies every source deny under each cloud name from `connectors.md` itself (`Sources` deny expansion), so a cloud-off wiki opened in the cloud anyway keeps its connectors' write tools refused. With cloud off, that guard check is the only layer for cloud names (no settings line); section 5 says so. Guard tests unchanged; `save_hint` keeps reading the working tree (wording only).
- **`cloud-update`** runs when off (D13).
- **Local sessions**, apart from the output of `settings`, `check-settings`, `show` and `wiki-check`.
- **Copilot sessions**: Copilot never sets `CLAUDE_CODE_REMOTE`; locally they get the same output changes.

### 2.6 Size, module by module (D21)

| Module | Ceiling | Change | Within by |
|---|---|---|---|
| `save.py` | 1025 | +~8 (gate, blob passed, import) | `CONFIG`, `clean_env` moved out (~-17) |
| `sourcelib.py` | 1418 | +~6 (`cloud` keyword, classification table) | `CLOUD_NOTE`, `SETTINGS_CLOUD` moved to `wiki_settings.py` (~-9) |
| `sources.py` | 741 | +~25 (the early gates, the check-settings calls) | `remote()`, `CLOUD_MISSING` and `cloud_blocked` move to `readers.py` as `cloud_blocked(root, plugin, c, f)` (~-22); `_cloud_lines` and the D11 computation (`readers.cloud_unneeded(root, plugin, have) -> list[tuple[str, str]]`) go there too (~-8) |
| `wiki_check.py` | 634 | +~5 (the 5c loop, `cloud=True` for stale) | the report text in `wiki_settings.report` |
| `readers.py` | 445 | +~45 | under 600 |
| `session_start.py` | 207 | +~15 | under 600 |

If `wiki_check.py` still ends a few lines over, its ceiling is raised by that many with the reason "a check step is one call in `Check.run`; moving another check out to make room reads worse", stated in T1's PR text (ADR 22). No other raise.

## 3. Alternatives weighed

- **Read the working tree.** Rejected (D2): `settings` printed locally from an uncommitted file would differ from what the cloud enforces, and a session could flip a working-tree copy more easily than a commit. HEAD is what save already trusts (ADR 18).
- **Default on.** Rejected (D3): keeps the clutter in every local wiki and makes cloud use an accident. Its cost, a migration for existing cloud wikis, is one commit each (section 7).
- **The guard refuses wiki work in the cloud.** Rejected: the guard would read `CLAUDE_CODE_REMOTE`, a surface switch ADR 20 and 23 rule out ("in scripts only, never in the guard"), and a second guard state to test. It also can't tell wiki work from SETUP's checks. The scripts' refusals and the soft stop cover mistakes; the guard's cloud-name denies still hold.
- **A project hook in each wiki** (in `.claude/settings.json`, refusing when off). Rejected: a per-wiki copy of plugin logic (ADR 1; ADR 20 rejected vendoring), a hook command can't name the per-machine plugin folder, and Copilot wouldn't run it.
- **`.claude/settings.json` or an `env` key there.** Rejected: that file is Claude Code's; `env` is the wrong shape for a feature flag, Copilot doesn't read it, and the plugin would parse Claude's settings for its own key. `settings.wiki.json` is the wiki's per-feature file (D1).
- **A variable in the cloud environment** (`WIKI_CLOUD=1`). Rejected: per environment, not per wiki, and one environment serves several wikis.
- **A list of allowed wikis in the environment.** Rejected: outside the wiki's history and review, matched against `origin` (changeable in-session), and no help for the local `settings` output (purpose 2), which runs where no environment exists.

## 4. Research findings

- **`CLAUDE_CODE_REMOTE`** is "set automatically to `true` when Claude Code is running as a cloud session. Read this from a hook or setup script to detect whether you are in a cloud session" (https://code.claude.com/docs/en/env-vars). "the session VM's environment carries that variable as `true`, it's never `true` locally" (https://code.claude.com/docs/en/cloud-environments, "Install dependencies with a SessionStart hook"). Routines ("Cloud scheduled tasks") are cloud sessions in the same environments (same page).
- **Remote Control:** "Remote Control sessions run directly on your machine and interact with your local filesystem. The web and mobile interfaces are a window into that local session" (https://code.claude.com/docs/en/remote-control). It has its own variable, `CLAUDE_CODE_BRIDGE_SESSION_ID`, "set automatically in Bash tool and hook command subprocesses while the session has an active Remote Control connection … In cloud sessions, read `CLAUDE_CODE_REMOTE_SESSION_ID` instead" (https://code.claude.com/docs/en/env-vars). So the docs imply, without saying it in so many words, that a Remote Control session does not set `CLAUDE_CODE_REMOTE`. **Design:** no special case. **Live check L1** settles it; if it fails, the fix is in `in_cloud()` alone (false when `CLAUDE_CODE_BRIDGE_SESSION_ID` is set), a one-function change with its test, for the owner to decide, since Remote Control is the route ADR 20 keeps for local wikis.
- **What a cloud session reads:** "Cloud sessions start from a fresh clone of your repository"; the repo's `.claude/settings.json` hooks and deny rules apply "in a session with one repository"; SessionStart hooks run "after Claude Code launches, on every session including resumed", setup scripts before (https://code.claude.com/docs/en/cloud-environments). The wiki is in the VM before the plugin's first hook, so the session start's soft stop is the earliest point.
- **`claude --cloud` uploads a local repository** "that has no git remote, or a github.com repository without the Claude GitHub App", with "uncommitted changes to tracked files" (https://code.claude.com/docs/en/claude-code-on-the-web, "Send local repositories without GitHub"). D15 puts this into the docs. The setting still stops the work there (HEAD of the bundle is read), and `save` refuses anyway (origin isn't the pinned URL).
- **Fail-closed opt-in settings** are the usual pattern for features that widen exposure: absent or unparseable config means the safer state, and the switch lives with what it governs, under review (cf. Claude Code's deny-first rule evaluation, https://code.claude.com/docs/en/permissions). The repo's precedent is the `save` section (ADR 18).

## 5. ADR text to come (outline; the final text lands with T4)

- **ADR 17, amended:** the cloud-name rules are emitted, required and shown only while cloud sessions are on for the wiki (25); with them off, `sources settings` prints local names only, `check-settings` lists present cloud-name lines as no longer needed, `show` lists no cloud names. The accepted gap ("write tools stay denied by settings") holds only with cloud on; with it off, a cloud-name deny holds in the guard only. Turning cloud on means re-running `sources settings` and committing the new lines.
- **ADR 18, consequence:** `save` refuses every form in a cloud session while cloud sessions are off; `CONFIG` and `clean_env` live in `wiki_settings.py`; the origin check uses the shared case-insensitive predicate (a tightening).
- **ADR 20, consequence:** a cloud environment runs only the wikis that opted in (25).
- **ADR 23, consequence:** "In Claude a source deny holds twice" becomes: twice for local names and, with cloud on, cloud names; with cloud off, cloud-name denies hold in the guard only.
- **A new decision (the next number, 25 today), "Cloud sessions are opt-in per wiki":** Decision (the `cloud` section, HEAD, missing = off; the gates in `sources`, `save` and the session start; the shared reader `wiki_settings.py`; no guard change). Why (purposes 1 and 2; section 3's alternatives). Consequences (not a privacy boundary: the GitHub app's access and `claude --cloud` decide what reaches the VM, D15; the gates' predicate `in_cloud()`, with `readers.session()` and `cloud_update` keeping their own; the stop line only in a wiki; migration of cloud wikis; Remote Control untouched per L1).
- The table at the top of `docs/adr.md` gains row 25; `tests/test_adr_refs.py` keeps references valid. Ceiling raises, if any, are named in the PR text (ADR 22), not in the ADR.

## 6. The plan

The tasks build on one feature branch and land as **one pull request**, and the migration (section 7) is done on the cloud wikis before that merge (D16): `cloud-update` follows `main`, so any gate merged alone would stop those wikis' next session.

Test fixtures, for every task: most test wikis are `git init` without a commit, so they read as off. `tests/conftest.py` gains `cloud_on(w)`: writes `{"cloud": {"enabled": true}}` (merged into an existing file), adds `!.claude/settings.wiki.json` to `.gitignore` only when `git check-ignore` says the file is ignored, commits, and clears the `wiki_settings` cache. A wiki whose test is about cloud names calls it, so those tests keep asserting what they assert today: **re-pointing, not weakening**. A first commit and a tracked `settings.wiki.json` change other lines of some outputs (`wiki-check`'s save-config lines, `wiki_check.py:283-331`, and possibly `check_needed`, `sources.py:211-244`); goldens are re-recorded with `--record` and the diff reviewed to hold only those expected lines. At least one golden wiki stays off. Direct calls of `in_cloud`, `off_here` or `Wiki` pass `env=` or `monkeypatch` `CLAUDE_CODE_REMOTE` (only `call_main` and `base_env` scrub it, and the repo is developed in cloud sessions too).

### T1. The reader, `save`'s gate, `wiki-check`'s report
- **Depends on:** nothing.
- **Owns:** `plugins/wiki/scripts/wiki_settings.py` (new), `save.py`, `wiki_check.py` (5c and the `stale` call), `tests/test_wiki_settings.py` (new), `tests/test_save.py`, `tests/save_wiki.py` (only if a helper is wanted: `config(top={"cloud": {...}})` already writes the section beside `save`), `tests/test_wiki_check.py` (its report lines), `tests/test_shared_helpers.py`, `tests/conftest.py` (`reset_modules`, `cloud_on`), `tests/test_code_size.py` (ceilings), the goldens its `wiki-check` line changes (`tests/fixtures/lint/edge.out`, `tests/fixtures/install/edge.out` if it runs `wiki-check`).
- **Done when:** 2.2; `save` refuses every form in a cloud session with cloud off before any merge or fetch, behaves as today with it on or locally, with unchanged git call counts; `wiki-check` prints the lines of 2.4; `save.py` net smaller.
- **Tests (in-process):** `cloud_of` table: None, empty, BOM, UTF-16, not JSON, array, no `cloud`, `cloud` a string, `enabled` absent/false/`"true"`/1/true, unknown keys, over 64 KiB, each with its why-text. `cloud(root)`: no commit, file only in the working tree (off), committed on then working tree off (on), `GIT_DIR` in the environment ignored, git missing (off). `save`: off and on × local and `CLAUDE_CODE_REMOTE=true`/`TRUE`, every form refused with the exact message, nothing fetched, `test_cloud_origin`'s count still 17. `wiki-check`: each report line, the working-tree-differs INFO, the cloud-session INFO. `test_no_copies`. E2E: one `save` through `wiki.py` in the call form with `CLAUDE_CODE_REMOTE=true` (the environment crossing the process boundary).
- **Model:** `opus` (a shared helper across scripts; messages callers read; a push path).

### T2. Settings and sources
- **Depends on:** T1.
- **Owns:** `sourcelib.py`, `sources.py`, `readers.py`, `install_source.py` (no change expected; tests only), `tests/test_sources*.py`, `tests/test_connectors.py` (412 and the rest), `tests/test_bind_reader.py` (270), `tests/test_reader_binding.py` (326-410), `tests/test_readers.py`, `tests/test_install.py`, `tests/test_lib_source*.py`, `tests/test_lint.py`, `tests/test_wiki_check.py` (its settings cases, 264-328; after T1's edits), and the goldens `tests/fixtures/sources/edge.out`, `install/edge.out`, `lib-source/instances.out`, `lint/edge.out` (296) where their content changes.
- **Done when:** 2.3, the `settings`, `check-settings`, `show` and cloud-session rows of 2.4, and 2.6's moves; `sources.remote()` gone; existing cloud-name tests pass with their wikis turned on.
- **Tests (in-process):** a wiki bound to a connector paired in `connectors.md` (Gmail, as the existing tests use): `settings` off prints no `mcp__Gmail__` line and no note; on as today; `settings <type> --key` the same; working-tree-only on stays off. `check-settings` off: passes without cloud lines, the `cloud sessions: off` line, generated cloud lines listed as no longer needed and not as stale, a hand-written cloud deny for another connector not listed, exit 0; on as today. `wiki-check` off: no cloud line in its `stale` INFO. `settings_check` off (so `install-source-file`): no cloud lines needed. A binding written in a cloud name, off: its line rendered, no note, met only from the wiki's settings (not the user's). `BindingMixError` still raised off. `show` local off: no `cloud:` parts, the off heading; on as today. Cloud session, off: `list` (raw, valid, invalid, other-platform and unknown-type instances), `show`, `show raw` and `select` refuse first with the message, `due` skips every key with the header; on unchanged, including "Check needed: cloud rules missing". E2E: the existing `sources show` boundary case in `test_connectors.py` (432) with its wiki turned on, and one `sources due` with cloud off through the call form.
- **Model:** `opus` (several scripts; output skills and goldens read).

### T3. Session start, skills, plugin docs
- **Depends on:** T1. Parallel with T2 (no shared file).
- **Owns:** `session_start.py`, `tests/test_session_start.py`, `tests/test_hooks_e2e.py` (the status hook case), `plugins/wiki/skills/init/SKILL.md`, `plugins/wiki/skills/ingest/SKILL.md`, `plugins/wiki/skills/ingest/reader-selection.md` (7, 18), `plugins/wiki/skills/bind-reader/SKILL.md` (52, 67, 75), `plugins/wiki/sources/connectors.md` (14, 16), `plugins/wiki/sources/gmail/SOURCE.md` (69), `jira/SOURCE.md` (108), `ms-teams/SOURCE.md` (102), `plugins/wiki/cloud/SETUP.md`.
- **Done when:**
  - the `status` part as in 2.4 (cloud, wiki, off: the line only, exit 0; not a wiki or no root: today's output; never fails);
  - `/wiki:init`: new-wiki mode asks in its grill whether the wiki will run in cloud sessions (next to **Saving**) and, if yes, its guide gives the JSON for the user to add and commit; check mode passes on wiki-check's cloud lines like the saving ones and, when off and the user wants cloud, shows the JSON to add (D8);
  - `ingest/SKILL.md`: Clean start's outcome list (53) gains the cloud-off refusal (report it and stop; nothing to save), and step 2 says `due`'s cloud-off line means stop;
  - the plugin files that say `sources settings` always adds cloud names, or `show` always lists them, say "when cloud sessions are on for the wiki";
  - SETUP: a step **user: turn cloud sessions on** (heading text "Turn cloud sessions on", which the messages name), before the environment step: the JSON, the `.gitignore` line `!.claude/settings.wiki.json` (needed when saving is off), `git add -- .gitignore .claude/settings.wiki.json && git commit -m "Turn on cloud sessions" && git push`, then `{wiki} sources settings` again and the new cloud-name lines committed; step 4's checks add "`{wiki} wiki-check` says `cloud sessions are on`"; lines 26, 31 and 168 qualified; the **Is this wiki a fit?** privacy point says it isn't a privacy boundary and names both routes in (D6, D15); every "Setup step N" reference in the repo updated.
- **Tests (in-process):** `status` with `CLAUDE_CODE_REMOTE=true`: a wiki off (the line, no sync status, valid ASCII JSON), on (as today), a non-wiki repo (a `CLAUDE.md` but no `raw/sync-log.md`: as today), a folder outside any repo (as today), unreadable git (off line, exit 0), resume/compact (nothing); locally as today. `test_agent_files.py` and the skill tests green. E2E: the status hook through `hooks.json`'s line with the variable set (`test_hooks_e2e.py`).
- **Model:** `sonnet` (one script with a clear spec, plus prose).

### T4. Repo docs, ADRs, roadmap
- **Depends on:** T2, T3.
- **Owns:** `docs/adr.md`, `docs/setup.md` ("Optional: saving from Claude": the file holds `save` and `cloud`; the cloud-sessions paragraph: the setting), `docs/sources.md` (the **Cloud names** paragraph and the 2026-11 migration note, "when cloud sessions are on"), `docs/layout.md` (53-61: `wiki_settings.py`), `AGENTS.md` (12: the module list gains `wiki_settings.py`), `docs/guard.md` only if it says cloud names are always in settings, `README.md` if it mentions cloud setup, `docs/plans/cloud-wikis.md` (any of L1-L5 left open), `docs/roadmap.md` (item removed), this plan (deleted).
- **Done when:** section 5 written as decided; `tests/test_adr_refs.py` green; the PR description carries section 7 and any ceiling raise with its reason.
- **Tests:** the doc checks (`test_adr_refs.py`, `test_agent_files.py`, `pii-check`).
- **Model:** `haiku` for the mechanical edits; the ADR text by the coordinator; a `fable` review of the whole integration (`docs/agent-pr-flow.md`, "Models").

| Task | Depends on | Owns (main files) | Model |
|---|---|---|---|
| T1 | none | `wiki_settings.py` (new), `save.py`, `wiki_check.py`, their tests, `conftest.py` | opus |
| T2 | T1 | `sourcelib.py`, `sources.py`, `readers.py`, settings/sources/readers tests, goldens | opus |
| T3 | T1 (parallel with T2) | `session_start.py`, skills, plugin docs, `cloud/SETUP.md` | sonnet |
| T4 | T2, T3 | `docs/`, `AGENTS.md`, ADRs, roadmap, this plan | haiku + coordinator; fable review |

Every task: `bash tests/run-tests.sh`, with `--e2e` for T1 to T3, and `bash scripts/dev-lint.sh` clean.

## 7. Migration for existing wikis

**Wikis that run in the cloud** (among them the work wiki with the OneNote routine), each, **before the merge**:

0. Let open cloud sessions finish and save (`/wiki:save`), then close them; pause routines due in the window if convenient. A session still open at the merge is refused from its next save on (D20). Then, in a terminal in the wiki, bring the clone up to date: `git pull --ff-only` (or `/wiki:save --update` in a local session).
1. If saving is off, check `.gitignore` lets the file in: `git check-ignore -v .claude/settings.wiki.json` prints nothing then; if it prints a rule, add `!.claude/settings.wiki.json`.
2. Add the section to `.claude/settings.wiki.json`, keeping `save` as it is:
   ```json
   {
     "save": { "enabled": true, "url": "https://github.com/<owner>/<repo>", "base": "main" },
     "cloud": { "enabled": true }
   }
   ```
   (only `{"cloud": {"enabled": true}}` in a wiki without saving).
3. `git add -- .gitignore .claude/settings.wiki.json && git commit -m "Turn on cloud sessions" && git push`.
4. The cloud-name lines in `.claude/settings.json` stay valid; nothing else changes. After the merge, `{wiki} wiki-check` says `cloud sessions are on` and `{wiki} sources check-settings` is as before.

**Wikis that stay local:** nothing to do. After the merge, `check-settings` passes and lists their cloud-name lines under "no longer needed" (not under `stale`); `wiki-check` says `cloud sessions are off`. Optional tidy: remove those lines from `.claude/settings.json` (you, not Claude: the file is protected), run `{wiki} sources check-settings` until the block is gone, commit `.claude/settings.json`.

## 8. Demo (once built)

1. A local wiki bound to Gmail, no `cloud` section: `{wiki} sources settings` prints `mcp__claude_ai_Gmail__…` lines only; `sources show <key>` lists no cloud names; `check-settings` passes and lists the old `mcp__Gmail__…` lines as no longer needed; `wiki-check` says `cloud sessions are off`.
2. Add `{"cloud": {"enabled": true}}` without committing: no change (`wiki-check` notes the uncommitted copy). Commit it: `settings` and `show` give the cloud names again, `check-settings` asks for any missing.
3. Push; open the wiki at claude.ai/code: the session starts with the sync status, `sources due` lists sources as before, `/wiki:save --check` works.
4. Commit `"enabled": false`, push; a new cloud session starts with the stop line and stops; asked anyway, `sources show <key>` and `{wiki} save --check` refuse with the message. A code repository opened in the same environment starts as before.

## 9. Live tests (the user's steps)

Run on the feature branch before the merge, in a test environment whose setup script clones that branch (SETUP, **Reader plugins**, describes the branch line); record each in `tests/live/results.md`, "Cloud sessions", with the Claude Code version. T4 moves any not run into `docs/plans/cloud-wikis.md`.

- **L1, Remote Control.** In a local wiki with cloud off, start `claude --remote-control`, continue from the phone, ask Claude to run `{wiki} sources show <key>` and `{wiki} wiki-check`. Passes if `show` says `this session: local` and nothing says cloud sessions are off. If it fails: section 4.
- **L2, a cloud session, off.** A throwaway wiki without the section: the session start shows the stop line and no sync status; Claude stops and tells the user; `{wiki} sources due` skips everything; `{wiki} save --check` refuses.
- **L3, a routine, off.** The same wiki with `/wiki:ingest all --unattended`: the run stops at Clean start with the save refusal, no commit, nothing pushed.
- **L4, a code repo.** A repository that isn't a wiki, in the same environment: its session starts without the stop line.
- **L5, on.** After the merge, the migrated work wiki's next scheduled OneNote routine runs and saves as before.

## 10. Risks and open points

1. **Merge order.** One PR, the migration before it (D16, section 7); a cloud session open across the merge is refused from its next save (D20).
2. **Remote Control** is not documented in so many words (L1).
3. **Cost:** one `git cat-file` per command that reads the setting (`settings`, `check-settings`, `show`, `wiki-check`, `save`; `sources` in a cloud session); about 25-100 ms on Windows, cached per process.
4. **A session that checks out another commit** could read an older HEAD with cloud on; only where such a commit exists, and the guard is the guardrail it always was (ADR 3).
5. **Several repositories in one session** (ADR 20): no wiki root, so the stop line isn't printed and `sources`/`save` refuse as today.
6. **Golden churn** in T2: re-recorded goldens hide a regression only if the diff isn't read; T2's PR lists the changed lines.

## 11. Review

One review (a fresh reviewer against the code, 2026-12-16); each finding checked against the code before it was applied.

| # | Finding | Resolution |
|---|---|---|
| 1 | D17: local `show` cloud names come from `readers._names_block`, which reads the table directly | Confirmed (`readers.py:348-373`, `show_lines`). 2.4 "`sources show`, local, off"; T2 owns `readers.py` and the affected tests and goldens; old open point removed; 2.5 corrected. |
| 2 | Stop line in non-wiki repos and multi-repo sessions | Confirmed: `project_root` returns any folder. D19 applied with sync-status's marker, `raw/sync-log.md`; the guard has none (`Context.wiki_root` is the project folder). Tests: non-wiki repo, no repo. |
| 3 | Gate in `no_reader`/`_due_skip` misses `select`, `raw`, early errors, platform in `list` | Confirmed (`sources.py` show raw before `_instance`, `_instance` errors, `list`'s platform branch). One early gate per operation (2.4); `wiki-check`'s per-source lines decided (left, plus one INFO). |
| 4 | `stale_rules` would call cloud-name allows stale, with false wording | Confirmed (`sourcelib.stale_rules`; callers in `check-settings` and `wiki_check.stale`). Both compute against `cloud=True`; `wiki-check` doesn't carry the D11 block, its cloud INFO points to `check-settings`. Tested. |
| 5 | `save`'s blob is read inside `load_config`, after `run()`'s checks; pinned call counts | Confirmed. `run()` reads the blob once and passes it; counts unchanged and tested. `save_wiki.config(top=...)` already writes a `cloud` section, so that helper needs no change unless T1 wants one (partial disagreement). New sibling import noted. |
| 6 | Docs and skills made false, unowned | Confirmed at each cited line. Plugin files to T3, repo docs and `AGENTS.md` to T4, worded "when cloud sessions are on". |
| 7 | Test ownership and fixture churn | Confirmed. Files listed per task; `cloud_on(w)`, `--record` with the diff reviewed, one golden wiki off; stated as re-pointing. |
| 8 | D16 wording; status line; 10.2 | "and", D1-D21; the D6 wording point closed by D15. |
| 9 | Migration: pull first; save and close cloud sessions | Section 7 step 0; the local `check-settings` claim follows finding 4. |
| 10 | Bindings written in cloud names; paths that read the table directly | Confirmed (`needed_rules` would count such a line from user settings with empty pairs). 2.3: line stays, no note, classified with the table read; the direct readers named. Tested. |
| 11 | ADR 17's gap, ADR 23's "holds twice"; "one predicate" false; where raises go | Section 5 says cloud-name denies hold in the guard only when off; "one predicate for the gates", the two others named; raises in the PR text. |
| 12 | `sources.py` ceiling | Decided in 2.6: `remote`, `CLOUD_MISSING`, `cloud_blocked`, `_cloud_lines` and the D11 computation to `readers.py`; `sourcelib.py` sheds the cloud wording; only `wiki_check.py` may need a named raise. |
| 13 | Cache clearing, env in direct calls, helper names | `cloud_on` clears the cache; direct calls pass `env=`/monkeypatch; the git helper is `_head_blob`. |
| 14 | Timeout, why-texts, HEAD in `wiki-check`, per-source lines | `timeout=10`; why-texts for UTF-8/JSON/object/BOM; `report` reads HEAD; per-source lines decided (finding 3). |
| 15 | init check mode JSON; ingest Clean start; where live checks live | T3 covers both skills; live checks on the feature branch, recorded in `tests/live/results.md`, leftovers to `docs/plans/cloud-wikis.md` by T4. |

## 12. Decisions

Marked (owner) when the owner took them, (agent) when the agent coordinating the work did, with the reason.

Marked (owner) when the user agreed them in conversation, (agent) when decided by the coordinator with the reason.

D1 (owner). **Where:** a `cloud` section in the wiki's committed, guard-protected `.claude/settings.wiki.json`: `{"cloud": {"enabled": true}}`. The file already holds one section per feature (`save`; `save.py` leaves other top-level keys to later features). A session can't switch itself on: the guard refuses writes to the file, and changing it through a save needs the user's permission (ADR 18).

D2 (owner). **Read from HEAD everywhere**, as `save.py` reads the `save` section, so the rules a local `sources settings` prints always match what a cloud session enforces. The user commits the change before printing rules.

D3 (owner). **Default: missing = off.** A missing file, a missing `cloud` object, or `enabled` not `true` means off. Most wikis never go to the cloud; off keeps their settings clean and makes cloud use a deliberate choice per wiki.

D4 (owner). **When off:**
- `{wiki} sources settings` prints only local-name rules (no cloud-name lines, no cloud note).
- `{wiki} sources check-settings` doesn't require cloud-name lines.
- In a cloud session: sources stop with a message that cloud sessions are off for this wiki (`list`/`show` say so, `show` refuses, `due` skips them), in place of today's "Check needed: cloud rules missing".
- `{wiki} save` refuses in a cloud session.
- The session start (the `status` part) says cloud sessions are off for this wiki and that the model should stop and tell the user (soft stop).
- `{wiki} wiki-check` reports the setting (on/off).
When on: everything behaves as today (ADR 17 unchanged in effect).

D5 (owner). **No guard change.** The guard never reads `CLAUDE_CODE_REMOTE` (ADR 20 and 23; `docs/plans/copilot-readers.md`, "in scripts only, never in the guard"). The guard already denies a source's denies under every cloud name itself (`guard.py`, the deny expansion around the `connectors.md` pairs), so cloud-name deny lines in settings are a second layer only. A wiki with cloud off opened in a cloud session anyway keeps its connectors' write tools refused by the guard alone.

D6 (owner). **Not a privacy boundary**, and the docs say so: the wiki's repo is cloned into the VM before any hook runs. What keeps a wiki out of the cloud is the Claude GitHub app's repository access (`cloud/SETUP.md`, Setup step 2). The setting prevents work there by mistake, and saving.

D7 (owner). **ADRs:** amend ADR 17 (cloud-name rules only when cloud sessions are on for the wiki) and add a new decision for the setting. ADR text comes with the last implementation task, not the design PR.

D8 (owner). **Setup and init:** `cloud/SETUP.md` gets a user step to write and commit the section (plus the `.gitignore` line `!.claude/settings.wiki.json` when saving is off, since without it the file can't be committed). `/wiki:init` check mode reports the setting and shows what to add; new-wiki mode asks whether the wiki will be used in cloud sessions.

D9 (owner). **Migration:** existing cloud wikis (among them the work wiki with the OneNote routine, done run 2026-12-16) must add the section before the merge, or their routines stop. Their existing cloud-name lines stay valid.

D10 (agent). **A design session is needed:** an ADR amendment and a new decision, a migration for existing wikis, a change across several scripts sharing one reader of the setting (sources, save, session start, wiki-check).

D11 (agent). **Existing cloud-name lines when off** are reported by `check-settings` as no longer needed (informational, never a failure), so a wiki can tidy its settings. Reason: helps the clutter goal; easy to revert (wording only).

D12 (agent). **One reader of the setting**, shared by every script (in the module that already reads HEAD's settings file, or a small shared helper; the guard keeps its own copy-free distance and doesn't read it). Malformed values (`cloud` not an object, `enabled` not a boolean) count as off and are reported by `wiki-check` as an error, as the `save` section's validation does. Reason: fail closed, follows the save precedent.

D13 (agent). **The plugin self-update hook (`cloud-update`) still runs when off.** It only updates the plugin clone, touches no wiki content, and a later turned-on session benefits. Reason: least change.

D14 (agent). **The core stays source-neutral:** the setting gates by surface and by the pair table, never by a type name.

D15 (agent, after the design draft). **D6 wording extended:** `claude --cloud` can upload a local repository to a cloud session without the GitHub app, so the docs name both routes into the cloud; the setting is still not a privacy boundary. Reason: a researched fact; wording only.

D16 (agent). **All gates land in one pull request** (the skill's single integration PR), and the migration is done on the cloud wikis before that merge: `cloud-update` follows `main`, so any gate merged alone would stop those wikis' next session. Reason: follows D9.

D17 (agent). **When off, a local `sources show` doesn't list cloud names either** (the reader tools' cloud-name column or lines are left out, with one line saying cloud sessions are off for this wiki). Reason: the clutter goal (intent 2); output wording, easy to revert.

D18 (agent). **When off, in a cloud session every source stops, `raw` included; the session-start stop line replaces the sync status; a binding mix (one connector under its local and cloud name) is still an error when off.** Reason: "off" means the wiki doesn't work there at all; a binding mix is wrong regardless of the surface.

D19 (agent, after the design review). **The session-start stop line only in a wiki.** In a cloud session with cloud off, the `status` part prints the stop line only when the project root is a wiki (the same wiki marker the guard or sync-status already uses, not merely a `CLAUDE.md`, which code repos have too); elsewhere today's output stays. Reason: one cloud environment loads the plugin for every repository; a code repo must not be told to stop.

D20 (agent). **`save` refuses every form when off, `--update` included**; the migration says to save and close open cloud sessions before the merge. Reason: keeps D4 as decided; the window is one merge.

D21 (agent). **Size ceilings:** keep each module within its ceiling by moving logic out (to `wiki_settings.py` or `readers.py`), decided in the plan per module; a ceiling raise only where a move reads worse, named in the plan with its reason (ADR 22). Reason: ADR 22.
