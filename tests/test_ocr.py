"""wiki.py ocr (ocr.py; ocr.sh is a shim) against a throwaway wiki, with a
fake ocrmypdf first on PATH (tests/sources/ocr/fake_ocrmypdf.py): never a
real one. Every case runs in-process through `cli`, in both modes
(docs/adr.md, 6); the boundary cases (BOUNDARY below) cross the process
boundary, each with its reason."""

import json
import os
import shutil
import sys

import ocr
import pytest

from conftest import IS_WIN, SCRIPTS_P, TESTS, git, norm, posix, write

FAKE = TESTS / "sources" / "ocr" / "fake_ocrmypdf.py"
OCR_SH = SCRIPTS_P + "/ocr.sh"
NAME = "scan æø 1.pdf"  # a space and non-ASCII text; nothing cmd.exe treats specially

# The cases that cross the process boundary, and the risk each covers.
BOUNDARY = {
    "ocr/boundary-shim": "the old form, bash ocr.sh through py-run.sh: its argument with a space and "
                         "non-ASCII text, PATH reaching ocrmypdf, the wrote line on stdout",
    "ocr/boundary-no-python": "the shim's own refusal (py-run.sh) when no Python is found",
    "ocr/boundary-wiki-py": "the module command through a real wiki.py process: an argument with a glob "
                            "character, the refusal on stderr and its exit code",
}


