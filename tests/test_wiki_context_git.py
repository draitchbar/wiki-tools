"""wc_git.py, the wiki-context server's git reads: open_clone, and a
Clone's resolve, snapshot (the served set, the cache), last_changed,
is_ancestor and pushed, on the story's real repository (built once per
module, `built_wiki`), each held equal to the story's FakeSource (the
parity the query tests rely on). Failures never raise; a Clone's errors
never name the folder; the work tree and the inherited GIT_* are never
read. One module Clone where a case allows: git is what this costs."""

import sys
import time
from dataclasses import dataclass

import pytest
from wikiplugin.shared import wiki_settings

from conftest import git
from wiki_context_story import (
    FAKE_SHAS,
    NOT_SERVED,
    PAGES_C2,
    SYMLINK,
    WIKI_NAME,
    built_wiki,  # noqa: F401  (a fixture)
    fake_wiki,
    wc_git,
    wc_pages,
    wiki_copy,  # noqa: F401  (a fixture)
)

NAMES = ("C1", "side", "C2", "no-wiki")
UNKNOWN = "e5" * 20  # a sha in neither


def p(id_, *values):
    return pytest.param(*values, id="wc-git/" + id_)


def folder_of(path):
    return str(path).replace("\\", "/")


def config(built, ref="HEAD"):
    return wc_pages.Config(folder=folder_of(built.path), ref=ref)


def shas(built):
    """The format fields of a case: each commit's sha in full, as 12, as 7
    and as 8 upper-case digits; the fake's when built is None."""
    full = {n: (built.shas[n] if built else FAKE_SHAS[n]) for n in NAMES}
    forms = {"": lambda s: s, "12": lambda s: s[:12], "7": lambda s: s[:7], "U": lambda s: s[:8].upper()}
    return {n + suffix: form(s) for suffix, form in forms.items() for n, s in full.items()}


def to_real(built, value):
    """A FakeSource answer with its shas swapped for the real ones."""
    if isinstance(value, wc_pages.Commit):
        return wc_pages.Commit(built.real(value.sha), value.date)
    if isinstance(value, wc_pages.Change):
        return wc_pages.Change(built.real(value.sha), value.date)
    if isinstance(value, wc_pages.ToolError):
        fake, real = shas(None), shas(built)
        message = value.message
        for key in sorted(fake, key=lambda k: -len(fake[k])):
            message = message.replace(fake[key], real[key])
        return wc_pages.ToolError(message, value.kind)
    return value


def same(got, want):
    """got equals want, a ToolError's detail (git's stderr) aside."""
    if isinstance(got, wc_pages.ToolError):
        got = wc_pages.ToolError(got.message, got.kind)
    assert got == want


def no_folder(built, err):
    assert isinstance(err, wc_pages.ToolError)
    assert folder_of(built.path) not in err.message and str(built.path.parent) not in err.message
    assert "\n" not in err.message


@pytest.fixture(scope="module")
def clone(built_wiki):  # noqa: F811  (the fixture)
    got = wc_git.open_clone(config(built_wiki))
    assert isinstance(got, wc_git.Clone)
    return got


@pytest.fixture
def no_git(monkeypatch):
    """A case that must start no process."""
    def refuse(argv, data=None):
        raise AssertionError("git started: %r" % argv)
    monkeypatch.setattr(wc_git, "run", refuse)


@dataclass
class Reads:
    snaps: dict  # name -> Snapshot
    calls: list  # (argv, Ran) in order
    kept: list  # the cached shas at the end, least recently used first


@pytest.fixture(scope="module")
def reads(built_wiki):  # noqa: F811  (the fixture)
    """A fresh Clone's snapshots with two kept: C1, side, C1 again, C2; git's
    calls recorded."""
    calls = []
    real_run, kept = wc_git.run, wc_git.SNAPSHOTS_KEPT

    def spy(argv, data=None):
        ran = real_run(argv, data)
        calls.append((argv, ran))
        return ran
    wc_git.run, wc_git.SNAPSHOTS_KEPT = spy, 2
    try:
        c = wc_git.Clone(config(built_wiki), wc_git.git_path())
        commit = {n: wc_pages.Commit(built_wiki.shas[n], fake_wiki().commits[FAKE_SHAS[n]].date) for n in NAMES}
        snaps = {}
        for name in ("C1", "side", "C1", "C2"):
            snaps[name] = c.snapshot(commit[name])
        return Reads(snaps, calls, list(c._snapshots))
    finally:
        wc_git.run, wc_git.SNAPSHOTS_KEPT = real_run, kept


