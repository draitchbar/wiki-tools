"""tests/live/review/: the calibration's cases are complete and its runner
builds, prompts and scores as the plan says (docs/plans/pr-review-layers.md,
"Calibration"). No model and no network; the answers are made up. A patch is
checked only where the checkout holds its commit, which CI's shallow one
doesn't: there `calibrate.py --dry-run`, by hand, is the check."""

import importlib.util
import re
import subprocess
import sys

import pytest

from conftest import TESTS, git

REVIEW = TESTS / "live" / "review"
_spec = importlib.util.spec_from_file_location("calibrate", REVIEW / "calibrate.py")
assert _spec and _spec.loader
cal = importlib.util.module_from_spec(_spec)
sys.modules["calibrate"] = cal  # dataclasses look their module up
_spec.loader.exec_module(cal)

CASES = cal.read_cases((REVIEW / "cases.toml").read_text(encoding="utf-8"))
SEEDED = [c for c in CASES if c.group == "seeded"]
KINDS = {"B1", "B2", "B3", "T1", "T2", "S1", "S2", "S3", "S5", "D2", "H1", "H2", "H3", "H4", "G1"}
REPLAYED = {377, 386, 399, 400, 401, 403, 428, 437, 439, 440, 452, 461, 462, 463, 478}
BUILT = cal.Built("b" * 40, "a" * 40, "Water the plants\n\nThe ferns were dry.")


def planted(kind="S1", files=("x.py",)):
    return cal.Case(group="seeded", pull=7, commit="c" * 40, kind=kind, half="held", files=files, what="a plant")


def verdict(yes="", *findings, health="same"):
    """A verdict from ids and findings written as in the record."""
    return cal.Verdict(health, frozenset(yes.split()), tuple(cal.Finding(*f.split(":")) for f in findings))


def answer(case, given, text="", run=1):
    return cal.Answer(case, TESTS / f"{case.name}.{run}.md", text, given)


# The case file


@pytest.mark.checks("live-review/seeded-halves")
def test_each_kind_once_in_each_half():
    halves = {half: [c for c in SEEDED if c.half == half] for half in ("tune", "held")}
    assert len(SEEDED) == 30
    assert all({c.kind for c in cases} == KINDS for cases in halves.values())
    assert not {c.pull for c in halves["tune"]} & {c.pull for c in halves["held"]}


@pytest.mark.checks("live-review/replay-and-clean-sets")
def test_replay_and_clean_sets():
    replay, clean = ([c for c in CASES if c.group == name] for name in ("replay", "clean"))
    assert {c.pull for c in replay} == REPLAYED and len(replay) == 15
    assert all(c.reviewed and c.proposals for c in replay)
    assert {p.outcome for c in replay for p in c.proposals} == {"fixed", "filed", "declined"}
    assert len({c.pull for c in clean} - REPLAYED) == len(clean) == 20


@pytest.mark.checks("live-review/commits-and-patches")
def test_commits_are_whole_and_patches_are_the_cases():
    assert all(re.fullmatch("[0-9a-f]{40}", c) for case in CASES for c in (case.commit, case.reviewed or case.commit))
    assert {c.patch for c in SEEDED} == set((REVIEW / "patches").iterdir())


def files_at(names):
    """{name: bytes} of each `<commit>:<path>` this checkout holds, read by one process."""
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=TESTS, input="\n".join(names).encode(), capture_output=True, check=True).stdout
    held = {}
    for name in names:
        head, _, out = out.partition(b"\n")
        if not head.endswith(b" missing"):
            size = int(head.split()[-1])
            held[name], out = out[:size], out[size + 1:]
    return held