def launcher(d):
    """The fake's launcher in folder d: ocrmypdf.cmd (ASCII, no %) on
    Windows, a shell script elsewhere."""
    if IS_WIN:
        for p in (sys.executable, str(FAKE)):
            if not p.isascii() or "%" in p:
                pytest.fail("the .cmd launcher needs an ASCII path without %%: %s" % p)
        return write(d / "ocrmypdf.cmd", '@"%s" "%s" %%*\r\n' % (sys.executable, FAKE))
    f = write(d / "ocrmypdf", '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, FAKE))
    f.chmod(0o755)
    return f


@pytest.fixture(scope="module")
def ow(tmp_path_factory):
    """A wiki ocrw (scan.pdf and NAME at its top, a subfolder sub, instance
    scans whose cache holds 2026/cached.pdf), a home, and the fake ocrmypdf
    first on PATH: (tmp, env)."""
    t = tmp_path_factory.mktemp("ocr")
    b = t / "bin"
    launcher(b)
    path = str(b) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which("ocrmypdf", path=path)
    if not found or os.path.dirname(os.path.abspath(found)) != os.path.abspath(str(b)):
        pytest.fail("the fake ocrmypdf is not first on PATH; refusing to run against a real one")
    git(t, "init", "-q", "ocrw")
    write(t / "ocrw/scan.pdf", "pdf")
    write(t / "ocrw" / NAME, "pdf æ")
    write(t / "ocrw/a.b.pdf", "pdf")
    write(t / "ocrw/a&b.pdf", "pdf")
    write(t / "ocrw/sub/keep.txt", "")
    write(t / "ocrw/.claude/sources/instances/scans.md", "---\nkey: scans\ntype: local-folder\n---\n")
    write(t / "home/.cache/wiki-sources/ocrw/scans/2026/cached.pdf", "pdf")
    return t, {"PATH": path, "HOME": posix(t / "home")}


@pytest.fixture
def run_ocr(ow, cli):
    """run_ocr(*args, cwd=..., env=None, launcher=False) -> (Result, the
    sidecar's text by name or None); every sidecar removed after."""
    t, base = ow

    def _ocr(*args, cwd="ocrw", env=None, launcher=False):
        r = cli("ocr", *args, cwd=t / cwd, env=dict(base, **(env or {})), launcher=launcher)
        d = t / "ocrw/raw/ocr"
        side = {}
        if d.is_dir():
            for f in d.iterdir():
                side[f.name] = f.read_text(encoding="utf-8")
                f.unlink()
        return r, side
    return _ocr


def langs(side, name="scan.txt"):
    return side[name].split("\n", 1)[0]


@pytest.mark.parametrize("args,want", [
    pytest.param(["scan.pdf"], "langs=eng", id="ocr/default-eng"),
    pytest.param(["scan.pdf", "dan+eng"], "langs=dan+eng", id="ocr/languages"),
    pytest.param(["./scan.pdf"], "langs=eng", id="ocr/dot-slash"),
    pytest.param(["scan.pdf", ""], "langs=eng", id="ocr/empty-languages"),
    pytest.param(["--key=", "scan.pdf"], "langs=eng", id="ocr/empty-key"),
    pytest.param(["././scan.pdf", "dan"], "langs=dan", id="ocr/dot-slash-repeated"),
])
def test_ocr(args, want, run_ocr, ow):
    r, side = run_ocr(*args)
    assert (r.rc, norm(r.out, ow[0]), r.err) == (0, "ocr: wrote @TMP@/ocrw/raw/ocr/scan.txt\n", b""), r
    assert list(side) == ["scan.txt"] and langs(side) == want


@pytest.mark.checks("ocr/relative-to-top")
def test_ocr_relative_to_top(run_ocr):
    """A relative pdf is below the wiki's top folder, not the current one."""
    r, side = run_ocr("scan.pdf", cwd="ocrw/sub")
    assert r.rc == 0 and langs(side) == "langs=eng", r


@pytest.mark.checks("ocr/key-cache")
def test_ocr_key_cache(run_ocr, ow):
    """--key: the pdf below the key's cache folder; the sidecar in the wiki."""
    r, side = run_ocr("--key=scans", "2026/cached.pdf", "dan")
    assert (r.rc, norm(r.out, ow[0])) == (0, "ocr: wrote @TMP@/ocrw/raw/ocr/cached.txt\n"), r
    assert list(side) == ["cached.txt"] and langs(side, "cached.txt") == "langs=dan"


@pytest.mark.checks("ocr/absolute")
def test_ocr_absolute(run_ocr, ow):
    """An absolute pdf (without --key) is taken as it is."""
    r, side = run_ocr(posix(ow[0] / "ocrw/scan.pdf"))
    assert r.rc == 0 and list(side) == ["scan.txt"], r


@pytest.mark.skipif(not IS_WIN, reason="a native Windows path")
@pytest.mark.checks("ocr/absolute-backslash")
def test_ocr_absolute_backslash(run_ocr, ow):
    """C:\\...\\scan.pdf: the sidecar is named after the last segment (the
    basename splits on backslashes too)."""
    r, side = run_ocr(str(ow[0] / "ocrw" / "scan.pdf"))
    assert r.rc == 0 and list(side) == ["scan.txt"], r


@pytest.mark.checks("ocr/name-multi-dot")
def test_ocr_name_multi_dot(run_ocr):
    """Only the last extension goes: a.b.pdf -> a.b.txt."""
    r, side = run_ocr("a.b.pdf")
    assert r.rc == 0 and list(side) == ["a.b.txt"], r


@pytest.mark.checks("ocr/argv")
def test_ocr_argv(run_ocr, ow, tmp_path):
    """ocrmypdf's arguments: --quiet -l <langs> --skip-text --sidecar
    <sidecar> <pdf> <temp .pdf>; the temp file is gone afterwards."""
    t = ow[0]
    log = tmp_path / "argv.json"
    r, side = run_ocr("scan.pdf", "dan+eng", env={"FAKE_OCR_LOG": posix(log)})
    assert r.rc == 0, r
    argv = json.loads(log.read_text(encoding="utf-8"))
    assert [norm(a, t) for a in argv[:-1]] == ["--quiet", "-l", "dan+eng", "--skip-text", "--sidecar",
                                               "@TMP@/ocrw/raw/ocr/scan.txt", "@TMP@/ocrw/scan.pdf"]
    tmp = argv[-1].replace("\\", "/").rsplit("/", 1)[-1]
    assert tmp.startswith("ocr.") and tmp.endswith(".pdf"), argv
    assert not os.path.exists(argv[-1])
    assert json.loads(side["scan.txt"].split("\n")[1][len("argv="):]) == argv


@pytest.mark.checks("ocr/source-untouched")
def test_ocr_source_untouched(run_ocr, ow):
    """Only the sidecar is written: the source PDF and the wiki's other
    files are as they were."""
    t = ow[0]
    before = sorted(posix(p) for p in (t / "ocrw").rglob("*") if ".git" not in p.parts)
    r, side = run_ocr("scan.pdf")
    assert r.rc == 0 and list(side) == ["scan.txt"], r
    assert (t / "ocrw/scan.pdf").read_bytes() == b"pdf"
    after = sorted(posix(p) for p in (t / "ocrw").rglob("*") if ".git" not in p.parts)
    assert [p for p in after if p not in before] in ([], [posix(t / "ocrw/raw"), posix(t / "ocrw/raw/ocr")])


@pytest.mark.checks("ocr/ocrmypdf-fails")
def test_ocr_fails(run_ocr, ow, tmp_path):
    """ocrmypdf failing: exit 1, the message with the resolved path, no
    sidecar and no temp file left."""
    log = tmp_path / "argv.json"
    r, side = run_ocr("./scan.pdf", env={"FAKE_OCR_EXIT": "2", "FAKE_OCR_LOG": posix(log)})
    assert (r.rc, r.out, norm(r.err, ow[0])) == (1, b"", "ocr: ocrmypdf failed on @TMP@/ocrw/scan.pdf\n"), r
    assert side == {}
    assert not os.path.exists(json.loads(log.read_text(encoding="utf-8"))[-1])


@pytest.mark.checks("ocr/not-installed")
def test_ocr_not_installed(run_ocr, monkeypatch):
    """No ocrmypdf on PATH: the install hint, after the file check."""
    monkeypatch.setattr(ocr, "ocrmypdf", lambda: None)
    r, side = run_ocr("scan.pdf")
    assert (r.rc, r.out) == (1, b""), r
    assert r.err == ("ocr: %s\n" % ocr.NOT_INSTALLED).encode()
    assert r.err.startswith(b"ocr: ocrmypdf not installed (Linux: sudo apt install ocrmypdf")
    assert side == {}
    r, _ = run_ocr("nosuch.pdf")
    assert r.err == b"ocr: no such file: nosuch.pdf\n", r


USAGE = "ocr: usage: {wiki} ocr [--key=<key>] '<pdf>' [<languages, e.g. dan+eng>] (either may be '@<file>')\n"


@pytest.mark.parametrize("args,msg", [
    pytest.param(["scan.pdf", "dan;rm"], "languages must be Tesseract codes joined by +, e.g. dan+eng",
                 id="ocr/refuse-bad-languages"),
    pytest.param(["scan.pdf", "eng", "x"], USAGE[5:-1], id="ocr/refuse-extra-args"),
    pytest.param([], USAGE[5:-1], id="ocr/usage"),
    pytest.param(["--key=scans"], USAGE[5:-1], id="ocr/usage-key-only"),
    pytest.param(["../ocrw/scan.pdf"], "the pdf must be a path below the wiki, without '.' or '..' segments.",
                 id="ocr/refuse-dotdot"),
    pytest.param(["."], "the pdf must be a path below the wiki, without '.' or '..' segments.",
                 id="ocr/refuse-dot"),
    pytest.param(["./"], "the pdf must be a path below the wiki, without '.' or '..' segments.",
                 id="ocr/refuse-empty"),
    pytest.param(["--key=scans", "2026/../x.pdf"],
                 "the pdf must be a path below the cache folder of scans, without '.' or '..' segments.",
                 id="ocr/refuse-key-dotdot"),
    pytest.param(["--key=scans", "scan.pdf"], "no such file: scan.pdf (below the cache folder of scans)",
                 id="ocr/refuse-key-not-cached"),
    pytest.param(["--key=nosuch", "2026/cached.pdf"], "no instance 'nosuch' in this wiki.",
                 id="ocr/refuse-key-unknown"),
    pytest.param(["--key=../x", "2026/cached.pdf"], "invalid instance key '../x'", id="ocr/refuse-key-bad"),
    pytest.param(["--key=scans\nother", "2026/cached.pdf"], "invalid instance key 'scans\nother'",
                 id="ocr/refuse-key-newline"),
    pytest.param(["scan.pdf", "eng\ndan"], "languages must be Tesseract codes joined by +, e.g. dan+eng",
                 id="ocr/refuse-languages-newline"),
    pytest.param(["--key=scans", "/x/2026/cached.pdf"],
                 "with --key the pdf is a path below the key's cache folder, not an absolute path.",
                 id="ocr/refuse-key-absolute"),
    pytest.param(["--key=scans", "C:/x/cached.pdf"],
                 "with --key the pdf is a path below the key's cache folder, not an absolute path.",
                 id="ocr/refuse-key-drive"),
    pytest.param(["--key=scans", "~/x.pdf"],
                 "with --key the pdf is a path below the key's cache folder, not an absolute path.",
                 id="ocr/refuse-key-home"),
    pytest.param(["~/scan.pdf"], "no such file: ~/scan.pdf", id="ocr/refuse-home-literal"),
    pytest.param(["sub/nosuch.pdf"], "no such file: sub/nosuch.pdf", id="ocr/refuse-missing"),
])
def test_ocr_refused(args, msg, run_ocr):
    r, side = run_ocr(*args)
    assert (r.rc, r.out, r.err.decode("utf-8")) == (1, b"", "ocr: %s\n" % msg), r
    assert side == {}


@pytest.mark.checks("ocr/outside-git")
def test_ocr_outside_git(run_ocr):
    """Outside a git repo: refused, after the arguments' own checks."""
    r, _ = run_ocr("scan.pdf", cwd=".")
    assert (r.rc, r.err) == (1, b"ocr: not inside a git repo; run from a wiki.\n"), r
    r, _ = run_ocr("scan.pdf", "dan;rm", cwd=".")
    assert r.err == b"ocr: languages must be Tesseract codes joined by +, e.g. dan+eng\n", r


@pytest.mark.checks("ocr/non-ascii-name")
@pytest.mark.boundary("ocr/boundary-shim", BOUNDARY["ocr/boundary-shim"])
def test_ocr_shim(run_ocr, ow):
    """A name with a space and non-ASCII text, in-process and through
    ocr.sh: the wrote line, the sidecar from the right file."""
    r, side = run_ocr(NAME)
    assert (r.rc, norm(r.out, ow[0]), r.err) == (0, "ocr: wrote @TMP@/ocrw/raw/ocr/scan æø 1.txt\n", b""), r
    assert list(side) == ["scan æø 1.txt"] and side["scan æø 1.txt"].endswith("\nin=pdf æ\n")


@pytest.mark.checks("ocr/boundary-no-python")
def test_ocr_no_python(run_ocr, nopy, ow):
    """No Python for the shim: py-run.sh's message, labelled ocr. The
    fake stays first on PATH, so no real ocrmypdf can be reached."""
    env = dict(nopy, PATH=str(ow[0] / "bin") + os.pathsep + nopy["PATH"])
    r, side = run_ocr("scan.pdf", env=env, launcher=True)
    assert r.rc == 1 and r.err.startswith(b"ocr: no Python 3.11 or later found"), r
    assert side == {}


@pytest.mark.checks("ocr/boundary-wiki-py")
def test_ocr_wiki_py(run, ow):
    """python wiki.py ocr: a real process, an argument with a glob
    character, the refusal on stderr."""
    t, env = ow
    r = run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "ocr", "no such*.pdf"],
            cwd=t / "ocrw", env=env)
    assert (r.rc, r.out, r.err) == (1, b"", b"ocr: no such file: no such*.pdf\n"), r


