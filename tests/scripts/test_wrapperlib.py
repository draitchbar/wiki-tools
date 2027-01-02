"""wrapperlib.py, the shared checks of a type's Python wrapper, in-process
(docs/adr.md, 6): each public function against a throwaway wiki with a
local filesystem type `tl` (contract listing tool.py) and its instances.
A wiki-local .py wrapper using the documented idiom runs through
wiki.main(["run", ...]), a subprocess with -I -S that finds wrapperlib
through WIKI_PLUGIN_SCRIPTS; without the variable the idiom exits with its
message."""

import os
import runpy
import sys
import time

import pytest
import wiki
import wrapperlib

from conftest import IS_WIN, call_main, git, norm, posix, write
from test_local_folder import _link

CONTRACT = """---
type: tl
title: Test folder (local test type)
access: filesystem
platforms:
  - linux
  - windows
parameters:
  - roots (required): absolute folder or file paths outside the wiki
state:
  - last_checked: date
cite_prefix: Test
read_tools:
bookkeeping_tools:
forbidden_tools:
guard_words:
scripts:
  - tool.py
---

# Source type: tl

## Check
## List new
## Fetch
## Mark ingested
## Cite
## Resolve citation
## Caveats
"""

# A wiki-local wrapper, written as the docstring's idiom says.
TOOL = r'''import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("tl: run it as {wiki} run tl tool.py ...")
sys.path.insert(0, d)
import wrapperlib  # noqa: E402


def _main(argv):
    if len(argv) != 2:
        raise wrapperlib.Refused("usage: tool.py <key> <path>")
    inst = wrapperlib.instance(argv[0], "tl")
    n, root, path, shown = wrapperlib.resolve(inst, argv[1])
    with open(path, encoding="utf-8") as f:
        wrapperlib.out("%d %s: %s" % (n, shown, f.read().strip()))
    return 0


sys.exit(wrapperlib.main("tl", _main, sys.argv[1:]))
'''


def _inst(w, key, type_, roots):
    write(w / (".claude/sources/instances/%s.md" % key), "---\nkey: %s\ntype: %s\nroots:\n%s---\n"
          % (key, type_, "".join("  - %s\n" % r for r in roots)))


@pytest.fixture(scope="module")
def wl(tmp_path_factory):
    """A wiki wl with the local type tl and instances k (root one), two
    (roots one and two), file (root one/a.txt), rel (a relative root: not
    validating) and other (type bookish); folders one and two."""
    t = tmp_path_factory.mktemp("wl")
    T = posix(t)
    git(t, "init", "-q", "wl")
    w = t / "wl"
    write(w / ".claude/sources/types/tl/SOURCE.md", CONTRACT)
    write(w / ".claude/sources/types/tl/tool.py", TOOL)
    _inst(w, "k", "tl", [T + "/one"])
    _inst(w, "two", "tl", [T + "/one", T + "/two"])
    _inst(w, "file", "tl", [T + "/one/a.txt"])
    _inst(w, "rel", "tl", ["one"])
    write(w / ".claude/sources/instances/other.md", "---\nkey: other\ntype: bookish\nshelf: x\n---\n")
    write(t / "one/a.txt", "a\n")
    write(t / "one/b.txt", "b\n")
    write(t / "one/sub/c [1].txt", "c\n")
    write(t / "two/b.txt", "b2\n")
    return t, w


def call(fn, cwd=None, env=None):
    """fn() in-process with cwd and env set: (Result, fn's value)."""
    got = []
    r = call_main(lambda _: got.append(fn()) or 0, [], cwd=cwd, env=env)
    return r, (got[0] if got else None)


def refused(fn, cwd=None, env=None):
    """The message of the Refused that fn() raises."""
    def body():
        with pytest.raises(wrapperlib.Refused) as e:
            fn()
        return str(e.value)
    r, msg = call(body, cwd, env)
    assert r.rc == 0, r
    return msg


# --- main, out, note ------------------------------------------------------------

@pytest.mark.checks("wrapperlib/main-rc")
def test_main_rc():
    """body's exit code passes through; out() writes LF only, any byte kept."""
    def body(argv):
        wrapperlib.out("x " + " ".join(argv) + " \udcff")
        return 7
    r = call_main(lambda a: wrapperlib.main("lbl", body, a), ["a", "b"])
    assert (r.rc, r.out, r.err) == (7, b"x a b \xff\n", b"")


