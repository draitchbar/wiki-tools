"""github-prs' record.py: the change near a comment, and why a thread isn't
compared. In-process, from made-up replies (github_prs_story.py)."""

import pytest

from github_prs_story import (
    HEAD,
    OID,
    PATH,
    blob,
    built,
    line_comment,
    nodes,
    printed,
    pull,
    record,
    record_change,
    record_view,
    sides,
    thread,
    user,
)

REV = user("rev2")
NOT_NEAR = "none near (the file changed elsewhere)"


def row(id_, *values):
    return pytest.param(*values, id="github-prs-change/" + id_)


def one(line=50, start=None, **facts):
    first = {k: facts.pop(k) for k in ("oid",) if k in facts}
    return pull(reviewThreads=nodes([thread(line_comment(REV, "Why?", line=line, start=start, **first), **facts)]))


def change(old, new, line=50, start=None):
    """The record's lines from `change near it` to the reviews."""
    text = printed(one(line, start), sides(blob(old), blob(new)))
    return text[text.index("  change near it"):text.index("reviews (")].splitlines()


def numbered(n=100):
    return [f"line {i}" for i in range(1, n + 1)]


def text_of(lines):
    return "".join(f"{ln}\n" for ln in lines)


def edited(*edits, n=100):
    """numbered(n) with {line: its replacement lines}, given as pairs."""
    new = dict(edits)
    return text_of(x for i, ln in enumerate(numbered(n), 1) for x in new.get(i, [ln]))


BASE = text_of(numbered())


@pytest.mark.parametrize("at, near", [
    row("on-the-line", 50, True), row("ten-above", 38, True), row("eleven-above", 37, False),
    row("ten-below", 62, True), row("eleven-below", 63, False)])
def test_window(at, near):
    shown = change(BASE, edited((at, ["new"])), line=52, start=48)
    assert shown == (["  change near it:", f"    @@ -{at},1 +{at},1 @@", f"    -line {at}", "    +new"] if near
                     else [f"  change near it: {NOT_NEAR}"])


@pytest.mark.parametrize("after, near", [
    row("insert-ten-above", 40, True), row("insert-eleven-above", 39, False),
    row("insert-ten-below", 59, True), row("insert-eleven-below", 60, False)])
def test_insertion_window(after, near):
    shown = change(BASE, edited((after, [f"line {after}", "new"])))
    assert shown == (["  change near it:", f"    @@ -{after},0 +{after + 1},1 @@", "    +new"] if near
                     else [f"  change near it: {NOT_NEAR}"])


@pytest.mark.checks("github-prs-change/removal")
def test_removal():
    assert change(BASE, edited((50, [])))[1:] == ["    @@ -50,1 +49,0 @@", "    -line 50"]


@pytest.mark.checks("github-prs-change/reversed-range")
def test_reversed_range():
    assert change(BASE, edited((38, ["new"])), line=48, start=52)[1] == "    @@ -38,1 +38,1 @@"


@pytest.mark.parametrize("start, first", [row("start-negative", -90, 1), row("start-zero", 0, 5)])
def test_a_start_below_one(start, first):
    assert built(one(5, start), sides(blob("a"), blob("a"))).threads.items[0].lines == (first, 5)


@pytest.mark.checks("github-prs-change/order")
def test_commented_lines_first_then_the_nearest():
    shown = change(BASE, edited((42, ["a"]), (50, ["b"]), (53, ["c"]), (80, ["d"])))
    assert [ln for ln in shown if "@@" in ln] == [
        "    @@ -50,1 +50,1 @@", "    @@ -53,1 +53,1 @@", "    @@ -42,1 +42,1 @@"]


