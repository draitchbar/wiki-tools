"""The reader plugin check (docs/plans/teams-reader-plugin.md, Build, 3a):
`sources.sh reader-check <key> [--reader <name>]`, and the same check in
`show` and `due`. The reader plugin the instance names (its reader_plugin,
or --reader, bind-reader's) is found by name beside this wiki plugin, from
the wiki plugin's own folder (contract.PLUGIN), never from a path the model
gives or from wiki data; it is the one the instance's type takes, written
for the interface its contract expects, and in a cloud session with
CLAUDE_CODE_PLUGIN_DIRS set, one of that variable's folders. reader-check:
`reader ok` and the root on the next line, exit 0, or the refusal and exit
1. show: its usual output with `reader plugin: <name> ok (<root>)`, or that
output and then `sources: reader plugin: <message>` on stderr, exit 1. due:
such an instance under Skipped.

The reader plugins here are fakes (fake_reader): a folder beside a wiki
plugin placed in each layout by setting contract.PLUGIN in-process, or
beside a copy of the wiki plugin for the launcher cases; never the repo's
own plugins/ folder."""

import json
import os
import re
import sys

import contract
import pytest

from conftest import IS_WIN, PLUGIN, TESTS, call_main, copytree, git, norm, posix, write

REPO = TESTS.parent
INST = ".claude/sources/instances"
USAGE = "sources: usage: sources.sh reader-check <key> [--reader <name>]\n"
SKEW = ("sources: the reader plugin `teams-reader` was written for another version of the wiki plugin "
        "(interface %s, this wiki plugin expects 1): update both plugins\n")
READER_MD = "---\nserves: ms-teams\ninterface: 1\n---\n\n# A reader\n"
NO_MANIFEST = ("sources: no reader plugin at %s: it needs READER.md (with frontmatter) and a "
               ".claude-plugin/plugin.json that names the plugin\n")
LOOKS = "sources: %s/READER.md: '%s' looks like %s; write it as '%s: <value>' at the start of the line\n"
TWICE = "sources: %s/READER.md: %s is given more than once\n"
MISSING = "sources: the reader plugin %s isn't installed beside this wiki plugin\n"
UNKNOWN = ("sources: this wiki plugin's folder %s is neither in a clone (<top>/plugins/wiki) nor in a "
           "plugin cache (<cache>/<marketplace>/wiki/<version>): can't find the reader plugin %s beside it\n")
SEVERAL = "sources: several versions of %s installed; can't tell which\n"
NO_NAME = ("sources: this instance names no reader plugin: add 'reader_plugin' or pass "
           "--reader <name>\n")
BAD_FLAG = "sources: --reader '%s' must be a kebab-case plugin name\n"


@pytest.fixture
def sw(tmp_path):
    w = copytree(TESTS / "guard-wiki", tmp_path / "sw")
    git(w, "init", "-q")
    write(w / "CLAUDE.md", "# W\n")
    return w


def _plugin(root, reader_md=READER_MD, manifest='{"name": "teams-reader"}\n'):
    if reader_md is not None:
        write(root / "READER.md", reader_md)
    if manifest is not None:
        write(root / ".claude-plugin" / "plugin.json", manifest)
    return root


def _wiki_at(monkeypatch, plug):
    """This wiki plugin's folder is plug (made), as contract.PLUGIN gives it."""
    plug.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(contract, "PLUGIN", posix(plug))
    return plug


def _clone(monkeypatch, t, name="teams-reader"):
    """The wiki plugin in a clone (<top>/plugins/wiki): the folder where
    reader plugin `name` belongs (not made)."""
    top = t / "clone"
    _wiki_at(monkeypatch, top / "plugins" / "wiki")
    return top / "plugins" / name


def fake_reader(monkeypatch, t, name="teams-reader", reader_md=READER_MD, manifest=None):
    """A fake reader plugin `name` beside a wiki plugin placed in a clone
    under t (contract.PLUGIN set to <t>/clone/plugins/wiki): its root. For
    the tests that run show or due on an instance naming a reader plugin."""
    if manifest is None:
        manifest = json.dumps({"name": name}) + "\n"
    return _plugin(_clone(monkeypatch, t, name), reader_md, manifest)


def _cache(monkeypatch, t, base=None, ver="1.0.0"):
    """The wiki plugin in a plugin cache (<cache>/<marketplace>/wiki/<version>):
    the marketplace folder."""
    market = (base or t / ".claude" / "plugins" / "cache") / "wiki-tools"
    _wiki_at(monkeypatch, market / "wiki" / ver)
    return market


def _add_line(f, line):
    text = f.read_text(encoding="utf-8")
    write(f, text.replace("\nstate:", "\n%s\nstate:" % line, 1))


def _check(cli, sw, *args, env=None):
    return cli("sources", "reader-check", *args, cwd=sw, env=env)


def _run(cli, sw, key="teams"):
    """reader-check <key> --reader teams-reader (guard-wiki's teams.md has no reader_plugin)."""
    return _check(cli, sw, key, "--reader", "teams-reader")


def _refused(r, msg):
    assert (r.rc, r.out, r.err.decode("utf-8", "surrogateescape")) == (1, b"", msg), r


def _ok(r, root):
    """`reader ok` first, then the root it used."""
    want = "reader ok\nreader plugin root: %s\n" % posix(root)
    assert (r.rc, r.out.decode("utf-8", "surrogateescape"), r.err) == (0, want, b""), r


# --- the root, found by name ---------------------------------------------------

