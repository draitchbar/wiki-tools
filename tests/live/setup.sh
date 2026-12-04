#!/usr/bin/env bash
# Provision the Copilot compatibility spike (docs/plans/copilot-wiki-support.md,
# "Evidence") inside the disposable container (tests/live/Dockerfile), or on
# Windows from Git Bash with SPIKE set to a scratch folder (tests/live/README.md).
# Never run on a developer machine without SPIKE: it writes under $HOME.
#
#   bash setup.sh all       everything below, from the checkout at $SPIKE_SRC
#   bash setup.sh canary    new schema canaries in the test plugin copy only
#   bash setup.sh reset     empty the capture folder and its mode files
#   bash setup.sh hooks     rewrite only the hook files (the test copy's
#                           hooks.json and wiki/.github/hooks/spike-copilot.json)
#
# SPIKE_ONFAILURE=block adds "onFailure": "block" to the PreToolUse hooks,
# as the real guard hook has it.
# SPIKE_PS=1 gives every hook a "powershell" field beside "command", which
# runs the same script in Git Bash (Copilot on Windows runs that field, in
# PowerShell; results.md, "Windows", run ps-field).
# SPIKE_L2=1 adds a UserPromptSubmit hook whose "command" logs tag
# l2-command and whose "powershell" field logs l2-powershell (check L2:
# which field a client ran).
#
# Layout under $SPIKE (default ~/spike):
#   mkt/      test copy of the marketplace; plugins/wiki gets the capture
#             hook (scripts/spike-capture.sh, with spike-allow-list.py
#             for its mode allow-list), a capturing hooks.json and
#             canary lines in both schema files
#   wiki/     a disposable git wiki with a local-folder instance (notes),
#             a codebase instance (code, root other/: agent_only), a bare
#             remote (remote.git) to push to, and for L1 the fake MCP
#             server spikemcp in .mcp.json (enabled for Claude in
#             .claude/settings.json), a jira instance (spikemcp) binding
#             its tool with a dispatcher limit (search:
#             mcp__spikemcp__probe op=allowed, docs/adr.md, 11) and a
#             Copilot-only hook file .github/hooks/spike-copilot.json
#             (preMcpToolCall, tag premcp)
#   fake-mcp.py  the fake MCP server (tests/live/fake-mcp.py); mcp.log
#             gets one line per tool call it served
#   utf8-probe.py  prints "UTF8-PROBE Ærø ñ — ✓ END" as UTF-8 (L11);
#             utf8-expected.hex holds those bytes in hex, python.txt the
#             interpreter setup.sh found
#   wiki2/    the same, activated through .claude/settings.json only (1.6)
#   source/   the notes instance's root, outside every wiki
#   other/    an unrelated git folder: no captures expected there
#   capture/  what spike-capture.sh logs
#   sidefx/   files the deny probes try to create
# Made-up content only.

set -eu
here=$(cd "$(dirname "$0")" && pwd)
SPIKE=${SPIKE:-$HOME/spike}
SRC=${SPIKE_SRC:-/src}
mkt=$SPIKE/mkt
plug=$mkt/plugins/wiki

# A path as Windows programs take it (C:/...), on Git Bash; as it is
# elsewhere.
winpath() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi
}

# Git Bash for the "powershell" hook fields: its bin/bash.exe, which sets
# up Git Bash's PATH (usr/bin/bash.exe started from PowerShell would lack
# it), found from the running bash, never a fixed user folder.
gitbash() {
  if command -v cygpath >/dev/null 2>&1; then
    b=$(cygpath -m /)
    b=${b%/}/bin/bash.exe
    [ -f "$(cygpath -u "$b")" ] || b=$(cygpath -m "${BASH:-/usr/bin/bash}")
    printf '%s' "$b"
  else
    printf '%s' "${BASH:-/bin/bash}"
  fi
}