@pytest.mark.skipif(not IS_WIN, reason="Git Bash paths: Windows")
@pytest.mark.checks("ocr/git-bash-drive-path")
def test_ocr_git_bash_drive(run_ocr, ow):
    """/c/... is converted to C:/... and the file found."""
    p = posix(ow[0] / "ocrw/scan.pdf")
    r, side = run_ocr("/%s/%s" % (p[0].lower(), p[3:]))
    assert r.rc == 0 and list(side) == ["scan.txt"], r


@pytest.mark.skipif(not IS_WIN, reason="Git Bash paths: Windows")
@pytest.mark.checks("ocr/refuse-mount-path")
def test_ocr_mount_path(run_ocr):
    r, side = run_ocr("/tmp/x.pdf")
    assert (r.rc, r.out, r.err.decode()) == (1, b"", "ocr: /tmp/x.pdf is a Git Bash path, which Python on "
                                             "Windows can't use; hand it over as `pwd -W` prints it\n"), r
    assert side == {}


@pytest.mark.parametrize("name,exe", [
    pytest.param("a&b.pdf", "C:/tools/ocrmypdf.CMD", id="ocr/refuse-batch-metachar"),
    pytest.param("a&b.pdf", "C:/tools/ocrmypdf.bat", id="ocr/refuse-batch-metachar-bat"),
])
def test_ocr_batch_metachar(name, exe, run_ocr, monkeypatch):
    """A batch-file ocrmypdf is never given a path cmd.exe would
    interpret: refused before it runs."""
    monkeypatch.setattr(ocr, "ocrmypdf", lambda: exe)
    r, side = run_ocr(name)
    assert (r.rc, r.out, r.err.decode()) == (1, b"", "ocr: ocrmypdf is a batch file (%s); the path '%s' has a "
                                             "character cmd.exe would interpret; rename or move the file.\n"
                                             % (exe, name)), r
    assert side == {}


