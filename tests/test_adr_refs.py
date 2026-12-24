"""The decisions: one file each, docs/adr/{general,wiki}/NN-slug.md, indexed
by docs/adr.md. Numbers run 1..N across both folders without gaps; the index
is equal to the files; every `docs/adr.md, N` (also `docs/adr.md` N,
`docs/adr.md`, N and M, ADR N, ADR N-M and K, a quoted title) in a tracked
file, and every cross-reference between decisions, names a decision that
exists. A decision is at most LIMIT words, without its heading and mermaid
diagrams. A longer one up to LAST_OLD has a ceiling in CEILINGS; it fails
when over its ceiling, more than SLACK words under it (the ceiling follows the
file down), or back at or under LIMIT while still listed. A later decision
can't have one (docs/development.md, "Recording a decision")."""

import re
import subprocess

import pytest

from conftest import TESTS

REPO = TESTS.parent
INDEX = REPO / "docs" / "adr.md"
FOLDER = REPO / "docs" / "adr"
GROUPS = ("general", "wiki")
FILE_NAME = re.compile(r"(general|wiki)/(\d\d)-[a-z0-9]+(?:-[a-z0-9]+)*\.md")
HEADING = re.compile(r"# (\d+)\. (.+)")
INDEX_ROW = re.compile(r"\| (\d+) \| \[(.+?)\]\((.+?)\) \| .+ \|")
DIAGRAM = re.compile(r"^```mermaid\n.*?^```$", re.M | re.S)
LIMIT = 220
SLACK = 20
LAST_OLD = 27
CEILINGS = {
    2: 564,
    3: 1733,
    4: 641,
    5: 440,
    6: 669,
    8: 240,
    9: 268,
    10: 375,
    11: 1662,
    12: 354,
    13: 448,
    14: 231,
    15: 307,
    17: 614,
    18: 557,
    19: 488,
    20: 744,
    21: 342,
    22: 666,
    23: 1024,
    24: 463,
    25: 981,
    26: 326,
}
# A list of numbers: "3", "3 and 11", "2, 5 and 9", "1-6 and 9".
NUMS = r"\d+(?:-\d+)?(?:(?:, | and )\d+(?:-\d+)?)*"
# docs/adr.md, N / `docs/adr.md`, N / docs/adr.md N / [ADR N](adr.md) / ADR N.
FILE_REF = re.compile(r"(?:adr\.md`?,? |\bADR )(" + NUMS + r")(?![\d-])")
TITLE_REF = re.compile(r"adr\.md`?, \"([^\"]+)\"")
# Inside a decision: a number closing a parenthesis, "(11)", "(4, 15)",
# "(..., 3)", "(..., 13)".
INNER_REF = re.compile(r"(?:\(|, )(\d{1,2})\)")


def numbers(text):
    out = []
    for part in re.split(r", | and ", text):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def parse(files):
    """Given {path below docs/adr/: text}: the decisions as
    (number, title, folder, path, text) by number, and what is wrong with the
    other files."""
    found, bad = [], []
    for path, text in sorted(files.items()):
        name = FILE_NAME.fullmatch(path)
        heading = HEADING.fullmatch(text.split("\n", 1)[0])
        if not name:
            bad.append("%s: not general/NN-slug.md or wiki/NN-slug.md" % path)
        elif not heading:
            bad.append("%s: the first line isn't `# N. Title`" % path)
        elif int(name.group(2)) != int(heading.group(1)):
            bad.append("%s: the heading says %s" % (path, heading.group(1)))
        else:
            found.append((int(heading.group(1)), heading.group(2), name.group(1), path, text))
    return sorted(found), bad


def gap_problems(nums):
    if sorted(nums) == list(range(1, len(nums) + 1)):
        return []
    return ["the numbers aren't 1..%d, once each: %s" % (len(nums), sorted(nums))]


def index_problems(index, decisions):
    """The index against the decisions: one table per folder, a row per
    decision in number order with its title and a link to its file."""
    tables, bad, group = {g: [] for g in GROUPS}, [], None
    for line in index.split("\n"):
        row = INDEX_ROW.fullmatch(line)
        if line.startswith("## "):
            group = line[3:].lower()
            if group not in GROUPS:
                bad.append("unexpected heading %r: a decision is its own file" % line)
        elif row and group in tables:
            tables[group].append((int(row.group(1)), row.group(2), row.group(3)))
        elif re.match(r"\| *\d", line):
            bad.append("not a `| N | [Title](adr/...) | line |` row in a table: %s" % line)
    for group in GROUPS:
        want = [(n, title, "adr/" + path) for n, title, folder, path, _ in decisions if folder == group]
        rows = tables[group]
        bad.extend("%s table lacks %s" % (group, w) for w in want if w not in rows)
        bad.extend("%s table has a row with no such file: %s" % (group, r) for r in rows if r not in want)
        if rows != want and set(rows) == set(want):
            bad.append("%s table repeats a row or isn't in number order" % group)
    return bad


