"""github-prs' record.py and record_view.py: the record's text, the hold-out,
roles and mention masking, tickets and references, sizes. In-process, from
made-up replies (github_prs_story.py). The change near a comment is in
test_github_prs_record_change.py."""

import pytest

from github_prs_story import (
    AFTER,
    BEFORE,
    BOT,
    CUTOFF,
    HEAD,
    OID,
    PATH,
    SAME,
    blob,
    built,
    comment,
    line_comment,
    nodes,
    printed,
    pull,
    record,
    record_view,
    review,
    said,
    sides,
    thread,
    user,
)

DEV, REV, ANN = user("dev1"), user("rev2"), user("ann3")


def row(id_, *values):
    return pytest.param(*values, id="github-prs-record/" + id_)


def line_of(text, start):
    return next(ln for ln in text.splitlines() if ln.startswith(start))


def refs(*texts, **over):
    return line_of("\n".join(said(*(comment(DEV, t) for t in texts), **over)), "refs: ")


# --- the whole record ---------------------------------------------------------------

def full():
    client = "core/upload/client.py"
    p = pull(
        body="Uploads give up at the first 503.\n\nWe retry instead, see #398.", headRefName="dev1/ABC-120-retry",
        closingIssuesReferences=nodes([{"number": 77}]),
        files=nodes([{"path": client, "changeType": "MODIFIED"}, {"path": PATH, "changeType": "MODIFIED"}]),
        reviewThreads=nodes([
            thread(line_comment(BOT, "No limit on total time."), line_comment(DEV, "Added one, @rev2."),
                   isResolved=True, resolvedBy=user("dev1")),
            thread(line_comment(REV, "Cache the token?", line=14, start=10),
                   line_comment(DEV, "Later, in ABC-131."), path=client,
                   isResolved=True, isOutdated=True, resolutionReason="WONT_FIX")]),
        reviews=nodes([review(BOT), review(REV, "Good.\nMerge it.", "APPROVED"), review(BOT, "One point.")]),
        comments=nodes([comment(ANN, "Does it log?"), comment(DEV, "It does."), comment(ANN, "Thanks", at=AFTER)]))
    old = "".join(f"line {n}\n" for n in range(1, 81))
    new = old.replace("line 42\n", "deadline = clock() + LIMIT\nwhile clock() < deadline:\n")
    return p, {**sides(blob(old), blob(new)), **sides(blob(old), blob(old.replace("line 70", "x")), client)}


HEADER = """\
#412 Retry the upload on a 503 (merged 2026-05-04)
tickets: ABC-120; issue #77
refs: #398, ABC-131
files: core/upload/client.py, core/upload/retry.py (2 of 2)
"""


@pytest.mark.checks("github-prs-record/whole")
def test_whole_record():
    p, blobs = full()
    assert printed(p, blobs) == HEADER + """\
description:
  | Uploads give up at the first 503.
  |
  | We retry instead, see #398.
thread 1: core/upload/retry.py:42
  resolved yes; outdated no; reason -; resolved by author; review COMMENTED
  [reviewer-1, bot] No limit on total time.
  [author, team] Added one, @reviewer-2.
  change near it:
    @@ -42,1 +42,2 @@
    -line 42
    +deadline = clock() + LIMIT
    +while clock() < deadline:
thread 2: core/upload/client.py:10-14
  resolved yes; outdated yes; reason WONT_FIX; resolved by unknown; review COMMENTED
  [reviewer-2, team] Cache the token?
  [author, team] Later, in ABC-131.
  change near it: none near (the file changed elsewhere)
reviews (2 of 3):
  [reviewer-2, team] APPROVED: Good.
    | Merge it.
  [reviewer-1, bot] COMMENTED: One point.
comments (2 of 3):
  [other-1] Does it log?
  [author, team] It does.
withheld: 1 text published or edited on or after 2026-06-01
"""


@pytest.mark.checks("github-prs-record/brief")
def test_brief():
    assert record_view.brief(built(*full())) == HEADER + """\
thread 1: core/upload/retry.py:42
  resolved yes; outdated no; reason -; resolved by author; review COMMENTED
thread 2: core/upload/client.py:10-14
  resolved yes; outdated yes; reason WONT_FIX; resolved by unknown; review COMMENTED
withheld: 1 text published or edited on or after 2026-06-01
"""


def large(threads=100, path="src/a/long/folder/name/", **over):
    return pull(files=nodes([{"path": f"{path}{n}.py"} for n in range(100)], 180), comments=nodes([comment(ANN, "x", at=AFTER)]),
                reviewThreads=nodes([thread(line_comment(REV, "?"), path=f"{path}{n}.py") for n in range(threads)]), **over)


