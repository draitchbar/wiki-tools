#!/usr/bin/env bash
# decode-download.sh: turn a base64 download (e.g. Google Drive's
# download_file_content) into a file in the wiki's source cache.
#
#   bash <plugin>/scripts/decode-download.sh [--raw] <key> "<input file>" "<path below the folder>"
#
# With --raw, <input file> is already the file itself (Claude Code saves a
# reader's binary download as raw bytes, e.g. tool-results/*.bin) and is
# copied unchanged; nothing is decoded. Without it, the input is base64.
# There is no guessing: a raw text file can be valid base64.
#
# A relative <input file> is a path below the wiki's top folder or, if no
# such file is there, below the key's cache folder
# (~/.cache/wiki-sources/<wiki>/<key>/); `.` and `..` segments are refused,
# a leading ./ is dropped. An absolute one is taken as it is; on Windows
# pass it as `pwd -W` prints it, not as a Git Bash mount path (/tmp/...).
#
# <input file> is either a file of plain base64 (written with Write), or a
# tool result Claude Code saved to disk because it was too large (JSON with
# a "content" field, possibly nested and escaped). The decoded file goes to
# ~/.cache/wiki-sources/<wiki>/<key>/<path below the folder>, never anywhere
# else, and is overwritten if it exists.
#
# Run it from inside a wiki (any directory of its git repo).

set -u
#
# The work is in decode_download.py (docs/adr.md, 4); this shim only runs
# it, as `wiki.py decode-download` through py-run.sh.

d=${BASH_SOURCE[0]%/*}
[ "$d" != "${BASH_SOURCE[0]}" ] || d=.
. "$d/py-run.sh"
_pr_label=decode-download _pr_call wiki decode-download "$@"
exit $?