@pytest.mark.checks("wrapperlib/main-refused")
def test_main_refused():
    """Refused: `<label>: <msg>` on stderr, exit 1; stdout flushed first."""
    def body(argv):
        wrapperlib.out("first")
        wrapperlib.note("a note")
        raise wrapperlib.Refused("no.")
    r = call_main(lambda a: wrapperlib.main("lbl", body, a), [])
    assert (r.rc, r.out, r.err) == (1, b"first\n", b"lbl: a note\nlbl: no.\n")
    assert r.merged == b"first\nlbl: a note\nlbl: no.\n"


@pytest.mark.checks("wrapperlib/env-name")
def test_env_name():
    assert wrapperlib.ENV == wiki.WRAPPER_ENV == "WIKI_PLUGIN_SCRIPTS"


# --- instance ---------------------------------------------------------------------

@pytest.mark.checks("wrapperlib/instance")
def test_instance(wl):
    t, w = wl
    r, inst = call(lambda: wrapperlib.instance("two", "tl"), cwd=w / ".claude")
    assert r.rc == 0, r
    assert os.path.samefile(inst.root, w) and inst.wiki == "wl" and inst.key == "two"
    assert os.path.samefile(inst.file, w / ".claude/sources/instances/two.md")
    assert inst.field("type") == "tl" and inst.values("roots") == [posix(t) + "/one", posix(t) + "/two"]
    roots = inst.roots()
    assert [(x.n, x.path, x.is_file(), x.shown_self()) for x in roots] == [
        (1, posix(t) + "/one", False, "."), (2, posix(t) + "/two", False, ".")]
    assert [(x.n, x.path) for x in inst.roots(2)] == [(2, posix(t) + "/two")]


@pytest.mark.parametrize("key,type_,msg", [
    pytest.param("../x", "tl", "invalid instance key '../x'", id="wrapperlib/instance-bad-key"),
    pytest.param("nosuch", "tl", "no instance 'nosuch' (@W@/.claude/sources/instances/nosuch.md).",
                 id="wrapperlib/instance-missing"),
    pytest.param("other", "tl", "instance 'other' is not a tl instance.", id="wrapperlib/instance-wrong-type"),
    pytest.param("rel", "tl", "instance file @W@/.claude/sources/instances/rel.md doesn't validate; "
                 "run /wiki:init to check it.", id="wrapperlib/instance-not-valid"),
])
def test_instance_refused(key, type_, msg, wl):
    _, w = wl
    got = refused(lambda: wrapperlib.instance(key, type_), cwd=w)
    _, root = call(lambda: wrapperlib.sourcelib.toplevel(None), cwd=w)
    assert got.replace(root, "@W@") == msg


@pytest.mark.checks("wrapperlib/instance-outside-git")
def test_instance_outside_git(wl):
    t, _ = wl
    assert refused(lambda: wrapperlib.instance("k", "tl"), cwd=t) == "not inside a git repo; run from a wiki."


@pytest.mark.parametrize("pick,msg", [
    pytest.param(3, "--root=3: instance 'two' has 2 roots.", id="wrapperlib/roots-pick-range"),
    pytest.param(0, "--root=0: instance 'two' has 2 roots.", id="wrapperlib/roots-pick-zero"),
])
def test_roots_pick_refused(pick, msg, wl):
    _, w = wl
    assert refused(lambda: wrapperlib.instance("two", "tl").roots(pick), cwd=w) == msg


@pytest.mark.checks("wrapperlib/roots-file-and-unconverted")
def test_roots_file_and_unconverted(wl):
    """A file root shows itself by name; a root Windows can't convert (a
    Git Bash mount path) stays as written, so it never exists."""
    t, w = wl
    r, roots = call(lambda: wrapperlib.instance("file", "tl").roots(), cwd=w)
    assert [(x.path, x.is_file(), x.shown_self()) for x in roots] == [(posix(t) + "/one/a.txt", True, "a.txt")]
    assert wrapperlib.Root(1, "/tmp/wrapperlib-none").path == "/tmp/wrapperlib-none"
    assert wrapperlib.Root(1, "~/x\\y").path == wrapperlib.native(wrapperlib.contract.raw_home() + "/x/y")


# --- segments, has_dots -----------------------------------------------------------

