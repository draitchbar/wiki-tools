"""github-prs' prs.py through main(argv): its arguments, the instance's
parameters, the list's walk, fetch and resolve with their refusals. In-process
(docs/adr.md, 6), with ghql's gh lookup, sign-in and `call` replaced by
FakeGitHub, so nothing here can start a gh. The runner itself:
test_github_prs_ghql.py; the record: test_github_prs_record*.py."""

import os
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from wrapperlib import Refused

from conftest import IS_WIN, SCRIPTS_P, call_main, git, posix, write
from github_prs_story import (
    AFTER,
    BEFORE,
    CUTOFF,
    HEAD,
    OID,
    blob,
    comment,
    line_comment,
    nodes,
    pull,
    record_view,
    review,
    sides,
    thread,
    user,
)

with patch.dict(os.environ, {"WIKI_PLUGIN_SCRIPTS": SCRIPTS_P}):
    import ghql
    import prs

INSTANCE = {"repo": "acme/widgets", "gh_user": ["dev1", "dev2"], "team": ["dev1", "rev1", "helper[bot]"],
            "merged_before": CUTOFF, "base": "main"}


def case(name, *values):
    return pytest.param(*values, id="github-prs/" + name)


def instance_text(params):
    def line(name, value):
        return f"{name}: {value}\n" if isinstance(value, str) else f"{name}:\n" + "".join(f"  - {v}\n" for v in value)

    return ("---\nkey: widgets\ntype: github-prs\n" + "".join(line(*p) for p in params.items() if p[1])
            + "state:\n  - last_checked\n  - cursor\n---\nmerged_before: words below the frontmatter\n")


def merged(number, at, updated=None, who="dev1", title=None):
    """A pull request as LIST answers it; `at` a day or a time."""
    def time(text):
        return text if "T" in text else text + "T08:00:00Z"

    return {"number": number, "title": title or f"Change {number}", "mergedAt": time(at),
            "updatedAt": time(updated or at), "author": who if isinstance(who, dict) or who is None else user(who)}


class FakeGitHub:
    """Answers ghql's queries from plain values and keeps the calls."""

    def __init__(self):
        self.pages, self.first_again = [[]], None
        self.pulls, self.files = {}, {}
        self.more_threads = {}  # cursor -> a page of threads
        self.permission, self.default = "READ", "main"
        self.fails = {}  # query -> gh's message
        self.calls = []

    def call(self, _gh, query, variables):
        self.calls.append((query, variables))
        assert (variables["o"], variables["r"]) == ("acme", "widgets")
        if query in self.fails:
            raise Refused(self.fails[query])
        return {ghql.REPO: self.repo, ghql.LIST: self.list, ghql.PULL: self.pull, ghql.THREADS: self.threads,
                ghql.BLOBS: self.blobs}[query](variables)

    def repo(self, _):
        return {"isPrivate": True, "viewerPermission": self.permission,
                "defaultBranchRef": self.default and {"name": self.default}}

    def list(self, v):
        assert set(v) == {"o", "r", "b", "a"}
        at = int(v["a"].removeprefix("page")) if v["a"] else 0
        first_read = sum(q == ghql.LIST and not w["a"] for q, w in self.calls) == 1
        page = self.pages[at] if at or first_read or self.first_again is None else self.first_again
        more = at + 1 < len(self.pages)
        return {"pullRequests": {"pageInfo": {"hasNextPage": more, "endCursor": f"page{at + 1}" if more else "end"},
                                 "nodes": page}}

    def pull(self, v):
        return {"pullRequest": self.pulls.get(v["n"])}

    def threads(self, v):
        return {"pullRequest": {"reviewThreads": self.more_threads[v["a"]]}}

    def blobs(self, v):
        return {f"b{i}": self.files.get(v[f"e{i}"]) for i in range(10)}

    def sent(self, query):
        return [v for q, v in self.calls if q == query]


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
    monkeypatch.setattr(ghql, "find", lambda: "fake-gh")
    monkeypatch.setattr(ghql, "check_syntax", lambda _: None)
    monkeypatch.setattr(ghql, "sign_in", lambda exe, users: (users[0], ghql.Gh(exe, {})))
    monkeypatch.setattr(ghql, "call", github.call)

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
    case("repo-two", {"repo": ["acme/widgets", "acme/gears"]}, "repo takes one value"),
    case("gh-user-option", {"gh_user": ["dev1", "--web"]}, "gh_user '--web' is not a GitHub login"),
    case("team-in-one-line", {"team": "dev1, rev1"}, "team item 'dev1, rev1' is not a GitHub login"),
    case("team-at", {"team": ["dev1", "@rev1"]}, "team item '@rev1'"),
    case("cutoff-no-day", {"merged_before": "2026-02-30"}, "merged_before '2026-02-30' is not a date"),
    case("cutoff-short", {"merged_before": "2026-6-1"}, "is not a date"),
    case("cutoff-basic-form", {"merged_before": "20260601"}, "is not a date"),
    case("cutoff-comment", {"merged_before": "2026-06-01 # hold-out"}, "is not a date"),
    case("cutoff-none-case", {"merged_before": "None"}, "is not a date"),
    case("cutoff-two", {"merged_before": ["2026-06-01", "2026-07-01"]}, "merged_before takes one value"),
    case("backfill-zero", {"backfill": "0"}, "is not a number from 1 to 100"),
    case("backfill-over", {"backfill": "101"}, "is not a number from 1 to 100"),
    case("base-ref", {"base": "refs/heads/main"}, "is not a branch name"),
    case("base-quoted", {"base": '"main"'}, "is not a branch name"),
    case("base-space", {"base": "main dev"}, "is not a branch name"),
])
def test_refused_parameters(ask, params, said):
    assert said in refusal(ask("check", **params))
    assert ask.github.calls == []


