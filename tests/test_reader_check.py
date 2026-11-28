"""sources.sh reader-check <key> <reader-plugin-root> (spike check 5,
docs/plans/teams-reader-plugin.md): the reader plugin at the root is the one
the instance's type takes, written for the interface its contract expects.
Read-only; `reader ok` and exit 0, or the refusal and exit 1. Through the
launcher in two boundary cases (a success and a refusal)."""

import json
import re
import sys

import pytest

from conftest import IS_WIN, TESTS, copytree, git, msys, posix, write

REPO = TESTS.parent
INST = ".claude/sources/instances"
USAGE = "sources: usage: sources.sh reader-check <key> <reader-plugin-root>\n"
SKEW = ("sources: the reader plugin `teams-reader` was written for another version of the wiki plugin "
        "(interface %s, this wiki plugin expects 1): update both plugins\n")
READER_MD = "---\nserves: ms-teams\ninterface: 1\n---\n\n# A reader\n"
NO_MANIFEST = ("sources: no reader plugin at %s: it needs READER.md (with frontmatter) and a "
               ".claude-plugin/plugin.json that names the plugin\n")
LOOKS = "sources: %s/READER.md: '%s' looks like %s; write it as '%s: <value>' at the start of the line\n"
TWICE = "sources: %s/READER.md: %s is given more than once\n"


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


def _add_line(f, line):
    text = f.read_text(encoding="utf-8")
    write(f, text.replace("\nstate:", "\n%s\nstate:" % line, 1))


def _check(cli, sw, *args, env=None):
    return cli("sources", "reader-check", *args, cwd=sw, env=env)


def _refused(r, msg):
    assert (r.rc, r.out, r.err.decode("utf-8", "surrogateescape")) == (1, b"", msg), r


def _ok(r):
    assert (r.rc, r.out, r.err) == (0, b"reader ok\n", b""), r


@pytest.mark.checks("reader-check/ok-synthetic")
def test_ok(cli, sw, tmp_path):
    _ok(_check(cli, sw, "teams", posix(_plugin(tmp_path / "rp"))))


@pytest.mark.checks("reader-check/ok-repo-reader")
def test_ok_repo_reader(cli, sw):
    _ok(_check(cli, sw, "teams", posix(REPO / "plugins" / "teams-reader")))


@pytest.mark.checks("reader-check/older-same-interface")
def test_older_same_interface(cli, sw, tmp_path):
    """A reader from another commit with the same interface still works,
    whatever else its manifest and body say."""
    md = "---\nserves: ms-teams\ninterface: 1\nreleased: 2026-01-01\nnotes: older\n---\n\nAn older body.\n"
    root = _plugin(tmp_path / "rp", md, json.dumps({"name": "teams-reader", "description": "old",
                                                    "dependencies": [{"name": "wiki"}]}))
    _ok(_check(cli, sw, "teams", posix(root)))


@pytest.mark.parametrize("value,shown", [
    pytest.param("2", "2", id="reader-check/interface-mismatch"),
    pytest.param(None, "none", id="reader-check/interface-missing"),
    pytest.param("", "none", id="reader-check/interface-empty"),
    pytest.param("1.0", "1.0", id="reader-check/interface-not-integer"),
    pytest.param("01", "01", id="reader-check/interface-leading-zero"),
])
def test_interface(value, shown, cli, sw, tmp_path):
    md = "---\nserves: ms-teams\n%s---\n" % ("" if value is None else "interface: %s\n" % value)
    _refused(_check(cli, sw, "teams", posix(_plugin(tmp_path / "rp", md))), SKEW % shown)


@pytest.mark.checks("reader-check/serves-mismatch")
def test_serves(cli, sw, tmp_path):
    root = _plugin(tmp_path / "rp", "---\nserves: gmail\ninterface: 1\n---\n")
    _refused(_check(cli, sw, "teams", posix(root)),
             "sources: the reader plugin `teams-reader` serves 'gmail', not ms-teams\n")


