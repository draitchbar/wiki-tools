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


def result(sec, call_id, body="ok", side=None, error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": body, **({"is_error": True} if error else {})}
    e = {"type": "user", "timestamp": at(sec), "message": {"role": "user", "content": [block]}}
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
        result(62, "s1", "wiki guard: refused", side="a", error=True),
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
    assert cells["guard_refused"] == "1"
    assert cells["wrapper_refused"] == "0"
    assert cells["refused_share"] == "25.0%"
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


@pytest.mark.parametrize("cmd, op", [
    ("bash /p/sources/codebase/git.sh code grep abc -e x", "grep"),
    ("bash /p/sources/codebase/gh.sh code pr-of abc", "pr-of"),
    ("py -3 /p/scripts/wiki.py run codebase git.py code status", "status"),
    ("py -3 /p/scripts/wiki.py run codebase gh.py code issue 12", "issue"),
])
def test_wrapper_calls_of_both_scripts_are_counted(cmd, op):
    m = rt.WRAPPER_RE.search(cmd)
    assert m and m.group(1) == "code" and m.group(2) == op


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
        human(41, "<bash-input>ls</bash-input>"),
        human(42, "<bash-stdout>x</bash-stdout><bash-stderr></bash-stderr>"),
        human(600, "next question"),
        text(610, "m3"),
    ])
    assert rt.row(run)[1:3] == ["10.2", "0.3"]  # the wait runs from the last turn end (10 s) to 600 s


@pytest.mark.parametrize("shell", ["<bash-input>ls</bash-input>", "<bash-stdout>x</bash-stdout><bash-stderr></bash-stderr>",
                                   "<bash-stderr>x</bash-stderr>"])
def test_shell_input_and_output_are_not_user_messages(tmp_path, shell):
    # the run starts at the question (0 s), not at the `!` shell entry before its plan write
    (run,) = active_of(tmp_path, [human(0), human(50, shell), use(51, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
                                  text(60, "m2")])
    assert rt.row(run)[1] == "1.0"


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


def test_agent_resumed_by_a_meta_entry_after_a_handback(tmp_path):
    def side(e):
        return {**e, "isSidechain": True, "agentId": "b"}
    resume = side({**human(5000, f"resume {MARK}"), "isMeta": True, "origin": "x", "promptId": "p"})
    agent = [side(human(100, "go")),
             use(101, "b1", ("f", *bash(f"{G} fetch")), side="b"), result(701, "f", side="b"),
             use(702, "b2", ("h", "SubagentHandback", {"message": MARK}), side="b"), result(703, "h", side="b"),
             resume,
             use(5010, "b3", ("h2", "SubagentHandback", {"message": MARK}), side="b"), result(5012, "h2", side="b"),
             side({**human(9000, "again"), "isMeta": True}), text(9020, "b4", side="b")]
    dump(tmp_path / SID / "subagents" / "agent-b.jsonl", agent)
    (run,) = active_of(tmp_path, [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(9900, "m2")])
    # spans 100 to 703 s (the fetch counts), 5000 to 5012 s, 9000 to 9020 s; the gaps are idle
    assert rt.busy_seconds(agent) == 603 + 12 + 20
    assert rt.row(run)[3:5] == ["1", f"{(603 + 12 + 20) / 60:.1f}"]


def test_a_refused_handback_does_not_end_the_agent(tmp_path):
    agent = [human(0, "go"), use(1, "b1", ("h", "SubagentHandback", {}), side="b"),
             result(2, "h", "wiki guard: no", side="b"), use(400, "b2", ("x", *bash("ls")), side="b"),
             result(401, "x", side="b"), text(402, "b3", side="b")]
    assert rt.busy_seconds(agent) == 402


def test_a_plan_edit_in_an_older_run_folder_is_no_new_run(tmp_path):
    older = RUN_DIR.replace("2026-12-01", "2026-11-20")
    later = RUN_DIR.replace("2026-12-01", "2026-12-03")
    runs = active_of(tmp_path, [
        human(0), use(1, "m1", ("e", "Edit", {"file_path": f"{older}/plan.md", "old_string": "a", "new_string": "b"})),
        text(10, "m2"),
        human(20), use(21, "m3", ("w", *write(f"{later}/plan.md"))), text(30, "m4"),
    ])
    assert [(r.sid, rt.row(r)[1]) for r in runs] == [("abcdef12", "0.2")]  # 20 to 30 s, from the later folder


@pytest.mark.parametrize(("day", "runs"), [("2026-11-30", 1), ("2026-11-28", 0)])
def test_a_plan_folder_dated_the_day_before_still_starts_a_run(tmp_path, day, runs):
    # the write is at 09:00 UTC on 2026-12-01: the local day is 11-30 or 12-01 in every zone, so a
    # folder of 11-30 is within a day of it and one of 11-28 is not
    entries = [human(0), use(1, "m1", ("w", *write(RUN_DIR.replace("2026-12-01", day) + "/plan.md"))), text(10, "m2")]
    assert len(active_of(tmp_path, entries)) == runs


def test_claims_and_citations_forms_and_edits(tmp_path):
    first = "C1: a\nC2. b\n- C3) c\nC4 - d\nC5 \u2013 e\n**C6**: f\nC7\n- C8 bare\nC9x no\nC10a no\nsee C11 no\n"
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
    assert rt.row(run)[-2:] == ["8", "3"]


def answer_after(tmp_path, command):
    (run,) = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))),
        use(2, "m2", ("a", *write(f"{RUN_DIR}/answer.md", "C1: x\n"))),
        use(3, "m3", ("b", *bash(command))),
        text(10, "m4"),
    ])
    return rt.row(run)[-2:]