@pytest.mark.checks("github-prs/cutoff-repeated")
def test_a_second_hold_out_line_refuses(ask):
    """The first line would win: here, lifting the hold-out."""
    text = instance_text(INSTANCE).replace("merged_before: 2026", "merged_before: none\nmerged_before: 2026", 1)
    assert "merged_before stands more than once" in refusal(ask("list", "backfill", text=text))
    assert ask.github.calls == []


@pytest.mark.parametrize("between", [case("fence-nbsp", "---\u00a0"), case("fence-control", "---\x1c"),
                                     case("fence-lone-cr", "note: x\r---")])
def test_the_frontmatter_ends_where_the_parser_ends_it(ask, between):
    text = instance_text(INSTANCE).replace("merged_before: 2026", f"merged_before: none\n{between}\nmerged_before: 2026", 1)
    assert "merged_before stands more than once" in refusal(ask("check", text=text))


@pytest.mark.parametrize("line, said", [
    case("team-repeated", "team:\n  - stranger1", "team stands more than once"),
    case("base-repeated", "base: main", "base stands more than once"),
    case("cutoff-and-list", "merged_before: none\n  - 2026-06-01", "merged_before has both a value and a list"),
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
    case("cutoff-lifted", {"merged_before": "none"}),
])
def test_accepted_parameters(ask, params):
    assert ask("check", **params).rc == 0


# --- check -----------------------------------------------------------------------------

@pytest.mark.checks("github-prs/check")
def test_check(ask):
    assert lines(ask("check")) == [
        "account: dev1",
        "repository: acme/widgets (private), default branch main; GraphQL answers",
        "base: main",
        "team: 3 logins",
        "hold-out: nothing merged, written or edited on or after 2026-06-01 (UTC)"]
    assert [q for q, _ in ask.github.calls] == [ghql.REPO]


@pytest.mark.checks("github-prs/check-no-hold-out")
def test_check_without_hold_out(ask):
    assert "hold-out: none" in lines(ask("check", merged_before="none"))


@pytest.mark.parametrize("permission, warned", [
    case("check-read", "READ", False), case("check-triage", "TRIAGE", False), case("check-write", "WRITE", True),
    case("check-maintain", "MAINTAIN", True), case("check-admin", "ADMIN", True)])