@pytest.mark.parametrize("reader_md,manifest", [
    pytest.param(None, '{"name": "teams-reader"}', id="reader-check/no-manifest-reader-md"),
    pytest.param(READER_MD, None, id="reader-check/no-manifest-plugin-json"),
    pytest.param(READER_MD, "{not json", id="reader-check/no-manifest-bad-json"),
    pytest.param(READER_MD, "[]", id="reader-check/no-manifest-json-list"),
    pytest.param("no frontmatter\n", '{"name": "teams-reader"}', id="reader-check/no-manifest-no-frontmatter"),
    pytest.param(None, None, id="reader-check/no-manifest-empty-folder"),
])
def test_no_manifest(reader_md, manifest, cli, sw, tmp_path):
    root = _plugin(tmp_path / "rp", reader_md, manifest)
    root.mkdir(exist_ok=True)
    _refused(_check(cli, sw, "teams", posix(root)),
             "sources: no reader plugin at %s: it needs READER.md (with frontmatter) and a "
             ".claude-plugin/plugin.json that names the plugin\n" % posix(root))


@pytest.mark.checks("reader-check/no-manifest-missing-folder")
def test_missing_folder(cli, sw, tmp_path):
    root = posix(tmp_path / "nowhere")
    _refused(_check(cli, sw, "teams", root),
             "sources: no reader plugin at %s: it needs READER.md (with frontmatter) and a "
             ".claude-plugin/plugin.json that names the plugin\n" % root)


@pytest.mark.parametrize("name", [
    pytest.param("Teams_Reader", id="reader-check/name-not-kebab"),
    pytest.param("", id="reader-check/name-empty"),
    pytest.param(7, id="reader-check/name-not-string"),
])
def test_name_not_kebab(name, cli, sw, tmp_path):
    root = _plugin(tmp_path / "rp", manifest=json.dumps({"name": name}))
    _refused(_check(cli, sw, "teams", posix(root)),
             "sources: the plugin name in %s/.claude-plugin/plugin.json must be kebab case\n" % posix(root))


@pytest.mark.checks("reader-check/name-mismatch")
def test_name_mismatch(cli, sw, tmp_path):
    """The instance's reader_plugin names another plugin than the one at the root."""
    _add_line(sw / INST / "teams.md", "reader_plugin: other-reader")
    _refused(_check(cli, sw, "teams", posix(_plugin(tmp_path / "rp"))),
             "sources: the reader plugin at %s is `teams-reader`, but this instance names `other-reader` "
             "(reader_plugin)\n" % posix(tmp_path / "rp"))


@pytest.mark.checks("reader-check/name-match")
def test_name_match(cli, sw, tmp_path):
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    _ok(_check(cli, sw, "teams", posix(_plugin(tmp_path / "rp"))))


@pytest.mark.checks("reader-check/type-without-interface")
def test_type_without_interface(cli, sw, tmp_path):
    _refused(_check(cli, sw, "gmail", posix(_plugin(tmp_path / "rp"))),
             "sources: gmail takes no reader plugin (its contract has no reader_interface)\n")


@pytest.mark.parametrize("key,write_bad,start,end", [
    pytest.param("nosuch", False, "sources: no source 'nosuch' in this wiki (no ",
                 ". Known: raw books code gmail proton scans teams tracker. Add one with /wiki:add-source.\n",
                 id="reader-check/unknown-key"),
    pytest.param("Bad_Key", False, "sources: invalid key 'Bad_Key'\n", "", id="reader-check/invalid-key"),
    pytest.param("bad", True, "sources: source 'bad' doesn't validate:\n",
                 "/.claude/sources/instances/bad.md: key 'worse' doesn't match the file name\n",
                 id="reader-check/invalid-instance"),
])
def test_invalid_instance(key, write_bad, start, end, cli, sw, tmp_path):
    """The instance is checked as `show` checks it, with show's messages."""
    if write_bad:
        write(sw / INST / "bad.md", "---\nkey: worse\ntype: ms-teams\n---\n")
    r = _check(cli, sw, key, posix(_plugin(tmp_path / "rp")))
    e = r.err.decode("utf-8")
    assert r.rc == 1 and r.out == b"" and e.startswith(start) and e.endswith(end), r