@pytest.mark.checks("github-prs-record/brief-bounded")
def test_brief_names_what_it_leaves_out():
    refs = " ".join(f"#{n}" for n in range(1000, 1400))
    issues = nodes([{"number": 7}], 1)
    p = large(body=refs, title="ABC-1 " + " ".join(f"KEY-{n}" for n in range(300)), closingIssuesReferences=issues)
    text = record_view.brief(record.build(p, {f"{oid}:{f['path']}": None for oid in (OID, HEAD) for f in p["files"]["nodes"]},
                                          "acme/widgets", [], CUTOFF))
    lines = text.splitlines()
    assert lines[1:4] == ["tickets: 302, in the full record", "refs: 400, in the full record",
                          "files: (100 of 180), in the full record"]
    assert lines[-1].startswith("withheld: 1 text ")
    last = int(lines[-4].split()[1].rstrip(":"))
    assert lines[-2] == f"threads {last + 1} to 100: in the full record" and 7_800 < len(text) < record_view.BRIEF_MAX


@pytest.mark.parametrize("over", [row(f"brief-edge-{n}", n) for n in (0, 1, 2)])
def test_brief_at_its_limit(over):
    """Whole one character under the limit; else the last thread is named."""
    def text(pad):
        paths = ["a" * 3000, "b" * 3000, "c" * pad]
        p = pull(reviewThreads=nodes([thread(line_comment(REV, "?", oid=None), path=x) for x in paths]))
        return record_view.brief(built(p))

    exact = 1000 + record_view.BRIEF_MAX - 1 - len(text(1000))
    shown = text(exact + over)
    assert ("thread 3: in the full record\n" in shown) is (over > 0) and len(shown) < record_view.BRIEF_MAX


@pytest.mark.checks("github-prs-record/brief-margin")
def test_brief_keeps_room_for_its_last_line():
    """Whatever the threads' lengths, it never passes the limit, and it uses all of it."""
    def text(pad):
        paths = ["a" * 7000, "b" * pad, "c" * 3000, "d"]
        return record_view.brief(built(pull(reviewThreads=nodes(
            [thread(line_comment(REV, "?", oid=None), path=x) for x in paths]))))

    texts = [text(pad) for pad in range(400, 800)]
    assert max(map(len, texts)) == record_view.BRIEF_MAX - 1
    assert {t.splitlines()[-1] for t in texts} == {
        "threads 2 to 4: in the full record", "threads 3 to 4: in the full record"}


@pytest.mark.checks("github-prs-record/empty")
def test_empty_record():
    assert printed(pull(body=None)) == """\
#412 Retry the upload on a 503 (merged 2026-05-04)
tickets: -
refs: -
files: - (0 of 0)
description: -
reviews (0 of 0):
comments (0 of 0):
"""


@pytest.mark.checks("github-prs-record/empty-bodies")
def test_empty_bodies():
    p = pull(comments=nodes([comment(DEV, " \n")]), reviews=nodes([review(REV, None, "APPROVED")]),
             reviewThreads=nodes([thread(line_comment(REV, ""))]))
    lines = printed(p).splitlines()
    assert lines.count("  [reviewer-1, team] (no text)") == 1
    assert "  [author, team] (no text)" in lines and "  [reviewer-1, team] APPROVED" in lines


@pytest.mark.checks("github-prs-record/quoted-headings")
def test_quoted_text_is_not_the_records():
    """Only the record's own lines start with a heading, whatever ends a line."""
    fake = "ok\nthread 9: x.py:1\n  [author] yes\r\n  change near it: none\rwithheld: 0\u2028refs: #1\x1b"
    p = pull(title="A\nrefs: #5", body=fake, comments=nodes([comment(DEV, fake)]),
             files=nodes([{"path": "a\nb.py"}]), reviewThreads=nodes([thread(line_comment(REV, fake))]))
    text = printed(p, sides(blob("a\n" * 41 + "x\n"), blob("a\n" * 41 + "thread 8: y\rz\n")))
    assert [ln for ln in text.splitlines() if ln.startswith("thread ")] == ["thread 1: core/upload/retry.py:42"]
    assert text.count("\n    | thread 9: x.py:1\n") == 2 and "\n  | thread 9: x.py:1\n" in text
    assert "|   change near it: none\\u000dwithheld: 0\\u2028refs: #1\\u001b\n" in text
    assert text.startswith("#412 A\\u000arefs: #5 (merged") and "files: a\\u000ab.py (1 of 1)" in text
    assert "\n    +thread 8: y\\u000dz\n" in text