@pytest.mark.checks("ocr/batch-metachar-fake")
def test_ocr_metachar_fake(run_ocr, tmp_path):
    """The fake itself: a .cmd on Windows refuses a&b.pdf before running;
    a program elsewhere gets it as it is."""
    log = tmp_path / "argv.json"
    r, side = run_ocr("a&b.pdf", env={"FAKE_OCR_LOG": posix(log)})
    if IS_WIN:
        assert r.rc == 1 and b"is a batch file" in r.err and not log.exists(), r
    else:
        assert r.rc == 0 and list(side) == ["a&b.txt"], r


@pytest.mark.skipif(not IS_WIN, reason="Windows searches the current folder first")
@pytest.mark.checks("ocr/refuse-cwd-ocrmypdf")
def test_ocr_cwd_ocrmypdf(run_ocr, ow, tmp_path):
    """An ocrmypdf.cmd in the current folder and not on PATH never runs;
    with that folder an explicit PATH entry, it does. Windows' own default
    (NoDefaultCurrentDirectoryInExePath unset: the current folder searched
    first)."""
    t, base = ow
    d = t / "ocrw/cwdbin"
    f = launcher(d)
    log = tmp_path / "argv.json"
    try:
        path = os.pathsep.join(p for p in base["PATH"].split(os.pathsep) if p != str(t / "bin"))
        r, side = run_ocr("scan.pdf", cwd="ocrw/cwdbin", env={"PATH": path, "FAKE_OCR_LOG": posix(log),
                                                              "NoDefaultCurrentDirectoryInExePath": None})
        assert r.rc == 1 and not log.exists() and side == {}, r
        assert r.err.decode().startswith("ocr: ocrmypdf was found only in the current folder ("), r
        assert r.err.endswith(b"; it must be on PATH.\n"), r
        r, side = run_ocr("scan.pdf", cwd="ocrw/cwdbin", env={"PATH": str(d) + os.pathsep + path,
                                                              "NoDefaultCurrentDirectoryInExePath": None})
        assert r.rc == 0 and list(side) == ["scan.txt"], r
    finally:
        f.unlink()
        d.rmdir()


