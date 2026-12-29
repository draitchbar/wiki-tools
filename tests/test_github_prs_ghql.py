"""github-prs' ghql.py: the queries are reads, `call` starts gh one way
only, and what it makes of gh's replies. In-process, with wrapperlib's `run`,
`tool` and `pick_account` replaced: no gh is ever started
(test_github_prs_process.py has the process boundary)."""

import json
import re

import pytest
import wrapperlib
from wrapperlib import Refused

from conftest import PLUGIN
from github_prs_story import OID, PATH, nodes, pull
from test_github_prs import case, ghql, merged

GH = ghql.Gh("/fake/gh", {"GH_TOKEN": "fake-token"})
QUERIES = {"PULL": ghql.PULL, "THREADS": ghql.THREADS, "BLOBS": ghql.BLOBS, "LIST": ghql.LIST, "REPO": ghql.REPO}


class FakeRun:
    """wrapperlib.run: keeps what it was given, answers `reply`."""

    def __init__(self):
        self.reply, self.calls = (0, b"{}", b""), []

    def __call__(self, argv, env, data=b"", timeout=None):
        self.calls.append((argv, env, data, timeout))
        return self.reply

    def answers(self, repository):
        self.reply = (0, json.dumps({"data": {"repository": repository}}).encode(), b"")


@pytest.fixture
def run(monkeypatch):
    fake = FakeRun()
    monkeypatch.setattr(wrapperlib, "run", fake)
    return fake


# --- read-only ---------------------------------------------------------------------------

@pytest.mark.parametrize("query", [case("query-" + name.lower(), text) for name, text in QUERIES.items()])
def test_each_query_only_reads(query):
    assert query.startswith("query(")
    assert len(re.findall(r"^\s*(?:query|mutation|subscription)\b", query, re.M)) == 1


@pytest.mark.checks("github-prs/no-mutation")
def test_no_mutation_in_the_module():
    text = (PLUGIN / "sources/github-prs/ghql.py").read_text(encoding="utf-8").lower()
    assert "mutation" not in text and "subscription" not in text


@pytest.mark.checks("github-prs/constant-arguments")
def test_every_read_uses_the_constant_arguments(run):
    run.answers({"isPrivate": False, "viewerPermission": "READ", "defaultBranchRef": None, "pullRequest": None, "b0": None,
                 "pullRequests": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}})
    ghql.repository(GH, "acme/widgets")
    ghql.pull(GH, "acme/widgets", 412)
    ghql.blobs(GH, "acme/widgets", [f"{OID}:{PATH}"])
    ghql.merged_page(GH, "acme/widgets", "main", "")
    argvs, envs, bodies, timeouts = zip(*run.calls, strict=True)
    assert set(map(tuple, argvs)) == {("/fake/gh", "api", "graphql", "--hostname", "github.com", "--input", "-")}
    assert all(env is GH.env for env in envs) and set(timeouts) == {90}
    sent = [json.loads(b) for b in bodies]
    assert [s["query"] for s in sent] == [ghql.REPO, ghql.PULL, ghql.BLOBS, ghql.LIST]
    names = {"o": "acme", "r": "widgets"}
    assert [s["variables"] for s in sent] == [
        names, {**names, "n": 412}, {**names, "e0": f"{OID}:{PATH}", **{f"e{i}": "" for i in range(1, 10)}},
        {**names, "b": "main", "a": None}]


@pytest.mark.parametrize("name", [case("variables-" + n.lower(), n) for n in QUERIES])
def test_the_variables_are_those_the_query_declares(name, run):
    run.answers({"pullRequest": None, "b0": None, "pullRequests": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []},
                 "isPrivate": True, "viewerPermission": "READ", "defaultBranchRef": None})
    if name == "THREADS":
        run.answers({"pullRequest": pull(reviewThreads={**nodes([]), "pageInfo": {"hasNextPage": True, "endCursor": "c"}})})
    {"REPO": lambda: ghql.repository(GH, "a/b"), "THREADS": lambda: ghql.pull(GH, "a/b", 1), "PULL": lambda: ghql.pull(GH, "a/b", 1),
     "BLOBS": lambda: ghql.blobs(GH, "a/b", [f"{OID}:x"]), "LIST": lambda: ghql.merged_page(GH, "a/b", "m", "")}[name]()
    sent = {s["query"]: s["variables"] for s in (json.loads(c[2]) for c in run.calls)}
    declared = re.findall(r"\$(\w+):", QUERIES[name].split("{", 1)[0])
    assert sorted(sent[QUERIES[name]]) == sorted(declared)


