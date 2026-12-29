"""wc_log.py, the wiki-context server's call log, and wc_summary.py, what
`log-summary` says about it: the fields of each line, where the log is, one
writer's appends, rotation and lock, reading it back, the summary's texts,
and three processes writing one log at once (the module's only process
starts)."""

import errno
import importlib
import json
import os
import re
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from wiki_context_story import WC

wc_log, wc_summary = map(importlib.import_module, ("wc_log", "wc_summary"))
Log, Outcome, Seen, Session = wc_summary.Log, wc_log.Outcome, wc_log.Seen, wc_log.Session

WINDOWS = sys.platform == "win32"
TIME = "2026-12-29T10:11:12Z"
WIKI_SHA, HEAD = "c3" * 20, "6c" * 20
SESSION = Session("a1b2c3d4", 4711, "claude-code", "2.1.358", "2025-11-25")
SEEN = Seen("shop", "feat/invoices", HEAD)
SERVED = Outcome("ok", WIKI_SHA, ("wiki/components/billing.md",), (1, 0), cut=False, ms=84)
NAMED = {"session": "a1b2c3d4", "pid": 4711}
FROM = {"folder": "shop", "branch": "feat/invoices", "head": HEAD}


def p(id_, *values):
    return pytest.param(*values, id="wc-log/" + id_)


def line(n, pad=0):
    return {"event": "call", "time": TIME, "n": n, "pad": "x" * pad}


def numbers(found):
    return [r["n"] for r in found[0]]


@pytest.fixture
def log(tmp_path):
    """A log folder that isn't there yet, as wc_log takes one."""
    return str(tmp_path / "cache" / "team-wiki")


# --- the records ---

@pytest.mark.parametrize("record, expected", [
    p("start", wc_log.start_record(TIME, SESSION, SEEN, WIKI_SHA), {
        "event": "start", "time": TIME, **NAMED, "client": "claude-code", "client_version": "2.1.358",
        "protocol": "2025-11-25", **FROM, "commit": WIKI_SHA}),
    p("start-unknown", wc_log.start_record(TIME, Session("a1b2c3d4", 4711), Seen(), ""), {
        "event": "start", "time": TIME, **NAMED, "client": "", "client_version": "", "protocol": "",
        "folder": "", "branch": "", "head": "", "commit": ""}),
    p("start-outside", wc_log.outside_start(TIME), {"event": "start", "time": TIME, "outside": True}),
    p("call", wc_log.call_record(TIME, SESSION, SEEN, ("context_for_files", {"paths": ["src/a.py"]}), SERVED), {
        "event": "call", "time": TIME, **NAMED, "tool": "context_for_files", "arguments": {"paths": ["src/a.py"]},
        **FROM, "commit": WIKI_SHA, "pages": ["wiki/components/billing.md"], "tiers": [1, 0], "cut": False,
        "ms": 84, "outcome": "ok", "error": ""}),
    p("call-unknown", wc_log.call_record(TIME, SESSION, Seen(), ("wiki_info", {}), Outcome("error", error="no")), {
        "event": "call", "time": TIME, **NAMED, "tool": "wiki_info", "arguments": {},
        "folder": "", "branch": "", "head": "", "commit": "", "pages": [], "tiers": [], "cut": False,
        "ms": 0, "outcome": "error", "error": "no"}),
    p("call-outside", wc_log.outside_call(TIME, "wiki_info"), {
        "event": "call", "time": TIME, "tool": "wiki_info", "outcome": "error", "outside": True}),
    p("end", wc_log.end_record(TIME, SESSION), {"event": "end", "time": TIME, **NAMED}),
])
def test_records(record, expected):
    """Every field in its order, with the JSON type its value has here."""
    assert json.dumps(record) == json.dumps(expected)


LONG, SHORTENED = "é" * 201, "é" * 200 + "…"