@pytest.mark.parametrize("arg,want", [
    pytest.param(".", [], id="wrapperlib/segments-dot"),
    pytest.param("./", [], id="wrapperlib/segments-dot-slash"),
    pytest.param("./a", ["a"], id="wrapperlib/segments-lead-dot"),
    pytest.param("././a", ["a"], id="wrapperlib/segments-lead-dots"),
    pytest.param("a//b/", ["a", "b"], id="wrapperlib/segments-slashes"),
    pytest.param("a\\b", ["a", "b"], id="wrapperlib/segments-backslash"),
    pytest.param("a b/*.pdf", ["a b", "*.pdf"], id="wrapperlib/segments-glob"),
    pytest.param(".//x", ["x"], id="wrapperlib/segments-dot-slash-slash"),
])
def test_segments(arg, want):
    assert wrapperlib.segments(arg) == want


@pytest.mark.parametrize("arg,msg", [
    pytest.param("", "the path is empty; '.' is the root.", id="wrapperlib/segments-empty"),
    pytest.param("..", "'.' and '..' are not allowed in paths.", id="wrapperlib/segments-dotdot"),
    pytest.param("a/./b", "'.' and '..' are not allowed in paths.", id="wrapperlib/segments-inner-dot"),
    pytest.param("a\\..\\b", "'.' and '..' are not allowed in paths.", id="wrapperlib/segments-backslash-dotdot"),
    pytest.param("/x", None, id="wrapperlib/segments-absolute"),
    pytest.param("~/x", None, id="wrapperlib/segments-home"),
    pytest.param("\\x", None, id="wrapperlib/segments-backslash-lead"),
    pytest.param("\\\\srv\\share", None, id="wrapperlib/segments-unc"),
    pytest.param("~\\x", None, id="wrapperlib/segments-home-backslash"),
    pytest.param("./~/x", None, id="wrapperlib/segments-dot-home"),
])
def test_segments_refused(arg, msg):
    """Every platform: empty, `.`/`..`, and a leading `/` or `~/` after
    `\\` -> `/` and the leading `./` dropped."""
    with pytest.raises(wrapperlib.Refused) as e:
        wrapperlib.segments(arg)
    want = msg or "'%s' is not a relative path; give a path below the root ('.' is the root)." % arg
    assert str(e.value) == want


DRIVE_FORMS = ["C:x", "C:/x", "c:\\x", "./C:/x", "a/C:/x", "a/b:c.txt"]


@pytest.mark.skipif(not IS_WIN, reason="Windows only: a segment `<letter>:` is a drive or a stream")
@pytest.mark.parametrize("arg", [pytest.param(a, id="wrapperlib/segments-windows-drive-%d" % i)
                                 for i, a in enumerate(DRIVE_FORMS)])
def test_segments_windows_drive(arg):
    with pytest.raises(wrapperlib.Refused) as e:
        wrapperlib.segments(arg)
    assert str(e.value) == ("'%s' names a drive or a stream (a letter and ':'); give a path below the root "
                            "('.' is the root)." % arg)


@pytest.mark.skipif(IS_WIN, reason="POSIX only: `:` is a plain character in a name")
@pytest.mark.parametrize("arg,want", [
    pytest.param("C:x", ["C:x"], id="wrapperlib/segments-posix-colon"),
    pytest.param("./C:/x", ["C:", "x"], id="wrapperlib/segments-posix-colon-dir"),
    pytest.param("a/b:c.txt", ["a", "b:c.txt"], id="wrapperlib/segments-posix-colon-name"),
])
def test_segments_posix_colon(arg, want):
    assert wrapperlib.segments(arg) == want


@pytest.mark.parametrize("p,want", [
    pytest.param("a/../b", True, id="wrapperlib/has-dots-dotdot"),
    pytest.param(".", True, id="wrapperlib/has-dots-dot"),
    pytest.param("a\\.\\b", True, id="wrapperlib/has-dots-backslash"),
    pytest.param("a/..b/.c", False, id="wrapperlib/has-dots-names"),
])
def test_has_dots(p, want):
    assert wrapperlib.has_dots(p) is want


# --- resolve, absolute ------------------------------------------------------------

