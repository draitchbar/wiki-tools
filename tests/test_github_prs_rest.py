"""github-prs' rest.py: every call is a GET of a listed path, but for one
constant query, and what it makes of gh's replies. In-process, with
wrapperlib's `run`, `tool` and `pick_account` replaced: no gh is ever started
(test_github_prs_process.py has the process boundary)."""

import json
import re
import time

import pytest
import wrapperlib
from wrapperlib import Refused

from conftest import PLUGIN
from github_prs_story import (
    GONE,
    OID,
    PATH,
    UNREADABLE,
    NoText,
    Version,
    line_comment,
    pull,
    record,
    review,
    thread,
    user,
)
from test_github_prs import CONSTANT, FLAGS_CONSTANT, case, file_of, merged, replied, rest

GH = rest.Gh("/fake/gh", {"GH_TOKEN": "fake-token"})
REPO = "acme/widgets"
JSON, OBJECT = "Accept:application/vnd.github+json", "Accept:application/vnd.github.object+json"
UNKNOWN = "a form this wrapper doesn't know"


class FakeRun:
    """wrapperlib.run: keeps what it was given, gives `replies` in turn, the last one for good."""

    def __init__(self):
        self.replies, self.calls = [(0, b"", b"")], []

    def __call__(self, argv, env, data=b"", timeout=None):
        self.calls.append((argv, env, data, timeout))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def answers(self, *bodies):
        self.replies = [replied(body) for body in bodies]

    def paths(self):
        return [argv[9] for argv, *_ in self.calls]


@pytest.fixture
def run(monkeypatch):
    fake = FakeRun()
    monkeypatch.setattr(wrapperlib, "run", fake)
    return fake


# --- read-only ---------------------------------------------------------------------------

def asked(run, read, *bodies):
    """The arguments after the constant ones of each call `read` makes."""
    run.answers(*bodies)
    read()
    for argv, env, data, timeout in run.calls:
        assert argv[:8] == ["/fake/gh", *CONSTANT] and env is GH.env and data == b"" and timeout == 90
    return [argv[8:] for argv, *_ in run.calls]


FIRST_PAGE = ["--raw-field", "per_page=100", "--raw-field", "page=1"]
REPOSITORY = {"private": True, "default_branch": "main"}


@pytest.mark.parametrize("read, body, called", [
    case("get-repository", lambda: rest.repository(GH, REPO), REPOSITORY, [JSON, "repos/acme/widgets"]),
    case("get-root", lambda: rest.read_root_folder(GH, REPO), [], [JSON, "repos/acme/widgets/contents"]),
    case("get-list", lambda: rest.pulls_page(GH, REPO, 3), [],
         [JSON, "repos/acme/widgets/pulls", "--raw-field", "state=all", "--raw-field", "sort=updated", "--raw-field",
          "direction=desc", "--raw-field", "per_page=100", "--raw-field", "page=3"]),
    case("get-pull", lambda: rest.pull(GH, REPO, 412), pull().pull, [JSON, "repos/acme/widgets/pulls/412"]),
    case("get-files", lambda: rest.changed_files(GH, REPO, 412), [], [JSON, "repos/acme/widgets/pulls/412/files", *FIRST_PAGE]),
    case("get-text", lambda: rest.texts(GH, REPO, [Version(OID, PATH)]), file_of("x"),
         [OBJECT, f"repos/acme/widgets/contents/{PATH}", "--raw-field", f"ref={OID}"]),
])
def test_each_read_is_one_get(run, read, body, called):
    assert asked(run, read, body) == [called]


@pytest.mark.checks("github-prs/get-discussion")
def test_the_discussions_gets(run):
    assert asked(run, lambda: rest.discussion(GH, REPO, pull().pull), []) == [
        [JSON, f"repos/acme/widgets/{part}", *FIRST_PAGE]
        for part in ("pulls/412/reviews", "pulls/412/comments", "issues/412/comments")]


@pytest.mark.checks("github-prs/forms-listed")
def test_the_list_of_forms():
    """A new one is a decision, not a slip."""
    assert set(rest.FORMS) == {
        "user", "repos/{repo}", "repos/{repo}/contents", "repos/{repo}/contents/{path}", "repos/{repo}/pulls",
        "repos/{repo}/pulls/{number}", "repos/{repo}/pulls/{number}/reviews", "repos/{repo}/pulls/{number}/comments",
        "repos/{repo}/pulls/{number}/files", "repos/{repo}/issues/{number}/comments"}


