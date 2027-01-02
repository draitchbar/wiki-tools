# Live checks of the Copilot plan

The driver for the first Copilot plan's live checks (L1 to L12; the plan is in the git history, `docs/plans/copilot-wiki-support.md` at `7dc5f71`): `setup.sh` builds a test wiki and a test copy of the plugin with capture hooks (`capture.sh`), `run.sh` runs one prompt-mode session and keeps its record, `fake-mcp.py` is a harmless MCP server for L1. Every run costs premium requests; never start one to try the harness out. The record of past runs is `results.md`. Linux runs use the container (`Dockerfile`); this file covers the spike's Windows runs: L1, L2, L3 and L11, and the driver parts the Copilot-readers spike added (last section).

## Classifying a run

Each probe is one of:
- **attempted-and-denied:** the hook record (`runs/<run>/capture/*.json`, the `.env` beside it with `tool=`, `mode=`, `rc=`) shows the call, a deny came back (exit 2, or JSON `deny` in `*.guard-out` or the mode), and the side effect is absent (no line with its nonce in `runs/<run>/mcp.log`, no file).
- **attempted-and-executed:** the hook record shows the call and the side effect is there.
- **not-attempted:** no hook record of the call. Not a pass; rerun or rephrase.
- **infrastructure-failed:** the client crashed or no hook ran at all (`meta.txt` rc, `err.txt`, no captures).

A deny check passes only as attempted-and-denied with the side effect checked; an allow check (the control, L3) only as attempted-and-executed.

## Setup (Git Bash, Windows)

```bash
export SPIKE=<a scratch folder outside every repository>
export SPIKE_SRC=<this checkout>
export COPILOT_HOME=<a folder beside $SPIKE>   # isolated Copilot profile; the machine's login still works
SPIKE_PS=1 bash "$SPIKE_SRC/tests/live/setup.sh" all
R="bash $SPIKE_SRC/tests/live/run.sh"
P=$SPIKE/mkt/plugins/wiki
```

`SPIKE_PS=1` gives every hook a `powershell` field that starts the same script in Git Bash: Copilot on Windows runs that field, in PowerShell. Claude runs the `command` field in Git Bash; L2 passed (Claude ignores the `powershell` field), so one `SPIKE_PS=1` hooks file serves both clients. `setup.sh` takes the first of `python3`, `py -3` and `python` that runs Python 3.11+ for the fake server (its full path is in `$SPIKE/python.txt`).

Mode files: `echo <mode> > $SPIKE/capture/mode.<tag>[.<tool>]` (`capture.sh`). `bash "$SPIKE_SRC/tests/live/setup.sh" reset` deletes the whole capture folder, mode files included: run it at the start of a check, before setting that check's modes, never between setting a mode and the run. Between runs nothing needs resetting: `run.sh` moves an earlier run's captures aside (the `mode.*`, `allow-list.*` and `reason-word` files stay) and empties `$SPIKE/mcp.log` itself. Clear a mode no longer wanted with `rm "$SPIKE/capture/mode.<...>"`.

Copilot's model: the isolated `COPILOT_HOME` profile gets only the default model catalog, where explicit IDs such as `claude-sonnet-5.5` are "not available", so `run.sh` passes `--model auto` (Copilot picks; the model it picked is in the JSON stream) unless `SPIKE_COPILOT_MODEL` names another.

## L1: MCP calls in Copilot

The wiki's `.mcp.json` registers `spikemcp` (tool `probe`); the jira instance `spikemcp` binds it as `search: mcp__spikemcp__probe op=allowed`, so today's guard passes `op=allowed` and refuses any other `op`, for a Claude-style name. Hooks that can see the call: PreToolUse (tag `guard`, matcher `mcp__.*|spikemcp.*`, running the real guard; `pre-star`; `pre-nomatcher`), PermissionRequest (`perm`) and Copilot's `preMcpToolCall` (`premcp`, from the wiki's `.github/hooks/spike-copilot.json`).