@pytest.mark.parametrize("key,arg,pick,want", [
    pytest.param("k", "a.txt", None, (1, "@T@/one", "@T@/one/a.txt", "a.txt"), id="wrapperlib/resolve-literal"),
    pytest.param("k", ".", None, (1, "@T@/one", "@T@/one", "."), id="wrapperlib/resolve-root"),
    pytest.param("k", "s?b/c ?1?.txt", None, (1, "@T@/one", "@T@/one/sub/c [1].txt", "sub/c [1].txt"),
                 id="wrapperlib/resolve-glob"),
    pytest.param("k", "sub/c [1].txt", None, (1, "@T@/one", "@T@/one/sub/c [1].txt", "sub/c [1].txt"),
                 id="wrapperlib/resolve-literal-first"),
    pytest.param("two", "a.txt", None, (1, "@T@/one", "@T@/one/a.txt", "a.txt"), id="wrapperlib/resolve-several"),
    pytest.param("two", "b.txt", 2, (2, "@T@/two", "@T@/two/b.txt", "b.txt"), id="wrapperlib/resolve-pick"),
    pytest.param("file", ".", None, (1, "@T@/one/a.txt", "@T@/one/a.txt", "a.txt"), id="wrapperlib/resolve-file-root"),
    pytest.param("file", "a.*", None, (1, "@T@/one/a.txt", "@T@/one/a.txt", "a.txt"),
                 id="wrapperlib/resolve-file-root-glob"),
])
def test_resolve(key, arg, pick, want, wl):
    t, w = wl
    r, got = call(lambda: wrapperlib.resolve(wrapperlib.instance(key, "tl"), arg, pick), cwd=w)
    assert r.rc == 0, r
    assert tuple(x.replace(posix(t), "@T@") if isinstance(x, str) else x for x in got) == want


@pytest.mark.parametrize("key,arg,pick,msg", [
    pytest.param("k", "nosuch", None, "nothing matches 'nosuch' below the root.", id="wrapperlib/resolve-nothing"),
    pytest.param("two", "nosuch", None, "nothing matches 'nosuch' below the roots.",
                 id="wrapperlib/resolve-nothing-roots"),
    pytest.param("k", "?.txt", None, "'?.txt' matches 2 paths (a.txt, b.txt); name exactly one.",
                 id="wrapperlib/resolve-ambiguous"),
    pytest.param("two", "b.txt", None, "'b.txt' matches 2 paths (root 1: b.txt, root 2: b.txt); name exactly one; "
                 "add --root=<n>.", id="wrapperlib/resolve-ambiguous-roots"),
    pytest.param("two", ".", None, "'.' is the root of each of 2 roots; add --root=<n>.",
                 id="wrapperlib/resolve-root-of-several"),
    pytest.param("two", "a.txt", 3, "--root=3: instance 'two' has 2 roots.", id="wrapperlib/resolve-pick-range"),
    pytest.param("k", "../two", None, "'.' and '..' are not allowed in paths.", id="wrapperlib/resolve-dotdot"),
    pytest.param("k", "\\x", None, "'\\x' is not a relative path; give a path below the root ('.' is the root).",
                 id="wrapperlib/resolve-backslash-lead"),
    pytest.param("k", "C:x", None, "'C:x' names a drive or a stream (a letter and ':'); give a path below the root "
                 "('.' is the root).", id="wrapperlib/resolve-windows-drive",
                 marks=pytest.mark.skipif(not IS_WIN, reason="Windows only")),
])
def test_resolve_refused(key, arg, pick, msg, wl):
    _, w = wl
    assert refused(lambda: wrapperlib.resolve(wrapperlib.instance(key, "tl"), arg, pick), cwd=w) == msg


@pytest.mark.checks("wrapperlib/resolve-many")
def test_resolve_many(tmp_path):
    """More than five matches: the first five named, the rest counted."""
    git(tmp_path, "init", "-q", "w")
    _inst(tmp_path / "w", "k", "tl", [posix(tmp_path) + "/r"])
    write(tmp_path / "w/.claude/sources/types/tl/SOURCE.md", CONTRACT)
    write(tmp_path / "w/.claude/sources/types/tl/tool.py", TOOL)
    for i in range(7):
        write(tmp_path / ("r/f%d" % i), "")
    msg = refused(lambda: wrapperlib.resolve(wrapperlib.instance("k", "tl"), "f*"), cwd=tmp_path / "w")
    assert msg == "'f*' matches 7 paths (f0, f1, f2, f3, f4 and 2 more); name exactly one."