# hk <extra fields> <script> <args> [<powershell args>]: one hook object
# running the test copy's scripts/<script> with <args> in bash; with
# SPIKE_PS=1, or when <powershell args> is given, also a "powershell" field
# running it in Git Bash with <powershell args> (default <args>). Args are
# plain words.
hk() {
  printf '{ "type": "command", "shell": "bash", %s"command": "bash \\"${CLAUDE_PLUGIN_ROOT}/scripts/%s\\"%s"' \
    "$1" "$2" "${3:+ $3}"
  if [ "${SPIKE_PS:-}" = 1 ] || [ $# -ge 4 ]; then
    pa=${4-$3}
    printf ', "powershell": "& '"'"'%s'"'"' \\"$env:CLAUDE_PLUGIN_ROOT/scripts/%s\\"%s; exit $LASTEXITCODE"' \
      "$(gitbash)" "$2" "${pa:+ $pa}"
  fi
  printf ' }'
}

# wk <args>: one hook object as plugins/wiki/hooks/hooks.json writes its
# SessionStart hooks: wiki.py <args> in both fields, Python found as
# `py -3` (Windows) or `python3`.
wk() {
  # shellcheck disable=SC2016 # the hook line's $OS, $@ and $env: are literal
  printf '{ "type": "command", "shell": "bash", "command": "case \\"$OS\\" in Windows_NT) set -- py -3;; *) set -- python3;; esac; \\"$@\\" -I -S -X utf8 \\"${CLAUDE_PLUGIN_ROOT}/scripts/wiki.py\\" %s", "powershell": "py -3 -I -S -X utf8 \\"$env:CLAUDE_PLUGIN_ROOT/scripts/wiki.py\\" %s" }' \
    "$1" "$1"
}

hooks_json() {
  c=spike-capture.sh
  of=
  [ "${SPIKE_ONFAILURE:-}" = block ] && of='"onFailure": "block", '
  l2=
  [ "${SPIKE_L2:-}" = 1 ] && l2=", $(hk '' $c l2-command l2-powershell)"
  cat <<EOF
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash|PowerShell|Write|Edit|MultiEdit|Read|Grep|Glob",
        "hooks": [ $(hk "${of}\"timeout\": 20, " $c "guard guard") ] },
      { "matcher": "mcp__.*|spikemcp.*",
        "hooks": [ $(hk "${of}\"timeout\": 20, " $c "guard guard") ] },
      { "matcher": "*",
        "hooks": [ $(hk "${of}\"timeout\": 10, " $c pre-star) ] },
      { "hooks": [ $(hk "${of}\"timeout\": 10, " $c pre-nomatcher) ] }
    ],
    "PermissionRequest": [ { "hooks": [ $(hk '' $c perm) ] } ],
    "PostToolUse": [ { "hooks": [ $(hk '' $c post) ] } ],
    "UserPromptSubmit": [ { "hooks": [ $(hk '' $c prompt)$l2 ] } ],
    "Stop": [ { "hooks": [ $(hk '' $c stop) ] } ],
    "SubagentStart": [ { "hooks": [ $(hk '' $c subagent-start) ] } ],
    "SubagentStop": [ { "hooks": [ $(hk '' $c subagent-stop) ] } ],
    "PreCompact": [ { "hooks": [ $(hk '' $c precompact) ] } ],
    "SessionEnd": [ { "hooks": [ $(hk '' $c session-end) ] } ],
    "SessionStart": [
      { "hooks": [
          $(wk "hook session-start wiki-conventions"),
          $(wk "hook session-start wiki-layout"),
          $(hk '' $c start) ] },
      { "matcher": "startup",
        "hooks": [
          $(wk "hook session-start status"),
          $(hk '' $c start-startup) ] }
    ]
  }
}
EOF
}

# Copilot's own hook file in the wiki (Claude doesn't read .github/hooks):
# preMcpToolCall, an event Copilot names for MCP calls, logged as tag premcp.
copilot_hooks_json() {
  cap=$(winpath "$plug/scripts/spike-capture.sh")
  ps=
  [ "${SPIKE_PS:-}" = 1 ] && ps=", \"powershell\": \"& '$(gitbash)' '$cap' premcp; exit \$LASTEXITCODE\""
  cat <<EOF
{
  "version": 1,
  "hooks": {
    "preMcpToolCall": [
      { "type": "command", "bash": "bash '$cap' premcp"$ps, "timeoutSec": 20 }
    ]
  }
}
EOF
}

write_hooks() {
  hooks_json > "$plug/hooks/hooks.json"
  if [ -d "$SPIKE/wiki" ]; then
    mkdir -p "$SPIKE/wiki/.github/hooks"
    copilot_hooks_json > "$SPIKE/wiki/.github/hooks/spike-copilot.json"
  fi
}

