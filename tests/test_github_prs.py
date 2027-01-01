"""github-prs' prs.py through main(argv): its arguments, the instance's
parameters, the list's walk, fetch and resolve with their refusals. In-process
(docs/adr.md, 6), with rest.py's gh lookup and sign-in and wrapperlib's `run`
replaced by FakeGitHub, so nothing here can start a gh. The calls themselves:
test_github_prs_rest.py; the record: test_github_prs_record*.py."""

import base64
import json
import os
import re
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote

import pytest
import wrapperlib

from conftest import IS_WIN, SCRIPTS_P, call_main, git, posix, write
from github_prs_story import (
    COPILOT_AGENT,
    HEAD,
    OID,
    NoText,
    Version,
    bot,
    comment,
    line_comment,
    pull,
    record,
    record_view,
    review,
    sides,
    thread,
    user,
)

with patch.dict(os.environ, {"WIKI_PLUGIN_SCRIPTS": SCRIPTS_P}):
    import prs
    import rest

INSTANCE = {"repo": "acme/widgets", "gh_user": ["dev1", "dev2"], "team": ["dev1", "rev1", "helper[bot]"], "base": "main"}


def case(name, *values):
    return pytest.param(*values, id="github-prs/" + name)


def instance_text(params):
    def line(name, value):
        return f"{name}: {value}\n" if isinstance(value, str) else f"{name}:\n" + "".join(f"  - {v}\n" for v in value)

    return ("---\nkey: widgets\ntype: github-prs\n" + "".join(line(*p) for p in params.items() if p[1])
            + "state:\n  - last_checked\n  - cursor\n---\nmerged_before: words below the frontmatter\n")


def merged(number, at, updated=None, who="dev1", title=None, base="main"):
    """A pull request as the list answers it; `at` a day or a time, None for one not merged."""
    def time(text):
        return text if "T" in text else text + "T08:00:00Z"

    return {**pull().pull, "number": number, "title": title or f"Change {number}", "merged_at": at and time(at),
            "updated_at": time(updated or at), "user": who if isinstance(who, dict) or who is None else user(who),
            "base": {"ref": base}}


CONSTANT = ["api", "--method", "GET", "--hostname", "github.com", "--include", "--header"]
FLAGS_CONSTANT = ["api", "graphql", "--hostname", "github.com", "--input", "-"]
# The cloud proxy's words.
NOT_ENABLED = ("GitHub access to this repository is not enabled for this session. If this is the new name of a "
               "repository, attach it again.")
LISTED = {"user": re.compile("user")} | {name: re.compile("repos/acme/widgets" + path) for name, path in {
    "repository": "", "root": "/contents", "pulls": "/pulls", "pull": "/pulls/([0-9]+)",
    "reviews": "/pulls/([0-9]+)/reviews", "line comments": "/pulls/([0-9]+)/comments",
    "changed files": "/pulls/([0-9]+)/files", "comments": "/issues/([0-9]+)/comments",
    "file": "/contents/([A-Za-z0-9_.~/%-]+)"}.items()}


def replied(body, status=200, more=False):
    """gh's exit code, output and errors for GitHub's answer, with `--include`."""
    link = 'Link: <https://api.example.com/x?page=2>; rel="next", <https://api.example.com/x?page=9>; rel="last"\r\n' * more
    out = f"HTTP/2.0 {status} X\nContent-Type: application/json\r\n{link}\r\n{json.dumps(body)}".encode()
    return (0, out, b"") if status < 400 else (1, out, f"gh: {body['message']} (HTTP {status})\n".encode())


def file_of(text):
    """A file as GitHub's contents answer it."""
    if text is NoText.UNREADABLE:
        return {"type": "file", "encoding": "none", "content": ""}
    return {"type": "file", "encoding": "base64", "content": base64.encodebytes(text.encode()).decode()}


