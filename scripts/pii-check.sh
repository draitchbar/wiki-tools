#!/usr/bin/env bash
# pii-check.sh: find personal data in commits, a tree or a text before it
# reaches the public repo. Usage and rules: pii_check.py beside this file;
# docs/dev/development.md, "Personal data".
#
# Repo tooling, not part of the plugin: the wikis never run it, and it finds
# Python itself. The first of python, python3 and `py -3` that is 3.11 or
# later runs pii_check.py with -I -S -X utf8 (UTF-8 for the denylist on
# Windows). None, or only older ones: exit 2, so the pre-push hook blocks
# rather than let a push through unchecked. Under Git Bash the script's path
# is native (pwd -W) and MSYS2_ARG_CONV_EXCL='*' keeps the arguments as
# written.

here=$(cd "$(dirname "$0")" && { pwd -W 2>/dev/null || pwd; })
probe='import sys; print(("ok " if sys.version_info >= (3, 11) else "old ") + sys.executable.replace(chr(92), "/"))'
py=
for c in python python3 "py -3"; do
  # shellcheck disable=SC2086 # "py -3" is two words
  out=$($c -I -S -c "$probe" 2>/dev/null </dev/null) || continue
  out=${out%$'\r'}
  case $out in "ok "?*) ;; *) continue ;; esac
  [ -f "${out#ok }" ] && [ -x "${out#ok }" ] && { py=${out#ok }; break; }
done
[ -n "$py" ] || {
  echo 'pii-check: no Python 3.11 or later found (tried python, python3, py -3)' >&2
  exit 2
}
MSYS2_ARG_CONV_EXCL='*' exec "$py" -I -S -X utf8 "$here/pii_check.py" "$@"
