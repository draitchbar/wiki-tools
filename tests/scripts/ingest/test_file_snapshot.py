"""`wiki.py file-snapshot` (file_snapshot.py) against a throwaway wiki and
cache. Every case runs in-process through file_snapshot.main, in both
modes (docs/adr.md, 6). One story: each walk builds on the snapshot the
step before saved. Then the types it accepts (any access: tools type,
standard or local) and refuses. The extended rules: the repo state
(`snapshot: repo`, raw/state/) in its own story, --merge on the cache, the
core. A few chosen cases (BOUNDARY, and the repo path with --merge) run
through the call form, in both modes."""

import os
import re
import sys

import pytest
from wikiplugin.ingest import file_snapshot

from conftest import PLUGIN, call_main, git, norm, posix, write

FSS = [sys.executable, "-I", "-S", "-X", "utf8", posix(PLUGIN / "scripts/wiki.py"), "file-snapshot"]


def _local_type(w, name, access, snapshot="cache"):
    """A local type in w copied from the standard onenote contract, renamed
    and given `access` and `snapshot` (set here, whatever the copy says);
    a non-tools type also drops its operations and its probe line (only
    access: tools lists one)."""
    src = (PLUGIN / "sources/onenote/SOURCE.md").read_text(encoding="utf-8")
    src = src.replace("type: onenote\n", "type: %s\n" % name, 1)
    src = re.sub(r"^snapshot:.*\n", "", src, flags=re.M)
    src = re.sub(r"^(cite_prefix:.*\n)", r"\1snapshot: %s\n" % snapshot, src, count=1, flags=re.M)
    if access != "tools":
        src = src.replace("access: tools\n", "access: %s\n" % access, 1)
        src = re.sub(r"operations:\n(  - .*\n)+", "operations:\n", src, count=1)
        src = re.sub(r"^probe:.*\n", "", src, flags=re.M)
    write(w / (".claude/sources/types/%s/SOURCE.md" % name), src)


@pytest.fixture(scope="module")
def fs(tmp_path_factory, run):
    t = tmp_path_factory.mktemp("fs")
    git(t, "init", "-q", "fsw")
    w = t / "fsw"
    inst = w / ".claude/sources/instances"
    # teams is in the cache mode (google-drive keeps its state in the repo now).
    write(inst / "teams.md", "---\nkey: teams\ntype: ms-teams\nfolders:\n  - Files | file:///b!d/\n---\n")
    # gmail is tool-neutral now (docs/adr.md 10); the MCP type refused is local.
    write(inst / "mail.md", "---\nkey: mail\ntype: notes-mcp\nsections:\n  - Book > Section\n---\n")
    write(inst / "tickets.md", "---\nkey: tickets\ntype: jira\nsite: example.atlassian.net\n"
                               "scopes:\n  - mine | project = X\n---\n")
    write(inst / "chats.md", "---\nkey: chats\ntype: ms-teams\nfolders:\n  - Files | file:///b!d/\n---\n")
    write(inst / "notes.md", "---\nkey: notes\ntype: onenote\nsections:\n  - Book > Section\n---\n")
    write(inst / "local-notes.md", "---\nkey: local-notes\ntype: notes-tool\nsections:\n  - Book > Section\n---\n")
    write(inst / "ghost.md", "---\nkey: ghost\ntype: no-such-type\n---\n")
    # Two mcp: items with one Copilot name (ex-a-b-c): only reader_checks.py
    # refuses it (validation.py accepts the binding).
    write(inst / "collide.md", "---\nkey: collide\ntype: onenote\nsections:\n  - Book > Section\nreader:\n"
          + "".join("  - %s: mcp:%s\n" % (o, t) for o in ("list notebooks", "list sections", "list pages",
                                                          "read page") for t in ("ex-a/b-c", "ex/a-b-c"))
          + "---\n")
    _local_type(w, "notes-tool", "tools")
    _local_type(w, "notes-mcp", "mcp")
    _local_type(w, "notes-repo", "tools", "repo")
    _local_type(w, "notes-odd", "tools", "elsewhere")
    for k in ("repo-notes", "repo-b"):
        write(inst / ("%s.md" % k), "---\nkey: %s\ntype: notes-repo\nsections:\n  - Book > Section\n---\n" % k)
    write(inst / "odd.md", "---\nkey: odd\ntype: notes-odd\nsections:\n  - Book > Section\n---\n")
    home = t / "fshome"
    cache = home / ".cache/wiki-sources/fsw/teams"
    cache.mkdir(parents=True)

    def fss(*args, cwd=w, env=None, launcher=False):
        """Result: file_snapshot.main in-process, or with launcher=True
        through the call form."""
        env = dict({"HOME": posix(home)}, **(env or {}))
        if launcher:
            return run(FSS + list(args), cwd=cwd, env=env)
        return call_main(file_snapshot.main, list(args), cwd=cwd, env=env)

    def merged(*args, **kw):
        r = fss(*args, **kw)
        return norm(r.merged, t), r.rc
    return t, cache, merged, fss