@pytest.mark.parametrize("given, logged", [
    p("argument-at-the-limit", "a" * 200, "a" * 200),
    p("argument-long", LONG, SHORTENED),
    p("argument-list", ["a"] * 19 + [LONG, "b"], ["a"] * 19 + [SHORTENED]),
    p("argument-boolean", True, True),
    p("argument-number", 7, "number"),
    p("argument-fraction", 0.5, "number"),
    p("argument-null", None, "null"),
    p("argument-object", {"key": "text"}, "object"),
    p("argument-list-of-others", [1, None, False, {"k": 1}, ["a"]], ["number", "null", False, "object", "array"]),
])
def test_arguments(given, logged):
    record = wc_log.call_record(TIME, SESSION, SEEN, ("read_page", {"path": given}), SERVED)
    assert json.dumps(record["arguments"]) == json.dumps({"path": logged})


@pytest.mark.parametrize("error, logged", [
    p("error-to-the-semicolon", 'no section "x" in wiki/a.md; it has: Pitfalls; Rules', 'no section "x" in wiki/a.md'),
    p("error-long", LONG, SHORTENED),
])
def test_error(error, logged):
    record = wc_log.call_record(TIME, SESSION, SEEN, ("read_page", {}), Outcome("error", error=error))
    assert record["error"] == logged


@pytest.mark.checks("wc-log/client-long")
def test_long_client():
    """The client names itself: its texts are cut like an argument."""
    record = wc_log.start_record(TIME, Session("a1b2c3d4", 1, LONG, LONG, LONG), SEEN, "")
    assert [record[k] for k in ("client", "client_version", "protocol")] == [SHORTENED] * 3


# --- where the log is ---

@pytest.mark.parametrize("name, safe", [
    p("name-plain", "team-wiki_2.0", "team-wiki_2.0"),
    p("name-runs", "team  wiki: a/b\\c", "team-wiki-a-b-c"),
    p("name-composed", "Sto\u0308rrelse", "St\u00f6rrelse"),
    p("name-ends", " .-team-. ", "team"),
    p("name-long", "a" * 90, "a" * 80),
    p("name-cut-at-a-dot", "a" * 79 + ".b", "a" * 79),
    p("name-device-after-the-cut", "nul" + "-" * 80 + "x", "_nul"),
    p("name-device-long", "nul." + "a" * 90, "_nul." + "a" * 75),
    p("name-device", "CON", "_CON"),
    p("name-device-ending", "nul.txt.md", "_nul.txt.md"),
    p("name-device-number", "lpt1", "_lpt1"),
    p("name-device-superscript", "com\u00b9", "_com\u00b9"),
    p("name-no-device", "console", "console"),
    p("name-com10", "com10", "com10"),
    p("name-empty", "", "unconfigured"),
    p("name-nothing-left", "../..", "unconfigured"),
])
def test_safe_name(name, safe):
    assert wc_log.safe_name(name) == safe


@pytest.mark.parametrize("env, windows, folder", [
    p("home-windows", {"HOME": "/c/other", "USERPROFILE": "C:\\Users\\user"}, True, "C:/Users/user"),
    p("home-windows-home-only", {"HOME": "C:\\Users\\user"}, True, "C:/Users/user"),
    p("home-elsewhere", {"HOME": "/home/user", "USERPROFILE": "C:\\Users\\user"}, False, "/home/user"),
    p("home-elsewhere-unset", {"USERPROFILE": "C:\\Users\\user"}, False, ""),
    p("home-windows-unset", {"HOME": "", "USERPROFILE": ""}, True, ""),
])
def test_home(env, windows, folder):
    assert wc_log.home(env, windows) == folder


ABSOLUTE = "C:\\logs" if WINDOWS else "/logs"
HOME = "C:/Users/user" if WINDOWS else "/home/user"
AT_HOME = {"HOME": HOME, "USERPROFILE": HOME}
NOT_ABSOLUTE = "WIKI_CONTEXT_LOG is not an absolute folder"