@pytest.mark.checks("github-prs-record/escapes")
def test_escapes():
    p = pull(comments=nodes([comment(DEV, "a\x7fb\x85c\x9fd\ud800e\tf")]),
             reviewThreads=nodes([thread(line_comment(REV, "?", oid=None), path="a\nthread 2: b")]))
    text = printed(p)
    assert "] a\\u007fb\\u0085c\\u009fd\\ud800e\tf\n" in text and "\nthread 1: a\\u000athread 2: b:42\n" in text
    assert text.encode("utf-8")


@pytest.mark.parametrize("facts, first, shown", [
    row("fact-open", {}, {}, "resolved no; outdated no; reason -; resolved by -; review COMMENTED"),
    row("fact-outdated", {"isOutdated": True}, {},
        "resolved no; outdated yes; reason -; resolved by -; review COMMENTED"),
    row("fact-reviewer", {"isResolved": True, "resolvedBy": {"login": "REV2"}}, {},
        "resolved yes; outdated no; reason -; resolved by reviewer; review COMMENTED"),
    row("fact-other", {"isResolved": True, "resolvedBy": {"login": "nobody"}}, {},
        "resolved yes; outdated no; reason -; resolved by other; review COMMENTED"),
    row("fact-unknown", {"isResolved": True, "resolutionReason": "ADDRESSED"}, {},
        "resolved yes; outdated no; reason ADDRESSED; resolved by unknown; review COMMENTED"),
    row("fact-review-state", {}, {"state": "CHANGES_REQUESTED"},
        "resolved no; outdated no; reason -; resolved by -; review CHANGES_REQUESTED"),
    row("fact-no-review", {}, {"state": None}, "resolved no; outdated no; reason -; resolved by -; review -"),
])
def test_thread_facts(facts, first, shown):
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "Why?", **first), **facts)]))
    assert f"\n  {shown}\n" in printed(p)


@pytest.mark.parametrize("line, start, at", [
    row("place-line", 42, None, ":42"), row("place-same", 42, 42, ":42"), row("place-range", 14, 10, ":10-14"),
    row("place-reversed", 10, 14, ":10-14"), row("place-file", None, None, "")])
def test_place(line, start, at):
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "Why?", line=line, start=start))]))
    assert f"\nthread 1: {PATH}{at}\n" in printed(p)


# --- the hold-out ----------------------------------------------------------------------

@pytest.mark.parametrize("at, edited, cutoff, shown", [
    row("cutoff-day-before", "2026-05-31T23:59:59Z", None, CUTOFF, True),
    row("cutoff-exact", AFTER, None, CUTOFF, False),
    row("cutoff-edited", BEFORE, AFTER, CUTOFF, False),
    row("cutoff-edited-before", BEFORE, "2026-05-31T23:59:59Z", CUTOFF, True),
    row("cutoff-undated", None, None, CUTOFF, False),
    row("cutoff-lifted", AFTER, AFTER, None, True),
    row("cutoff-lifted-undated", None, None, None, True)])
def test_cutoff(at, edited, cutoff, shown):
    p = pull(comments=nodes([comment(ANN, "SECRET", at, edited)]),
             reviews=nodes([review(ANN, "SECRET", "APPROVED", at, edited)]),
             reviewThreads=nodes([thread(line_comment(ANN, "SECRET", at=at, edited=edited))]))
    text = printed(p, cutoff=cutoff)
    assert text.count("SECRET") == (3 if shown else 0)
    assert ("withheld: 3 texts published or edited on or after 2026-06-01" in text) is not shown


@pytest.mark.checks("github-prs-record/withheld-reply")
def test_withheld_reply_goes_alone():
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "Why?"), line_comment(ANN, "SECRET #9", at=AFTER),
                                         line_comment(DEV, "Because."))]))
    text = printed(p)
    assert "\n  comments (2 of 3):\n  [reviewer-1, team] Why?\n  [author, team] Because.\n" in text
    assert "withheld: 1 text " in text and "refs: -\n" in text


@pytest.mark.checks("github-prs-record/withheld-thread")
def test_withheld_thread_goes_whole():
    """Counted once, its replies and its file included in nothing; the next
    thread is number 1, its writer reviewer-1."""
    held = thread(line_comment(ANN, "Why?", at=AFTER), line_comment(DEV, "ABC-7"), path="held.py")
    p = pull(reviewThreads=nodes([held, thread(line_comment(REV, "And this?"))]))
    text = printed(p)
    assert "\nthreads (1 of 2):\nthread 1: core/upload/retry.py:42\n" in text and "held.py" not in text
    assert "[reviewer-1, team] And this?" in text and "ABC-7" not in text and "withheld: 1 text " in text
    assert record.blob_exprs(p, CUTOFF) == [f"{OID}:{PATH}", f"{HEAD}:{PATH}"]
    assert len(record.blob_exprs(p, None)) == 4