@pytest.mark.checks("reader-check/platform")
def test_platform(cli, sw, tmp_path):
    """A type not available on this platform is refused as `show` refuses it."""
    here = "windows" if IS_WIN else ("linux" if sys.platform.startswith("linux") else "macos")
    other = "linux" if here == "windows" else "windows"
    text = (REPO / "plugins/wiki/sources/ms-teams/SOURCE.md").read_text(encoding="utf-8")
    text = re.sub(r"(?m)^  - (linux|windows|macos)\n", "", text.replace("type: ms-teams\n", "type: teamsy\n", 1))
    write(sw / ".claude/sources/types/teamsy/SOURCE.md",
          text.replace("platforms:\n", "platforms:\n  - %s\n" % other, 1))
    inst = (sw / INST / "teams.md").read_text(encoding="utf-8")
    write(sw / INST / "ty.md", inst.replace("key: teams\ntype: ms-teams\n", "key: ty\ntype: teamsy\n", 1))
    _refused(_check(cli, sw, "ty", posix(_plugin(tmp_path / "rp", READER_MD.replace("ms-teams", "teamsy")))),
             "sources: source 'ty' (type teamsy) isn't available on %s; it supports: %s.\n" % (here, other))


@pytest.mark.parametrize("args", [
    pytest.param([], id="reader-check/usage-none"),
    pytest.param(["teams"], id="reader-check/usage-one"),
    pytest.param(["teams", "a", "b"], id="reader-check/usage-three"),
])
def test_usage(args, cli, sw):
    _refused(_check(cli, sw, *args), USAGE)


def _backslash(p):
    return posix(p).replace("/", "\\")


@pytest.mark.parametrize("spell", [
    pytest.param(_backslash, id="reader-check/spelling-backslash"),
    pytest.param(lambda p: msys(posix(p)), id="reader-check/spelling-gitbash"),
    pytest.param(lambda p: posix(p) + "/", id="reader-check/spelling-trailing-slash"),
    pytest.param(lambda p: "~/" + posix(p).rsplit("/", 2)[-2] + "/rp", id="reader-check/spelling-tilde"),
])
def test_spellings(spell, cli, sw, tmp_path):
    """The root as a session may write it: Windows backslashes, Git Bash's
    /c/..., a trailing slash, ~/ for HOME (here tmp_path's parent)."""
    root = _plugin(tmp_path / "rp")
    _ok(_check(cli, sw, "teams", spell(root), env={"HOME": posix(tmp_path.parent), "USERPROFILE": None}))


@pytest.mark.checks("reader-check/mount-path")
def test_mount_path(cli, sw):
    """A Git Bash mount path is refused as elsewhere on Windows (exit 3);
    elsewhere it is just a folder without a reader plugin."""
    r = _check(cli, sw, "teams", "/tmp/nowhere-reader")
    if IS_WIN:
        assert r.rc == 3 and b"is a Git Bash path" in r.err, r
    else:
        _refused(r, NO_MANIFEST % "/tmp/nowhere-reader")


# The launcher: the root as Git Bash spells it (/c/... on Windows) arrives
# as written (py-run.sh) and is read through its native form.

@pytest.mark.boundary("reader-check/boundary-ok", "success: exit 0, a Git Bash root path through the launcher")
def test_boundary_ok(cli, sw, tmp_path):
    _ok(_check(cli, sw, "teams", msys(posix(_plugin(tmp_path / "rp")))))