@pytest.mark.parametrize("env, folder, why", [
    p("target-default", {}, HOME + "/.cache/wiki-context/team-wiki", ""),
    p("target-empty", {"WIKI_CONTEXT_LOG": ""}, HOME + "/.cache/wiki-context/team-wiki", ""),
    p("target-override", {"WIKI_CONTEXT_LOG": ABSOLUTE}, ABSOLUTE, ""),
    p("target-off", {"WIKI_CONTEXT_LOG": "Off"}, "", ""),
    p("target-relative", {"WIKI_CONTEXT_LOG": "logs"}, "", NOT_ABSOLUTE),
    p("target-no-home", {"HOME": "", "USERPROFILE": ""}, "", "HOME is not set"),
    p("target-relative-home", {"HOME": "rel", "USERPROFILE": "rel"}, "", "HOME is not set"),
])
def test_target(env, folder, why):
    assert wc_log.target({**AT_HOME, **env}, "team wiki") == wc_log.Target(folder, why)


@pytest.mark.skipif(not WINDOWS, reason="drives are Windows'")
@pytest.mark.checks("wc-log/target-no-drive")
def test_target_without_a_drive():
    """Python before 3.13 calls it absolute."""
    assert wc_log.target({"WIKI_CONTEXT_LOG": "/logs"}, "w") == wc_log.Target("", NOT_ABSOLUTE)


@pytest.mark.checks("wc-log/file-for")
def test_file_for():
    assert [wc_log.file_for(c) for c in ("wiki-context-source", "claude-code", "")] == [
        "source-calls.jsonl", "calls.jsonl", "calls.jsonl"]


# --- append ---

@pytest.mark.checks("wc-log/append")
def test_append(log):
    """Makes the folder; one compact ASCII line each, ending in a bare \\n."""
    assert wc_log.append(log, wc_log.CALLS, {"event": "end", "time": "é"}) == ""
    assert wc_log.append(log, wc_log.CALLS, {"event": "end", "time": "2"}) == ""
    with open(os.path.join(log, "calls.jsonl"), "rb") as f:
        assert f.read() == b'{"event":"end","time":"\\u00e9"}\n{"event":"end","time":"2"}\n'
    assert sorted(os.listdir(log)) == ["calls.jsonl", "calls.lock"]


@pytest.mark.skipif(WINDOWS, reason="file modes are POSIX'")
@pytest.mark.checks("wc-log/append-private")
def test_append_is_private(log):
    assert wc_log.append(log, wc_log.CALLS, line(1)) == ""
    paths = [log, *(os.path.join(log, name) for name in os.listdir(log))]
    assert sorted(os.stat(path).st_mode & 0o777 for path in paths) == [0o600, 0o600, 0o700]


def in_the_way(path, *, folder):
    """A file or folder where the log wants the other."""
    if folder:
        os.makedirs(path)
    else:
        os.makedirs(os.path.dirname(path))
        open(path, "wb").close()


@pytest.mark.parametrize("below, folder", [
    p("append-folder-is-a-file", "", False),
    p("append-lock-is-a-folder", "calls.lock", True),
    p("append-log-is-a-folder", "calls.jsonl", True),
])
def test_append_cannot(log, monkeypatch, below, folder):
    """Why not, without a path in it, and without waiting."""
    monkeypatch.setattr(time, "sleep", lambda _: pytest.fail("waited"))
    in_the_way(os.path.join(log, below) if below else log, folder=folder)
    why = wc_log.append(log, wc_log.CALLS, line(1))
    assert why and why != wc_log.LOCKED
    assert not re.search(r"[/\\]|team-wiki|calls", why), why


@pytest.mark.checks("wc-log/append-lock-error")
def test_append_lock_error(log, monkeypatch):
    """A file system without locks: no waiting for one."""
    def no_locks(fd):
        raise OSError(errno.ENOLCK, "No locks available")
    monkeypatch.setattr(wc_log, "_lock_once", no_locks)
    monkeypatch.setattr(time, "sleep", lambda _: pytest.fail("waited"))
    assert wc_log.append(log, wc_log.CALLS, line(1)) == "No locks available"
    assert os.listdir(log) == ["calls.lock"]


