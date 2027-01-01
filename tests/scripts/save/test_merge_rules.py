"""merge_rules.py: the pure resolver of rule-shaped conflict hunks that save's
merge runs (issue #168). Text in, text out; no git."""

import re

import pytest
from wikiplugin.save import merge_rules as mr
from wikiplugin.save.merge_rules import RULE_DATES, RULE_INDEX, RULE_SYNC_LOG


def hunk(ours, theirs, base=None, label="HEAD"):
    """A conflict hunk as git writes it (lines without newlines)."""
    out = ["<<<<<<< " + label, *ours]
    if base is not None:
        out += ["||||||| merged common ancestors", *base]
    return out + ["=======", *theirs, ">>>>>>> origin/main"]


def text(*chunks):
    """Lines and hunks joined into a file with a final newline."""
    lines = []
    for c in chunks:
        lines.extend(c if isinstance(c, list) else [c])
    return "\n".join(lines) + "\n"


def b(s):
    return s.encode("utf-8")


def sides_of(data):
    """(ours, theirs): the whole sides of a two-way or diff3 conflicted file,
    as index stages :2: and :3: hold them; (b"", b"") when it doesn't split."""
    ours, theirs, state = [], [], "out"
    for line in data.decode("utf-8", "replace").split("\n"):
        if state == "out" and line.startswith("<<<<<<< "):
            state = "ours"
        elif state == "ours" and line.startswith("|||||||"):
            state = "base"
        elif state in ("ours", "base") and line == "=======":
            state = "theirs"
        elif state == "theirs" and line.startswith(">>>>>>> "):
            state = "out"
        else:
            if state in ("out", "ours"):
                ours.append(line)
            if state in ("out", "theirs"):
                theirs.append(line)
    if state != "out":
        return b"", b""
    return b("\n".join(ours)), b("\n".join(theirs))


def res(path, data, *sides):
    """mr.resolve with the given sides, or the sides the file splits into."""
    return mr.resolve(path, data, *(sides or sides_of(data)))


def no_markers(data):
    return not re.search(rb"^(<{7}|>{7}|\|{7}|={7}$)", data, re.M)


# --- dispatch ----------------------------------------------------------------

@pytest.mark.parametrize("path, rule, sides", [
    pytest.param("raw/sync-log.md", RULE_SYNC_LOG, True, id="merge-rules/dispatch-sync-log"),
    pytest.param("wiki/index.md", RULE_INDEX, False, id="merge-rules/dispatch-index"),
    pytest.param("wiki/log.md", None, False, id="merge-rules/dispatch-log"),
    pytest.param("wiki/a.md", RULE_DATES, False, id="merge-rules/dispatch-page"),
    pytest.param("wiki/a/b.md", RULE_DATES, False, id="merge-rules/dispatch-subpage"),
    pytest.param("wiki/x.txt", None, False, id="merge-rules/dispatch-txt"),
    pytest.param("notes.md", None, False, id="merge-rules/dispatch-top"),
    pytest.param("raw/state/k.tsv", None, False, id="merge-rules/dispatch-raw"),
])
def test_dispatch(path, rule, sides):
    assert mr.rule_for(path) == rule
    assert mr.needs_sides(path) is (rule is not None)
    if rule is None:
        assert res(path, b(text(hunk(["a"], ["b"])))) is None


# --- parsing -----------------------------------------------------------------

@pytest.mark.checks("merge-rules/parse-two-way")
def test_parse_two_way():
    parts = mr.parse(text("x", hunk(["a", "b"], ["c"]), "y"))
    assert parts[0] == "x" and parts[2:] == ["y", ""]
    h = parts[1]
    assert (h.ours, h.base, h.theirs) == (["a", "b"], None, ["c"])
    assert h.lines == hunk(["a", "b"], ["c"])


@pytest.mark.parametrize("base_marker", [
    pytest.param("||||||| merged common ancestors", id="merge-rules/parse-diff3"),
    pytest.param("||||||| base", id="merge-rules/parse-zdiff3"),
    pytest.param("|||||||", id="merge-rules/parse-base-no-label"),
])
def test_parse_base(base_marker):
    lines = ["<<<<<<< HEAD", "a", base_marker, "o", "=======", "c", ">>>>>>> origin/main"]
    parts = mr.parse(text(lines))
    h = parts[0]
    assert (h.ours, h.base, h.theirs, h.lines) == (["a"], ["o"], ["c"], lines)


@pytest.mark.checks("merge-rules/parse-empty-base")
def test_parse_empty_base():
    h = mr.parse(text(hunk(["a"], ["c"], base=[])))[0]
    assert h.base == []


@pytest.mark.checks("merge-rules/parse-two-hunks")
def test_parse_two_hunks():
    parts = mr.parse(text(hunk(["a"], ["b"]), "mid", hunk([], ["d"])))
    hs = [p for p in parts if isinstance(p, mr.Hunk)]
    assert len(hs) == 2 and hs[1].ours == [] and hs[1].theirs == ["d"]


@pytest.mark.checks("merge-rules/parse-empty-side")
def test_parse_empty_side():
    h = mr.parse("<<<<<<< HEAD\n=======\nb\n>>>>>>> origin/main\n")[0]
    assert (h.ours, h.theirs) == ([], ["b"])