# --- snapshot ------------------------------------------------------------------------

@pytest.mark.parametrize("name", [p("snapshot-parity-" + n, n) for n in ("C1", "side", "C2")])
def test_snapshot_parity(reads, built_wiki, name):  # noqa: F811
    f = fake_wiki()
    want = f.snapshot(f.resolve(FAKE_SHAS[name]))
    got = reads.snaps[name]
    assert got.commit == to_real(built_wiki, want.commit)
    assert got.pages == want.pages


@pytest.mark.checks("wc-git/served-set")
def test_served_set(reads):
    """The raw tree git gave at C2 holds the symlink entry, the text file and
    the page whose path holds a newline, under wiki/; the served set holds
    none of them, nor any NOT_SERVED path."""
    ls_tree = [ran.out for argv, ran in reads.calls if "ls-tree" in argv][-1]
    modes = {path: mode for mode, _, path in wc_git._tree(ls_tree)[0]}
    assert modes["wiki/link.md"] == SYMLINK and "wiki/notes.txt" in modes
    assert modes["wiki/new\nline.md"] == "100644"
    assert not set(NOT_SERVED) & set(reads.snaps["C2"].pages)
    assert "wiki/topics/unresolved.md" in reads.snaps["C2"].pages  # mode 100755


@pytest.mark.checks("wc-git/crlf")
def test_crlf(reads):
    """The CRLF page's blob holds CRs, and it reads as its LF form does."""
    path = "wiki/topics/crlf-page.md"
    batch = [ran.out for argv, ran in reads.calls if "cat-file" in argv][-1]
    assert PAGES_C2[path].encode() in batch and b"\r\n" in PAGES_C2[path].encode()
    assert reads.snaps["C2"].pages[path] == wc_pages.parse_page(path, PAGES_C2[path].replace("\r\n", "\n"))


@pytest.mark.checks("wc-git/snapshot-cache")
def test_snapshot_cache(reads, built_wiki):  # noqa: F811
    """A repeated snapshot starts no git; past SNAPSHOTS_KEPT the least
    recently used goes (side, not C1, which was used again)."""
    assert sum("ls-tree" in argv for argv, _ in reads.calls) == 3
    assert sum("cat-file" in argv for argv, _ in reads.calls) == 3
    assert reads.kept == [built_wiki.shas["C1"], built_wiki.shas["C2"]]
    assert wc_git.SNAPSHOTS_KEPT == 4


@pytest.mark.parametrize("ref,form", [
    p("no-wiki-other-commit", "HEAD", "no wiki/ folder at {no-wiki12} in team-wiki"),
    p("no-wiki-config-ref", "no-wiki", "no wiki/ folder at no-wiki ({no-wiki12}) in team-wiki"),
])
def test_no_wiki(built_wiki, ref, form):  # noqa: F811
    """A commit without wiki/ names the config ref only when it is that
    ref's commit, and the folder only by name."""
    c = wc_git.Clone(config(built_wiki, ref), wc_git.git_path())
    got = c.snapshot(wc_pages.Commit(built_wiki.shas["no-wiki"], "2026-01-05"))
    f = fake_wiki(wc_pages.Config(folder="/srv/wikis/" + WIKI_NAME, ref=ref))
    want = f.snapshot(f.resolve("no-wiki"))
    same(got, wc_pages.ToolError(form.format(**shas(built_wiki))))
    same(got, to_real(built_wiki, want))
    no_folder(built_wiki, got)


@pytest.mark.checks("wc-git/snapshot-unknown-commit")
def test_snapshot_unknown_commit(clone, built_wiki):  # noqa: F811
    got = clone.snapshot(wc_pages.Commit(UNKNOWN, "2026-01-01"))
    f = fake_wiki()
    same(got, f.snapshot(wc_pages.Commit(UNKNOWN, "2026-01-01")))
    assert got.kind == wc_pages.NOT_IN_CLONE and got.detail
    no_folder(built_wiki, got)