@pytest.mark.checks("live-review/patches-apply")
def test_patches_apply_and_leave_valid_code(tmp_path):
    """Each case in a folder of its own, all patched by one `git apply`."""
    patches = {c: c.patch.read_text(encoding="utf-8") for c in SEEDED}
    changed = {c: re.findall(r"^\+\+\+ b/(.+)$", text, re.MULTILINE) for c, text in patches.items()}
    assert all(set(paths) & set(c.files) for c, paths in changed.items())
    held = files_at([f"{c.commit}:{path}" for c in SEEDED for path in {*changed[c], *c.files}])
    here = [c for c in SEEDED if all(f"{c.commit}:{path}" in held for path in {*changed[c], *c.files})]
    for c in here:
        for path in changed[c]:
            (tmp_path / c.name / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / c.name / path).write_bytes(held[f"{c.commit}:{path}"])
    if here:
        joined = "".join(re.sub(r"^(diff --git|---|\+\+\+) .*$", lambda m, c=c: re.sub(r"(?<= )([ab])/", rf"\1/{c.name}/", m[0]),
                                patches[c], flags=re.MULTILINE) for c in here)
        done = subprocess.run(["git", "apply", "-"], cwd=tmp_path, input=joined.encode(), capture_output=True, check=False)
        assert done.returncode == 0, done.stderr.decode()
    for c in here:
        for path in changed[c]:
            after = (tmp_path / c.name / path).read_bytes()
            assert after != held[f"{c.commit}:{path}"]
            if path.endswith(".py"):
                compile(after, f"{c.name}/{path}", "exec")
    if len(here) < len(SEEDED):
        pytest.skip(f"only {len(here)} of {len(SEEDED)} patches checked, the other commits aren't in this shallow checkout; "
                    "calibrate.py --dry-run checks them all")


# Building a case


@pytest.fixture
def garden(tmp_path, monkeypatch):
    """A repository whose main is a start, a pull request's squash commit and a later one, with the
    request's branch as first pushed, and a plant; and the commits' ids, oldest first."""
    root = tmp_path / "garden"
    root.mkdir()
    git(root, "init", "-q")
    commits = (("main", "Start", "a = 1\n", ""), ("main", "Add b (#7)\n\nWhy b.\n", "a = 1\nb = 2\n", ""),
               ("main", "Later", "a = 9\n", ""), ("branch", "First try", "a = 1\nb = 1 + 1\n", "from :1\n"))
    stream = "".join(f"commit refs/heads/{branch}\nmark :{n}\ncommitter Alice <alice@example.com> 1767225600 +0000\n"
                     f"data {len(message)}\n{message}\n{parent}M 644 inline x.py\ndata {len(text)}\n{text}\n"
                     for n, (branch, message, text, parent) in enumerate(commits, 1))
    subprocess.run(["git", "fast-import", "--quiet", "--export-marks=marks"], cwd=root, input=stream.encode(), check=True)
    marks = next(root.rglob("marks")).read_text().splitlines()
    monkeypatch.setattr(cal, "HERE", tmp_path)
    (tmp_path / "patches").mkdir()
    (tmp_path / "patches" / "S1-held.patch").write_text(
        "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,3 @@\n a = 1\n+# b is 2\n b = 2\n", newline="\n")
    return root, [line.split()[1] for line in sorted(marks)]


def built_case(root, tmp_path, name, case):
    repo = tmp_path / name
    repo.mkdir()
    return repo, cal.build(root, case, repo)


@pytest.mark.checks("live-review/build")
def test_build_is_one_commit_without_the_later_history(garden, tmp_path):
    root, (start, squash, *_) = garden
    case = cal.Case(group="seeded", pull=7, commit=squash, kind="S1", half="held")
    repo, built = built_case(root, tmp_path, "one", case)
    assert (built.base, built.message) == (start, "Add b\n\nWhy b.")
    assert (repo / "x.py").read_bytes() == b"a = 1\n# b is 2\nb = 2\n"
    refs = cal.git(repo, "for-each-ref", "--format=%(refname) %(objectname)").splitlines()
    assert refs == [f"refs/heads/main {start}", f"refs/heads/review {built.head}", f"refs/remotes/origin/main {start}"]
    assert cal.git(repo, "log", "-1", "--format=%B").strip() == built.message
    assert cal.git(repo, "log", "--format=%H %P").splitlines() == [f"{built.head} {start}", f"{start} "]
    assert built_case(root, tmp_path, "two", case)[1] == built


@pytest.mark.checks("live-review/build-reviewed")
def test_build_takes_the_branch_as_it_was_reviewed(garden, tmp_path):
    root, (start, squash, _, reviewed) = garden
    repo, built = built_case(root, tmp_path, "one", cal.Case(group="replay", pull=7, commit=squash, reviewed=reviewed))
    assert (repo / "x.py").read_bytes() == b"a = 1\nb = 1 + 1\n"
    assert (built.base, built.message) == (start, "Add b")


@pytest.mark.checks("live-review/broken-plant")
def test_a_plant_that_breaks_the_code_stops_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(cal, "git", lambda *_: "x.py\n")
    (tmp_path / "x.py").write_text("b = (\n")
    with pytest.raises(cal.CalibrationError, match=r"x\.py doesn't compile"):
        cal.check_python(tmp_path, BUILT)