class FakeGitHub:
    """GitHub behind gh: answers `run` from plain values and keeps the calls.
    What isn't a GET of a listed path, or the flags' query, fails the test."""

    def __init__(self):
        self.pages, self.first_again = [[]], None
        self.pulls, self.files = {}, {}  # {number: a story's Reply}, {Version: text}
        self.threads = None  # the flags query's nodes
        self.can_push, self.default = False, "main"
        self.fails = {}  # {a call's name: GitHub's message, a 403}
        self.account, self.attached = "dev1", True  # a cloud session's
        self.calls, self.envs = [], []

    def run(self, argv, env, data=b"", timeout=None):
        gh, *args = argv
        assert gh == "fake-gh"
        self.envs.append(env)
        if args == FLAGS_CONSTANT:
            self.calls.append(("flags", json.loads(data)["variables"]))
            return self.flags()
        assert args[:7] == CONSTANT and data == b"" and args[7].startswith("Accept:application/vnd.github")
        path, fields = args[8], args[9:]
        name, found = next((name, m) for name, form in LISTED.items() if (m := form.fullmatch(path)))
        assert fields[::2] == ["--raw-field"] * (len(fields) // 2)
        asked = dict(field.split("=", 1) for field in fields[1::2])
        self.calls.append((name, asked))
        if name in self.fails:
            return replied({"message": self.fails[name]}, 403)
        if name != "user" and not self.attached:
            return replied({"message": NOT_ENABLED}, 403)
        return self.answer(name, "".join(found.groups()), asked)

    def answer(self, name, value, asked):
        if name == "user":
            return replied({"login": self.account, "id": 1})
        if name == "repository":
            return replied({"private": True, "default_branch": self.default, "permissions": {"push": self.can_push}})
        if name == "root":
            return replied([])
        if name == "pulls":
            return self.list(int(asked["page"]))
        if name == "file":
            text = self.files.get(Version(asked["ref"], unquote(value)), NoText.GONE)
            return replied({"message": "Not Found"}, 404) if text is NoText.GONE else replied(file_of(text))
        reply = self.pulls.get(int(value))
        if reply is None:
            return replied({"message": "Not Found"}, 404)
        if name == "pull":
            return replied(reply.pull)
        whole = {"reviews": reply.reviews, "line comments": reply.line_comments, "comments": reply.comments,
                 "changed files": [{"filename": f} for f in reply.files]}[name]
        end = int(asked["page"]) * int(asked["per_page"])
        return replied(whole[end - int(asked["per_page"]):end], more=end < len(whole))

    def list(self, page):
        first_read = self.names().count("pulls") == 1
        pulls = self.first_again if page == 1 and not first_read and self.first_again is not None else self.pages[page - 1]
        return replied(pulls, more=page < len(self.pages))

    def flags(self):
        if self.threads is None:
            return 1, b"", b"gh: Forbidden (HTTP 403)\n"
        body = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": self.threads}}}}}
        return 0, json.dumps(body).encode(), b""

    def names(self):
        return [name for name, _ in self.calls]


@pytest.fixture(scope="module")
def wiki(tmp_path_factory):
    t = tmp_path_factory.mktemp("ghprs")
    git(t, "init", "-q", "wiki")
    (t / "home").mkdir()
    return t


@pytest.fixture
def ask(wiki, monkeypatch):
    """ask(*args, **instance parameters) -> Result; ask.github the fake."""
    github = FakeGitHub()
    monkeypatch.setattr(rest, "find", lambda: "fake-gh")
    monkeypatch.setattr(rest, "check_syntax", lambda _: None)
    monkeypatch.setattr(rest, "sign_in", lambda exe, users: (users[0], rest.Gh(exe, {})))
    monkeypatch.setattr(wrapperlib, "run", github.run)

    def _ask(*args, text=None, env=None, **params):
        write(wiki / "wiki/.claude/sources/instances/widgets.md", text or instance_text({**INSTANCE, **params}))
        return call_main(prs.main, ["widgets", *map(str, args)], cwd=wiki / "wiki",
                         env={"HOME": posix(wiki / "home"), **(env or {})})

    _ask.github = github
    _ask.cache = wiki / "home/.cache/wiki-sources/wiki/widgets"
    return _ask


def lines(r):
    assert (r.rc, r.err) == (0, b""), r
    return r.out.decode("utf-8").splitlines()


def refusal(r):
    """The message of a refusal, which prints nothing else."""
    assert (r.rc, r.out) == (1, b""), r
    message = r.err.decode("utf-8")
    assert message.startswith("github-prs: ") and message.count("\n") == 1, message
    return message.removeprefix("github-prs: ").rstrip("\n")


def numbers(r):
    return [int(line.split()[0].removeprefix("#")) for line in lines(r)]


# --- arguments and parameters --------------------------------------------------------

@pytest.mark.parametrize("args, said", [
    case("no-operation", [], "usage:"),
    case("unknown-operation", ["search", "x"], "usage:"),
    case("check-argument", ["check", "x"], "usage:"),
    case("list-bare", ["list"], "usage:"),
    case("fetch-bare", ["fetch"], "usage:"),
    case("fetch-hash", ["fetch", "#412"], "takes a pull request's number"),
    case("fetch-long", ["fetch", "12345678"], "takes a pull request's number"),
    case("resolve-word", ["resolve", "main"], "takes a pull request's number"),
    case("cursor-day", ["list", "2026-05-04"], "list takes"),
    case("cursor-no-day", ["list", "2026-02-30T08:00:00Z"], "list takes"),
    case("cursor-offset", ["list", "2026-05-04T08:00:00+02:00"], "list takes"),
    case("pages-zero", ["list", "backfill", "--max-pages=0"], "--max-pages=<n>"),
    case("pages-word", ["list", "backfill", "--max-pages=all"], "--max-pages=<n>"),
    case("option-unknown", ["list", "backfill", "--all"], "--max-pages=<n>"),
])
def test_refused_arguments(ask, args, said):
    assert said in refusal(ask(*args))
    assert ask.github.calls == []


@pytest.mark.parametrize("params, said", [
    case("repo-url", {"repo": "https://github.com/acme/widgets"}, "is not owner/name"),
    case("repo-dots", {"repo": "../widgets"}, "is not owner/name"),
    case("repo-two", {"repo": ["acme/widgets", "acme/gears"]}, "repo takes one value"),
    case("gh-user-option", {"gh_user": ["dev1", "--web"]}, "gh_user '--web' is not a GitHub login"),
    case("team-in-one-line", {"team": "dev1, rev1"}, "team item 'dev1, rev1' is not a GitHub login"),
    case("team-at", {"team": ["dev1", "@rev1"]}, "team item '@rev1'"),
    case("backfill-zero", {"backfill": "0"}, "is not a number from 1 to 100"),
    case("backfill-over", {"backfill": "101"}, "is not a number from 1 to 100"),
    case("base-ref", {"base": "refs/heads/main"}, "is not a branch name"),
    case("base-quoted", {"base": '"main"'}, "is not a branch name"),
    case("base-space", {"base": "main dev"}, "is not a branch name"),
])
def test_refused_parameters(ask, params, said):
    assert said in refusal(ask("check", **params))
    assert ask.github.calls == []


@pytest.mark.parametrize("args", [case("hold-out-" + op, [op, *rest]) for op, *rest in (
    ["check"], ["list", "backfill"], ["list", "2026-05-04T08:00:00Z"], ["fetch", 412], ["resolve", 412])])
@pytest.mark.parametrize("lines_", [case("date", "merged_before: 2026-06-01"), case("no-day", "merged_before: 2026-02-30"),
    case("comment", "merged_before: none # hold-out"), case("none-case", "merged_before: None"),
    case("quoted", 'merged_before: "none"'), case("empty", "merged_before:"),
    case("list", "merged_before:\n  - 2026-06-01"), case("list-none", "merged_before:\n  - none"),
    case("none-and-list", "merged_before: none\n  - 2026-06-01"), case("none-twice", "merged_before: none\nmerged_before: none"),
    case("none-then-date", "merged_before: none\nbackfill: 5\nmerged_before: 2026-06-01")])
def test_an_old_hold_out_line_refuses(ask, args, lines_):
    """Whoever set a date learns that nothing is held back any more."""
    ask.github.pulls = {412: pull()}
    message = refusal(ask(*args, text=instance_text(INSTANCE).replace("state:", lines_ + "\nstate:", 1)))
    assert message.startswith("merged_before is no longer supported: no pull request or text is held back by date. "
                              "Delete every merged_before line, and any list below it, from ")
    assert message.endswith("/.claude/sources/instances/widgets.md.")
    assert ask.github.calls == []


@pytest.mark.parametrize("between", [case("fence-nbsp", "---\u00a0"), case("fence-control", "---\x1c"),
                                     case("fence-lone-cr", "note: x\r---")])
def test_the_frontmatter_ends_where_the_parser_ends_it(ask, between):
    text = instance_text(INSTANCE).replace("base: main", f"base: main\n{between}\nbase: dev", 1)
    assert "base stands more than once" in refusal(ask("check", text=text))


@pytest.mark.parametrize("line, said", [
    case("team-repeated", "team:\n  - stranger1", "team stands more than once"),
    case("base-repeated", "base: main", "base stands more than once"),
    case("backfill-and-list", "backfill: 5\nnot a key\n\t- 6", "backfill has both a value and a list"),
    case("team-and-list", "team: dev1\n  - rev1", "team has both a value and a list"),
])
def test_ambiguous_parameters(ask, line, said):
    dropped = line.partition(":")[0] if "both" in said else ""
    text = instance_text({k: v for k, v in INSTANCE.items() if k != dropped}).replace("state:", line + "\nstate:", 1)
    assert said in refusal(ask("check", text=text))
    assert ask.github.calls == []


@pytest.mark.checks("github-prs/double-dash")
def test_a_bare_double_dash_is_ignored(ask):
    ask.github.pulls = {412: pull()}
    assert lines(ask("--", "resolve", "--", 412)) == lines(ask("resolve", 412))


@pytest.mark.parametrize("params", [
    case("backfill-hundred", {"backfill": "100"}),
    case("base-release", {"base": "release/2.x+fix#1"}),
    case("team-bot-case", {"team": ["Helper[Bot]"]}),
    case("hold-out-none", {"merged_before": "none"}),
    case("hold-out-absent", {}),
])
def test_accepted_parameters(ask, params):
    assert ask("check", **params).rc == 0


# --- check -----------------------------------------------------------------------------

@pytest.mark.checks("github-prs/check")
def test_check(ask):
    assert lines(ask("check")) == [
        "account: dev1",
        "repository: acme/widgets (private), default branch main; its files can be read",
        "base: main",
        "team: 3 logins"]
    assert ask.github.names() == ["repository", "root"]


@pytest.mark.parametrize("args", [case("hold-out-none-" + args[0], args) for args in (
    ["check"], ["list", "backfill"], ["fetch", 412], ["resolve", 412])])
def test_none_changes_nothing(ask, args):
    ask.github.pulls = {412: pull()}
    ask.github.pages = [[merged(412, "2026-05-04")]]
    assert lines(ask(*args, merged_before="none")) == lines(ask(*args))


@pytest.mark.parametrize("can_push", [case("check-read", False), case("check-write", True)])
def test_check_warns_of_a_token_that_can_push(ask, can_push):
    ask.github.can_push = can_push
    assert any(line.startswith("warning: ") for line in lines(ask("check"))) == can_push


@pytest.mark.parametrize("fails, said", [
    case("check-no-access", "repository", "gh: Forbidden (HTTP 403)"),
    case("check-no-contents", "root", "this account can't read the files of acme/widgets: gh: Forbidden (HTTP 403)")])
def test_check_without_access(ask, fails, said):
    ask.github.fails[fails] = "Forbidden"
    assert refusal(ask("check")) == said


# --- a cloud session ---------------------------------------------------------------------

CLOUD = {"CLAUDE_CODE_REMOTE": "true", "GH_TOKEN": "fake-token", "GITHUB_TOKEN": None}
EVERY_OPERATION = (["check"], ["list", "backfill"], ["fetch", 412], ["resolve", 412])


@pytest.mark.parametrize("args", [case("cloud-" + args[0], args) for args in EVERY_OPERATION])
def test_every_operation_in_a_cloud_session(ask, args):
    """As on the user's machine, but for the sign-in: `user` first, then the same calls."""
    ask.github.pulls, ask.github.pages = {412: pull()}, [[merged(412, "2026-05-04")]]
    local, calls = lines(ask(*args)), ask.github.calls[:]
    ask.github.calls.clear()
    cloud = lines(ask(*args, env=CLOUD))
    assert cloud == [line + ", from this cloud session" if line == "account: dev1" else line for line in local]
    assert ask.github.calls == [("user", {}), *calls]


@pytest.mark.parametrize("tokens, used", [
    case("cloud-gh-token", {}, "fake-token"), case("cloud-both-tokens", {"GITHUB_TOKEN": "other-token"}, "fake-token"),
    case("cloud-github-token", {"GH_TOKEN": None, "GITHUB_TOKEN": "other-token"}, "other-token"),
    case("cloud-empty-gh-token", {"GH_TOKEN": "", "GITHUB_TOKEN": "other-token"}, "other-token")])
def test_the_cloud_sessions_token(ask, tokens, used):
    r = ask("check", env={**CLOUD, **tokens})
    assert lines(r) and b"-token" not in r.out
    assert ask.github.envs and all(e["GH_TOKEN"] == used and "GITHUB_TOKEN" not in e for e in ask.github.envs)


@pytest.mark.parametrize("token", [case("cloud-no-token", None), case("cloud-empty-token", "")])
def test_a_cloud_session_without_a_token(ask, token):
    message = refusal(ask("check", env={**CLOUD, "GH_TOKEN": token}))
    assert message == "this cloud session has no GitHub sign-in: neither GH_TOKEN nor GITHUB_TOKEN is set."
    assert ask.github.calls == []


@pytest.mark.checks("github-prs/cloud-account")
def test_the_cloud_sessions_account(ask):
    """Any of gh_user, whatever the case; another one is named, to be added."""
    ask.github.account = "DEV2"
    assert lines(ask("check", env=CLOUD))[0] == "account: DEV2, from this cloud session"
    ask.github.account = "dev3"
    ask.github.calls.clear()
    assert refusal(ask("check", env=CLOUD)) == (
        "this cloud session uses the GitHub account 'dev3', which is not in gh_user: add it there, or connect Claude "
        "to an account that is.")
    assert ask.github.names() == ["user"]


@pytest.mark.parametrize("args", [case("not-attached-" + args[0], args) for args in EVERY_OPERATION])
def test_a_repository_that_is_not_attached(ask, args):
    ask.github.attached = False
    assert refusal(ask(*args, env=CLOUD)) == "not attached: acme/widgets"


@pytest.mark.parametrize("message", [case("not-attached-nor-account", NOT_ENABLED), case("not-attached-account-other", "Forbidden")])
def test_an_account_refused_before_the_repository_is_attached(ask, message):
    """`user` too may be refused until then; attaching is what helps."""
    ask.github.attached, ask.github.fails["user"] = False, message
    assert refusal(ask("fetch", 412, env=CLOUD)) == "not attached: acme/widgets"
    assert ask.github.names() == ["user", "repository"]


@pytest.mark.parametrize("fails", [
    case("account-refused", {"user": NOT_ENABLED}), case("account-and-repository-refused", {"user": "Forbidden", "repository": "Rate limit"})])
def test_an_account_refused_though_the_repository_is_attached(ask, fails):
    """Attaching wouldn't help: the account's own refusal shows."""
    ask.github.fails = fails
    assert refusal(ask("check", env=CLOUD)) == f"gh: {fails['user']} (HTTP 403)"
    assert ask.github.names() == ["user", "repository"]


@pytest.mark.parametrize("args, fails", [
    case("access-lost-root", ["check"], "root"), case("access-lost-list", ["list", "backfill"], "pulls"),
    *(case("access-lost-" + name.replace(" ", "-"), ["fetch", 412], name) for name in (
        "pull", "reviews", "line comments", "comments", "changed files", "file"))])
def test_access_lost_during_a_run(ask, args, fails):
    """The same words from every call, and nothing of the record."""
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "x")))}
    ask.github.fails[fails] = NOT_ENABLED
    assert refusal(ask(*args, env=CLOUD)) == "not attached: acme/widgets"