@pytest.mark.checks("merge-rules/parse-setext")
def test_parse_setext_outside():
    t = text("Title", "=======", "========", hunk(["a"], ["b"]))
    parts = mr.parse(t)
    assert parts[:3] == ["Title", "=======", "========"]
    assert mr.render(parts) == t


@pytest.mark.checks("merge-rules/parse-no-final-newline")
def test_parse_round_trip_no_final_newline():
    t = text(hunk(["a"], ["b"]), "end")[:-1]
    parts = mr.parse(t)
    assert parts[-1] == "end"
    assert mr.render(parts) == t


@pytest.mark.parametrize("t", [
    pytest.param(text("<<<<<<< HEAD", "<<<<<<< HEAD", "a", "=======", "b", ">>>>>>> x", "=======", "c",
                      ">>>>>>> y"), id="merge-rules/irregular-nested"),
    pytest.param(text("a", ">>>>>>> origin/main"), id="merge-rules/irregular-end-no-start"),
    pytest.param(text("<<<<<<< HEAD", "a", "=======", "b"), id="merge-rules/irregular-unclosed"),
    pytest.param(text("<<<<<<<< HEAD", "a", "========", "b", ">>>>>>>> x"), id="merge-rules/irregular-eight"),
    pytest.param(text("<<<<<<< HEAD", "a", "||||||| base", "<<<<<<<<< Temporary", "o", "=========",
                      "p", ">>>>>>>>> Temporary", "=======", "b", ">>>>>>> x"),
                 id="merge-rules/irregular-criss-cross-base"),
    pytest.param(text("<<<<<<< HEAD", "a", "=======", "||||||| base", "b", ">>>>>>> x"),
                 id="merge-rules/irregular-base-in-theirs"),
    pytest.param(text("<<<<<<< HEAD", "Title", "=======", "a", "=======", "b", ">>>>>>> x"),
                 id="merge-rules/irregular-second-separator"),
    pytest.param(text("<<<<<<< HEAD", "a", "==========", "=======", "b", ">>>>>>> x"),
                 id="merge-rules/irregular-long-eq-in-ours"),
    pytest.param(text("<<<<<<<", "a", "=======", "b", ">>>>>>> x"), id="merge-rules/irregular-no-label"),
    pytest.param(text("<<<<<<< HEAD", "a", "=======", "b", ">>>>>>>"), id="merge-rules/irregular-end-no-label"),
    pytest.param(text("<<<<<<< HEAD", "a", ">>>>>>> x"), id="merge-rules/irregular-no-separator"),
    pytest.param(text("a", "|||||||", "b"), id="merge-rules/irregular-base-outside"),
    pytest.param(text("no", "hunk"), id="merge-rules/no-hunk"),
])
def test_parse_irregular(t):
    assert mr.parse(t) is None
    assert res("wiki/a.md", b(t)) is None


@pytest.mark.parametrize("data", [
    pytest.param(b("---\r\n") + b(text(hunk(["updated: 2026-01-02"], ["updated: 2026-01-01"]), "---")),
                 id="merge-rules/bytes-cr"),
    pytest.param(b(text("---", hunk(["updated: 2026-01-02"], ["updated: 2026-01-01"]), "---", "\0")),
                 id="merge-rules/bytes-nul"),
    pytest.param(b(text("---", hunk(["updated: 2026-01-02"], ["updated: 2026-01-01"]), "---")) + b"\xff",
                 id="merge-rules/bytes-not-utf8"),
])
def test_bad_bytes(data):
    assert res("wiki/a.md", data) is None


# --- raw/sync-log.md ---------------------------------------------------------

HEAD = ["# Sync log", ""]
TABLE = ["| Date | Source | Items | Notes |", "|---|---|---|---|"]


def side(states, rows):
    return text(*HEAD, *states, "", *TABLE, *rows)


def row(date, key, note="n"):
    return "| %s | %s | 1 | %s |" % (date, key, note)


def sync(ours_states, theirs_states, ours_rows=(), theirs_rows=(), common_rows=(), base=None):
    """(working-tree file, ours side, theirs side) for a state hunk at the
    top and a rows hunk at the end of the table."""
    common = list(common_rows)
    wt = [*HEAD, hunk(list(ours_states), list(theirs_states), base=base), "", *TABLE, *common]
    if ours_rows or theirs_rows:
        wt.append(hunk(list(ours_rows), list(theirs_rows)))
    return (b(text(*wt)), b(side(ours_states, common + list(ours_rows))),
            b(side(theirs_states, common + list(theirs_rows))))


def resolved_lines(r):
    return r.data.decode("utf-8").split("\n")


@pytest.mark.checks("merge-rules/sync-log-common-case")
def test_sync_log_common_case():
    """Both sides ingested `mail` (ours later) and theirs also `raw`: each
    key's state from the side with its later row, both rows, by date."""
    o_st = ["last_checked_raw: 2026-01-01", "last_checked_mail: 2026-03-05", "cursor_mail: 9"]
    t_st = ["last_checked_raw: 2026-03-04", "last_checked_mail: 2026-03-02", "cursor_mail: 7"]
    common = [row("2026-01-01", "raw"), row("2026-01-01", "mail")]
    wt, o, t = sync(o_st, t_st, ours_rows=[row("2026-03-05", "mail", "ours")],
                    theirs_rows=[row("2026-03-02", "mail", "theirs"), row("2026-03-04", "raw")],
                    common_rows=common)
    r = res("raw/sync-log.md", wt, o, t)
    assert r.rule == RULE_SYNC_LOG and r.left == 0 and no_markers(r.data)
    assert r.data.decode("utf-8") == text(
        *HEAD, "last_checked_raw: 2026-03-04", "last_checked_mail: 2026-03-05", "cursor_mail: 9", "",
        *TABLE, *common, row("2026-03-02", "mail", "theirs"), row("2026-03-04", "raw"),
        row("2026-03-05", "mail", "ours"))