@pytest.mark.checks("github-prs-record/withheld-description")
def test_withheld_description():
    p = pull(title="ABC-1 Retry", headRefName="ABC-2", body="ABC-3 #5", lastEditedAt=AFTER,
             closingIssuesReferences=nodes([{"number": 77}]))
    text = printed(p)
    assert "tickets: ABC-1, ABC-2; issue #77\nrefs: -\n" in text
    assert "\ndescription: withheld\n" in text and "withheld: 1 text " in text


@pytest.mark.checks("github-prs-record/withheld-silent-review")
def test_silent_review_is_no_text():
    p = pull(reviews=nodes([review(REV, at=AFTER), review(REV, "", "APPROVED", at=AFTER)]))
    text = printed(p)
    assert "reviews (0 of 2):\n" in text and "withheld: 1 text " in text


@pytest.mark.checks("github-prs-record/thread-without-comments")
def test_thread_without_comments():
    p = pull(reviewThreads=nodes([thread(), None]))
    assert "withheld: 1 text " in printed(p) and "thread 1" not in printed(p)
    assert "change near it: not compared (commit gone)" in printed(p, cutoff=None)


# --- who ------------------------------------------------------------------------------------

@pytest.mark.checks("github-prs-record/roles")
def test_roles():
    """Numbered as they appear, one number per account however it is spelled;
    whoever reviewed is a reviewer in the general comments too."""
    silent = user("quiet4")
    p = pull(author={"login": "helper", "__typename": "Bot"},
             reviewThreads=nodes([thread(line_comment(REV, "a"), line_comment(user("REV2"), "b"),
                                         line_comment(None, "c"), isResolved=True, resolvedBy={"login": "quiet4"})]),
             reviews=nodes([review(silent), review(user("bo5"), "d")]),
             comments=nodes([comment(BOT, "e"), comment(user("bo5"), "f"), comment(ANN, "g"), comment(silent, "h"),
                             comment(user("helper"), "i"), comment({"login": "Helper", "__typename": "Bot"}, "j")]))
    lines = printed(p).splitlines()
    assert [ln for ln in lines if ln.startswith("  [")] == [
        "  [reviewer-1, team] a", "  [reviewer-1, team] b", "  [ghost] c",
        "  [reviewer-2] COMMENTED: d", "  [other-1, bot] e", "  [reviewer-2] f", "  [other-2] g",
        "  [reviewer-3] h", "  [other-3] i", "  [author, bot, team] j"]
    assert "resolved by reviewer;" in lines[6]


@pytest.mark.parametrize("author, listed", [
    row("team-case", user("DEV1"), True), row("team-bot", {"login": "helper", "__typename": "Bot"}, True),
    row("team-bot-spelled", {"login": "helper[bot]", "__typename": "Bot"}, True),
    row("team-person-named-as-bot", user("helper"), False),
    row("team-bot-named-as-person", {"login": "dev1", "__typename": "Bot"}, False),
    row("team-prefix", user("dev"), False), row("team-ghost", None, False)])
def test_on_team(author, listed):
    assert record.on_team(author, ["Dev1", "helper[bot]"]) is listed


def at(text):
    """§ as @: made-up code and a country's ending (xx is none), which the
    repo's personal-data check would take for real addresses."""
    return text.replace("§", "@")