@pytest.mark.checks("wc-log/append-short-write")
def test_append_short_write(log, monkeypatch):
    """A full disk takes part of a line: said, and the next line starts anew."""
    real = os.write
    with monkeypatch.context() as m:
        m.setattr(os, "write", lambda fd, data: real(fd, data[:9]))
        assert wc_log.append(log, wc_log.CALLS, line(1)) == "only part of the line could be written"
    assert wc_log.append(log, wc_log.CALLS, line(2)) == ""
    found = wc_log.read(log, wc_log.CALLS)
    assert (numbers(found), found[1]) == ([2], 1)


@pytest.mark.checks("wc-log/rotation")
def test_rotation(log, monkeypatch):
    """The line that would pass the limit starts a new file; one older file
    is kept. A line longer than the limit still gets in."""
    size = len(json.dumps(line(1), separators=(",", ":"))) + 1
    monkeypatch.setattr(wc_log, "MAX_BYTES", 2 * size)
    assert [wc_log.append(log, wc_log.CALLS, line(n)) for n in range(1, 6)] == [""] * 5
    assert sorted(os.listdir(log)) == ["calls.jsonl", "calls.jsonl.1", "calls.lock"]
    assert os.path.getsize(os.path.join(log, "calls.jsonl.1")) == 2 * size
    assert numbers(wc_log.read(log, wc_log.CALLS)) == [3, 4, 5]
    assert wc_log.append(log, wc_log.CALLS, line(6, pad=3 * size)) == ""
    assert numbers(wc_log.read(log, wc_log.CALLS)) == [5, 6]


@pytest.mark.checks("wc-log/rotation-fails")
def test_rotation_fails(log, monkeypatch):
    """A reader has the file open (Windows): the file grows on."""
    def in_use(src, dst):
        raise PermissionError(errno.EACCES, "Permission denied", src)
    monkeypatch.setattr(wc_log, "MAX_BYTES", 1)
    monkeypatch.setattr(os, "replace", in_use)
    assert [wc_log.append(log, wc_log.CALLS, line(n)) for n in (1, 2)] == ["", ""]
    assert numbers(wc_log.read(log, wc_log.CALLS)) == [1, 2]
    assert sorted(os.listdir(log)) == ["calls.jsonl", "calls.lock"]


@pytest.fixture
def tries(monkeypatch):
    """The lock's tries, counted."""
    real, seen = wc_log._lock_once, []

    def counted(fd):
        seen.append(fd)
        real(fd)
    monkeypatch.setattr(wc_log, "_lock_once", counted)
    return seen


@pytest.mark.checks("wc-log/lock-held")
def test_lock_held(log, tries, monkeypatch):
    """Held by another: LOCKED after `wait` (on a clock only sleeping moves),
    after one try with wait 0, and the line is lost; free again, the next is
    written."""
    slept = []
    monkeypatch.setattr(wc_log, "time", SimpleNamespace(monotonic=lambda: sum(slept), sleep=slept.append))
    assert wc_log.append(log, wc_log.CALLS, line(1)) == ""
    with wc_log._locked(log, 0, 0) as why:
        assert why == ""
        tries.clear()
        assert wc_log.append(log, wc_log.CALLS, line(2), 0) == wc_log.LOCKED
        assert (len(tries), slept) == (1, [])
        tries.clear()
        assert wc_log.append(log, wc_log.CALLS, line(3), 0.05) == wc_log.LOCKED
        assert 0.05 <= sum(slept) < 0.05 + 2 * wc_log.LOCK_RETRY
        assert len(tries) == len(slept) + 1
    assert wc_log.append(log, wc_log.CALLS, line(4), 0) == ""
    assert numbers(wc_log.read(log, wc_log.CALLS)) == [1, 4]