# --- replies ------------------------------------------------------------------------------

MISSING = {"type": "NOT_FOUND", "path": ["repository", "pullRequest"], "message": "Could not resolve to a PullRequest"}
NO_REPO = {"type": "NOT_FOUND", "path": ["repository"], "message": "Could not resolve to a Repository"}


def reply(**body):
    return json.dumps(body).encode()


@pytest.mark.parametrize("answer, said", [
    case("reply-last-line", (1, b"", b"a warning\ngh: Not Found (HTTP 404)\n\n"), "gh: Not Found (HTTP 404)"),
    case("reply-exit-beats-data", (1, reply(data={"repository": {}}), b"gh: rate limit\n"), "gh: rate limit"),
    case("reply-silent-exit", (4, b"", b""), "gh ended with exit code 4."),
    case("reply-errors", (0, reply(data={"repository": {}}, errors=[{"message": "Try again"}]), b""), "Try again"),
    case("reply-errors-odd", (0, reply(errors="x"), b""), "GitHub answered with an error."),
    case("reply-no-repository", (1, reply(data={"repository": None}, errors=[NO_REPO]), b"gh: no Repository\n"), "gh: no Repository"),
    case("reply-missing-and-more", (0, reply(data={}, errors=[MISSING, NO_REPO]), b""), "Could not resolve to a PullRequest"),
    case("reply-not-json", (0, b"<html>", b""), "gh's reply is not JSON."),
    case("reply-not-utf8", (0, b"\xff\xfe\xfd", b""), "gh's reply is not JSON."),
    case("reply-a-list", (0, b"[]", b""), "gh's reply is not JSON."),
    case("reply-no-data", (0, b"{}", b""), "GitHub's reply has no data."),
    case("reply-null-repository", (0, reply(data={"repository": None}), b""), "GitHub's reply has no repository."),
    case("reply-long", (1, b"", b"gh: " + b"x" * 400), "gh: " + "x" * 296),
    case("reply-control", (1, b"", b"gh: \x1b[31mred\x07\n"), "gh:  [31mred"),
])
def test_refused_replies(run, answer, said):
    run.reply = answer
    with pytest.raises(Refused) as e:
        ghql.call(GH, ghql.REPO, {})
    assert str(e.value).strip() == said


@pytest.mark.checks("github-prs/reply-no-such-pull")
def test_a_number_that_is_no_pull_request(run):
    """gh exits 1 for it, with GitHub's reply on stdout."""
    run.reply = (1, reply(data={"repository": {"pullRequest": None}}, errors=[MISSING]), b"gh: Could not resolve\n")
    assert ghql.pull(GH, "acme/widgets", 99) is None


@pytest.mark.checks("github-prs/blobs-odd-commit")
def test_only_a_commit_and_a_path_are_asked_for(run):
    for expr in ("main:core/a.py", f"{OID}:", OID, ""):
        with pytest.raises(Refused):
            ghql.blobs(GH, "acme/widgets", [f"{OID}:ok.py", expr])
    assert run.calls == []


@pytest.mark.checks("github-prs/blobs-lacking")
def test_a_reply_without_a_file_asked_for(run):
    """Not the same as null, which is a file GitHub doesn't have."""
    run.answers({"b0": None})
    assert ghql.blobs(GH, "acme/widgets", [f"{OID}:a"]) == {f"{OID}:a": None}
    with pytest.raises(Refused, match="a form this wrapper"):
        ghql.blobs(GH, "acme/widgets", [f"{OID}:a", f"{OID}:b"])