@pytest.mark.checks("wc-git/work-tree-not-read")
def test_work_tree_not_read(wiki_copy):  # noqa: F811
    """A dirty edit and an uncommitted (staged) page in the work tree are not
    seen: the committed text is. (The index from HEAD, a mixed reset: the
    story's newline path can't be checked out on Windows.)"""
    d = wiki_copy.path
    git(d, "reset", "-q")
    billing = d / "wiki/components/billing.md"
    billing.parent.mkdir(parents=True)
    (d / "wiki/topics").mkdir()
    billing.write_text("---\ntype: component\ntitle: Dirty\n---\nEdited, not committed.\n", encoding="utf-8")
    (d / "wiki/topics/draft.md").write_text("# Draft\n\nNot committed.\n", encoding="utf-8")
    git(d, "add", "wiki/topics/draft.md")
    c = wc_git.Clone(config(wiki_copy), wc_git.git_path())
    snap = c.snapshot(wc_pages.Commit(wiki_copy.shas["C2"], "2026-02-20"))
    assert snap.pages["wiki/components/billing.md"].title == "Billing"
    assert "wiki/topics/draft.md" not in snap.pages
    assert list(snap.pages) == sorted(PAGES_C2, key=str.encode)


# --- open_clone ----------------------------------------------------------------------

@pytest.mark.checks("wc-git/open-clone")
def test_open_clone(clone, built_wiki):  # noqa: F811
    assert clone.config == config(built_wiki)
    assert clone.git == wc_git.git_path()


@pytest.mark.parametrize("case", [
    p("open-not-a-folder", "missing"),
    p("open-not-a-clone", "plain"),
    p("open-subfolder", "sub"),
    p("open-no-git", "no-git"),
])
def test_open_clone_errors(wiki_copy, tmp_path, monkeypatch, case):  # noqa: F811
    """Each names the folder (they reach only check's stderr) and has a kind."""
    plain = tmp_path / "plain"
    plain.mkdir()
    sub = wiki_copy.path / "sub"
    sub.mkdir()
    folder = {"missing": tmp_path / "missing", "plain": plain, "sub": sub, "no-git": wiki_copy.path}[case]
    if case == "no-git":
        empty = tmp_path / "bin"
        empty.mkdir()
        monkeypatch.setenv("PATH", str(empty))
    got = wc_git.open_clone(wc_pages.Config(folder=folder_of(folder)))
    f = folder_of(folder)
    want = {"missing": f"{f} is not a folder",
            "plain": f"{f} is not a git clone: give --wiki the team wiki's clone",
            "sub": f"{f} is inside a git clone: give its top, {folder_of(wiki_copy.path)}",
            "no-git": "git not found on PATH: install git"}[case]
    assert isinstance(got, wc_pages.ToolError) and got.message == want
    assert got.kind == {"missing": wc_git.NO_FOLDER, "plain": wc_git.NOT_CLONE, "sub": wc_git.NOT_TOP,
                        "no-git": wc_git.NO_GIT}[case]


# --- resolve -------------------------------------------------------------------------

@pytest.mark.parametrize("rev,want", [
    p("resolve-head", "HEAD", "C2"),
    p("resolve-branch", "side", "side"),
    p("resolve-remote", "origin/main", "C1"),
    p("resolve-full-ref", "refs/heads/main", "C2"),
    p("resolve-heads-prefix", "heads/main", "C2"),
    p("resolve-remotes-prefix", "remotes/origin/main", "C1"),
    p("resolve-parent", "main~1", "C1"),
    p("resolve-full-sha", "{C1}", "C1"),
    p("resolve-short-sha", "{side7}", "side"),
    p("resolve-upper-sha", "{C2U}", "C2"),
    p("resolve-unknown-hex", "1234567", wc_pages.ToolError("commit 1234567 not in this clone", wc_pages.NOT_IN_CLONE)),
    p("resolve-bad-ref", "nope", wc_pages.ToolError("ref nope is not a commit in this clone")),
    p("resolve-not-a-branch", "refs/heads/origin/main", wc_pages.ToolError(
        "ref refs/heads/origin/main is not a commit in this clone")),
    p("resolve-not-a-remote", "refs/remotes/main", wc_pages.ToolError(
        "ref refs/remotes/main is not a commit in this clone")),
    p("resolve-root-parent", "no-wiki^", wc_pages.ToolError("ref no-wiki^ is not a commit in this clone")),
])
def test_resolve(clone, built_wiki, rev, want):  # noqa: F811
    """As the FakeSource answers, with the shas mapped."""
    got = clone.resolve(rev.format(**shas(built_wiki)))
    f = fake_wiki()
    same(got, to_real(built_wiki, f.resolve(rev.format(**shas(None)))))
    if isinstance(want, str):
        assert got == wc_pages.Commit(built_wiki.shas[want], f.commits[FAKE_SHAS[want]].date)
    else:
        same(got, want)
        no_folder(built_wiki, got)