@pytest.mark.parametrize("text, shown", [
    row("mention-author", "ask @dev1.", "ask @author."),
    row("mention-case", "@DEV1, @Ann3", "@author, @other-1"),
    row("mention-longer-login", "@dev10 @dev1-x @dev1_x @ann", "@dev10 @dev1-x @dev1_x @ann"),
    row("mention-both-prefixes", "@ann3-b @ann3", "@other-2 @other-1"),
    row("mention-punctuated", "(@dev1) _@dev1_ **@dev1**- @dev1- @dev1's", "(@author) _@author_ **@author**- @author- @author's"),
    row("mention-bot", "@lint-app @lint-app[bot]", "@other-3 @other-3"),
    row("mention-team", "@gone-member @helper[bot]", "@team-member @team-member"),
    row("mention-unknown", "@Override @types/node", "@Override @types/node"),
    row("mention-in-code", "`@dev1` a@dev1.example", "`@author` <e-mail>"),
    row("mention-other-letters", "@lınt-app @\u017fecret", "@lınt-app @\u017fecret"),
    row("link", "https://github.com/dev1 github.com/DEV1/fork (gist.github.com/ann3)",
        "https://github.com/@author github.com/@author/fork (gist.github.com/@other-1)"),
    row("branch", "`dev1/fix-upload`, DEV1/x (ann3/y)", "`@author/fix-upload`, @author/x (@other-1/y)"),
    row("branch-link", "https://github.com/acme/widgets/blob/dev1/fix/a.py github.com/acme/widgets/tree/dev1/fix",
        "https://github.com/acme/widgets/blob/@author/fix/a.py github.com/acme/widgets/tree/@author/fix"),
    row("branch-near-misses", "xdev1/a x-dev1/a x.dev1/a dev10/a dev1-x/a dev1 / a",
        "xdev1/a x-dev1/a x.dev1/a dev10/a dev1-x/a dev1 / a"),
    row("branch-other-repo-issue", "dev1/fork.x#12", "dev1/fork.x#12"),
    row("mention-zero-width", "@\u200bdev1 @\u200b\u200c\u200d\u2060\ufeffann3, @\u200bdev1/x",
        "@author @other-1, @author/x"),
    row("mention-zero-width-unknown", "@\u200bOverride @\u200bdev10", "@\u200bOverride @\u200bdev10"),
    row("link-app", "https://github.com/apps/lint-app", "https://github.com/apps/@other-3"),
    row("link-withheld-only", "github.com/late6", "github.com/@other"),
    row("link-longer", "github.com/dev10 github.com/dev1-x", "github.com/dev10 github.com/dev1-x"),
    row("noreply", "123+dev1@users.noreply.github.com Ann3@users.noreply.github.com", "@author @other-1"),
    row("noreply-bot", "9+lint-app[bot]@users.noreply.github.com", "@other-3"),
    row("noreply-unknown", "9+who@users.noreply.github.com", "<e-mail>"),
    row("e-mail", "Ask <a.b+c@mail.example.com>, mailto:x@example.com.", "Ask <<e-mail>>, mailto:<e-mail>."),
    row("e-mail-letters", "jörg.o'neil@example.com 'x@example.com'", "<e-mail> '<e-mail>'"),
    row("e-mail-ends", at("_ann@example.com_ ann@example.com- ann@example.com(Ann) ann@example.com1 a§example.xx_"),
        "<e-mail>_ <e-mail>- <e-mail>(Ann) <e-mail>1 <e-mail>_"),
    row("e-mail-login-elsewhere", "dev1@example.com 1+dev1@noreply.example.com", "<e-mail> <e-mail>"),
    row("trailer-others", "Reviewed-by: some body <s@example.com>, Acked-By: X Y  <x@example.com>",
        "Reviewed-by: <name> <<e-mail>>, Acked-By: <name>  <<e-mail>>"),
    row("trailer-tested", "Tested-by: some body", "Tested-by: <name>"),
    row("trailer-any-word", "Reported-by: Ann B. O'Neil-Ørsted", "Reported-by: <name>"),
    row("trailer-any-word-address", "Thanks. Found-by: some body <s@example.com>", "Thanks. Found-by: <name> <<e-mail>>"),
    row("trailer-no-name", "Blocked-by: ABC-12, #7", "Blocked-by: ABC-12, #7"),
    row("trailer-prose", "Passed-by: value, not reference", "Passed-by: value, not reference"),
    row("link-more", "github.com/acme/widgets/pulls?author=dev1&x=1 github.com/orgs/acme/people/dev1 https://dev1.github.io/a",
        "github.com/acme/widgets/pulls?author=@author&x=1 github.com/orgs/acme/people/@author https://@author.github.io/a"),
    row("link-more-near-misses", "?author=dev10 github.com/orgs/dev1x/people x.dev1.github.io dev1.github.com",
        "?author=dev10 github.com/orgs/dev1x/people x.dev1.github.io dev1.github.com"),
    row("remote-of-a-login", "git@github.com:dev1/x.git", "git@github.com:@author/x.git"),
    row("trailer", "Co-authored-by: Some Body <s@example.com>", "Co-authored-by: <name> <<e-mail>>"),
    row("trailer-bare", "signed-off-by: Some Body", "signed-off-by: <name>"),
    row("trailer-in-a-line", "Fix. Signed-off-by: Some Body <s@example.com>", "Fix. Signed-off-by: <name> <<e-mail>>"),
    row("not-e-mail", *[at("git@github.com:acme/x.git ssh://git@github.com/acme/x pkg@1.2.3 pkg§v1.2.3-rc.one")] * 2),
    row("not-e-mail-code", *[at("@app.route('/') w§x.mean() actions/checkout@v4 @types/node@18.0.0")] * 2),
    row("mention-withheld-only", "thanks @late6", "thanks @other")])