@pytest.mark.parametrize("arg,pick,want", [
    pytest.param("@T@/one/a.txt", None, (1, "@T@/one", "@T@/one/a.txt", "@T@/one/a.txt"),
                 id="wrapperlib/absolute-under-root"),
    pytest.param("@T@/one", None, (1, "@T@/one", "@T@/one", "@T@/one"), id="wrapperlib/absolute-root"),
    pytest.param("@T@/two/b.txt", None, (2, "@T@/two", "@T@/two/b.txt", "@T@/two/b.txt"),
                 id="wrapperlib/absolute-second-root"),
    pytest.param("a.txt", None, None, id="wrapperlib/absolute-not"),
    pytest.param("C:x", None, None, id="wrapperlib/absolute-not-drive-relative"),
])
def test_absolute(arg, pick, want, wl):
    t, w = wl
    r, got = call(lambda: wrapperlib.absolute(wrapperlib.instance("two", "tl"), arg.replace("@T@", posix(t)), pick),
                  cwd=w)
    assert r.rc == 0, r
    if want is None:
        assert got is None
    else:
        assert tuple(x.replace(posix(t), "@T@") if isinstance(x, str) else x for x in got) == want


@pytest.mark.parametrize("key,arg,pick,msg", [
    pytest.param("k", "@T@/two/b.txt", None, "'@T@/two/b.txt' is outside the roots of instance 'k'.",
                 id="wrapperlib/absolute-outside"),
    pytest.param("k", "@T@/one-old", None, "'@T@/one-old' is outside the roots of instance 'k'.",
                 id="wrapperlib/absolute-sibling"),
    pytest.param("two", "@T@/two/b.txt", 1, "'@T@/two/b.txt' is outside the roots of instance 'two'.",
                 id="wrapperlib/absolute-picked-root"),
    pytest.param("k", "@T@/one/../two", None, "'.' and '..' are not allowed in paths.",
                 id="wrapperlib/absolute-dotdot"),
    pytest.param("k", "@T@/one/nosuch", None, "'@T@/one/nosuch' does not exist.", id="wrapperlib/absolute-missing"),
])
def test_absolute_refused(key, arg, pick, msg, wl):
    t, w = wl
    got = refused(lambda: wrapperlib.absolute(wrapperlib.instance(key, "tl"), arg.replace("@T@", posix(t)), pick),
                  cwd=w)
    assert got.replace(posix(t), "@T@") == msg


# --- links ------------------------------------------------------------------------

@pytest.mark.parametrize("kind", [
    pytest.param("symlink", id="wrapperlib/linked-part-symlink"),
    pytest.param("junction", id="wrapperlib/linked-part-junction",
                 marks=pytest.mark.skipif(not IS_WIN, reason="junctions are Windows only")),
])
def test_linked_part(kind, tmp_path):
    """The first linked part below the root, a symlink or a junction; a
    plain path has none."""
    write(tmp_path / "root/real/a.txt", "a\n")
    write(tmp_path / "outside/sub/s.txt", "s\n")
    _link(tmp_path / "outside", tmp_path / "root/link", kind)
    R = posix(tmp_path / "root")
    assert wrapperlib.is_link(R + "/link") and not wrapperlib.is_link(R + "/real")
    assert not wrapperlib.is_link(R + "/nosuch")
    assert wrapperlib.linked_part(R, R + "/link/sub/s.txt") == "link"
    assert wrapperlib.linked_part(R, R + "/link") == "link"
    assert wrapperlib.linked_part(R, R + "/real/a.txt") == ""
    assert wrapperlib.linked_part(R, R) == ""


# --- native, cache_path, sort_key -------------------------------------------------

@pytest.mark.checks("wrapperlib/native")
def test_native():
    assert wrapperlib.native("C:/x") == "C:/x" and wrapperlib.native("rel/x") == "rel/x"
    if not IS_WIN:
        assert wrapperlib.native("/tmp/x") == "/tmp/x"
        return
    assert wrapperlib.native("/c/x y") == "c:/x y"
    with pytest.raises(wrapperlib.Refused, match="/tmp/x is a Git Bash path"):
        wrapperlib.native("/tmp/x")


@pytest.mark.checks("wrapperlib/cache-path")
def test_cache_path(wl, tmp_path):
    """<home>/.cache/wiki-sources/<wiki>/<key>/<rel>, its folder made."""
    _, w = wl
    home = posix(tmp_path / "home")
    r, got = call(lambda: wrapperlib.cache_path(wrapperlib.instance("k", "tl"), "sub/x y.txt"), cwd=w,
                  env={"HOME": home})
    assert r.rc == 0, r
    assert got == home + "/.cache/wiki-sources/wl/k/sub/x y.txt"
    assert (tmp_path / "home/.cache/wiki-sources/wl/k/sub").is_dir()
    assert not (tmp_path / "home/.cache/wiki-sources/wl/k/sub/x y.txt").exists()


