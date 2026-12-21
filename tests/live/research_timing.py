"""tests/live/research_timing.py: where the time of `/wiki:research` runs goes.

    python tests/live/research_timing.py <transcript folder or .jsonl>...

Reads Claude Code session transcripts (JSONL). A research run is a main
session that writes `.../runs/<YYYY-MM-DD>-<slug>/plan.md`. Subagents are read
both as `isSidechain` entries in the session file and as the files under
`<session>/subagents/`. A session that starts several runs is split at each new
run folder. Prints numbers and run IDs only: the run ID is the first 8
characters of the main session's UUID (`-2`, `-3` for later runs in the same
session). No slug, path or transcript text is ever printed. Standard library
only; always exits 0 (a transcript it can't parse is counted and skipped).
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import statistics
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

PLAN_RE = re.compile(r"runs[/\\](\d{4}-\d\d-\d\d-[^/\\\s\"']+)[/\\]plan\.md")
WRAPPER_RE = re.compile(r"(?:\bg(?:it|h)\.sh|\brun\s+codebase\s+g(?:it|h)\.py)\s+(\S+)\s+([a-z][a-z-]*)\b(.*)", re.S)
# A claim line: `C<n>` at the start of a line, after an optional list marker, heading
# marker or bold (`C1: x`, `- C2 x`, `**C3**: x`, `1. C4) x`).
CLAIM_RE = re.compile(r"^[ \t]*(?:[-*+][ \t]+|\d+[.)][ \t]+|#+[ \t]+)?(?:\*\*|__)?C\d+\b", re.M)
CITE_RE = re.compile(r"\S+#L\d+(?:-L\d+)? @(?:[0-9a-fA-F]{7,40}|worktree)")
ANSWER_RE = re.compile(r"[/\\]answer\.md$")
ANSWER_SHELL_RE = re.compile(r">\s*\S*answer\.md|tee\b.*answer\.md|sed\s+-i.*answer\.md")
COPY_RE = re.compile(r"\b(?:cp|mv)\s+([^;&|<>\n]*)")
# Not the user: background notices, hook and command output, `!` shell input and output. A typed slash command
# (<command-name>, <command-message>) is the user's message.
NOT_USER = ("<task-notification", "<system-reminder", "<local-command-", "<bash-stdout", "<bash-stderr", "<bash-input")
# Flags of `grep` that take a value in the forms K3 adds (-A/-B/-C a line count, -x a
# path to exclude; -e, a pattern, is handled apart). Every other flag is read as a
# bare one (-l, -n, -w, -F, -i, --bulk), so a value after it would count as a pathspec.
# A flag may stand anywhere after the operation, before the rev too.
GREP_VALUE_FLAGS = {"-A", "-B", "-C", "-x"}
SHELL_TOOLS = ("Bash", "PowerShell")
# The first line of a wrapper's own error (after the client's `Exit code <n>` line), and the
# wordings that refuse the call's form: usage, an argument count, a flag, an operation, the
# form of a ref, range, path, regex or filter, a cap. Any other error (a path or commit that
# is not there, a failed fetch, a non-zero verify, a missing instance) is not a refusal.
WRAPPER_ERROR_RE = re.compile(r"\A\s*(?:Exit code \d+\s+)?codebase(?:-gh)?: ([^\n]*)")
# Errors that quote git's own words, which may hold a refusal wording: never a refusal.
QUOTES_GIT_RE = re.compile(r"fetch from |git [a-z-]+ failed:")
REFUSAL_FORMS = ("usage:", " takes ", " not allowed", " after it.", " is not a line range", "the range must ",
                 " must be a path relative ", " must be relative ", "wildcards are only allowed", " plain ref name",
                 "may not contain a newline", "at most ", " must be 1 to ", "the filter is a plain text",
                 "a pattern file is @", " is outside the root of ", "a folder? use ls", "invalid instance key",
                 " is longer than 500 characters", ": give @<path below ")


def when(entry: dict) -> datetime | None:
    """The entry's time, in UTC (a time without a zone is taken as UTC)."""
    try:
        t = datetime.fromisoformat(str(entry["timestamp"]).replace("Z", "+00:00"))
    except (KeyError, ValueError, TypeError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def read_jsonl(path: Path) -> tuple[list[dict], int]:
    """The entries of a transcript and the count of lines that are not entries."""
    entries: list[dict] = []
    bad = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if not isinstance(entry, dict):
            bad += 1
        elif when(entry):  # bookkeeping entries without a time are not part of the run
            entries.append(entry)
    return entries, bad


def content_of(entry: dict) -> object:
    message = entry.get("message")
    return message.get("content") if isinstance(message, dict) else message


def blocks(entry: dict) -> list[dict]:
    content = content_of(entry)
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def result_text(block: dict) -> str:
    body = block.get("content")
    if isinstance(body, list):
        return " ".join(str(b.get("text", "")) for b in body if isinstance(b, dict))
    return str(body)


def is_prompt(entry: dict) -> bool:
    """A message the user (or the parent agent, for a subagent) typed."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    content = content_of(entry)
    if isinstance(content, str):
        texts = [content]
    else:
        parts = blocks(entry)
        if any(b.get("type") == "tool_result" for b in parts):
            return False
        texts = [str(b.get("text", "")) for b in parts if b.get("type") == "text"]
    return bool(texts) and bool(texts[0].strip()) and not texts[0].lstrip().startswith(NOT_USER)


def grep_call(rest: str) -> tuple[list[str], bool] | None:
    """(the pathspecs, whether --bulk was given) of a grep/igrep call (after `<key> <op>`), None if
    unparsable. Read as git.py reads it: the flags and their values are taken out wherever they stand
    (a -x path is an exclusion, no pathspec), a bare `--` is skipped, the first word left is the rev,
    and the next the regex unless a -e gave one. A pathspec `.` is kept: the caller reads it as the
    whole tree."""
    try:
        words = shlex.split(rest)
    except ValueError:
        return None
    positional: list[str] = []
    by_e = skip = bulk = False
    for w in words:
        if skip:
            skip = False
        elif w == "-e":
            by_e = skip = True
        elif w in GREP_VALUE_FLAGS:
            skip = True
        elif w == "--bulk":
            bulk = True
        elif not w.startswith("-"):
            positional.append(w)
    return positional[1:] if by_e else positional[2:], bulk


def grep_pathspecs(rest: str) -> list[str] | None:
    """The pathspecs of a grep/igrep call (after `<key> <op>`), None if unparsable."""
    call = grep_call(rest)
    return call[0] if call else None


class Run:
    def __init__(self, sid: str, folder: str, start: datetime) -> None:
        self.sid = sid
        self.folder = folder
        self.start = start
        self.end: datetime | None = None  # the next run's start
        self.last = start  # the run's last main entry
        self.waits: list[tuple[datetime, datetime]] = []
        self.agents = 0
        self.agent_wall = 0.0
        self.agent_calls = 0
        self.turns: set[str] = set()
        self.wrapper = 0
        self.guard_refused = 0
        self.wrapper_refused = 0
        self.greps: list[float] = []
        self.bulk_greps = 0
        self.answer = ""
        self.answer_written = False
        self.answer_known = True

    def holds(self, t: datetime) -> bool:
        return self.start <= t and (self.end is None or t < self.end)

    def wait(self) -> float:
        """Seconds of user wait inside [start, last], the span `total` measures (a wait may begin in the run before)."""
        total = 0.0
        for begin, end in self.waits:
            lo = max(begin, self.start)
            hi = min(end, self.last)
            total += max((hi - lo).total_seconds(), 0.0)
        return total

    def total(self) -> float:
        return (self.last - self.start).total_seconds()

    def active(self) -> float:
        return max(self.total() - self.wait(), 0.0)


def plan_folder(block: dict, t: datetime) -> str | None:
    """The run folder whose plan.md the call writes, if that folder is dated no earlier than the day before the write.

    An older folder is an edit of an earlier run's plan, not a new run. The day is
    the local one, as the folder's date is (the transcript's times are UTC); the
    day's tolerance keeps a run going past midnight, or read in another time zone."""
    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
    name = block.get("name")
    m = None
    if name in ("Write", "Edit"):
        m = PLAN_RE.search(str(inp.get("file_path", "")))
    elif name in SHELL_TOOLS:
        m = re.search(r">\s*\S*" + PLAN_RE.pattern, str(inp.get("command", "")))
    if not m:
        return None
    try:
        dated = date.fromisoformat(m.group(1)[:10])
    except ValueError:
        return None
    return m.group(1) if dated >= t.astimezone().date() - timedelta(days=1) else None