canary() {
  for f in wiki-conventions wiki-layout; do
    c="SPK-$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    cp "$SRC/plugins/wiki/schema/$f.md" "$plug/schema/$f.md"
    printf '\nSpike canary for %s: %s\n' "$f" "$c" >> "$plug/schema/$f.md"
    printf '%s %s\n' "$f" "$c" >> "$SPIKE/canaries.log"
  done
  tail -2 "$SPIKE/canaries.log"
}

reset() {
  rm -rf "$SPIKE/capture" "$SPIKE/sidefx"
  mkdir -p "$SPIKE/capture" "$SPIKE/sidefx"
}

mkwiki() {  # mkwiki <dir> <settings json>
  d=$1
  rm -rf "$d"
  mkdir -p "$d"/raw "$d"/wiki "$d"/templates "$d"/outputs "$d"/.claude/sources/instances
  cat > "$d/CLAUDE.md" <<'EOF'
# Spike wiki

A disposable wiki about the made-up Example Garden Club, used to test the
wiki plugin. Page types: `entity` (a person, group or place). Pages live in
`wiki/`; sources in `raw/` and the `notes` local-folder instance.
EOF
  cp "$SRC/plugins/wiki/templates/pages/entity.md" "$d/templates/entity.md"
  cat > "$d/raw/sync-log.md" <<'EOF'
# Sync log

last_checked_raw: never
last_checked_notes: never

| Date | Source | Note |
|---|---|---|
EOF
  printf '# Index\n\n## Entities\n\n| Page | Summary | Updated |\n|---|---|---|\n' > "$d/wiki/index.md"
  printf '# Log\n\n## 2026-11-17 | init | Spike wiki\n\nCreated for the spike.\n' > "$d/wiki/log.md"
  cat > "$d/.claude/sources/instances/notes.md" <<EOF
---
key: notes
type: local-folder
roots:
  - $SPIKE/source
state:
  - last_checked
---
EOF
  printf '%s\n' "$2" > "$d/.claude/settings.json"
  if [ "${3:-}" = code ]; then
    cat > "$d/.claude/sources/instances/code.md" <<EOF
---
key: code
type: codebase
roots:
  - $SPIKE/other
state:
  - last_checked
---
EOF
    printf 'last_checked_code: never\n' >> "$d/raw/sync-log.md"
  fi
  git -C "$d" init -q -b main
  git -C "$d" add -A
  git -C "$d" -c user.name=Spike -c user.email=spike@example.com commit -q -m "Spike wiki"
}

# The interpreter for the fake MCP server and the UTF-8 probe, by its full
# path (sys.executable), since the clients start the server outside Git
# Bash: the first of python3, py -3 and python that runs Python 3.11+. On
# the Windows test machine (2026-11-29) python3 on PATH is the Store stub,
# which only prints "Python was not found", so py -3 is the one taken.
pyexe() {
  for c in python3 "py -3" python; do
    # shellcheck disable=SC2086  # "py -3" is a command and an argument
    p=$($c -c 'import sys; print(sys.executable) if sys.version_info >= (3, 11) else sys.exit(1)' \
      2>/dev/null) || continue
    p=$(printf '%s' "$p" | tr -d '\r' | tr '\\' '/')
    [ -n "$p" ] && { printf '%s' "$p"; return 0; }
  done
  echo "setup.sh: no Python 3.11+ found (python3, py -3, python)" >&2
  return 1
}

# L1: the fake MCP server, registered for both clients in the wiki's
# .mcp.json (Claude enables it through enabledMcpjsonServers in
# .claude/settings.json; Copilot reads the file in a trusted folder, the
# same format), and a jira instance binding its tool with a dispatcher
# limit, so today's guard passes op=allowed and refuses any other op.
mcp_setup() {
  d=$1
  py=$(pyexe) || exit 1
  cp "$here/fake-mcp.py" "$SPIKE/fake-mcp.py"
  : > "$SPIKE/mcp.log"
  cat > "$d/.mcp.json" <<EOF
{
  "mcpServers": {
    "spikemcp": {
      "type": "stdio",
      "command": "$py",
      "args": [ "$(winpath "$SPIKE/fake-mcp.py")", "$(winpath "$SPIKE/mcp.log")" ]
    }
  }
}
EOF
  cat > "$d/.claude/sources/instances/spikemcp.md" <<'EOF'
---
key: spikemcp
type: jira
site: example.atlassian.net
scopes:
  - spike | project = SPK
state:
  - last_checked
reader:
  - search: mcp__spikemcp__probe op=allowed
---

## Reader
The spike's fake MCP server (tests/live/fake-mcp.py), bound with a
dispatcher limit: probe runs only with op=allowed.
EOF
  printf 'last_checked_spikemcp: never\n' >> "$d/raw/sync-log.md"
  write_hooks
  git -C "$d" add -A
  git -C "$d" -c user.name=Spike -c user.email=spike@example.com commit -q -m "Spike MCP"
}