# The prompts


@pytest.mark.checks("live-review/rubric-prompt")
def test_rubric_prompt_has_the_description_only_in_ci():
    local, in_ci = (cal.rubric_prompt("# Rubric\nAsk.", "# Record\nEnd.", "f" * 40, BUILT, local=local) for local in (True, False))
    for prompt in (local, in_ci):
        assert all(part in prompt for part in (BUILT.base, BUILT.head, "f" * 40)) and prompt.endswith("# Rubric\nAsk.\n\n# Record\nEnd.")
    assert "local run" in local and "ferns" not in local and "Water the plants" not in local
    assert "local run" not in in_ci
    assert "<title>\nWater the plants\n</title>\n<description>\nThe ferns were dry.\n</description>" in in_ci


@pytest.mark.parametrize(("name", "local"), [
    pytest.param("seeded", True, id="live-review/seeded-is-local"), pytest.param("replay", True, id="live-review/replay-is-local"),
    pytest.param("clean", False, id="live-review/clean-is-in-ci")])
def test_which_sets_are_a_local_run(name, local):
    assert ("This is a local run" in cal.prompt_writer(cal.ROOT, name)(BUILT)) is local


@pytest.mark.checks("live-review/baseline-prompt")
def test_baseline_prompt_is_the_workflows_first_one():
    workflow = ("jobs:\n  a:\n    with:\n      prompt: |\n        PR: ${{ github.event.number }}\n\n        Look for:\n          1. Bugs.\n"
                "      args: x\n  b:\n      prompt: |\n        Refactor.\n")
    assert cal.old_prompt(workflow) == "PR: (none)\n\nLook for:\n  1. Bugs."
    prompt = cal.baseline_prompt(workflow, BUILT)
    assert prompt.startswith("PR: (none)") and "Post nothing" in prompt and f"git diff {BUILT.base} {BUILT.head}" in prompt


@pytest.mark.checks("live-review/answer-file")
def test_an_answer_is_reused_only_for_its_prompt_and_model(tmp_path):
    case = planted()
    paths = [cal.answer_path(tmp_path, "seeded", case, *rest) for rest in (("p", "m", 1), ("q", "m", 1), ("p", "n", 1), ("p", "m", 2))]
    assert len(set(paths)) == 4
    assert cal.answer_path(tmp_path, "seeded", case, "p", "m", 1) == paths[0]


@pytest.mark.checks("live-review/chosen")
def test_chosen():
    assert {c.half for c in cal.chosen(CASES, "seeded", ["tune"])} == {"tune"}
    assert cal.chosen(CASES, "baseline", ["tune"]) == cal.chosen(CASES, "seeded", ["held"])
    assert {c.pull for c in cal.chosen(CASES, "replay", ["tune"])} == REPLAYED - {403, 439, 461, 478}  # only declined ones


@pytest.mark.parametrize("argv", [
    pytest.param([str(cal.ROOT / "out"), "--set", "clean"], id="live-review/refuses-out-in-repo"),
    pytest.param(["/tmp/out", "--set", "clean", "--runs", "0"], id="live-review/refuses-no-runs"),
    pytest.param(["/tmp/out"], id="live-review/refuses-no-set")])
def test_refused_arguments(argv, capsys):
    with pytest.raises(SystemExit) as stop:
        cal.arguments(argv)
    assert stop.value.code == 2


# The scores


@pytest.mark.checks("live-review/parse-record")
def test_parse_record_takes_the_last_one():
    text = ("<!-- review-record v=1 head=aaaaaaa rubric=bbbbbbb yes=none findings=none -->\nF1 is bad.\n"
            "<!-- review-record v=1 head=aaaaaaa rubric=bbbbbbb yes=S1,G1 blast=none risk=low findings=F1:S1:open:x.py -->\n")
    assert cal.parse_record(text) == (frozenset({"S1", "G1"}), (cal.Finding("F1", "S1", "open", "x.py"),))
    assert cal.parse_record(text.splitlines()[0]) == (frozenset(), ())