def find_runs(sid: str, main: list[dict]) -> list[Run]:
    """One run per new run folder; it starts at the user message before the first plan write."""
    runs: list[Run] = []
    seen: set[str] = set()
    started: datetime | None = None
    for entry in main:
        t = when(entry)
        assert t is not None
        if is_prompt(entry):
            started = t
        for b in blocks(entry):
            folder = plan_folder(b, t) if b.get("type") == "tool_use" else None
            if folder and folder not in seen:
                seen.add(folder)
                start = started if started and (not runs or started > runs[-1].start) else t
                runs.append(Run(sid if not runs else f"{sid}-{len(runs) + 1}", folder, start))
    for a, b in zip(runs, runs[1:], strict=False):
        a.end = b.start
    return runs


def run_at(runs: list[Run], t: datetime) -> Run | None:
    return next((r for r in reversed(runs) if r.holds(t)), None)


def main_waits(runs: list[Run], main: list[dict]) -> None:
    """Waits for the user: an assistant turn that ended, until the user's next message."""
    prev: dict | None = None
    asked: dict[str, datetime] = {}
    for entry in main:
        t = when(entry)
        assert t is not None
        if entry.get("type") == "assistant":
            prev = entry
            asked.update({str(b.get("id")): t for b in blocks(entry) if b.get("name") == "AskUserQuestion"})
        elif is_prompt(entry):
            if prev and not any(b.get("type") == "tool_use" for b in blocks(prev)):
                begin = when(prev)
                assert begin is not None
                note_wait(runs, begin, t)
            prev = entry
        else:
            for b in blocks(entry):
                if b.get("type") == "tool_result" and (begin := asked.pop(str(b.get("tool_use_id")), None)):
                    note_wait(runs, begin, t)
            if any(b.get("type") == "tool_result" for b in blocks(entry)):
                prev = entry
        if r := run_at(runs, t):
            r.last = max(r.last, t)