@pytest.mark.checks("github-prs-change/cap")
def test_cap_counts_the_rest():
    """The commented line's change whole, the nearest cut to what is left."""
    shown = change(BASE, edited((44, [f"a{i}" for i in range(60)]), (50, ["b"])))
    changed = [ln for ln in shown if ln[4:5] in "-+" and "@@" not in ln]
    assert shown[1:4] == ["    @@ -50,1 +109,1 @@", "    -line 50", "    +b"]
    assert shown[4] == "    @@ -44,1 +67,37 @@ 38 of 61 changed lines"
    assert len(changed) == 40 and "    -line 44" in changed
    assert shown[-1] == "    [23 more changed lines near it]"


@pytest.mark.checks("github-prs-change/exactly-at-cap")
def test_exactly_at_the_cap():
    shown = change(BASE, edited((50, [f"a{i}" for i in range(39)])))
    assert len(shown) == 2 + 40 and shown[-1] == "    +a38"


@pytest.mark.checks("github-prs-change/cap-filled-then-more")
def test_edit_after_a_filled_cap_is_only_counted():
    shown = change(BASE, edited((50, [f"a{i}" for i in range(39)]), (55, ["later"])))
    assert [ln for ln in shown if "@@" in ln] == ["    @@ -50,1 +50,39 @@"]
    assert shown[-1] == "    [2 more changed lines near it]"


@pytest.mark.checks("github-prs-change/large-block")
def test_large_block_is_cut_around_the_comment():
    """Both sides of a rewritten file, with the lines' true numbers."""
    new = text_of(f"new {i}" for i in range(1, 101))
    shown = change(BASE, new)
    assert shown[1] == "    @@ -40,20 +40,20 @@ 40 of 200 changed lines"
    assert "    -line 50" in shown and "    +new 50" in shown
    assert shown[-1] == "    [160 more changed lines near it]"


@pytest.mark.parametrize("line, header", [row("large-block-start", 1, "-1,20 +1,20"), row("large-block-end", 100, "-81,20 +81,20")])
def test_large_block_edges(line, header):
    assert change(BASE, text_of(f"new {i}" for i in range(1, 101)), line)[1] == f"    @@ {header} @@ 40 of 200 changed lines"


@pytest.mark.checks("github-prs-change/long-line")
def test_long_line():
    shown = change(BASE, edited((50, ["x" * 200]), (51, ["y" * 203])))
    assert "    +" + "x" * 200 in shown and "    +" + "y" * 200 + " [3 characters cut]" in shown


@pytest.mark.parametrize("old, new", [
    row("same", BASE, BASE), row("crlf-same", BASE, BASE.replace("\n", "\r\n")),
    row("last-newline-same", BASE, BASE[:-1]), row("empty-same", "", "")])
def test_unchanged(old, new):
    assert change(old, new) == ["  change near it: none (file unchanged)"]


@pytest.mark.checks("github-prs-change/crlf")
def test_crlf():
    new = edited((50, ["new"]))
    assert change(BASE.replace("\n", "\r\n"), new) == change(BASE, new) == [
        "  change near it:", "    @@ -50,1 +50,1 @@", "    -line 50", "    +new"]


@pytest.mark.checks("github-prs-change/line-numbers")
def test_only_a_newline_ends_a_line():
    old = "a\x0cb\u2028c\n" * 50
    assert change(old, old + "new\n") == ["  change near it:", "    @@ -50,0 +51,1 @@", "    +new"]


@pytest.mark.checks("github-prs-change/no-autojunk")
def test_common_lines_are_compared():
    """Over 200 lines with one line on every other row, which difflib's
    default leaves out of the comparison."""
    old = [x for i in range(150) for x in (f"call({i})", "}")]
    new = [*old[:100], "}", "}", *old[100:]]
    shown = change(text_of(old), text_of(new), line=100)
    assert [ln for ln in shown if ln.startswith(("    -", "    +"))] == ["    +}", "    +}"]


# --- a costly comparison ------------------------------------------------------------------------

def matcher_calls(monkeypatch):
    """The `autojunk` of every comparison made from here on."""
    calls, real = [], record_change.BoundedMatcher

    def matcher(old, new, autojunk, steps_max):
        calls.append(autojunk)
        return real(old, new, autojunk, steps_max)

    monkeypatch.setattr(record_change, "BoundedMatcher", matcher)
    return calls