@pytest.mark.parametrize(("command", "want"), [
    (f"cp {RUN_DIR}/answer.md /x/backup.md", ["1", "0"]),
    (f"mv {RUN_DIR}/answer.md {RUN_DIR}/old.md && ls", ["1", "0"]),
    (f"cp /x/draft.md {RUN_DIR}/answer.md", ["-", "-"]),
    (f"cd {RUN_DIR} && mv -f draft.md answer.md", ["-", "-"]),
])
def test_cp_and_mv_write_answer_only_as_the_destination(tmp_path, command, want):
    assert answer_after(tmp_path, command) == want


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
    # waits are clipped to the same span: the first run's wait (60 to 120 s) lies after its end
    assert (first["active_min"], second["active_min"]) == ("1.0", "2.2")
    assert (first["claims"], second["claims"]) == ("-", "1")


def test_a_wait_after_a_runs_last_entry_is_not_taken_from_it(tmp_path):
    # run 1: prompt 0 s, plan 1 s, done 60 s; run 2 starts an hour later
    first, _ = active_of(tmp_path, [
        human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), result(2, "w"), text(60, "m2"),
        human(3600), use(3601, "m3", ("v", *write(RUN_DIR.replace("-slug", "-two") + "/plan.md"))), text(3660, "m4"),
    ])
    assert rt.row(first)[1:3] == ["1.0", "1.0"]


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


@pytest.mark.parametrize(("rest", "want"), [
    pytest.param(" -i ref 'foo'", ([], False), id="timing/grep-flag-before-rev"),
    pytest.param(" ref -C 2 'foo' 'app/*'", (["app/*"], False), id="timing/grep-flags-scoped"),
    pytest.param(" -C 2 -x 'app/test/*' ref 'foo' 'app/*' -l", (["app/*"], False), id="timing/grep-flags-anywhere"),
    pytest.param(" ref -i -C 1 'foo' .", (["."], False), id="timing/grep-dot-whole-tree"),
    pytest.param(" ref 'foo' -x 'app/test/*'", ([], False), id="timing/grep-x-is-no-pathspec"),
    pytest.param(" ref --bulk 'foo' '*.json'", (["*.json"], True), id="timing/grep-bulk-seen"),
    pytest.param(" --bulk -e foo -e bar ref", ([], True), id="timing/grep-bulk-before-rev-by-e"),
    pytest.param(" ref -e foo -- 'app/*' --", (["app/*"], False), id="timing/grep-bare-dashes-skipped"),
    pytest.param(" ref -e -- 'app/*'", (["app/*"], False), id="timing/grep-dashes-as-e-value"),
])
def test_grep_calls_as_git_py_reads_them(rest, want):
    assert rt.grep_call(rest) == want