@pytest.mark.checks("file-snapshot/refuse-extra-args", "file-snapshot/refuse-merge-twice")
def test_parse_args_usage():
    for argv in (["teams", "compare", "--force"], ["teams", "compare", "--merge", "--merge"]):
        with pytest.raises(file_snapshot.Die, match=r"^usage: \{wiki\} file-snapshot <key> <compare\|save\|clear>"):
            file_snapshot.parse_args(argv)


@pytest.mark.parametrize("key,want", [
    pytest.param("mail", "instance 'mail' is not of a tool-neutral type (access: tools).",
                 id="file-snapshot/refuse-mcp-type"),
    pytest.param("ghost", "unknown source type 'no-such-type'", id="file-snapshot/refuse-unknown-type"),
    pytest.param("collide", "collide.md doesn't validate; run /wiki:init to check it.",
                 id="file-snapshot/refuse-reader-checks"),
    pytest.param("odd", "odd.md doesn't validate; run /wiki:init to check it.",
                 id="file-snapshot/refuse-snapshot-elsewhere"),
])
def test_refused_type(key, want, fs):
    out, rc = fs[2](key, "compare")
    assert rc == 1 and out.startswith("file-snapshot: ") and want in out, out


@pytest.mark.parametrize("key", [
    pytest.param("tickets", id="file-snapshot/accepts-tools-type-standard"),
    pytest.param("local-notes", id="file-snapshot/accepts-tools-type-local"),
])
def test_accepts_tools_type(key, fs):
    t, _, fss, _ = fs
    d = t / "fshome/.cache/wiki-sources/fsw" / key
    write(d / "walk.tsv", "u1\tF/a.pdf\t1\n")
    out, rc = fss(key, "compare")
    assert rc == 0, out
    assert out.split("\n")[:2] == ["file-snapshot: no files.tsv yet; every file is new.", "new\tF/a.pdf\t1"]
    assert not (d / "files.tsv").exists()


@pytest.mark.checks("file-snapshot/refuse-outside-git")
def test_outside_git(fs):
    t = fs[0]
    assert fs[2]("teams", "compare", cwd=t) == ("file-snapshot: not inside a git repo; run from a wiki.\n", 1)


# The cases that also cross the process boundary (the call form, Python's
# stdout and stderr), in both modes: each covers
# something the boundary can break that the in-process run can't see.
BOUNDARY = [
    # A refusal: exit 1, the message on stderr, nothing on stdout.
    ("refusal", "teams", "delete", None, 1, "err", "file-snapshot: operation 'delete' is not allowed"),
    # Success, with non-ASCII text and a space in a path: stdout's encoding.
    ("non-ascii", "notes", "compare", "u1\tFiles/Økonomi plan.pdf\t7\n", 0, "out",
     "new\tFiles/Økonomi plan.pdf\t7\n"),
    # HOME passed to the process, and the cache path in the message spelled
    # as Python spells it (Windows: C:/..., not Git Bash's /c/...).
    ("home-path", "chats", "compare", None, 1, "err",
     "file-snapshot: no walk file @TMP@/fshome/.cache/wiki-sources/fsw/chats/walk.tsv;"),
]


@pytest.mark.parametrize("key,op,walk,rc,stream,text", [pytest.param(*b[1:], id="file-snapshot/boundary-" + b[0])
                                                         for b in BOUNDARY])
def test_boundary(key, op, walk, rc, stream, text, fs):
    """Through the call form, whatever --e2e says: the exit code, the
    text on its stream and nothing on the other; the same as in-process."""
    t, _, _, fss = fs
    if walk is not None:
        write(t / "fshome/.cache/wiki-sources/fsw" / key / "walk.tsv", walk)
    want, got = fss(key, op), fss(key, op, launcher=True)
    streams = {"out": norm(got.out, t), "err": norm(got.err, t)}
    assert got.rc == rc and text in streams.pop(stream) and list(streams.values()) == [""], got
    assert (got.rc, norm(got.out, t), norm(got.err, t)) == (want.rc, norm(want.out, t), norm(want.err, t)), got



@pytest.mark.checks("file-snapshot/crlf-path-spaces", "file-snapshot/save-strips-cr",
                    "file-snapshot/empty-walk-warns", "file-snapshot/empty-walk-removed",
                    "file-snapshot/refuse-bad-snapshot", "file-snapshot/refuse-bad-size",
                    "file-snapshot/refuse-duplicate-uri")
