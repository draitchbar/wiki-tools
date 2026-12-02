"""local-folder's read.py (the call-form wrapper; read.sh, the old form,
is tested in test_install.py) against a throwaway wiki and folders.

In-process: read.py's main(argv), loaded from its file as wiki.py never
does (it runs it as a subprocess), with WIKI_PLUGIN_SCRIPTS set as
`wiki.py run` sets it: each operation, relative paths below a root
(literal first, then fnmatch per segment; a leading ./; `.` the root;
--root with several roots), an absolute path giving absolute output, and
every refusal; without the variable it exits with a message. The guard
allows the contract's forms (in-process). Through wiki.main(["run", ...]):
the subprocess with -I -S importing wrapperlib from the folder the
variable names. End to end: one call-form line with a quoted glob through
bash (Git Bash on Windows), and pwsh with --e2e."""

import importlib.util
import os
import re
import runpy
import shutil
import subprocess
import time
from unittest.mock import patch

import pytest

import wiki
from conftest import BASH, IS_WIN, PLUGIN, PLUGIN_P, SCRIPTS_P, call_main, git, norm, posix, write
from test_call_form import _cf_root, _guard
from test_guard import gw  # noqa: F401

READ_PY = PLUGIN / "sources" / "local-folder" / "read.py"
_spec = importlib.util.spec_from_file_location("lf_read", READ_PY)
lf_read = importlib.util.module_from_spec(_spec)
with patch.dict(os.environ, {"WIKI_PLUGIN_SCRIPTS": SCRIPTS_P}):
    _spec.loader.exec_module(lf_read)

LINE = re.compile(r"[fd] [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} [0-9]+ (.*)")


def _mtime(path, day):
    t = time.mktime(time.strptime(day, "%Y-%m-%d"))
    os.utime(path, (t, t))
    return path


@pytest.fixture(scope="module")
def lf(tmp_path_factory):
    """A wiki lfw with instances one (root scans), two (roots scans and
    other/one.pdf), both (roots scans and more, each with 2026/old.pdf)
    and notafolder (gmail); a call of read.py's main in it."""
    t = tmp_path_factory.mktemp("lfp")
    T = posix(t)
    git(t, "init", "-q", "lfw")
    inst = t / "lfw/.claude/sources/instances"
    for key, roots in (("one", ["scans"]), ("two", ["scans", "other/one.pdf"]), ("both", ["scans", "more"])):
        write(inst / (key + ".md"), "---\nkey: %s\ntype: local-folder\nroots:\n%s---\n"
              % (key, "".join("  - %s/%s\n" % (T, r) for r in roots)))
    write(inst / "notafolder.md", "---\nkey: notafolder\ntype: gmail\nlabels: X\n---\n")
    _mtime(write(t / "scans/2026/old.pdf", "old\n"), "2026-01-01")
    _mtime(write(t / "scans/2026/sub/new file.pdf", "new\n"), "2026-10-10")
    _mtime(write(t / "scans/2026/a (1).pdf", "paren\n"), "2026-02-01")
    _mtime(write(t / "scans/2026/it's.pdf", "apos\n"), "2026-02-02")
    _mtime(write(t / "scans/2026/x[1].pdf", "bracket\n"), "2026-02-03")
    _mtime(write(t / "scans/2026/x1.pdf", "x1\n"), "2026-02-03")
    _mtime(write(t / "scans/\u00e6ble.txt", "apple\n"), "2026-03-01")
    _mtime(write(t / "scans/_archive/x.pdf", "arch\n"), "2026-03-02")
    _mtime(write(t / "scans/brackets/a[1] (2).pdf", "both\n"), "2026-03-03")
    _mtime(write(t / "other/one.pdf", "one\n"), "2026-09-01")
    _mtime(write(t / "more/2026/old.pdf", "more\n"), "2026-01-01")
    write(t / "scans-old/x.pdf", "x\n")

    def _lf(*args, cwd=t / "lfw"):
        r = call_main(lf_read.main, list(args), cwd=cwd, env={"HOME": posix(t / "home")})
        return r.rc, norm(r.out, t).rstrip("\n"), norm(r.err, t)
    return _lf, t


