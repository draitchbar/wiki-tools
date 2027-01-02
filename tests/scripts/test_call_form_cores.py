"""The cores judge a path written with a backslash (R1, copilot-readers
step K; docs/dev/guard-internals.md, "The call form").

Since R1 the call form's '<text>' may hold `\\`, and the grammar no longer
judges a path written with it: its '..' segment, leading '/' and ':/'
checks see only '/'. So '..\\x', 'a\\..\\b', '\\x', 'C:\\x', '\\\\srv\\share\\x'
and '@..\\x' reach wiki.py. Here, in-process, every MODEL_CALLABLE command
that takes a path or a name (guard.py) is shown to refuse each shape or
keep it below its base: a drive path is what 'C:/x' is (absolute, where
the command takes one), a UNC or root-relative path stays below the wiki
(never a network path), a '..' segment is refused. lint, sync-status and
wiki-check take no path (only --plugin, which the guard refuses); run's
codebase wrapper has its own rows (codebase_story, k2-port); run is
local-folder's read.py here (wrapperlib.segments, wrapperlib.absolute).
"""

import importlib.util
import os
from unittest.mock import patch

import pytest
import wiki
from wikiplugin.guard import contract
from wikiplugin.ingest import decode_download, ocr
from wikiplugin.save import save
from wikiplugin.shared import sourcelib
from wikiplugin.shared.sourcelib import Die

from conftest import PLUGIN, SCRIPTS_P, call_main, git, posix, write

DRIVE = "C:\\x.pdf"
UNC = "\\\\srv.invalid\\share\\x.pdf"
ROOTREL = "\\x.pdf"
DOTDOT = ("..\\x.pdf", "a\\..\\x.pdf", "a\\..\\..\\x.pdf")
SHAPES = (DRIVE, UNC, ROOTREL) + DOTDOT

READ_PY = PLUGIN / "sources" / "local-folder" / "read.py"
_spec = importlib.util.spec_from_file_location("lf_read_cores", READ_PY)
lf_read = importlib.util.module_from_spec(_spec)
with patch.dict(os.environ, {"WIKI_PLUGIN_SCRIPTS": SCRIPTS_P}):
    _spec.loader.exec_module(lf_read)


@pytest.fixture
def cw(tmp_path, monkeypatch):
    """A wiki w (instances k, a gmail one, and lf, local-folder on
    <tmp>/scans) with x.pdf in it and below srv.invalid/share/, and an
    x.pdf beside it, outside (what a '..' would reach); HOME <tmp>/home."""
    git(tmp_path, "init", "-q", "w")
    w = tmp_path / "w"
    write(w / ".claude/sources/instances/k.md", "---\nkey: k\ntype: gmail\nlabels: X\n---\n")
    write(w / ".claude/sources/instances/lf.md",
          "---\nkey: lf\ntype: local-folder\nroots:\n  - %s/scans\n---\n" % posix(tmp_path))
    for f in ("w/x.pdf", "w/srv.invalid/share/x.pdf", "x.pdf", "p.txt", "w/in.txt", "scans/x.pdf",
              "scans/srv.invalid/share/x.pdf"):
        write(tmp_path / f, "x\n")
    home = posix(tmp_path / "home")
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("USERPROFILE", home)
    return w


def _below(path, base):
    """path (as a core built it) names a file below base."""
    p = os.path.normcase(os.path.normpath(sourcelib.native(path)))
    return p.startswith(os.path.normcase(os.path.normpath(str(base))) + os.sep)


def _main(fn, argv, cwd, tmp):
    r = call_main(fn, argv, cwd=cwd, env={"HOME": posix(tmp / "home"), "WIKI_PLUGIN_SCRIPTS": SCRIPTS_P})
    return r.rc, r.err.decode("utf-8", errors="replace")


# --- the '@<file>' argument: ocr, decode-download, expand-saved --------------

@pytest.mark.parametrize("arg", [pytest.param("@" + s, id="cores/at-file-" + n) for n, s in (
    ("drive", "C:\\p.txt"), ("unc", "\\\\srv.invalid\\share\\p.txt"), ("rootrel-backslash", "\\p.txt"),
    ("dotdot-backslash", "..\\p.txt"), ("dotdot-inner-backslash", "a\\..\\p.txt"))]
    + [pytest.param(a, id="ocr/at-file-refuse-" + n) for n, a in (
        ("absolute", "@/x/p.txt"), ("drive", "@C:/x/p.txt"), ("home", "@~/p.txt"), ("empty", "@"))])
def test_at_file(arg, cw):
    """'@..\\x' and the other shapes, '@/x', '@C:/x', '@~/x' and a bare '@':
    a file argument is a relative path below the wiki or the key's cache
    folder, `\\` read as `/` first."""
    with pytest.raises(Die, match="a file argument is a relative path"):
        sourcelib.at_file(posix(cw), "k", arg)


# --- ocr -----------------------------------------------------------------------

@pytest.mark.checks("cores/ocr-drive")
def test_ocr_drive(cw):
    """'C:\\x' is absolute as 'C:/x' is: allowed without --key (an
    absolute pdf, as given), refused with it."""
    assert contract.is_abs(DRIVE) and contract.is_abs("C:/x.pdf")
    for given in (DRIVE, "C:/x.pdf"):
        with pytest.raises(Die, match="not an absolute path"):
            ocr.pdf_path(posix(cw), given, "k")


