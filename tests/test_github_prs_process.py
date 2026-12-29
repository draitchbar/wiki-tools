"""github-prs across the process boundary (docs/adr.md, 6): prs.py as
`wiki.py run` starts it, and the gh it starts, here always the fake one
(tests/sources/github-prs/fake_gh.py). A few cases; what prs.py and ghql.py
decide is in test_github_prs.py and test_github_prs_ghql.py.

Before anything runs, the run is aborted unless the fake is the gh that
wrapperlib.tool, the wrapper's own lookup, finds on the tests' PATH."""

import json
import os
import sys

import pytest
import wrapperlib

from conftest import IS_WIN, SCRIPTS_P, TESTS, call_main, git, posix, write
from test_github_prs import INSTANCE, ghql, instance_text

FAKE = TESTS / "sources/github-prs/fake_gh.py"
CONSTANT = ["api", "graphql", "--hostname", "github.com", "--input", "-"]
CALLERS = {"GH_HOST": "ghe.example.com", "GH_REPO": "acme/other", "GH_TOKEN": "callers-token", "GITHUB_TOKEN": "callers-token"}


def check(name):
    return pytest.mark.checks("github-prs/boundary-" + name)


@pytest.fixture(scope="module")
def prs_run(run, tmp_path_factory):
    """prs_run(*args, mode=) -> (Result, the fake gh's calls)."""
    t = tmp_path_factory.mktemp("ghprsp")
    launcher = t / "bin" / ("gh.cmd" if IS_WIN else "gh")
    write(launcher, f'@"{sys.executable}" "{FAKE}" %*\r\n' if IS_WIN else
          f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n').chmod(0o755)
    path = str(t / "bin") + os.pathsep + os.environ.get("PATH", "")
    git(t, "init", "-q", "wiki")
    write(t / "wiki/.claude/sources/instances/widgets.md", instance_text({**INSTANCE, "gh_user": ["dev9", "dev1"], "base": ""}))
    (t / "home").mkdir()
    found = []
    call_main(lambda _: found.append(wrapperlib.tool("gh")), [], cwd=t / "wiki", env={"PATH": path})
    if not found[0] or not os.path.samefile(found[0], launcher):
        pytest.exit("ABORT: the fake gh is not first on PATH; refusing to run github-prs tests against a real gh.", 3)
    log = t / "gh.log"

    def _run(*args, mode="ok"):
        log.unlink(missing_ok=True)
        r = run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "run", "github-prs", "prs.py",
                 "widgets", *args], cwd=t / "wiki",
                env={**CALLERS, "PATH": path, "HOME": posix(t / "home"), "FAKE_GH_LOG": posix(log), "FAKE_GH_MODE": mode})
        return r, [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    return _run


@check("fetch")
def test_fetch(prs_run):
    """The body on stdin, through a batch file on Windows; the arguments
    constant; the picked account's token and nothing of the caller's; the
    record's text as UTF-8."""
    r, calls = prs_run("fetch", "412")
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.decode("utf-8").startswith("#412 Retry the upload, også ved 503 (merged 2026-05-04)\n")
    tokens, sent = calls[:2], calls[2:]
    assert [c["args"] for c in tokens] == [["auth", "token", "--hostname", "github.com", "-u", u] for u in ("dev9", "dev1")]
    assert all(c["env"] == {"GH_PROMPT_DISABLED": "1"} for c in tokens)
    assert [c["args"] for c in sent] == [CONSTANT] * 2
    assert [c["input"] for c in sent] == [
        {"query": ghql.PULL, "variables": {"o": "acme", "r": "widgets", "n": 412}},
        {"query": ghql.REPO, "variables": {"o": "acme", "r": "widgets"}}]
    assert all(c["env"] == {"GH_TOKEN": "fake-token-dev1", "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1",
                            "NO_COLOR": "1"} for c in sent)


@check("check")
def test_check(prs_run):
    r, calls = prs_run("check")
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.startswith(b"account: dev1\nrepository: acme/widgets (private), default branch main")
    assert [c["args"] for c in calls[:2]] == [["api", "--help"], ["auth", "token", "--help"]]
    assert [c["env"] for c in calls[:2]] == [{}, {}]


@check("list")
def test_list(prs_run):
    r, calls = prs_run("list", "2026-05-04T08:00:00Z", "--max-pages=2")
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.decode("utf-8") == "#412 2026-05-04T08:00:00Z Retry the upload, også ved 503\n"
    assert all(c["args"] == CONSTANT for c in calls[2:]) and len(calls) == 5


@check("help-changed")
def test_changed_help(prs_run):
    r, calls = prs_run("check", mode="help")
    assert (r.rc, r.out) == (1, b"")
    assert r.err.startswith(b"github-prs: gh syntax changed (gh api: missing '--input').")
    assert len(calls) == 1


@check("errors")
def test_an_errors_reply(prs_run):
    r, _ = prs_run("fetch", "412", mode="errors")
    assert (r.rc, r.out, r.err) == (1, b"", b"github-prs: Resource not accessible\n")