@pytest.mark.checks("ocr/refuse-home-unset")
def test_ocr_home_unset(run_ocr):
    """--key with neither HOME nor USERPROFILE: refused, never /.cache."""
    r, side = run_ocr("--key=scans", "2026/cached.pdf", env={"HOME": None, "USERPROFILE": None})
    assert (r.rc, r.out, r.err) == (1, b"", b"ocr: HOME is not set.\n"), r
    assert side == {}


@pytest.mark.checks("ocr/refuse-cwd-ocrmypdf-seam")
def test_ocr_cwd_seam(run_ocr, ow, monkeypatch):
    """On any platform: a program resolved in the current folder, which
    isn't a PATH entry, is refused before it runs."""
    t = ow[0]
    monkeypatch.setattr(ocr.shutil, "which", lambda name: posix(t / "ocrw/sub/ocrmypdf"))
    r, side = run_ocr("scan.pdf", cwd="ocrw/sub")
    assert (r.rc, r.out, norm(r.err, t)) == (1, b"", "ocr: ocrmypdf was found only in the current folder "
                                             "(@TMP@/ocrw/sub/ocrmypdf); it must be on PATH.\n"), r
    assert side == {}


# The core, with plain values (docs/adr.md, 22).

@pytest.mark.checks("ocr/core-pdf-path")
def test_core_pdf_path(ow, monkeypatch):
    t, env = ow
    w = posix(t / "ocrw")
    monkeypatch.setenv("HOME", env["HOME"])
    assert ocr.pdf_path(w, ".\\./scan.pdf") == w + "/scan.pdf"
    assert ocr.pdf_path(w, "2026/cached.pdf", "scans") == env["HOME"] + "/.cache/wiki-sources/ocrw/scans/2026/cached.pdf"
    assert ocr.pdf_path(w, w + "/scan.pdf") == w + "/scan.pdf"
    for args, msg in [((w, "a/../scan.pdf"), "the pdf must be a path below the wiki, without '.' or '..' segments."),
                      ((w, "", "scans"), "the pdf must be a path below the cache folder of scans, without "),
                      ((w, "scan.pdf", "nosuch"), "no instance 'nosuch' in this wiki."),
                      ((w, w + "/scan.pdf", "scans"), "with --key the pdf is a path below the key's cache folder"),
                      ((w, "scan.pdf", "scans"), "no such file: scan.pdf (below the cache folder of scans)")]:
        with pytest.raises(ocr.Die) as e:
            ocr.pdf_path(*args)
        assert str(e.value).startswith(msg), (args, e.value)