def test_story(fs):
    """What no other test shows: without --merge, a cache-mode walk with a
    size that is no number or a URI twice is refused; a CRLF walk is saved
    without CRs, an empty walk warns, and a damaged files.tsv is refused."""
    t, cache, fss, _ = fs

    def walk(text):
        write(cache / "walk.tsv", text)

    walk("file:///b!d/1\tFiles/a.pdf\tten\n")
    out, rc = fss("teams", "compare")
    assert rc == 1 and "walk.tsv line 1 is not URI<TAB>path<TAB>size: file:///b!d/1\tFiles/a.pdf\tten" in out
    walk("file:///b!d/1\tFiles/a.pdf\t10\nfile:///b!d/1\tFiles/copy.pdf\t10\n")
    out, rc = fss("teams", "compare")
    assert rc == 1 and "walk.tsv line 2 repeats URI file:///b!d/1" in out
    walk("file:///b!d/1\tFiles/a.pdf\t10\r\nfile:///b!d/2\tFiles/AP/plan 2026.pptx\t20\r\n\r\n")
    assert fss("teams", "save")[1] == 0
    assert (cache / "files.tsv").read_bytes() == (b"file:///b!d/1\tFiles/a.pdf\t10\n"
                                                  b"file:///b!d/2\tFiles/AP/plan 2026.pptx\t20\n")
    walk("")
    out, _ = fss("teams", "compare")
    assert "WARNING: walk.tsv is empty" in out
    assert len([ln for ln in out.split("\n") if ln.startswith("removed\t")]) == 2
    write(cache / "files.tsv", "garbage\n")
    walk("file:///b!d/1\tFiles/a.pdf\t10\n")
    assert fss("teams", "compare")[1] == 1


# The core, with plain values (docs/adr.md, 6).

@pytest.mark.checks("file-snapshot/core-clean", "file-snapshot/refuse-two-fields")
def test_core_clean(tmp_path):
    p = write(tmp_path / "walk.tsv", "u1\tF/a\t1\r\n\r\nu2\tF/b\nu1\tF/c\t2\n \nu3\tF/d\tten\n")
    rows, lines, bad = file_snapshot.clean("walk.tsv", str(p))
    assert rows == [("u1", "F/a", "1"), ("u1", "F/c", "2")]
    assert lines == ["u1\tF/a\t1", "u2\tF/b", "u1\tF/c\t2", "u3\tF/d\tten"]
    assert bad == ["walk.tsv line 2 is not URI<TAB>path<TAB>size: u2\tF/b", "walk.tsv line 3 repeats URI u1",
                   "walk.tsv line 4 is not URI<TAB>path<TAB>size: u3\tF/d\tten"]


@pytest.mark.checks("file-snapshot/core-compare",
                    "file-snapshot/new", "file-snapshot/changed", "file-snapshot/removed", "file-snapshot/moved", "file-snapshot/unchanged-silent")
def test_core_compare():
    snap = [("u1", "F/a", "10"), ("u2", "F/b", "20"), ("u3", "F/c", "5"), ("u4", "F/d", "1")]
    walk = [("u1", "F/a", "010"), ("u2", "F/B", "20"), ("u3", "F/c", "6"), ("u5", "F/e", "3")]
    res, counts = file_snapshot.compare(walk, snap)
    assert res == ["moved\tF/B\tfrom F/b", "changed\tF/c\t6 (was 5)", "removed\tF/d\t1", "new\tF/e\t3"]
    assert counts == (1, 1, 1, 1, 1)
    assert file_snapshot.compare([], []) == ([], (0, 0, 0, 0, 0))


@pytest.mark.checks("file-snapshot/core-save")
def test_core_save(tmp_path):
    snap = tmp_path / "files.tsv"
    file_snapshot.save(str(snap), ["u1\tF/a\t1", "u2\tF/ø\t2"])
    assert snap.read_bytes() == "u1\tF/a\t1\nu2\tF/ø\t2\n".encode("utf-8")
    assert not (tmp_path / "files.tsv.new").exists()
    with pytest.raises(file_snapshot.Die, match="^cannot write .*/missing/files.tsv$"):
        file_snapshot.save(posix(tmp_path / "missing/files.tsv"), [])


@pytest.mark.checks("file-snapshot/core-save-fails")
def test_core_save_fails(tmp_path, monkeypatch):
    snap = write(tmp_path / "files.tsv", "u1\tF/a\t1\n")

    def fail(*args, **kw):
        raise PermissionError(13, "refused")
    with monkeypatch.context() as m:
        m.setattr(os, "replace", fail)
        with pytest.raises(file_snapshot.Die, match="^cannot write .*files.tsv$"):
            file_snapshot.save(str(snap), ["u2\tF/b\t2"])
    assert os.listdir(tmp_path) == ["files.tsv"]
    assert snap.read_bytes() == b"u1\tF/a\t1\n"


@pytest.mark.checks("file-snapshot/core-snapshot-dir", "file-snapshot/refuse-bad-key",
                    "file-snapshot/refuse-no-instance")
def test_core_snapshot_dir(fs, monkeypatch):
    t = fs[0]
    monkeypatch.setenv("HOME", posix(t / "fshome"))
    want = posix(t / "fshome/.cache/wiki-sources/fsw/teams")
    assert file_snapshot.snapshot_dir(posix(t / "fsw"), "teams") == want
    with pytest.raises(file_snapshot.Die, match="^no instance 'nosuch' "):
        file_snapshot.snapshot_dir(posix(t / "fsw"), "nosuch")
    with pytest.raises(file_snapshot.Die, match=r"^invalid instance key '\.\./x'$"):
        file_snapshot.snapshot_dir(posix(t / "fsw"), "../x")