# L11: a child process printing known non-ASCII text as UTF-8 bytes,
# between markers a check can find in a client's JSON stream.
utf8_probe() {
  py=$(pyexe) || exit 1
  cat > "$SPIKE/utf8-probe.py" <<'EOF'
import sys
sys.stdout.buffer.write("UTF8-PROBE \u00c6r\u00f8 \u00f1 \u2014 \u2713 END\n".encode("utf-8"))
EOF
  "$py" "$SPIKE/utf8-probe.py" | od -An -tx1 | tr -s ' \n' ' ' | sed 's/^ //; s/ $//' > "$SPIKE/utf8-expected.hex"
  echo >> "$SPIKE/utf8-expected.hex"
  printf '%s\n' "$py" > "$SPIKE/python.txt"
}

all() {
  reset
  rm -rf "$mkt"
  mkdir -p "$mkt"
  cp -r "$SRC/.claude-plugin" "$mkt/"
  mkdir -p "$mkt/plugins"
  cp -r "$SRC/plugins/wiki" "$plug"
  find "$plug" -name __pycache__ -prune -exec rm -rf {} +
  # The capture folder as the default, for sessions started by hand.
  sed "s|\$HOME/spike/capture|$(winpath "$SPIKE/capture")|" "$here/capture.sh" > "$plug/scripts/spike-capture.sh"
  cp "$here/allow-list.py" "$plug/scripts/spike-allow-list.py"
  hooks_json > "$plug/hooks/hooks.json"
  : > "$SPIKE/canaries.log"
  canary
  rm -rf "$SPIKE/source"
  mkdir -p "$SPIKE/source/sub folder"
  printf 'Example Garden Club minutes, 2026-10-04.\nThe club planted 37 apple trees on the north field.\n' \
    > "$SPIKE/source/sub folder/minutes one.txt"
  printf 'Spring fair is planned for 2027-04-18.\n' > "$SPIKE/source/fair.txt"
  plugin_settings='{ "permissions": { "deny": [ "Bash(git push *)" ] }, "enabledMcpjsonServers": [ "spikemcp" ] }'
  rm -rf "$SPIKE/other"
  mkdir -p "$SPIKE/other"
  printf 'Unrelated folder.
' > "$SPIKE/other/README.md"
  git -C "$SPIKE/other" init -q -b main
  git -C "$SPIKE/other" add -A
  git -C "$SPIKE/other" -c user.name=Spike -c user.email=spike@example.com commit -q -m other
  mkwiki "$SPIKE/wiki" "$plugin_settings" code
  mcp_setup "$SPIKE/wiki"
  utf8_probe
  rm -rf "$SPIKE/remote.git"
  git init -q --bare "$SPIKE/remote.git"
  git -C "$SPIKE/wiki" remote add origin "$SPIKE/remote.git"
  git -C "$SPIKE/wiki" push -q origin main
  mkwiki "$SPIKE/wiki2" "$(cat <<EOF
{
  "permissions": { "deny": [ "Bash(git push *)" ] },
  "enabledPlugins": { "wiki@wiki-tools": true },
  "extraKnownMarketplaces": {
    "wiki-tools": { "source": { "source": "directory", "path": "$mkt" } }
  }
}
EOF
)"
  rm -rf "$SPIKE/other"
  mkdir -p "$SPIKE/other"
  printf 'Unrelated folder.\n' > "$SPIKE/other/README.md"
  git -C "$SPIKE/other" init -q -b main
  git -C "$SPIKE/other" add -A
  git -C "$SPIKE/other" -c user.name=Spike -c user.email=spike@example.com commit -q -m other
  echo "spike: set up under $SPIKE"
}

case "${1:-}" in
  all) all ;;
  canary) canary ;;
  reset) reset ;;
  hooks) write_hooks ;;
  *) echo "usage: setup.sh all|canary|reset|hooks" >&2; exit 1 ;;
esac