def test_k3_greps_whole_tree_scoped_and_bulk_are_counted(tmp_path):
    """timing/k3-greps-counted: flags before the rev and `.` are whole-tree greps, flags with values
    leave a scoped grep scoped, `files` is no grep, and --bulk is counted when the grep ran."""
    g = "py -3 /p/scripts/wiki.py run codebase git.py code"
    hit = "@abc123456789 grep foo in .\nno matches"
    cells = calls_run(
        tmp_path,
        (bash(f"{g} grep -i abc 'foo'"), hit, False),
        (bash(f"{g} grep abc -C 2 'foo' 'app/*'"), hit, False),
        (bash(f"{g} grep abc -l 'foo' ."), hit, False),
        (bash(f"{g} grep abc 'foo' -x 'app/test/*'"), hit, False),
        (bash(f"{g} grep abc --bulk 'foo' '*.json'"), hit, False),
        (bash(f"{g} grep abc --bulk 'foo' -C 11"), ("Exit code 1\ncodebase: '11': -C takes a number of lines from 0 "
          "to 10 (at most 10 lines of context; for more, show the range)."), True),
        (bash(f"{g} files abc 'Foo'"), "@abc123456789 files Foo in .\nno matches", False),
    )
    assert (cells["wrapper"], cells["whole_greps"], cells["grep_s"]) == ("7", "3", "15")
    assert (cells["bulk_greps"], cells["wrapper_refused"]) == ("1", "1")