@pytest.mark.checks("file-snapshot/git-bash-path")
def test_git_bash_path(fs, monkeypatch):
    """A Git Bash path Python can't open: its message as it is, exit 3; not
    an internal error (`internal error: GitBashPath: ...` before run_main)."""
    msg = "/tmp/x is a Git Bash path, which Python on Windows can't use"

    def mount(root, key):
        raise file_snapshot.sourcelib.GitBashPath(msg)
    monkeypatch.setattr(file_snapshot, "snapshot_dir", mount)
    r = fs[3]("teams", "compare")
    assert (r.rc, r.out, r.err) == (3, b"", ("file-snapshot: %s\n" % msg).encode()), r


@pytest.mark.checks("file-snapshot/home-unset")
def test_home_unset(fs):
    """Neither HOME nor USERPROFILE: refused, never /.cache."""
    r = fs[3]("teams", "compare", env={"HOME": None, "USERPROFILE": None})
    assert (r.rc, r.out, r.err) == (1, b"", b"file-snapshot: HOME is not set.\n"), r


@pytest.mark.checks("file-snapshot/golden-cache-mode",
                    "file-snapshot/first-run-note", "file-snapshot/first-run-new", "file-snapshot/save", "file-snapshot/save-removes-walk", "file-snapshot/summary", "file-snapshot/compare-no-write")
def test_golden_cache_mode(fs):
    """A pin of the cache mode's whole output (a type without `snapshot:`,
    no --merge): compare's and save's stdout in full, and files.tsv's bytes
    as the walk had them (unsorted, a size with a leading zero kept)."""
    t, _, _, fss = fs
    write(t / "fsw/.claude/sources/instances/golden.md",
          "---\nkey: golden\ntype: ms-teams\nfolders:\n  - Files | file:///g!d/\n---\n")
    d = t / "fshome/.cache/wiki-sources/fsw/golden"
    walk1 = "g3\tFiles/z.pdf\t30\ng1\tFiles/b.docx\t010\ng2\tFiles/a.md\t5\n"
    write(d / "walk.tsv", walk1)
    r = fss("golden", "compare")
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.decode() == ("file-snapshot: no files.tsv yet; every file is new.\n"
                              "new\tFiles/a.md\t5\nnew\tFiles/b.docx\t010\nnew\tFiles/z.pdf\t30\n"
                              "file-snapshot: summary: 3 new, 0 changed, 0 moved, 0 removed, 0 unchanged\n")
    assert not (d / "files.tsv").exists()  # compare writes nothing
    r = fss("golden", "save")
    assert (r.rc, r.err, norm(r.out.decode(), t)) == (
        0, b"", "file-snapshot: saved 3 files to @TMP@/fshome/.cache/wiki-sources/fsw/golden/files.tsv\n"), r
    assert (d / "files.tsv").read_bytes() == walk1.encode()
    assert not (d / "walk.tsv").exists()
    walk2 = "g4\tFiles/c.txt\t1\ng1\tFiles/b.docx\t10\ng3\tFiles/Old/z.pdf\t30\n"
    write(d / "walk.tsv", walk2)
    r = fss("golden", "compare")
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.decode() == ("moved\tFiles/Old/z.pdf\tfrom Files/z.pdf\nremoved\tFiles/a.md\t5\nnew\tFiles/c.txt\t1\n"
                              "file-snapshot: summary: 1 new, 0 changed, 1 moved, 1 removed, 1 unchanged\n")
    r = fss("golden", "save")
    assert (r.rc, r.err, norm(r.out.decode(), t)) == (
        0, b"", "file-snapshot: saved 3 files to @TMP@/fshome/.cache/wiki-sources/fsw/golden/files.tsv\n"), r
    assert (d / "files.tsv").read_bytes() == walk2.encode()


# The extended rules: tokens, repeats, --merge, sorted save; the repo state
# (snapshot: repo) in raw/state/, guarded by git check-ignore.

def _out(r, t):
    return (r.rc, norm(r.out.decode(), t), norm(r.err.decode(), t))


@pytest.mark.checks("file-snapshot/usage-ops",
                    "file-snapshot/refuse-unknown-op", "file-snapshot/refuse-no-op", "file-snapshot/refuse-clear-merge")
def test_usage_ops(fs):
    t, _, _, fss = fs
    assert _out(fss("teams"), t) == (1, "", ("file-snapshot: usage: {wiki} file-snapshot <key> "
                                             "<compare|save|clear> [--merge]\n"))
    assert _out(fss("teams", "delete"), t) == (
        1, "", "file-snapshot: operation 'delete' is not allowed; ops are: compare save clear\n")
    assert _out(fss("teams", "clear", "--merge"), t) == (
        1, "", "file-snapshot: --merge goes with compare or save, not clear\n")