@pytest.mark.checks("github-prs/one-query")
def test_the_module_holds_one_query_that_only_reads():
    text = (PLUGIN / "sources/github-prs/rest.py").read_text(encoding="utf-8")
    assert not re.search("mutation|subscription", text, re.IGNORECASE)
    assert re.findall(r"^\s*query\b.*", text, re.M) == [rest.FLAGS.splitlines()[0]]
    assert text.count("wrapperlib.run(") == 3  # the help texts, a GET, the query


@pytest.mark.parametrize("path, sent", [
    case("path-space", "a b/c.py", "a%20b/c.py"), case("path-letters", "blå/ø.py", "bl%C3%A5/%C3%B8.py"),
    case("path-query", "a?x=1&b#c", "a%3Fx%3D1%26b%23c"), case("path-placeholder", "{owner}/{repo}.py", "%7Bowner%7D/%7Brepo%7D.py"),
    case("path-percent", "100%25.py", "100%2525.py"), case("path-quotes", "a\"b'c\\d.py", "a%22b%27c%5Cd.py"),
    case("path-line", "a\nb", "a%0Ab"), case("path-dash", "-X/--method", "-X/--method"), case("path-dots", "..a/b..", "..a/b.."),
])
def test_odd_file_names(run, path, sent):
    run.answers(file_of("x"))
    assert rest.texts(GH, REPO, [Version(OID, path)]) == {Version(OID, path): "x"}
    assert run.paths() == [f"repos/acme/widgets/contents/{sent}"]


@pytest.mark.parametrize("version", [
    case("text-branch", Version("main", PATH)), case("text-short", Version(OID[:7], PATH)), case("text-no-path", Version(OID, "")),
    case("text-up", Version(OID, "core/../../pulls")), case("text-here", Version(OID, "./a")),
    case("text-double-slash", Version(OID, "a//b")), case("text-root", Version(OID, "/a")), case("text-surrogate", Version(OID, "\ud800"))])
def test_only_a_commit_and_a_path_are_asked_for(run, version):
    with pytest.raises(Refused):
        rest.texts(GH, REPO, [version])
    assert run.calls == []


@pytest.mark.parametrize("repo", [case("repo-up", "../user"), case("repo-deep", "acme/widgets/pulls"), case("repo-one", "acme")])
def test_only_a_repository_is_asked_for(run, repo):
    with pytest.raises(Refused):
        rest.repository(GH, repo)
    assert run.calls == []


# --- replies ------------------------------------------------------------------------------

@pytest.mark.parametrize("answer, said", [
    case("reply-last-line", (1, b"", b"a warning\ngh: Server Error (HTTP 502)\n\n"), "gh: Server Error (HTTP 502)"),
    case("reply-exit-beats-body", (1, replied(REPOSITORY)[1], b"gh: rate limit\n"), "gh: rate limit"),
    case("reply-silent-exit", (4, b"", b""), "gh ended with exit code 4."),
    case("reply-not-json", (0, b"HTTP/2.0 200 OK\n\r\n\r\n<html>", b""), UNKNOWN),
    case("reply-not-utf8", (0, b"HTTP/2.0 200 OK\n\r\n\r\n\xff\xfe\xfd", b""), UNKNOWN),
    case("reply-no-headers", (0, json.dumps(REPOSITORY).encode(), b""), UNKNOWN),
    case("reply-empty", (0, b"", b""), UNKNOWN),
    case("reply-a-list", replied([]), UNKNOWN),
    case("reply-long", (1, b"", b"gh: " + b"x" * 400), "gh: " + "x" * 296),
    case("reply-control", (1, b"", b"gh: \x1b[31mred\x07\n"), "gh:  [31mred"),
])
def test_refused_replies(run, answer, said):
    run.replies = [answer]
    with pytest.raises(Refused) as e:
        rest.repository(GH, REPO)
    assert said in str(e.value)


NOT_FOUND = replied({"message": "Not Found"}, 404)


@pytest.mark.checks("github-prs/reply-no-such-pull")
def test_a_number_that_is_no_pull_request(run):
    """Only where the repository itself answers."""
    run.replies = [NOT_FOUND, replied(REPOSITORY)]
    assert rest.pull(GH, REPO, 99) is None
    run.replies = [NOT_FOUND]
    with pytest.raises(Refused, match="Not Found"):
        rest.pull(GH, REPO, 99)


@pytest.mark.parametrize("permissions, can_push", [
    case("push-yes", {"permissions": {"push": True}}, True), case("push-no", {"permissions": {"push": False}}, False),
    case("push-unsaid", {}, False), case("push-null", {"permissions": None}, False)])
