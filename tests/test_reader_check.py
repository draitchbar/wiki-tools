"""sources.sh reader-check <key> <reader-plugin-root> (spike check 5,
docs/plans/teams-reader-plugin.md): the reader plugin at the root is the one
the instance's type takes, written for the interface its contract expects.
Read-only; `reader ok` and exit 0, or the refusal and exit 1. Through the
launcher in two boundary cases (a success and a refusal)."""

import json

import pytest

from conftest import IS_WIN, TESTS, copytree, git, msys, posix, write

REPO = TESTS.parent
INST = ".claude/sources/instances"
USAGE = "sources: usage: sources.sh reader-check <key> <reader-plugin-root>\n"
SKEW = ("sources: the reader plugin `teams-reader` was written for another version of the wiki plugin "
        "(interface %s, this wiki plugin expects 1): update both plugins\n")
READER_MD = "---\nserves: ms-teams\ninterface: 1\n---\n\n# A reader\n"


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


@pytest.mark.parametrize("key,write_bad,want", [
    pytest.param("nosuch", False, "sources: no source 'nosuch' in this wiki", id="reader-check/unknown-key"),
    pytest.param("Bad_Key", False, "sources: invalid key 'Bad_Key'\n", id="reader-check/invalid-key"),
    pytest.param("bad", True, "sources: source 'bad' doesn't validate:\n", id="reader-check/invalid-instance"),
])
def test_invalid_instance(key, write_bad, want, cli, sw, tmp_path):
    if write_bad:
        write(sw / INST / "bad.md", "---\nkey: worse\ntype: ms-teams\n---\n")
    r = _check(cli, sw, key, posix(_plugin(tmp_path / "rp")))
    assert r.rc == 1 and r.out == b"" and r.err.decode("utf-8").startswith(want), r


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
        assert r.rc == 1, r


# The launcher: the root as Git Bash spells it (/c/... on Windows) arrives
# as written (py-run.sh) and is read through its native form.

@pytest.mark.boundary("reader-check/boundary-ok", "success: exit 0, a Git Bash root path through the launcher")
def test_boundary_ok(cli, sw, tmp_path):
    _ok(_check(cli, sw, "teams", msys(posix(_plugin(tmp_path / "rp")))))


@pytest.mark.boundary("reader-check/boundary-mismatch", "a refusal: exit 1, the message on stderr")
def test_boundary_mismatch(cli, sw, tmp_path):
    root = _plugin(tmp_path / "rp", "---\nserves: ms-teams\ninterface: 2\n---\n")
    _refused(_check(cli, sw, "teams", msys(posix(root))), SKEW % "2")