@pytest.mark.checks("file-snapshot/clear")
def test_clear(fs):
    t, _, _, fss = fs
    d = t / "fshome/.cache/wiki-sources/fsw/repo-b"
    write(d / "walk.tsv", "u1\tB/S/u1\tsha256:aa\n")
    assert _out(fss("repo-b", "clear"), t) == (
        0, "file-snapshot: removed the walk @TMP@/fshome/.cache/wiki-sources/fsw/repo-b/walk.tsv\n", "")
    assert not (d / "walk.tsv").exists()
    assert _out(fss("repo-b", "clear"), t) == (0, "file-snapshot: no walk to remove\n", "")


REPO_NAMES = ["file-snapshot/repo-first-run-note", "file-snapshot/repo-walk-repeat-last-wins",
              "file-snapshot/repo-ignored-raw", "file-snapshot/repo-ignored-raw-star",
              "file-snapshot/repo-ignored-outside-file", "file-snapshot/repo-reincluded-saves",
              "file-snapshot/repo-save", "file-snapshot/repo-state-dir-created", "file-snapshot/repo-sorted-save",
              "file-snapshot/repo-cache-only-walk", "file-snapshot/repo-changed-was-unreadable",
              "file-snapshot/merge-kept", "file-snapshot/repo-removed-without-merge", "file-snapshot/merge-save",
              "file-snapshot/token-numbers", "file-snapshot/token-text", "file-snapshot/state-repeat-was-unknown",
              "file-snapshot/state-repeat-saved-once", "file-snapshot/state-repeat-kept-until-walked",
              "file-snapshot/repo-ignored-tsv", "file-snapshot/repo-advice-reincludes", "file-snapshot/repo-bad-token",
              "file-snapshot/repo-malformed-restore"]