@pytest.mark.parametrize("env, fails, message", [
    case("forbidden-rate-limit", CLOUD, "repository", "API rate limit exceeded for user ID 1."),
    case("forbidden-permission", CLOUD, "repository", "Resource not accessible by integration"),
    case("forbidden-path", CLOUD, "repository", "Write access to this GitHub API path is not permitted through this proxy"),
    case("forbidden-locally", {}, "repository", NOT_ENABLED)])
def test_another_403_is_no_missing_attachment(ask, env, fails, message):
    """Attaching wouldn't help, so gh's own message shows."""
    ask.github.fails[fails] = message
    assert refusal(ask("check", env=env)) == f"gh: {message} (HTTP 403)"


@pytest.mark.checks("github-prs/cloud-flags")
def test_no_flags_are_asked_for_in_a_cloud_session(ask):
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "x")))}
    ask.github.threads = [{"isResolved": True, "isOutdated": False, "comments": {"nodes": [{"fullDatabaseId": "100"}]}}]
    assert "  flags: unknown; review -" in lines(ask("fetch", 412, env=CLOUD))
    assert "flags" not in ask.github.names()


@pytest.mark.parametrize("env, sent", [
    case("warning-local", {}, "GET calls and one fixed query."), case("warning-cloud", CLOUD, "GET calls.")])
