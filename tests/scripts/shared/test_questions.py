"""open-questions.md and its markers, read by questions.py."""

import pytest
from wikiplugin.shared import questions

from conftest import posix, write

Q_TEXT = ("# Open questions\r\n\r\nWhat /wiki:clarify answers.\r\n\r\n"
          "### q-2026-11-20-offer-vat-basis\r\n- raised: 2026-11-20, gmail\r\n- kind: unclear\r\n"
          "- pages: [[supplier-x]], [[budget]]\r\n- question: Incl. VAT?\r\n- kind: conflict\r\n\r\n"
          "### q-2026-10-01-old\n- kind: filing\n- raised: soon, raw\n\n"
          "### Not an id\n- kind: unclear\n\n"
          "## Notes\n- kind: conflict\n\n"
          "### q-2026-10-01-old\n- raised: 2026-02-30")


@pytest.mark.checks("open-questions/parse")
def test_open_questions_parse():
    qs, conflict = questions.open_questions(Q_TEXT)
    assert not conflict
    assert [(q.id, q.valid, q.kind, q.raised) for q in qs] == [
        ("q-2026-11-20-offer-vat-basis", True, "unclear", "2026-11-20, gmail"),
        ("q-2026-10-01-old", True, "filing", "soon, raw"),
        ("Not an id", False, "unclear", ""),
        ("q-2026-10-01-old", True, "", "2026-02-30")]
    assert qs[0].raised_date.isoformat() == "2026-11-20"
    assert qs[0].pages == "[[supplier-x]], [[budget]]"
    assert qs[1].raised_date is None and qs[3].raised_date is None


@pytest.mark.parametrize("line,want", [
    pytest.param("<<<<<<< HEAD", True, id="open-questions/conflict-ours"),
    pytest.param("=======", True, id="open-questions/conflict-sep"),
    pytest.param(">>>>>>> main", True, id="open-questions/conflict-theirs"),
    pytest.param(" =======", False, id="open-questions/no-conflict-indented"),
    pytest.param("||||||| base", True, id="open-questions/conflict-diff3"),
    pytest.param("==========", False, id="open-questions/no-conflict-setext"),
])
def test_open_questions_conflict(line, want):
    assert questions.open_questions("### q-2026-01-01-a\n%s\n- kind: unclear\n" % line)[1] is want


@pytest.mark.checks("open-questions/marker")
def test_open_questions_marker():
    t = "A *note* ^[open: q-2026-11-20-a-b] and ^[open: q-2026-11-2-x] and ^[open: Q-2026-11-20-a]"
    assert [m.group(1) for m in questions.MARKER.finditer(t)] == ["q-2026-11-20-a-b"]
    assert questions.QID.fullmatch("q-2026-11-20-" + "a" * 40)
    assert not questions.QID.fullmatch("q-2026-11-20-" + "a" * 41)


@pytest.mark.checks("open-questions/read")
def test_read_questions(tmp_path):
    assert questions.read_questions(posix(tmp_path)) is None
    write(tmp_path / "open-questions.md", "### q-2026-01-01-a\n- kind: unclear")
    qs, _ = questions.read_questions(posix(tmp_path))
    assert [q.kind for q in qs] == ["unclear"]


@pytest.mark.checks("open-questions/fenced-example")
def test_open_questions_fenced():
    t = "### q-2026-01-01-a\n- kind: unclear\n```markdown\n### q-2026-01-02-example\n- kind: filing\n```\n"
    qs, _ = questions.open_questions(t)
    assert [(q.id, q.kind) for q in qs] == [("q-2026-01-01-a", "unclear")]
