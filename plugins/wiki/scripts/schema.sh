#!/usr/bin/env bash
# schema.sh: print one part of the session context (schema/<name>.md of
# this plugin) as `wiki.py hook session-start <name>` prints it: one JSON
# object with the text under both clients' keys (session_start.py).
#
#   bash <plugin>/scripts/schema.sh wiki-conventions|wiki-layout
#
# A shim: the hooks run `wiki.py hook session-start <name>` now. It stays
# for an older hooks.json line, which a cloud snapshot may still have
# (docs/adr.md, 19), and runs the same thing through py-run.sh; Claude
# Code reads the JSON's hookSpecificOutput as it read the plain text.
# Read-only.

case "${1:-}" in
  wiki-conventions|wiki-layout) ;;
  *) printf 'schema: usage: schema.sh wiki-conventions|wiki-layout\n' >&2; exit 1 ;;
esac
d=${BASH_SOURCE[0]%/*}
[ "$d" != "${BASH_SOURCE[0]}" ] || d=.
. "$d/py-run.sh"
_pr_label=schema _pr_call wiki hook session-start "$1"
exit $?