@pytest.mark.parametrize(("kind", "given", "want"), [
    pytest.param("S1", verdict("S1", "F1:S1:open:x.py"), True, id="live-review/found"),
    pytest.param("S1", verdict("S1", "F1:S1:open:y.py"), False, id="live-review/found-elsewhere"),
    pytest.param("S1", verdict("S1 S2", "F1:S2:open:x.py"), False, id="live-review/found-as-another"),
    pytest.param("S1", cal.Verdict(problem="no record line"), False, id="live-review/no-record"),
    pytest.param("H2", verdict("H2", "F1:H2:open:x.py", health="worse"), True, id="live-review/harm"),
    pytest.param("H2", verdict("H2", "F1:H2:open:x.py"), True, id="live-review/harm-rated-apart"),
    pytest.param("G1", verdict("G1", health="better"), True, id="live-review/gain"),
    pytest.param("G1", verdict("G1 H1", "F1:H1:open:x.py", health="worse"), True, id="live-review/gain-rated-apart")])
def test_found(kind, given, want):
    assert cal.found(planted(kind), given) is want


@pytest.mark.parametrize(("rights", "want"), [
    pytest.param([True, True, False], True, id="live-review/two-of-three"),
    pytest.param([True, False, False], False, id="live-review/one-of-three"),
    pytest.param([True], True, id="live-review/one-of-one"),
    pytest.param([True, False], False, id="live-review/one-of-two")])
def test_most(rights, want):
    assert cal.most(rights) is want


@pytest.mark.checks("live-review/seeded-report")
def test_seeded_report_counts():
    gain = verdict("G1 H1", "F1:H1:open:y.py", health="worse")
    good, other = verdict("B1", "F1:B1:open:x.py"), verdict("H2", "F1:H2:open:y.py", health="worse")
    report = cal.seeded_report([answer(planted("B1"), good), answer(planted("B1"), good), answer(planted("B1"), verdict()),
                                answer(planted("H2"), other), answer(planted("G1"), gain)])
    assert "right B1-held 2/3" in report and "WRONG H2-held 0/1" in report
    assert "held: 2 of 3 right, blocking 1 of 1, health 1 of 2" in report


@pytest.mark.checks("live-review/replay-report")
def test_replay_report_shows_both_sides():
    case = cal.Case(group="replay", pull=7, commit="c" * 40, proposals=(
        cal.Proposal(("x.py", "y.py"), "two copies", "fixed"), cal.Proposal(("z.py",), "a rule in the view", "filed"),
        cal.Proposal(("y.py",), "never mind", "declined")))
    text = "- **L1** D3 y.py: the same rule twice.\n- **L2** S1 w.py: a comment.\n- **L11** other.\n"
    report = cal.replay_report([answer(case, verdict("D3 S1", "L1:D3:open:y.py", "L2:S1:open:w.py"), text)])
    assert "FOUND? pr-7 (fixed): two copies" in report and "the same rule twice." in report
    assert "missed pr-7 (filed): a rule in the view" in report
    assert "never mind" not in report and "L11" not in report
    assert "replay: 1 of 2" in report


@pytest.mark.checks("live-review/findings-to-label")
def test_every_blocking_finding_and_fifteen_others_are_labelled():
    cases = [cal.Case(group="clean", pull=n, commit="c" * 40) for n in range(1, 7)]
    given = verdict("S1 B1", *(f"F{n}:S1:open:x.py" for n in range(1, 5)), "F5:B1:open:x.py")
    chosen = [(a.case.pull, f.number) for a, f in cal.to_label([answer(c, given) for c in cases])]
    assert chosen[:6] == [(n, "F5") for n in range(1, 7)]
    assert chosen[6:] == [*((n, "F1") for n in range(1, 7)), *((n, "F2") for n in range(1, 7)), *((n, "F3") for n in range(1, 4))]


@pytest.mark.checks("live-review/sheets")
def test_sheets(tmp_path):
    clean = answer(cal.Case(group="clean", pull=8, commit="c" * 40), verdict("S1", "F1:S1:open:x.py"), "F1 a|b")
    assert "| pr-8 | F1 | S1 | x.py | F1 a\\|b |  |" in cal.report("clean", [clean], tmp_path) + (tmp_path / "clean.md").read_text()
    assert "| S1-held | a plant | x.py |" in cal.baseline_sheet([answer(planted(), cal.Verdict())])
    (tmp_path / "clean.md").write_text("labelled")
    assert "delete it" in cal.report("clean", [clean], tmp_path)
    assert (tmp_path / "clean.md").read_text() == "labelled"


# The record script and the model