def test_check_warns_of_a_token_that_can_push(ask, permission, warned):
    ask.github.permission = permission
    assert any(line.startswith("warning: ") for line in lines(ask("check"))) == warned


@pytest.mark.parametrize("env, there", [case("check-in-cloud", {"CLAUDE_CODE_REMOTE": "true"}, True),
                                        case("check-fails-locally", {}, False)])
def test_check_when_graphql_is_refused(ask, env, there):
    ask.github.fails[ghql.REPO] = "gh: Forbidden (HTTP 403)"
    message = refusal(ask("check", env=env))
    assert "gh: Forbidden (HTTP 403)" in message
    assert message.startswith("not available in this session") == there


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
        merged(6, "2026-05-19", who={"login": "helper", "__typename": "Bot"}), merged(5, "2026-05-18", who="helper"),
        merged(4, "2026-05-17", who=None), merged(3, "2026-05-16", who="REV1")]]
    assert numbers(ask("list", "backfill")) == [3, 6, 8]
    assert numbers(ask("list", "backfill", merged_before="none")) == [3, 6, 8, 9]
    assert numbers(ask("list", "backfill", team=["other1"])) == [7]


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


@pytest.mark.checks("github-prs/list-base")
def test_base(ask):
    ask("list", "backfill", base="release/2")
    assert [q for q, _ in ask.github.calls] == [ghql.LIST, ghql.LIST]
    assert {v["b"] for v in ask.github.sent(ghql.LIST)} == {"release/2"}


@pytest.mark.checks("github-prs/list-default-base")
def test_default_base(ask):
    """Never null, which GitHub reads as every branch."""
    ask.github.default = "trunk"
    ask("list", "backfill", base="")
    assert {v["b"] for v in ask.github.sent(ghql.LIST)} == {"trunk"}
    ask.github.default = None
    assert "has no default branch" in refusal(ask("list", "backfill", base=""))


def read(ask):
    """The pages read, by their cursors."""
    return [v["a"] for v in ask.github.sent(ghql.LIST)]


@pytest.mark.checks("github-prs/walk-cursor-stops")
def test_walk_stops_past_the_cursor(ask):
    """An update at the cursor's own time doesn't stop it; an older one does."""
    ask.github.pages = [[merged(5, "2026-05-09"), merged(4, "2026-05-05")], [merged(3, "2026-05-05"), merged(2, "2026-05-04")],
                        [merged(1, "2026-05-03")]]
    assert numbers(ask("list", "2026-05-05T08:00:00Z")) == [3, 4, 5]
    assert read(ask) == [None, "page1", None]


@pytest.mark.checks("github-prs/walk-backfill-stops")
def test_walk_stops_past_the_backfill(ask):
    """Two are found on page 1, but one merged later may stand on page 2:
    only an update older than the older of the two ends the walk."""
    ask.github.pages = [[merged(1, "2026-04-01", "2026-05-30"), merged(2, "2026-04-02", "2026-05-29")],
                        [merged(4, "2026-05-08"), merged(3, "2026-05-07")], [merged(6, "2026-05-06"), merged(5, "2026-05-05")],
                        [merged(7, "2026-05-01")]]
    assert numbers(ask("list", "backfill", backfill="2")) == [3, 4]
    assert read(ask) == [None, "page1", "page2", None]


@pytest.mark.checks("github-prs/walk-backfill-short")
def test_walk_reads_all_for_a_short_backfill(ask):
    """Held-out and other people's pull requests don't count towards it."""
    ask.github.pages = [[merged(9, "2026-06-02"), merged(4, "2026-05-08")], [merged(3, "2026-05-07", who="other1")],
                        [merged(2, "2026-05-06")]]
    assert numbers(ask("list", "backfill", backfill="3")) == [2, 4]
    assert read(ask) == [None, "page1", "page2", None]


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
    case("node-no-time", {**merged(4, "2026-05-08"), "mergedAt": None}, "#4 a merge or update time"),
    case("node-other-time", merged(4, "2026-05-08T08:00:00.5Z"), "#4 a merge or update time"),
    case("node-null", None, "leaves out a pull request"),
])
def test_a_node_the_walk_cannot_trust(ask, node, said):
    ask.github.pages = [[merged(5, "2026-05-09"), node]]
    assert said in refusal(ask("list", "backfill"))


