"""codebase/git.py's fetch and status, and gh.py against a fake gh,
in-process (`codebase_story`). Every gh.py call runs with the fake first on
PATH, and the wrappers' own lookup is checked to find it first.

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history and the cache the earlier ones leave.
Each check is its own test, named by the literal first argument of
has/chk/eq. A status line is asked of the function that prints it
(`note`, `account`), and of a whole status once per kind."""

import os
import re
import subprocess
import sys
import time

from unittest.mock import patch

import pytest
import wrapperlib

from codebase_story import _same, build, gitrepo, names
from conftest import IS_WIN, story_assert, write

NAMES = names(__file__)


@pytest.fixture(scope="module")
def ctx(tmp_path_factory, run):
    return build(tmp_path_factory, run, "cbf")


@pytest.fixture(scope="module")
def story(ctx):
    c = ctx
    has, chk, eq, out, cbn = c.has, c.chk, c.eq, c.out, c.cbn
    ghn, ghx = c.ghn, c.ghx
    clone, cb, remote, inst, cache, c1 = c.clone, c.cb, c.remote, c.inst, c.cache, c.c1

    def note(key):
        """status's lines on the last fetch (Repo.fetch_note)."""
        return "\n" + c.call(lambda _: gitrepo.Repo(wrapperlib.instance(key, "codebase")).fetch_note() or 0, [])[0]

    def account():
        """status's line on the gh account (account_note), for hub's gh_user as the instance file has it."""
        def fn(_):
            wrapperlib.out(gitrepo.account_note(wrapperlib.instance("hub", "codebase").values("gh_user")))
            return 0
        return "\n" + c.call(fn, [])[0]

    # The build aborts the run unless the wrappers' own lookup finds the fake.
    found = c.wrapper_gh()
    chk("gh/fake-is-what-the-wrapper-runs", _same(found) == _same(c.fakegh), found)

    o = out("code", "status")
    has("codebase/status-never-fetched", o, "last fetch: none by git.py")
    has("codebase/status-outside-fetch", o, "outside git.py (e.g. by the user)")
    chk("codebase/status-no-gh-user-no-line", "gh account" not in o and "\nremote: origin " in o, o)
    has("codebase/fetch", out("code", "fetch"), "fetched origin (using the user's git credentials, started ")
    has("codebase/fetch-stamp", (cache / "last-fetch").read_text(), ", origin/main @")
    chk("codebase/fetch-marker-gone", not (cache / "fetch-running").exists())
    # The status right after a fetch (last fetch: completed, nothing else) is
    # read at the end, after the fetch that clears a failure.
    later = time.time() + 3600
    os.utime(clone / ".git/FETCH_HEAD", (later, later))
    has("codebase/status-outside-later", note("code"), "outside git.py (e.g. by the user)")
    # A fetch by git.py is running: its marker names a live process (this
    # one), which is what git.py tests.
    spid = str(os.getpid())
    cbm = cache / "fetch-running"
    write(cbm, "%s %d 2026-11-12 10:00\n" % (spid, int(time.time())))
    o = note("code")
    has("codebase/status-fetch-running", o, "fetch: running since 2026-11-12 10:00 (pid %s)" % spid)
    chk("codebase/status-running-no-outside", "outside git.py" not in o, o)
    o, rc = cbn("code", "fetch")
    has("codebase/fetch-refused-running", o, "a fetch is already running (started 2026-11-12 10:00")
    eq("codebase/fetch-refused-exit", 1, rc)
    chk("codebase/fetch-refused-keeps-marker", cbm.is_file())
    # Stale: the same live process, but the marker is over FETCH_MAX_AGE old
    # (a reused PID); then a process that is gone; then a garbled marker.
    write(cbm, "%s %d 2026-11-12 07:00\n" % (spid, int(time.time()) - 10800))
    has("codebase/status-fetch-stale-age", note("code"),
        "fetch: one started 2026-11-12 07:00 did not complete (its process is gone, or it is over 2 hours old); "
        "safe to fetch again")
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    spid = str(p.pid)
    chk("codebase/status-stale-dead-pid", not gitrepo.alive(p.pid) and gitrepo.alive(os.getpid()), spid)
    write(cbm, "%s %d 2026-11-12 10:00\n" % (spid, int(time.time())))
    has("codebase/status-fetch-stale-dead", note("code"), "fetch: one started 2026-11-12 10:00 did not complete")
    has("codebase/fetch-after-stale", out("code", "fetch"), "fetched origin")
    chk("codebase/fetch-after-stale-gone", not cbm.exists())
    write(cbm, "%d %d 2026-11-12 10:00\n" % (10 ** 20, int(time.time())))
    has("codebase/status-fetch-stale-huge-pid", note("code"), "fetch: one started 2026-11-12 10:00 did not complete")
    write(cbm, "garbled\n")
    has("codebase/status-fetch-stale-garbled", note("code"), "fetch: one started ? did not complete")
    cbm.unlink()
    # A failed fetch is recorded until the next one completes.
    remote.rename(cb / "remote.gone")
    o, rc = cbn("code", "fetch")
    eq("codebase/fetch-fails", 1, rc)
    # Without a gh account the failure may be the credentials: the hint stays.
    chk("codebase/fetch-fails-credentials-hint-kept", re.search(
        r"\ncodebase: fetch from 'origin' failed \(using the user's git credentials; started [0-9: -]{16}\)\. git "
        r"never prompts here: with an https GitHub remote, set gh_user in the instance, or fix the git "
        r"credentials\.\n$", o), o)
    chk("codebase/fetch-fails-marker-gone", not cbm.exists())
    has("codebase/status-fetch-failed", out("code", "status"), "fetch: the last attempt failed: ")
    # With a gh account the failure isn't about which credentials: git's own
    # first fatal: line is quoted (cut to 200 characters), in status too.
    o, rc = cbn("hub", "fetch")
    m = re.search(r"\ncodebase: (fetch from 'origin' failed \(using gh account reader; started ([0-9: -]{16})\): "
                  r"(fatal: [^\n]*[^.\n])\. See git's message above\.)\n$", o)
    said, t0, why = m.groups() if m else ("?", "?", "?")
    chk("codebase/fetch-fails-gh-account-no-credential-hint", rc == 1 and m and len(why) <= 200
        and o.startswith(why) and "set gh_user" not in o and "tok-reader" not in o, o)
    has("codebase/status-fetch-failed-git-reason", note("hub"),
        "\nfetch: the last attempt failed: %s: %s\n" % (t0, said))
    # git's line with a byte that is no UTF-8: recorded as it came, no crash.
    with patch.object(gitrepo, "said", lambda errs: "fatal: bad \udcff byte"):
        o, rc = cbn("hub", "fetch")
    chk("codebase/fetch-fails-non-utf8-recorded", rc == 1 and "fatal: bad \udcff byte. See git's message above." in o
        and b"fatal: bad \xff byte. See" in (cb / "home/.cache/wiki-sources/cbw/hub/fetch-failed").read_bytes()
        and "fatal: bad \udcff byte. See" in note("hub"), o)
    # Fix 3: git.py's failed fetch touched FETCH_HEAD, which is no fetch from
    # outside. The times are set here, so nothing rests on what git touches:
    # last-fetch, then FETCH_HEAD, then fetch-failed.
    now = time.time()
    fh = clone / ".git/FETCH_HEAD"
    for f, at in ((cache / "last-fetch", now - 200), (fh, now - 100), (cache / "fetch-failed", now)):
        os.utime(f, (at, at))
    o = note("code")
    chk("codebase/status-failed-fetch-not-outside", "outside git.py" not in o
        and "fetch: the last attempt failed: " in o, o)
    # Something else fetched after the failure: still said.
    os.utime(fh, (now + 100, now + 100))
    o = note("code")
    chk("codebase/status-outside-after-failed", "outside git.py (e.g. by the user)" in o
        and "fetch: the last attempt failed: " in o, o)
    (cb / "remote.gone").rename(remote)
    out("code", "fetch")
    o = out("code", "status")
    chk("codebase/status-fetch-failed-cleared", "last attempt failed" not in o, o)
    has("codebase/status-fetched", o, "last fetch: completed ")
    chk("codebase/status-fetched-quiet", o.count("fetch:") < 2 and "outside git.py" not in o, o)
    # A marker written on Windows ends in CR LF: the CR is not printed.
    stamp = (cache / "last-fetch").read_bytes()
    (cache / "last-fetch").write_bytes(b"2026-11-12 10:00, origin/main @ abc\r\n")
    has("codebase/status-marker-crlf", note("code"),
        "\nlast fetch: completed 2026-11-12 10:00, origin/main @ abc\n")
    (cache / "last-fetch").write_bytes(stamp)
    has("codebase/fetch-gh-user", out("hub", "fetch"), "using gh account reader")
    chk("codebase/fetch-gh-user-clears-failure", "last attempt failed" not in note("hub"))
    # Fix 1: status names the gh account that would be used (never its token):
    # the first of all the alternatives with one, so status passes them all.
    hub = inst / "hub.md"
    write(hub, hub.read_text().replace("gh_user: reader", "gh_user:\n  - nobody\n  - reader"))
    o = out("hub", "status")
    write(hub, hub.read_text().replace("gh_user:\n  - nobody\n  - reader", "gh_user: reader"))
    has("codebase/status-gh-account", o, "\ngh account: reader (the first of gh_user with a "
        "token here; for PR and issue operations, and for fetch with an https GitHub remote)\ncheckout: ")
    chk("codebase/status-gh-account-no-token-printed", "tok-" not in o, o)
    real = gitrepo.tool
    with patch.object(gitrepo, "tool", lambda name: None if name == "gh" else real(name)):
        has("codebase/status-gh-account-no-gh", account(), "\ngh account: none (gh not found on PATH)\n")
    write(hub, hub.read_text().replace("gh_user: reader", "gh_user: nobody"))
    has("codebase/fetch-no-token", out("hub", "fetch"), "using the user's git credentials")
    has("codebase/status-gh-account-none", account(), "\ngh account: none (gh has no token for nobody; PR "
        "and issue operations are off and fetch uses the user's git credentials; the user runs gh auth login)\n")
    # Alternatives: the first with a token.
    write(hub, hub.read_text().replace("gh_user: nobody", "gh_user:\n  - nobody\n  - other\n  - reader"))
    has("codebase/status-gh-account-second", account(), "\ngh account: other (the first of gh_user with ")
    write(hub, hub.read_text().replace("gh_user:\n  - nobody\n  - other\n  - reader", "gh_user:\n  - nobody\n  - -x"))
    o = account()
    # A word that is no login: gh.py refuses every call, so status says so,
    # whatever the other alternatives are (one valid beside it, or none).
    want = ("\ngh account: none (gh_user '-x' is not a GitHub login: PR and issue operations are off until the "
            "instance file is corrected)\n")
    has("codebase/status-gh-account-invalid-login", o, want)
    eq("codebase/status-gh-account-invalid-agrees-with-gh", "codebase-gh: gh_user '-x' is not a GitHub login.\n|1",
       "%s|%d" % ghn("hub", "pr", "12"))
    write(hub, hub.read_text().replace("gh_user:\n  - nobody\n  - -x", "gh_user:\n  - -x\n  - reader"))
    has("codebase/status-gh-account-invalid-before-valid", account(), want)
    write(hub, hub.read_text().replace("gh_user:\n  - -x\n  - reader", "gh_user: -x"))
    has("codebase/status-gh-account-all-invalid", account(), want)
    write(hub, hub.read_text().replace("gh_user: -x", "gh_user: reader"))
    o = ghn("hub", "pr-of", c1[:7])[0]
    me = "FAKE gh api -X GET repos/acme/widgets/commits/%s/pulls token=tok-reader" % c1
    has("gh/pr-of", o, "#3 %s (closed; merged 2026-01-02T03:04:05Z; https://github.com/acme/widgets/pull/3)\n" % me)
    has("gh/pr-of-token", o, "token=tok-reader")
    has("gh/pr-of-unmerged", o, "#4 open one (open; merged no; https://github.com/acme/widgets/pull/4)\n")
    o = ghn("hub", "pr", "12")[0]
    has("gh/pr", o, "FAKE gh pr view 12 -R acme/widgets --json")
    eq("gh/pr-format", "#12 FAKE gh pr view 12 -R acme/widgets --json number,title,author,state,mergedAt,url,body,"
       "files,reviews,comments token=tok-reader\nMERGED; merged 2026-01-02T03:04:05Z; by dev1; "
       "https://github.com/acme/widgets/pull/12\n\nWhy: speed.\r\nSee #7.\n\nFiles:\napp/src/A.java\nlib/B.java\n\n"
       "Reviews:\n- rev1 APPROVED: ok\n- null COMMENTED: \n\nComments:\n- dev2: thanks \u00e6\n", o)
    has("gh/pr-diff", ghn("hub", "pr-diff", "12")[0], "FAKE gh pr diff 12 -R acme/widgets --color never")
    o = ghn("hub", "pr-diff", "12", extra={"FAKE_GH_DIFF_LINES": "1502"})[0]
    chk("gh/pr-diff-cap", o.endswith("+line 1498\n(3 more diff lines not shown)\n"), o[-200:])
    has("gh/pr-search", ghn("hub", "pr-search", "payment routing")[0],
        "FAKE gh pr list -R acme/widgets --state all --search payment routing --limit 30")
    o = ghn("hub", "issue", "7")[0]
    has("gh/issue", o, "FAKE gh issue view 7 -R acme/widgets")
    has("gh/issue-format", o, "\nOPEN; by dev1; https://github.com/acme/widgets/issues/7\n\nnull\n\nComments:\n\n")
    has("gh/issue-search", ghn("hub", "issue-search", "is:open bug")[0],
        "FAKE gh issue list -R acme/widgets --state all --search is:open bug")
    o, rc = ghn("hub", "pr", "99")
    eq("gh/gh-fails-exit", "GraphQL: Could not resolve to a PullRequest with the number of 99.\n|1", "%s|%d" % (o, rc))
    has("gh/token-ignores-caller-env", ghn("hub", "pr-search", "x", extra={
        "GH_TOKEN": "leak", "GITHUB_TOKEN": "leak", "GH_HOST": "gh.invalid", "GH_REPO": "o/r"})[0], "token=tok-reader")
    eq("gh/refuse-no-gh-user", "1", ghx("code", "pr", "12"))
    code = inst / "code.md"
    write(code, code.read_text().replace("key: code\n", "key: code\ngh_user: reader\n", 1))
    eq("gh/refuse-not-github", "1", ghx("code", "pr", "12"))
    eq("gh/refuse-unknown-op", "1", ghx("hub", "pr-merge", "12"))
    eq("gh/refuse-bad-number", "1", ghx("hub", "pr", "-R"))
    eq("gh/refuse-bad-sha", "1 1", ghx("hub", "pr-of", "xyz") + " " + ghx("hub", "pr-of", "deadbeefdead"))
    eq("gh/refuse-extra-args", "1", ghx("hub", "pr", "12", "--web"))
    write(hub, hub.read_text().replace("gh_user: reader", "gh_user: nobody"))
    eq("gh/refuse-no-token", "1", ghx("hub", "pr", "12"))
    # gh_user alternatives: the first account with a token; none: off.
    write(hub, hub.read_text().replace("gh_user: nobody", "gh_user:\n  - nobody\n  - reader"))
    has("gh/account-first-missing", ghn("hub", "pr-search", "x")[0], "token=tok-reader")
    has("codebase/fetch-account-first-missing", out("hub", "fetch"), "using gh account reader")
    write(hub, hub.read_text().replace("  - reader", "  - nobody2"))
    o, rc = ghn("hub", "pr", "12")
    eq("gh/account-none", "codebase-gh: gh has no token for any of the accounts 'nobody', 'nobody2', so PR and issue "
       "context is off (gh auth status lists the accounts; the user logs in with gh auth login).\n|1",
       "%s|%d" % (o, rc))
    write(hub, hub.read_text().replace("gh_user:\n  - nobody\n  - nobody2", "gh_user: reader"))
    o, rc = ghn("hub", "pr", "12", extra={"FAKE_GH_SYNTAX": "changed"})
    chk("gh/refuse-changed-syntax", "syntax changed" in o and rc == 1, o)
    return c.st


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_codebase(name, story):
    story_assert(story, name)


@pytest.mark.checks("gh/refuse-batch-metachar")
def test_batch_metachar(ctx, story):
    """On Windows the fake is gh.cmd: a query with a cmd.exe metacharacter
    is refused before gh runs."""
    if not IS_WIN:
        pytest.skip("the fake is a batch file only on Windows")
    o, rc = ctx.ghn("hub", "pr-search", "a&b")
    assert (rc, "gh is a batch file" in o, "FAKE" in o) == (1, True, False), o


@pytest.mark.checks("codebase/fetch-every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == NAMES
