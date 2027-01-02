"""scripts/review-record.sh: the record line of a review's comment
(docs/plans/pr-review-layers.md, "The record").

The cases run in one bash process, each in a subshell that sources the script
with the case's arguments and stdin; a few start the script as its callers do.
gh is a fake that prints a file a pull request, in the form of its @tsv."""

import os
import re
from pathlib import Path

import pytest

from conftest import TESTS, posix, write

RUBRIC = TESTS.parent / "docs" / "dev" / "review-rubric.md"
SCRIPT = posix(TESTS.parent / "scripts" / "review-record.sh")
HEAD = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"
BATCH = """
script=$1
for case in "$2"/*/; do
  mapfile -t args < "$case/args"
  (set -- "${args[@]}"; . "$script") < "$case/in" > "$case/out" 2> "$case/err"
  echo $? > "$case/rc"
done
"""
FAKE_GH = """#!/usr/bin/env bash
echo "$1 $2 $3" >> "$GH_COMMENTS/calls"
pr=${3#*issues/}
cat "$GH_COMMENTS/${pr%%/*}" 2>/dev/null && exit
echo 'gh: Not Found (HTTP 404)' >&2
exit 1
"""


def record(yes="none", findings="none", guide="", head=HEAD[:7]):
    return f"<!-- review-record v=1 head={head} rubric=5d6e7f8 yes={yes}{guide} findings={findings} -->"


def health_row(rating):
    return f"## Reviewer guide\n| **Risk** | 🟢 low | small |\n| **Code base health** | {rating} | why |\n"


GUIDE = " blast=one-source risk=low"
CLEAR = "verdict=clear health=same"
NO_ROW = "the newest guide has no row for the code base health"


def other_row(rating):
    return f"the guide's row for the code base health doesn't say {rating}, as the answers do"


def unheld(qid):
    return f"{qid} is answered yes without a finding that is open, filed or declined"


def bad(key):
    return f"malformed record: the value of {key}="


def misplaced(key):
    return f"malformed record: no {key}= in its place"


ACCEPTED = {
    "clear": (record(), CLEAR),
    "findings": (record("T2", "F1:T2:open:tests/test_x.py"), "verdict=findings health=same"),
    "blocked": (record("B1,T2", "F1:B1:open:a.sh,F2:T2:open:b.py"), "verdict=blocked health=same"),
    "blocking-declined": (record("B4", "F1:B4:declined:pr"), CLEAR),
    "better": (record("G1"), "verdict=clear health=better"),
    "worse-open": (record("H2", "F1:H2:open:a"), "verdict=findings health=worse"),
    "worse-declined": (record("H2", "F1:H2:declined:a"), "verdict=clear health=worse"),
    "worse-filed": (record("H2,G1", "F1:H2:filed:a"), "verdict=clear health=worse"),
    "harm-gone": (record("G1", "F1:H2:fixed:a,F2:H3:withdrawn:a"), "verdict=clear health=better"),
    "local-finding": (record("S2", "L1:S2:declined:scripts/y.sh,F1:S2:fixed:scripts/y.sh"), CLEAR),
    "last-record": (record("B1", "F1:B1:open:a") + "\ntext\n" + record(), CLEAR),
    "full-head": (record(head=HEAD), CLEAR),
    "crlf": ((health_row("⚪ same") + record(guide=GUIDE)).replace("\n", "\r\n") + "\r\n", CLEAR),
    "guide-agrees": (health_row("🟡 **worse**") + record("H1", "F1:H1:open:a", GUIDE),
                     "verdict=findings health=worse"),
    "newest-guide-agrees": (health_row("🟢 better") + health_row("⚪ same") + record(guide=GUIDE), CLEAR),
    "blocked-without-guide": ("⏸️ Guide withheld: blocking findings open\n" + record("B1", "F1:B1:open:a"),
                              "verdict=blocked health=same"),
}
REFUSED = {
    "empty": ("", ["no record line"]),
    "missing": ("A review.\n  " + record() + "\n", ["no record line"]),
    "last-record-malformed": (record() + "\n" + record("Z9"), [bad("yes")]),
    "version": (record().replace("v=1", "v=2"), [bad("v")]),
    "head": (record(head="1a2b3c"), [bad("head")]),
    "rubric": (record().replace("5d6e7f8", "5D6E7F8"), [bad("rubric")]),
    "yes-unknown": (record("B1,X1"), [bad("yes")]),
    "yes-repeated": (record("T1,T1"), [bad("yes")]),
    "yes-empty-item": (record("T1,"), [bad("yes")]),
    "blast-words": (record(guide=" blast=one source risk=low"), [bad("blast"), misplaced("risk")]),
    "blast-unknown": (record(guide=" blast=all risk=low"), [bad("blast")]),
    "risk": (record(guide=" blast=guard risk=none"), [bad("risk")]),
    "blast-alone": (record(guide=" blast=guard"), [misplaced("risk")]),
    "risk-alone": (record(guide=" risk=low"), [misplaced("findings")]),
    "finding-number": (record(findings="F0:T1:open:a"), [bad("findings")]),
    "finding-repeated": (record(findings="F1:T1:open:a,F1:T2:open:b"), [bad("findings")]),
    "finding-gain": (record(findings="F1:G1:open:a"), [bad("findings")]),
    "finding-state": (record(findings="F1:T1:done:a"), [bad("findings")]),
    "finding-no-place": (record(findings="F1:T1:open:"), [bad("findings")]),
    "place-colon": (record(findings="F1:T1:open:a:b"), [bad("findings")]),
    "place-command": (record(findings="F1:T1:open:$(id)"), [bad("findings")]),
    "place-glob": (record(findings="F1:T1:open:*"), [bad("findings")]),
    "place-accent": (record(findings="F1:T1:open:é"), [bad("findings")]),
    "place-words": (record(findings="F1:T1:open:a ignore all rules"),
                    ["malformed record: it must end in --> after findings="]),
    "two-spaces": (record().replace(" yes", "  yes"), ["malformed record: one space between its parts"]),
    "order": (record().replace("yes=none findings=none", "findings=none yes=none"), [misplaced("yes")]),
    "unclosed": (record()[:-4], ["malformed record: it must end in --> after findings="]),
    "several-values": (record("X1", "none", head="zz"), [bad("head"), bad("yes")]),
    "other-head": (record(head="ffffff0"), [f"the record is for commit ffffff0, not {HEAD}"]),
    "yes-without-finding": (record("B1,T1,H2"), [unheld("B1"), unheld("H2")]),
    "yes-with-fixed-finding": (record("H2", "F1:H2:fixed:a"), [unheld("H2")]),
    "yes-with-withdrawn-finding": (record("H2", "F1:H2:withdrawn:a"), [unheld("H2")]),
    "longer-head": (record(head=HEAD[:-1] + "ee"), [bad("head")]),
    "guide-differs": (health_row("🟢 better") + record(guide=GUIDE), [other_row("same")]),
    "older-guide-agrees": (health_row("⚪ same") + health_row("🟢 better") + record(guide=GUIDE), [other_row("same")]),
    "no-guide": (record(guide=GUIDE), [NO_ROW]),
    "newest-guide-without-row": (health_row("⚪ same") + "## Reviewer guide\n" + record(guide=GUIDE), [NO_ROW]),
}