@pytest.mark.parametrize("o_date, t_date, winner", [
    pytest.param("2026-03-05", "2026-03-02", "ours", id="merge-rules/sync-log-ours-later"),
    pytest.param("2026-03-01", "2026-03-02", "theirs", id="merge-rules/sync-log-theirs-later"),
    pytest.param("2026-03-02", "2026-03-02", "theirs", id="merge-rules/sync-log-same-date"),
])
def test_sync_log_winner(o_date, t_date, winner):
    wt, o, t = sync(["cursor_mail: ours"], ["cursor_mail: theirs"],
                    ours_rows=[row(o_date, "mail", "o")], theirs_rows=[row(t_date, "mail", "t")])
    r = res("raw/sync-log.md", wt, o, t)
    # same date and key on both sides, different rows: the rows hunk is left
    assert r.left == (1 if o_date == t_date else 0)
    assert "cursor_mail: " + winner in resolved_lines(r)


@pytest.mark.checks("merge-rules/sync-log-no-row-theirs")
def test_sync_log_no_row_theirs():
    """A key known only from its last_checked_ line: no row on either side, theirs."""
    wt, o, t = sync(["last_checked_mail: never", "cursor_mail: a"],
                    ["last_checked_mail: never", "cursor_mail: b"])
    r = res("raw/sync-log.md", wt, o, t)
    assert r.left == 0 and "cursor_mail: b" in resolved_lines(r)


@pytest.mark.checks("merge-rules/sync-log-row-only-ours")
def test_sync_log_row_only_ours():
    wt, o, t = sync(["last_checked_mail: 2026-02-01"], ["last_checked_mail: never"],
                    ours_rows=[row("2026-02-01", "mail")], theirs_rows=[row("2026-01-05", "raw")],
                    common_rows=[row("2026-01-01", "raw")])
    r = res("raw/sync-log.md", wt, o, t)
    assert r.left == 0
    lines = resolved_lines(r)
    assert "last_checked_mail: 2026-02-01" in lines
    assert lines.index(row("2026-01-05", "raw")) < lines.index(row("2026-02-01", "mail"))


@pytest.mark.checks("merge-rules/sync-log-longest-key")
def test_sync_log_longest_key():
    """cursor_work_mail is work_mail's (theirs later), not mail's (ours later)."""
    wt, o, t = sync(["cursor_mail: o", "cursor_work_mail: o"], ["cursor_mail: t", "cursor_work_mail: t"],
                    ours_rows=[row("2026-03-05", "mail")], theirs_rows=[row("2026-03-06", "work_mail")],
                    common_rows=[row("2026-01-01", "mail"), row("2026-01-01", "work_mail")])
    r = res("raw/sync-log.md", wt, o, t)
    lines = resolved_lines(r)
    assert "cursor_mail: o" in lines and "cursor_work_mail: t" in lines


@pytest.mark.checks("merge-rules/sync-log-last-checked-key")
def test_sync_log_last_checked_key():
    """last_checked_work_mail: names work_mail even with no row for it yet
    (theirs, no row on either side), not mail (ours later)."""
    o_st = ["last_checked_mail: 2026-03-05", "last_checked_work_mail: never"]
    t_st = ["last_checked_mail: 2026-01-01", "last_checked_work_mail: 2026-03-01"]
    wt, o, t = sync(o_st, t_st, ours_rows=[row("2026-03-05", "mail")],
                    common_rows=[row("2026-01-01", "mail")])
    r = res("raw/sync-log.md", wt, o, t)
    lines = resolved_lines(r)
    assert "last_checked_mail: 2026-03-05" in lines
    assert "last_checked_work_mail: 2026-03-01" in lines


@pytest.mark.parametrize("ours, theirs", [
    pytest.param(["cursor_other: 1"], ["cursor_mail: 2"], id="merge-rules/sync-log-unknown-key"),
    pytest.param(["cursor_mail: 1", ""], ["cursor_mail: 2"], id="merge-rules/sync-log-blank-line"),
    pytest.param(["## Heading"], ["cursor_mail: 2"], id="merge-rules/sync-log-heading"),
    pytest.param(["mail: 1"], ["cursor_mail: 2"], id="merge-rules/sync-log-bare-key"),
    pytest.param([row("2026-01-02", "mail"), "cursor_mail: 1"], ["cursor_mail: 2"],
                 id="merge-rules/sync-log-state-after-row"),
    pytest.param(["cursor_mail: 1", "cursor_mail: 3"], ["cursor_mail: 2"],
                 id="merge-rules/sync-log-name-twice"),
    pytest.param(["cursor_mail: 1"], ["cursor_mail: 2", "page_mail: 5"],
                 id="merge-rules/sync-log-winner-lacks-name"),
    pytest.param(["| 2026-01-0\u0662 | mail | 1 | n |"], ["cursor_mail: 2"],
                 id="merge-rules/sync-log-non-ascii-digit"),
    pytest.param([TABLE[0]], [row("2026-01-02", "mail")], id="merge-rules/sync-log-header-row"),
])
def test_sync_log_left(ours, theirs):
    """Ours wins mail (its later row, outside the hunk); each hunk is left."""
    wt = b(text(*HEAD, hunk(ours, theirs), "", *TABLE, row("2026-01-01", "mail")))
    o = b(side(["last_checked_mail: 2026-02-01"], [row("2026-02-01", "mail")]))
    t = b(side(["last_checked_mail: 2026-01-01"], [row("2026-01-01", "mail")]))
    assert res("raw/sync-log.md", wt, o, t) is None