@pytest.mark.checks(*REPO_NAMES)
def test_repo_story(fs):
    t, _, _, fss = fs
    w = t / "fsw"
    d = t / "fshome/.cache/wiki-sources/fsw/repo-notes"
    state = w / "raw/state/repo-notes.tsv"

    def walk(text):
        write(d / "walk.tsv", text)

    walk("p2\tB/S/p2\tsha256:bb\np1\tB/S/p1\tunreadable\np2\tB/S/p2\tsha256:b2\n")
    assert _out(fss("repo-notes", "compare"), t) == (0, (
        "file-snapshot: no saved state raw/state/repo-notes.tsv yet; every row is new.\n"
        "new\tB/S/p1\tunreadable\nnew\tB/S/p2\tsha256:b2\n"
        "file-snapshot: summary: 2 new, 0 changed, 0 moved, 0 removed, 0 unchanged, 1 repeated\n"), "")
    assert not (w / "raw").exists()
    advice = ("so it can't be committed. Add the lines !raw/state/ and !raw/state/*.tsv after that pattern; if "
              "the pattern ignores the folder raw/ itself (raw/), change it to raw/* first: git can't re-include a "
              "file below an ignored folder.\n")
    try:
        refused = "raw/state/repo-notes.tsv is ignored by git (.gitignore:2 %s), %s"
        write(w / ".gitignore", "*.pdf\nraw/\n")
        assert _out(fss("repo-notes", "save"), t) == (1, "", "file-snapshot: " + refused % ("raw/", advice))
        for pattern in ("raw/*", "*.tsv"):  # save's own refusal is shown above
            write(w / ".gitignore", "*.pdf\n%s\n" % pattern)
            assert file_snapshot.ignore_error(posix(w), "raw/state/repo-notes.tsv") + "\n" == refused % (pattern, advice)
        (w / ".gitignore").unlink()
        outside = t / "global-ignore"
        write(outside, "raw/\n")
        git(w, "config", "core.excludesFile", posix(outside))
        assert _out(fss("repo-notes", "save"), t) == (1, "", "file-snapshot: raw/state/repo-notes.tsv is ignored "
                                                            "by git (global-ignore:1 raw/), %s" % advice)
        git(w, "config", "--unset", "core.excludesFile")
        assert not state.exists() and (d / "walk.tsv").exists()
        # The advice followed: each pattern re-included.
        write(w / ".gitignore", "raw/*\n!raw/state/\n!raw/state/*.tsv\n")
        assert file_snapshot.ignore_error(posix(w), "raw/state/repo-notes.tsv") == ""
        write(w / ".gitignore", "*.tsv\n!raw/state/\n!raw/state/*.tsv\n")
        assert _out(fss("repo-notes", "save"), t) == (
            0, "file-snapshot: saved 2 rows to raw/state/repo-notes.tsv\n", "")
    finally:
        if (w / ".gitignore").exists():
            (w / ".gitignore").unlink()
        git(w, "config", "--unset", "core.excludesFile", check=False)
    assert state.read_bytes() == b"p1\tB/S/p1\tunreadable\np2\tB/S/p2\tsha256:b2\n"
    assert sorted(p.name for p in d.iterdir()) == []

    walk("p3\tB/S/p3\t12\np1\tB/S/p1\tsha256:a1\n")
    assert _out(fss("repo-notes", "compare", "--merge"), t) == (0, (
        "changed\tB/S/p1\tsha256:a1 (was unreadable)\nnew\tB/S/p3\t12\n"
        "file-snapshot: summary: 1 new, 1 changed, 0 moved, 0 removed, 0 unchanged, 1 kept, 0 repeated\n"), "")
    assert "removed\tB/S/p2\tsha256:b2\n" in fss("repo-notes", "compare").out.decode()
    assert _out(fss("repo-notes", "save", "--merge"), t) == (
        0, "file-snapshot: saved 3 rows to raw/state/repo-notes.tsv\n", "")
    assert state.read_bytes() == b"p1\tB/S/p1\tsha256:a1\np2\tB/S/p2\tsha256:b2\np3\tB/S/p3\t12\n"

    walk("p3\tB/S/p3\t012\np1\tB/S/p1\tsha256:A1\n")
    assert _out(fss("repo-notes", "compare", "--merge"), t)[1].split("\n") == [
        "changed\tB/S/p1\tsha256:A1 (was sha256:a1)",
        "file-snapshot: summary: 0 new, 1 changed, 0 moved, 0 removed, 1 unchanged, 1 kept, 0 repeated", ""]

    # A repeated URI from a git merge, not in the walk: every row kept.
    write(state, "p2\tB/S/p2\tsha256:b2\np1\tB/S/p1\tsha256:x9\np1\tB/S/p1\tsha256:a1\n")
    walk("p2\tB/S/p2\tsha256:b2\n")
    assert _out(fss("repo-notes", "compare", "--merge"), t) == (0, (
        "file-snapshot: summary: 0 new, 0 changed, 0 moved, 0 removed, 1 unchanged, 1 kept, 0 repeated\n"), "")
    assert _out(fss("repo-notes", "save", "--merge"), t) == (
        0, "file-snapshot: saved 3 rows to raw/state/repo-notes.tsv\n", "")
    assert state.read_bytes() == b"p1\tB/S/p1\tsha256:a1\np1\tB/S/p1\tsha256:x9\np2\tB/S/p2\tsha256:b2\n"
    # Then the walk has it: `(was ?)`, saved once.
    walk("p1\tB/S/p1\tsha256:a1\n")
    assert _out(fss("repo-notes", "compare", "--merge"), t)[1].split("\n") == [
        "changed\tB/S/p1\tsha256:a1 (was ?)",
        "file-snapshot: summary: 0 new, 1 changed, 0 moved, 0 removed, 0 unchanged, 1 kept, 0 repeated", ""]
    assert fss("repo-notes", "save", "--merge").rc == 0
    assert state.read_bytes() == b"p1\tB/S/p1\tsha256:a1\np2\tB/S/p2\tsha256:b2\n"

    walk("p1\tB/S/p1\tsha 256\n")
    assert _out(fss("repo-notes", "compare"), t) == (1, "", (
        "walk.tsv line 1 is not URI<TAB>path<TAB>token: p1\tB/S/p1\tsha 256\n"
        "file-snapshot: fix @TMP@/fshome/.cache/wiki-sources/fsw/repo-notes/walk.tsv and run it again.\n"))
    walk("p1\tB/S/p1\tsha256:a1\n")
    write(state, "garbage\n")
    assert _out(fss("repo-notes", "compare", "--merge"), t) == (1, "", (
        "raw/state/repo-notes.tsv line 1 is not URI<TAB>path<TAB>token: garbage\n"
        "file-snapshot: raw/state/repo-notes.tsv is malformed; restore it from git "
        "(git checkout -- raw/state/repo-notes.tsv, or an earlier commit;"
        " in an unfinished merge, resolve its conflict first).\n"))
    assert fss("repo-notes", "save", "--merge").rc == 1 and state.read_bytes() == b"garbage\n"
    state.unlink()