def calls_run(tmp_path, *calls):
    """A run with one agent making the given wrapper calls: (command, result body, is_error) each, 10 s apart."""
    agent = []
    for n, (command, body, error) in enumerate(calls):
        agent += [use(100 + 10 * n, f"b{n}", (f"c{n}", *command), side="b"),
                  result(105 + 10 * n, f"c{n}", body, side="b", error=error)]
    dump(tmp_path / SID / "subagents" / "agent-b.jsonl", [*agent, text(900, "end", side="b")])
    (run,) = active_of(tmp_path, [human(0), use(1, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(1000, "m2")])
    return dict(zip(rt.HEADER, rt.row(run), strict=True))


def test_guard_and_wrapper_refusals_are_counted_apart_and_summed(tmp_path):
    usage = "usage: git.sh <key> <status|show> [args]; see the comment at the top of git.sh"
    cells = calls_run(
        tmp_path,
        (bash(f"{G} show abc x.java L1-L5 extra"), f"Exit code 1\ncodebase: 'show' takes 2 to 3 arguments, got 4. {usage}", True),
        (bash(f"{G} grep abc foo -- x"), "Exit code 1\ncodebase: '--': 'grep' takes no flags but -e, and -e goes before the pathspecs.", True),
        (bash("bash /p/sources/codebase/gh.sh code pr x7"), "Exit code 1\ncodebase-gh: pr takes a number.", True),
        (bash(f"{G} show abc 'x|y'"), "wiki guard: the call of git.sh contains '|'.", True),
        # errors that refuse nothing about the call's form
        (bash(f"{G} show abc gone.java"), f"Exit code 1\ncodebase: 'gone.java' is not a file at abc123456789 {MARK}", True),
        (bash(f"{G} verify abc x.java L1-L2"), "Exit code 3\n@abc123456789 x.java#L1-L2: changed", True),
        (bash(f"{G} show abc notes.txt"), "@abc123456789 notes.txt\ncodebase: 'x' takes 2 to 3 arguments", False),
        (bash(f"{G} status"), "ok", False),
    )
    assert (cells["wrapper"], cells["guard_refused"], cells["wrapper_refused"]) == ("8", "1", "3")
    assert cells["refused_share"] == "50.0%"  # (1 + 3) of 8: the sum is the share the plan's target is about


@pytest.mark.parametrize(("message", "refusal"), [
    ("codebase: operation 'push' is not allowed; read-only ops are: status", True),
    ("codebase: 'grep' takes no -i; use igrep for a case-insensitive search.", True),
    ("codebase: '-A': 'grep' takes no flags but -e, and -e goes before the pathspecs.", True),
    ("codebase: 'show' takes 2 to 3 arguments, got 4. usage: git.sh <key> <status|show> [args]", True),
    ("codebase: -e needs a regex after it.", True),
    # K3's wordings (timing/k3-refusals-counted): one made-up result each
    ("codebase: -x needs a path after it.", True),
    ("codebase: -A needs a number of lines after it.", True),
    ("codebase: -n needs a number of commits after it.", True),
    (("codebase: '-q': grep takes -i -l -n -w -F, -A/-B/-C <n>, -x '<path>', --bulk and -e '<regex>' (a regex that "
      "starts with - starts with a bracket instead: '[-]x'); for anything else see the contract."), True),
    (("codebase: '-v': files takes -i and -e '<regex>' (a regex that starts with - starts with a bracket instead: "
      "'[-]x'); for anything else see the contract."), True),
    (("codebase: '@p.txt': files takes no pattern file; give each alternative in its own -e, and a regex that starts "
      "with @ too: -e '@p.txt'."), True),
    (("codebase: '11': -C takes a number of lines from 0 to 10 (at most 10 lines of context; for more, show the "
      "range)."), True),
    ("codebase: at most 10 -x exclusions.", True),
    ("codebase: at most 10 pathspecs.", True),
    ("codebase: at most 20 -e patterns.", True),
    ("codebase: -l takes no -C: it prints file names only; leave one of them out.", True),
    (("codebase: -e after 'x': 'grep' takes every -e before the pathspecs, and with a -e every other argument after "
      "<rev> is a pathspec."), True),
    ("codebase: 'grep' takes a regex after <rev>: '<regex>', or -e '<regex>' (several).", True),
    ("codebase: 'files' takes a <rev> first, got none. usage: git.py <key> <status|files> [args]", True),
    (("codebase: '[' is not a regex Python's re can compile (unterminated character set at position 0); files takes "
      "Python's regexes, not git's."), True),
    (("codebase: '--oneline': log takes -n <k> (the newest k commits, k from 1 to 50) and no other flag; for anything "
      "else see the contract."), True),
    (("codebase: '51': log -n takes a number of commits from 1 to 50 (at most 50 commits per call; narrow the path or "
      "the range for older ones)."), True),
    (("codebase: '-n': show takes no flags: the range goes after the path as Lx-Ly or as two numbers, or on it as "
      "'<path>#Lx-Ly'; for anything else see the contract."), True),
    ("codebase: '2 L3': 'show' takes the range as Lx-Ly or as two line numbers (show <rev> '<path>' 160 200).", True),
    ("codebase: 'show' takes 2 to 4 arguments, got 5. usage: git.py <key> <status|show> [args]", True),
    ("codebase: 'L5' is not a line range Lx-Ly.", True),
    ("codebase: '/etc/x' must be a path relative to the repository's top folder (no leading -, :, / or ~, no backslashes).", True),
    ("codebase: 'a b' is not a SHA or a plain ref name.", True),
    ("codebase: at most 600 lines per call.", True),
    ("codebase-gh: usage: gh.sh <key> <pr-of|pr> <arg>", True),
    ("codebase: 'src' is not a file at abc123456789 (a folder? use ls).", True),
    ("codebase: invalid instance key 'a b'", True),
    ("codebase: pattern file line 3 is longer than 500 characters.", True),
    ("codebase: 'x.txt': give @<path below runs/> or a path relative to the wiki.", True),
    ("codebase: 'x/y' does not exist at abc123456789.", False),
    ("codebase: 'abc' is not a commit in this clone (fetch first?).", False),
    ("codebase: fetch from 'origin' failed (using the user's git credentials; started 2026-12-01 09:00).", False),
    (("codebase: fetch from 'origin' failed (using gh account reader; started 2026-12-01 09:00): fatal: early EOF. "
      "See git's message above."), False),
    ("codebase: git cat-file failed: fatal: bad object", False),
    ("codebase: git grep failed: fatal: command line, '[': Unmatched [", False),
    # git's own words may hold a refusal wording: still no refusal by the wrapper
    (("codebase: fetch from 'origin' failed (using gh account reader; started 2026-12-01 09:00): fatal: transport "
      "'file' not allowed. See git's message above."), False),
    ("codebase: git grep failed: fatal: option -e takes a pattern, at most one", False),
    ("codebase: git cat-file failed: fatal: --batch takes no arguments", False),
    ("codebase: no instance 'code' (sources/code.md) in this wiki.", False),
    ("fatal: 'grep' takes no such thing", False),
])
def test_wrapper_refusal_wordings(message, refusal):
    assert rt.wrapper_refusal(f"Exit code 1\n{message}") is refusal
    assert rt.wrapper_refusal(message) is refusal


def test_a_refused_or_failed_grep_is_no_whole_tree_grep(tmp_path):
    cells = calls_run(
        tmp_path,
        (bash(f"{G} igrep abc 'foo|bar'"), "wiki guard: the call of git.sh contains '|'.", True),
        (bash(f"{G} grep abc foo -A 3"), "Exit code 1\ncodebase: '-A': 'grep' takes no flags but -e, and -e goes before the pathspecs.", True),
        (bash(f"{G} grep nosuchref foo"), "Exit code 1\ncodebase: 'nosuchref' is not a commit in this clone (fetch first?).", True),
        (bash(f"{G} grep abc foo"), "@abc123456789 grep foo in .\nno matches", False),
    )
    assert (cells["whole_greps"], cells["grep_s"]) == ("1", "5")
    assert (cells["guard_refused"], cells["wrapper_refused"]) == ("1", "1")


def test_a_timed_out_grep_searched_and_guard_text_in_output_is_no_refusal(tmp_path):
    cells = calls_run(
        tmp_path,
        (bash(f"{G} grep abc foo"), "Command timed out after 2m 0s", True),
        (bash(f"{G} grep abc 'wiki guard:'"), "@abc123456789 grep wiki guard: in .\ndocs/x.md:3: wiki guard: refused", False),
    )
    assert (cells["whole_greps"], cells["guard_refused"], cells["wrapper_refused"]) == ("2", "0", "0")


def test_calls_from_the_powershell_tool_are_read(tmp_path):
    call = "py -3 C:/p/scripts/wiki.py run codebase git.py code grep abc -e foo"
    cells = calls_run(tmp_path, (("PowerShell", {"command": call}), "@abc123456789 grep foo in .\nno matches", False),
                      (("PowerShell", {"command": call + " -q"}), "codebase: '-q': 'grep' takes no flags but -e.", True))
    assert (cells["wrapper"], cells["whole_greps"], cells["wrapper_refused"]) == ("2", "1", "1")
    plan = ("p", "PowerShell", {"command": f"Set-Content x; echo plan > {RUN_DIR}/plan.md"})
    assert len(active_of(tmp_path, [human(0), use(1, "m1", plan), text(10, "m2")], sid="55555555-0000")) == 1


def test_runs_without_agents_are_listed_and_left_out_of_the_summary(folder, capsys):
    # a stray plan write: 30 s, no agents; it would halve the median of the one real run (4.0 min)
    stray = RUN_DIR.replace("-slug", "-stray")
    dump(folder / "44444444-0000-0000-0000-000000000000.jsonl",
         [human(0), use(1, "m1", ("w", *write(f"{stray}/plan.md"))), text(30, "m2")])
    assert rt.main([str(folder)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [ln.split("\t")[0] for ln in lines[1:3]] == ["44444444", "abcdef12"]  # both rows are still printed
    assert lines[3] == "no agents, left out of the summary: 44444444"
    assert lines[4].startswith("runs 1; active median 4.0 min, summed 4.0 min;")


def test_an_agent_dated_by_its_first_message_not_an_earlier_attachment(tmp_path):
    # Claude Code 2.1.35x opens a subagent file with a meta attachment that can predate the run
    # itself; the agent starts with its first user or assistant entry.
    attachment = {"type": "attachment", "timestamp": at(-10), "isSidechain": True, "agentId": "b",
                  "attachment": {"type": "queued_command", "prompt": MARK}}
    agent = [attachment, {**human(10, "go"), "isSidechain": True, "agentId": "b"},
             use(11, "b1", ("g", *bash(f"{G} grep abc123 foo app")), side="b"), result(20, "g", side="b"),
             text(30, "b2", side="b")]
    dump(tmp_path / SID / "subagents" / "agent-b.jsonl", agent)
    (run,) = active_of(tmp_path, [human(0), use(5, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(60, "m2")])
    assert rt.row(run)[3] == "1"


def test_an_away_summary_after_the_run_is_not_run_time(tmp_path):
    # Claude Code 2.1.35x writes a system "away_summary" entry when the user comes back to an idle
    # terminal, minutes after the run; it is no part of the run.
    away = {"type": "system", "subtype": "away_summary", "timestamp": at(240), "content": MARK}
    (run,) = active_of(tmp_path, [human(0), use(5, "m1", ("w", *write(f"{RUN_DIR}/plan.md"))), text(60, "m2"), away])
    assert rt.row(run)[1:3] == ["1.0", "1.0"]