@pytest.mark.checks("merge-rules/sync-log-loser-lacks-name")
def test_sync_log_winner_lacks_name_ours():
    """Theirs wins and lacks a name only ours has: left (no state line dropped)."""
    wt, o, t = sync(["cursor_mail: 1", "page_mail: 4"], ["cursor_mail: 2"],
                    ours_rows=[row("2026-01-01", "mail")], theirs_rows=[row("2026-01-02", "mail")])
    r = res("raw/sync-log.md", wt, o, t)
    assert r.left == 1  # the rows hunk resolved, the state hunk left
    assert r.data.decode("utf-8").count("<<<<<<< ") == 1


@pytest.mark.checks("merge-rules/sync-log-state-order")
def test_sync_log_state_order():
    """Theirs' order, each from the winner, then names only ours has (ours wins)."""
    wt, o, t = sync(["page_mail: o", "new_mail: o", "cursor_mail: o"], ["cursor_mail: t", "page_mail: t"],
                    ours_rows=[row("2026-03-02", "mail")], theirs_rows=[row("2026-03-01", "mail", "t")])
    r = res("raw/sync-log.md", wt, o, t)
    lines = resolved_lines(r)
    assert lines[2:5] == ["cursor_mail: o", "page_mail: o", "new_mail: o"]


def ctx(keys, ascending=True):
    return mr.SyncContext(set(keys), {}, {}, ascending, [])


@pytest.mark.checks("merge-rules/sync-log-rows-merged")
def test_sync_log_rows_merged():
    """By date, ties theirs first, within-side order kept, identical rows once."""
    same = row("2026-02-01", "raw", "same")
    ours = [row("2026-02-03", "mail", "o1"), row("2026-02-02", "mail", "o2"), same, row("2026-02-05", "mail", "o3")]
    theirs = [same, row("2026-02-03", "raw", "t1"), row("2026-02-04", "raw", "t2")]
    h = mr.Hunk(ours, None, theirs, [])
    assert mr.sync_log_hunk(h, ctx({"mail", "raw"})) == [
        same, row("2026-02-03", "raw", "t1"), row("2026-02-03", "mail", "o1"),
        row("2026-02-02", "mail", "o2"), row("2026-02-04", "raw", "t2"), row("2026-02-05", "mail", "o3")]


@pytest.mark.checks("merge-rules/sync-log-same-row-twice")
def test_sync_log_same_row_counts():
    """One copy per match: a row twice on ours and once on theirs stays twice."""
    r1 = row("2026-02-01", "raw")
    h = mr.Hunk([r1, r1], None, [r1], [])
    assert mr.sync_log_hunk(h, ctx({"raw"})) == [r1, r1]


@pytest.mark.checks("merge-rules/sync-log-not-ascending-ctx")
def test_sync_log_not_ascending_ctx():
    """A rows hunk is left when the whole tables aren't oldest first; a
    state-only hunk still resolves."""
    h = mr.Hunk([row("2026-02-03", "mail")], None, [row("2026-02-04", "raw")], [])
    assert mr.sync_log_hunk(h, ctx({"mail", "raw"}, ascending=False)) is None
    assert mr.sync_log_hunk(h, ctx({"mail", "raw"})) is not None
    st = mr.Hunk(["cursor_mail: 1"], None, ["cursor_mail: 2"], [])
    assert mr.sync_log_hunk(st, ctx({"mail"}, ascending=False)) == ["cursor_mail: 2"]


def newest_first_file(ours_rows, theirs_rows, common):
    """A newest-first table: each side's new rows above the common ones."""
    wt = b(text(*HEAD, "last_checked_mail: 2026-01-01", "", *TABLE,
                hunk(ours_rows, theirs_rows), *common))
    o = b(side(["last_checked_mail: 2026-01-01"], [*ours_rows, *common]))
    t = b(side(["last_checked_mail: 2026-01-01"], [*theirs_rows, *common]))
    return wt, o, t