def test_what_the_push_warning_says(ask, env, sent):
    ask.github.can_push = True
    assert lines(ask("check", env=env))[-1] == (
        "warning: this account can push to the repository; read-only rests on this wrapper, which sends only " + sent)


# --- list ------------------------------------------------------------------------------

@pytest.mark.checks("github-prs/list-line")
def test_a_list_line(ask):
    ask.github.pages = [[merged(412, "2026-05-04T09:12:33Z", title="Retry the upload on a 503")]]
    assert lines(ask("list", "backfill")) == ["#412 2026-05-04T09:12:33Z Retry the upload on a 503"]


@pytest.mark.checks("github-prs/list-title-forged")
def test_a_title_stays_on_its_line(ask):
    ask.github.pages = [[merged(412, "2026-05-04", title="A\n#7 2026-05-04T08:00:00Z B\r\u2028C @Dev1 @rev1 (merged 2026-01-01)")]]
    assert lines(ask("list", "backfill")) == [
        r"#412 2026-05-04T08:00:00Z A\u000a#7 2026-05-04T08:00:00Z B\u000d\u2028C @author @team-member (merged 2026-01-01)"]


@pytest.mark.checks("github-prs/list-title-mentions")
def test_a_title_shows_no_login(ask):
    title = "@rev2: @\u200bstranger1, (@x-y_) @dev1_ @rev1 @lint[bot] a@v4 @authors @author \x07@late6 \u202e@z"
    ask.github.pages = [[merged(412, "2026-05-04", title=title)]]
    assert lines(ask("list", "backfill")) == [
        (r"#412 2026-05-04T08:00:00Z @other: @other, (@other_) @author_ @team-member @other[bot] a@v4 @other @author "
         r"\u0007@other \u202e@other")]


@pytest.mark.checks("github-prs/list-filters")
def test_list_filters(ask):
    ask.github.pages = [[
        merged(9, "2026-06-01T00:00:00Z"), merged(8, "2026-05-31T23:59:59Z"), merged(7, "2026-05-20", who="other1"),
        merged(6, "2026-05-19", who=bot("helper[bot]")), merged(5, "2026-05-18", who="helper"),
        merged(4, "2026-05-17", who=None), merged(3, "2026-05-16", who="REV1")]]
    assert numbers(ask("list", "backfill")) == [3, 6, 8, 9]
    assert numbers(ask("list", "backfill", team=["other1", "helper[bot]"])) == [6, 7]