@pytest.mark.parametrize("given,where", [pytest.param(UNC, "srv.invalid/share/x.pdf", id="cores/ocr-unc"),
                                         pytest.param(ROOTREL, "x.pdf", id="cores/ocr-rootrel-backslash")])
def test_ocr_below(given, where, cw):
    """A UNC or root-relative path is a path below the wiki."""
    got = ocr.pdf_path(posix(cw), given)
    assert _below(got, cw) and os.path.samefile(sourcelib.native(got), cw / where)


@pytest.mark.parametrize("given", [pytest.param(d, id="cores/ocr-dotdot-backslash-%d" % i)
                                   for i, d in enumerate(DOTDOT)])
def test_ocr_dotdot(given, cw):
    for key in ("", "k"):
        with pytest.raises(Die, match="without '.' or '..' segments"):
            ocr.pdf_path(posix(cw), given, key)


@pytest.mark.checks("cores/ocr-batch-caret")
def test_ocr_batch_caret():
    """A ^ (now allowed in '<text>') in a pdf path given to a batch-file
    ocrmypdf: cmd.exe would read it, so it is refused."""
    with pytest.raises(Die, match="cmd.exe would interpret"):
        ocr._batch_safe("ocrmypdf.cmd", "a^b.pdf", "a^b.pdf")


# --- decode-download, expand-saved ---------------------------------------------

@pytest.mark.checks("cores/decode-download-drive")
def test_decode_input_drive(cw):
    """The input file 'C:\\x' is absolute as 'C:/x' is (used as given)."""
    for given in (DRIVE, "C:/x.pdf"):
        with pytest.raises(Die, match="no input file '%s'" % given.replace("\\", "\\\\")):
            decode_download.input_file(posix(cw), "k", given)


@pytest.mark.parametrize("given,where", [
    pytest.param(UNC, "srv.invalid/share/x.pdf", id="cores/decode-download-unc"),
    pytest.param(ROOTREL, "x.pdf", id="cores/decode-download-rootrel-backslash")])
def test_decode_input_below(given, where, cw):
    got = decode_download.input_file(posix(cw), "k", given)
    assert _below(got, cw) and os.path.samefile(sourcelib.native(got), cw / where)


@pytest.mark.parametrize("given", [pytest.param(d, id="cores/decode-download-dotdot-backslash-%d" % i)
                                   for i, d in enumerate(DOTDOT)])
def test_decode_input_dotdot(given, cw):
    with pytest.raises(Die, match="without '.' or '..' segments"):
        decode_download.input_file(posix(cw), "k", given)


@pytest.mark.parametrize("rel", [pytest.param(s, id="cores/decode-download-target-%d" % i)
                                 for i, s in enumerate(SHAPES)])
def test_decode_target(rel, cw):
    """The target, a path written below the key's cache folder: every
    shape refused (a drive, a leading / after `\\` became /, a '..')."""
    with pytest.raises(Die, match="target|not allowed in the target"):
        decode_download.target(posix(cw), "k", rel)


_MAINS = (("ocr", ("{}",), "ocr"), ("decode-download", ("k", "{}", "out.bin"), "decode-download-input"),
          ("decode-download", ("k", "in.txt", "{}"), "decode-download-target"),
          ("expand-saved", ("k", "{}"), "expand-saved"))


@pytest.mark.parametrize("cmd,args,shape", [pytest.param(c, a, d, id="cores/main-%s-dotdot-%d" % (n, i))
                                            for c, a, n in _MAINS for i, d in enumerate(DOTDOT)])
def test_main_dotdot(cmd, args, shape, cw, tmp_path):
    """Through wiki.py's dispatcher, as the call form runs it: refused,
    exit 1, the '..' named."""
    rc, err = _main(wiki.main, [cmd] + [a.replace("{}", shape) for a in args], cw, tmp_path)
    assert rc == 1 and "'..'" in err, err


# --- names: file-snapshot, sources --------------------------------------------

@pytest.mark.parametrize("argv", [pytest.param(["file-snapshot", s, "compare"], id="cores/file-snapshot-key-%d" % i)
                                  for i, s in enumerate(SHAPES)]
                         + [pytest.param(["sources", op, s], id="cores/sources-%s-%d" % (op, i))
                            for op in ("show", "select") for i, s in enumerate(SHAPES)])
def test_names(argv, cw, tmp_path):
    """A key with a `\\` is no instance name: refused before any path."""
    rc, err = _main(wiki.main, argv, cw, tmp_path)
    assert rc == 1 and "invalid" in err, err


# --- save ------------------------------------------------------------------------

@pytest.mark.parametrize("p", [pytest.param(s, id="cores/save-%d" % i) for i, s in enumerate(SHAPES)])
def test_save(p):
    """save keeps its narrower grammar (no `\\` at all): refused as a call
    argument and after --allow."""
    assert not save.call_arg_ok(p) and not save.allow_path_ok(p)


# --- run: local-folder's read.py ---------------------------------------------------

@pytest.mark.parametrize("arg", [pytest.param(s, id="cores/run-local-folder-%d" % i) for i, s in enumerate(SHAPES)])
def test_run_local_folder(arg, cw, tmp_path):
    """info on each shape: refused (wrapperlib reads `\\` as `/`: a leading
    one is no relative path; a drive is outside the roots, or on Linux a
    folder C: below the root that isn't there; '..' is refused)."""
    r = call_main(lf_read.main, ["lf", "info", arg], cwd=cw, env={"HOME": posix(tmp_path / "home")})
    assert r.rc == 1 and not r.out, r
