"""The scripts that stay bash, end to end: lib-source.sh's helpers (used by
the bash wrappers and the wikis' local .sh types), and checks on the
plugin's files (formerly the lib-source and plugin-schema sections of
run-tests.sh). ocr's tests are in test_ocr.py."""

import re

import pytest

from conftest import HOME_U, PLUGIN, SCRIPTS_P, TESTS, copytree, git, hooks_entries, posix, write

# --- lib-source.sh's bash helpers -----------------------------------------


@pytest.fixture(scope="module")
def ls(tmp_path_factory, run):
    d = copytree(TESTS / "sources" / "lib-source", tmp_path_factory.mktemp("lsb") / "ls")
    git(d / "wiki", "init", "-q")
    inst = d / "wiki/.claude/sources/instances"
    write(inst / "crlf.md", (inst / "good.md").read_bytes().replace(b"\n", b"\r\n").replace(b"key: good", b"key: crlf"))

    def lsrun(snippet):
        r = run(["bash", "-c", '. "$1/lib-source.sh"; SRC_PLUGIN=$2; eval "$3"', "_", SCRIPTS_P,
                 posix(d / "plugin"), snippet], cwd=d / "wiki", env={"HOME": HOME_U}, merged=True)
        return r.merged.decode("utf-8", "surrogateescape").rstrip("\n")
    return lsrun


HELPERS = [
    ("field", 'src_field "$SRC_PLUGIN/sources/std/SOURCE.md" title', "Standard test type"),
    ("list", 'src_list "$SRC_PLUGIN/sources/std/SOURCE.md" platforms | paste -sd" " -', "linux windows"),
    ("list-stops", 'src_list "$SRC_PLUGIN/sources/std/SOURCE.md" scripts', "read.sh"),
    ("values-scalar", "src_values .claude/sources/instances/loc1.md labels", "Receipts"),
    ("values-list", 'src_values .claude/sources/instances/good.md roots | paste -sd" " -', "/data/one ~/two"),
    ("crlf-values", 'src_values .claude/sources/instances/crlf.md roots | paste -sd" " -', "/data/one ~/two"),
    ("expand", 'src_expand "~/two/"', "%s/two" % HOME_U),
    ("expand-backslash", 'src_expand "C:\\\\Users\\\\x\\\\"', "C:/Users/x"),
    ("expand-slashes", 'printf "%s %s %s" "$(src_expand "//a//b///c/")" "$(src_expand /)" "$(src_expand //)"',
     "/a/b/c / /"),
    ("match-root", 'printf "/data/one\\n/data/two\\n" | src_match_root /data/one/a/b', "/data/one"),
    ("match-sibling", 'printf "/data/one\\n" | src_match_root /data/one-old >/dev/null; echo $?', "1"),
    ("dots", 'src_has_dots "/a/./b"; echo $?', "0"),
    ("no-dots", 'src_has_dots "/a/.b/c"; echo $?', "1"),
]


@pytest.mark.parametrize("snippet,want", [pytest.param(s, w, id="lib-source/" + n) for n, s, w in HELPERS])
def test_helper(snippet, want, ls):
    assert ls(snippet) == want


# --- the plugin's files (schema.sh's output: test_session_start.py) ----------

@pytest.mark.checks("plugin/no-conflict-markers")
def test_no_conflict_markers():
    """The schema and skills reach every wiki session as they are."""
    rx = re.compile(rb"^(<<<<<<< |=======$|>>>>>>> )", re.M)
    bad = [posix(p) for p in PLUGIN.rglob("*") if p.is_file() and "__pycache__" not in p.parts
           and rx.search(p.read_bytes())]
    assert bad == []


@pytest.mark.parametrize("name", [pytest.param(p.stem, id="schema/hook-" + p.stem)
                                  for p in sorted((PLUGIN / "schema").glob("*.md"))])
def test_hook_loads_schema(name):
    """A SessionStart hook loads each schema file, in both of its lines."""
    hooks = [h for event, _, h in hooks_entries() if event == "SessionStart"
             and h["command"].endswith(" hook session-start " + name)]
    assert len(hooks) == 1 and hooks[0]["powershell"].endswith(" hook session-start " + name)