@pytest.mark.checks("reader-check/layout-clone")
def test_layout_clone(cli, sw, tmp_path, monkeypatch):
    """<top>/plugins/wiki: the reader plugin is <top>/plugins/<name>."""
    root = _plugin(_clone(monkeypatch, tmp_path))
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-cache-same-version")
def test_layout_cache_same_version(cli, sw, tmp_path, monkeypatch):
    """<marketplace>/wiki/<v>: <marketplace>/<name>/<v>, though another
    version (a skewed one) is there too."""
    m = _cache(monkeypatch, tmp_path)
    root = _plugin(m / "teams-reader" / "1.0.0")
    _plugin(m / "teams-reader" / "old", "---\nserves: ms-teams\ninterface: 2\n---\n")
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-cache-same-version-skew")
def test_layout_cache_same_version_skew(cli, sw, tmp_path, monkeypatch):
    """The same version is read even when another version would pass: an
    old folder at the wiki plugin's version is what is checked. A pin of an
    accepted limit (docs/plans/teams-reader-plugin.md, Build, 3b): users
    update both plugins together."""
    m = _cache(monkeypatch, tmp_path)
    _plugin(m / "teams-reader" / "1.0.0", "---\nserves: ms-teams\ninterface: 2\n---\n")
    _plugin(m / "teams-reader" / "new")
    _refused(_run(cli, sw), SKEW % "2")


@pytest.mark.checks("reader-check/layout-cache-single-version")
def test_layout_cache_single_version(cli, sw, tmp_path, monkeypatch):
    """No folder of the wiki plugin's version: the only version folder there
    is (a file beside it isn't a version)."""
    m = _cache(monkeypatch, tmp_path)
    root = _plugin(m / "teams-reader" / "0.9.0")
    write(m / "teams-reader" / "notes.txt", "x\n")
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-cache-several")
def test_layout_cache_several(cli, sw, tmp_path, monkeypatch):
    m = _cache(monkeypatch, tmp_path)
    _plugin(m / "teams-reader" / "0.8.0")
    _plugin(m / "teams-reader" / "0.9.0")
    _refused(_run(cli, sw), SEVERAL % "teams-reader")


@pytest.mark.parametrize("setup", [
    pytest.param(lambda mp, t: _clone(mp, t), id="reader-check/layout-clone-missing"),
    pytest.param(lambda mp, t: _cache(mp, t) / "teams-reader", id="reader-check/layout-cache-missing"),
    pytest.param(lambda mp, t: (_cache(mp, t) / "teams-reader").mkdir(parents=True),
                 id="reader-check/layout-cache-missing-no-version"),
])
def test_layout_missing(setup, cli, sw, tmp_path, monkeypatch):
    """No folder for the reader plugin beside this wiki plugin (another
    plugin there doesn't count)."""
    setup(monkeypatch, tmp_path)
    _plugin(tmp_path / "clone" / "plugins" / "other-reader")
    _refused(_run(cli, sw), MISSING % "teams-reader")


@pytest.mark.checks("reader-check/layout-moved-cache")
def test_layout_moved_cache(cli, sw, tmp_path, monkeypatch):
    """A cache moved outside .claude (CLAUDE_CONFIG_DIR): the same rule."""
    m = _cache(monkeypatch, tmp_path, tmp_path / "cfg" / "plugins" / "cache", ver="v")
    root = _plugin(m / "teams-reader" / "v")
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-unknown")
def test_layout_unknown(cli, sw, tmp_path, monkeypatch):
    """A wiki plugin in neither layout (--plugin-dir on any folder): refused,
    though a reader plugin sits beside it."""
    plug = _wiki_at(monkeypatch, tmp_path / "elsewhere" / "wiki-plugin")
    _plugin(tmp_path / "elsewhere" / "teams-reader")
    _refused(_run(cli, sw), UNKNOWN % (posix(plug), "teams-reader"))


@pytest.mark.checks("reader-check/layout-cache-dot-folders")
def test_layout_cache_dot_folders(cli, sw, tmp_path, monkeypatch):
    """A folder whose name starts with a dot (.tmp, an unfinished install)
    is no version: 0.9.0 is the only one."""
    m = _cache(monkeypatch, tmp_path)
    root = _plugin(m / "teams-reader" / "0.9.0")
    _plugin(m / "teams-reader" / ".tmp")
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-cache-dot-folder-only")
def test_layout_cache_dot_folder_only(cli, sw, tmp_path, monkeypatch):
    m = _cache(monkeypatch, tmp_path)
    _plugin(m / "teams-reader" / ".staging")
    _refused(_run(cli, sw), MISSING % "teams-reader")


@pytest.mark.checks("reader-check/layout-not-cache")
def test_layout_not_cache(cli, sw, tmp_path, monkeypatch):
    """<x>/wiki/<y> outside a cache (a source checkout's src/wiki/myplug) is
    no layout, though a sibling would match."""
    plug = _wiki_at(monkeypatch, tmp_path / "src" / "wiki" / "myplug")
    _plugin(tmp_path / "teams-reader" / "myplug")
    _refused(_run(cli, sw), UNKNOWN % (posix(plug), "teams-reader"))