@pytest.mark.checks("wc-log/lock-freed")
def test_lock_freed_while_waiting(log, monkeypatch):
    """The wait ends when the lock does."""
    os.makedirs(log)
    held = wc_log._locked(log, 0, os.O_CREAT)
    assert held.__enter__() == ""
    monkeypatch.setattr(time, "sleep", lambda _: held.__exit__(None, None, None))
    assert wc_log.append(log, wc_log.CALLS, line(1), 60) == ""


# --- read ---

@pytest.mark.checks("wc-log/read")
def test_read(log):
    """`.1` first; what isn't a record is counted. A line cut off by a crash
    costs itself only: append starts a new one."""
    os.makedirs(log)
    good = [json.dumps(line(n)).encode() for n in range(3)]
    odd = [b"[1]", b"{", b'{"event":"call"}', b'{"event":1,"time":"%s"}' % TIME.encode(), b"\xff", b"[" * 100_000,
           *(json.dumps({"event": "end", "time": t}).encode() for t in ("", "zz", "2026-12-29", TIME + "\n", 5))]
    with open(os.path.join(log, "calls.jsonl.1"), "wb") as f:
        f.write(b"\n".join([good[0], *odd, b"", good[1]]) + b"\n")
    with open(os.path.join(log, "calls.jsonl"), "wb") as f:
        f.write(good[2] + b"\n" + good[0][:20])
    assert wc_log.append(log, wc_log.CALLS, line(3)) == ""
    found = wc_log.read(log, wc_log.CALLS)
    assert (numbers(found), found[1]) == ([0, 1, 2, 3], len(odd) + 1)


@pytest.mark.checks("wc-log/read-nothing")
def test_read_nothing(tmp_path):
    """A missing folder or log is empty, and stays missing."""
    assert wc_log.read(str(tmp_path / "gone"), wc_log.CALLS) == ((), 0)
    assert wc_log.read(str(tmp_path), wc_log.CALLS) == ((), 0)
    assert os.listdir(tmp_path) == []


@pytest.mark.checks("wc-log/read-unreadable")
def test_read_unreadable(log):
    """A log that is there but can't be read isn't an empty one."""
    in_the_way(os.path.join(log, "calls.jsonl"), folder=True)
    assert wc_log.read(log, wc_log.CALLS) == ((), 1)


@pytest.mark.checks("wc-log/read-takes-the-lock")
def test_read_takes_the_lock(log, monkeypatch):
    """No writer can rotate between the reads of the two files."""
    assert wc_log.append(log, wc_log.CALLS, line(1)) == ""
    real, meanwhile = wc_log._lines, []

    def lines_while_another_writes(path):
        meanwhile.append(wc_log.append(log, wc_log.CALLS, line(2), wait=0))
        return real(path)
    monkeypatch.setattr(wc_log, "_lines", lines_while_another_writes)
    assert numbers(wc_log.read(log, wc_log.CALLS)) == [1]
    assert meanwhile == [wc_log.LOCKED] * 2


@pytest.mark.checks("wc-log/read-lock-held")
def test_read_lock_held(log, monkeypatch):
    monkeypatch.setattr(wc_log, "LOCK_WAIT", 0.02)
    assert wc_log.append(log, wc_log.CALLS, line(1)) == ""
    with wc_log._locked(log, 0, 0):
        assert numbers(wc_log.read(log, wc_log.CALLS)) == [1]


# --- several processes ---

WRITERS, LINES = 3, 100
# Writes only once every writer is there, so they do meet; the wait for the
# lock is one no machine is slow enough to use up.
WRITER = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
import wc_log
folder, me, writers, lines = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
wc_log.MAX_BYTES = 6000
open(os.path.join(folder, "ready-" + me), "w").close()
give_up = time.monotonic() + 60
while sum(name.startswith("ready-") for name in os.listdir(folder)) < writers:
    if time.monotonic() > give_up:
        sys.exit("the other writers never came")
    time.sleep(0.001)
