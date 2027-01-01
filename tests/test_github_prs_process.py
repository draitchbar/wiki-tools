"""github-prs across the process boundary (docs/adr.md, 6): prs.py as
`wiki.py run` starts it, and the gh it starts, here always the fake one
(tests/sources/github-prs/fake_gh.py). A few cases; what prs.py and rest.py
decide is in test_github_prs.py and test_github_prs_rest.py.

Before anything runs, the run is aborted unless the fake is the gh that
wrapperlib.tool, the wrapper's own lookup, finds on the tests' PATH."""

import json
import os
import shutil
import sys

import pytest
import wrapperlib

from conftest import IS_WIN, SCRIPTS_P, TESTS, call_main, cloud_on, git, posix, write
from test_github_prs import CONSTANT, FLAGS_CONSTANT, INSTANCE, instance_text, rest

FAKE = TESTS / "sources/github-prs/fake_gh.py"
WIDGETS = "repos/acme/widgets"
CLOUD = {"CLAUDE_CODE_REMOTE": "true"}
CALLERS = {"GH_HOST": "ghe.example.com", "GH_REPO": "acme/other", "GH_TOKEN": "callers-token", "GITHUB_TOKEN": "callers-token"}
UNSET = dict.fromkeys(("GH_PROMPT_DISABLED", "GH_NO_UPDATE_NOTIFIER", "NO_COLOR"))


def check(name):
    return pytest.mark.checks("github-prs/boundary-" + name)


@pytest.fixture(scope="module")
def prs_run(run, tmp_path_factory):
    """prs_run(*args, mode=, env=) -> (Result, the fake gh's calls)."""
    t = tmp_path_factory.mktemp("ghprsp")
    launcher = t / "bin" / ("gh.cmd" if IS_WIN else "gh")
    write(launcher, f'@"{sys.executable}" "{FAKE}" %*\r\n' if IS_WIN else
          f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n').chmod(0o755)
    path = str(t / "bin") + os.pathsep + os.environ.get("PATH", "")
    git(t, "init", "-q", "wiki")
    write(t / "wiki/.claude/sources/instances/widgets.md", instance_text({**INSTANCE, "gh_user": ["dev9", "dev1"], "base": ""}))
    cloud_on(t / "wiki")
    (t / "home").mkdir()
    found = []
    call_main(lambda _: found.append(wrapperlib.tool("gh")), [], cwd=t / "wiki", env={"PATH": path})
    if not found[0] or not os.path.samefile(found[0], launcher):
        pytest.exit("ABORT: the fake gh is not first on PATH; refusing to run github-prs tests against a real gh.", 3)
    log = t / "gh-calls"

    def _run(*args, mode="ok", env=None):
        shutil.rmtree(log, ignore_errors=True)
        log.mkdir()
        r = run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "run", "github-prs", "prs.py",
                 "widgets", *args], cwd=t / "wiki",
                env={**UNSET, **CALLERS, "PATH": path, "HOME": posix(t / "home"), "FAKE_GH_LOG": posix(log), "FAKE_GH_MODE": mode,
                     **(env or {})})
        return r, [json.loads(call.read_text(encoding="utf-8")) for call in sorted(log.iterdir())]

    return _run


@check("fetch")
def test_fetch(prs_run):
    """A path with odd characters, and the query on stdin, through a batch
    file on Windows; the picked account's token and nothing of the caller's;
    the record's text as UTF-8."""
    r, calls = prs_run("fetch", "412")
    assert (r.rc, r.err) == (0, b""), r
    text = r.out.decode("utf-8")
    assert text.startswith("#412 Retry the upload, også ved 503 (merged 2026-05-04)\n")
    assert "\nthread 1: kode/blå {owner} & 100%.py:1\n  resolved yes; outdated no; review -\n" in text
    assert "\n    -while True:\n    +while early:\n" in text
    tokens, sent = calls[:2], calls[2:]
    assert [c["args"] for c in tokens] == [["auth", "token", "--hostname", "github.com", "-u", u] for u in ("dev9", "dev1")]
    assert all(c["env"] == {"GH_PROMPT_DISABLED": "1"} for c in tokens)
    asked = [c for c in sent if c["args"] == FLAGS_CONSTANT]
    assert [c["input"] for c in asked] == [{"query": rest.FLAGS, "variables": {"o": "acme", "r": "widgets", "n": 412}}]
    gets = [c["args"] for c in sent if c not in asked]
    assert all(args[:7] == CONSTANT for args in gets)
    file = f"{WIDGETS}/contents/kode/bl%C3%A5%20%7Bowner%7D%20%26%20100%25.py"
    assert [args[8] for args in gets] == [f"{WIDGETS}/pulls/412", WIDGETS, *(f"{WIDGETS}/{part}" for part in (
        "pulls/412/reviews", "pulls/412/comments", "issues/412/comments", "pulls/412/files")), file, file]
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
    assert [c["args"][8] for c in calls[2:]] == [WIDGETS, f"{WIDGETS}/pulls", f"{WIDGETS}/pulls"]


@check("help-changed")
def test_changed_help(prs_run):
    r, calls = prs_run("check", mode="help")
    assert (r.rc, r.out) == (1, b"")
    assert r.err.startswith(b"github-prs: gh syntax changed (gh api: missing '--include').")
    assert len(calls) == 1


@check("errors")
def test_a_refused_get(prs_run):
    r, _ = prs_run("fetch", "412", mode="errors")
    assert (r.rc, r.out, r.err) == (1, b"", b"github-prs: gh: Resource not accessible (HTTP 403)\n")


@check("cloud")
def test_a_cloud_session(prs_run):
    """The environment's own token, given back to gh and never shown; only GETs."""
    r, calls = prs_run("fetch", "412", env=CLOUD)
    assert (r.rc, r.err) == (0, b""), r
    assert b"\n  flags: unknown; review -\n" in r.out and b"callers-token" not in r.out
    assert all(c["args"][:7] == CONSTANT for c in calls)
    assert [c["args"][8] for c in calls[:2]] == ["user", f"{WIDGETS}/pulls/412"]
    assert all(c["env"] == {"GH_TOKEN": "callers-token", "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1",
                            "NO_COLOR": "1"} for c in calls)


@check("not-attached")
def test_a_repository_not_attached(prs_run):
    r, _ = prs_run("check", mode="unattached", env=CLOUD)
    assert (r.rc, r.out, r.err) == (1, b"", b"github-prs: not attached: acme/widgets\n")