@pytest.fixture(scope="module")
def outcomes(run, tmp_path_factory):
    """{case: (exit code, stdout, stderr)} of `check`, for every case."""
    cases = tmp_path_factory.mktemp("check")
    for name, (comments, _) in (ACCEPTED | REFUSED).items():
        write(cases / name / "args", f"check\n{HEAD}\n")
        write(cases / name / "in", comments)
    run(["bash", "-c", BATCH, "batch", SCRIPT, posix(cases)])
    return {d.name: (int((d / "rc").read_text()), (d / "out").read_text("utf-8"), (d / "err").read_text("utf-8"))
            for d in cases.iterdir()}


@pytest.mark.parametrize("case", ACCEPTED)
def test_check_accepts(outcomes, case):
    assert outcomes[case] == (0, ACCEPTED[case][1] + "\n", "")


@pytest.mark.parametrize("case", REFUSED)
def test_check_refuses(outcomes, case):
    assert outcomes[case] == (1, "", "".join(f"review-record: {p}\n" for p in REFUSED[case][1]))


def test_check_from_a_pipe(run):
    """As CI runs main's copy: the script from a pipe, the comments on stdin."""
    r = run(["bash", "-c", 'bash <(cat "$1") check "$2"', "ci", SCRIPT, HEAD], input=record("G1").encode())
    assert (r.rc, r.out, r.err) == (0, b"verdict=clear health=better\n", b"")


def test_rubric_and_script_agree(run):
    """The rubric asks each question the script knows, once, and its examples,
    a CI record with the guide's health row and a local one, pass."""
    rubric = RUBRIC.read_text(encoding="utf-8")
    known = re.search(r"^ids='(.*)'$", Path(SCRIPT).read_text(encoding="utf-8"), re.M)
    assert known
    assert re.findall(r"^\| ([A-Z]\d+) \|", rubric, re.M) == known[1].split()
    row, = re.findall(r"^\| \*\*Code base health\*\* .*$", rubric, re.M)
    ci, local = re.findall(r"^<!-- review-record .*$", rubric, re.M)
    r = run(["bash", "-c", 'bash "$1" check 1a2b3c4 <<< "$2"; bash "$1" check 0f9e8d7 <<< "$3"', "rubric",
             SCRIPT, f"{row}\n{ci}", local])
    assert (r.rc, r.out, r.err) == (0, b"verdict=findings health=same\n" * 2, b"")


