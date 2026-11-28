#!/usr/bin/env bash
# sources.sh: read-only view of a wiki's sources for the wiki skills.
#
#   bash <plugin>/scripts/sources.sh list
#   bash <plugin>/scripts/sources.sh show <key>
#   bash <plugin>/scripts/sources.sh due
#   bash <plugin>/scripts/sources.sh catalog
#   bash <plugin>/scripts/sources.sh contract <type>
#   bash <plugin>/scripts/sources.sh settings [<type>... [--key <key>]]
#   bash <plugin>/scripts/sources.sh check-settings
#   bash <plugin>/scripts/sources.sh reader-check <key> [--reader <name>]
#
# list      the wiki's instances: key, type, standard/local, platform, state
# show      one instance: checks, its instance file and its type's contract
#           (for an instance that names its reader plugin, also that
#           plugin, as reader-check checks it: `reader plugin: <name> ok
#           (<root>)`, or after the usual output `sources: reader plugin:
#           <message>` and exit 1)
# due       what /wiki:ingest all ingests: sources last checked before today,
#           oldest first; the others under Not due or Skipped, with why
# catalog   every source type this wiki can use (standard and local)
# contract  one type's SOURCE.md
# settings  the permission rules (allow, deny) for the given types, or for
#           all instances. Cache rules (~/.cache/wiki-sources/...) are
#           narrowed to <wiki>/<key>/ per instance, or for --key <key>.
# check-settings  .claude/settings.json: well-formed JSON, the rules the
#           instances need, duplicates, rules in both allow and deny,
#           stale allow rules (source scripts and MCP tools no instance
#           uses) and broad cache rules. Exit 1 on a problem other than
#           the last two, which are only reported.
# reader-check  the reader plugin the instance names (its reader_plugin),
#           or the one --reader <name> names (a line says so when the
#           instance names another), found by name beside this plugin's
#           own folder: <top>/plugins/<name> in a clone (<top>/plugins/wiki);
#           <marketplace>/<name>/<version> in a plugin cache
#           (<cache>/<marketplace>/wiki/<version>), the same version or the
#           only one. It is one the instance's type takes: its READER.md
#           serves the type in the contract's reader_interface, its
#           plugin.json names the plugin; in a cloud session with
#           CLAUDE_CODE_PLUGIN_DIRS set, its folder is one of that
#           variable's. `reader ok` and the root it used, or exit 1. `due`
#           skips an instance whose reader plugin fails this check.
#
# Run it from inside a wiki (any directory of its git repo). Writes nothing.
#
# The work is in sources.py (docs/adr.md, 4); this launcher only
# runs it. The plugin folder goes over as bash spells it (/c/... in Git
# Bash), so messages and filled-in contracts read as before; Python opens
# files through its native form. No program starts but Python (the plugin
# folder costs one subshell).

d=${BASH_SOURCE[0]%/*}
[ "$d" != "${BASH_SOURCE[0]}" ] || d=.
. "$d/py-run.sh"
_pr_call sources --plugin "$(cd "$d/.." && pwd)" "$@"
exit $?