def compared(old, new):
    pair = (text_of(old), text_of(new))
    return record_change.compare_all([pair])[pair]


def lock_file(records, version):
    """Seven lines a record, three of them the same in every record."""
    return [x for i in range(records)
            for x in (f"[package {i}]", f"version {i}.{version}", f"url {i}", "a", "b", "}", f"hash {i}")]


def blank_heavy(n):
    return ["" if i % 10 in (3, 6, 9) else f"line {i}" for i in range(n)]


OLD_BLANK = blank_heavy(10_000)
COSTLY = {"lock-file": (lock_file(1400, 1), lock_file(1400, 2), 2),
          "blank-lines": (OLD_BLANK, [f"new {i}" if i % 50 == 1 else x for i, x in enumerate(OLD_BLANK)], 5002)}


@pytest.mark.parametrize("old, new, line", [row("costly-" + n, *v) for n, v in COSTLY.items()])
def test_costly_comparison_takes_the_shortcut(monkeypatch, old, new, line):
    """And still finds each changed line, no other."""
    calls = matcher_calls(monkeypatch)
    found = compared(old, new)
    assert calls == [False, True] and found.rough
    changed = [i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b]
    assert found.edits == [(range(i, i + 1), range(i, i + 1)) for i in changed]
    near = record_change.change_near(found, (line, line), str)
    assert (near.blocks[0].old_at, near.blocks[0].removed, near.blocks[0].added) == (
        line, (old[line - 1],), (new[line - 1],))


@pytest.mark.checks("github-prs-change/costly-ordinary")
def test_ordinary_long_file_needs_no_shortcut(monkeypatch):
    calls = matcher_calls(monkeypatch)
    old = [("", "    }", "        return x")[i % 9 // 3] if i % 3 == 0 else f"line {i}" for i in range(6_000)]
    new = ["new" if i % 100 == 20 else x for i, x in enumerate(old)]
    assert len(compared(old, new).edits) == 60 and calls == [False]


@pytest.mark.checks("github-prs-change/equal-texts")
def test_equal_texts_need_no_matcher(monkeypatch):
    calls = matcher_calls(monkeypatch)
    assert change(BASE, BASE.replace("\n", "\r\n")) == ["  change near it: none (file unchanged)"] and calls == []


@pytest.mark.checks("github-prs-change/roughly")
def test_the_shortcut_is_named(monkeypatch):
    new = edited((50, ["new"]))
    assert change(BASE, new)[0] == "  change near it:"
    monkeypatch.setattr(record_change, "STEPS_MAX", 0)
    assert change(BASE, new)[0] == "  change near it (roughly compared):"
    assert change(BASE, edited((90, ["new"]))) == [f"  change near it: {NOT_NEAR}"]


@pytest.mark.checks("github-prs-change/budget-of-all")
def test_one_budget_in_thread_order(monkeypatch):
    """The first two threads' files use up the steps; an unchanged one needs none."""
    texts = [(f"{n}\n{BASE}", f"{n}\n" + edited((50, ["new"]))) for n in range(4)]
    texts[2] = (BASE, BASE)
    whole = record_change.BoundedMatcher(*map(record_change.file_lines, texts[0]), False, 10**9)
    whole.get_opcodes()
    monkeypatch.setattr(record_change, "ALL_STEPS_MAX", 2 * (10**9 - whole.steps_left))
    paths = [f"{n}.py" for n in range(4)]
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "?", line=51), path=x) for x in paths]))
    blobs = {k: v for x, (old, new) in zip(paths, texts, strict=True)
             for k, v in sides(blob(old), blob(new), x).items()}
    notes = [t.change.note for t in built(p, blobs).threads.items]
    assert notes == ["", "", record_change.UNCHANGED, "not compared (binary or too large)"]