def test_repository(run, permissions, can_push):
    run.answers({**REPOSITORY, **permissions})
    assert rest.repository(GH, REPO) == rest.Repository(True, "main", can_push)


@pytest.mark.parametrize("read, body", [
    case("form-no-visibility", lambda: rest.repository(GH, REPO), {"default_branch": "main"}),
    case("form-branch", lambda: rest.repository(GH, REPO), {"private": True, "default_branch": None}),
    case("form-list-an-object", lambda: rest.pulls_page(GH, REPO, 1), {}),
    case("form-no-updated", lambda: rest.pulls_page(GH, REPO, 1),
         [{k: v for k, v in merged(4, "2026-05-08").items() if k != "updated_at"}]),
    case("form-no-merged", lambda: rest.pulls_page(GH, REPO, 1),
         [{k: v for k, v in merged(4, "2026-05-08").items() if k != "merged_at"}]),
    case("form-number", lambda: rest.pulls_page(GH, REPO, 1), [{**merged(4, "2026-05-08"), "number": True}]),
    case("form-text-no-type", lambda: rest.texts(GH, REPO, [Version(OID, "x")]), {}),
    case("form-text-no-content", lambda: rest.texts(GH, REPO, [Version(OID, "x")]), {"type": "file", "encoding": "base64"}),
])
def test_a_reply_of_another_form(run, read, body):
    """Above all nothing that would end a list early without a word."""
    run.answers(body)
    with pytest.raises(Refused, match=UNKNOWN):
        read()


@pytest.mark.parametrize("count, header, more", [
    case("more-named", 1, True, True), case("more-full", 100, False, True), case("more-last", 99, False, False),
    case("more-empty", 0, False, False)])
def test_whether_a_page_follows(run, count, header, more):
    """A header names the next page; a full page is asked past without one."""
    run.replies = [replied([merged(n, "2026-05-08") for n in range(count)], more=header)]
    page = rest.pulls_page(GH, REPO, 1)
    assert (len(page.pulls), page.more) == (count, more)


@pytest.mark.checks("github-prs/said-endless")
def test_pages_without_end(run):
    """No refusal by a rule: the cursor would move past the pull request."""
    run.replies = [replied([], more=True)]
    with pytest.raises(Refused, match="GitHub's pages of #412's reviews don't end"):
        rest.discussion(GH, REPO, pull().pull)
    assert len(run.calls) == 11


@pytest.mark.checks("github-prs/drafts")
def test_drafts_are_dropped(run):
    """The account's own review not yet sent, with its comments."""
    reviews = [review(user("rev1"), id=1), review(user("dev1"), "not sent", "PENDING", 2)]
    line_comments = pull([thread(line_comment(user("rev1"), "a", review=1), line_comment(user("dev1"), "b", review=2),
                                 line_comment(user("dev1"), "c"))]).line_comments
    run.answers(reviews, line_comments, [])
    reply = rest.discussion(GH, REPO, pull().pull)
    assert [r["id"] for r in reply.reviews] == [1] and [c["body"] for c in reply.line_comments] == ["a", "c"]


# --- files at a commit -------------------------------------------------------------------------

def refused(status, message, **body):
    return replied({"message": message, **body}, status)


@pytest.mark.parametrize("reply, text", [
    case("text", replied(file_of("a\nblå\n")), "a\nblå\n"), case("text-empty", replied(file_of("")), ""),
    case("text-gone", NOT_FOUND, GONE), case("text-commit-gone", refused(404, "No commit found for the ref x"), GONE),
    case("text-folder", replied({"type": "dir", "entries": []}), GONE), case("text-submodule", replied({"type": "submodule"}), GONE),
    case("text-over-1-mb", replied({"type": "file", "encoding": "none", "content": ""}), UNREADABLE),
    case("text-over-100-mb", refused(403, "Too large", errors=[{"code": "too_large"}]), UNREADABLE),
    case("text-latin-1", replied({"type": "file", "encoding": "base64", "content": "5Q=="}), UNREADABLE),
    case("text-binary", replied(file_of("a\0b")), UNREADABLE),
    case("text-not-base64", replied({"type": "file", "encoding": "base64", "content": "abc"}), UNREADABLE),
])
def test_a_files_text(run, reply, text):
    run.replies = [reply, replied([])]
    assert rest.texts(GH, REPO, [Version(OID, PATH)]) == {Version(OID, PATH): text}
    assert run.paths()[1:] == ["repos/acme/widgets/contents"] * (text is GONE)