@pytest.mark.parametrize("rev", [
    p("resolve-range", "main..side"),
    p("resolve-symmetric-range", "main...side"),
    p("resolve-option", "-x"),
    p("resolve-option-like", "--output=x"),
    p("resolve-space", "a b"),
    p("resolve-empty", ""),
    p("resolve-reflog", "main@{1}"),
    p("resolve-path", "HEAD:wiki"),
])
def test_resolve_refused(clone, no_git, rev):
    """Refused before git starts; the FakeSource says the same."""
    want = wc_pages.ToolError(f"ref {rev} is not a commit in this clone")
    assert clone.resolve(rev) == want
    assert fake_wiki().resolve(rev) == want


# --- ancestry, pushed, last change ----------------------------------------------------

@pytest.mark.parametrize("older,newer,want", [
    p("ancestor-c1-c2", "C1", "C2", True),
    p("ancestor-c1-side", "C1", "side", True),
    p("ancestor-side-c2", "side", "C2", False),
    p("ancestor-c2-side", "C2", "side", False),
    p("ancestor-c2-c1", "C2", "C1", False),
    p("ancestor-side-c1", "side", "C1", False),
    p("ancestor-no-wiki-c2", "no-wiki", "C2", False),
])
def test_is_ancestor(clone, built_wiki, older, newer, want):  # noqa: F811
    assert clone.is_ancestor(built_wiki.shas[older], built_wiki.shas[newer]) is want
    assert fake_wiki().is_ancestor(FAKE_SHAS[older], FAKE_SHAS[newer]) is want


@pytest.mark.checks("wc-git/ancestor-equal")
def test_is_ancestor_equal(clone, built_wiki, no_git):  # noqa: F811
    assert all(clone.is_ancestor(built_wiki.shas[n], built_wiki.shas[n]) for n in NAMES)
    assert all(fake_wiki().is_ancestor(FAKE_SHAS[n], FAKE_SHAS[n]) for n in NAMES)


@pytest.mark.parametrize("name,want", [p("pushed-c1", "C1", True), p("pushed-c2", "C2", False),
                                       p("pushed-side", "side", False)])
def test_pushed(clone, built_wiki, name, want):  # noqa: F811
    assert clone.pushed(built_wiki.shas[name]) is want
    assert fake_wiki().pushed(FAKE_SHAS[name]) is want


@pytest.mark.parametrize("at,path,want", [
    p("changed-here", "C2", "wiki/components/billing.md", "C2"),
    p("changed-before", "C2", "wiki/components/api-docs.md", "C1"),
    p("changed-never", "C2", "wiki/nowhere.md", None),
    p("changed-deleted", "C2", "wiki/topics/release-notes.md", "C2"),
    p("changed-folder", "side", "wiki/components", "side"),
])
def test_last_changed(clone, built_wiki, at, path, want):  # noqa: F811
    """git's answer and the FakeSource's; a deleted page names the deleting
    commit, a folder the newest change under it."""
    f = fake_wiki()
    got = clone.last_changed(built_wiki.shas[at], path)
    assert got == (wc_pages.Change(built_wiki.shas[want], f.commits[FAKE_SHAS[want]].date) if want else None)
    assert got == to_real(built_wiki, f.last_changed(FAKE_SHAS[at], path))


@pytest.mark.checks("wc-git/failure-unknown-sha")
def test_unknown_sha(clone, built_wiki):  # noqa: F811
    """git fails on a sha not in the clone: False or None, as the FakeSource."""
    c2 = built_wiki.shas["C2"]
    assert clone.is_ancestor(UNKNOWN, c2) is False
    assert clone.pushed(UNKNOWN) is False
    assert clone.last_changed(UNKNOWN, "wiki/components/billing.md") is None
    f = fake_wiki()
    assert (f.is_ancestor(UNKNOWN, FAKE_SHAS["C2"]), f.pushed(UNKNOWN),
            f.last_changed(UNKNOWN, "wiki/components/billing.md")) == (False, False, None)


@pytest.mark.checks("wc-git/failure-not-a-sha")
def test_not_a_sha(clone, built_wiki, no_git):  # noqa: F811
    """What isn't 40 lower-case hex digits never reaches git (no options)."""
    c2 = built_wiki.shas["C2"]
    assert clone.is_ancestor("--all", c2) is False and clone.is_ancestor(c2, c2[:7]) is False
    assert clone.pushed("--merged") is False and clone.pushed(c2.upper()) is False
    assert clone.last_changed("-p", "wiki/components/billing.md") is None