# --- fetch -----------------------------------------------------------------------------

SECRET = {"title": "Hidden title", "author": user("stranger1")}


@pytest.mark.parametrize("facts, params, said", [
    case("fetch-missing", None, {}, "#412 is not a pull request of acme/widgets."),
    case("fetch-open", {"mergedAt": None, **SECRET}, {}, "#412 is not merged."),
    case("fetch-held-out", {"mergedAt": AFTER, **SECRET}, {}, "#412 is held out: it was merged on or after merged_before (2026-06-01)."),
    case("fetch-other-time", {"mergedAt": "yesterday", **SECRET}, {}, "GitHub gives #412 a merge time in a form this wrapper doesn't know."),
    case("fetch-not-team", SECRET, {}, "#412 is not by a login on the team list."),
    case("fetch-left-team", {}, {"team": ["rev1"]}, "#412 is not by a login on the team list."),
    case("fetch-no-account", {"author": None}, {}, "#412 is not by a login on the team list."),
    case("fetch-other-base", {"baseRefName": "stranger1-dev"}, {}, "#412 was merged into another branch than base (main)."),
    case("fetch-not-default-base", {"baseRefName": "old"}, {"base": ""}, "#412 was merged into another branch than base (main)."),
])
def test_fetch_refuses(ask, facts, params, said):
    """By a rule: no title, no account, no file text asked for."""
    write(ask.cache / "pr-412.txt", "an older record")
    ask.github.pulls = {} if facts is None else {412: pull(**facts)}
    assert refusal(ask("fetch", 412, **params)) == said
    assert ask.github.sent(ghql.BLOBS) == []
    assert not (ask.cache / "pr-412.txt").exists()


def reviewed(*threads, **facts):
    return pull(reviewThreads=nodes(threads), **facts)


@pytest.mark.checks("github-prs/fetch-record")
def test_fetch_prints_the_record(ask):
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "Limit this, @Dev1.", line=1)))}
    ask.github.files = sides(blob("while True:\n"), blob("while early:\n"))
    text = "\n".join(lines(ask("fetch", 412)))
    assert text.startswith("#412 Retry the upload on a 503 (merged 2026-05-04)\n")
    assert "  [reviewer-1, team] Limit this, @author.\n" in text
    assert "    -while True:\n    +while early:" in text
    assert not (ask.cache / "pr-412.txt").exists()


@pytest.mark.checks("github-prs/fetch-hold-out-lifted")
def test_fetch_without_a_hold_out(ask):
    ask.github.pulls = {412: pull(mergedAt=AFTER)}
    assert lines(ask("fetch", 412, merged_before="none"))[0].endswith("(merged 2026-06-01)")


@pytest.mark.checks("github-prs/fetch-withheld-text")
def test_fetch_withholds_late_texts(ask):
    """A late thread's file isn't even asked for."""
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "Later thought", at=AFTER)))}
    text = "\n".join(lines(ask("fetch", 412)))
    assert "Later thought" not in text and "withheld: 1 text " in text
    assert ask.github.sent(ghql.BLOBS) == []


@pytest.mark.checks("github-prs/blobs-batches")
def test_blobs_in_tens(ask):
    """Six files, two sides each, one of them commented twice: 12 distinct
    expressions in two calls, the rest of the second empty."""
    paths = [f"core/f{n}.py" for n in range(6)]
    ask.github.pulls = {412: reviewed(*(thread(line_comment(user("rev1"), "x", line=1), path=p) for p in [*paths, paths[0]]))}
    ask.github.files = {k: v for p in paths for k, v in sides(blob("a\n"), blob("b\n"), path=p).items()}
    assert lines(ask("fetch", 412)).count("    +b") == 7
    sent = [[v[f"e{i}"] for i in range(10)] for v in ask.github.sent(ghql.BLOBS)]
    assert sorted(sum(sent, [])) == sorted([""] * 8 + [f"{o}:{p}" for o in (OID, HEAD) for p in paths])
    assert sent[1][2:] == [""] * 8


