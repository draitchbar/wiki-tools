# py-launch.sh: run one of this plugin's Python hooks, failing closed.
# Claude Code runs a hook command with sh. Where sh is bash (Git Bash on
# Windows), the command sources this file, so no second bash starts; where
# it isn't (dash on Debian/Ubuntu, whose "." ignores arguments), it runs it
# with bash, which costs ~2 ms on Linux:
#
#   if [ -n "$BASH_VERSION" ]; then . "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" <name>;
#   else exec bash "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" <name>; fi
#
# runs <this folder>/<name>.py on the hook's stdin and exits with its code.
# Exit 0 is the script's decision (the guard's allow, or its JSON deny or
# ask on stdout), 2 a block; any other exit becomes a block: Python exits
# 1 on an error before the script's own handler runs, and bash 126/127 when
# it can't start the program.
#
# The interpreter: the path cached in $CLAUDE_PLUGIN_DATA/python-3.11, if it
# is absolute, executable and named python*. Otherwise python, python3 and
# `py -3`, in that order, are asked for their version and sys.executable;
# the first 3.11 or later is cached and used. The probe rejects the Windows
# Store alias (it doesn't run) and turns `py -3` into a real path. The
# floor, _pl_floor, names the cache file: a cache written before the floor
# rose (the old `python`) is never read, so an older Python is never run
# without a probe. guard.py checks its own version too. Without
# CLAUDE_PLUGIN_DATA nothing is cached and every call probes (slow, safe).
# The cache is under ~/.claude/plugins/, which the guard protects: a cache
# pointing at a program that exits 0 would let every call through.
#
# WIKI_HOOK_TIMING=1 appends "<script> <ms> rc=<code> <interpreter>
# <plugin scripts folder>" to $CLAUDE_PLUGIN_DATA/hook-timing.log.
#
# Builtins only on the fast path: every process start costs ~30-50 ms in
# Git Bash.

_pl_block() {
  printf 'wiki guard: %s; refusing (fail closed).\n' "$1" >&2
  exit 2
}

case "${1:-}" in
  ''|*[!a-z_]*) _pl_block "py-launch.sh: bad script name '${1:-}'" ;;
esac
_pl_dir=${BASH_SOURCE[0]%/*}
[ "$_pl_dir" != "${BASH_SOURCE[0]}" ] || _pl_dir=.
[ -f "$_pl_dir/$1.py" ] || _pl_block "py-launch.sh: no script $_pl_dir/$1.py"

# _pl_ok PATH: an absolute path to an executable named python*.
_pl_ok() {
  case "$1" in /*|[A-Za-z]:/*) ;; *) return 1 ;; esac
  case "${1##*/}" in python*|Python*) ;; *) return 1 ;; esac
  [ -f "$1" ] && [ -x "$1" ]
}

# The Python floor: the cache's name, the probe and the message (py-run.sh
# has the same; a test checks it).
_pl_floor=3.11
_pl_cache=${CLAUDE_PLUGIN_DATA:+$CLAUDE_PLUGIN_DATA/python-$_pl_floor}
_pl_py=
if [ -n "$_pl_cache" ] && [ -f "$_pl_cache" ]; then
  IFS= read -r _pl_py < "$_pl_cache" || true
  _pl_py=${_pl_py%$'\r'}
  _pl_ok "$_pl_py" || _pl_py=
fi

if [ -z "$_pl_py" ]; then
  # Slow path: one run per candidate. Forward slashes, so Git Bash can test
  # a Windows path with -x.
  _pl_probe='import sys; print(("ok " if sys.version_info >= ('"${_pl_floor/./, }"') else "old ") + sys.executable.replace(chr(92), "/"))'
  # python before python3: on Windows python3 is usually the Store alias,
  # whose failed run costs ~300 ms; on Linux a missing python costs ~nothing.
  for _pl_c in python python3 "py -3"; do
    # shellcheck disable=SC2086 # "py -3" is two words
    _pl_out=$($_pl_c -I -S -c "$_pl_probe" 2>/dev/null </dev/null) || continue
    _pl_out=${_pl_out%$'\r'}
    case "$_pl_out" in "ok "*) ;; *) continue ;; esac
    _pl_ok "${_pl_out#ok }" || continue
    _pl_py=${_pl_out#ok }
    break
  done
  [ -n "$_pl_py" ] || _pl_block "no Python $_pl_floor or later found (tried python, python3, py -3). Install it (Windows: from python.org, and turn off the python3 App execution alias), then start Claude again"
  if [ -n "$_pl_cache" ]; then
    { mkdir -p "$CLAUDE_PLUGIN_DATA" &&
      printf '%s\n' "$_pl_py" > "$_pl_cache.$$" &&
      mv -f "$_pl_cache.$$" "$_pl_cache"; } 2>/dev/null || rm -f "$_pl_cache.$$" 2>/dev/null
  fi
fi

_pl_t0=${EPOCHREALTIME//[!0-9]/}
"$_pl_py" -I -S -X utf8 "$_pl_dir/$1.py"
_pl_rc=$?
if [ "${WIKI_HOOK_TIMING:-}" = 1 ] && [ -n "${CLAUDE_PLUGIN_DATA:-}" ]; then
  _pl_t1=${EPOCHREALTIME//[!0-9]/}
  printf '%s %d rc=%d %s %s\n' "$1" $(((_pl_t1 - _pl_t0) / 1000)) "$_pl_rc" "$_pl_py" "$_pl_dir" \
    >> "$CLAUDE_PLUGIN_DATA/hook-timing.log" 2>/dev/null
fi
case "$_pl_rc" in
  0|2) exit "$_pl_rc" ;;
  *) _pl_block "$1.py failed (exit $_pl_rc)" ;;
esac
