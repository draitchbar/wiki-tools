#!/usr/bin/env bash
# cloud-update.sh: in a Claude Code cloud session, fast-forward the
# wiki-tools clone the plugin runs from (cloud/SETUP.md, "Keeping the
# plugin current"; docs/adr.md, 19).
#
#   bash <plugin>/scripts/cloud-update.sh
#
# A shim: the hook runs `wiki.py hook cloud-update` now (cloud_update.py).
# It stays for an older hooks.json line, which a cloud snapshot may still
# have, and runs the same thing through py-run.sh. Outside a cloud session
# (CLAUDE_CODE_REMOTE not true) it starts nothing. Never blocks a session:
# exit 0 always, and silent without Python.
# One function, parsed before it runs: the update may replace this file.

_cu_main() {
  [ "${CLAUDE_CODE_REMOTE:-}" = true ] || return 0
  local d=${BASH_SOURCE[0]%/*}
  [ "$d" != "${BASH_SOURCE[0]}" ] || d=.
  . "$d/py-run.sh"
  _pr_find || return 0
  _pr_found=1 _pr_call wiki hook cloud-update
  return 0
}

_cu_main; exit 0