@pytest.mark.checks("file-snapshot/cache-merge", "file-snapshot/cache-merge-repeat-refused")
def test_cache_merge(fs):
    """--merge without snapshot: repo: the extended rules on the cache's
    files.tsv; a malformed one keeps the cache's advice."""
    t, _, _, fss = fs
    write(t / "fsw/.claude/sources/instances/merged.md",
          "---\nkey: merged\ntype: ms-teams\nfolders:\n  - Files | file:///m!d/\n---\n")
    d = t / "fshome/.cache/wiki-sources/fsw/merged"
    write(d / "files.tsv", "m1\tF/b\t10\nm2\tF/a\t5\n")
    write(d / "walk.tsv", "m3\tF/c\tsha256:cc\n")
    assert _out(fss("merged", "compare", "--merge"), t) == (0, (
        "new\tF/c\tsha256:cc\n"
        "file-snapshot: summary: 1 new, 0 changed, 0 moved, 0 removed, 0 unchanged, 2 kept, 0 repeated\n"), "")
    assert _out(fss("merged", "save", "--merge"), t) == (
        0, "file-snapshot: saved 3 files to @TMP@/fshome/.cache/wiki-sources/fsw/merged/files.tsv\n", "")
    assert (d / "files.tsv").read_bytes() == b"m2\tF/a\t5\nm1\tF/b\t10\nm3\tF/c\tsha256:cc\n"
    write(d / "files.tsv", "garbage\n")
    write(d / "walk.tsv", "m3\tF/c\tsha256:cc\n")
    assert "files.tsv is malformed; delete it to start over" in fss("merged", "compare", "--merge").err.decode()
    # A repeat in files.tsv is damage (no git merge reaches the cache).
    write(d / "files.tsv", "m1\tF/b\t10\nm1\tF/b\t11\n")
    for op in ("compare", "save"):
        r = fss("merged", op, "--merge")
        assert r.rc == 1 and "files.tsv line 2 repeats URI m1\n" in r.err.decode(), r
        assert "files.tsv is malformed; delete it to start over" in r.err.decode(), r
    assert (d / "walk.tsv").exists()


@pytest.mark.checks("file-snapshot/repo-link-refused")
def test_repo_link_refused(fs, tmp_path):
    """raw/state a link out of the wiki: refused before anything is read or
    written there."""
    from test_guard import _link
    t, _, _, fss = fs
    w = t / "fsw"
    if (w / "raw/state").exists():
        (w / "raw/state").rename(w / "raw/state-moved")
    _link(tmp_path / "elsewhere", w / "raw/state")
    try:
        write(t / "fshome/.cache/wiki-sources/fsw/repo-b/walk.tsv", "u1\tB/S/u1\tsha256:aa\n")
        for op in ("compare", "save"):
            assert _out(fss("repo-b", op), t) == (
                1, "", "file-snapshot: raw/state/repo-b.tsv lies outside the wiki (a link?); refused.\n")
        assert list((tmp_path / "elsewhere").iterdir()) == []
    finally:
        os.unlink(w / "raw/state") if os.path.islink(w / "raw/state") else os.rmdir(w / "raw/state")
        if (w / "raw/state-moved").exists():
            (w / "raw/state-moved").rename(w / "raw/state")


@pytest.mark.checks("file-snapshot/boundary-repo-merge")
def test_boundary_repo_merge(fs):
    """The repo path and --merge through the call form: save, then compare
    the same as in-process."""
    t, _, _, fss = fs
    d = t / "fshome/.cache/wiki-sources/fsw/repo-b"
    write(d / "walk.tsv", "u1\tB/S/u1\tsha256:aa\n")
    r = fss("repo-b", "save", "--merge", launcher=True)
    assert _out(r, t) == (0, "file-snapshot: saved 1 row to raw/state/repo-b.tsv\n", ""), r
    assert (t / "fsw/raw/state/repo-b.tsv").read_bytes() == b"u1\tB/S/u1\tsha256:aa\n"
    write(d / "walk.tsv", "u2\tB/S/u2\tunreadable\n")
    got, want = fss("repo-b", "compare", "--merge", launcher=True), fss("repo-b", "compare", "--merge")
    assert _out(got, t) == _out(want, t) == (0, (
        "new\tB/S/u2\tunreadable\n"
        "file-snapshot: summary: 1 new, 0 changed, 0 moved, 0 removed, 0 unchanged, 1 kept, 0 repeated\n"), "")
    (t / "fsw/raw/state/repo-b.tsv").unlink()



@pytest.mark.checks("file-snapshot/repo-drive-time-tokens")
def test_repo_drive_time_tokens(fs):
    """google-drive (`snapshot: repo`): RFC 3339 modified times as tokens,
    compared as text. A changed time is `changed`, the same time is no
    line, a file never seen is `new` (one copied into a folder keeps its
    old time: issue #196), and save replaces the state with the walk."""
    t, _, _, fss = fs
    w = t / "fsw"
    write(w / ".claude/sources/instances/drive.md",
          "---\nkey: drive\ntype: google-drive\nfolders:\n  - Receipts (1AbCdEf)\n---\n")
    d = t / "fshome/.cache/wiki-sources/fsw/drive"
    state = w / "raw/state/drive.tsv"
    write(d / "walk.tsv", "1Fa\tReceipts/a.pdf\t2026-12-01T09:30:00Z\n1Fb\tReceipts/b.docx\t2026-11-02T08:00:00Z\n")
    assert _out(fss("drive", "compare"), t)[1].startswith(
        "file-snapshot: no saved state raw/state/drive.tsv yet; every row is new.\n")
    assert _out(fss("drive", "save"), t) == (0, "file-snapshot: saved 2 rows to raw/state/drive.tsv\n", "")
    write(d / "walk.tsv", "1Fa\tReceipts/a.pdf\t2026-12-01T09:31:00Z\n1Fb\tReceipts/b.docx\t2026-11-02T08:00:00Z\n"
                          "1Fc\tReceipts/Old/c.pdf\t2025-03-04T10:00:00Z\n")
    assert _out(fss("drive", "compare"), t) == (0, (
        "new\tReceipts/Old/c.pdf\t2025-03-04T10:00:00Z\n"
        "changed\tReceipts/a.pdf\t2026-12-01T09:31:00Z (was 2026-12-01T09:30:00Z)\n"
        "file-snapshot: summary: 1 new, 1 changed, 0 moved, 0 removed, 1 unchanged, 0 repeated\n"), "")
    assert fss("drive", "save").rc == 0
    assert state.read_bytes() == (b"1Fc\tReceipts/Old/c.pdf\t2025-03-04T10:00:00Z\n"
                                  b"1Fa\tReceipts/a.pdf\t2026-12-01T09:31:00Z\n"
                                  b"1Fb\tReceipts/b.docx\t2026-11-02T08:00:00Z\n")
    state.unlink()