for n in range(lines):
    why = wc_log.append(folder, wc_log.CALLS, {"event": "call", "time": "2026-12-29T10:11:12Z", "session": me, "n": n, "pad": "x" * (n % 7 * 20)}, 60)
    if why:
        sys.exit(why)
"""


@pytest.mark.checks("wc-log/several-writers")
def test_several_writers(log, tmp_path):
    """No line torn and none lost but to rotation: what is left of a writer's
    lines is its last ones, without a gap."""
    os.makedirs(log)
    env = {**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
    writers = [subprocess.Popen([sys.executable, "-I", "-S", "-c", WRITER, str(WC), log, str(me), str(WRITERS), str(LINES)],
                                stderr=subprocess.PIPE, env=env) for me in range(WRITERS)]
    assert [(w.communicate(timeout=120)[1], w.returncode) for w in writers] == [(b"", 0)] * WRITERS
    records, unread = wc_log.read(log, wc_log.CALLS)
    assert unread == 0 and records
    assert os.path.exists(os.path.join(log, "calls.jsonl.1"))
    for me in range(WRITERS):
        left = [r["n"] for r in records if r["session"] == str(me)]
        assert left == list(range(LINES - len(left), LINES)), me


# --- the summary ---

def start(session, branch="", day="2026-12-20"):
    return wc_log.start_record(day + "T08:00:00Z", Session(session, 1), Seen("shop", branch), WIKI_SHA)


def call(session, branch="", *pages, tool="read_page", outcome="ok", error="", day="2026-12-29"):
    return wc_log.call_record(day + "T09:00:00Z", Session(session, 1), Seen("shop", branch), (tool, {}),
                              Outcome(outcome, WIKI_SHA, pages, error=error))


def said(*records, unread=0, source=False, since="", by_branch=False):
    return wc_summary.summary([Log("team-wiki", source, records, unread)], since, by_branch)


BILLING, MONEY = "wiki/components/billing.md", "wiki/decisions/use-money-type.md"
STORY = (
    start("s1", "main"), wc_log.outside_start("2026-12-21T08:00:00Z"),
    call("s1", "feat/invoices", BILLING, MONEY, tool="context_for_files"),
    call("s1", "feat/invoices", BILLING),
    call("s2", "feat/invoices", tool="search_wiki", outcome="empty"),
    call("s2", tool="read_page", outcome="error", error="ref main is not a commit in this clone"),
    wc_log.outside_call("2026-12-29T09:00:00Z", "wiki_info"),
    start("s3", "main"), wc_log.end_record("2026-12-30T08:00:00Z", Session("s3", 1)),
)
TOTALS = """\
wiki: team-wiki
  sessions: 3; outside the repository: 1
  calls: 4 (ok 2, empty 1, error 1); refused outside the repository: 1
  tools: read_page 2, context_for_files 1, search_wiki 1
  pages: 3 served, 2 different
  first: 2026-12-20; last: 2026-12-30
  errors: ref main is not a commit in this clone (1)
"""
BRANCHES = """\
  branch feat/invoices: sessions 2; calls 3 (ok 2, empty 1, error 0); pages wiki/components/billing.md (2), wiki/decisions/use-money-type.md (1)
  branch (none): sessions 1; calls 1 (ok 0, empty 0, error 1); pages none
  branch main: sessions 1; calls 0 (ok 0, empty 0, error 0); pages none
"""


@pytest.mark.checks("wc-log/summary")
def test_summary():
    """s1 started on main but called from its branch, so main has only s3."""
    assert said(*STORY) == TOTALS
    assert said(*STORY, by_branch=True) == TOTALS + BRANCHES


@pytest.mark.checks("wc-log/summary-sections")
def test_summary_sections():
    """A page and its sections are one page; a # in a file's name stays."""
    text = said(call("s1", "a", BILLING, f"{BILLING}#pitfalls", "wiki/c#.md", "wiki/c#.md#x"), by_branch=True)
    assert "  pages: 4 served, 2 different\n" in text
    assert text.endswith(f"; pages wiki/c#.md (2), {BILLING} (2)\n")