@pytest.mark.checks("wrapperlib/cache-path-refused")
def test_cache_path_refused(wl, tmp_path):
    """A file where a folder must go: cannot create <folder>."""
    _, w = wl
    write(tmp_path / "home/.cache/wiki-sources/wl", "a file\n")
    home = posix(tmp_path / "home")
    msg = refused(lambda: wrapperlib.cache_path(wrapperlib.instance("k", "tl"), "a/b.txt"), cwd=w,
                  env={"HOME": home})
    assert msg == "cannot create %s/.cache/wiki-sources/wl/k/a" % home


@pytest.mark.parametrize("rel,msg", [
    pytest.param("", "the path below the cache folder is empty.", id="wrapperlib/cache-path-empty"),
    pytest.param("/x", None, id="wrapperlib/cache-path-absolute"),
    pytest.param("\\x", None, id="wrapperlib/cache-path-backslash-lead"),
    pytest.param("~/x", None, id="wrapperlib/cache-path-home"),
    pytest.param("../x", "'.' and '..' are not allowed in paths.", id="wrapperlib/cache-path-dotdot"),
    pytest.param("a/../../x", "'.' and '..' are not allowed in paths.", id="wrapperlib/cache-path-inner-dotdot"),
    pytest.param("./a", "'.' and '..' are not allowed in paths.", id="wrapperlib/cache-path-dot"),
    pytest.param(".", "'.' and '..' are not allowed in paths.", id="wrapperlib/cache-path-only-dot"),
    pytest.param("a/C:/x", "'a/C:/x' names a drive or a stream (a letter and ':'); give a path below the cache "
                 "folder.", id="wrapperlib/cache-path-windows-drive",
                 marks=pytest.mark.skipif(not IS_WIN, reason="Windows only")),
])
def test_cache_path_unsafe(rel, msg, wl, tmp_path):
    """An unsafe rel is refused before anything is made."""
    _, w = wl
    msg = msg or "'%s' is not a relative path; give a path below the cache folder." % rel
    got = refused(lambda: wrapperlib.cache_path(wrapperlib.instance("k", "tl"), rel), cwd=w,
                  env={"HOME": posix(tmp_path / "home")})
    assert got == msg
    assert not (tmp_path / "home").exists()


NO_HOME = {"HOME": None, "USERPROFILE": None}


@pytest.mark.checks("wrapperlib/cache-path-no-home")
def test_cache_path_no_home(wl, tmp_path):
    """Neither HOME nor USERPROFILE: refused as ocr.py and decode_download.py
    refuse, nothing made; USERPROFILE alone is the home folder."""
    _, w = wl
    assert refused(lambda: wrapperlib.cache_path(wrapperlib.instance("k", "tl"), "a.txt"), cwd=w,
                   env=NO_HOME) == "HOME is not set."
    prof = posix(tmp_path / "prof")
    r, got = call(lambda: wrapperlib.cache_path(wrapperlib.instance("k", "tl"), "a.txt"), cwd=w,
                  env={"HOME": None, "USERPROFILE": prof})
    assert r.rc == 0, r
    assert got == prof + "/.cache/wiki-sources/wl/k/a.txt"


@pytest.mark.checks("wrapperlib/home-root-no-home")
def test_home_root_no_home(wl):
    """A `~/` root or absolute path with neither HOME nor USERPROFILE set:
    refused, never expanded to `/x`; other roots and paths unaffected."""
    t, w = wl
    assert refused(lambda: wrapperlib.Root(1, "~/x"), env=NO_HOME) == "HOME is not set."
    assert refused(lambda: wrapperlib.Root(1, "~\\x"), env=NO_HOME) == "HOME is not set."
    assert refused(lambda: wrapperlib.absolute(wrapperlib.instance("two", "tl"), "~/x"), cwd=w,
                   env=NO_HOME) == "HOME is not set."
    r, got = call(lambda: wrapperlib.absolute(wrapperlib.instance("two", "tl"), posix(t) + "/one/a.txt"), cwd=w,
                  env=NO_HOME)
    assert r.rc == 0 and got[2] == posix(t) + "/one/a.txt", r


@pytest.mark.checks("wrapperlib/sort-key")
def test_sort_key():
    """C-locale order: bytes, upper case before lower, non-ASCII last."""
    assert sorted(["b", "\u00e6", "a", "B", "_"], key=wrapperlib.sort_key) == ["B", "_", "a", "b", "\u00e6"]


