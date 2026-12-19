"""tests/live/research_timing.py: the timing report over Claude Code transcripts
prints numbers and run IDs only (tests/live/README.md). Every case in-process;
the transcripts are made up, with a planted marker that must never be printed."""

import importlib.util
import json

import pytest

from conftest import TESTS

_spec = importlib.util.spec_from_file_location("research_timing", TESTS / "live" / "research_timing.py")
assert _spec and _spec.loader
rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rt)

SID = "abcdef12-3456-7890-abcd-ef1234567890"
MARK = "PLANTEDMARK"
RUN_DIR = f"/home/{MARK}/wiki/runs/2026-12-01-{MARK.lower()}-slug"
G = "bash /p/sources/codebase/git.sh code"
ANSWER = f"C1: a claim {MARK}\nC2: another\n- x/y.java#L1-L5 @abc1234567ab\n- z.java#L3-L4 @abc1234567ab\n"


def at(sec):
    return f"2026-12-01T10:{sec // 60:02d}:{sec % 60:02d}.000Z"


def human(sec, text=f"question {MARK}"):
    return {"type": "user", "timestamp": at(sec), "message": {"role": "user", "content": text}}


def use(sec, mid, *calls, side=None):
    content = [{"type": "tool_use", "id": i, "name": n, "input": inp} for i, n, inp in calls]
    e = {"type": "assistant", "timestamp": at(sec), "message": {"id": mid, "role": "assistant", "content": content}}
    return {**e, "isSidechain": True, "agentId": side} if side else e


def text(sec, mid, side=None):
    e = {"type": "assistant", "timestamp": at(sec), "message": {"id": mid, "role": "assistant",
                                                                 "content": [{"type": "text", "text": MARK}]}}
    return {**e, "isSidechain": True, "agentId": side} if side else e


def result(sec, call_id, body="ok", side=None):
    e = {"type": "user", "timestamp": at(sec), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": call_id, "content": body}]}}
    return {**e, "isSidechain": True, "agentId": side} if side else e


def bash(cmd):
    return "Bash", {"command": cmd}


def write(path, content=""):
    return "Write", {"file_path": path, "content": content}


def dump(path, entries, extra=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries) + extra, encoding="utf-8")


@pytest.fixture
def folder(tmp_path):
    """One run: main session 0 to 360 s (a 120 s user wait), an inline sidechain agent and a subagent file."""
    main = [
        human(0),
        use(5, "m1", ("w1", *write(f"{RUN_DIR}/plan.md", "plan"))),
        result(6, "w1"),
        text(180, "m2"),
        human(300),
        use(340, "m3", ("w2", *write(f"{RUN_DIR}/answer.md", ANSWER))),
        result(341, "w2"),
        text(360, "m4"),
        # an inline (isSidechain) agent, 60 s to 120 s
        use(60, "a1", ("g1", *bash(f'{G} grep abc123 "foo"')), ("s1", *bash(f'{G} show abc123 "a/b.java"')), side="a"),
        result(62, "s1", "wiki guard: refused", side="a"),
        result(90, "g1", side="a"),
        text(120, "a2", side="a"),
    ]
    dump(tmp_path / f"{SID}.jsonl", main, extra="{not json\n")
    sub = [
        use(60, "b1", ("g2", *bash("python3 /p/wiki.py run codebase git.py code grep abc123 -e foo -e bar .")), side="b"),
        result(80, "g2", side="b"),
        use(80, "b2", ("g3", *bash("python3 /p/wiki.py run codebase git.py code grep abc123 -e foo 'app/*'")), side="b"),
        result(81, "g3", side="b"),
        text(180, "b3", side="b"),
    ]
    dump(tmp_path / SID / "subagents" / "agent-b.jsonl", sub)
    return tmp_path


def test_metrics_of_a_constructed_run(folder):
    run, bad, unreadable = rt.analyse(folder / f"{SID}.jsonl")
    assert (bad, unreadable) == (1, 0)
    assert run.sid == "abcdef12"
    cells = dict(zip(rt.HEADER, rt.row(run), strict=True))
    assert cells["total_min"] == "6.0"
    assert cells["active_min"] == "4.0"  # 120 s of user wait taken out
    assert cells["agents"] == "2"
    assert cells["agent_min"] == "3.0"  # 60 s inline + 120 s file
    assert cells["wrapper"] == "4"
    assert cells["whole_greps"] == "2"  # no pathspec, and "."
    assert cells["grep_s"] == "50"  # 30 s + 20 s
    assert cells["grep_share"] == "28%"
    assert cells["refused"] == "1"
    assert cells["refused_share"] == "25%"
    assert cells["calls_per_turn"] == "0.8"  # 4 calls over 5 agent turns
    assert cells["claims"] == "2"
    assert cells["cites"] == "2"