@pytest.mark.checks("github-prs/list-cursor")
def test_list_from_a_cursor(ask):
    """The cursor's own time counts; an old one updated late doesn't."""
    ask.github.pages = [[merged(1, "2026-04-01", "2026-05-30"), merged(4, "2026-05-06"), merged(3, "2026-05-05"),
                         merged(2, "2026-05-04")]]
    assert numbers(ask("list", "2026-05-05T08:00:00Z")) == [3, 4]


@pytest.mark.checks("github-prs/list-empty")
def test_an_empty_list(ask):
    r = ask("list", "backfill")
    assert (r.rc, r.out, r.err) == (0, b"", b"github-prs: no pull request to list.\n")


@pytest.mark.parametrize("params, default, listed", [
    case("list-base", {"base": "release/2"}, "main", [2]), case("list-default-base", {"base": ""}, "trunk", [3])])
def test_base(ask, params, default, listed):
    ask.github.default = default
    ask.github.pages = [[merged(1, "2026-05-06"), merged(2, "2026-05-05", base="release/2"), merged(3, "2026-05-04", base="trunk")]]
    assert numbers(ask("list", "backfill", **params)) == listed


@pytest.mark.checks("github-prs/list-whole")
def test_the_whole_list_is_asked_for(ask):
    """Filtered by GitHub, one that leaves it would move the rest up a page's edge."""
    ask.github.pages = [[merged(1, "2026-05-06")]]
    ask("list", "backfill", base="release/2")
    assert ask.github.calls == [("pulls", {"state": "all", "sort": "updated", "direction": "desc", "per_page": "100", "page": "1"})] * 2


@pytest.mark.checks("github-prs/list-unmerged")
def test_unmerged_ones_are_not_listed(ask):
    ask.github.pages = [[merged(2, None, "2026-05-30"), merged(1, "2026-05-06")]]
    assert numbers(ask("list", "backfill")) == [1]


@pytest.mark.parametrize("args, params, count", [
    case("bots-cursor", ["2026-05-05T08:00:00Z"], {}, 2), case("bots-backfill", ["backfill"], {}, 3),
    case("bots-backfill-full", ["backfill"], {"backfill": "1"}, 1),
    case("bots-listed", ["backfill"], {"team": ["dev1", "copilot-swe-agent[bot]", "lint[bot]"]}, 0)])
def test_bots_not_on_the_team_list_are_counted(ask, args, params, count):
    """Those merged into the base in the time listed."""
    ask.github.pages = [[
        merged(8, "2026-05-08", who=COPILOT_AGENT), merged(7, "2026-05-07"), merged(6, "2026-05-06", who=bot("lint[bot]")),
        merged(5, "2026-05-05", who=bot("lint[bot]"), base="dev"), merged(4, None, "2026-05-05", who=bot("lint[bot]")),
        merged(3, "2026-05-04", who=bot("lint[bot]")), merged(2, "2026-05-03", who="other1")]]
    r = ask("list", *args, **params)
    said = f"github-prs: not listed: {count} merged by bots that are not on the team list.\n" if count else ""
    assert (r.rc, r.err.decode()) == (0, said)


def read(ask):
    """The pages read."""
    return [int(asked["page"]) for name, asked in ask.github.calls if name == "pulls"]


@pytest.mark.checks("github-prs/walk-cursor-stops")
def test_walk_stops_past_the_cursor(ask):
    """An update at the cursor's own time doesn't stop it; an older one does."""
    ask.github.pages = [[merged(5, "2026-05-09"), merged(4, "2026-05-05")], [merged(3, "2026-05-05"), merged(2, "2026-05-04")],
                        [merged(1, "2026-05-03")]]
    assert numbers(ask("list", "2026-05-05T08:00:00Z")) == [3, 4, 5]
    assert read(ask) == [1, 2, 1]


@pytest.mark.checks("github-prs/walk-backfill-stops")
def test_walk_stops_past_the_backfill(ask):
    """Two are found on page 1, but one merged later may stand on page 2:
    only an update older than the older of the two ends the walk."""
    ask.github.pages = [[merged(1, "2026-04-01", "2026-05-30"), merged(2, "2026-04-02", "2026-05-29")],
                        [merged(4, "2026-05-08"), merged(3, "2026-05-07")], [merged(6, "2026-05-06"), merged(5, "2026-05-05")],
                        [merged(7, "2026-05-01")]]
    assert numbers(ask("list", "backfill", backfill="2")) == [3, 4]
    assert read(ask) == [1, 2, 3, 1]


@pytest.mark.checks("github-prs/walk-backfill-short")
def test_walk_reads_all_for_a_short_backfill(ask):
    """Other people's pull requests don't count towards it."""
    ask.github.pages = [[merged(9, "2026-06-02", who="other1"), merged(4, "2026-05-08")], [merged(3, "2026-05-07", who="other1")],
                        [merged(2, "2026-05-06")]]
    assert numbers(ask("list", "backfill", backfill="3")) == [2, 4]
    assert read(ask) == [1, 2, 3, 1]


@pytest.mark.checks("github-prs/walk-unmerged-stops")
def test_an_unmerged_one_stops_the_walk_too(ask):
    ask.github.pages = [[merged(5, "2026-05-09"), merged(4, None, "2026-05-04")], [merged(3, "2026-05-03")]]
    assert numbers(ask("list", "2026-05-05T08:00:00Z")) == [5]
    assert read(ask) == [1, 1]


@pytest.mark.checks("github-prs/walk-shifted")
def test_one_seen_twice_is_listed_once(ask):
    """A new one at the top moves the rest down over a page's edge."""
    ask.github.pages = [[merged(5, "2026-05-09"), merged(4, "2026-05-08")], [merged(4, "2026-05-08"), merged(3, "2026-05-07")]]
    ask.github.first_again = [merged(6, "2026-05-10"), merged(5, "2026-05-09")]
    assert numbers(ask("list", "2026-05-01T00:00:00Z")) == [3, 4, 5, 6]