@pytest.mark.parametrize("replies", [
    case("text-lost-access", [NOT_FOUND]), case("text-forbidden", [refused(403, "Forbidden")]),
    case("text-rate-limit", [refused(403, "Rate limit", errors=[{"code": "other"}])]), case("text-timeout", [Refused("no answer")])])
def test_a_text_that_cannot_be_read_refuses(run, replies):
    run.replies = replies
    with pytest.raises(Refused):
        rest.texts(GH, REPO, [Version(OID, PATH)])


@pytest.mark.checks("github-prs/texts-limit")
def test_at_most_four_hundred_texts(run):
    run.answers(file_of("x"))
    versions = [Version(OID, f"{n}.py") for n in range(402)]
    found = rest.texts(GH, REPO, versions)
    assert len(run.calls) == 400 and list(found) == versions
    assert [found[v] for v in versions[399:]] == ["x", NoText.TOO_MANY, NoText.TOO_MANY]


@pytest.mark.checks("github-prs/texts-stop")
def test_a_refusal_stops_the_rest(run, monkeypatch):
    def slow(*args, **kwargs):
        time.sleep(0.005)
        return run(*args, **kwargs)

    monkeypatch.setattr(wrapperlib, "run", slow)
    run.replies = [Refused("gh: rate limit")]
    with pytest.raises(Refused, match="rate limit"):
        rest.texts(GH, REPO, [Version(OID, f"{n}.py") for n in range(400)])
    assert len(run.calls) < 400


# --- the threads' flags ---------------------------------------------------------------------------

def flagged(*ids, **facts):
    nodes = [{"isResolved": True, "isOutdated": False, "comments": {"nodes": [{"fullDatabaseId": i}]}, **facts} for i in ids]
    return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": nodes}}}}}).encode()


@pytest.mark.checks("github-prs/flags-query")
def test_the_flags_query(run):
    run.replies = [(0, flagged("100", "3000000000"), b"")]
    flags = record.Flags(resolved=True, outdated=False)
    assert rest.flags(GH, REPO, 412) == {100: flags, 3_000_000_000: flags}
    (argv, env, data, timeout), = run.calls
    assert argv == ["/fake/gh", *FLAGS_CONSTANT] and env is GH.env and timeout == 20
    assert json.loads(data) == {"query": rest.FLAGS, "variables": {"o": "acme", "r": "widgets", "n": 412}}


@pytest.mark.parametrize("reply", [
    case("flags-exit", (1, flagged("100"), b"gh: Forbidden\n")), case("flags-timeout", Refused("no answer")),
    case("flags-not-json", (0, b"<html>", b"")), case("flags-list", (0, b"[]", b"")),
    case("flags-errors", (0, b'{"data": null, "errors": []}', b"")), case("flags-form", (0, flagged("100", isResolved=None), b"")),
    case("flags-no-comment", (0, flagged("100", comments={"nodes": []}), b"")), case("flags-odd-id", (0, flagged("x"), b""))])
def test_no_answer_gives_no_flags(run, reply):
    run.replies = [reply]
    assert rest.flags(GH, REPO, 412) == {}


# --- gh and its account ------------------------------------------------------------------------

@pytest.mark.checks("github-prs/gh-missing")
def test_no_gh(monkeypatch):
    monkeypatch.setattr(wrapperlib, "tool", lambda _: None)
    with pytest.raises(Refused, match="'gh' not found on PATH"):
        rest.find()


@pytest.mark.parametrize("gone, said", [
    case("help-api", "--include", "gh syntax changed (gh api: missing '--include')"),
    case("help-query", "--input", "gh syntax changed (gh api: missing '--input')"),
    case("help-token", "--user", "gh syntax changed (gh auth token: missing '--user')"),
])
def test_changed_help(monkeypatch, gone, said):
    shown = "--header --hostname --include --input --method --raw-field --user".replace(gone, "").encode()
    monkeypatch.setattr(wrapperlib, "run", lambda argv, env, timeout: (0, shown, b""))
    with pytest.raises(Refused) as e:
        rest.check_syntax("/fake/gh")
    assert str(e.value).startswith(said)


@pytest.mark.parametrize("users, said", [
    case("no-token", ["dev1"], "gh has no token for account 'dev1' (gh auth status"),
    case("no-tokens", ["dev1", "dev2"], "gh has no token for any of the accounts 'dev1', 'dev2' (gh auth status"),
])
def test_no_token(monkeypatch, users, said):
    monkeypatch.setattr(wrapperlib, "pick_account", lambda _gh, _users: None)
    with pytest.raises(Refused) as e:
        rest.sign_in("/fake/gh", users)
    assert str(e.value).startswith(said)
