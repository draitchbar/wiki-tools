# py-launch.sh: a tombstone, kept for good (docs/adr.md, 19). It was the
# guard hook's launcher before phase 1b; a cloud environment's snapshot
# older than that still runs it through its old guard line, sourced
# (bash) or executed (sh):
#
#   if [ -n "$BASH_VERSION" ]; then . "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" guard;
#   else exec bash "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" guard; fi
#
# Without this file that line exits 1 or 127, which lets the call run. So
# it refuses every call: exit 2, a block. Either way the exit is the hook
# shell's own (sourced, `exit` leaves the shell that sourced it; nothing
# follows it on the line), so every path ends in exit 2.
printf '%s\n' "wiki guard: this cloud environment's snapshot is too old; rebuild it (the plugin's cloud/SETUP.md). Refusing (fail closed)." >&2
exit 2