@pytest.mark.checks("github-prs/walk-moved")
def test_a_pull_request_moved_to_page_1_during_the_walk(ask):
    ask.github.pages = [[merged(5, "2026-05-09")], [merged(4, "2026-05-08")]]
    ask.github.first_again = [merged(3, "2026-05-07", "2026-05-31", title="New title"), merged(5, "2026-05-09")]
    assert lines(ask("list", "2026-05-01T00:00:00Z")) == [
        "#3 2026-05-07T08:00:00Z New title", "#4 2026-05-08T08:00:00Z Change 4", "#5 2026-05-09T08:00:00Z Change 5"]


@pytest.mark.checks("github-prs/walk-overrun")
def test_a_whole_page_updated_during_the_walk(ask):
    ask.github.pages = [[merged(5, "2026-05-09")], [merged(4, "2026-05-08")]]
    ask.github.first_again = [merged(3, "2026-05-07", "2026-05-31")]
    assert "run it again" in refusal(ask("list", "2026-05-01T00:00:00Z"))


@pytest.mark.checks("github-prs/walk-limit")
def test_page_limit(ask):
    ask.github.pages = [[merged(40 - n, f"2026-05-{31 - n:02}")] for n in range(31)]
    for what in ("backfill", "2026-01-01T00:00:00Z"):
        ask.github.calls.clear()
        message = refusal(ask("list", what, backfill="100"))
        assert "after 30 pages (3000 pull requests)" in message and "--max-pages=<n>" in message
        assert len(read(ask)) == 30
    ask.github.calls.clear()
    assert len(numbers(ask("list", "backfill", "--max-pages=31", backfill="100"))) == 31


@pytest.mark.checks("github-prs/walk-default-backfill")
def test_default_backfill(ask):
    ask.github.pages = [[merged(40 - n, f"2026-05-{31 - n:02}") for n in range(31)]]
    assert numbers(ask("list", "backfill")) == list(range(11, 41))


@pytest.mark.parametrize("node, said", [
    case("node-updated-early", merged(4, "2026-05-08", "2026-05-07"), "#4 was updated before it was merged"),
    case("node-no-time", {**merged(4, "2026-05-08"), "updated_at": ""}, "#4 a merge or update time"),
    case("node-other-time", merged(4, "2026-05-08T08:00:00.5Z"), "#4 a merge or update time"),
    case("node-null", None, "a form this wrapper"),
])
def test_a_node_the_walk_cannot_trust(ask, node, said):
    ask.github.pages = [[merged(5, "2026-05-09"), node]]
    assert said in refusal(ask("list", "backfill"))


# --- fetch -----------------------------------------------------------------------------

SECRET = {"title": "Hidden title", "user": user("stranger1")}


@pytest.mark.parametrize("facts, params, said", [
    case("fetch-missing", None, {}, "#412 is not a pull request of acme/widgets."),
    case("fetch-open", {"merged_at": None, **SECRET}, {}, "#412 is not merged."),
    case("fetch-other-time", {"merged_at": "yesterday", **SECRET}, {}, "GitHub gives #412 a merge time in a form this wrapper doesn't know."),
    case("fetch-not-team", SECRET, {}, "#412 is not by a login on the team list."),
    case("fetch-left-team", {}, {"team": ["rev1"]}, "#412 is not by a login on the team list."),
    case("fetch-no-account", {"user": None}, {}, "#412 is not by a login on the team list."),
    case("fetch-other-base", {"base": "stranger1-dev"}, {}, "#412 was merged into another branch than base (main)."),
    case("fetch-not-default-base", {"base": "old"}, {"base": ""}, "#412 was merged into another branch than base (main)."),
])
def test_fetch_refuses(ask, facts, params, said):
    """By a rule: no title, no account, no file text asked for."""
    write(ask.cache / "pr-412.txt", "an older record")
    ask.github.pulls = {} if facts is None else {412: pull(**facts)}
    assert refusal(ask("fetch", 412, **params)) == said
    assert not {"file", "reviews", "changed files"} & set(ask.github.names())
    assert not (ask.cache / "pr-412.txt").exists()


def reviewed(*threads, **facts):
    return pull(threads, **facts)


@pytest.mark.checks("github-prs/fetch-record")
def test_fetch_prints_the_record(ask):
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "Limit this, @Dev1.", line=1)))}
    ask.github.files = sides("while True:\n", "while early:\n")
    text = "\n".join(lines(ask("fetch", 412)))
    assert text.startswith("#412 Retry the upload on a 503 (merged 2026-05-04)\n")
    assert "  [reviewer-1, team] Limit this, @author.\n" in text
    assert "    -while True:\n    +while early:" in text
    assert not (ask.cache / "pr-412.txt").exists()


@pytest.mark.checks("github-prs/fetch-calls")
def test_what_a_fetch_asks_for(ask):
    """Three files, two sides each, one of them commented twice: six texts."""
    paths = [f"core/f{n}.py" for n in range(3)]
    ask.github.pulls = {412: reviewed(*(thread(line_comment(user("rev1"), "x", line=1), path=p) for p in [*paths, paths[0]]))}
    ask.github.files = {k: v for p in paths for k, v in sides("a\n", "b\n", path=p).items()}
    assert lines(ask("fetch", 412)).count("    +b") == 4
    names = ask.github.names()
    assert names[:6] == ["pull", "reviews", "line comments", "comments", "changed files", "flags"] and names[6:] == ["file"] * 6
    assert sorted(asked["ref"] for name, asked in ask.github.calls if name == "file") == [OID] * 3 + [HEAD] * 3


@pytest.mark.checks("github-prs/fetch-said-pages")
def test_reviews_and_comments_of_every_page(ask):
    """250 comments in one thread and 101 general ones, all of them printed."""
    said = [line_comment(user("rev1"), f"c{n}", line=1) for n in range(99)]
    ask.github.pulls = {412: pull([thread(*said, path=f"{t}.py") for t in range(3)],
                                  comments=[comment(user("rev1"), f"g{n}") for n in range(101)])}
    r = ask("fetch", 412)
    text = "\n".join(lines(r))
    assert all(f"\n  [reviewer-1, team] {who}\n" in text for who in ("c98", "g0", "g99")) and text.endswith("] g100")
    assert text.count("] c98\n") == 3 and "comments (101 of 101):" in text