def paths(o):
    """The paths of listing lines; a `root <n>: ...` header kept as is."""
    return [ln if ln.startswith("root ") else LINE.fullmatch(ln).group(1) for ln in o.split("\n") if ln]


@pytest.mark.parametrize("args,want", [
    pytest.param(["one", "list", "."], ["2026", "_archive", "brackets", "\u00e6ble.txt"],
                 id="local-folder-py/list-root"),
    pytest.param(["one", "list", "2026"], ["2026/a (1).pdf", "2026/it's.pdf", "2026/old.pdf", "2026/sub",
                                           "2026/x1.pdf", "2026/x[1].pdf"], id="local-folder-py/list-folder"),
    pytest.param(["one", "list", "./2026/sub/"], ["2026/sub/new file.pdf"], id="local-folder-py/list-dot-slash"),
    pytest.param(["one", "info", "./_archive/x.pdf"], ["_archive/x.pdf"], id="local-folder-py/info-dot-slash"),
    pytest.param(["one", "info", "."], ["."], id="local-folder-py/info-root"),
    pytest.param(["one", "info", "2026/a ?1?.pdf"], ["2026/a (1).pdf"], id="local-folder-py/glob-paren"),
    pytest.param(["one", "info", "2026/it?s.pdf"], ["2026/it's.pdf"], id="local-folder-py/glob-apostrophe"),
    pytest.param(["one", "info", "20*/s?b/*"], ["2026/sub/new file.pdf"], id="local-folder-py/glob-segments"),
    pytest.param(["one", "info", "2026/x[1].pdf"], ["2026/x[1].pdf"], id="local-folder-py/literal-first"),
    pytest.param(["one", "info", "brackets/a?1? ?2?.pdf"], ["brackets/a[1] (2).pdf"],
                 id="local-folder-py/glob-brackets-as-question"),
    pytest.param(["one", "info", "\u00e6ble.txt"], ["\u00e6ble.txt"], id="local-folder-py/non-ascii"),
    pytest.param(["one", "info", "?ble.txt"], ["\u00e6ble.txt"], id="local-folder-py/non-ascii-glob"),
    pytest.param(["two", "list", "2026/sub"], ["root 1: @TMP@/scans", "2026/sub/new file.pdf"],
                 id="local-folder-py/several-roots-header"),
    pytest.param(["two", "info", "one.pdf"], ["root 2: @TMP@/other/one.pdf", "one.pdf"],
                 id="local-folder-py/file-root-by-name"),
    pytest.param(["two", "info", "--root=2", "."], ["one.pdf"], id="local-folder-py/file-root-dot"),
    pytest.param(["both", "info", "--root=2", "2026/old.pdf"], ["2026/old.pdf"], id="local-folder-py/root-option"),
    pytest.param(["one", "new", "2026-10-01"], ["2026/sub/new file.pdf"], id="local-folder-py/new-since"),
    pytest.param(["two", "new", "2026-09-01"], ["root 1: @TMP@/scans", "2026/sub/new file.pdf",
                                                "root 2: @TMP@/other/one.pdf", "one.pdf"],
                 id="local-folder-py/new-several-roots"),
    pytest.param(["one", "list", "@T/scans/2026/sub"], ["@TMP@/scans/2026/sub/new file.pdf"],
                 id="local-folder-py/absolute-in-out"),
])
def test_reads(args, want, lf):
    _lf, t = lf
    rc, o, e = _lf(*[a.replace("@T", posix(t)) for a in args])
    assert (rc, e) == (0, ""), (o, e)
    assert paths(o) == want


@pytest.mark.checks("local-folder-py/new-never")
def test_new_never(lf):
    _lf, _ = lf
    rc, o, _ = _lf("one", "new", "never")
    assert rc == 0 and paths(o) == ["2026/a (1).pdf", "2026/it's.pdf", "2026/old.pdf", "2026/sub/new file.pdf",
                                    "2026/x1.pdf", "2026/x[1].pdf", "_archive/x.pdf", "brackets/a[1] (2).pdf",
                                    "\u00e6ble.txt"]