@pytest.mark.checks("reader-check/layout-cache-dir-cache")
def test_layout_cache_dir_cache(cli, sw, tmp_path, monkeypatch):
    """CLAUDE_CODE_PLUGIN_CACHE_DIR naming the folder above the marketplace
    itself (as the guard accepts it), whatever that folder's name."""
    pc = tmp_path / "pc"
    _cache(monkeypatch, tmp_path, pc)
    root = _plugin(pc / "wiki-tools" / "teams-reader" / "1.0.0")
    _ok(_check(cli, sw, "teams", "--reader", "teams-reader", env={"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(pc)}), root)
    _refused(_run(cli, sw), UNKNOWN % (posix(pc / "wiki-tools" / "wiki" / "1.0.0"), "teams-reader"))


def _short(p):
    """p's 8.3 short name on Windows, or None where the volume makes none."""
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    if not n or os.path.basename(buf.value).lower() == p.name.lower():
        return None
    return os.path.join(os.path.dirname(str(p)), os.path.basename(buf.value))


@pytest.mark.checks("reader-check/layout-cache-short-name")
def test_layout_cache_short_name(cli, sw, tmp_path, monkeypatch):
    """The wiki plugin's version folder in its 8.3 spelling (ABC123~1):
    the sibling of its long name, not the short one (which, among the
    reader's own folders, may be another version's: 8.3 names follow
    creation order). The root line gives the long name."""
    if not IS_WIN:
        pytest.skip("8.3 names are Windows only")
    m = _cache(monkeypatch, tmp_path, ver="1.0.0-abcdef123456")
    short = _short(m / "wiki" / "1.0.0-abcdef123456")
    if short is None:
        pytest.skip("this volume makes no 8.3 names")
    monkeypatch.setattr(contract, "PLUGIN", posix(short))
    root = _plugin(m / "teams-reader" / "1.0.0-abcdef123456")
    _plugin(m / "teams-reader" / "0.9.0", "---\nserves: ms-teams\ninterface: 2\n---\n")
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/layout-case")
def test_layout_case(cli, sw, tmp_path, monkeypatch):
    """...\\Plugins\\Wiki (--plugin-dir as typed): the folder names compare
    as the file system does, case-insensitively on Windows only."""
    root = _plugin(tmp_path / "clone" / "Plugins" / "teams-reader")
    plug = _wiki_at(monkeypatch, tmp_path / "clone" / "Plugins" / "Wiki")
    r = _run(cli, sw)
    if IS_WIN:
        _ok(r, root)
    else:
        _refused(r, UNKNOWN % (posix(plug), "teams-reader"))


@pytest.mark.checks("reader-check/layout-symlink")
def test_layout_symlink(cli, sw, tmp_path, monkeypatch):
    """A wiki plugin reached through a symlink of another name: the link is
    not resolved (realpath would turn a mapped drive into a UNC path), so
    the layout is unknown."""
    _plugin(_clone(monkeypatch, tmp_path))
    link = tmp_path / "linked-wiki"
    try:
        os.symlink(str(tmp_path / "clone" / "plugins" / "wiki"), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks can't be made here")
    monkeypatch.setattr(contract, "PLUGIN", posix(link))
    _refused(_run(cli, sw), UNKNOWN % (posix(link), "teams-reader"))


# --- the name -----------------------------------------------------------------

@pytest.mark.checks("reader-check/reader-flag-ok")
def test_reader_flag_ok(cli, sw, tmp_path, monkeypatch):
    """--reader on an instance without reader_plugin (bind-reader's proposed plugin)."""
    root = _plugin(_clone(monkeypatch, tmp_path))
    _ok(_check(cli, sw, "teams", "--reader", "teams-reader"), root)


@pytest.mark.checks("reader-check/reader-flag-same")
def test_reader_flag_same(cli, sw, tmp_path, monkeypatch):
    """--reader naming the instance's own reader_plugin is fine."""
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    root = _plugin(_clone(monkeypatch, tmp_path))
    _ok(_check(cli, sw, "teams", "--reader", "teams-reader"), root)


@pytest.mark.checks("reader-check/reader-flag-other")
def test_reader_flag_other(cli, sw, tmp_path, monkeypatch):
    """--reader naming another plugin than reader_plugin (bind-reader
    rebinding a wrong one): a line says so and --reader's plugin is
    checked, though the instance's own is missing."""
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    root = fake_reader(monkeypatch, tmp_path, "other-reader")
    r = _check(cli, sw, "teams", "--reader", "other-reader")
    want = ("this instance names teams-reader; the binding will name other-reader\n"
            "reader ok\nreader plugin root: %s\n" % posix(root))
    assert (r.rc, r.out.decode("utf-8"), r.err) == (0, want, b""), r


@pytest.mark.checks("reader-check/reader-flag-other-refused")
def test_reader_flag_other_refused(cli, sw, tmp_path, monkeypatch):
    """--reader's plugin is checked as --reader's, with its message, though
    the instance's own would pass."""
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    _plugin(_clone(monkeypatch, tmp_path))
    _plugin(_clone(monkeypatch, tmp_path, "other-reader"))
    r = _check(cli, sw, "teams", "--reader", "other-reader")
    assert (r.rc, r.out.decode("utf-8"), r.err.decode("utf-8")) == (
        1, "this instance names teams-reader; the binding will name other-reader\n",
        "sources: the reader plugin's manifest names `teams-reader`, but --reader names `other-reader`\n"), r


@pytest.mark.checks("reader-check/reader-flag-manifest-mismatch")
def test_reader_flag_manifest_mismatch(cli, sw, tmp_path, monkeypatch):
    """--reader foo finds plugins/foo, whose manifest names bar: refused, as
    reader_plugin would be."""
    _plugin(_clone(monkeypatch, tmp_path, "foo"), manifest='{"name": "bar"}\n')
    _refused(_check(cli, sw, "teams", "--reader", "foo"),
             "sources: the reader plugin's manifest names `bar`, but --reader names `foo`\n")


@pytest.mark.parametrize("name", [
    pytest.param("../evil", id="reader-check/reader-flag-bad-name-dotdot"),
    pytest.param("Teams_Reader", id="reader-check/reader-flag-bad-name-case"),
    pytest.param("a/b", id="reader-check/reader-flag-bad-name-slash"),
    pytest.param("", id="reader-check/reader-flag-bad-name-empty"),
])
def test_reader_flag_bad_name(name, cli, sw, tmp_path, monkeypatch):
    """A --reader that isn't a kebab-case name is refused before any path is
    built from it (a plugin is where the name would reach)."""
    _clone(monkeypatch, tmp_path)
    _plugin(tmp_path / "clone" / "evil")  # where plugins/../evil reaches
    _plugin(tmp_path / "clone" / "plugins" / "a" / "b")
    _refused(_check(cli, sw, "teams", "--reader", name), BAD_FLAG % name)


@pytest.mark.checks("reader-check/no-name")
def test_no_name(cli, sw, tmp_path, monkeypatch):
    """Neither reader_plugin nor --reader: refused, though a plugin is there."""
    _plugin(_clone(monkeypatch, tmp_path))
    _refused(_check(cli, sw, "teams"), NO_NAME)


@pytest.mark.checks("reader-check/instance-bad-name")
def test_instance_bad_name(cli, sw, tmp_path, monkeypatch):
    """An instance whose reader_plugin isn't kebab case doesn't validate:
    no path is built from it."""
    _add_line(sw / INST / "teams.md", "reader_plugin: ../evil")
    _clone(monkeypatch, tmp_path)
    r = _check(cli, sw, "teams")
    e = r.err.decode("utf-8")
    assert r.rc == 1 and r.out == b"" and e.startswith("sources: source 'teams' doesn't validate:\n"), r
    assert "reader_plugin '../evil' must be a kebab-case plugin name" in e, r


# --- the manifest at the root -------------------------------------------------

@pytest.mark.checks("reader-check/ok-synthetic")
def test_ok(cli, sw, tmp_path, monkeypatch):
    root = _plugin(_clone(monkeypatch, tmp_path))
    _ok(_run(cli, sw), root)


@pytest.mark.checks("reader-check/older-same-interface")
def test_older_same_interface(cli, sw, tmp_path, monkeypatch):
    """A reader from another commit with the same interface still works,
    whatever else its manifest and body say."""
    md = "---\nserves: ms-teams\ninterface: 1\nreleased: 2026-01-01\nnotes: older\n---\n\nAn older body.\n"
    root = _plugin(_clone(monkeypatch, tmp_path), md, json.dumps({"name": "teams-reader", "description": "old",
                                                                   "dependencies": [{"name": "wiki"}]}))
    _ok(_run(cli, sw), root)


@pytest.mark.parametrize("value,shown", [
    pytest.param("2", "2", id="reader-check/interface-mismatch"),
    pytest.param(None, "none", id="reader-check/interface-missing"),
    pytest.param("", "none", id="reader-check/interface-empty"),
    pytest.param("1.0", "1.0", id="reader-check/interface-not-integer"),
    pytest.param("01", "01", id="reader-check/interface-leading-zero"),
])
def test_interface(value, shown, cli, sw, tmp_path, monkeypatch):
    md = "---\nserves: ms-teams\n%s---\n" % ("" if value is None else "interface: %s\n" % value)
    _plugin(_clone(monkeypatch, tmp_path), md)
    _refused(_run(cli, sw), SKEW % shown)


@pytest.mark.checks("reader-check/serves-mismatch")
def test_serves(cli, sw, tmp_path, monkeypatch):
    _plugin(_clone(monkeypatch, tmp_path), "---\nserves: gmail\ninterface: 1\n---\n")
    _refused(_run(cli, sw), "sources: the reader plugin `teams-reader` serves 'gmail', not ms-teams\n")


@pytest.mark.parametrize("reader_md,manifest", [
    pytest.param(None, '{"name": "teams-reader"}', id="reader-check/no-manifest-reader-md"),
    pytest.param(READER_MD, None, id="reader-check/no-manifest-plugin-json"),
    pytest.param(READER_MD, "{not json", id="reader-check/no-manifest-bad-json"),
    pytest.param(READER_MD, "[]", id="reader-check/no-manifest-json-list"),
    pytest.param("no frontmatter\n", '{"name": "teams-reader"}', id="reader-check/no-manifest-no-frontmatter"),
    pytest.param(None, None, id="reader-check/no-manifest-empty-folder"),
])
def test_no_manifest(reader_md, manifest, cli, sw, tmp_path, monkeypatch):
    root = _plugin(_clone(monkeypatch, tmp_path), reader_md, manifest)
    root.mkdir(exist_ok=True)
    _refused(_run(cli, sw), NO_MANIFEST % posix(root))


@pytest.mark.parametrize("name", [
    pytest.param("Teams_Reader", id="reader-check/name-not-kebab"),
    pytest.param("", id="reader-check/name-empty"),
    pytest.param(7, id="reader-check/name-not-string"),
])
def test_name_not_kebab(name, cli, sw, tmp_path, monkeypatch):
    root = _plugin(_clone(monkeypatch, tmp_path), manifest=json.dumps({"name": name}))
    _refused(_run(cli, sw),
             "sources: the plugin name in %s/.claude-plugin/plugin.json must be kebab case\n" % posix(root))


@pytest.mark.checks("reader-check/name-mismatch")
def test_name_mismatch(cli, sw, tmp_path, monkeypatch):
    """The instance's reader_plugin names another plugin than the manifest
    in the folder of that name."""
    _add_line(sw / INST / "teams.md", "reader_plugin: other-reader")
    root = _plugin(_clone(monkeypatch, tmp_path, "other-reader"))
    _refused(_check(cli, sw, "teams"),
             "sources: the reader plugin at %s is `teams-reader`, but this instance names `other-reader` "
             "(reader_plugin)\n" % posix(root))


@pytest.mark.checks("reader-check/name-match")
def test_name_match(cli, sw, tmp_path, monkeypatch):
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    root = _plugin(_clone(monkeypatch, tmp_path))
    _ok(_check(cli, sw, "teams"), root)


@pytest.mark.checks("reader-check/type-without-interface")
def test_type_without_interface(cli, sw, tmp_path, monkeypatch):
    _plugin(_clone(monkeypatch, tmp_path))
    _refused(_run(cli, sw, "gmail"), "sources: gmail takes no reader plugin (its contract has no reader_interface)\n")


@pytest.mark.parametrize("key,write_bad,start,end", [
    pytest.param("nosuch", False, "sources: no source 'nosuch' in this wiki (no ",
                 ". Known: raw books code gmail proton scans teams tracker. Add one with /wiki:add-source.\n",
                 id="reader-check/unknown-key"),
    pytest.param("Bad_Key", False, "sources: invalid key 'Bad_Key'\n", "", id="reader-check/invalid-key"),
    pytest.param("bad", True, "sources: source 'bad' doesn't validate:\n",
                 "/.claude/sources/instances/bad.md: key 'worse' doesn't match the file name\n",
                 id="reader-check/invalid-instance"),
])
def test_invalid_instance(key, write_bad, start, end, cli, sw, tmp_path, monkeypatch):
    """The instance is checked as `show` checks it, with show's messages."""
    if write_bad:
        write(sw / INST / "bad.md", "---\nkey: worse\ntype: ms-teams\n---\n")
    _plugin(_clone(monkeypatch, tmp_path))
    r = _run(cli, sw, key)
    e = r.err.decode("utf-8")
    assert r.rc == 1 and r.out == b"" and e.startswith(start) and e.endswith(end), r


@pytest.mark.checks("reader-check/platform")
def test_platform(cli, sw, tmp_path, monkeypatch):
    """A type not available on this platform is refused as `show` refuses it."""
    here = "windows" if IS_WIN else ("linux" if sys.platform.startswith("linux") else "macos")
    other = "linux" if here == "windows" else "windows"
    text = (REPO / "plugins/wiki/sources/ms-teams/SOURCE.md").read_text(encoding="utf-8")
    text = re.sub(r"(?m)^  - (linux|windows|macos)\n", "", text.replace("type: ms-teams\n", "type: teamsy\n", 1))
    write(sw / ".claude/sources/types/teamsy/SOURCE.md",
          text.replace("platforms:\n", "platforms:\n  - %s\n" % other, 1))
    inst = (sw / INST / "teams.md").read_text(encoding="utf-8")
    write(sw / INST / "ty.md", inst.replace("key: teams\ntype: ms-teams\n", "key: ty\ntype: teamsy\n", 1))
    _plugin(_clone(monkeypatch, tmp_path), READER_MD.replace("ms-teams", "teamsy"))
    _refused(_run(cli, sw, "ty"),
             "sources: source 'ty' (type teamsy) isn't available on %s; it supports: %s.\n" % (here, other))


@pytest.mark.parametrize("args", [
    pytest.param([], id="reader-check/usage-none"),
    pytest.param(["teams", "x"], id="reader-check/usage-two"),
    pytest.param(["teams", "a", "b"], id="reader-check/usage-three"),
    pytest.param(["teams", "--reader"], id="reader-check/usage-reader-no-name"),
    pytest.param(["teams", "--reader", "a", "--reader", "b"], id="reader-check/usage-reader-twice"),
    pytest.param(["--reader", "teams-reader", "teams"], id="reader-check/usage-reader-first"),
])
def test_usage(args, cli, sw, tmp_path, monkeypatch):
    _plugin(_clone(monkeypatch, tmp_path))
    _refused(_check(cli, sw, *args), USAGE)


# The launcher: the wiki plugin's folder comes from sources.py's own place.
# A success needs a reader beside it, so it runs a copy of the wiki plugin
# in a clone with a fake reader (never the repo's plugins/ folder); the
# refusal runs the repo's own copy, naming a reader that isn't there.

def _copied(tmp_path):
    """A copy of the wiki plugin at <t>/clone/plugins/wiki and a fake
    teams-reader beside it: (the copy, the reader's root)."""
    plug = copytree(PLUGIN, tmp_path / "clone" / "plugins" / "wiki")
    return plug, _plugin(tmp_path / "clone" / "plugins" / "teams-reader")


@pytest.mark.checks("reader-check/launcher-ok")
def test_launcher_ok(run, sw, tmp_path):
    """Success through a copy's launcher: exit 0, the root found from the
    script's own place."""
    plug, root = _copied(tmp_path)
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    r = run(["bash", posix(plug / "scripts" / "sources.sh"), "reader-check", "teams"], cwd=sw)
    assert (r.rc, norm(r.out, tmp_path), r.err) == (
        0, "reader ok\nreader plugin root: %s\n" % norm(posix(root), tmp_path), b""), r


@pytest.mark.boundary("reader-check/boundary-missing", "a refusal: exit 1, the message on stderr")
def test_boundary_missing(cli, sw):
    _refused(_check(cli, sw, "teams", "--reader", "no-such-reader"), MISSING % "no-such-reader")


# --- the manifest, read strictly ----------------------------------------------
# READER.md's keys as an instance's reader_plugin is read: only the exact
# `<key>:` at a line's start counts, a look-alike line or a second line is
# refused, and only ASCII blanks are stripped from the value.

@pytest.mark.parametrize("body,want", [
    pytest.param("serves: ms-teams\ninterface: 1\ninterface: 2\n", ("twice", "interface"),
                 id="reader-check/manifest-interface-twice"),
    pytest.param("serves: ms-teams\nserves: gmail\ninterface: 1\n", ("twice", "serves"),
                 id="reader-check/manifest-serves-twice"),
    pytest.param("serves: ms-teams\n interface: 2\ninterface: 1\n", ("looks", " interface: 2", "interface"),
                 id="reader-check/manifest-interface-indented"),
    pytest.param("serves: ms-teams\nInterface: 3\ninterface: 1\n", ("looks", "Interface: 3", "interface"),
                 id="reader-check/manifest-interface-case"),
    pytest.param("serves: ms-teams\ninterface : 4\ninterface: 1\n", ("looks", "interface : 4", "interface"),
                 id="reader-check/manifest-interface-space"),
    pytest.param("Serves: gmail\nserves: ms-teams\ninterface: 1\n", ("looks", "Serves: gmail", "serves"),
                 id="reader-check/manifest-serves-case"),
    pytest.param("serves: ms-teams\ninterface: 1 \n", ("skew", "1 "),
                 id="reader-check/manifest-interface-nbsp"),
    pytest.param("serves: ms-teams \ninterface: 1\n", ("serves", "ms-teams "),
                 id="reader-check/manifest-serves-nbsp"),
])
def test_manifest_strict(body, want, cli, sw, tmp_path, monkeypatch):
    r = posix(_plugin(_clone(monkeypatch, tmp_path), "---\n%s---\n" % body))
    msg = {"twice": lambda k: TWICE % (r, k),
           "looks": lambda ln, k: LOOKS % (r, ln, k, k),
           "skew": lambda v: SKEW % v,
           "serves": lambda v: "sources: the reader plugin `teams-reader` serves '%s', not ms-teams\n" % v}
    _refused(_run(cli, sw), msg[want[0]](*want[1:]))


@pytest.mark.checks("reader-check/manifest-not-utf8")
def test_manifest_not_utf8(cli, sw, tmp_path, monkeypatch):
    """A value that isn't UTF-8 is no valid interface."""
    root = _plugin(_clone(monkeypatch, tmp_path))
    (root / "READER.md").write_bytes(b"---\nserves: ms-teams\ninterface: 1\xff\n---\n")
    r = _run(cli, sw)
    assert r.rc == 1 and r.out == b"" and r.err.startswith(
        b"sources: the reader plugin `teams-reader` was written for another version of the wiki plugin "
        b"(interface 1"), r


@pytest.mark.parametrize("manifest", [
    pytest.param('{"name": "teams-reader", "x": ' + "[" * 20000 + "]" * 20000 + "}",
                 id="reader-check/manifest-json-deep"),
    pytest.param('{"name": "teams-reader", "pad": "' + "x" * (64 * 1024) + '"}', id="reader-check/manifest-json-big"),
    pytest.param('{"name": "teams-reader", "name": "teams-reader"}', id="reader-check/manifest-json-duplicate-key"),
    pytest.param('{"name": "teams-reader", "v": NaN}', id="reader-check/manifest-json-nan"),
    pytest.param('{"name": "teams-reader", "v": -Infinity}', id="reader-check/manifest-json-infinity"),
])
def test_manifest_json_strict(manifest, cli, sw, tmp_path, monkeypatch):
    """A plugin.json too deep, over 64 KiB, with a key twice or a
    non-standard number is no manifest (exit 1, never an internal error)."""
    root = _plugin(_clone(monkeypatch, tmp_path), manifest=manifest)
    _refused(_run(cli, sw), NO_MANIFEST % posix(root))


@pytest.mark.checks("reader-check/manifest-json-at-cap")
def test_manifest_json_at_cap(cli, sw, tmp_path, monkeypatch):
    """Control: a plugin.json of exactly 64 KiB is read."""
    head = '{"name": "teams-reader", "pad": "'
    root = _plugin(_clone(monkeypatch, tmp_path), manifest=head + "x" * (64 * 1024 - len(head) - 2) + '"}')
    assert (root / ".claude-plugin" / "plugin.json").stat().st_size == 64 * 1024
    _ok(_run(cli, sw), root)


# --- show and due check the reader plugin too (3a) ---------------------------

SHOW_NOTES = "Reader notes: load teams-reader:ms-teams with the Skill tool before Check and List new."
NOT_LOADED = "the reader plugin teams-reader isn't loaded in this session (not in CLAUDE_CODE_PLUGIN_DIRS)"


def _bare(line):
    """A refusal line without `sources: ` and its newline: the message."""
    return line[len("sources: "):-1]


def _named(sw):
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")


def _show(cli, sw, env=None):
    """show teams: (rc, stdout's status lines, the whole stdout, stderr)."""
    r = cli("sources", "show", "teams", cwd=sw, env=env)
    o = r.out.decode("utf-8", "surrogateescape")
    return r.rc, o.split("\n=====")[0].rstrip("\n").split("\n"), o, r.err.decode("utf-8", "surrogateescape")


def _misfit(case, monkeypatch, t):
    """Make the misfit `case` beside the wiki plugin: its message."""
    if case == "missing":
        _clone(monkeypatch, t)
        return _bare(MISSING % "teams-reader")
    if case == "other-name":
        root = fake_reader(monkeypatch, t, manifest='{"name": "other-reader"}\n')
        return ("the reader plugin at %s is `other-reader`, but this instance names `teams-reader` "
                "(reader_plugin)" % posix(root))
    if case == "serves":
        fake_reader(monkeypatch, t, reader_md=READER_MD.replace("ms-teams", "gmail"))
        return "the reader plugin `teams-reader` serves 'gmail', not ms-teams"
    fake_reader(monkeypatch, t, reader_md=READER_MD.replace("interface: 1", "interface: 2"))
    return _bare(SKEW % "2")


MISFITS = ["missing", "other-name", "serves", "interface"]


@pytest.mark.checks("reader-check/show-ok")
def test_show_ok(cli, sw, tmp_path, monkeypatch):
    """A fitting reader: the ok line with the root, then the notes line,
    last among the status lines; exit 0, nothing on stderr."""
    _named(sw)
    root = fake_reader(monkeypatch, tmp_path)
    rc, status, _, e = _show(cli, sw)
    assert (rc, e) == (0, ""), (status, e)
    assert status[-2:] == ["reader plugin: teams-reader ok (%s)" % posix(root), SHOW_NOTES], status
    assert not [ln for ln in status if ln.startswith("Check needed")], status


@pytest.mark.parametrize("case", [pytest.param(c, id="reader-check/show-" + c) for c in MISFITS])
def test_show_misfit(case, cli, sw, tmp_path, monkeypatch):
    """A reader that doesn't fit: show's usual stdout first (the status
    lines, the notes line, the instance file and the contract), then
    `sources: reader plugin: <message>` on stderr and exit 1."""
    _named(sw)
    msg = _misfit(case, monkeypatch, tmp_path)
    rc, status, o, e = _show(cli, sw)
    assert (rc, e) == (1, "sources: reader plugin: %s\n" % msg), (rc, e)
    assert status[0].startswith("Source teams: valid") and status[-1] == SHOW_NOTES, status
    assert not [ln for ln in status if ln.startswith("reader plugin:")], status
    assert "\n===== Instance file .claude/sources/instances/teams.md =====\n" in o, o
    assert "\n===== Contract " in o, o


def _ingested(sw):
    write(sw / "raw/sync-log.md", "last_checked_teams: 2026-10-01\n")
    git(sw, "add", "-A")
    git(sw, "commit", "-qm", "init")


def _due(cli, sw, env=None):
    """due: (its Due section, its Skipped section)."""
    r = cli("sources", "due", cwd=sw, env=env)
    assert r.rc == 0, r
    o = r.out.decode("utf-8")
    return o.split("\nNot due:", 1)[0] + "\n", o.split("\nSkipped (need the user or another skill):\n", 1)[1]


@pytest.mark.parametrize("case", [pytest.param(c, id="reader-check/due-" + c) for c in MISFITS])
def test_due_misfit(case, cli, sw, tmp_path, monkeypatch):
    """due skips an instance whose reader doesn't fit, with show's message."""
    _named(sw)
    _ingested(sw)
    msg = _misfit(case, monkeypatch, tmp_path)
    due, skipped = _due(cli, sw)
    assert "- teams: reader plugin: %s (sources.sh show teams)\n" % msg in skipped, skipped
    assert "- teams:" not in due, due


@pytest.mark.checks("reader-check/due-ok")
def test_due_ok(cli, sw, tmp_path, monkeypatch):
    """Control: with a fitting reader it is due."""
    _named(sw)
    _ingested(sw)
    fake_reader(monkeypatch, tmp_path)
    due, skipped = _due(cli, sw)
    assert "- teams: last checked 2026-10-01\n" in due and "- teams:" not in skipped, (due, skipped)


def _lines(cli, sw, key):
    due, skipped = _due(cli, sw)
    return [ln for ln in (due + "\n" + skipped).split("\n") if ln.startswith("- %s:" % key)]


@pytest.mark.checks("reader-check/due-order")
def test_due_order(cli, sw, tmp_path, monkeypatch):
    """_due_skip's order: invalid and platform before the reader plugin; the
    reader plugin before the state (never checked, Check needed)."""
    _clone(monkeypatch, tmp_path)  # no reader plugin beside the wiki plugin
    gone = "- teams: reader plugin: %s (sources.sh show teams)" % _bare(MISSING % "teams-reader")
    _named(sw)
    assert _lines(cli, sw, "teams") == [gone]  # never checked
    write(sw / "raw/sync-log.md", "last_checked_teams: 2026-10-01\n")  # uncommitted: Check needed
    assert _lines(cli, sw, "teams") == [gone]
    here = "windows" if IS_WIN else ("linux" if sys.platform.startswith("linux") else "macos")
    other = "linux" if here == "windows" else "windows"
    text = (REPO / "plugins/wiki/sources/ms-teams/SOURCE.md").read_text(encoding="utf-8")
    text = re.sub(r"(?m)^  - (linux|windows|macos)\n", "", text.replace("type: ms-teams\n", "type: teamsy\n", 1))
    write(sw / ".claude/sources/types/teamsy/SOURCE.md",
          text.replace("platforms:\n", "platforms:\n  - %s\n" % other, 1))
    inst = (sw / INST / "teams.md").read_text(encoding="utf-8")
    write(sw / INST / "ty.md", inst.replace("key: teams\ntype: ms-teams\n", "key: ty\ntype: teamsy\n", 1))
    assert _lines(cli, sw, "ty") == ["- ty: not available on %s (only %s)" % (here, other)]
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")  # given twice: invalid
    assert _lines(cli, sw, "teams") == ["- teams: invalid (sources.sh show teams)"]


# A cloud session: with CLAUDE_CODE_PLUGIN_DIRS set, the reader's folder must
# be one of its entries; show still prints `this session: cloud` first.

@pytest.mark.parametrize("dirs,loaded", [
    pytest.param(lambda wiki, root: [wiki, root], True, id="reader-check/cloud-loaded"),
    pytest.param(lambda wiki, root: [wiki, root.replace("/", os.sep) + os.sep], True,
                 id="reader-check/cloud-loaded-other-spelling"),
    pytest.param(lambda wiki, root: [wiki], False, id="reader-check/cloud-not-loaded"),
    pytest.param(lambda wiki, root: [wiki, "plugins/teams-reader"], False, id="reader-check/cloud-relative-entry"),
    pytest.param(lambda wiki, root: [wiki, root + "-x"], False, id="reader-check/cloud-other-folder"),
    pytest.param(lambda wiki, root: None, True, id="reader-check/cloud-no-variable"),
    pytest.param(lambda wiki, root: [], True, id="reader-check/cloud-empty-variable"),
])
def test_cloud(dirs, loaded, cli, sw, tmp_path, monkeypatch):
    """show, due and reader-check in a cloud session."""
    _named(sw)
    _ingested(sw)
    root = posix(fake_reader(monkeypatch, tmp_path))
    env = {"CLAUDE_CODE_REMOTE": "true"}
    entries = dirs(contract.PLUGIN, root)
    if entries is not None:
        env["CLAUDE_CODE_PLUGIN_DIRS"] = os.pathsep.join(entries)
    rc, status, _, e = _show(cli, sw, env)
    assert "Reader surface (this session: cloud): call each reader tool under its cloud name." in status, status
    assert status[-1] == SHOW_NOTES, status
    r = cli("sources", "reader-check", "teams", cwd=sw, env=env)
    due, skipped = _due(cli, sw, env)
    if loaded:
        assert (rc, e) == (0, "") and "reader plugin: teams-reader ok (%s)" % root in status, (status, e)
        _ok(r, root)
        assert "- teams: reader plugin" not in skipped, skipped
    else:
        assert (rc, e) == (1, "sources: reader plugin: %s\n" % NOT_LOADED), (status, e)
        _refused(r, "sources: %s\n" % NOT_LOADED)
        assert "- teams: reader plugin: %s (sources.sh show teams)\n" % NOT_LOADED in skipped, skipped


@pytest.mark.checks("reader-check/cloud-variable-locally")
def test_cloud_variable_locally(cli, sw, tmp_path, monkeypatch):
    """CLAUDE_CODE_PLUGIN_DIRS outside a cloud session isn't read."""
    _named(sw)
    root = fake_reader(monkeypatch, tmp_path)
    rc, status, _, e = _show(cli, sw, {"CLAUDE_CODE_PLUGIN_DIRS": contract.PLUGIN})
    assert (rc, e) == (0, "") and "reader plugin: teams-reader ok (%s)" % posix(root) in status, (status, e)


@pytest.mark.checks("reader-check/show-without-reader-plugin")
def test_show_without_reader_plugin(cli, sw, tmp_path, monkeypatch):
    """Control: an instance naming no reader plugin gets no reader check and
    no notes line (its Check needed line is test_reader_keys.py's)."""
    _clone(monkeypatch, tmp_path)
    rc, status, _, e = _show(cli, sw)
    assert (rc, e) == (0, ""), e
    assert not [ln for ln in status if ln.startswith(("reader plugin:", "Reader notes:"))], status


# One end-to-end case of show (stdout, stderr and exit code), a copy of the
# wiki plugin with a fake reader beside it: in-process, through the copy's
# launcher with --e2e (as sources' other chosen cases).

@pytest.mark.checks("reader-check/show-end-to-end")
def test_show_end_to_end(request, run, sw, tmp_path, monkeypatch, pydata):
    import sources
    plug, root = _copied(tmp_path)
    _named(sw)

    def show():
        if request.config.getoption("--e2e"):
            argv = ["bash", posix(plug / "scripts" / "sources.sh"), "show", "teams"]
            r = run(argv, cwd=sw)
            r.merged = run(argv, cwd=sw, merged=True).merged
            return r
        monkeypatch.setattr(contract, "PLUGIN", posix(plug))
        return call_main(sources.main, ["--plugin", posix(plug), "show", "teams"], cwd=sw,
                         env={"CLAUDE_PLUGIN_DATA": pydata})

    r = show()
    o = norm(r.out, tmp_path)
    assert (r.rc, r.err) == (0, b""), r
    assert "\nreader plugin: teams-reader ok (@TMP@/clone/plugins/teams-reader)\n%s\n\n" % SHOW_NOTES in o, o
    write(root / "READER.md", READER_MD.replace("interface: 1", "interface: 2"))
    r = show()
    o, e = norm(r.out, tmp_path), r.err.decode("utf-8")
    assert r.rc == 1 and e == "sources: reader plugin: %s\n" % _bare(SKEW % "2"), r
    assert o.startswith("Source teams: valid") and "\n%s\n\n===== Instance file " % SHOW_NOTES in o, o
    assert "\n===== Contract @TMP@/clone/plugins/wiki/sources/ms-teams/SOURCE.md =====\n" in o, o
    assert "reader plugin: teams-reader ok" not in o, o
    assert r.merged == r.out + r.err, r.merged[-300:]