@pytest.mark.parametrize("part, what", [
    case("fetch-many-reviews", "reviews", "reviews"), case("fetch-many-comments", "comments", "general comments")])
def test_over_a_thousand_is_refused_by_a_rule(ask, part, what):
    said = {"reviews": review(user("rev1"), "x"), "comments": comment(user("rev1"), "x")}[part]
    ask.github.pulls = {412: pull(**{part: [said] * 1_001})}
    assert refusal(ask("fetch", 412)) == f"#412 has over 1000 {what}, more than this wrapper reads."


@pytest.mark.checks("github-prs/fetch-thousand")
def test_a_thousand_comments_are_read(ask):
    ask.github.pulls = {412: pull(comments=[comment(user("rev1"), "x")] * 1_000)}
    assert lines(ask("fetch", 412))[0].startswith("full record: ")
    assert "\ncomments (1000 of 1000):\n" in (ask.cache / "pr-412.txt").read_text(encoding="utf-8")


@pytest.mark.checks("github-prs/fetch-files-counted")
def test_the_first_hundred_file_names(ask):
    ask.github.pulls = {412: pull(files=[f"{n}.py" for n in range(130)])}
    assert lines(ask("fetch", 412))[3].endswith(", 99.py (100 of 130)")


@pytest.mark.checks("github-prs/fetch-draft")
def test_a_draft_is_not_shown(ask):
    ask.github.pulls = {412: pull([thread(line_comment(user("rev1"), "draft point", review=8))],
                                  [review(user("rev1"), "draft text", "PENDING", 8), review(user("rev2"), "Fine.", id=9)])}
    text = "\n".join(lines(ask("fetch", 412)))
    assert "draft" not in text and "thread" not in text and "reviews (1 of 1):" in text


@pytest.mark.parametrize("threads, shown", [
    case("flags", [{"isResolved": True, "isOutdated": False, "comments": {"nodes": [{"fullDatabaseId": "100"}]}}],
         "  resolved yes; outdated no; review -"),
    case("flags-refused", None, "  flags: unknown; review -")])
def test_flags(ask, threads, shown):
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "x")))}
    ask.github.threads = threads
    assert shown in lines(ask("fetch", 412))


@pytest.mark.checks("github-prs/flags-not-asked")
def test_no_flags_without_threads(ask):
    ask.github.pulls = {412: pull()}
    assert lines(ask("fetch", 412)) and "flags" not in ask.github.names()


@pytest.mark.checks("github-prs/fetch-gone")
def test_a_missing_file_is_no_failure(ask):
    """As long as the repository's files can be read at all."""
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "x")), thread(line_comment(user("rev1"), "y"), path="b.py"))}
    assert lines(ask("fetch", 412)).count("  change near it: not compared (commit or file gone)") == 2
    assert ask.github.names().count("root") == 1
    ask.github.fails["root"] = "Forbidden"
    assert refusal(ask("fetch", 412)) == "gh: Forbidden (HTTP 403)"


@pytest.mark.checks("github-prs/fetch-lost-access")
def test_lost_access_is_no_missing_pull_request(ask):
    """A refusal by a rule would let the cursor pass it."""
    ask.github.fails["repository"] = "Forbidden"
    assert refusal(ask("fetch", 412)) == "gh: Forbidden (HTTP 403)"


LONG = pull(comments=[comment(user("rev1"), "word " * 250)] * 20)


@pytest.mark.checks("github-prs/fetch-long-record")
def test_a_long_record_goes_to_a_file(ask):
    ask.github.pulls = {412: LONG}
    first, *outline = lines(ask("fetch", 412))
    path = ask.cache / "pr-412.txt"
    assert first == f"full record: {posix(path)}"
    whole = path.read_bytes().decode("utf-8")
    assert len(whole) > record_view.RECORD_MAX and whole.endswith("\n") and "\r" not in whole
    assert outline[0] == whole.splitlines()[0] and not any("word" in line for line in outline)
    path.unlink()


@pytest.mark.parametrize("fails, over", [
    *(case("fetch-fails-" + name.replace(" ", "-"), name, {}) for name in (
        "pull", "reviews", "line comments", "comments", "changed files", "file")),
    case("fetch-fails-repository", "repository", {"base": ""})])
def test_nothing_is_written_when_fetch_fails(ask, fails, over):
    ask.github.pulls = {412: pull([thread(line_comment(user("rev1"), "x"))], comments=LONG.comments)}
    ask.github.fails[fails] = "Resource not accessible"
    assert refusal(ask("fetch", 412, **over)) == "gh: Resource not accessible (HTTP 403)"
    assert not (ask.cache / "pr-412.txt").exists()


@pytest.mark.checks("github-prs/fetch-short-now")
def test_a_short_record_leaves_no_older_one(ask):
    write(ask.cache / "pr-412.txt", "an older record")
    ask.github.pulls = {412: pull()}
    assert lines(ask("fetch", 412))
    assert not (ask.cache / "pr-412.txt").exists()


@pytest.mark.checks("github-prs/fetch-cannot-remove")
def test_an_older_record_that_cannot_be_removed(ask):
    write(ask.cache / "pr-412.txt/in-the-way", "x")
    assert "cannot remove the old " in refusal(ask("fetch", 412))
    assert ask.github.calls == []
    (ask.cache / "pr-412.txt/in-the-way").unlink()
    (ask.cache / "pr-412.txt").rmdir()


@pytest.mark.checks("github-prs/fetch-cannot-write")
def test_a_record_that_cannot_be_saved(ask, monkeypatch):
    """Something put in its place since the old one went is not written to."""
    ask.github.pulls = {412: LONG}
    path = ask.cache / "pr-412.txt"
    monkeypatch.setattr(rest, "sign_in", lambda *_: write(path, "someone's") and ("dev1", rest.Gh("fake-gh", {})))
    assert "cannot write " in refusal(ask("fetch", 412))
    assert path.read_text(encoding="utf-8") == "someone's"
    path.unlink()