@pytest.mark.parametrize("date,count", [
    pytest.param("1970-01-01", 9, id="local-folder-py/new-1970"),
    pytest.param("1900-01-01", 9, id="local-folder-py/new-1900"),
    pytest.param("9999-12-31", 0, id="local-folder-py/new-9999"),
])
def test_new_far_dates(date, count, lf):
    """A date outside the platform's time range: too early is no lower
    bound, too late lists nothing (never an error)."""
    _lf, _ = lf
    rc, o, e = _lf("one", "new", date)
    assert (rc, e, len(paths(o))) == (0, "", count), (o, e)


def _link(target, link, kind):
    """A folder link: a symlink, or a junction (Windows); skip when the
    system won't make one."""
    if kind == "symlink":
        try:
            os.symlink(str(target), str(link), target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            pytest.skip("can't create a symlink here: %s" % e)
    else:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
        if r.returncode != 0:
            pytest.skip("mklink /J failed: %s" % r.stdout.decode(errors="replace"))


@pytest.mark.parametrize("kind", [
    pytest.param("symlink", id="local-folder-py/link-symlink"),
    pytest.param("junction", id="local-folder-py/link-junction",
                 marks=pytest.mark.skipif(not IS_WIN, reason="junctions are Windows only")),
])
def test_links(kind, tmp_path):
    """A linked folder below the root leads outside it: `new` doesn't
    follow it, `list` refuses it and anything through it (find printed
    nothing there either); `copy` and `info` refuse a path through it."""
    git(tmp_path, "init", "-q", "lk")
    w = tmp_path / "lk"
    write(w / ".claude/sources/instances/lk.md",
          "---\nkey: lk\ntype: local-folder\nroots:\n  - %s/root\n---\n" % posix(tmp_path))
    write(tmp_path / "root/real/a.txt", "a\n")
    write(tmp_path / "outside/sub/secret.txt", "s\n")
    _link(tmp_path / "outside", tmp_path / "root/link", kind)

    def lk(*args):
        r = call_main(lf_read.main, ["lk"] + list(args), cwd=w, env={"HOME": posix(tmp_path / "home")})
        return r.rc, norm(r.out, tmp_path), norm(r.err, tmp_path)
    rc, o, _ = lk("new", "never")
    assert rc == 0 and paths(o) == ["real/a.txt"], o
    for p in ("link", "link/sub", "@T/root/link"):
        rc, o, e = lk("list", p.replace("@T", posix(tmp_path)))
        assert (rc, o) == (1, "") and "is a link or junction" in e, (p, e)
    assert lk("list", ".")[0] == 0
    # copy and info don't reach through it either; info shows the link itself.
    for op, p in (("copy", "link/sub/secret.txt"), ("copy", "@T/root/link/sub/secret.txt"),
                  ("info", "link/sub"), ("info", "link/sub/secret.txt")):
        rc, o, e = lk(op, p.replace("@T", posix(tmp_path)))
        assert (rc, o) == (1, "") and "is a link or junction" in e, (op, p, e)
    assert not list(tmp_path.glob("home/**/secret.txt"))
    assert lk("info", "link")[0] == 0
    assert lk("copy", "real/a.txt")[0] == 0


@pytest.mark.checks("local-folder-py/listing-line")
def test_listing_line(lf):
    """`<f|d> <YYYY-MM-DD HH:MM> <bytes> <path>`, the local modification time."""
    _lf, _ = lf
    assert _lf("one", "info", "2026/old.pdf")[1] == "f 2026-01-01 00:00 4 2026/old.pdf"


@pytest.mark.parametrize("args,dest,content", [
    pytest.param(["one", "copy", "2026/a ?1?.pdf"], "lfw/one/2026/a (1).pdf", "paren\n",
                 id="local-folder-py/copy-glob"),
    pytest.param(["two", "copy", "one.pdf"], "lfw/two/one.pdf", "one\n", id="local-folder-py/copy-file-root"),
    pytest.param(["one", "copy", "@T/scans/2026/sub/new file.pdf"], "lfw/one/2026/sub/new file.pdf", "new\n",
                 id="local-folder-py/copy-absolute"),
])
def test_copy(args, dest, content, lf):
    """The copy below the key's cache folder, modification time kept; the
    source untouched."""
    _lf, t = lf
    rc, o, e = _lf(*[a.replace("@T", posix(t)) for a in args])
    want = t / "home/.cache/wiki-sources" / dest
    assert (rc, o, e) == (0, "local-folder: copied to @TMP@/home/.cache/wiki-sources/" + dest, "")
    assert want.read_text() == content
    src = {"paren\n": "scans/2026/a (1).pdf", "one\n": "other/one.pdf", "new\n": "scans/2026/sub/new file.pdf"}
    assert int(want.stat().st_mtime) == int((t / src[content]).stat().st_mtime)
    assert (t / src[content]).read_text() == content


@pytest.mark.parametrize("args,msg", [
    pytest.param(["one", "delete", "2026"], "operation 'delete' is not allowed", id="local-folder-py/refuse-op"),
    pytest.param(["one", "list"], "usage: read.py", id="local-folder-py/refuse-few-args"),
    pytest.param(["one", "list", "2026", "x", "y"], "usage: read.py", id="local-folder-py/refuse-extra-args"),
    pytest.param(["one", "list", "--force", "2026"], "usage: read.py", id="local-folder-py/refuse-option"),
    pytest.param(["nosuch", "list", "."], "no instance 'nosuch'", id="local-folder-py/refuse-no-instance"),
    pytest.param(["../x", "list", "."], "invalid instance key", id="local-folder-py/refuse-bad-key"),
    pytest.param(["notafolder", "list", "."], "not a local-folder instance", id="local-folder-py/refuse-wrong-type"),
    pytest.param(["one", "list", "2026/../.."], "'.' and '..' are not allowed", id="local-folder-py/refuse-dotdot"),
    pytest.param(["one", "list", "../scans-old"], "'.' and '..' are not allowed",
                 id="local-folder-py/refuse-dotdot-lead"),
    pytest.param(["one", "info", "2026/./old.pdf"], "'.' and '..' are not allowed", id="local-folder-py/refuse-dot"),
    pytest.param(["one", "list", ""], "the path is empty", id="local-folder-py/refuse-empty"),
    pytest.param(["one", "list", "\\2026"], "is not a relative path", id="local-folder-py/refuse-backslash-lead"),
    pytest.param(["one", "list", "\\\\srv\\share"], "is not a relative path", id="local-folder-py/refuse-unc"),
    pytest.param(["one", "list", "~\\2026"], "is not a relative path", id="local-folder-py/refuse-home-backslash"),
    pytest.param(["one", "info", "C:x"], "names a drive or a stream", id="local-folder-py/refuse-windows-drive",
                 marks=pytest.mark.skipif(not IS_WIN, reason="Windows only")),
    pytest.param(["one", "info", "./C:/x"], "names a drive or a stream",
                 id="local-folder-py/refuse-windows-dot-drive", marks=pytest.mark.skipif(not IS_WIN, reason="Windows only")),
    pytest.param(["one", "info", "2026/C:/x"], "names a drive or a stream",
                 id="local-folder-py/refuse-windows-inner-drive",
                 marks=pytest.mark.skipif(not IS_WIN, reason="Windows only")),
    pytest.param(["one", "list", "@T"], "outside the roots", id="local-folder-py/refuse-outside"),
    pytest.param(["one", "list", "@T/scans-old"], "outside the roots", id="local-folder-py/refuse-sibling"),
    pytest.param(["one", "list", "@T/scans/../scans-old"], "'.' and '..' are not allowed",
                 id="local-folder-py/refuse-absolute-dotdot"),
    pytest.param(["one", "copy", "nosuch.pdf"], "nothing matches 'nosuch.pdf'", id="local-folder-py/refuse-no-match"),
    pytest.param(["one", "copy", "2026/*.pdf"], "matches 5 paths", id="local-folder-py/refuse-ambiguous-glob"),
    pytest.param(["two", "list", "."], "add --root=<n>", id="local-folder-py/refuse-several-roots-dot"),
    pytest.param(["both", "copy", "2026/old.pdf"], "add --root=<n>", id="local-folder-py/refuse-several-roots"),
    pytest.param(["one", "list", "--root=2", "."], "has 1 root", id="local-folder-py/refuse-root-range"),
    pytest.param(["one", "list", "--root=x", "."], "usage: read.py", id="local-folder-py/refuse-root-value"),
    pytest.param(["one", "new", "yesterday"], "date must be YYYY-MM-DD or never", id="local-folder-py/refuse-date"),
    pytest.param(["one", "new", "2026-02-30"], "date must be YYYY-MM-DD or never",
                 id="local-folder-py/refuse-bad-day"),
    pytest.param(["one", "copy", "2026"], "is not a plain file", id="local-folder-py/refuse-copy-folder"),
    pytest.param(["one", "list", "2026/old.pdf"], "is not a folder; use info", id="local-folder-py/refuse-list-file"),
    pytest.param(["two", "list", "--root=2", "."], "is not a folder; use info",
                 id="local-folder-py/refuse-list-file-root"),
])
def test_refused(args, msg, lf):
    _lf, t = lf
    rc, o, e = _lf(*[a.replace("@T", posix(t)) for a in args])
    assert (rc, o) == (1, "") and e.startswith("local-folder: ") and msg in e, e


@pytest.mark.checks("local-folder-py/refuse-outside-git")
def test_outside_git(lf):
    _lf, t = lf
    rc, _, e = _lf("one", "list", ".", cwd=t)
    assert rc == 1 and "not inside a git repo" in e


@pytest.mark.checks("local-folder-py/refuse-invalid-instance")
def test_invalid_instance(tmp_path):
    w = tmp_path / "bad"
    git(tmp_path, "init", "-q", "bad")
    write(w / ".claude/sources/instances/rel.md", "---\nkey: rel\ntype: local-folder\nroots:\n  - scans\n---\n")
    r = call_main(lf_read.main, ["rel", "list", "."], cwd=w)
    assert r.rc == 1 and b"doesn't validate; run /wiki:init" in r.err


@pytest.mark.skipif(IS_WIN, reason="POSIX only: NTFS names have no ':'")
@pytest.mark.checks("local-folder-py/colon-name")
def test_colon_name(tmp_path):
    """A name with a colon (a:b.txt, C:x) is a plain name on POSIX: info
    and copy reach it."""
    w = tmp_path / "cn"
    git(tmp_path, "init", "-q", "cn")
    write(w / ".claude/sources/instances/cn.md",
          "---\nkey: cn\ntype: local-folder\nroots:\n  - %s/r\n---\n" % posix(tmp_path))
    write(tmp_path / "r/a:b.txt", "colon\n")
    write(tmp_path / "r/C:x", "drive-like\n")
    env = {"HOME": posix(tmp_path / "home")}
    r = call_main(lf_read.main, ["cn", "info", "a:b.txt"], cwd=w, env=env)
    assert r.rc == 0 and paths(norm(r.out, tmp_path)) == ["a:b.txt"], r
    r = call_main(lf_read.main, ["cn", "info", "C:x"], cwd=w, env=env)
    assert r.rc == 0 and paths(norm(r.out, tmp_path)) == ["C:x"], r
    r = call_main(lf_read.main, ["cn", "copy", "a:b.txt"], cwd=w, env=env)
    assert r.rc == 0, r
    assert (tmp_path / "home/.cache/wiki-sources/cn/cn/a:b.txt").read_text() == "colon\n"


@pytest.mark.checks("local-folder-py/missing-root")
def test_missing_root(tmp_path):
    """`new` reports a root that doesn't exist and goes on; a path below it
    matches nothing."""
    w = tmp_path / "mr"
    git(tmp_path, "init", "-q", "mr")
    T = posix(tmp_path)
    write(w / ".claude/sources/instances/mr.md",
          "---\nkey: mr\ntype: local-folder\nroots:\n  - %s/gone\n  - %s/here\n---\n" % (T, T))
    write(tmp_path / "here/a.txt", "a\n")
    r = call_main(lf_read.main, ["mr", "new", "never"], cwd=w)
    assert r.rc == 0 and norm(r.err, tmp_path) == "local-folder: root @TMP@/gone does not exist\n"
    assert paths(norm(r.out, tmp_path)) == ["root 2: @TMP@/here", "a.txt"]
    r = call_main(lf_read.main, ["mr", "info", "--root=1", "a.txt"], cwd=w)
    assert r.rc == 1 and b"nothing matches" in r.err


@pytest.mark.skipif(not IS_WIN, reason="Windows only: a root written /c/...")
@pytest.mark.checks("local-folder-py/windows-mount-root")
def test_windows_mount_root(tmp_path):
    """A root written in Git Bash's /c/... form is the C:/... folder."""
    w = tmp_path / "wm"
    git(tmp_path, "init", "-q", "wm")
    T = posix(tmp_path)
    mount = "/" + T[0].lower() + T[2:]
    write(w / ".claude/sources/instances/wm.md", "---\nkey: wm\ntype: local-folder\nroots:\n  - %s/s\n---\n" % mount)
    write(tmp_path / "s/a.txt", "a\n")
    r = call_main(lf_read.main, ["wm", "info", "a.txt"], cwd=w)
    assert r.rc == 0 and paths(norm(r.out, tmp_path)) == ["a.txt"]


@pytest.mark.checks("local-folder-py/no-plugin-scripts-variable")
def test_no_variable():
    """Started other than by `wiki.py run` (no WIKI_PLUGIN_SCRIPTS): it
    exits with a message before importing anything of the plugin's."""
    r = call_main(lambda: runpy.run_path(str(READ_PY), run_name="__main__"), None,
                  env={"WIKI_PLUGIN_SCRIPTS": None})
    assert r.rc == "local-folder: run it as {wiki} run local-folder read.py ...", r


# --- the guard allows the contract's forms ----------------------------------------

@pytest.mark.parametrize("args", [
    pytest.param("new never", id="local-folder-py/guard-new"),
    pytest.param("list '.'", id="local-folder-py/guard-list-root"),
    pytest.param("copy './_archive/x.pdf'", id="local-folder-py/guard-dot-slash"),
    pytest.param("copy '2026/a ?1?.pdf'", id="local-folder-py/guard-glob"),
    pytest.param("list --root=2 '.'", id="local-folder-py/guard-root-option"),
])
def test_guard_allows(args, gw):  # noqa: F811
    d, why = _guard(gw, _cf_root(PLUGIN_P, "run local-folder read.py scans " + args))
    assert d == "allow", why


# --- through wiki.py run (a subprocess, -I -S) -----------------------------------

@pytest.mark.checks("local-folder-py/wiki-run")
def test_wiki_run(lf):
    """wiki.py run local-folder read.py: the contract lists it, and the
    subprocess imports wrapperlib though -I leaves the plugin's scripts
    off sys.path: WIKI_PLUGIN_SCRIPTS reaches it (without it read.py
    exits 1 before copying)."""
    _, t = lf
    r = call_main(wiki.main, ["run", "local-folder", "read.py", "one", "copy", "2026/it?s.pdf"],
                  cwd=t / "lfw", env={"HOME": posix(t / "home")})
    assert r.rc == 0, r
    assert (t / "home/.cache/wiki-sources/lfw/one/2026/it's.pdf").read_text() == "apos\n"


# --- end to end: the call form in a real shell --------------------------------

PY = "py -3" if IS_WIN else "python3"


def _shell(name):
    if name == "pwsh":
        pwsh = shutil.which("pwsh")
        if pwsh is None:
            if IS_WIN:
                pytest.fail("pwsh (PowerShell 7) not on PATH")
            pytest.skip("pwsh not on PATH")
        return lambda f: [pwsh, "-NoProfile", "-NonInteractive", "-File", posix(f)]
    return lambda f: [BASH, posix(f)]


@pytest.mark.parametrize("shell", [
    pytest.param("bash", id="local-folder-py/e2e-bash"),
    pytest.param("pwsh", id="local-folder-py/e2e-pwsh", marks=pytest.mark.e2e_only("another shell")),
])
def test_e2e_call_form(shell, lf, tmp_path):
    """The contract's line with a quoted glob, as a session runs it: the
    shell keeps the pattern, read.py matches it."""
    _, t = lf
    line = "%s -I -S -X utf8 '%s/scripts/wiki.py' run local-folder read.py one info '2026/a ?1?.pdf'\n" % (
        PY, PLUGIN_P)
    f = write(tmp_path / ("call.ps1" if shell == "pwsh" else "call.sh"), line)
    env = dict(os.environ, HOME=posix(t / "home"))
    r = subprocess.run(_shell(shell)(f), cwd=str(t / "lfw"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, env=env, timeout=120)
    assert r.returncode == 0, r
    assert paths(norm(r.stdout, t)) == ["2026/a (1).pdf"]