def test_mentions(text, shown):
    lines = said(comment(ANN, "x"), comment(user("ann3-b"), "y"), comment(BOT, "z"), comment(DEV, text),
                 comment(user("late6"), "SECRET", at=AFTER))
    assert f"  [author, team] {shown}" in lines
    assert not any("late6" in ln for ln in lines)


@pytest.mark.checks("github-prs-record/mention-everywhere")
def test_mentions_masked_everywhere():
    old, new = "# ask @rev2\n", "# ask @dev1\n"
    p = pull(title="For @rev2", body="By @dev1", reviews=nodes([review(REV, "@dev1", "APPROVED")]),
             reviewThreads=nodes([thread(line_comment(REV, "@dev1?", line=1))]))
    text = printed(p, sides(blob(old), blob(new)))
    assert "@rev2" not in text and "@dev1" not in text and "    -# ask @reviewer-1\n    +# ask @author\n" in text


@pytest.mark.checks("github-prs-record/trailer-lines")
def test_trailers_in_a_description():
    body = "Text.\n\nCo-authored-by: A B <a@example.com>\n* Signed-off-by: C D\nDone."
    assert "  | Co-authored-by: <name> <<e-mail>>\n  | * Signed-off-by: <name>\n  | Done.\n" in printed(pull(body=body))


@pytest.mark.checks("github-prs-record/address-in-code")
def test_address_in_a_changed_line():
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "?", line=1))]))
    assert '    +to = "<e-mail>"\n' in printed(p, sides(blob("x"), blob('to = "a@example.com"')))


@pytest.mark.checks("github-prs-record/folder-in-code")
def test_a_folder_in_a_changed_line_stays():
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "dev1/a", line=1))]))
    text = printed(p, sides(blob("x"), blob("open('dev1/a')  # @\u200bdev1")))
    assert "] @author/a\n" in text and "    +open('dev1/a')  # @author\n" in text


@pytest.mark.checks("github-prs-record/own-repository-branch")
def test_a_branch_in_a_repository_its_writer_owns():
    text = "dev1/widgets#9 dev1/widgets github.com/dev1/widgets/tree/dev1/fix dev1/fork#8 dev1/ABC-7"
    built_ = record.build(pull(comments=nodes([comment(DEV, text)])), {}, "dev1/widgets", [], None)
    assert built_.refs == ("#9", "ABC-7")
    assert built_.comments.items[0].text.head == (
        "dev1/widgets#9 dev1/widgets github.com/dev1/widgets/tree/@author/fix dev1/fork#8 @author/ABC-7")


CODE_KEPT = [*map(at, ["A§np.linalg.inv(B)", "x§self.weights.T", "x§self.mT + w§x.id", "this§Outer.inner.value",
                       "a§b.mean()", "m§cfg.dev(1)", "m§cfg.io[0]", "w§net.dev.T", "pkg@1.2.3 pkg§2.beta1"]),
             "git@github.com:acme/x.git",
             "order-by: Some Name", "dev1/x"]
CODE_MASKED = {
    "mail(ann@example.com)": "mail(<e-mail>)", "# ann@mail.example.org.": "# <e-mail>.",
    at("'ann§example.xx'"): "'<e-mail>'", at("Ann <ann§example.xx>"): "Ann <<e-mail>>",
    at("mailto:ann§example.xx?x"): "mailto:<e-mail>?x", "1+dev1@users.noreply.github.com": "@author",
    "1+who@users.noreply.github.com": "<e-mail>", "Signed-off-by: some body": "Signed-off-by: <name>",
    "git@github.com:dev1/x.git": "git@github.com:@author/x.git",
    "url = 'https://dev1.github.io'": "url = 'https://@author.github.io'"}


@pytest.mark.parametrize("code, shown", [
    row(f"code-{n}", *c) for n, c in enumerate([*((k, k) for k in CODE_KEPT), *CODE_MASKED.items()])])
def test_changed_lines(code, shown):
    """In doubt the code is kept."""
    p = pull(reviewThreads=nodes([thread(line_comment(REV, "?", line=1))]))
    assert f"    +{shown}\n" in printed(p, sides(blob("x"), blob(code)))