@pytest.mark.boundary("reader-check/boundary-mismatch", "a refusal: exit 1, the message on stderr")
def test_boundary_mismatch(cli, sw, tmp_path):
    root = _plugin(tmp_path / "rp", "---\nserves: ms-teams\ninterface: 2\n---\n")
    _refused(_check(cli, sw, "teams", msys(posix(root))), SKEW % "2")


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
def test_manifest_strict(body, want, cli, sw, tmp_path):
    r = posix(_plugin(tmp_path / "rp", "---\n%s---\n" % body))
    msg = {"twice": lambda k: TWICE % (r, k),
           "looks": lambda ln, k: LOOKS % (r, ln, k, k),
           "skew": lambda v: SKEW % v,
           "serves": lambda v: "sources: the reader plugin `teams-reader` serves '%s', not ms-teams\n" % v}
    _refused(_check(cli, sw, "teams", r), msg[want[0]](*want[1:]))


@pytest.mark.checks("reader-check/manifest-not-utf8")
def test_manifest_not_utf8(cli, sw, tmp_path):
    """A value that isn't UTF-8 is no valid interface."""
    root = _plugin(tmp_path / "rp")
    (root / "READER.md").write_bytes(b"---\nserves: ms-teams\ninterface: 1\xff\n---\n")
    r = _check(cli, sw, "teams", posix(root))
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
def test_manifest_json_strict(manifest, cli, sw, tmp_path):
    """A plugin.json too deep, over 64 KiB, with a key twice or a
    non-standard number is no manifest (exit 1, never an internal error)."""
    root = _plugin(tmp_path / "rp", manifest=manifest)
    _refused(_check(cli, sw, "teams", posix(root)), NO_MANIFEST % posix(root))


@pytest.mark.checks("reader-check/manifest-json-at-cap")
def test_manifest_json_at_cap(cli, sw, tmp_path):
    """Control: a plugin.json of exactly 64 KiB is read."""
    head = '{"name": "teams-reader", "pad": "'
    root = _plugin(tmp_path / "rp", manifest=head + "x" * (64 * 1024 - len(head) - 2) + '"}')
    assert (root / ".claude-plugin" / "plugin.json").stat().st_size == 64 * 1024
    _ok(_check(cli, sw, "teams", posix(root)))


# --- the root -----------------------------------------------------------------

@pytest.mark.parametrize("given,want", [
    pytest.param("", "sources: no reader plugin root given\n", id="reader-check/root-empty"),
    pytest.param("rp", "sources: the reader plugin root 'rp' isn't an absolute path\n",
                 id="reader-check/root-relative"),
    pytest.param("./rp", "sources: the reader plugin root './rp' isn't an absolute path\n",
                 id="reader-check/root-dot-relative"),
    pytest.param("@T@/x/../rp", "sources: the reader plugin root '@T@/x/../rp' contains '.' or '..'\n",
                 id="reader-check/root-dotdot"),
    pytest.param("@T@/./rp", "sources: the reader plugin root '@T@/./rp' contains '.' or '..'\n",
                 id="reader-check/root-dot"),
    pytest.param("@T@/rp/..", "sources: the reader plugin root '@T@/rp/..' contains '.' or '..'\n",
                 id="reader-check/root-dotdot-end"),
    pytest.param("@TW@\\x\\..\\rp", "sources: the reader plugin root '@TW@\\x\\..\\rp' contains '.' or '..'\n",
                 id="reader-check/root-dotdot-backslash"),
])
def test_root(given, want, cli, sw, tmp_path):
    """The root is an absolute path without . or .. segments; a valid
    plugin is there (and in the folder the segments would reach), so
    only the spelling is refused."""
    _plugin(tmp_path / "rp")
    (tmp_path / "x").mkdir()
    t = posix(tmp_path)
    tw = t.replace("/", "\\")

    def fill(s):
        return s.replace("@TW@", tw).replace("@T@", t)
    _refused(_check(cli, sw, "teams", fill(given)), fill(want))


@pytest.mark.checks("reader-check/root-unc")
def test_root_unc(cli, sw):
    """A UNC root: on Windows a Git Bash path once its slashes are folded
    (exit 3, as elsewhere); off Windows a folder without a reader plugin."""
    r = _check(cli, sw, "teams", "\\\\server\\share\\rp")
    if IS_WIN:
        assert r.rc == 3 and b"is a Git Bash path" in r.err, r
    else:
        _refused(r, NO_MANIFEST % "/server/share/rp")
