"""tests/live/research_timing.py: the timing report over Claude Code transcripts
prints numbers and run IDs only (tests/live/README.md). Every case in-process;
the transcripts are made up, with a planted marker that must never be printed."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta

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
    return (datetime(2026, 12, 1, 9, 0, tzinfo=UTC) + timedelta(seconds=sec)).isoformat()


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
    runs, bad, unreadable = rt.analyse(folder / f"{SID}.jsonl")
    (run,) = runs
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
    assert cells["calls_per_turn"] == "0.8"  # 4 agent calls over 5 agent turns (distinct assistant messages)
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
    (run,) = rt.analyse(tmp_path / f"{SID}.jsonl")[0]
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
    (run,) = rt.analyse(tmp_path / f"{SID}.jsonl")[0]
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
    (run,) = rt.analyse(tmp_path / f"{MARK}.jsonl")[0]
    assert len(run.sid) == 8 and MARK[:8] not in run.sid


def test_plan_written_by_shell_marks_a_run(tmp_path):
    entries = [human(0), use(1, "m1", ("b1", *bash(f"cat > {RUN_DIR}/plan.md <<'X'\nplan\nX")))]
    dump(tmp_path / f"{SID}.jsonl", entries)
    assert len(rt.analyse(tmp_path / f"{SID}.jsonl")[0]) == 1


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


def cmd(sec, name="wiki:research"):
    return human(sec, f"<command-message>{name} is running</command-message>\n<command-name>/{name}</command-name>")


def active_of(tmp_path, entries, sid=SID):
    dump(tmp_path / f"{sid}.jsonl", entries)
    runs, _, _ = rt.analyse(tmp_path / f"{sid}.jsonl")
    return runs


def test_slash_commands_are_the_users_and_a_run_starts_at_its_first_input(tmp_path):
    # /clear 09:00, /research 10:00 (plan), done 10:01, second /research 12:01, done 12:02
    (run,) = active_of(tmp_path, [
        human(0, "<command-name>/clear</command-name>"),
        cmd(3600),
        use(3605, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
        text(3660, "m2"),
        cmd(3660 + 7200),
        text(3660 + 7260, "m3"),
    ])
    assert rt.row(run)[1:3] == ["122.0", "2.0"]


def test_notices_and_local_command_output_do_not_hide_the_next_wait(tmp_path):
    (run,) = active_of(tmp_path, [
        human(0),
        use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
        text(10, "m2"),
        human(20, "<local-command-caveat>x</local-command-caveat>"),
        human(30, "<task-notification>x</task-notification>"),
        human(40, "<local-command-stdout>x</local-command-stdout>"),
        human(600, "next question"),
        text(610, "m3"),
    ])
    assert rt.row(run)[1:3] == ["10.2", "0.3"]  # the wait runs from the last turn end (10 s) to 600 s


def test_compact_summary_is_not_a_user_message(tmp_path):
    summary = {**human(100, "This session is being continued..."), "isCompactSummary": True}
    (run,) = active_of(tmp_path, [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
                                  text(10, "m2"), summary, text(110, "m3")])
    assert rt.row(run)[2] == "1.8"


def test_agent_wall_is_busy_time_not_first_to_last(tmp_path):
    agent = [human(100, "go"), use(101, "b1", ("f", *bash(f"{G} fetch")), side="b"), result(701, "f", side="b"),
             text(702, "b2", side="b"),
             human(5000, "resume"), text(5030, "b3", side="b")]
    sub = tmp_path / SID / "subagents"
    dump(sub / "agent-b.jsonl", [{**e, "isSidechain": True} for e in agent])
    (run,) = active_of(tmp_path, [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(6000, "m2")])
    # first span 100 to 702 s (the 600 s fetch counts), second 5000 to 5030 s; the gap between is idle
    assert rt.row(run)[3:5] == ["1", f"{(602 + 30) / 60:.1f}"]


def test_claims_and_citations_forms_and_edits(tmp_path):
    first = "C1: a\nC2. b\n- C3) c\nC4 - d\nC5 \u2013 e\n**C6**: f\nC7\n"
    cites = "p/q.java#L10 @abcdef1234\nr.java#L1-L2 @worktree\ns.java#L3-L4 @abcdef1234\nt.java#L5-L6\n"
    edit = {"old_string": "C7\n", "new_string": "C7: g\n"}
    (run,) = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
        use(2, "m2", ("a", *write(f"{RUN_DIR}/answer.md", first + cites))),
        use(3, "m3", ("e", "Edit", {"file_path": f"{RUN_DIR}/answer.md", **edit})),
        use(4, "m4", ("x", "MultiEdit", {"file_path": f"{RUN_DIR}/answer.md", "edits": [
            {"old_string": "s.java#L3-L4", "new_string": "u.java#L3"}]})),
        text(10, "m5"),
    ])
    assert rt.row(run)[-2:] == ["7", "3"]


def test_answer_written_by_shell_is_unknown_not_zero(tmp_path):
    (run,) = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
        use(2, "m2", ("a", *write(f"{RUN_DIR}/answer.md", "C1: x\n"))),
        use(3, "m3", ("b", *bash(f"cat > {RUN_DIR}/answer.md <<'X'\nC1: y\nX"))),
        text(10, "m4"),
    ])
    assert rt.row(run)[-2:] == ["-", "-"]


def test_odd_transcripts_are_skipped_not_fatal(tmp_path, capsys):
    # message as a string, a time without a zone, a plan write whose input is not an object
    dump(tmp_path / f"{SID}.jsonl", [
        {"type": "user", "timestamp": at(0), "message": "just text"},
        {"type": "assistant", "timestamp": at(5).removesuffix("+00:00"), "message": {"content": [
            {"type": "tool_use", "id": "w", "name": "Write", "input": {"file_path": f"{RUN_DIR}/plan.md"}}]}},
        {"type": "assistant", "timestamp": at(60), "message": {"content": [{"type": "tool_use", "id": "z", "input": 7}]}},
    ])
    runs, _, _ = rt.analyse(tmp_path / f"{SID}.jsonl")
    assert len(runs) == 1 and rt.row(runs[0])[1] == "1.0"
    dump(tmp_path / "99999999-0000.jsonl", [
        {"type": "user", "timestamp": at(0), "message": {"content": [7, None, "x"]}},
        {"type": "assistant", "timestamp": at(5), "message": [1, 2]},
        {"type": "assistant", "timestamp": at(6), "message": {"content": [
            {"type": "tool_use", "id": "w", "name": "Write", "input": {"file_path": 5}}]}},
        {"type": "user", "timestamp": ["x"], "message": {}},
    ])
    assert rt.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Traceback" not in out and str(tmp_path) not in out


def test_an_analysis_error_counts_the_transcript_as_skipped(tmp_path, capsys, monkeypatch):
    dump(tmp_path / f"{SID}.jsonl", [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md")))])

    def boom(*_):
        raise RuntimeError(str(tmp_path))

    monkeypatch.setattr(rt, "main_waits", boom)
    assert rt.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "runs 0;" in out and "transcripts skipped 1" in out and str(tmp_path) not in out


def test_a_session_with_two_run_folders_is_two_runs(tmp_path):
    other = RUN_DIR.replace("-slug", "-other")
    runs = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(60, "m2"),
        human(120), use(121, "m3", ("v", *write(f"{other}/plan.md"))),
        use(122, "m4", ("a", *write(f"{other}/answer.md", "C1: z\n"))), text(240, "m5"),
        human(300), use(301, "m6", ("u", *write(f"{RUN_DIR}/plan.md"))), text(310, "m7"),
    ])
    assert [r.sid for r in runs] == ["abcdef12", "abcdef12-2"]
    first, second = (dict(zip(rt.HEADER, rt.row(r), strict=True)) for r in runs)
    assert (first["total_min"], second["total_min"]) == ("1.0", "3.2")  # each ends at its last main entry
    assert (first["claims"], second["claims"]) == ("-", "1")


def test_one_agent_has_one_key_in_both_shapes(tmp_path):
    inline = [use(60, "a1", ("g", *bash(f'{G} show abc "x"')), side="b"), result(61, "g", side="b"), text(70, "a2", side="b")]
    dump(tmp_path / SID / "subagents" / "agent-b.jsonl", [{**e, "isSidechain": True} for e in [text(80, "a3", side="b")]])
    (run,) = active_of(tmp_path, [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(100, "m2"), *inline])
    assert rt.row(run)[3] == "1"


def test_agents_without_an_id_get_separate_keys(tmp_path):
    def anon(e):
        return {**e, "isSidechain": True}
    (run,) = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(1000, "m2"),
        anon(human(10, "task one")), anon(text(20, "a1")),
        anon(human(500, "task two")), anon(text(530, "a2")),
    ])
    assert rt.row(run)[3:5] == ["2", "0.7"]  # 10 s + 30 s


def test_grep_value_flags_are_not_pathspecs():
    assert rt.grep_pathspecs(" abc -A 3 foo") == []
    assert rt.grep_pathspecs(" abc -x 'test/*' foo 'app/*'") == ["app/*"]
    assert rt.grep_pathspecs(" abc foo -l -n") == []