def thread_page(*names, after=None):
    """One page of threads, one per file name, of 3 in all."""
    return {**nodes([thread(line_comment(user("rev1"), "x", line=1), path=n) for n in names], 3),
            "pageInfo": {"hasNextPage": bool(after), "endCursor": after}}


@pytest.mark.checks("github-prs/fetch-all-threads")
def test_threads_of_every_page(ask):
    """A later page's thread has its change too."""
    ask.github.pulls = {412: pull(reviewThreads=thread_page("a.py", after="c1"))}
    ask.github.more_threads = {"c1": thread_page("b.py", after="c2"), "c2": thread_page("c.py")}
    ask.github.files = sides(blob("old\n"), blob("new\n"), path="c.py")
    shown = lines(ask("fetch", 412))
    assert [x for x in shown if x.startswith("thread")] == ["thread 1: a.py:1", "thread 2: b.py:1", "thread 3: c.py:1"]
    assert "    +new" in shown
    assert [v["a"] for v in ask.github.sent(ghql.THREADS)] == ["c1", "c2"]


@pytest.mark.checks("github-prs/fetch-thread-pages-max")
def test_thread_pages_have_a_limit(ask):
    """What lies past it is counted, not hidden."""
    ask.github.pulls = {412: pull(reviewThreads={**thread_page("a.py", after="c"), "totalCount": 9})}
    ask.github.more_threads = {"c": thread_page("b.py", after="c")}
    assert "threads (5 of 9):" in lines(ask("fetch", 412))
    assert len(ask.github.sent(ghql.THREADS)) == ghql.THREAD_PAGES - 1


@pytest.mark.checks("github-prs/fetch-thread-page-fails")
def test_a_thread_page_that_fails(ask):
    """No record with a part of the threads."""
    ask.github.pulls = {412: pull(reviewThreads=thread_page("a.py", after="c1"))}
    ask.github.fails[ghql.THREADS] = "gh: rate limited"
    assert refusal(ask("fetch", 412)) == "gh: rate limited"


@pytest.mark.checks("github-prs/blobs-missing")
def test_a_missing_file_is_no_failure(ask):
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev1"), "x")))}
    assert "  change near it: not compared (commit gone)" in lines(ask("fetch", 412))


LONG = pull(comments=nodes([comment(user("rev1"), "word " * 250, at=BEFORE)] * 20))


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


@pytest.mark.parametrize("fails, over", [case("fetch-blobs-fail", ghql.BLOBS, {}), case("fetch-pull-fails", ghql.PULL, {}),
                                         case("fetch-repo-fails", ghql.REPO, {"base": ""})])
def test_nothing_is_written_when_fetch_fails(ask, fails, over):
    ask.github.pulls = {412: {**LONG, "reviewThreads": nodes([thread(line_comment(user("rev1"), "x"))])}}
    ask.github.fails[fails] = "gh: Resource not accessible (HTTP 403)"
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
    monkeypatch.setattr(ghql, "sign_in", lambda *_: write(path, "someone's") and ("dev1", ghql.Gh("fake-gh", {})))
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

THREAD = thread(line_comment(user("rev1"), "x"))