# --- tool, run --------------------------------------------------------------------

def _program(folder, name):
    """A file which() takes for a program: its path."""
    path = folder / (name + ".cmd" if IS_WIN else name)
    write(path, "")
    path.chmod(0o755)
    return path


@pytest.mark.checks("wrapperlib/tool")
def test_tool(tmp_path):
    """A program on PATH, as its absolute path, the current folder or not; a
    missing one is None."""
    prog = _program(tmp_path / "bin", "wl-prog")
    env = {"PATH": str(tmp_path / "bin")}
    for cwd in (tmp_path, tmp_path / "bin"):
        r, got = call(lambda: wrapperlib.tool("wl-prog"), cwd=cwd, env=env)
        assert r.rc == 0 and os.path.isabs(got) and os.path.samefile(got, prog), (r, got)
    assert call(lambda: wrapperlib.tool("wl-none"), cwd=tmp_path, env=env)[1] is None


@pytest.mark.checks("wrapperlib/tool-current-folder")
def test_tool_only_in_the_current_folder(tmp_path, monkeypatch):
    """Found only in the current folder, which Windows searches before PATH:
    None. which() is made to find it there on every platform."""
    prog = _program(tmp_path / "here", "wl-prog")
    monkeypatch.setattr(wrapperlib.shutil, "which", lambda name: os.path.join(os.curdir, prog.name))
    (tmp_path / "bin").mkdir()
    assert call(lambda: wrapperlib.tool("wl-prog"), cwd=tmp_path / "here", env={"PATH": str(tmp_path / "bin")})[1] is None


ECHO = "import os, sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); sys.stderr.write(os.environ['WL_X']); sys.exit(3)"


@pytest.mark.parametrize("timeout", [
    pytest.param(None, id="wrapperlib/run"),
    pytest.param(60, id="wrapperlib/run-in-time"),
])
def test_run(timeout):
    """data on stdin byte for byte, more than a pipe holds; the exit code and
    both outputs; the environment is the one given."""
    data = b"a\r\n\xff" * 50000
    got = wrapperlib.run([sys.executable, "-c", ECHO], {**os.environ, "WL_X": "given"}, data, timeout)
    assert got == (3, data, b"given")


@pytest.mark.parametrize("timeout", [
    pytest.param(None, id="wrapperlib/run-not-runnable"),
    pytest.param(60, id="wrapperlib/run-not-runnable-timeout"),
])
def test_run_not_runnable(timeout, tmp_path):
    prog = str(tmp_path / "wl-none")
    assert refused(lambda: wrapperlib.run([prog], dict(os.environ), timeout=timeout)).startswith(
        prog + " can't be run: ")


@pytest.mark.checks("wrapperlib/run-timeout")
def test_run_timeout():
    """The limit holds though the program reads no stdin and its own child, as
    a batch file's, keeps the output open: refused, naming program and limit."""
    child = "import time; time.sleep(20)"
    parent = "import subprocess, sys; subprocess.run([sys.executable, '-c', %r])" % child
    start = time.monotonic()
    msg = refused(lambda: wrapperlib.run([sys.executable, "-c", parent], dict(os.environ), b"x" * 200000, 1.5))
    assert msg == "%s did not finish within 1.5 s." % sys.executable
    assert time.monotonic() - start < 15


# --- LOGIN, gh_env, gh_token, pick_account ------------------------------------------

@pytest.mark.parametrize("name,ok", [
    pytest.param("dev-1", True, id="wrapperlib/login"),
    pytest.param("dev_acme", True, id="wrapperlib/login-managed"),
    pytest.param("a" * 39, True, id="wrapperlib/login-longest"),
    pytest.param("a" * 40, False, id="wrapperlib/login-too-long"),
    pytest.param("-u", False, id="wrapperlib/login-option"),
    pytest.param("helper[bot]", False, id="wrapperlib/login-bot"),
    pytest.param("d\u00e9v", False, id="wrapperlib/login-non-ascii"),
    pytest.param("", False, id="wrapperlib/login-empty"),
])
def test_login(name, ok):
    assert bool(wrapperlib.LOGIN.fullmatch(name)) is ok