# The core, extended rules.

@pytest.mark.checks("file-snapshot/core-clean-tokens")
def test_core_clean_tokens(tmp_path):
    p = write(tmp_path / "s.tsv", "u1\tF/a\tsha256:x\nu1\tF/a\tunreadable\nu2\tF/b\ta b\n")
    rows, lines, bad = file_snapshot.clean("s.tsv", str(p), tokens=True, repeats=True)
    assert rows == [("u1", "F/a", "sha256:x"), ("u1", "F/a", "unreadable")]
    assert bad == ["s.tsv line 3 is not URI<TAB>path<TAB>token: u2\tF/b\ta b"]
    assert file_snapshot.clean("s.tsv", str(p), tokens=True)[2][0] == "s.tsv line 2 repeats URI u1"


@pytest.mark.checks("file-snapshot/core-compare-state")
def test_core_compare_state():
    snap = [("u1", "F/a", "10"), ("u2", "F/b", "h:1"), ("u3", "F/c", "h:2"), ("u3", "F/c", "h:3"),
            ("u4", "F/d", "unreadable"), ("u5", "F/e", "1")]
    walk = [("u1", "F/a", "9"), ("u1", "F/a", "010"), ("u2", "F/B", "h:1"), ("u3", "F/c", "h:3"),
            ("u4", "F/d", "h:4"), ("u6", "F/f", "h:6")]
    res, counts, kept, rep = file_snapshot.compare_state(walk, snap)
    assert res == ["moved\tF/B\tfrom F/b", "changed\tF/c\th:3 (was ?)", "changed\tF/d\th:4 (was unreadable)",
                   "removed\tF/e\t1", "new\tF/f\th:6"]
    assert (counts, kept, rep) == ((1, 2, 1, 1, 1), 0, 1)
    res, counts, kept, rep = file_snapshot.compare_state(walk, snap, merge=True)
    assert "removed\tF/e\t1" not in res and (counts, kept, rep) == ((1, 2, 1, 0, 1), 1, 1)
    assert file_snapshot.differs("10", "010") is False and file_snapshot.differs("10", "1e1") is True
    assert file_snapshot.state_lines(walk, snap) == [
        "u2\tF/B\th:1", "u1\tF/a\t010", "u3\tF/c\th:3", "u4\tF/d\th:4", "u6\tF/f\th:6"]
    assert file_snapshot.state_lines([("u9", "A/z", "1")], snap, merge=True) == [
        "u9\tA/z\t1", "u1\tF/a\t10", "u2\tF/b\th:1", "u3\tF/c\th:2", "u3\tF/c\th:3", "u4\tF/d\tunreadable",
        "u5\tF/e\t1"]


@pytest.mark.checks("file-snapshot/contract-snapshot-key")
def test_contract_snapshot_key(tmp_path):
    """reader_checks refuses a `snapshot:` other than cache or repo; an
    unknown key validates (an older plugin copy reads the new key so)."""
    from wikiplugin.sources import reader_checks
    src = (PLUGIN / "sources/onenote/SOURCE.md").read_text(encoding="utf-8")
    src = re.sub(r"^snapshot:.*\n", "", src, flags=re.M).replace("type: onenote\n", "type: x\n", 1)

    def check(n, extra):
        """Each its own file: contract caches a file's frontmatter by path."""
        f = posix(write(tmp_path / str(n) / "x/SOURCE.md", src.replace("cite_prefix:", extra + "cite_prefix:", 1)))
        return file_snapshot.sourcelib.quietly(reader_checks.validate_contract, f), f
    for n, extra in enumerate(("", "snapshot: cache\n", "snapshot: repo\n", "colour: blue\n")):
        assert check(n, extra)[0] == (True, []), extra
    (ok, errs), f = check(9, "snapshot: elsewhere\n")
    assert not ok and errs == ["%s: snapshot must be cache or repo (default cache)" % f]
