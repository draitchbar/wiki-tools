#!/usr/bin/env bash
# ocr.sh: give a scanned (image-only) PDF a text layer.
#
#   bash <plugin>/scripts/ocr.sh [--key=<key>] "<pdf>" [<languages>]
#
# <pdf> is a path relative to the wiki's top folder, or with --key relative
# to the key's cache folder ~/.cache/wiki-sources/<wiki>/<key>/ (where a
# wrapper's copy lands); `.` and `..` segments are refused, a leading ./ is
# dropped. An absolute path (without --key) is still taken as it is; on
# Windows pass it as `pwd -W` prints it, not as a Git Bash mount path
# (/tmp/...).
# <languages> are Tesseract codes joined by +, e.g. dan+eng; default eng.
# Writes only <wiki>/raw/ocr/<name>.txt (the OCR sidecar text). The source PDF
# is never modified. Needs `ocrmypdf` on PATH and the Tesseract language
# packs the wiki needs (Linux: e.g. tesseract-ocr-dan). On Windows, read the
# PDF's pages as images with the Read tool instead.
#
# Run it from inside a wiki (any directory of its git repo).

set -u
#
# The work is in ocr.py (docs/adr.md, 4); this shim only runs it, as
# `wiki.py ocr` through py-run.sh.

d=${BASH_SOURCE[0]%/*}
[ "$d" != "${BASH_SOURCE[0]}" ] || d=.
. "$d/py-run.sh"
_pr_label=ocr _pr_call wiki ocr "$@"
exit $?