def test_output_is_numbers_and_the_run_id_only(folder, capsys):
    assert rt.main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[1].split("\t")[0] == "abcdef12"
    assert "runs 1; active median 4.0 min, summed 4.0 min" in out
    for secret in (MARK, MARK.lower(), "2026-12-01-", "plan.md", "answer.md", "/home", "foo", "3456-7890"):
        assert secret not in out


def test_user_question_wait_is_taken_out(tmp_path):
    entries = [
        human(0),
        use(1, "m1", ("w1", *write(f"{RUN_DIR}/plan.md"))),
        use(10, "m2", ("q1", "AskUserQuestion", {"question": MARK})),
        result(70, "q1"),
        text(100, "m3"),
    ]
    dump(tmp_path / f"{SID}.jsonl", entries)
    run, _, _ = rt.analyse(tmp_path / f"{SID}.jsonl")
    assert rt.row(run)[2] == "0.7"  # 100 s minus the 60 s question


def test_background_notices_are_not_user_waits(tmp_path):
    entries = [
        human(0),
        use(1, "m1", ("w1", *write(f"{RUN_DIR}/plan.md"))),
        text(10, "m2"),
        human(100, "<task-notification>agent done</task-notification>"),
        text(110, "m3"),
    ]
    dump(tmp_path / f"{SID}.jsonl", entries)
    run, _, _ = rt.analyse(tmp_path / f"{SID}.jsonl")
    assert rt.row(run)[2] == "1.8"


def test_sessions_without_a_run_and_broken_files_are_skipped(folder, capsys):
    dump(folder / "11111111-0000-0000-0000-000000000000.jsonl", [human(0), text(5, "m1")])
    (folder / "22222222-0000-0000-0000-000000000000.jsonl").write_text("garbage\nmore garbage\n", encoding="utf-8")
    (folder / "33333333-0000-0000-0000-000000000000.jsonl").write_bytes(b"\xff\xfe\x00")
    assert rt.main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 3  # header, the one run, the summary
    assert "malformed lines skipped 3; transcripts skipped 2" in out


def test_a_session_file_given_directly(folder, capsys):
    assert rt.main([str(folder / f"{SID}.jsonl"), str(folder / SID / "subagents" / "agent-b.jsonl")]) == 0
    assert "runs 1;" in capsys.readouterr().out


def test_run_id_of_an_odd_file_name_is_not_the_name(tmp_path):
    entries = [human(0), use(1, "m1", ("w1", *write(f"{RUN_DIR}/plan.md")))]
    dump(tmp_path / f"{MARK}.jsonl", entries)
    run, _, _ = rt.analyse(tmp_path / f"{MARK}.jsonl")
    assert len(run.sid) == 8 and MARK[:8] not in run.sid


def test_plan_written_by_shell_marks_a_run(tmp_path):
    entries = [human(0), use(1, "m1", ("b1", *bash(f"cat > {RUN_DIR}/plan.md <<'X'\nplan\nX")))]
    dump(tmp_path / f"{SID}.jsonl", entries)
    assert rt.analyse(tmp_path / f"{SID}.jsonl")[0] is not None


@pytest.mark.parametrize(("rest", "want"), [
    (' abc "foo"', []),
    (' abc "foo" "app/*"', ["app/*"]),
    (' abc "foo" .', ["."]),
    (' abc -e foo -e bar', []),
    (' abc -e foo -e bar "a/*" "b/*"', ["a/*", "b/*"]),
    (' abc @runs/r/p1.txt "app/*"', ["app/*"]),
    (' abc "foo" -- "x"', ["x"]),
    (' abc "unterminated', None),
])
def test_grep_pathspecs(rest, want):
    assert rt.grep_pathspecs(rest) == want


def test_no_arguments_prints_usage(capsys):
    assert rt.main([]) == 0
    assert capsys.readouterr().out.startswith("usage:")