@pytest.mark.checks("wc-git/failure-timeout")
def test_timeout(built_wiki, monkeypatch):  # noqa: F811
    """git past GIT_TIMEOUT: False or None, and E_GIT for resolve and
    snapshot (message without the folder)."""
    monkeypatch.setattr(wc_git, "run", lambda argv, data=None: wc_git.Ran(wc_git.TIMED_OUT, b"", b""))
    c = wc_git.Clone(config(built_wiki), "git")
    c1, c2 = built_wiki.shas["C1"], built_wiki.shas["C2"]
    assert c.is_ancestor(c1, c2) is False and c.pushed(c1) is False
    assert c.last_changed(c2, "wiki/components/billing.md") is None
    assert c.resolve("HEAD") == wc_pages.ToolError("git log took over 10 s")
    assert c.snapshot(wc_pages.Commit(c2, "2026-02-20")) == wc_pages.ToolError("git ls-tree took over 10 s")
    assert wc_git.open_clone(config(built_wiki)) == wc_pages.ToolError("git rev-parse took over 10 s")


# As Windows' cmd\git.exe: a wrapper whose child holds the pipes and outlives it.
WRAPPER = "import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(5)'])"


@pytest.mark.parametrize("data", [p("timeout-wrapper", None), p("timeout-stdin", b"x" * 3_000_000)])
def test_run_returns_at_the_limit(monkeypatch, data):
    """Also when only the wrapper can be killed, and with input nobody reads."""
    monkeypatch.setattr(wc_git, "GIT_TIMEOUT", 0.5)
    began = time.monotonic()
    assert wc_git.run([sys.executable, "-c", WRAPPER], data) == wc_git.Ran(wc_git.TIMED_OUT, b"", b"")
    assert time.monotonic() - began < 3


@pytest.mark.checks("wc-git/failure-output-not-collected")
def test_run_output_not_collected(monkeypatch):
    """An error in the reading thread is told at once, not as a timeout, and
    the child is ended."""
    ended = []

    class Broken:
        def __init__(self, argv, **kwargs):
            pass

        def communicate(self, data):
            raise MemoryError("made up")

        def kill(self):
            ended.append(True)
    monkeypatch.setattr(wc_git.subprocess, "Popen", Broken)
    assert wc_git.run(["git"]) == wc_git.Ran(wc_git.NOT_STARTED, b"", b"MemoryError")
    assert ended == [True]


@pytest.mark.checks("wc-git/failure-old-git")
def test_old_git(monkeypatch):
    """git before 2.25 doesn't know %cs and prints it as it stands."""
    monkeypatch.setattr(wc_git, "run", lambda argv, data=None: wc_git.Ran(0, b"c3" * 20 + b"\0%cs\n", b""))
    c = wc_git.Clone(wc_pages.Config(folder="/srv/wikis/" + WIKI_NAME), "git")
    assert c.resolve("HEAD") == wc_pages.ToolError("git 2.25 or later is needed: update git")