@pytest.mark.parametrize("ours_rows, theirs_rows", [
    pytest.param([row("2026-02-07", "mail", "o")], [row("2026-02-05", "mail", "t2"), row("2026-02-03", "mail", "t1")],
                 id="merge-rules/sync-log-newest-first-one-side"),
    pytest.param([row("2026-02-07", "mail", "o2"), row("2026-02-06", "mail", "o1")],
                 [row("2026-02-05", "mail", "t2"), row("2026-02-03", "mail", "t1")],
                 id="merge-rules/sync-log-newest-first-both"),
    pytest.param([row("2026-02-07", "mail", "o")], [row("2026-02-05", "mail", "t")],
                 id="merge-rules/sync-log-newest-first-one-row-each"),
])
def test_sync_log_newest_first_left(ours_rows, theirs_rows):
    """The whole tables run newest first: their order is the model's."""
    wt, o, t = newest_first_file(ours_rows, theirs_rows, [row("2026-01-01", "mail", "first")])
    assert res("raw/sync-log.md", wt, o, t) is None


@pytest.mark.checks("merge-rules/sync-log-row-edited-both")
def test_sync_log_row_edited_on_both():
    """A row both sides edited (same date and key, different text): left."""
    o_row, t_row = row("2026-01-01", "mail", "first (ours note)"), row("2026-01-01", "mail", "first (their note)")
    st = ["last_checked_mail: 2026-01-01"]
    wt = b(text(*HEAD, *st, "", *TABLE, hunk([o_row], [t_row])))
    assert res("raw/sync-log.md", wt, b(side(st, [o_row])), b(side(st, [t_row]))) is None


def two_keys(fmt):
    """Ours ingested mail (its cursor moved), theirs work; history rows in
    the format fmt(date, key, note) -> line."""
    base_st = ["last_checked_raw: never", "last_checked_mail: 2026-01-01", "cursor_mail: 10",
               "last_checked_work: 2026-01-01"]
    o_st = ["last_checked_raw: never", "last_checked_mail: 2026-02-05", "cursor_mail: 25",
            "last_checked_work: 2026-01-01"]
    t_st = ["last_checked_raw: never", "last_checked_mail: 2026-01-01", "cursor_mail: 10",
            "last_checked_work: 2026-02-03"]
    common = [fmt("2026-01-01", "mail", "first"), fmt("2026-01-01", "work", "first")]
    o_rows, t_rows = [fmt("2026-02-05", "mail", "o")], [fmt("2026-02-03", "work", "t")]
    wt = b(text(*HEAD, hunk(o_st, t_st, base=base_st), "",
                *TABLE, *common, hunk(o_rows, t_rows)))
    return wt, b(side(o_st, common + o_rows)), b(side(t_st, common + t_rows))


@pytest.mark.parametrize("fmt", [
    pytest.param(lambda d, k, n: "| %s | `%s` | 1 | %s |" % (d, k, n), id="merge-rules/sync-log-row-backtick-key"),
    pytest.param(lambda d, k, n: "| %s | %s | 1 | %s" % (d, k, n), id="merge-rules/sync-log-row-no-trailing-pipe"),
    pytest.param(lambda d, k, n: "| %s | %s | 1 | %s | " % (d, k, n), id="merge-rules/sync-log-row-trailing-space"),
    pytest.param(lambda d, k, n: "%s | %s | 1 | %s" % (d, k, n), id="merge-rules/sync-log-row-no-leading-pipe"),
    pytest.param(lambda d, k, n: "| %s | [[%s]] | 1 | %s |" % (d, k, n), id="merge-rules/sync-log-row-link-key"),
    pytest.param(lambda d, k, n: "| **%s** | %s | 1 | %s |" % (d, k, n), id="merge-rules/sync-log-row-bold-date"),
    pytest.param(lambda d, k, n: "|\t%s\t|\t%s\t| 1 | %s |" % (d, k, n), id="merge-rules/sync-log-row-tabs"),
    pytest.param(lambda d, k, n: "| %s | %s |" % (d, k), id="merge-rules/sync-log-row-two-cells"),
])
def test_sync_log_unreadable_rows(fmt):
    """Rows the rule can't read: no hunk of the file resolves (ours' newer
    cursor is never lost to the no-row default)."""
    assert res("raw/sync-log.md", *two_keys(fmt)) is None


@pytest.mark.checks("merge-rules/sync-log-row-other-case")
def test_sync_log_row_other_case():
    """Rows name `Mail`, state lines `mail`: mail has no row but a table line
    names it, so the state hunk is left (not theirs by default)."""
    wt, o, t = two_keys(lambda d, k, n: "| %s | %s | 1 | %s |" % (d, k.capitalize(), n))
    r = res("raw/sync-log.md", wt, o, t)
    assert r is None or r.left >= 1
    if r is not None:
        assert "cursor_mail: 25" in resolved_lines(r) and "<<<<<<< " in r.data.decode("utf-8")


@pytest.mark.checks("merge-rules/sync-log-readable-rows")
def test_sync_log_readable_rows():
    """The same merge with readable rows resolves: each key from its side."""
    r = res("raw/sync-log.md", *two_keys(row))
    assert r.left == 0
    lines = resolved_lines(r)
    assert "cursor_mail: 25" in lines and "last_checked_work: 2026-02-03" in lines


@pytest.mark.parametrize("o, t", [
    pytest.param(None, b"x", id="merge-rules/sync-log-no-ours"),
    pytest.param(b"x", None, id="merge-rules/sync-log-no-theirs"),
    pytest.param(b"\xff", b"x", id="merge-rules/sync-log-side-not-utf8"),
])
def test_sync_log_side_missing(o, t):
    """Also for the other rules: no sides, no resolution."""
    wt, _, _ = sync(["cursor_mail: 1"], ["cursor_mail: 2"])
    assert res("raw/sync-log.md", wt, o, t) is None


