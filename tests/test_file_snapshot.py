"""`wiki.py file-snapshot` (file_snapshot.py) against a throwaway wiki and
cache. Every case runs in-process through file_snapshot.main, in both
modes (docs/adr.md, 6). One story: each walk builds on the snapshot the
step before saved. Then the types it accepts (any access: tools type,
standard or local) and refuses. A few chosen cases (BOUNDARY) run
through the call form, in both modes."""

import re
import sys

import file_snapshot
import pytest

from conftest import PLUGIN, call_main, git, norm, posix, write

FSS = [sys.executable, "-I", "-S", "-X", "utf8", posix(PLUGIN / "scripts/wiki.py"), "file-snapshot"]


def _local_type(w, name, access):
    """A local type in w copied from the standard onenote contract, renamed
    and given `access`; a non-tools type also drops its operations and its
    probe line (only access: tools lists one)."""
    src = (PLUGIN / "sources/onenote/SOURCE.md").read_text(encoding="utf-8")
    src = src.replace("type: onenote\n", "type: %s\n" % name, 1)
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
    write(inst / "teams.md", "---\nkey: teams\ntype: google-drive\nfolders:\n  - Files (1AbC)\n---\n")
    # gmail is tool-neutral now (docs/adr.md 10); the MCP type refused is local.
    write(inst / "mail.md", "---\nkey: mail\ntype: notes-mcp\nsections:\n  - Book > Section\n---\n")
    write(inst / "tickets.md", "---\nkey: tickets\ntype: jira\nsite: example.atlassian.net\n"
                               "scopes:\n  - mine | project = X\n---\n")
    write(inst / "chats.md", "---\nkey: chats\ntype: ms-teams\nfolders:\n  - Files | file:///b!d/\n---\n")
    write(inst / "notes.md", "---\nkey: notes\ntype: onenote\nsections:\n  - Book > Section\n---\n")
    write(inst / "local-notes.md", "---\nkey: local-notes\ntype: notes-tool\nsections:\n  - Book > Section\n---\n")
    write(inst / "ghost.md", "---\nkey: ghost\ntype: no-such-type\n---\n")
    # Two mcp: items with one Copilot name (ex-a-b-c): only reader_checks.py
    # refuses it (sourcelib accepts the binding).
    write(inst / "collide.md", "---\nkey: collide\ntype: onenote\nsections:\n  - Book > Section\nreader:\n"
          + "".join("  - %s: mcp:%s\n" % (o, t) for o in ("list notebooks", "list sections", "list pages",
                                                          "read page") for t in ("ex-a/b-c", "ex/a-b-c"))
          + "---\n")
    _local_type(w, "notes-tool", "tools")
    _local_type(w, "notes-mcp", "mcp")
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


@pytest.mark.parametrize("args", [
    pytest.param(["teams", "delete"], id="file-snapshot/refuse-unknown-op"),
    pytest.param(["teams", "compare", "--force"], id="file-snapshot/refuse-extra-args"),
    pytest.param(["teams"], id="file-snapshot/refuse-no-op"),
    pytest.param(["nosuch", "compare"], id="file-snapshot/refuse-no-instance"),
    pytest.param(["../x", "compare"], id="file-snapshot/refuse-bad-key"),
])
def test_refused(args, fs):
    assert fs[2](*args)[1] == 1