@pytest.mark.checks("wrapperlib/gh-env")
def test_gh_env():
    """The caller's host, repository and tokens dropped, the rest kept, extra
    set over it; os.environ unchanged."""
    dropped = {"GH_HOST": "gh.example.com", "GH_REPO": "acme/other", "GITHUB_TOKEN": "fake-1", "GH_TOKEN": "fake-2"}

    def body():
        return wrapperlib.gh_env(), wrapperlib.gh_env(GH_TOKEN="fake-3", WL_KEPT="new"), os.environ["GH_TOKEN"]
    _, (plain, extra, still) = call(body, env={**dropped, "WL_KEPT": "yes"})
    assert plain["WL_KEPT"] == "yes" and not dropped.keys() & plain.keys()
    assert (extra["GH_TOKEN"], extra["WL_KEPT"], still) == ("fake-3", "new", "fake-2")
    assert not {"GH_HOST", "GH_REPO", "GITHUB_TOKEN"} & extra.keys()


@pytest.fixture
def fake_run(monkeypatch):
    """wrapperlib.run answering `gh auth token ... -u <user>`: dev2 and dev3 have a
    made-up token, dev1 none, dev0 an empty one. The calls it got."""
    calls = []

    def answer(argv, env):
        calls.append((argv, env))
        return {"dev0": (0, b"\n", b""), "dev2": (0, b"fake-two\r\n", b""), "dev3": (0, b"fake-three\n", b"")}.get(
            argv[-1], (1, b"", b"no oauth token found"))
    monkeypatch.setattr(wrapperlib, "run", answer)
    return calls


@pytest.mark.checks("wrapperlib/gh-token")
def test_gh_token(fake_run):
    """The token without its line end, "" when gh has none; nothing printed."""
    r, got = call(lambda: [wrapperlib.gh_token("/bin/gh", u) for u in ("dev2", "dev1")], env={"GH_TOKEN": "fake-9"})
    assert (got, r.out, r.err) == (["fake-two", ""], b"", b"")
    argv, env = fake_run[0]
    assert argv == ["/bin/gh", "auth", "token", "--hostname", "github.com", "-u", "dev2"]
    assert env["GH_PROMPT_DISABLED"] == "1" and "GH_TOKEN" not in env


@pytest.mark.parametrize("users,want,asked", [
    pytest.param(["dev0", "dev1", "dev2", "dev3"], ("dev2", "fake-two"), ["dev0", "dev1", "dev2"],
                 id="wrapperlib/pick-account-first"),
    pytest.param(["dev0", "dev1"], None, ["dev0", "dev1"], id="wrapperlib/pick-account-none"),
    pytest.param([], None, [], id="wrapperlib/pick-account-no-users"),
])
def test_pick_account(users, want, asked, fake_run):
    """The first with a token, the ones after it never asked."""
    r, got = call(lambda: wrapperlib.pick_account("/bin/gh", users))
    assert (got, r.out, r.err) == (want, b"", b"")
    assert [argv[-1] for argv, _ in fake_run] == asked


# --- a wiki-local wrapper through wiki.py run ---------------------------------------

@pytest.mark.checks("wrapperlib/local-wrapper-run")
def test_local_wrapper_run(wl, capfd):
    """wiki.py run tl tool.py: the subprocess (-I -S) imports wrapperlib
    through WIKI_PLUGIN_SCRIPTS; its output, and a refusal `tl: ...`, exit 1."""
    t, w = wl
    capfd.readouterr()
    r = call_main(wiki.main, ["run", "tl", "tool.py", "two", "s?b/c*"], cwd=w)
    o, e = capfd.readouterr()
    assert (r.rc, o, e) == (0, "1 sub/c [1].txt: c\n", ""), (r, o, e)
    r = call_main(wiki.main, ["run", "tl", "tool.py", "two", "../x"], cwd=w,
                  env={"WIKI_PLUGIN_SCRIPTS": "/elsewhere"})
    o, e = capfd.readouterr()
    assert (r.rc, o, e) == (1, "", "tl: '.' and '..' are not allowed in paths.\n"), (r, o, e)


@pytest.mark.checks("wrapperlib/idiom-no-variable")
def test_idiom_no_variable(wl):
    """The idiom started without WIKI_PLUGIN_SCRIPTS (not through `wiki.py
    run`): its message, nothing imported."""
    _, w = wl
    r = call_main(lambda: runpy.run_path(str(w / ".claude/sources/types/tl/tool.py"), run_name="__main__"), None,
                  cwd=w, env={"WIKI_PLUGIN_SCRIPTS": None})
    assert r.rc == "tl: run it as {wiki} run tl tool.py ...", r
    assert norm(r.out) == ""