@pytest.mark.checks("merge-rules/sync-log-diff3")
def test_sync_log_diff3_base():
    wt, o, t = sync(["last_checked_mail: never"], ["last_checked_mail: 2026-01-01"],
                    theirs_rows=[row("2026-01-01", "mail")], base=["last_checked_mail: old"])
    r = res("raw/sync-log.md", wt, o, t)
    assert r.left == 0 and no_markers(r.data)


# --- wiki/index.md -----------------------------------------------------------

def irow(link, summary, date):
    return "| %s | %s | %s |" % (link, summary, date)


IDX_HEAD = ["# Index", "", "| Page | Summary | Updated |", "|---|---|---|"]


def index_file(ours, theirs):
    return b(text(*IDX_HEAD, hunk(ours, theirs), irow("[[zeta]]", "z", "2026-01-01")))


def index_out(r):
    lines = resolved_lines(r)
    return lines[len(IDX_HEAD):-2]


@pytest.mark.checks("merge-rules/index-one-side-rows")
def test_index_one_side_rows():
    r = res("wiki/index.md", index_file([irow("[[b]]", "B", "2026-01-02")],
                                               [irow("[[a]]", "A", "2026-01-03")]))
    assert r.rule == RULE_INDEX and r.left == 0 and no_markers(r.data)
    assert index_out(r) == [irow("[[a]]", "A", "2026-01-03"), irow("[[b]]", "B", "2026-01-02")]


@pytest.mark.parametrize("o_date, t_date, winner", [
    pytest.param("2026-02-02", "2026-02-01", "o", id="merge-rules/index-ours-later"),
    pytest.param("2026-02-01", "2026-02-02", "t", id="merge-rules/index-theirs-later"),
    pytest.param("2026-02-02", "2026-02-02", "t", id="merge-rules/index-same-date"),
])
def test_index_same_page(o_date, t_date, winner):
    # cells are trimmed: theirs' padded cells are the same link and summary
    o, t = irow("[[a]]", "A", o_date), "|  [[a]] | A  | %s |" % t_date
    r = res("wiki/index.md", index_file([o], [t]))
    assert index_out(r) == [o if winner == "o" else t]


@pytest.mark.parametrize("ours, theirs", [
    pytest.param([irow("[[a]]", "A", "2026-01-02")], [irow("[[a]]", "Other", "2026-01-03")],
                 id="merge-rules/index-different-summary"),
    pytest.param([irow("[[Page]]", "A", "2026-01-02")], [irow("[[page|Page]]", "A", "2026-01-03")],
                 id="merge-rules/index-link-spelling"),
    pytest.param([irow("[[a]]", "A", "2026-01-02"), irow("[[A]]", "A", "2026-01-02")],
                 [irow("[[b]]", "B", "2026-01-03")], id="merge-rules/index-page-twice"),
    pytest.param(["| Page | Summary | Updated |", irow("[[a]]", "A", "2026-01-02")],
                 [irow("[[b]]", "B", "2026-01-03")], id="merge-rules/index-header-row"),
    pytest.param(["|---|---|---|"], [irow("[[b]]", "B", "2026-01-03")], id="merge-rules/index-separator-row"),
    pytest.param([""], [irow("[[b]]", "B", "2026-01-03")], id="merge-rules/index-blank"),
    pytest.param([irow("[[a]]", "A", "2026-1-2")], [irow("[[b]]", "B", "2026-01-03")],
                 id="merge-rules/index-bad-date"),
    pytest.param([irow("[[]]", "A", "2026-01-02")], [irow("[[b]]", "B", "2026-01-03")],
                 id="merge-rules/index-empty-link"),
])
def test_index_left(ours, theirs):
    assert res("wiki/index.md", index_file(ours, theirs)) is None


@pytest.mark.checks("merge-rules/index-sorted")
def test_index_sorted():
    ours = [irow("[[b]]", "B", "2026-01-02"), irow("[[d]]", "D", "2026-01-02")]
    theirs = [irow("[[a]]", "A", "2026-01-03"), irow("[[c]]", "C", "2026-01-03")]
    r = res("wiki/index.md", index_file(ours, theirs))
    assert index_out(r) == [theirs[0], ours[0], theirs[1], ours[1]]


@pytest.mark.checks("merge-rules/index-unsorted")
def test_index_unsorted():
    ours = [irow("[[d]]", "D", "2026-01-02"), irow("[[b]]", "B", "2026-01-02")]
    theirs = [irow("[[c]]", "C", "2026-01-03"), irow("[[a]]", "A", "2026-01-03")]
    r = res("wiki/index.md", index_file(ours, theirs))
    assert index_out(r) == theirs + ours


@pytest.mark.checks("merge-rules/index-alias")
def test_index_alias_both_sides():
    o, t = irow("[[a|A page]]", "A", "2026-01-04"), irow("[[a|A page]]", "A", "2026-01-03")
    r = res("wiki/index.md", index_file([o, irow("[[b]]", "B", "2026-01-01")], [t]))
    assert index_out(r) == [o, irow("[[b]]", "B", "2026-01-01")]


def moved_file(ours, theirs, *extra):
    """A conflict in section A over a hunk, then section B as git merged it."""
    return b(text("## A", hunk(ours, theirs), "", "## B", irow("[[z]]", "zed", "2026-01-01"),
                  *extra))