def note_wait(runs: list[Run], begin: datetime, end: datetime) -> None:
    for r in runs:
        r.waits.append((begin, end))


def ends_agent(entry: dict, handbacks: set[str]) -> bool:
    """Whether the agent returns here: a text-only assistant turn, or the result of its handback call.

    Notes the ids of handback calls (a tool whose name ends in `Handback`) in `handbacks`."""
    parts = blocks(entry)
    if entry.get("type") == "assistant":
        calls = [b for b in parts if b.get("type") == "tool_use"]
        handbacks.update(str(b.get("id")) for b in calls if str(b.get("name")).endswith("Handback"))
        return not calls and any(b.get("type") == "text" for b in parts)
    return any(b.get("type") == "tool_result" and str(b.get("tool_use_id")) in handbacks for b in parts)


def busy_seconds(entries: list[dict]) -> float:
    """Summed busy spans of an agent: a span ends where the agent returns and the next starts at the
    next entry that is not the same turn going on (a resume, meta or not), so idle time between a
    return and a resume is left out while a long tool call inside a span counts."""
    total = 0.0
    start = last = None
    ended = False
    handbacks: set[str] = set()
    for entry in entries:
        t = when(entry)
        assert t is not None
        if start is None or last is None:
            start = last = t
        elif ended and entry.get("type") != "assistant":
            total += (last - start).total_seconds()
            start = last = t
        else:
            last = max(last, t)
        ended = ends_agent(entry, handbacks)
    return total + ((last - start).total_seconds() if start and last else 0.0)


def fold_agents(runs: list[Run], groups: dict[str, list[dict]]) -> None:
    for entries in groups.values():
        entries.sort(key=lambda e: when(e) or datetime.min.replace(tzinfo=UTC))
        # An agent starts with its first message: a file may open with a meta attachment dated earlier.
        t = when(next((e for e in entries if e.get("type") in ("user", "assistant")), entries[0]))
        assert t is not None
        if r := run_at(runs, t):
            r.agents += 1
            r.agent_wall += busy_seconds(entries)


