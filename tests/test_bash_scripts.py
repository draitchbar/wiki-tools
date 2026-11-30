"""The scripts that stay bash, end to end: lib-source.sh's helpers (used by
the wrappers and the wikis' local types) and ocr.sh, and checks on the
plugin's files (formerly the lib-source, ocr and plugin-schema
sections of run-tests.sh)."""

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


# --- ocr.sh with a fake ocrmypdf that writes its arguments into the sidecar

FAKE_OCR = """#!/usr/bin/env bash
while [ $# -gt 0 ]; do
  case "$1" in -l) langs=$2 ;; --sidecar) side=$2 ;; esac
  shift
done
printf 'langs=%s\\n' "$langs" > "$side"
"""


@pytest.fixture(scope="module")
def ocr(tmp_path_factory, run):
    """A wiki ocrw (scan.pdf at its top, a subfolder sub, instance scans
    whose cache holds 2026/cached.pdf); ocr.sh run in it: (exit code, the
    sidecar's text)."""
    import os
    t = tmp_path_factory.mktemp("ocr")
    write(t / "ocrbin/ocrmypdf", FAKE_OCR).chmod(0o755)
    git(t, "init", "-q", "ocrw")
    write(t / "ocrw/scan.pdf", "pdf")
    write(t / "ocrw/sub/keep.txt", "")
    write(t / "ocrw/.claude/sources/instances/scans.md", "---\nkey: scans\ntype: local-folder\n---\n")
    write(t / "home/.cache/wiki-sources/ocrw/scans/2026/cached.pdf", "pdf")
    path = str(t / "ocrbin") + os.pathsep + os.environ.get("PATH", "")

    def _ocr(*args, cwd="ocrw", side="scan"):
        r = run(["bash", SCRIPTS_P + "/ocr.sh"] + list(args), cwd=t / cwd,
                env={"PATH": path, "HOME": posix(t / "home")})
        f = t / "ocrw/raw/ocr" / (side + ".txt")
        got = f.read_text().rstrip("\n") if f.exists() else ""
        if f.exists():
            f.unlink()
        return r.rc, got
    return _ocr


@pytest.mark.parametrize("args,want", [
    pytest.param(["scan.pdf"], "langs=eng", id="ocr/default-eng"),
    pytest.param(["scan.pdf", "dan+eng"], "langs=dan+eng", id="ocr/languages"),
    pytest.param(["./scan.pdf"], "langs=eng", id="ocr/dot-slash"),
])
def test_ocr(args, want, ocr):
    assert ocr(*args) == (0, want)


@pytest.mark.checks("ocr/relative-to-top")
def test_ocr_relative_to_top(ocr):
    """A relative pdf is below the wiki's top folder, not the current one."""
    assert ocr("scan.pdf", cwd="ocrw/sub") == (0, "langs=eng")


@pytest.mark.checks("ocr/key-cache")
def test_ocr_key_cache(ocr):
    """--key: the pdf below the key's cache folder; the sidecar in the wiki."""
    assert ocr("--key=scans", "2026/cached.pdf", "dan", side="cached") == (0, "langs=dan")


@pytest.mark.parametrize("args", [pytest.param(["scan.pdf", "dan;rm"], id="ocr/refuse-bad-languages"),
                                  pytest.param(["scan.pdf", "eng", "x"], id="ocr/refuse-extra-args"),
                                  pytest.param(["../ocrw/scan.pdf"], id="ocr/refuse-dotdot"),
                                  pytest.param(["--key=scans", "scan.pdf"], id="ocr/refuse-key-not-cached"),
                                  pytest.param(["--key=nosuch", "2026/cached.pdf"], id="ocr/refuse-key-unknown"),
                                  pytest.param(["--key=../x", "2026/cached.pdf"], id="ocr/refuse-key-bad"),
                                  pytest.param(["--key=scans", "/x/2026/cached.pdf"], id="ocr/refuse-key-absolute")])
def test_ocr_refused(args, ocr):
    assert ocr(*args)[0] == 1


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