@pytest.mark.parametrize("read, repository", [
    case("form-no-pull", lambda: ghql.pull(GH, "a/b", 1), {}),
    case("form-no-thread-page-info", lambda: ghql.pull(GH, "a/b", 1),
         {"pullRequest": pull(reviewThreads={"totalCount": 101, "nodes": []})}),
    case("form-no-visibility", lambda: ghql.repository(GH, "a/b"), {"viewerPermission": "READ"}),
    case("form-branch", lambda: ghql.repository(GH, "a/b"), {"isPrivate": True, "defaultBranchRef": {}}),
    case("form-blob-lacks-cut", lambda: ghql.blobs(GH, "a/b", [f"{OID}:x"]), {"b0": {"text": "x"}}),
    case("form-blob", lambda: ghql.blobs(GH, "a/b", [f"{OID}:x"]), {"b0": {"text": 5}}),
    case("form-no-page-info", lambda: ghql.merged_page(GH, "a/b", "m", ""), {"pullRequests": {"nodes": []}}),
    case("form-no-more", lambda: ghql.merged_page(GH, "a/b", "m", ""), {"pullRequests": {"pageInfo": {}, "nodes": []}}),
    case("form-no-nodes", lambda: ghql.merged_page(GH, "a/b", "m", ""), {"pullRequests": {"pageInfo": {"hasNextPage": False}}}),
    case("form-no-updated", lambda: ghql.merged_page(GH, "a/b", "m", ""), {"pullRequests": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [{k: v for k, v in merged(4, "2026-05-08").items() if k != "updatedAt"}]}}),
    case("form-number", lambda: ghql.merged_page(GH, "a/b", "m", ""),
         {"pullRequests": {"pageInfo": {"hasNextPage": False}, "nodes": [{**merged(4, "2026-05-08"), "number": True}]}}),
])
def test_a_reply_of_another_form(run, read, repository):
    """Above all nothing that would end a list early without a word."""
    run.answers(repository)
    with pytest.raises(Refused, match="a form this wrapper doesn't know"):
        read()


@pytest.mark.checks("github-prs/blobs-folder")
def test_a_folder_has_no_text(run):
    run.answers({"b0": {}})
    assert ghql.blobs(GH, "acme/widgets", [f"{OID}:core"]) == {f"{OID}:core": {}}


@pytest.mark.checks("github-prs/page-cursor")
def test_the_next_pages_cursor(run):
    def page(**info):
        run.answers({"pullRequests": {"pageInfo": info, "nodes": [merged(4, "2026-05-08")]}})
        return ghql.merged_page(GH, "acme/widgets", "main", "Y3Vy")

    assert page(hasNextPage=True, endCursor="Y3Vyc29yOnYy==").after == "Y3Vyc29yOnYy=="
    assert json.loads(run.calls[0][2])["variables"]["a"] == "Y3Vy"
    assert page(hasNextPage=False, endCursor="Y3Vyc29yOnYy==").after == ""
    for bad in (None, "", "a b", "x" * 501):
        with pytest.raises(Refused, match="no usable cursor"):
            page(hasNextPage=True, endCursor=bad)


# --- gh and its account ------------------------------------------------------------------------

@pytest.mark.checks("github-prs/gh-missing")
def test_no_gh(monkeypatch):
    monkeypatch.setattr(wrapperlib, "tool", lambda _: None)
    with pytest.raises(Refused, match="'gh' not found on PATH"):
        ghql.find()


@pytest.mark.parametrize("gone, said", [
    case("help-api", "--input", "gh syntax changed (gh api: missing '--input')"),
    case("help-token", "--user", "gh syntax changed (gh auth token: missing '--user')"),
])
def test_changed_help(monkeypatch, gone, said):
    shown = "--hostname --input --user".replace(gone, "").encode()
    monkeypatch.setattr(wrapperlib, "run", lambda argv, env, timeout: (0, shown, b""))
    with pytest.raises(Refused) as e:
        ghql.check_syntax("/fake/gh")
    assert str(e.value).startswith(said)


@pytest.mark.parametrize("users, said", [
    case("no-token", ["dev1"], "gh has no token for account 'dev1' (gh auth status"),
    case("no-tokens", ["dev1", "dev2"], "gh has no token for any of the accounts 'dev1', 'dev2' (gh auth status"),
])
def test_no_token(monkeypatch, users, said):
    monkeypatch.setattr(wrapperlib, "pick_account", lambda _gh, _users: None)
    with pytest.raises(Refused) as e:
        ghql.sign_in("/fake/gh", users)
    assert str(e.value).startswith(said)