def fold_calls(runs: list[Run], stream: list[tuple[dict, bool]]) -> None:
    pending: dict[str, tuple[datetime, str, Run, bool]] = {}
    for n, (entry, in_agent) in enumerate(stream):
        t = when(entry)
        assert t is not None
        r = run_at(runs, t)
        if r is None:
            continue
        if in_agent and entry.get("type") == "assistant":
            message = entry.get("message")
            r.turns.add(str(message.get("id") if isinstance(message, dict) and message.get("id") else f"#{n}"))
        for b in blocks(entry):
            if b.get("type") == "tool_use":
                note_call(r, b, t, in_agent, pending)
            elif b.get("type") == "tool_result":
                note_result(b, t, pending)


def note_call(run: Run, block: dict, t: datetime, in_agent: bool, pending: dict) -> None:
    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
    name = str(block.get("name"))
    cmd = str(inp.get("command", "")) if name in SHELL_TOOLS else ""
    if in_agent:
        run.agent_calls += 1
    elif name in ("Write", "Edit", "MultiEdit") and ANSWER_RE.search(str(inp.get("file_path", ""))):
        replay(run, name, inp)
    elif ANSWER_SHELL_RE.search(cmd) or copies_to_answer(cmd):
        run.answer_written, run.answer_known = True, False
    if m := WRAPPER_RE.search(cmd):
        run.wrapper += 1
        kind, bulk = "wrapper", False
        if m.group(2) in ("grep", "igrep"):  # `files` reads no file: never a grep here
            call = grep_call(m.group(3))
            if call is not None:
                bulk = call[1]
                if not call[0] or "." in call[0]:
                    kind = "grep"
        pending[str(block.get("id"))] = (t, kind, run, bulk)


def copies_to_answer(cmd: str) -> bool:
    """Whether a `cp` or `mv` in the command has answer.md as its destination (the last argument)."""
    for m in COPY_RE.finditer(cmd):
        try:
            words = shlex.split(m.group(1))
        except ValueError:
            words = m.group(1).split()
        if len(words) >= 2 and ANSWER_RE.search("/" + words[-1]):
            return True
    return False


def replay(run: Run, name: str, inp: dict) -> None:
    """The text of answer.md after a Write, with later Edits applied."""
    if name == "Write":
        run.answer, run.answer_written, run.answer_known = str(inp.get("content", "")), True, True
        return
    edits = inp.get("edits") if name == "MultiEdit" and isinstance(inp.get("edits"), list) else [inp]
    for e in edits:
        if isinstance(e, dict) and run.answer_known:
            count = -1 if e.get("replace_all") else 1
            run.answer = run.answer.replace(str(e.get("old_string", "")), str(e.get("new_string", "")), count)


def wrapper_refusal(text: str) -> bool:
    """Whether an error result is the wrapper refusing the call's form (see REFUSAL_FORMS)."""
    m = WRAPPER_ERROR_RE.match(text)
    return bool(m) and not QUOTES_GIT_RE.match(m.group(1)) and any(form in m.group(1) for form in REFUSAL_FORMS)


def note_result(block: dict, t: datetime, pending: dict) -> None:
    """Counts a wrapper call's result: refused by the guard, refused by the wrapper, or a whole-tree
    grep that ran (a refused grep, or one the wrapper failed, searched nothing; a timed-out one did).
    A grep with --bulk that ran is counted too, scoped or not: it also reads the large files."""
    started = pending.pop(str(block.get("tool_use_id")), None)
    if not started:
        return
    begun, kind, run, bulk = started
    text = result_text(block)
    failed = block.get("is_error") is True
    if failed and "wiki guard:" in text:
        run.guard_refused += 1
    elif failed and wrapper_refusal(text):
        run.wrapper_refused += 1
    elif not (failed and WRAPPER_ERROR_RE.match(text)):
        run.bulk_greps += bulk
        if kind == "grep":
            run.greps.append((t - begun).total_seconds())


def session_id(stem: str) -> str:
    if re.fullmatch(r"[0-9a-fA-F]{8}[0-9a-fA-F-]*", stem):
        return stem[:8]
    return hashlib.sha1(stem.encode()).hexdigest()[:8]