@pytest.mark.checks("ocr/core-make-sidecar")
def test_core_make_sidecar(ow, monkeypatch):
    t, env = ow
    w = posix(t / "ocrw")
    monkeypatch.setenv("PATH", env["PATH"])
    side = ocr.make_sidecar(w, w + "/a.b.pdf", "a.b.pdf", "dan+eng")
    try:
        assert side == w + "/raw/ocr/a.b.txt"
        assert (t / "ocrw/raw/ocr/a.b.txt").read_text(encoding="utf-8").startswith("langs=dan+eng\n")
    finally:
        (t / "ocrw/raw/ocr/a.b.txt").unlink()
    monkeypatch.setenv("FAKE_OCR_EXIT", "2")
    with pytest.raises(ocr.Die, match="^ocrmypdf failed on .*/ocrw/scan.pdf$"):
        ocr.make_sidecar(w, w + "/scan.pdf", "scan.pdf", "eng")


# '@<file>' (sourcelib.at_file): either positional's value is the first
# line of a file below the wiki or, with --key, the key's cache folder.

@pytest.fixture
def at(ow):
    """at(rel, text): a path file written below tmp, removed after."""
    made = []

    def _at(rel, text):
        made.append(write(ow[0] / rel, text))
    yield _at
    for f in made:
        f.unlink()


@pytest.mark.checks("ocr/at-file-pdf", "ocr/at-file-languages")
def test_ocr_at_file(run_ocr, ow, at):
    """The pdf (an absolute path, a CRLF line end) and the languages, each
    from a path file below the wiki, called from a subfolder."""
    at("ocrw/_at/pdf.txt", posix(ow[0] / "ocrw/scan.pdf") + "\r\nignored\n")
    at("ocrw/_at/langs.txt", "dan+eng\n")
    r, side = run_ocr("@_at/pdf.txt", "@./_at/langs.txt", cwd="ocrw/sub")
    assert (r.rc, r.err) == (0, b""), r
    assert list(side) == ["scan.txt"] and langs(side) == "langs=dan+eng"