def reference_problems(name, text, known, titles):
    bad = ["%s: %s (no decision %d)" % (name, m.group(0), n)
           for m in FILE_REF.finditer(text) for n in numbers(m.group(1)) if n not in known]
    return bad + ["%s: %s (no such title)" % (name, m.group(0))
                  for m in TITLE_REF.finditer(text) if m.group(1) not in titles]


def cross_reference_problems(name, text, known):
    return ["%s: (%s) (no such decision)" % (name, n) for n in INNER_REF.findall(text) if int(n) not in known]


def words(text):
    first, _, rest = text.partition("\n")
    return len(DIAGRAM.sub("", rest if first.startswith("# ") else text).split())


def length_problems(sizes, ceilings):
    """What breaks the limits, given {number: words} and {number: ceiling}."""
    bad = []
    for n, size in sorted(sizes.items()):
        top = ceilings.get(n)
        if top is None:
            if size > LIMIT:
                bad.append("decision %d: %d words, over %d (put the detail in its docs/ page)" % (n, size, LIMIT))
        elif n > LAST_OLD:
            bad.append("decision %d: only decisions up to %d can have a ceiling" % (n, LAST_OLD))
        elif size <= LIMIT:
            bad.append("decision %d: %d words, at or under %d: remove its ceiling" % (n, size, LIMIT))
        elif size > top:
            bad.append("decision %d: %d words, over its ceiling %d" % (n, size, top))
        elif size < top - SLACK:
            bad.append("decision %d: %d words, more than %d under its ceiling %d: lower it" % (n, size, SLACK, top))
    bad.extend("decision %d: has a ceiling but no file" % n for n in sorted(set(ceilings) - set(sizes)))
    return bad


def adr_files():
    return {p.relative_to(FOLDER).as_posix(): p.read_text(encoding="utf-8")
            for p in FOLDER.rglob("*") if p.is_file()}


def decisions():
    return parse(adr_files())[0]


def tracked_text_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    for name in out.decode("utf-8").split("\0"):
        path = REPO / name
        if not name or not path.is_file():
            continue
        try:
            yield name, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


@pytest.mark.checks("adr/files-found")
def test_scan_finds_the_decisions():
    found = decisions()
    assert len(found) >= LAST_OLD, found
    assert {folder for _, _, folder, _, _ in found} == set(GROUPS)


@pytest.mark.checks("adr/files-named")
def test_every_file_is_a_decision():
    assert parse(adr_files())[1] == []


@pytest.mark.checks("adr/numbered-without-gaps")
def test_decisions_are_numbered_without_gaps():
    assert gap_problems([d[0] for d in decisions()]) == []


@pytest.mark.checks("adr/index-matches-headings")
def test_index_matches_the_files():
    bad = index_problems(INDEX.read_text(encoding="utf-8"), decisions())
    assert not bad, "\n".join(bad)


@pytest.mark.checks("adr/references-resolve", "adr/references-found")
def test_references_in_the_repo_resolve():
    known = {d[0] for d in decisions()}
    titles = {d[1] for d in decisions()}
    bad = []
    found = 0
    for name, text in tracked_text_files():
        found += len(FILE_REF.findall(text))
        bad += reference_problems(name, text, known, titles)
    assert not bad, "\n".join(bad)
    # Guards the scan itself: a pattern that stopped matching would pass the
    # line above with nothing checked.
    assert found > 50, found


@pytest.mark.checks("adr/cross-references-resolve")
def test_cross_references_between_decisions_resolve():
    found = decisions()
    known = {d[0] for d in found}
    assert any(INNER_REF.search(text) for *_, text in found), "no cross-references found"
    bad = [p for *_, path, text in found for p in cross_reference_problems(path, text, known)]
    bad += cross_reference_problems("docs/adr.md", INDEX.read_text(encoding="utf-8"), known)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("adr/words-within-limit")
def test_decisions_are_short():
    bad = length_problems({n: words(text) for n, *_, text in decisions()}, CEILINGS)
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("files, flagged", [
    ({"wiki/01-a.md": "# 1. A\n"}, False),
    ({"other/01-a.md": "# 1. A\n"}, True),
    ({"wiki/1-a.md": "# 1. A\n"}, True),
    ({"wiki/01-a.md": "## 1. A\n"}, True),
    ({"wiki/01-a.md": "# 2. A\n"}, True),
], ids=["adr/file-ok", "adr/file-wrong-folder", "adr/file-wrong-name", "adr/file-no-heading",
        "adr/file-number-differs"])
