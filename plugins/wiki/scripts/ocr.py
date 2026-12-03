"""ocr.py: give a scanned (image-only) PDF a text layer (docs/adr.md, 4).

  wiki.py ocr [--key=<key>] "<pdf>" [<languages>]     (ocr.sh is a shim)

<pdf> is a path relative to the wiki's top folder, or with --key relative
to the key's cache folder ~/.cache/wiki-sources/<wiki>/<key>/ (where a
wrapper's copy lands); `.` and `..` segments are refused, a leading ./ is
dropped. An absolute path (without --key) is still taken as it is: `/x`,
`~/x` (literally, no ~ expansion) or `C:/x`. <languages> are Tesseract
codes joined by +, e.g. dan+eng; default (or empty) eng. --key= with an
empty value is no --key.

Either positional may be '@<file>' (sourcelib.at_file): the value is the
first line of <file>, a relative path below the wiki or, with --key, the
key's cache folder, for a value the call form can't carry (an absolute
path, a name with ( ) ' & !); it is then checked as above.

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
from sourcelib import Die

USAGE = "usage: {wiki} ocr [--key=<key>] '<pdf>' [<languages, e.g. dan+eng>] (either may be '@<file>')"
NOT_INSTALLED = ("ocrmypdf not installed (Linux: sudo apt install ocrmypdf and the Tesseract language "
                 "packs, e.g. tesseract-ocr-dan). On Windows, read the pages as images instead.")
_LANGS = re.compile(r"[a-z_]+(\+[a-z_]+)*", re.ASCII)
_SEP = re.compile(r"[/\\]")
_CMD_META = re.compile(r'[&|<>^%!"()\r\n]')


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


def _isfile(p: str) -> bool:
    try:
        return os.path.isfile(sourcelib.native(p))
    except sourcelib.GitBashPath as e:
        raise Die(str(e)) from None


def _relative(given: str, where: str) -> str:
    """given as a path below where: `\\` -> `/`, leading ./ dropped; Die
    on an empty path or a `.` or `..` segment."""
    rel = given.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    s = "/%s/" % rel
    if s == "//" or "/./" in s or "/../" in s:
        raise Die("the pdf must be a path below the %s, without '.' or '..' segments." % where)
    return rel


def pdf_path(root: str, given: str, key: str = "") -> str:
    """The pdf given: below the wiki at root, or with key below the key's
    cache folder; an absolute one (without key) as it is. Die if refused
    or not a file."""
    absolute = contract.is_abs(given)
    if key:
        if not contract.NAME_RE.fullmatch(key):
            raise Die("invalid instance key '%s'" % key)
        if not os.path.isfile("%s/%s.md" % (contract.instance_dir(root), key)):
            raise Die("no instance '%s' in this wiki." % key)
        if absolute:
            raise Die("with --key the pdf is a path below the key's cache folder, not an absolute path.")
    pdf = given
    if not absolute:
        rel = _relative(given, "cache folder of %s" % key if key else "wiki")
        pdf = "%s/%s" % (sourcelib.cache_dir(root, key) if key else root, rel)
    if not _isfile(pdf):
        raise Die("no such file: %s%s" % (given, " (below the cache folder of %s)" % key if key else ""))
    return pdf


def _program() -> tuple[str, bool]:
    """ocrmypdf on PATH, and whether it is a batch file; Die if missing or
    found only in the current folder."""
    exe = ocrmypdf()
    if not exe:
        raise Die(NOT_INSTALLED)
    if _from_cwd(exe):
        raise Die("ocrmypdf was found only in the current folder (%s); it must be on PATH." % exe)
    return exe, exe.lower().endswith((".cmd", ".bat"))


def _ocrmypdf(exe: str, langs: str, sidecar: str, pdf: str, tmp: str) -> int:
    """ocrmypdf's exit code (1 if it can't be started), stdin empty."""
    env = dict(os.environ)
    env.pop("MSYS2_ARG_CONV_EXCL", None)
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.flush()
    # --skip-text leaves pages that already have text alone.
    try:
        return subprocess.run([exe, "--quiet", "-l", langs, "--skip-text", "--sidecar", sidecar,
                               sourcelib.native(pdf), tmp], stdin=subprocess.DEVNULL, env=env).returncode
    except OSError:
        return 1


def make_sidecar(root: str, pdf: str, given: str, langs: str) -> str:
    """Run ocrmypdf on pdf (given: as the caller named it) with langs;
    the sidecar written below the wiki at root. Die on a failure."""
    exe, batch = _program()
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
        if _ocrmypdf(exe, langs, sidecar, pdf, tmp) != 0:
            raise Die("ocrmypdf failed on %s" % pdf)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return sidecar


def _main(argv: list[str]) -> int:
    key = ""
    if argv[:1] and argv[0].startswith("--key="):
        key, argv = argv[0][len("--key="):], argv[1:]
    if not 1 <= len(argv) <= 2:
        raise Die(USAGE)
    root = sourcelib.toplevel(None)
    if root:
        argv = [sourcelib.at_file(root, key if contract.NAME_RE.fullmatch(key) else "", a) for a in argv]
    langs = (argv[1] if len(argv) > 1 else "") or "eng"
    # The arguments' own checks first; an '@<file>' is read only in a wiki.
    if not _LANGS.fullmatch(langs) and (root or not langs.startswith("@")):
        raise Die("languages must be Tesseract codes joined by +, e.g. dan+eng")
    if not root:
        raise Die("not inside a git repo; run from a wiki.")
    pdf = pdf_path(root, argv[0], key)
    sourcelib.out("ocr: wrote %s" % make_sidecar(root, pdf, argv[0], langs))
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("ocr", _main, argv, internal=1)  # never a half-told failure


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