@pytest.mark.checks("github-prs-change/too-costly")
def test_too_costly_is_not_compared(monkeypatch):
    """A hundred lines, each under difflib's 1% for a common one."""
    old = [f"w{i * 7919 % 100}" for i in range(10_000)]
    new = [f"new {i}" if i % 20 == 0 else x for i, x in enumerate(old)]
    calls = matcher_calls(monkeypatch)
    assert change(text_of(old), text_of(new)) == ["  change near it: not compared (binary or too large)"]
    assert calls == [False, True]


@pytest.mark.parametrize("spare, gave_up", [row("budget-enough", 0, False), row("budget-short", -1, True)])
def test_the_budget_is_exact(spare, gave_up):
    old, new = ["a", "x", "a"], ["a", "y", "a"]
    enough = 100
    whole = record_change.BoundedMatcher(old, new, False, enough)
    whole.get_opcodes()
    bounded = record_change.BoundedMatcher(old, new, False, enough - whole.steps_left + spare)
    bounded.get_opcodes()
    assert bounded.gave_up is gave_up


# --- not compared ------------------------------------------------------------------------------

LONG = "x\n" * 10_001


@pytest.mark.parametrize("p, old, new, why", [
    row("no-commit", one(oid=None), None, None, "commit gone"),
    row("no-file-at-commit", one(), None, blob("a"), "commit gone"),
    row("folder-at-commit", one(), {}, blob("a"), "commit gone"),
    row("gone-on-both-sides", one(), None, None, "commit gone"),
    row("gone-at-head", one(), blob("a"), None, "file gone or renamed at the head"),
    row("folder-at-head", one(), blob("a"), {}, "file gone or renamed at the head"),
    row("binary", one(), blob("a"), blob(None), "binary or too large"),
    row("binary-before", one(), blob(None), blob("a"), "binary or too large"),
    row("truncated", one(), blob("a", truncated=True), blob("a"), "binary or too large"),
    row("too-long", one(), blob("a"), blob(LONG), "binary or too large"),
    row("whole-file", one(line=None), None, None, "comment on the whole file"),
    row("line-zero", one(line=0), None, None, "comment on the whole file"),
    row("line-negative", one(line=-1, start=-3), None, None, "comment on the whole file"),
    row("removed-line", one(diffSide="LEFT"), None, None, "comment on a removed line")])
def test_not_compared(p, old, new, why):
    assert f"\n  change near it: not compared ({why})\n" in printed(p, sides(old, new))


@pytest.mark.checks("github-prs-change/longest-file")
def test_longest_file_compared():
    at_most = text_of(numbered(10_000))
    assert change(at_most, at_most) == ["  change near it: none (file unchanged)"]


@pytest.mark.parametrize("p", [row("exprs-no-commit", one(oid=None)), row("exprs-whole-file", one(line=None)),
                               row("exprs-removed-line", one(diffSide="LEFT"))])
def test_no_text_needed(p):
    """No blob is read for a thread that can't be compared anyway."""
    assert record.blob_exprs(p, None) == [] and built(p, {}).threads.items


@pytest.mark.checks("github-prs-change/unanswered-expression")
def test_missing_blob_is_an_error():
    with pytest.raises(KeyError):
        built(one(), {})


@pytest.mark.checks("github-prs-change/compared-once")
def test_each_pair_compared_once(monkeypatch):
    calls = matcher_calls(monkeypatch)
    other = "b" * 40
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "a", line=50)), thread(line_comment(REV, "b", line=51)),
                                  thread(line_comment(REV, "c", line=50, oid=other))]))
    exprs = [f"{OID}:{PATH}", f"{HEAD}:{PATH}", f"{other}:{PATH}"]
    assert record.blob_exprs(p, None) == exprs
    new = edited((50, ["new"]))
    text = record_view.render(built(p, dict(zip(exprs, (blob(BASE), blob(new), blob("other\n")), strict=True))))
    assert calls == [False] * 2 and text.count("    @@ -50,1 +50,1 @@") == 2