def test_parse(files, flagged):
    found, bad = parse(files)
    assert (bool(bad), len(found)) == (flagged, 0 if flagged else 1)


@pytest.mark.parametrize("nums, flagged", [([2, 1, 3], False), ([1, 3], True), ([1, 2, 2], True)],
                         ids=["adr/gaps-none", "adr/gaps-one", "adr/gaps-twice"])
def test_gap_problems(nums, flagged):
    assert bool(gap_problems(nums)) == flagged


TWO = [(1, "A", "wiki", "wiki/01-a.md", ""), (2, "B", "wiki", "wiki/02-b.md", "")]
ROW_A, ROW_B = "| 1 | [A](adr/wiki/01-a.md) | x |", "| 2 | [B](adr/wiki/02-b.md) | y |"


@pytest.mark.parametrize("index, flagged", [
    (["## General", "## Wiki", ROW_A, ROW_B], False),
    (["## Wiki", ROW_A], True),
    (["## General", ROW_A, "## Wiki", ROW_B], True),
    (["## Wiki", ROW_B, ROW_A], True),
    (["## Wiki", ROW_A, ROW_A, ROW_B], True),
    (["## Wiki", ROW_A.replace("[A]", "[a]"), ROW_B], True),
    (["## Wiki", ROW_A.replace("01-a", "01-z"), ROW_B], True),
    (["## Wiki", ROW_A, ROW_B, "| 3 | C | z |"], True),
    (["## Wiki", ROW_A, ROW_B, "## 3. C"], True),
], ids=["adr/index-ok", "adr/index-row-missing", "adr/index-wrong-table", "adr/index-order",
        "adr/index-row-twice", "adr/index-title", "adr/index-link", "adr/index-row-unlinked", "adr/index-decision-inline"])
def test_index_problems(index, flagged):
    assert bool(index_problems("\n".join(index), TWO)) == flagged


# The citations are put together so this module's own text holds none to a
# missing decision.
CITE = "docs/adr" + ".md"


@pytest.mark.parametrize("text, flagged", [
    (CITE + ", 2", False),
    (CITE + ", 3", True),
    (CITE + ', "B"', False),
    (CITE + ', "C"', True),
], ids=["adr/cite-number", "adr/cite-number-missing", "adr/cite-title", "adr/cite-title-missing"])
def test_reference_problems(text, flagged):
    assert bool(reference_problems("f", text, {1, 2}, {"A", "B"})) == flagged


@pytest.mark.parametrize("text, flagged", [("as (2) says", False), ("as (1, 3) says", True)],
                         ids=["adr/cross-ok", "adr/cross-missing"])
def test_cross_reference_problems(text, flagged):
    assert bool(cross_reference_problems("f", text, {1, 2})) == flagged


@pytest.mark.parametrize("text, count", [
    ("# 1. A title\none two\nthree\n", 3),
    ("# 1. A\none\n```mermaid\ngraph TD\n  a --> b\n```\ntwo\n", 2),
    ("# 1. A\n```bash\ngit push\n```\n", 4),
], ids=["adr/words-without-heading", "adr/words-without-mermaid", "adr/words-other-blocks"])
def test_words(text, count):
    assert words(text) == count


@pytest.mark.parametrize("sizes, ceilings, flagged", [
    ({28: 220}, {}, False),
    ({28: 221}, {}, True),
    ({27: 300}, {27: 300}, False),
    ({28: 300}, {28: 300}, True),
    ({3: 280}, {3: 300}, False),
    ({3: 301}, {3: 300}, True),
    ({3: 279}, {3: 300}, True),
    ({3: 220}, {3: 230}, True),
    ({}, {3: 300}, True),
], ids=["adr/length-at-limit", "adr/length-over-limit", "adr/length-at-ceiling", "adr/length-new-with-ceiling",
        "adr/length-within-slack", "adr/length-over-ceiling", "adr/length-under-slack",
        "adr/length-back-under-limit", "adr/length-ceiling-without-file"])
def test_length_problems(sizes, ceilings, flagged):
    assert bool(length_problems(sizes, ceilings)) == flagged


@pytest.mark.parametrize("text, nums", [
    ("3", [3]), ("3 and 11", [3, 11]), ("2, 5 and 9", [2, 5, 9]), ("1-6 and 9", [1, 2, 3, 4, 5, 6, 9]),
], ids=["adr/numbers-one", "adr/numbers-and", "adr/numbers-list", "adr/numbers-range"])
def test_numbers(text, nums):
    assert numbers(text) == nums