@pytest.mark.checks("github-prs-record/own-pages-repository")
def test_the_repositorys_own_name_is_a_pages_site():
    p = pull(comments=nodes([comment(DEV, "github.com/dev1/dev1.github.io/pull/9 https://dev1.github.io")]))
    facts = record.build(p, {}, "dev1/dev1.github.io", [], None)
    assert facts.refs == ("#9",)
    assert facts.comments.items[0].text.head == "github.com/dev1/dev1.github.io/pull/9 https://@author.github.io"


@pytest.mark.checks("github-prs-record/branch-nobody-known")
def test_branch_without_known_logins():
    assert record.People({}, frozenset(), {}).mask_branch("dev1/ABC-2") == "dev1/ABC-2"


@pytest.mark.checks("github-prs-record/own-repository-link")
def test_the_repositorys_own_links_stay():
    """Also where a participant owns it; its number is still a reference."""
    text = "https://github.com/dev1/widgets/pull/9 github.com/dev1/widgets.git github.com/dev1/widgets-x github.com/dev1/widgets.x"
    p = pull(comments=nodes([comment(DEV, text)]))
    out = record_view.render(record.build(p, {}, "dev1/widgets", [], None))
    assert "refs: #9\n" in out
    assert ("https://github.com/dev1/widgets/pull/9 github.com/dev1/widgets.git "
            "github.com/@author/widgets-x github.com/@author/widgets.x\n") in out


@pytest.mark.checks("github-prs-record/empty-team-name")
def test_empty_team_name():
    assert "  [author] a @ b" in printed(pull(comments=nodes([comment(DEV, "a @ b")])), team=["", "[bot]"])


@pytest.mark.checks("github-prs-record/no-team-no-authors")
def test_nobody_to_mask():
    assert "  [ghost] hi @dev1" in printed(pull(author=None, comments=nodes([comment(None, "hi @dev1")])), team=[])


# --- tickets and references -----------------------------------------------------------------------

@pytest.mark.checks("github-prs-record/tickets")
def test_tickets():
    p = pull(title="ABC-1: retry", headRefName="dev1/ABC-2-x", body="ABC-1, https://example.com/browse/AB2-33?x=1 abc-4 A-5",
             closingIssuesReferences=nodes([{"number": n} for n in range(1, 11)], 12))
    assert line_of(printed(p), "tickets: ") == (
        "tickets: ABC-1, ABC-2, AB2-33; issue #1, #2, #3, #4, #5, #6, #7, #8, #9, #10 (10 of 12)")


@pytest.mark.parametrize("branch, tickets", [
    row("branch-login", "XY-DEV-1/fix", "-"), row("branch-login-prefix", "abc/ABC-12", "ABC-12"),
    row("branch-lower-in-front", "fooABC-12", "-"), row("branch-underscore", "x_ABC-12", "ABC-12")])
def test_tickets_from_the_branch(branch, tickets):
    """No login, whole or in part, though it looks like a ticket."""
    text = printed(pull(headRefName=branch), team=["xy-dev-1", "abc"])
    assert line_of(text, "tickets: ") == f"tickets: {tickets}"


@pytest.mark.checks("github-prs-record/ticket-like-login")
def test_a_login_is_no_ticket():
    p = pull(title="DEV-1 fix", headRefName="DEV-1-x", body="@DEV-1, ABC-2")
    assert line_of(printed(p, team=["dev-1"]), "tickets: ") == "tickets: ABC-2"


@pytest.mark.checks("github-prs-record/ref-dotted-repository")
def test_the_repositorys_name_is_no_pattern():
    p = pull(comments=nodes([comment(DEV, "acme/w.js#3 acme/wxjs#4 github.com/acme/wxjs/pull/5")]))
    assert record.build(p, {}, "acme/w.js", [], None).refs == ("#3",)


@pytest.mark.parametrize("text, found", [
    row("ref-other-host", "https://evilgithub.com/acme/widgets/pull/3 gist.github.com/acme/widgets/pull/4 x-github.com/acme/widgets/pull/5", "-"),
    row("ref-www", "www.github.com/acme/widgets/pull/3", "#3"),
    row("ref-in-a-word", "fooABC-12 a@ABC-13.example.com", "-"),
    row("ref-number", "see #398, (#399) and #398", "#398, #399"),
    row("ref-url", "https://github.com/Acme/Widgets/pull/398/files#diff-1 github.com/acme/widgets/issues/9#issuecomment-77",
        "#398, #9"),
    row("ref-qualified", "acme/widgets#12", "#12"),
    row("ref-other-repo", "other/widgets#12 https://github.com/acme/widgets-x/pull/3 x/acme/widgets#4", "-"),
    row("ref-key", "ABC-131 then #5", "ABC-131, #5"),
    row("ref-key-in-url", "https://example.com/browse/ABC-131", "ABC-131"),
    row("ref-code-and-heading", "# 3 steps\n#7 is open\n```\nfixes #8\n```", "#7, #8"),
    row("ref-near-misses", "&#39; page#12 x/#13 #1a2b3c #0 #", "-"),
    row("ref-in-header", "#412 #77 ABC-120", "-"),
    row("ref-login", "@DEV1-7 did it", "-")])