@pytest.mark.parametrize("key,want", [
    pytest.param("mail", "instance 'mail' is not of a tool-neutral type (access: tools).",
                 id="file-snapshot/refuse-mcp-type"),
    pytest.param("ghost", "unknown source type 'no-such-type'", id="file-snapshot/refuse-unknown-type"),
    pytest.param("collide", "collide.md doesn't validate; run /wiki:init to check it.",
                 id="file-snapshot/refuse-reader-checks"),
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
    t, _, fss, _ = fs
    assert fss("teams", "compare", cwd=t)[1] == 1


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



NAMES = ["file-snapshot/refuse-no-walk", "file-snapshot/refuse-two-fields", "file-snapshot/refuse-bad-size",
         "file-snapshot/refuse-duplicate-uri", "file-snapshot/first-run-note", "file-snapshot/first-run-new",
         "file-snapshot/crlf-path-spaces", "file-snapshot/compare-no-write", "file-snapshot/save",
         "file-snapshot/save-removes-walk", "file-snapshot/save-strips-cr", "file-snapshot/new",
         "file-snapshot/changed", "file-snapshot/removed", "file-snapshot/summary", "file-snapshot/moved",
         "file-snapshot/unchanged-silent", "file-snapshot/empty-walk-warns", "file-snapshot/empty-walk-removed",
         "file-snapshot/refuse-bad-snapshot"]


@pytest.mark.checks(*NAMES)
def test_story(fs):
    t, cache, fss, _ = fs

    def walk(text):
        write(cache / "walk.tsv", text)

    def lines(out, prefix):
        return [ln for ln in out.split("\n") if ln.startswith(prefix)]

    assert fss("teams", "compare")[1] == 1  # no walk yet
    walk("file:///b!d/1\tFiles/a.pdf\t10\nfile:///b!d/2\tFiles/b.docx\n")
    assert fss("teams", "compare")[1] == 1
    walk("file:///b!d/1\tFiles/a.pdf\tten\n")
    assert fss("teams", "compare")[1] == 1
    walk("file:///b!d/1\tFiles/a.pdf\t10\nfile:///b!d/1\tFiles/copy.pdf\t10\n")
    assert "repeats URI file:///b!d/1" in fss("teams", "compare")[0]
    walk("file:///b!d/1\tFiles/a.pdf\t10\r\nfile:///b!d/2\tFiles/AP/plan 2026.pptx\t20\r\n\r\n")
    out, _ = fss("teams", "compare")
    assert "no files.tsv yet" in out
    assert len(lines(out, "new\t")) == 2
    assert [ln for ln in out.split("\n") if "plan" in ln] == ["new\tFiles/AP/plan 2026.pptx\t20"]
    assert not (cache / "files.tsv").exists()
    out, _ = fss("teams", "save")
    assert out.rstrip("\n") == "file-snapshot: saved 2 files to @TMP@/fshome/.cache/wiki-sources/fsw/teams/files.tsv"
    assert not (cache / "walk.tsv").exists()
    assert b"\r" not in (cache / "files.tsv").read_bytes()
    walk("file:///b!d/2\tFiles/AP/plan 2026.pptx\t25\nfile:///b!d/3\tFiles/new.md\t5\n")
    out, _ = fss("teams", "compare")
    assert lines(out, "new") == ["new\tFiles/new.md\t5"]
    assert lines(out, "changed") == ["changed\tFiles/AP/plan 2026.pptx\t25 (was 20)"]
    assert lines(out, "removed") == ["removed\tFiles/a.pdf\t10"]
    assert [ln for ln in out.split("\n") if "summary" in ln] == [
        "file-snapshot: summary: 1 new, 1 changed, 0 moved, 1 removed, 0 unchanged"]
    walk("file:///b!d/1\tFiles/Archive/a.pdf\t10\nfile:///b!d/2\tFiles/AP/plan 2026.pptx\t20\n")
    out, _ = fss("teams", "compare")
    assert lines(out, "moved") == ["moved\tFiles/Archive/a.pdf\tfrom Files/a.pdf"]
    assert "plan 2026" not in out
    walk("")
    out, _ = fss("teams", "compare")
    assert "WARNING: walk.tsv is empty" in out
    assert len(lines(out, "removed")) == 2
    write(cache / "files.tsv", "garbage\n")
    walk("file:///b!d/1\tFiles/a.pdf\t10\n")
    assert fss("teams", "compare")[1] == 1


# The core, with plain values (docs/adr.md, 22).

@pytest.mark.checks("file-snapshot/core-clean")
def test_core_clean(tmp_path):
    p = write(tmp_path / "walk.tsv", "u1\tF/a\t1\r\n\r\nu2\tF/b\nu1\tF/c\t2\n \n")
    rows, lines, bad = file_snapshot.clean("walk.tsv", str(p))
    assert rows == [("u1", "F/a", "1"), ("u1", "F/c", "2")]
    assert lines == ["u1\tF/a\t1", "u2\tF/b", "u1\tF/c\t2"]
    assert bad == ["walk.tsv line 2 is not URI<TAB>path<TAB>size: u2\tF/b", "walk.tsv line 3 repeats URI u1"]


@pytest.mark.checks("file-snapshot/core-compare")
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


@pytest.mark.checks("file-snapshot/core-snapshot-dir")
def test_core_snapshot_dir(fs, monkeypatch):
    t = fs[0]
    monkeypatch.setenv("HOME", posix(t / "fshome"))
    want = posix(t / "fshome/.cache/wiki-sources/fsw/teams")
    assert file_snapshot.snapshot_dir(posix(t / "fsw"), "teams") == want
    with pytest.raises(file_snapshot.Die, match="^no instance 'nosuch' "):
        file_snapshot.snapshot_dir(posix(t / "fsw"), "nosuch")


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


@pytest.mark.checks("file-snapshot/golden-cache-mode")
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