@pytest.mark.checks("ocr/at-file-name-chars")
def test_ocr_at_file_name_chars(run_ocr, ow, at):
    """A name the call form can't carry (&, !, ( ), ') arrives as written:
    on Windows the fake is a .cmd, which refuses it naming it."""
    name = "a&b (1) 'x'!.pdf"
    at("ocrw/" + name, "pdf")
    at("ocrw/_at/p.txt", name + "\n")
    r, side = run_ocr("@_at/p.txt")
    if IS_WIN:
        assert r.rc == 1 and ("the path '%s' has a character" % name).encode() in r.err, r
    else:
        assert r.rc == 0 and list(side) == ["a&b (1) 'x'!.txt"], r


@pytest.mark.checks("ocr/at-file-key-cache")
def test_ocr_at_file_key_cache(run_ocr, at):
    """With --key the path file may be in the key's cache folder; its value
    is still a path below that folder."""
    at("home/.cache/wiki-sources/ocrw/scans/p.txt", "2026/cached.pdf\n")
    r, side = run_ocr("--key=scans", "@p.txt")
    assert r.rc == 0 and list(side) == ["cached.txt"], r


AT_REL = "a file argument is a relative path below the wiki%s, without '.' or '..' segments."


@pytest.mark.parametrize("args,files,msg", [
    pytest.param(["@../ocrw/_at/p.txt"], {}, "'@../ocrw/_at/p.txt': " + AT_REL % "", id="ocr/at-file-refuse-dotdot"),
    pytest.param(["@/x/p.txt"], {}, "'@/x/p.txt': " + AT_REL % "", id="ocr/at-file-refuse-absolute"),
    pytest.param(["@C:/x/p.txt"], {}, "'@C:/x/p.txt': " + AT_REL % "", id="ocr/at-file-refuse-drive"),
    pytest.param(["@~/p.txt"], {}, "'@~/p.txt': " + AT_REL % "", id="ocr/at-file-refuse-home"),
    pytest.param(["@"], {}, "'@': " + AT_REL % "", id="ocr/at-file-refuse-empty"),
    pytest.param(["@_at/nosuch.txt"], {}, "'@_at/nosuch.txt': no such file below the wiki.",
                 id="ocr/at-file-refuse-missing"),
    pytest.param(["--key=scans", "@../p.txt"], {}, "'@../p.txt': " + AT_REL % " or the cache folder of scans",
                 id="ocr/at-file-refuse-key-dotdot"),
    pytest.param(["@_at/p.txt"], {"ocrw/_at/p.txt": "\nscan.pdf\n"}, "'@_at/p.txt': its first line is empty.",
                 id="ocr/at-file-refuse-empty-line"),
    pytest.param(["@_at/p.txt"], {"ocrw/_at/p.txt": "../x.pdf\n"},
                 "the pdf must be a path below the wiki, without '.' or '..' segments.",
                 id="ocr/at-file-value-checked"),
    pytest.param(["scan.pdf", "@_at/l.txt"], {"ocrw/_at/l.txt": "dan;rm\n"},
                 "languages must be Tesseract codes joined by +, e.g. dan+eng", id="ocr/at-file-languages-checked"),
    pytest.param(["--key=scans", "@_at/p.txt"], {"ocrw/_at/p.txt": "/x/cached.pdf\n"},
                 "with --key the pdf is a path below the key's cache folder, not an absolute path.",
                 id="ocr/at-file-key-absolute"),
])
def test_ocr_at_file_refused(args, files, msg, run_ocr, at):
    for rel, text in files.items():
        at(rel, text)
    r, side = run_ocr(*args)
    assert (r.rc, r.out, r.err.decode("utf-8")) == (1, b"", "ocr: %s\n" % msg), r
    assert side == {}