@pytest.mark.checks("github-prs/fetch-link")
def test_a_link_in_the_records_place(ask, tmp_path):
    """The link goes, what it points to stays as it was."""
    kept = write(tmp_path / "target/kept.txt", "kept")
    ask.cache.mkdir(parents=True, exist_ok=True)
    path = ask.cache / "pr-412.txt"
    if IS_WIN:  # a junction, which needs no right to make links
        subprocess.run(["cmd", "/c", "mklink", "/J", str(path), str(kept.parent)], check=True, capture_output=True)
    else:
        path.symlink_to(kept)
    ask.github.pulls = {412: LONG}
    assert lines(ask("fetch", 412))[0].startswith("full record: ")
    assert path.stat().st_size > record_view.RECORD_MAX and kept.read_text(encoding="utf-8") == "kept"
    path.unlink()


# --- a reply of another form ------------------------------------------------------------

FORM = "GitHub's reply has a form this wrapper doesn't know."


@pytest.mark.parametrize("facts", [
    case("form-title", {"title": None}), case("form-title-type", {"title": 7}), case("form-merged", {"merged_at": 7}),
    case("form-author", {"user": "dev1"}), case("form-login", {"user": {"login": None, "id": 1, "type": "User"}}),
    case("form-head", {"head": {"ref": "x", "sha": None}}), case("form-count", {"changed_files": None}),
    case("form-reviews", {"reviews": ["x"]}), case("form-review-state", {"reviews": [review(user("rev1"), state=None)]}),
    case("form-comment", {"comments": [{"user": None}]}), case("form-file", {"files": [None]}),
    case("form-thread-path", {"threads": [thread(line_comment(user("rev1"), "x"), path=None)]}),
    case("form-line", {"threads": [thread(line_comment(user("rev1"), "x", line="1"))]}),
    case("form-commit", {"threads": [thread(line_comment(user("rev1"), "x", oid=5))]}),
    case("form-commit-text", {"threads": [thread(line_comment(user("rev1"), "x", oid="main"))]}),
])
def test_a_pull_request_of_another_form(ask, facts):
    ask.github.pulls = {412: pull(**facts)}
    assert refusal(ask("fetch", 412)) == FORM


@pytest.mark.parametrize("name", [case("form-lacks-" + n.replace("_", "-"), n) for n in ("merged_at", "user", "base", "changed_files")])
def test_a_missing_field_is_not_null(ask, name):
    """Without merged_at a pull request would pass for one not merged."""
    reply = pull()
    ask.github.pulls = {412: record.Reply({k: v for k, v in reply.pull.items() if k != name})}
    assert refusal(ask("fetch", 412)) == FORM


@pytest.mark.checks("github-prs/form-nulls")
def test_every_null_github_allows(ask):
    """A null text, account, line, commit or review is no failure."""
    ask.github.pulls = {412: pull([thread(line_comment(None, None, line=None, oid=None), side=None)], [review(None, None)],
                                  [comment(None, None)], body=None)}
    assert lines(ask("fetch", 412))


# --- resolve ---------------------------------------------------------------------------

@pytest.mark.checks("github-prs/resolve")
def test_resolve(ask):
    """As it stands in `sources:`; the title as fetch shows it."""
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev2"), "x")), title='Say "no" to C:\\ @rev2\n')}
    assert lines(ask("resolve", 412)) == [
        r'"GitHub PR widgets: #412 Say \"no\" to C:\\ @other\\u000a (merged 2026-05-04)"']
    assert ask.github.names() == ["pull", "reviews", "line comments", "comments"]


@pytest.mark.checks("github-prs/one-title")
def test_one_title(ask):
    """list, fetch and resolve print the same, whoever took part."""
    title, shown = "@late6 for @rev1, @dev1 and @nobody", "@other for @team-member, @author and @other"
    ask.github.pulls = {412: pull(title=title, reviews=[review(user("late6"), "x"), review(user("rev1"), "y")])}
    ask.github.pages = [[merged(412, "2026-05-04", title=title)]]
    assert lines(ask("list", "backfill"))[0].endswith(f"Z {shown}")
    for op in ("fetch", "resolve"):
        assert f"#412 {shown} (merged 2026-05-04)" in lines(ask(op, 412))[0]


@pytest.mark.checks("github-prs/resolve-left-team")
def test_resolve_after_the_author_left(ask):
    ask.github.pulls = {412: pull()}
    assert ask("resolve", 412, team=["rev1"]).rc == 0


@pytest.mark.parametrize("facts, said", [
    case("resolve-missing", None, "#412 is not a pull request of acme/widgets."),
    case("resolve-open", {"merged_at": None, **SECRET}, "#412 is not merged."),
])
def test_resolve_refuses(ask, facts, said):
    ask.github.pulls = {} if facts is None else {412: pull(**facts)}
    assert refusal(ask("resolve", 412)) == said


# --- the pure walk rule -------------------------------------------------------------------

@pytest.mark.parametrize("what, updated, stops", [
    case("stop-cursor-older", "2026-05-05T08:00:00Z", "2026-05-05T07:59:59Z", True),
    case("stop-cursor-same", "2026-05-05T08:00:00Z", "2026-05-05T08:00:00Z", False),
    case("stop-backfill-older", "backfill", "2026-05-09T07:59:59Z", True),
    case("stop-backfill-same", "backfill", "2026-05-09T08:00:00Z", False),
])
def test_reaches_back(what, updated, stops):
    source = SimpleNamespace(team=["dev1"], backfill=1, base="main")
    newest = rest.Listed(5, "2026-05-09T08:00:00Z", "2026-05-09T09:00:00Z", "main", {"user": user("dev1")})
    last = rest.Listed(4, "2026-05-01T08:00:00Z", updated, "main", {"user": user("dev1")})
    assert prs._reaches_back(source, [newest, last], what) == stops
