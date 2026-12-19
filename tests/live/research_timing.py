"""tests/live/research_timing.py: where the time of `/wiki:research` runs goes.

    python tests/live/research_timing.py <transcript folder or .jsonl>...

Reads Claude Code session transcripts (JSONL). A research run is a main
session that writes `.../runs/<YYYY-MM-DD>-<slug>/plan.md`. Subagents are read
both as `isSidechain` entries in the session file and as the files under
`<session>/subagents/`. Prints numbers and run IDs only: the run ID is the first
8 characters of the main session's UUID. No slug, path or transcript text is
ever printed. Standard library only; always exits 0 (a transcript it can't
parse is counted and skipped).
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import statistics
import sys
from datetime import datetime
from pathlib import Path

PLAN_RE = re.compile(r"runs[/\\]\d{4}-\d\d-\d\d-[^/\\\s\"']+[/\\]plan\.md")
WRAPPER_RE = re.compile(r"(?:\bgit\.sh|\brun\s+codebase\s+git\.py)\s+(\S+)\s+([a-z][a-z-]*)\b(.*)", re.S)
CLAIM_RE = re.compile(r"^\W*C\d+:", re.M)
CITE_RE = re.compile(r"\S+#L\d+-L\d+ @[0-9a-fA-F]{7,40}")
NOT_HUMAN = ("<task-notification", "<system-reminder", "<command-", "<local-command")
GREP_VALUE_FLAGS = {"-m", "-A", "-B", "-C"}


def when(entry: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(entry["timestamp"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return None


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


def blocks(entry: dict) -> list[dict]:
    content = (entry.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def result_text(block: dict) -> str:
    body = block.get("content")
    if isinstance(body, list):
        return " ".join(str(b.get("text", "")) for b in body if isinstance(b, dict))
    return str(body)


def is_human(entry: dict) -> bool:
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip()) and not content.lstrip().startswith(NOT_HUMAN)
    texts = [str(b.get("text", "")) for b in blocks(entry) if b.get("type") == "text"]
    return bool(texts) and not any(b.get("type") == "tool_result" for b in blocks(entry)) \
        and not texts[0].lstrip().startswith(NOT_HUMAN)


def grep_pathspecs(rest: str) -> list[str] | None:
    """The pathspecs of a grep/igrep call (after `<key> <op>`), None if unparsable."""
    try:
        words = shlex.split(rest)
    except ValueError:
        return None
    words = words[1:]  # the rev
    positional: list[str] = []
    by_e = skip = after_dashes = False
    for w in words:
        if skip:
            skip = False
        elif after_dashes:
            positional.append(w)
        elif w == "--":
            after_dashes = True
        elif w == "-e":
            by_e = skip = True
        elif w in GREP_VALUE_FLAGS:
            skip = True
        elif not w.startswith("-"):
            positional.append(w)
    return positional if by_e else positional[1:]


class Run:
    def __init__(self, sid: str) -> None:
        self.sid = sid
        self.times: list[datetime] = []
        self.wait = 0.0
        self.agents: dict[str, list[datetime]] = {}
        self.turns: set[str] = set()
        self.agent_calls = 0
        self.wrapper = 0
        self.refused = 0
        self.greps: list[float] = []
        self.answer = ""
        self.is_run = False
        self.pending: dict[str, tuple[datetime, str, str]] = {}


def scan(run: Run, entries: list[dict], agent: str | None) -> None:
    """Fold one transcript (the main session, or one subagent) into the run."""
    prev: dict | None = None
    for entry in entries:
        t = when(entry)
        assert t is not None
        side = agent if agent is not None else (str(entry.get("agentId") or "sidechain") if entry.get("isSidechain") else None)
        if side is not None:
            run.agents.setdefault(side, []).append(t)
        else:
            run.times.append(t)
            if is_human(entry) and prev and prev.get("type") == "assistant" \
                    and not any(b.get("type") == "tool_use" for b in blocks(prev)):
                run.wait += (t - when(prev)).total_seconds()  # type: ignore[operator]
            if entry.get("type") in ("user", "assistant"):
                prev = entry
        for b in blocks(entry):
            if b.get("type") == "tool_use":
                note(run, b, t, side is not None)
            elif b.get("type") == "tool_result":
                done(run, b, t, side is not None)


def note(run: Run, block: dict, t: datetime, in_agent: bool) -> None:
    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
    name = str(block.get("name"))
    cmd = str(inp.get("command", "")) if name == "Bash" else ""
    target = str(inp.get("file_path", "")) if name in ("Write", "Edit") else ""
    if PLAN_RE.search(target) or (cmd and re.search(r">\s*\S*" + PLAN_RE.pattern, cmd)):
        run.is_run = True
    if name == "Write" and re.search(r"[/\\]answer\.md$", target):
        run.answer = str(inp.get("content", ""))
    if in_agent:
        run.agent_calls += 1
    kind = ""
    if name == "AskUserQuestion":
        kind = "ask"
    elif m := WRAPPER_RE.search(cmd):
        run.wrapper += 1
        kind = "wrapper"
        if m.group(2) in ("grep", "igrep"):
            specs = grep_pathspecs(m.group(3))
            if specs is not None and (not specs or "." in specs):
                kind = "grep"
    if kind:
        run.pending[str(block.get("id"))] = (t, kind, "")


def done(run: Run, block: dict, t: datetime, in_agent: bool) -> None:
    started = run.pending.pop(str(block.get("tool_use_id")), None)
    if not started:
        return
    seconds = (t - started[0]).total_seconds()
    if started[1] == "ask" and not in_agent:
        run.wait += seconds
    elif started[1] in ("wrapper", "grep"):
        if started[1] == "grep":
            run.greps.append(seconds)
        if "wiki guard:" in result_text(block):
            run.refused += 1


def assistant_turns(entries: list[dict], run: Run, tag: str) -> None:
    for entry in entries:
        if entry.get("type") == "assistant":
            run.turns.add(tag + str((entry.get("message") or {}).get("id") or id(entry)))


def analyse(path: Path) -> tuple[Run | None, int, int]:
    """(the run or None, malformed lines, unreadable transcripts)."""
    try:
        entries, bad = read_jsonl(path)
    except (OSError, UnicodeDecodeError):
        return None, 0, 1
    if not entries:
        return None, bad, 1 if bad else 0
    stem = path.stem
    sid = stem[:8] if re.fullmatch(r"[0-9a-fA-F]{8}[0-9a-fA-F-]*", stem) else hashlib.sha1(stem.encode()).hexdigest()[:8]
    run = Run(sid)
    scan(run, entries, None)
    assistant_turns([e for e in entries if e.get("isSidechain")], run, "s")
    unreadable = 0
    for sub in sorted((path.parent / stem / "subagents").glob("agent-*.jsonl")):
        try:
            sub_entries, sub_bad = read_jsonl(sub)
        except (OSError, UnicodeDecodeError):
            unreadable += 1
            continue
        bad += sub_bad
        if sub_entries:
            scan(run, sub_entries, sub.stem)
            assistant_turns(sub_entries, run, sub.stem)
    return (run if run.is_run else None), bad, unreadable


def transcripts(args: list[str]) -> list[Path]:
    found: list[Path] = []
    for arg in args:
        p = Path(arg)
        found += sorted(p.rglob("*.jsonl")) if p.is_dir() else [p]
    return [p for p in found if "subagents" not in p.parts]


def minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f}"


def row(run: Run) -> list[str]:
    total = (max(run.times) - min(run.times)).total_seconds() if run.times else 0.0
    wall = sum((max(v) - min(v)).total_seconds() for v in run.agents.values())
    grep = sum(run.greps)
    cites = len(CITE_RE.findall(run.answer))
    turns = len(run.turns)
    return [run.sid, minutes(total), minutes(max(total - run.wait, 0.0)), str(len(run.agents)), minutes(wall),
            str(run.wrapper), str(len(run.greps)), f"{grep:.0f}", f"{100 * grep / wall:.0f}%" if wall else "-",
            str(run.refused), f"{100 * run.refused / run.wrapper:.0f}%" if run.wrapper else "-",
            f"{run.agent_calls / turns:.1f}" if turns else "-", str(len(CLAIM_RE.findall(run.answer))), str(cites)]


HEADER = ["run", "total_min", "active_min", "agents", "agent_min", "wrapper", "whole_greps", "grep_s",
          "grep_share", "refused", "refused_share", "calls_per_turn", "claims", "cites"]


def main(argv: list[str]) -> int:
    if not argv:
        sys.stdout.write("usage: research_timing.py <transcript folder or .jsonl>...\n")
        return 0
    runs: list[Run] = []
    bad = unreadable = 0
    for path in transcripts(argv):
        run, b, u = analyse(path)
        bad += b
        unreadable += u
        if run:
            runs.append(run)
    rows = [row(r) for r in runs]
    for line in [HEADER, *rows]:
        sys.stdout.write("\t".join(line) + "\n")
    active = [max((max(r.times) - min(r.times)).total_seconds() - r.wait, 0.0) for r in runs if r.times]
    median = statistics.median(active) if active else 0.0
    sys.stdout.write(f"runs {len(runs)}; active median {minutes(median)} min, summed {minutes(sum(active))} min; "
                     f"malformed lines skipped {bad}; transcripts skipped {unreadable}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
