#!/usr/bin/env bash
# schema.sh: print one file of the shared wiki schema (schema/<name>.md of
# this plugin), with ${CLAUDE_PLUGIN_ROOT} filled in.
#
#   bash <plugin>/scripts/schema.sh wiki-conventions|wiki-layout
#
# A shim: the hooks run `wiki.py hook session-start <name>` now
# (session_start.py). It stays for an older hooks.json line, which a cloud
# snapshot may still have (docs/adr.md, 19), and runs the same thing as
# `wiki.py hook session-start <name>` through py-run.sh. The plugin path
# filled in is Python's spelling (C:/... on Windows). Read-only.
#
# Environment (for tests only): WIKI_SCHEMA_ROOT replaces the plugin path
# that is filled in.

case "${1:-}" in
  wiki-conventions|wiki-layout) ;;
  *) printf 'schema: usage: schema.sh wiki-conventions|wiki-layout\n' >&2; exit 1 ;;
esac
d=${BASH_SOURCE[0]%/*}
[ "$d" != "${BASH_SOURCE[0]}" ] || d=.
. "$d/py-run.sh"
_pr_label=schema _pr_call wiki hook session-start "$1"
exit $?