def whole(a, *below):
    """One whole side of that file: section A's rows, then section B's."""
    return b(text("## A", *a, "", "## B", irow("[[z]]", "zed", "2026-01-01"), *below))


MOVED_FROM = irow("[[x]]", "ex", "2026-02-01")


MOVED_TO = irow("[[x]]", "ex", "2026-01-01")
MOVED_ODD = "| [[ X |alias]] | other | 2026-1-1 |"


@pytest.mark.parametrize("mover, moved_to", [
    pytest.param("theirs", MOVED_TO, id="merge-rules/index-theirs-moved"),
    pytest.param("ours", MOVED_TO, id="merge-rules/index-ours-moved"),
    pytest.param("theirs", MOVED_ODD, id="merge-rules/index-theirs-moved-odd-row"),
    pytest.param("ours", MOVED_ODD, id="merge-rules/index-ours-moved-odd-row"),
])
def test_index_moved_row_left(mover, moved_to):
    # one side changed the row in A, the other moved it to B
    hunk_sides = [[MOVED_FROM], []]
    sides = [whole([MOVED_FROM]), whole([], moved_to)]
    if mover == "ours":
        hunk_sides.reverse()
        sides.reverse()
    assert res("wiki/index.md", moved_file(*hunk_sides, moved_to), *sides) is None


@pytest.mark.checks("merge-rules/index-moved-between-hunks")
def test_index_row_in_two_hunks_left():
    data = b(text("## A", hunk([MOVED_FROM], []), "", "## B", hunk([], [MOVED_FROM])))
    assert res("wiki/index.md", data) is None


@pytest.mark.parametrize("elsewhere", [
    pytest.param("See [[x]].", id="merge-rules/index-mention-prose"),
    pytest.param(irow("[[y]]", "after [[x]]", "2026-01-01"), id="merge-rules/index-mention-summary"),
])
def test_index_mention_resolves(elsewhere):
    data = moved_file([MOVED_FROM], [], elsewhere)
    r = res("wiki/index.md", data, whole([MOVED_FROM], elsewhere), whole([], elsewhere))
    assert r.left == 0
    assert r.data == whole([MOVED_FROM], elsewhere)


@pytest.mark.checks("merge-rules/index-deleted-row-back")
def test_index_deleted_row_comes_back():
    r = res("wiki/index.md", moved_file([MOVED_FROM], []), whole([MOVED_FROM]), whole([]))
    assert r.left == 0
    assert r.data == whole([MOVED_FROM])


@pytest.mark.checks("merge-rules/index-moved-other-hunk")
def test_index_moved_row_other_hunk_resolves():
    moved_to, new = irow("[[x]]", "ex", "2026-01-01"), irow("[[n]]", "new", "2026-01-02")
    moved_hunk = hunk([MOVED_FROM], [])
    data = b(text("## A", moved_hunk, "", "## B", moved_to, hunk([new], [])))
    r = res("wiki/index.md", data, b(text("## A", MOVED_FROM, "", "## B", new)),
            b(text("## A", "", "## B", moved_to)))
    assert r.left == 1
    assert r.data == b(text("## A", moved_hunk, "", "## B", moved_to, new))


# --- page frontmatter --------------------------------------------------------

def page(*chunks):
    return b(text(*chunks))


@pytest.mark.parametrize("ours, theirs, want", [
    pytest.param("updated: 2026-02-02", "updated: 2026-02-01", "updated: 2026-02-02",
                 id="merge-rules/page-updated-ours"),
    pytest.param("updated: 2026-02-01", "updated: 2026-02-03", "updated: 2026-02-03",
                 id="merge-rules/page-updated-theirs"),
    pytest.param("status_as_of: 2026-05-01", "status_as_of: 2026-04-01", "status_as_of: 2026-05-01",
                 id="merge-rules/page-status-as-of"),
])
def test_page_dates(ours, theirs, want):
    data = page("---", "title: T", hunk([ours], [theirs]), "---", "", "Body.")
    r = res("wiki/a/b.md", data)
    assert r.rule == RULE_DATES and r.left == 0 and no_markers(r.data)
    assert r.data.decode("utf-8") == text("---", "title: T", want, "---", "", "Body.")


@pytest.mark.checks("merge-rules/page-two-dates")
def test_page_two_dates_one_hunk():
    data = page("---", hunk(["updated: 2026-02-02", "type: x", "status_as_of: 2026-01-01"],
                            ["updated: 2026-02-01", "type: x", "status_as_of: 2026-01-05"]), "---")
    r = res("wiki/a.md", data)
    assert r.data.decode("utf-8") == text("---", "updated: 2026-02-02", "type: x",
                                          "status_as_of: 2026-01-05", "---")


@pytest.mark.parametrize("ours, theirs", [
    pytest.param(["updated: 2026-02-02", "type: a"], ["updated: 2026-02-01", "type: b"],
                 id="merge-rules/page-other-key-differs"),
    pytest.param(["updated: 2026-02-02", "type: a"], ["type: a", "updated: 2026-02-01"],
                 id="merge-rules/page-key-order"),
    pytest.param(["updated: 2026-02-02"], ["status_as_of: 2026-02-01"], id="merge-rules/page-key-differs"),
    pytest.param(["updated: 2026-02-02"], ["updated: 2026-02-01", "tags: x"],
                 id="merge-rules/page-line-count"),
    pytest.param(["updated: 2026-02-02 "], ["updated: 2026-02-01"], id="merge-rules/page-trailing-space"),
])
def test_page_left(ours, theirs):
    assert res("wiki/a.md", page("---", hunk(ours, theirs), "---", "Body")) is None