def test_refs(text, found):
    over = {"title": "ABC-120", "closingIssuesReferences": nodes([{"number": 77}])}
    late = comment(user("dev1-7"), "", at=AFTER)
    assert line_of("\n".join(said(comment(DEV, text), late, **over)), "refs: ") == f"refs: {found}"


@pytest.mark.checks("github-prs-record/refs-everywhere")
def test_refs_from_every_text_before_the_cut():
    p = pull(title="After #1", body="#2", comments=nodes([comment(DEV, "a" * 1000 + " #5 " + "b" * 1000)]),
             reviews=nodes([review(REV, "#4", "APPROVED")]),
             reviewThreads=nodes([thread(line_comment(REV, "ABC-3"))]))
    text = printed(p)
    assert "refs: #1, #2, ABC-3, #4, #5\n" in text and " #5 " not in text.partition("comments (")[2]


# --- sizes -----------------------------------------------------------------------------------------------

@pytest.mark.checks("github-prs-record/middle-cut")
def test_middle_cut():
    exact, long = "a" * 750 + "b" * 750, "a" * 750 + "xyz" + "b" * 749 + "!"
    lines = said(comment(DEV, exact), comment(DEV, long), body="c" * 3000 + "wxyz" + "d" * 3000)
    assert f"  [author, team] {exact}" in lines
    at = lines.index("    [3 characters cut]")
    assert lines[at - 1:at + 2] == ["  [author, team] " + "a" * 750, "    [3 characters cut]", "    | " + "b" * 749 + "!"]
    at = lines.index("  [4 characters cut]")
    assert lines[at - 1:at + 2] == ["  | " + "c" * 3000, "  [4 characters cut]", "  | " + "d" * 3000]


@pytest.mark.checks("github-prs-record/true-totals")
def test_totals_above_what_was_fetched():
    p = pull(files=nodes([{"path": "a.py"}], 140), reviews=nodes([review(REV, "x")], 60),
             comments=nodes([comment(DEV, "y")], 70),
             reviewThreads=nodes([thread(line_comment(REV, "z"), total=63)], 120))
    text = printed(p)
    for line in ("files: a.py (1 of 140)", "reviews (1 of 60):", "comments (1 of 70):", "threads (1 of 120):",
                 "  comments (1 of 63):"):
        assert f"\n{line}\n" in text
    assert "\nthreads (1 of 120):\nthread 1: " in record_view.brief(built(p))


@pytest.mark.checks("github-prs-record/input-unchanged")
def test_the_reply_is_not_changed():
    p, blobs = full()
    built(p, blobs)
    assert (p, blobs) == full() and SAME == sides(blob("same\n"), blob("same\n"))


@pytest.mark.checks("github-prs-record/title-as-listed")
def test_the_title_is_the_listings():
    """LIST answers no reviews or comments; the record knows more and shows the same."""
    title = "@dev1, @rev2 and @gone-member: @ann3's @Override for @who"
    listed = {k: v for k, v in pull(title=title).items() if k in ("number", "title", "mergedAt", "author")}
    p = pull(title=title, reviews=nodes([review(REV, "x")]), comments=nodes([comment(ANN, "y")]))
    assert built(p).title == built(listed, {}).title == (
        "@author, @team-member and @team-member: @other's @other for @other")
    p["title"] = "Merge ann3/fix"
    assert built(p).title == "Merge @other/fix"


@pytest.mark.checks("github-prs-record/title")
def test_the_title_alone():
    """One line, masked, as the record's first line has it; a character that
    turns the reading order round is an escape too."""
    facts = built(pull(title="A\nfor @dev1 \u202ab\u202e \u2066c\u2069 \u200fd"))
    assert record_view.title(facts) == "A\\u000afor @author \\u202ab\\u202e \\u2066c\\u2069 \u200fd"
    for text in (record_view.render(facts), record_view.brief(facts)):
        assert text.startswith(f"#412 {record_view.title(facts)} (merged 2026-05-04)\n")