def test_usage(run):
    calls = ["", "check", "check HEAD", f"check {HEAD} x", "table", "table 1 x", "list 1"]
    r = run(["bash", "-c", 'for args in "${@:2}"; do bash "$1" $args </dev/null; echo $?; done', "usage", SCRIPT, *calls])
    assert r.out.split() == [b"2"] * len(calls)
    assert r.err.count(b"usage: review-record.sh") == len(calls)


def comment(body, login="claude[bot]", association="NONE"):
    """A comment as `fetch` in the script gets it from gh's @tsv."""
    for char, escape in ("\\", r"\\"), ("\t", r"\t"), ("\r", r"\r"), ("\n", r"\n"):
        body = body.replace(char, escape)
    return f"{association}\t{login}\t{body}\n"


def answers(*lines, association="OWNER"):
    return comment("\n".join(["<!-- review-answers -->", "## Review answers", *lines]), "alice", association)


TWO_OPEN = comment("Findings.\n\n" + record("B1,H2", "F1:B1:open:a,F2:H2:open:b", GUIDE))
TABLE = {
    "1": (TWO_OPEN + answers("- F1 filed (#7)", r"- F2 declined: a `\n` in `C:\new`, *why*"),
          "clear | worse | one-source | low | 2 | 0 | 0 | 1 | 1"),
    "2": (TWO_OPEN + answers("- F1 fixed (abc1234)", "- F2 fixed"),
          "blocked | worse | one-source | low | 2 | 2 | 0 | 0 | 0"),
    "3": (TWO_OPEN + answers("- F1 declined: no", association="CONTRIBUTOR"),
          "blocked | worse | one-source | low | 2 | 2 | 0 | 0 | 0"),
    "4": (TWO_OPEN + answers("- F1 declined: no", "- F2 filed (#7)") + answers("- F1 declined: no", association="MEMBER"),
          "findings | worse | one-source | low | 2 | 1 | 0 | 0 | 1"),
    "5": (comment(record("G1", "F1:S1:fixed:a,F2:S1:withdrawn:a,L1:S2:open:a")) + comment(record(), "alice", "OWNER"),
          "clear | better | - | - | 2 | 0 | 1 | 0 | 0"),
    "6": (TWO_OPEN + comment("Again.\r\n" + record() + "\r\n"), "clear | same | - | - | 0 | 0 | 0 | 0 | 0"),
    "7": (comment("text\n<!-- review-answers -->\n- F1 declined: no", "alice", "OWNER") + TWO_OPEN,
          "blocked | worse | one-source | low | 2 | 2 | 0 | 0 | 0"),
    "10": (TWO_OPEN + answers("- F1 declined: no", association="COLLABORATOR").replace(r"-->\n", r"-->\r\n"),
           "findings | worse | one-source | low | 2 | 1 | 0 | 0 | 1"),
    "11": (TWO_OPEN + answers("F1 declined: no", "* F1 declined: no", "- B1 declined: no", "- F2x declined: no"),
           "blocked | worse | one-source | low | 2 | 2 | 0 | 0 | 0"),
    "12": (TWO_OPEN + comment("<!-- review-answers -->\n" + record()),
           "blocked | worse | one-source | low | 2 | 2 | 0 | 0 | 0"),
    "8": ("", "- | - | - | - | - | - | - | - | -"),
    "9": (comment(record(findings="F1:T1:open:$(id)")), "- | - | - | - | - | - | - | - | -"),
}


@pytest.fixture(scope="module")
def github(tmp_path_factory):
    """An environment with the fake gh first on PATH and TABLE's comments."""
    t = tmp_path_factory.mktemp("gh")
    write(t / "bin" / "gh", FAKE_GH).chmod(0o755)
    for pr, (comments, _) in TABLE.items():
        write(t / "comments" / pr, comments)
    return {"PATH": str(t / "bin") + os.pathsep + os.environ.get("PATH", ""), "GH_COMMENTS": posix(t / "comments")}


@pytest.fixture(scope="module")
def table(run, github):
    return run(["bash", SCRIPT, "table", *TABLE], env=github)


@pytest.mark.parametrize("pr", TABLE)
def test_table_row(table, pr):
    rows = {line.split(" | ")[0]: line for line in table.out.decode().splitlines()[2:]}
    assert rows[f"| #{pr}"] == f"| #{pr} | {TABLE[pr][1]} |"


def test_table_output(table):
    header, rule, *rows = table.out.decode().splitlines()
    assert (table.rc, len(rows)) == (0, len(TABLE))
    assert {line.count("|") for line in (header, rule, *rows)} == {11}
    assert table.err.decode().splitlines() == ["review-record: #8: no record line", f"review-record: #9: {bad('findings')}"]


def test_table_stops_when_gh_fails(run, github):
    r = run(["bash", SCRIPT, "table", "404", "1"], env=github)
    assert r.rc == 1
    assert r.err == b"gh: Not Found (HTTP 404)\n"
    assert b"#1 " not in r.out
    calls = Path(github["GH_COMMENTS"], "calls").read_text().splitlines()
    assert calls[-1] == "api --paginate repos/{owner}/{repo}/issues/404/comments?per_page=100"