@pytest.mark.parametrize("facts", [
    case("form-title", {"title": None}), case("form-title-type", {"title": 7}), case("form-merged", {"mergedAt": 7}),
    case("form-author", {"author": "dev1"}), case("form-login", {"author": {"login": None}}),
    case("form-head", {"headRefOid": None}), case("form-connection", {"reviews": []}),
    case("form-count", {"comments": {"nodes": []}}), case("form-node", {"files": nodes(["a.py"])}),
    case("form-thread-path", {"reviewThreads": nodes([{**THREAD, "path": None}])}),
    case("form-thread-comments", {"reviewThreads": nodes([{**THREAD, "comments": None}])}),
    case("form-line", {"reviewThreads": nodes([thread(line_comment(user("rev1"), "x", line="1"))])}),
    case("form-commit", {"reviewThreads": nodes([thread(line_comment(user("rev1"), "x", oid=5))])}),
])
def test_a_pull_request_of_another_form(ask, facts):
    ask.github.pulls = {412: pull(**facts)}
    assert refusal(ask("fetch", 412)) == "GitHub's reply has a form this wrapper doesn't know."


@pytest.mark.parametrize("name", [case("form-lacks-" + n.lower(), n) for n in ("mergedAt", "author", "baseRefName", "reviews")])
def test_a_missing_field_is_not_null(ask, name):
    """Without mergedAt a pull request would pass for one not merged."""
    ask.github.pulls = {412: {k: v for k, v in pull().items() if k != name}}
    assert refusal(ask("fetch", 412)) == "GitHub's reply has a form this wrapper doesn't know."


@pytest.mark.checks("github-prs/form-nulls")
def test_every_null_github_allows(ask):
    """A null connection, node or author is no failure."""
    ask.github.pulls = {412: pull(
        body=None, headRefName=None, closingIssuesReferences=None, files=None, reviews=nodes([None]),
        comments=nodes([{**comment(None, None), "lastEditedAt": None}]),
        reviewThreads=nodes([None, thread(line_comment(None, None, line=None, oid=None, state=None), diffSide=None)]))}
    assert lines(ask("fetch", 412))


# --- resolve ---------------------------------------------------------------------------

@pytest.mark.checks("github-prs/resolve")
def test_resolve(ask):
    """As it stands in `sources:`; the title as fetch shows it."""
    ask.github.pulls = {412: reviewed(thread(line_comment(user("rev2"), "x")), title='Say "no" to C:\\ @rev2\n')}
    assert lines(ask("resolve", 412)) == [
        r'"GitHub PR widgets: #412 Say \"no\" to C:\\ @other\\u000a (merged 2026-05-04)"']
    assert [q for q, _ in ask.github.calls] == [ghql.PULL]


@pytest.mark.checks("github-prs/one-title")
def test_one_title(ask):
    """list, fetch and resolve print the same, whoever took part and whatever is withheld."""
    title, shown = "@late6 for @rev1, @dev1 and @nobody", "@other for @team-member, @author and @other"
    ask.github.pulls = {412: pull(title=title, reviews=nodes([review(user("late6"), "x", at=AFTER), review(user("rev1"), "y")]))}
    ask.github.pages = [[merged(412, "2026-05-04", title=title)]]
    assert lines(ask("list", "backfill"))[0].endswith(f"Z {shown}")
    for cutoff in ("2026-06-01", "none"):
        for op in ("fetch", "resolve"):
            assert f"#412 {shown} (merged 2026-05-04)" in lines(ask(op, 412, merged_before=cutoff))[0]


@pytest.mark.checks("github-prs/resolve-left-team")
def test_resolve_after_the_author_left(ask):
    ask.github.pulls = {412: pull()}
    assert ask("resolve", 412, team=["rev1"]).rc == 0


@pytest.mark.parametrize("facts, said", [
    case("resolve-missing", None, "#412 is not a pull request of acme/widgets."),
    case("resolve-open", {"mergedAt": None, **SECRET}, "#412 is not merged."),
    case("resolve-held-out", {"mergedAt": AFTER, **SECRET}, "#412 is held out: it was merged on or after merged_before (2026-06-01)."),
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
    source = SimpleNamespace(team=["dev1"], cutoff=None, backfill=1)
    newest = ghql.Merged(5, "x", "2026-05-09T08:00:00Z", "2026-05-09T09:00:00Z", user("dev1"))
    last = ghql.Merged(4, "x", "2026-05-01T08:00:00Z", updated, user("dev1"))
    assert prs._reaches_back(source, [newest, last], what) == stops