@pytest.mark.checks("merge-rules/page-body-left")
def test_page_body_hunk_left():
    body = hunk(["ours text"], ["theirs text"], base=["old text"])
    data = page("---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"], base=["updated: 2026-01-01"]),
                "---", "", body, "tail")
    r = res("wiki/p.md", data)
    assert r.left == 1
    assert r.data.decode("utf-8") == text("---", "updated: 2026-02-02", "---", "", body, "tail")


@pytest.mark.checks("merge-rules/page-fence-in-hunk")
def test_page_fence_inside_hunk():
    """A hunk before the closing line with a --- line: the frontmatter's end
    is unclear, no hunk resolves."""
    data = page("---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"]), "x: 1",
                hunk(["---", "a"], ["b"]), "---")
    assert res("wiki/a.md", data) is None
    data = page("---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"], base=["---"]), "---")
    assert res("wiki/a.md", data) is None


@pytest.mark.parametrize("data", [
    pytest.param(page("# T", "---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"]), "---"),
                 id="merge-rules/page-no-frontmatter"),
    pytest.param(page(hunk(["---", "updated: 2026-02-02"], ["---", "updated: 2026-02-01"]), "---"),
                 id="merge-rules/page-starts-with-hunk"),
    pytest.param(page("---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"]), "title: T"),
                 id="merge-rules/page-unclosed"),
    pytest.param(page("---", "title: T", "---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"])),
                 id="merge-rules/page-date-in-body"),
])
def test_page_nothing(data):
    assert res("wiki/a.md", data) is None


# --- partial and whole results -----------------------------------------------

@pytest.mark.checks("merge-rules/partial-left-count")
def test_partial_left_count():
    rows = [irow("[[a]]", "A", "2026-01-01")]
    data = b(text(*IDX_HEAD, hunk(rows, [irow("[[b]]", "B", "2026-01-01")]), "text",
                  hunk(["prose"], ["other prose"]), hunk(["x"], ["y"])))
    r = res("wiki/index.md", data)
    assert r.left == 2
    out = r.data.decode("utf-8")
    assert out.count("<<<<<<< ") == 2 and out.count(">>>>>>> ") == 2
    assert text(*hunk(["prose"], ["other prose"])) in out


@pytest.mark.checks("merge-rules/whole-utf8-lf")
def test_whole_utf8_lf():
    data = page("---", "title: Æblegrød – ünïcode", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"]),
                "---", "Body ✓")
    r = res("wiki/a.md", data)
    assert r.left == 0 and no_markers(r.data) and b"\r" not in r.data
    assert r.data.decode("utf-8").endswith("Body ✓\n")
    assert not re.search(rb"^(<{7} |>{7} )", r.data, re.M)


@pytest.mark.checks("merge-rules/no-hunk-resolved")
def test_no_hunk_resolved():
    assert res("wiki/a.md", page("---", "t: 1", "---", hunk(["a"], ["b"]))) is None


# --- the whole sides ----------------------------------------------------------

@pytest.mark.parametrize("path, data", [
    pytest.param("wiki/index.md", index_file([irow("[[b]]", "B", "2026-01-02")], [irow("[[a]]", "A", "2026-01-03")]),
                 id="merge-rules/sides-missing-index"),
    pytest.param("wiki/a.md", page("---", hunk(["updated: 2026-02-02"], ["updated: 2026-02-01"]), "---"),
                 id="merge-rules/sides-missing-page"),
])
def test_sides_missing(path, data):
    assert res(path, data) is not None
    assert mr.resolve(path, data, None, b"x") is None
    assert mr.resolve(path, data, b"x", None) is None


@pytest.mark.parametrize("line", [
    pytest.param("|||||||", id="merge-rules/sides-fake-base"),
    pytest.param("||||||| x", id="merge-rules/sides-fake-base-label"),
    pytest.param("<<<<<<< x", id="merge-rules/sides-fake-start"),
    pytest.param(">>>>>>> x", id="merge-rules/sides-fake-end"),
    pytest.param("<<<<<<<<", id="merge-rules/sides-malformed-marker"),
])
def test_side_with_marker_line(line):
    """A content line on a side that reads as a marker: in a two-way hunk
    `|||||||` would be taken for a base marker and drop ours' lines."""
    ours = [irow("[[bob]]", "B", "2026-02-05"), line, irow("[[carol]]", "C", "2026-02-05")]
    theirs = [irow("[[dave]]", "D", "2026-02-03")]
    data = index_file(ours, theirs)
    o = b(text(*IDX_HEAD, *ours, irow("[[zeta]]", "z", "2026-01-01")))
    t = b(text(*IDX_HEAD, *theirs, irow("[[zeta]]", "z", "2026-01-01")))
    assert mr.resolve("wiki/index.md", data, o, t) is None
    assert mr.resolve("wiki/index.md", data, t, o) is None
