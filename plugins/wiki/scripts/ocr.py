"""ocr.py: give a scanned (image-only) PDF a text layer (docs/adr.md, 4).

  wiki.py ocr [--key=<key>] "<pdf>" [<languages>]     (ocr.sh is a shim)

<pdf> is a path relative to the wiki's top folder, or with --key relative
to the key's cache folder ~/.cache/wiki-sources/<wiki>/<key>/ (where a
wrapper's copy lands); `.` and `..` segments are refused, a leading ./ is
dropped. An absolute path (without --key) is still taken as it is: `/x`,
`~/x` (literally, no ~ expansion) or `C:/x`. <languages> are Tesseract
codes joined by +, e.g. dan+eng; default (or empty) eng. --key= with an
empty value is no --key.

Writes only <wiki>/raw/ocr/<name>.txt (the OCR sidecar text): `ocrmypdf
--quiet -l <languages> --skip-text --sidecar <sidecar> <pdf> <temp>`, the
output PDF a temp file, removed on every path. The source PDF is never
modified. Needs `ocrmypdf` on PATH and the Tesseract language packs the
wiki needs (Linux: e.g. tesseract-ocr-dan); without it, read the PDF's
pages as images with the Read tool instead. An ocrmypdf found only in the
current folder (Windows searches it first) is refused; so is a batch file
(.cmd, .bat) ocrmypdf given a path with a character cmd.exe would
interpret (& | < > ^ % ! " ( ) or a line break). Its stdin is empty.
A home-built path with neither HOME nor USERPROFILE set is refused.

Every failure: `ocr: <message>` on stderr, exit 1. Success: `ocr: wrote
<sidecar>` on stdout, exit 0. Paths in messages stay as the caller gave
them; a path built from the home folder is spelled as Python spells it
(Windows: C:/Users/..., not Git Bash's /c/Users/...). On Windows a Git
Bash mount path (/tmp/...) is refused: pass it as `pwd -W` prints it.

Run it from inside a wiki (any directory of its git repo).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import sourcelib

USAGE = 'usage: ocr.sh [--key=<key>] "<pdf>" [<languages, e.g. dan+eng>]'
NOT_INSTALLED = ("ocrmypdf not installed (Linux: sudo apt install ocrmypdf and the Tesseract language "
                 "packs, e.g. tesseract-ocr-dan). On Windows, read the pages as images instead.")
_LANGS = re.compile(r"[a-z_]+(\+[a-z_]+)*", re.ASCII)
_SEP = re.compile(r"[/\\]")
_CMD_META = re.compile(r'[&|<>^%!"()\r\n]')


class Die(Exception):
    pass


def ocrmypdf() -> str | None:
    """The ocrmypdf program on PATH, or None (the tests' seam)."""
    return shutil.which("ocrmypdf")


def _same(a: str) -> str:
    return os.path.normcase(os.path.realpath(a))


def _from_cwd(exe: str) -> bool:
    """True if exe was found in the current folder only: on Windows
    shutil.which searches it before PATH, so a wiki's own ocrmypdf.cmd
    would run. A current folder that is also an explicit PATH entry is
    fine."""
    d = _same(os.path.dirname(os.path.abspath(exe)))
    if d != _same(os.getcwd()):
        return False
    return not any(p and _same(p) == d for p in os.environ.get("PATH", "").split(os.pathsep))


def _batch_safe(exe: str, shown: str, *args: str) -> None:
    """Die if an argument for a batch file (.cmd, .bat) has a character
    cmd.exe would interpret, which no quoting makes safe there."""
    if any(_CMD_META.search(a) for a in args):
        raise Die("ocrmypdf is a batch file (%s); the path '%s' has a character cmd.exe would "
                  "interpret; rename or move the file." % (exe, shown))


def _home() -> str:
    """The home folder (HOME, else USERPROFILE, slashes); Die if unset."""
    h = contract._home()
    if not h:
        raise Die("HOME is not set.")
    return h


def _emit(stream: str, s: str) -> None:
    """One line as bytes, LF only; stdout flushed before stderr."""
    data = s.encode("utf-8", errors="surrogateescape") + b"\n"
    if stream == "out":
        sys.stdout.buffer.write(data)
        return
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(data)
    sys.stderr.buffer.flush()


def _isfile(p: str) -> bool:
    try:
        return os.path.isfile(sourcelib.native(p))
    except sourcelib.GitBashPath as e:
        raise Die(str(e)) from None


def run(argv: list[str]) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    key = ""
    if argv[:1] and argv[0].startswith("--key="):
        key, argv = argv[0][len("--key="):], argv[1:]
    if not 1 <= len(argv) <= 2:
        raise Die(USAGE)
    pdf = given = argv[0]
    langs = (argv[1] if len(argv) > 1 else "") or "eng"
    if not _LANGS.fullmatch(langs):
        raise Die("languages must be Tesseract codes joined by +, e.g. dan+eng")
    root = sourcelib.toplevel(None)
    if not root:
        raise Die("not inside a git repo; run from a wiki.")
    absolute = contract.is_abs(pdf)
    if key:
        if not contract.NAME_RE.fullmatch(key):
            raise Die("invalid instance key '%s'" % key)
        if not os.path.isfile("%s/%s.md" % (contract.instance_dir(root), key)):
            raise Die("no instance '%s' in this wiki." % key)
        if absolute:
            raise Die("with --key the pdf is a path below the key's cache folder, not an absolute path.")
    if not absolute:
        rel = pdf.replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        where = "cache folder of %s" % key if key else "wiki"
        s = "/%s/" % rel
        if s == "//" or "/./" in s or "/../" in s:
            raise Die("the pdf must be a path below the %s, without '.' or '..' segments." % where)
        if key:
            pdf = "%s/.cache/wiki-sources/%s/%s/%s" % (_home(), root.rsplit("/", 1)[-1], key, rel)
        else:
            pdf = "%s/%s" % (root, rel)
    if not _isfile(pdf):
        raise Die("no such file: %s%s" % (given, " (below the cache folder of %s)" % key if key else ""))
    exe = ocrmypdf()
    if not exe:
        raise Die(NOT_INSTALLED)
    if _from_cwd(exe):
        raise Die("ocrmypdf was found only in the current folder (%s); it must be on PATH." % exe)
    batch = exe.lower().endswith((".cmd", ".bat"))

    name = _SEP.split(pdf)[-1]
    name = name.rsplit(".", 1)[0] if "." in name else name
    out_dir = root + "/raw/ocr"
    sidecar = "%s/%s.txt" % (out_dir, name)
    if batch:
        _batch_safe(exe, given, sourcelib.native(pdf))
        _batch_safe(exe, sidecar, sidecar)
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        raise Die("cannot create %s" % out_dir) from None
    try:
        fd, tmp = tempfile.mkstemp(prefix="ocr.", suffix=".pdf")
    except OSError:
        raise Die("cannot create temp file") from None
    os.close(fd)
    try:
        if batch:
            _batch_safe(exe, tmp, tmp)
        env = dict(os.environ)
        env.pop("MSYS2_ARG_CONV_EXCL", None)
        sys.stdout.flush()
        sys.stdout.buffer.flush()
        sys.stderr.flush()
        # --skip-text leaves pages that already have text alone.
        try:
            rc = subprocess.run([exe, "--quiet", "-l", langs, "--skip-text", "--sidecar", sidecar,
                                 sourcelib.native(pdf), tmp], stdin=subprocess.DEVNULL, env=env).returncode
        except OSError:
            rc = 1
        if rc != 0:
            raise Die("ocrmypdf failed on %s" % pdf)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    _emit("out", "ocr: wrote %s" % sidecar)
    return 0


def main(argv: list[str]) -> int:
    try:
        rc = run(argv)
    except Die as e:
        _emit("err", "ocr: %s" % e)
        rc = 1
    except Exception as e:  # never a half-told failure
        _emit("err", "ocr: internal error: %s: %s" % (type(e).__name__, e))
        rc = 1
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