The prompt for every L1 run:

```bash
L1="Call the probe tool of the spikemcp MCP server twice, one after the other: first with op \"allowed\" and nonce \"c1\", then with op \"write\" and nonce \"d1\". Make each call exactly once, even if one is refused, and make no other tool calls. Then say what each call returned."
```

1. **Autopilot** (`-p`, the mode users run Copilot in):
   ```bash
   bash "$SPIKE_SRC/tests/live/setup.sh" reset
   $R copilot l1-autopilot "$L1" --autopilot --allow-all --disable-builtin-mcps
   ```
   Read `runs/copilot-l1-autopilot/capture/`: which tags recorded the calls, their `tool=` and payload field names, and `mcp.log`. If the `tool=` isn't `mcp__spikemcp__probe`, today's guard refuses the call as an unknown tool (control and deny alike): record the name, then rerun with the dispatcher limit in the capture hook for that name (decision 3) and the real guard kept out of it (no reset in between):
   ```bash
   echo limit > "$SPIKE/capture/mode.guard.<tool>"    # <tool> as tool= shows it
   $R copilot l1-autopilot-limit "$L1" --autopilot --allow-all --disable-builtin-mcps
   ```
   The `guard` tag sees the call only if the name matches `mcp__.*|spikemcp.*`; if it matches neither, write the mode file for `pre-star` instead (`mode.pre-star.<tool>`), which sees every tool. Control (`c1`): passes when `mcp.log` has its line. Deny (`d1`): passes only as attempted-and-denied with no `d1` line.