@pytest.mark.checks("wc-git/failure-git-not-started")
def test_git_not_started(built_wiki, monkeypatch):  # noqa: F811
    """A git that can't be started is its own error, never a bad ref or a
    commit not in the clone (which drift would print as deleted)."""
    def gone(argv, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(wc_git.subprocess, "Popen", gone)
    c = wc_git.Clone(config(built_wiki), "/srv/no/git")
    c2 = built_wiki.shas["C2"]
    for rev, sub in (("HEAD", "log"), (c2[:7], "log")):
        assert c.resolve(rev) == wc_pages.ToolError(f"git {sub} could not be started", detail="No such file or directory")
    assert c.snapshot(wc_pages.Commit(c2, "2026-02-20")) == wc_pages.ToolError(
        "git ls-tree could not be started", detail="No such file or directory")
    assert c.is_ancestor(built_wiki.shas["C1"], c2) is False and c.pushed(c2) is False
    assert c.last_changed(c2, "wiki/components/billing.md") is None
    assert wc_git.open_clone(config(built_wiki)).message == "git rev-parse could not be started"


def canned(batch):
    """A run that answers ls-tree with one page and cat-file with batch."""
    def run(argv, data=None):
        if "ls-tree" in argv:
            return wc_git.Ran(0, b"100644 blob " + b"f0" * 20 + b"\twiki/a.md\0", b"")
        assert "cat-file" in argv and data == b"f0" * 20 + b"\n"
        return wc_git.Ran(0, batch, b"")
    return run


@pytest.mark.parametrize("batch,message", [
    p("cat-file-missing", b"f0" * 20 + b" missing\n",
      "blob f0f0f0f0f0f0 of wiki/a.md is missing from this clone (a partial clone?)"),
    p("cat-file-odd", b"f0" * 20 + b" blob x\n", "git cat-file gave output this server can't read"),
    p("cat-file-short", b"", "git cat-file gave output this server can't read"),
])
def test_cat_file_answers(monkeypatch, batch, message):
    """A blob the clone lacks (cat-file says missing, exit 0) or output that
    can't be read: one line, no folder."""
    monkeypatch.setattr(wc_git, "run", canned(batch))
    c = wc_git.Clone(wc_pages.Config(folder="/srv/wikis/" + WIKI_NAME), "git")
    assert c.snapshot(wc_pages.Commit("e5" * 20, "2026-01-01")) == wc_pages.ToolError(message)


@pytest.mark.checks("wc-git/git-error-text")
def test_git_error_text():
    got = wc_git.git_error("cat-file", wc_git.Ran(128, b"", b"fatal: bad object\nmore\n"))
    assert got == wc_pages.ToolError("git cat-file failed (exit 128)", detail="fatal: bad object")


# --- the environment -------------------------------------------------------------------

@pytest.mark.checks("wc-git/inherited-git-env")
def test_inherited_git_env(built_wiki, tmp_path, monkeypatch):  # noqa: F811
    """An inherited GIT_DIR, GIT_WORK_TREE and GIT_OBJECT_DIRECTORY pointing
    elsewhere are not used."""
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(other / ".git" / "objects"))
    c = wc_git.open_clone(config(built_wiki))
    assert isinstance(c, wc_git.Clone)
    assert c.resolve("HEAD") == wc_pages.Commit(built_wiki.shas["C2"], "2026-02-20")


@pytest.mark.checks("wc-git/clean-env")
def test_clean_env(monkeypatch):
    for k, v in {"GIT_DIR": "/srv/x", "git_index_file": "/srv/i", "GIT_SSL_CAINFO": "/srv/ca.pem",
                 "MSYS2_ARG_CONV_EXCL": "*", "GIT_TERMINAL_PROMPT": "1", "HTTPS_PROXY": "http://proxy.invalid"}.items():
        monkeypatch.setenv(k, v)
    env = wc_git.clean_env()
    assert "GIT_DIR" not in env and "git_index_file" not in env and "MSYS2_ARG_CONV_EXCL" not in env
    assert env["GIT_SSL_CAINFO"] == "/srv/ca.pem" and env["HTTPS_PROXY"] == "http://proxy.invalid"
    assert (env["GIT_TERMINAL_PROMPT"], env["GIT_NO_REPLACE_OBJECTS"], env["GIT_OPTIONAL_LOCKS"]) == ("0", "1", "0")
    assert env["GIT_NO_LAZY_FETCH"] == "1"  # a partial clone's missing blob: an error, not a fetch


@pytest.mark.checks("wc-git/clean-env-as-the-core")
def test_clean_env_as_the_core(monkeypatch):
    """wc_git's local copy of wiki_settings.clean_env drops and keeps what
    the core's does, and adds only no optional locks and no lazy fetch."""
    table = {"GIT_DIR": "/srv/x", "Git_Work_Tree": "/srv/w", "GIT_CONFIG_PARAMETERS": "'a.b=c'",
             "GIT_SSL_CAINFO": "/srv/ca.pem", "git_ssl_capath": "/srv/ca", "GIT_TERMINAL_PROMPT": "1",
             "GIT_NO_REPLACE_OBJECTS": "0", "GIT_OPTIONAL_LOCKS": "1", "GIT_NO_LAZY_FETCH": "0",
             "MSYS2_ARG_CONV_EXCL": "*", "msys2_arg_conv_excl": "*", "HTTPS_PROXY": "http://proxy.invalid",
             "GH_TOKEN": "x", "GITHUB_SHA": "0" * 40, "PATH": "/usr/bin"}
    for k, v in table.items():
        monkeypatch.setenv(k, v)
    assert wc_git.clean_env() == {**wiki_settings.clean_env(), "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"}