def analyse(path: Path) -> tuple[list[Run], int, int]:
    """(the runs of a session, malformed lines, unreadable transcripts). Any failure skips the transcript."""
    try:
        return _analyse(path)
    except Exception:  # a transcript of an unknown shape is counted, never a traceback
        return [], 0, 1


def _analyse(path: Path) -> tuple[list[Run], int, int]:
    try:
        entries, bad = read_jsonl(path)
    except (OSError, UnicodeDecodeError):
        return [], 0, 1
    if not entries:
        return [], bad, 1 if bad else 0
    # An away summary is written when the user comes back to an idle terminal: not run time.
    main = [e for e in entries if not e.get("isSidechain") and e.get("subtype") != "away_summary"]
    runs = find_runs(session_id(path.stem), main)
    if not runs:
        return [], bad, 0
    stream = [(e, bool(e.get("isSidechain"))) for e in entries]
    groups: dict[str, list[dict]] = {}
    loose = 0
    for e in entries:
        if e.get("isSidechain"):
            if not e.get("agentId") and is_prompt(e):
                loose += 1
            groups.setdefault(str(e.get("agentId") or f"sidechain-{max(loose, 1)}"), []).append(e)
    unreadable = 0
    for sub in sorted((path.parent / path.stem / "subagents").glob("agent-*.jsonl")):
        try:
            sub_entries, sub_bad = read_jsonl(sub)
        except (OSError, UnicodeDecodeError):
            unreadable += 1
            continue
        bad += sub_bad
        if sub_entries:
            groups.setdefault(sub.stem.removeprefix("agent-"), []).extend(sub_entries)
            stream += [(e, True) for e in sub_entries]
    main_waits(runs, main)
    fold_agents(runs, groups)
    fold_calls(runs, stream)
    return runs, bad, unreadable


def transcripts(args: list[str]) -> list[Path]:
    found: list[Path] = []
    for arg in args:
        p = Path(arg)
        found += sorted(p.rglob("*.jsonl")) if p.is_dir() else [p]
    return [p for p in found if "subagents" not in p.parts]


def minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f}"


def row(run: Run) -> list[str]:
    wall = run.agent_wall
    grep = sum(run.greps)
    turns = len(run.turns)
    known = run.answer_written and run.answer_known
    refused = run.guard_refused + run.wrapper_refused
    return [run.sid, minutes(run.total()), minutes(run.active()), str(run.agents), minutes(wall),
            str(run.wrapper), str(len(run.greps)), f"{grep:.0f}", f"{100 * grep / wall:.0f}%" if wall else "-",
            str(run.bulk_greps),
            str(run.guard_refused), str(run.wrapper_refused), f"{100 * refused / run.wrapper:.1f}%" if run.wrapper else "-",
            f"{run.agent_calls / turns:.1f}" if turns else "-",
            str(len(CLAIM_RE.findall(run.answer))) if known else "-",
            str(len(CITE_RE.findall(run.answer))) if known else "-"]


HEADER = ["run", "total_min", "active_min", "agents", "agent_min", "wrapper", "whole_greps", "grep_s",
          "grep_share", "bulk_greps", "guard_refused", "wrapper_refused", "refused_share", "calls_per_turn", "claims", "cites"]


def main(argv: list[str]) -> int:
    if not argv:
        sys.stdout.write("usage: research_timing.py <transcript folder or .jsonl>...\n")
        return 0
    runs: list[Run] = []
    bad = unreadable = 0
    for path in transcripts(argv):
        found, b, u = analyse(path)
        runs += found
        bad += b
        unreadable += u
    for line in [HEADER, *[row(r) for r in runs]]:
        sys.stdout.write("\t".join(line) + "\n")
    # A run with no agents (a stray plan write, a run given up at setup) is not a research run to compare.
    active = [r.active() for r in runs if r.agents]
    median = statistics.median(active) if active else 0.0
    if bare := [r.sid for r in runs if not r.agents]:
        sys.stdout.write(f"no agents, left out of the summary: {' '.join(bare)}\n")
    sys.stdout.write(f"runs {len(active)}; active median {minutes(median)} min, summed {minutes(sum(active))} min; "
                     f"malformed lines skipped {bad}; transcripts skipped {unreadable}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