@pytest.mark.checks("wc-log/summary-since")
def test_summary_since():
    assert said(*STORY, since="2026-12-30") == """\
wiki: team-wiki
  sessions: 0; outside the repository: 0
  calls: 0 (ok 0, empty 0, error 0); refused outside the repository: 0
  tools: none
  pages: 0 served, 0 different
  first: 2026-12-30; last: 2026-12-30
"""
    assert said(*STORY, since="2026-12-31") == "no calls logged since 2026-12-31\n"


@pytest.mark.checks("wc-log/summary-since-mid-session")
def test_summary_since_mid_session():
    """A session that started before the date counts by its calls after it."""
    text = said(start("s1", "main", day="2026-12-20"), call("s1", "feat/a", day="2026-12-29"),
                since="2026-12-21", by_branch=True)
    assert "  sessions: 1; outside the repository: 0\n  calls: 1 (ok 1, empty 0, error 0);" in text
    assert "  first: 2026-12-29; last: 2026-12-29\n" in text
    assert text.endswith("  branch feat/a: sessions 1; calls 1 (ok 1, empty 0, error 0); pages none\n")
    assert "branch main" not in text


@pytest.mark.checks("wc-log/summary-branches-tied")
def test_summary_branches_tied():
    """Branches with equally many calls come in name order."""
    text = said(call("s", "b"), call("s", "c"), call("s", "a"), call("s", "c"), by_branch=True)
    assert re.findall(r"branch (\w+):", text) == ["c", "a", "b"]


@pytest.mark.checks("wc-log/summary-several")
def test_summary_several_logs():
    """A log with nothing to show is left out; lines not read are something."""
    logs = [Log("a", False, (), 0), Log("b", False, (), 2), Log("team-wiki", True, STORY, 1)]
    assert wc_summary.summary(logs, "", False) == (
        "wiki: b\n  lines not read: 2\n"
        + TOTALS.replace("team-wiki", "team-wiki, calls from other wikis") + "  lines not read: 1\n")
    assert wc_summary.summary(logs[:1], "", False) == wc_summary.summary([], "", False) == "no calls logged\n"


@pytest.mark.checks("wc-log/summary-limits")
def test_summary_limits():
    """5 errors, the most frequent first; 10 pages of a branch and the rest's number."""
    failed = [call("s", outcome="error", error="e%d" % n) for n in range(6)] + [call("s", outcome="error", error="e5")]
    text = said(*failed, call("s", "", *("wiki/%02d.md" % n for n in range(12)), "wiki/11.md"), by_branch=True)
    assert "  errors: e5 (2); e0 (1); e1 (1); e2 (1); e3 (1)\n" in text
    shown = ["wiki/11.md (2)", *("wiki/%02d.md (1)" % n for n in range(9))]
    assert text.endswith("; pages %s, … 2 more\n" % ", ".join(shown))


@pytest.mark.checks("wc-log/summary-odd-fields")
def test_summary_odd_fields():
    """A field of the wrong type is missing; a value can't add a line or
    break the output's encoding."""
    odd = {"event": "call", "time": TIME, "session": 1, "tool": ["x"], "branch": None, "pages": [1, "a\nb\ud800"],
           "outcome": {}, "error": 5, "outside": "no"}
    assert said(odd, {**odd, "pages": "wiki/a.md"}, by_branch=True) == """\
wiki: team-wiki
  sessions: 0; outside the repository: 0
  calls: 2 (ok 0, empty 0, error 0); refused outside the repository: 0
  tools: none
  pages: 1 served, 1 different
  first: 2026-12-29; last: 2026-12-29
  branch (none): sessions 0; calls 2 (ok 0, empty 0, error 0); pages a\\x0ab? (1)
"""
