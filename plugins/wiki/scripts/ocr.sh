#!/usr/bin/env bash
# ocr.sh: give a scanned (image-only) PDF a text layer.
#
#   bash <plugin>/scripts/ocr.sh [--key=<key>] "<pdf>" [<languages>]
#
# <pdf> is a path relative to the wiki's top folder, or with --key relative
# to the key's cache folder ~/.cache/wiki-sources/<wiki>/<key>/ (where a
# wrapper's copy lands); `.` and `..` segments are refused, a leading ./ is
# dropped. An absolute path (without --key) is still taken as it is.
# <languages> are Tesseract codes joined by +, e.g. dan+eng; default eng.
# Writes only <wiki>/raw/ocr/<name>.txt (the OCR sidecar text). The source PDF
# is never modified. Linux only: needs `ocrmypdf` and the Tesseract language
# packs the wiki needs (e.g. tesseract-ocr-dan). On Windows, read the PDF's
# pages as images with the Read tool instead.
#
# Run it from inside a wiki (any directory of its git repo).

set -u

die() { printf 'ocr: %s\n' "$1" >&2; exit 1; }

key=
case "${1-}" in --key=*) key=${1#--key=}; shift ;; esac
[ $# -ge 1 ] && [ $# -le 2 ] || die "usage: ocr.sh [--key=<key>] \"<pdf>\" [<languages, e.g. dan+eng>]"
pdf=$1 given=$1
langs=${2:-eng}
printf '%s' "$langs" | grep -Eq '^[a-z_]+(\+[a-z_]+)*$' || die "languages must be Tesseract codes joined by +, e.g. dan+eng"

root=$(git -C "$PWD" rev-parse --show-toplevel 2>/dev/null) || die "not inside a git repo; run from a wiki."
abs=
case "$pdf" in /*|"~/"*|[A-Za-z]:[/\\]*) abs=1 ;; esac
if [ -n "$key" ]; then
  printf '%s' "$key" | grep -Eq '^[a-z0-9][a-z0-9-]*$' || die "invalid instance key '$key'"
  [ -f "$root/.claude/sources/instances/$key.md" ] || die "no instance '$key' in this wiki."
  [ -z "$abs" ] || die "with --key the pdf is a path below the key's cache folder, not an absolute path."
fi
if [ -z "$abs" ]; then
  rel=${pdf//\\//}
  while [[ $rel == ./* ]]; do rel=${rel#./}; done
  where=wiki
  [ -z "$key" ] || where="cache folder of $key"
  case "/$rel/" in //|*/./*|*/../*) die "the pdf must be a path below the $where, without '.' or '..' segments." ;; esac
  if [ -n "$key" ]; then pdf="$HOME/.cache/wiki-sources/${root##*/}/$key/$rel"
  else pdf="$root/$rel"; fi
fi
[ -f "$pdf" ] || die "no such file: $given${key:+ (below the cache folder of $key)}"

command -v ocrmypdf >/dev/null 2>&1 || die "ocrmypdf not installed (Linux: sudo apt install ocrmypdf and the Tesseract language packs, e.g. tesseract-ocr-dan). On Windows, read the pages as images instead."

name=$(basename "$pdf")
name=${name%.*}
out_dir="$root/raw/ocr"
mkdir -p "$out_dir" || die "cannot create $out_dir"
sidecar="$out_dir/$name.txt"

tmp=$(mktemp "${TMPDIR:-/tmp}/ocr.XXXXXX.pdf") || die "cannot create temp file"
trap 'rm -f "$tmp"' EXIT

# --skip-text leaves pages that already have text alone.
ocrmypdf --quiet -l "$langs" --skip-text --sidecar "$sidecar" "$pdf" "$tmp" ||
  die "ocrmypdf failed on $pdf"

printf 'ocr: wrote %s\n' "$sidecar"