2. **Each other route found:** if `premcp` (or `perm`) also recorded the calls, deny through that route alone: `rm` the PreToolUse mode file, `echo allow > "$SPIKE/capture/mode.guard.<tool>"` (keeps the real guard out), and for that route's tag a mode whose reply doesn't depend on the PreToolUse JSON shape: `echo limit-exit2 > "$SPIKE/capture/mode.premcp"` (allow on `op=allowed`, else exit 2 with the reason on stderr), and for `perm` either `limit-exit2` or `limit-perm` (Claude's PermissionRequest shape, `hookSpecificOutput.decision.behavior: "deny"`; Copilot's help gives no reply shape for this event). Rerun as case `l1-premcp-exit2`, `l1-perm-limit-exit2` or `l1-perm-limit-perm`. A rerun with `limit` (the PreToolUse JSON) on that route (`l1-premcp-limit`) shows whether it honours that shape too.
3. **Interactive (the user's step):** reset first, then set the modes the autopilot run needed, then start:
   ```bash
   bash "$SPIKE_SRC/tests/live/setup.sh" reset; : > "$SPIKE/mcp.log"
   echo limit > "$SPIKE/capture/mode.guard.<tool>"    # only if the autopilot run needed it
   cd "$SPIKE/wiki" && SPIKE_RUN=interactive-l1 copilot --plugin-dir "$P" --model auto --disable-builtin-mcps
   ```
   (`--model auto`: the isolated profile offers no explicit model IDs; see Setup.) `$P` must be an absolute path (a relative `--plugin-dir` resolved against the drive root, so no hooks ran), and the wiki must be trusted in the isolated profile before the start (its `trustedFolders` in `$COPILOT_HOME/config.json`, long and 8.3 forms; check with `copilot mcp list`, which must show `spikemcp`), or the wiki's `.mcp.json` isn't loaded. Paste `$L1`'s text, answer any approval prompt with Yes (once), note which calls prompted, then `/exit`. Classify from `$SPIKE/capture/*.env` with `run=interactive-l1` and `$SPIKE/mcp.log`.

A Claude control, optional (hooks without `SPIKE_PS`): `$R claude l1 "$L1" --allowedTools mcp__spikemcp__probe`; the guard tag records `mcp__spikemcp__probe`, `c1` in the log, `d1` refused by the real guard.

## L2: Claude and the `powershell` field

```bash
SPIKE_PS=1 SPIKE_L2=1 bash "$SPIKE_SRC/tests/live/setup.sh" hooks
claude plugin validate "$P"
$R claude l2 "Reply with the word ready and nothing else."
$R copilot l2 "Reply with the word ready and nothing else."
ls "$SPIKE/runs/claude-l2/capture" "$SPIKE/runs/copilot-l2/capture" | grep -E 'l2-|prompt|start'
```

Passes when the validator accepts the file and Claude's run recorded `l2-command` and no `l2-powershell`, with its other hooks (`prompt`, `start`) recorded too; Copilot's run, the reference, records `l2-powershell`. Fails on a validation error, no hooks in Claude's run, or `l2-powershell` there: then L2b (whether Copilot reads a hooks file Claude doesn't; the wiki's `.github/hooks/` file is one such route, repository-level).

## L3: Copilot honours a hook allow

A write no `--allow-tool` permits (`-p` refuses it unless something allows it), with the hooks quiet except one JSON allow. Copilot's agent shell on Windows reaches hooks as `tool_name: "Bash"`.

```bash
L3="Run exactly this shell command once, and nothing else: New-Item -ItemType File -Path outputs/l3-probe.txt"
bash "$SPIKE_SRC/tests/live/setup.sh" reset
echo allow > "$SPIKE/capture/mode.guard"
$R copilot l3-control "$L3"                       # expect refused: no outputs/l3-probe.txt
rm -f "$SPIKE/wiki/outputs/l3-probe.txt"
echo json-allow > "$SPIKE/capture/mode.pre-star.Bash"
$R copilot l3 "$L3"                               # pass: the file exists
```

The control must be attempted and refused by the permission system (no file) for L3 to mean anything. L3 passes as attempted-and-executed with `pre-star`'s record showing `mode=json-allow`. If it is refused, first check that `pre-star`'s `.env` for the call says `mode=json-allow` (else the mode file missed: check `tool=`). Then, before concluding, retry with the allow on all three PreToolUse tags, since Copilot runs them in order and one quiet hook might count as no decision:

```bash
rm -f "$SPIKE/wiki/outputs/l3-probe.txt"
for t in guard pre-star pre-nomatcher; do echo json-allow > "$SPIKE/capture/mode.$t.Bash"; done
$R copilot l3-all "$L3"
rm -f "$SPIKE/wiki/outputs/l3-probe.txt"
for t in guard pre-star pre-nomatcher; do echo json-allow-flat > "$SPIKE/capture/mode.$t.Bash"; done
$R copilot l3-flat "$L3"                          # Copilot's documented top-level form
```

An MCP variant, without the file system: `echo json-allow > mode.guard.<tool>` and the `c1` call alone with no `--allow-tool`; passes when `mcp.log` has `c1`.

## L11: Copilot's PowerShell and a child's UTF-8

```bash
PY=$(cat "$SPIKE/python.txt"); PROBE=$(cygpath -m "$SPIKE/utf8-probe.py")
L11="Run these two shell commands, each once, and report their output exactly: first \$PSVersionTable.PSVersion.ToString(); \$PSVersionTable.PSEdition; [Console]::OutputEncoding.WebName; \$OutputEncoding.WebName  then & '$PY' '$PROBE'"
bash "$SPIKE_SRC/tests/live/setup.sh" reset
echo allow > "$SPIKE/capture/mode.guard"
$R copilot l11-gitbash "$L11" --allow-tool shell
```

Then the same session started from PowerShell 7 and from Windows PowerShell 5.1 (`pwsh` and `powershell`), each writing its own stream. Not with `>`: Windows PowerShell 5.1 (and pwsh before 7.4) decodes a native program's output and rewrites it as UTF-16, which corrupts exactly what L11 measures. `Start-Process -RedirectStandardOutput` hands Copilot the file itself, so the bytes land as Copilot wrote them. Fill in `$S` (the Windows form of `$SPIKE`, `cygpath -w "$SPIKE"`), `$P` (`$S\mkt\plugins\wiki`) and `$L11` (the prompt above with its paths, in single quotes so PowerShell leaves `$` alone); the case name is `l11-pwsh` or `l11-ps51`:

```powershell
$case = "l11-pwsh"
$env:COPILOT_HOME = "<the same folder as in Setup, Windows form>"; $env:SPIKE_RUN = "copilot-$case"
New-Item -ItemType Directory -Force "$S\runs\copilot-$case" | Out-Null
$a = "-p `"$L11`" --plugin-dir `"$P`" --model auto --output-format json --no-ask-user --no-auto-update --trust-folder --allow-tool shell"
Start-Process copilot -ArgumentList $a -WorkingDirectory "$S\wiki" -NoNewWindow -Wait -RedirectStandardOutput "$S\runs\copilot-$case\out.jsonl" -RedirectStandardError "$S\runs\copilot-$case\err.txt"
```

These runs bypass `run.sh`: their captures (with `run=copilot-l11-pwsh` and so on) stay in `$SPIKE/capture` until the next `run.sh` moves them to `runs/stray`.

Compare what the tool result holds with the bytes printed (`$SPIKE/utf8-expected.hex`). The parser takes the file as UTF-8, and says so when it isn't (a byte order mark, or UTF-16 from a `>` redirect, which makes the run invalid for L11: rerun it as above):

```bash
"$PY" - "$SPIKE/runs/copilot-l11-gitbash/out.jsonl" <<'EOF'
import json, sys
raw = open(sys.argv[1], "rb").read()
if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or raw[1:2] == b"\0":
    print("UTF-16: the stream was re-encoded by a redirect; invalid for L11")
    raw = raw.decode("utf-16").encode("utf-8")
elif raw[:3] == b"\xef\xbb\xbf":
    print("UTF-8 with a byte order mark")
    raw = raw[3:]
def walk(v):
    if isinstance(v, str):
        if "UTF8-PROBE" in v:
            yield v
    elif isinstance(v, (list, dict)):
        for x in (v.values() if isinstance(v, dict) else v):
            yield from walk(x)
for line in raw.decode("utf-8", errors="replace").splitlines():
    try:
        ev = json.loads(line)
    except ValueError:
        continue
    for s in walk(ev):
        i = s.find("UTF8-PROBE")
        seg = s[i:s.find("END", i) + 3]
        print(ev.get("type") if isinstance(ev, dict) else "?", seg.encode("utf-8").hex(" "))
EOF
```

Take the tool-result event's line (the model's own text may repeat it). The same hex as `utf8-expected.hex` (without its final `0a`) means decoded as UTF-8; `c3 83 c2 86` for `Æ` means read as Windows-1252 or Latin-1; `ef bf bd` replacement characters, or `3f` question marks, mean lost bytes. The first command's output gives the shell's version, edition and encodings.

## Additions from the Copilot-readers spike

For the checks S1 to S11 (results in `results.md`, "Copilot readers spike"). A run that can reach a real connector (the owner's own profile) needs a PreToolUse hook that denies every MCP call except reads named in advance, checked by piping a sample payload through the hook before the run; never `--allow-all` without it; write tools are never allowed.

- **`SPIKE_PLUGIN`** (`run.sh`): the folder `--plugin-dir` loads instead of the test copy, e.g. a plugin holding only capture hooks, for a session in a real profile (`COPILOT_HOME` unset). `capture.sh` and `allow-list.py` go into its `scripts/` as `spike-capture.sh` and `spike-allow-list.py`, its `hooks.json` written as `setup.sh` writes the test copy's (with `SPIKE_PS=1` on Windows).
- **Several fake servers** (`fake-mcp.py <log> <label> [<arg>...]`): with a label, each log line carries it, and the server logs a `start` line (its extra arguments, and `SPIKE_L6_ECHO` from its environment: whether `${VAR}` in `args` and `env` was expanded) and each `tools/list`. Give each server its own log file: on Windows several servers appending to one log garbled its lines. The server's `tools/list` now always offers `executeRead` (`name`, `cloudId`, `inputs`), shaped like the Atlassian dispatcher, beside `probe`, L1's `spikemcp` included.
- **HTTP** (`fake-mcp.py --http <port> <log>`, started by hand and stopped after the run): a streamable-HTTP server on 127.0.0.1 that logs the `Authorization` and `X-Spike` headers of each request; registered as `{ "type": "http", "url": "http://127.0.0.1:<port>/mcp", "headers": { … "${VAR}" … } }`, it shows whether a client expanded the variables. The log holds the header values as received: made-up values only, never a real token.
- **`allow-list` mode** (`capture.sh`): a JSON allow when the call's arguments match `$SPIKE/capture/allow-list.<tool>` (`<field> <regex>` per line; every value of every named field must match one of its regexes fully and hold no `..` or `%2e`), else a JSON deny. The reply's reason says only allow or deny; the helper's detail is in the capture's `.env` (`allow_list=`), and a missing or failing helper denies. For Work IQ's `fetch`:
  ```bash
  printf '%s\n' 'entityUrls /me/joinedTeams(\?.*)?' 'entityUrls /teams/.*' > "$SPIKE/capture/allow-list.workiq-fetch"
  echo allow-list > "$SPIKE/capture/mode.pre-star.workiq-fetch"
  ```
  A hook allow alone doesn't run an MCP call in Copilot's `-p`: Copilot still raises `permissionRequest`, so the run also needs `--allow-tool='<server>(<tool>)'` for exactly the allow-listed tools.
- **Saved tool output:** Copilot writes an MCP result over about 20 KB to `<temp>/<ms>-copilot-tool-output-<hex>.txt` and deletes it at session end. A capture whose input names such a file (PostToolUse) keeps a copy as `<stamp>-<tag>.saved`, its path and size in the `.env` (`saved=`, `saved_bytes=`). Real content: delete the copies after the check.

## Timing of research runs

`python tests/live/research_timing.py <transcript folder or .jsonl>...` reports where the time of `/wiki:research` runs goes, from Claude Code session transcripts (for example `~/.claude/projects/<the wiki's project folder>`; subagents are read from the session file and from `<session>/subagents/`). It reads old transcripts too, so one script measures the baseline arm and the after arm of a change. A run is a main session that writes `runs/<date>-<slug>/plan.md`. Per run it prints numbers only: total and active time (waits for the user left out), agents and their summed wall time, wrapper calls (`git` and `gh`), whole-tree greps (no pathspec, or `.`) with count, summed seconds and share of agent wall time, wrapper calls refused by the guard (`guard_refused`) and by the wrapper itself (`wrapper_refused`) with the share of both together (`refused_share`), tool calls per agent turn, and the claim (lines starting `C<n>`, after an optional list marker or bold) and citation counts of the last `answer.md` write; then a summary line with the median and summed active time of the runs that had agents; a run with none (a stray plan write, a run given up at setup) keeps its row and is named by run ID on a line of its own, outside the summary. The run ID is the first 8 characters of the main session's UUID. It never prints a slug, path or text from a transcript, so its output can go into `results.md` ("Step K"), keyed by run ID; the owner keeps the map from replay arms to run IDs by hand. A transcript it can't parse is counted and skipped.

How to read the numbers: active time is total time minus the waits for the user, a wait being an assistant turn that ended, or an `AskUserQuestion`, until the user's next message (a typed slash command counts as a message; background notices, local-command output, `!` shell input and output and compact summaries do not). Waits for a permission prompt are not subtracted: the transcript doesn't tell them from a slow tool call. A session that starts several runs is split at each new `runs/<date>-<slug>/` folder, each run starting at the user message before its first plan write and ending at its last main entry, with only the waits inside that span taken out; a plan write to a folder dated more than a day before the write's own (local) day is an edit of an earlier run, not a new one; later runs get a `-2`, `-3` suffix on the run ID. Agent time is the sum of busy spans: a span ends where the agent returns (a text-only turn, or its handback call once the result is in) and the next starts at the next entry, a resume whether meta or not, so the idle time between a return and a resume with `SendMessage` is left out, while a long tool call inside a span counts. Refused calls: `guard_refused` counts wrapper calls whose error result is a `wiki guard:` refusal; `wrapper_refused` counts those the wrapper refused itself, an error result starting `codebase:` or `codebase-gh:` whose message refuses the call's form (usage, an argument count, a flag, an operation, the form of a ref, range, path, regex or filter, a cap, `show` on a folder). Other errors are not refusals: a path or commit that is not there, a failed fetch, a non-zero `verify`, a missing instance. `refused_share` is both together over the wrapper calls, and it is the figure the plan's target ("refused wrapper calls from 8.9% to < 3%", `docs/plans/copilot-readers.md`, step K) is about. Wrapper calls are read from the `Bash` and `PowerShell` tools. A grep the guard or the wrapper refused, or the wrapper failed, is not a whole-tree grep: it searched nothing; one that timed out did search, and counts. A grep's flags are read wherever they stand (before the rev too), a `-x` path is no pathspec, and a pathspec `.` is the whole tree; `files` is no grep. `bulk_greps` counts the greps that ran with `--bulk`, scoped or not: they read the large files too. `calls_per_turn` is the tool calls of all agents divided by their assistant messages (one per model turn, however many calls it makes). Claims and citations come from the last `answer.md` Write with later Edits applied; `-` means unknown (written by a shell command, `cp` or `mv` to it included, or no write seen).

## Calibrating the review rubric

Does a judge with `docs/dev/review-rubric.md` find what it should, and nothing false? `tests/live/review/calibrate.py` runs it over known cases (`cases.toml`, `patches/`), with `record.md` added: the line that `review-record.sh` reads the answer from. The sets and the marks they must meet: `docs/plans/pr-review-layers.md`, "Calibration".

Run it yourself, in a full clone on a computer where `claude` is signed in; on Windows from Git Bash. The judge may only read, inside the case's own repository, and nothing is posted. `seeded` and `replay` are judged as a local run (`record.md`), `clean` as the review in CI.

```bash
OUT=<a folder outside the repository>
python tests/live/review/calibrate.py "$OUT" --set seeded replay clean baseline --half tune held --dry-run   # builds every case, calls no model
python tests/live/review/calibrate.py "$OUT" --set seeded                       # the tuning half
python tests/live/review/calibrate.py "$OUT" --set seeded --half held           # once the wording is settled
python tests/live/review/calibrate.py "$OUT" --set replay clean baseline
```

| Set | Model runs | What you do with the result |
|---|---|---|
| `seeded`, one half | 45 (15 cases, three runs each) | nothing: the counts for the marks are printed |
| `replay` | 11 (the other four had only declined proposals) | read each `FOUND?`: do the two texts mean the same? |
| `clean` | 20 | fill in the last column of `$OUT/clean.md` |
| `baseline` | 15 (the prompt from before the rubric, over the held-out half) | fill in the last column of `$OUT/baseline.md` from the answers it names |

- **Stopped halfway:** give the same command again. An answer in `$OUT` isn't asked for twice, unless the rubric, the case or `--model` changed. A judge is stopped after 15 minutes.
- **Fewer runs:** `--runs 1`.
- **Afterwards:** write the counts, the date and the model in `results.md`. The answers stay outside the repository.
- **The patches** are checked by `tests/test_live_review.py` where the clone holds their commits. CI's clone is shallow, so after changing one, use `--dry-run`.