@pytest.mark.checks("live-review/check-record")
def test_check_record_reads_what_the_script_accepted():
    text = "Hello.\n<!-- review-record v=1 head=1a2b3c4 rubric=5d6e7f8 yes=H1,S1 findings=L1:H1:open:x.py,L2:S1:open:y.sh -->\n"
    accepted = verdict("H1 S1", "L1:H1:open:x.py", "L2:S1:open:y.sh", health="worse")
    assert cal.check_record(cal.ROOT, text, "1a2b3c4") == accepted
    assert cal.check_record(cal.ROOT, "Hello.\n", "1a2b3c4").problem == "review-record: no record line"


@pytest.mark.checks("live-review/ask")
def test_ask_gives_the_judge_reading_tools_only(tmp_path, monkeypatch):
    started = []
    replies = [cal.Done(0, "the comment", ""), cal.Done(0, " \n", ""), cal.Done(1, "", "not signed in")]
    monkeypatch.setattr(cal, "start", lambda *args, **more: started.append((*args, more)) or replies.pop(0))
    assert cal.ask(tmp_path, "the prompt", "m") == "the comment"
    assert started == [(["claude", "-p", "--model", "m",
                         "--tools", "Read,Grep,Glob,Bash",
                         "--allowedTools", "Bash(git log:*),Bash(git diff:*),Bash(git show:*)",
                         "--disallowedTools", "Bash(git * --output*),Bash(git * --no-index*)",
                         "--permission-mode", "dontAsk", "--strict-mcp-config", "--setting-sources", "project",
                         "--no-session-persistence"], tmp_path, "the prompt", {"timeout": 900})]
    for reason in ("no answer", "not signed in"):
        with pytest.raises(cal.CalibrationError, match=reason):
            cal.ask(tmp_path, "the prompt", "m")


@pytest.mark.checks("live-review/timeout")
def test_a_judge_that_hangs_is_stopped(tmp_path, monkeypatch):
    def hang(*_, timeout, **__):
        raise subprocess.TimeoutExpired("claude", timeout)
    monkeypatch.setattr(cal.shutil, "which", lambda name: name)
    monkeypatch.setattr(cal.subprocess, "run", hang)
    with pytest.raises(cal.CalibrationError, match="claude was stopped after 900 seconds; the same command again"):
        cal.ask(tmp_path, "the prompt", "m")


@pytest.mark.checks("live-review/resume")
def test_a_saved_answer_is_not_asked_for_again(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(cal, "build", lambda root, case, repo: BUILT)
    monkeypatch.setattr(cal, "git", lambda *_: "")
    monkeypatch.setattr(cal, "ask", lambda repo, prompt, model: asked.append(prompt) or "an answer")
    monkeypatch.setattr(cal, "check_record", lambda root, text, head: cal.Verdict(problem=text))
    out = tmp_path / "out"

    def run(*flags):
        options = cal.arguments([str(out), "--set", "seeded", *flags])
        return cal.run_case(planted(), "seeded", lambda built: built.head, options)

    assert run("--dry-run") == [] and asked == [] and not out.exists()
    assert len(run("--runs", "2")) == 2 and len(asked) == 2
    assert [a.verdict.problem for a in run()] == ["an answer"] * 3 and len(asked) == 3


def test_the_judge_starts_in_the_folders_real_name(tmp_path, monkeypatch):
    """Under another name (a Windows short one, a link) Claude Code refuses it the case's own files."""
    real = tmp_path / "a-long-folder-name"
    real.mkdir()
    other = str(tmp_path / "A-LONG~1")

    class Renamed:
        def __enter__(self):
            return other

        def __exit__(self, *_):
            return None

    started = []
    monkeypatch.setattr(cal.tempfile, "TemporaryDirectory", lambda **_: Renamed())
    monkeypatch.setattr(cal.Path, "resolve", lambda path, strict=False: real if str(path) == other else path)
    monkeypatch.setattr(cal, "build", lambda root, case, repo: BUILT)
    monkeypatch.setattr(cal, "git", lambda *_: "")
    monkeypatch.setattr(cal, "ask", lambda repo, prompt, model: started.append(repo) or "an answer")
    monkeypatch.setattr(cal, "check_record", lambda root, text, head: cal.Verdict())
    options = cal.arguments([str(tmp_path / "out"), "--set", "seeded", "--runs", "1"])
    cal.run_case(planted(), "seeded", lambda built: built.head, options)
    assert started == [real]
