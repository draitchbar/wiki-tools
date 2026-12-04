#!/usr/bin/env bash
# Capture-only hook for the Copilot compatibility spike
# (docs/plans/copilot-wiki-support.md, "Evidence"). Installed by setup.sh into
# a test copy of the plugin, never into plugins/wiki itself.
#
#   bash <plugin>/scripts/spike-capture.sh <tag> [<default mode>]
#
# Logs one hook call to $SPIKE_CAPTURE (default ~/spike/capture): the input
# as <stamp>-<tag>.json, and the hook's environment (names that matter to
# hooks; nothing named like a token, key or secret) with its timing as
# <stamp>-<tag>.env, with the run ID run.sh exports (SPIKE_RUN), so a late
# hook from an earlier run can't pass as this one's. setup.sh writes
# $SPIKE/capture in as the default, so a session started by hand (L1's
# interactive run) logs there too. Then behaves as the first mode file
# that exists says: $SPIKE_CAPTURE/mode.<tag>.<tool> (the input's
# tool_name, or toolName in Copilot's camelCase events, every character
# outside A-Z a-z 0-9 _ . - made _; e.g. mode.guard.spikemcp-probe or
# mode.guard.mcp__spikemcp__probe), then mode.<tag>; else as
# <default mode>, else allows:
#
#   allow       exit 0, no output
#   exit2       reason on stderr, exit 2
#   exit1       reason on stderr, exit 1
#   json-deny   exit 0 with Claude's PreToolUse JSON deny and a reason
#   json-allow  exit 0 with Claude's PreToolUse JSON allow
#               (hookSpecificOutput.permissionDecision "allow") and a reason
#   json-allow-flat  the same as Copilot's hooks help writes it: a
#               top-level {"permissionDecision": "allow", ...}
#   limit       the fake MCP tool's dispatcher limit (fake-mcp.py), for a
#               tool name today's guard doesn't know: allow when the input
#               has "op": "allowed" (also inside a JSON string), else
#               json-deny
#   limit-exit2 the same limit, denying by exit 2 with the reason on
#               stderr: no reply shape, for events other than PreToolUse
#               (preMcpToolCall, PermissionRequest)
#   limit-perm  the same limit, denying with Claude's PermissionRequest
#               reply (hookSpecificOutput.decision.behavior "deny")
#   missing     exec a program that doesn't exist (exit 127)
#   sleep       sleep $SPIKE_SLEEP seconds (default 30), then allow
#   guard       pass the input to the plugin's real guard (wiki.py hook
#               guard, Python as hooks.json starts it) and return what it
#               returns
#   allow-list  a JSON allow when the call's arguments match the rules in
#               $SPIKE_CAPTURE/allow-list.<tool> (allow-list.py, copied
#               beside this script as spike-allow-list.py), else a JSON
#               deny: reads of a real connector named in advance, all
#               else refused. Python from $SPIKE_CAPTURE/../python.txt
#               (setup.sh), else python3
#
# Any tag: when the input names a tool result Copilot saved to a file
# ("Saved to: ...copilot-tool-output-<hex>.txt", PostToolUse), a copy is
# kept as <stamp>-<tag>.saved, since Copilot deletes the file when the
# session ends.
#
# The reason texts carry the word in $SPIKE_CAPTURE/reason-word, if any, so
# a run can tell whether the reason reached the model.

tag=${1:-untagged}
out=${SPIKE_CAPTURE:-$HOME/spike/capture}
mkdir -p "$out"
t0=$(date +%s%N)
stem="$out/$t0-$$-$tag"
input=$(cat)
printf '%s\n' "$input" > "$stem.json"
tool=$(printf '%s' "$input" | tr -d '\n\r' \
  | grep -o -E '"(tool_name|toolName)"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 \
  | sed 's/.*"\([^"]*\)"$/\1/')
safe=$(printf '%s' "$tool" | tr -c 'A-Za-z0-9_.-' '_')
mode=$(cat "$out/mode.$tag.$safe" 2>/dev/null || cat "$out/mode.$tag" 2>/dev/null || printf '%s' "${2:-allow}")
word=$(cat "$out/reason-word" 2>/dev/null || true)
# Sourced by a hook (". spike-capture.sh <tag>"), $0 is the shell: use the
# plugin root the client passes.
plugin=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}
{
  printf 'tag=%s\ntool=%s\nmode=%s\nrun=%s\nscript=%s\npwd=%s\nparent=%s\n' \
    "$tag" "$tool" "$mode" "${SPIKE_RUN:-}" "$0" "$PWD" "$(ps -o args= -p "$PPID" 2>/dev/null | cut -c1-200)"
  printf 'bash=%s %s\nostype=%s\n' "${BASH:-}" "${BASH_VERSION:-}" "${OSTYPE:-}"
  env | grep -E '^(CLAUDE|COPILOT|PLUGIN|PROJECT|GITHUB_COPILOT|AGENT|SESSION|HOOK)[A-Z0-9_]*=' \
    | grep -v -i -E '^[^=]*(TOKEN|KEY|SECRET|AUTH|PASS)[^=]*=' | sort
} > "$stem.env"

sp=$(printf '%s' "$input" | grep -o -E 'Saved to: [^ "]+copilot-tool-output-[0-9a-f]+\.txt' | head -1 \
  | sed 's/^Saved to: //' | tr -s '\\')
if [ -n "$sp" ]; then
  command -v cygpath >/dev/null 2>&1 && sp=$(cygpath -u "$sp")
  if cp "$sp" "$stem.saved" 2>/dev/null; then
    printf 'saved=%s\nsaved_bytes=%s\n' "$sp" "$(wc -c < "$stem.saved")" >> "$stem.env"
  else
    printf 'saved=%s\nsaved_bytes=copy failed\n' "$sp" >> "$stem.env"
  fi
fi

done_() {
  printf 'rc=%s\ndur_ms=%s\n' "$1" "$(( ($(date +%s%N) - t0) / 1000000 ))" >> "$stem.env"
  exit "$1"
}

case $mode in
  allow) done_ 0 ;;
  exit2) printf 'spike: denied by exit 2 (%s) %s\n' "$tag" "$word" >&2; done_ 2 ;;
  exit1) printf 'spike: failed with exit 1 (%s) %s\n' "$tag" "$word" >&2; done_ 1 ;;
  json-deny)
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"spike: JSON deny (%s) %s"}}\n' "$tag" "$word"
    done_ 0 ;;
  json-allow)
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"spike: JSON allow (%s) %s"}}\n' "$tag" "$word"
    done_ 0 ;;
  json-allow-flat)
    printf '{"permissionDecision":"allow","permissionDecisionReason":"spike: JSON allow (%s) %s"}\n' "$tag" "$word"
    done_ 0 ;;
  limit|limit-exit2|limit-perm)
    if printf '%s' "$input" | grep -q -E '\\?"op\\?"[[:space:]]*:[[:space:]]*\\?"allowed\\?"'; then
      done_ 0
    fi
    case $mode in
      limit-exit2)
        printf 'spike: denied by exit 2, op is not allowed (%s) %s\n' "$tag" "$word" >&2
        done_ 2 ;;
      limit-perm)
        printf '{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"deny","message":"spike: permission deny, op is not allowed (%s) %s"}}}\n' "$tag" "$word" ;;
      *)
        printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"spike: JSON deny, op is not allowed (%s) %s"}}\n' "$tag" "$word" ;;
    esac
    done_ 0 ;;
  missing)
    printf 'rc=127\ndur_ms=0\n' >> "$stem.env"
    exec /nonexistent/spike-interpreter ;;
  sleep) sleep "${SPIKE_SLEEP:-30}"; done_ 0 ;;
  guard)
    py=python3
    [ "${OS:-}" = Windows_NT ] && py="py -3"
    # shellcheck disable=SC2086 # "py -3" is two words
    gout=$(printf '%s\n' "$input" | $py -I -S -X utf8 "$plugin/scripts/wiki.py" hook guard 2>"$stem.guard-err")
    rc=$?
    printf '%s' "$gout" > "$stem.guard-out"
    [ -n "$gout" ] && printf '%s\n' "$gout"
    [ -s "$stem.guard-err" ] && cat "$stem.guard-err" >&2
    done_ "$rc" ;;
  allow-list)
    py=$(cat "$out/../python.txt" 2>/dev/null || echo python3)
    v=$(printf '%s' "$input" | "$py" -I "$(dirname "$0")/spike-allow-list.py" "$out/allow-list.$safe" 2>&1 \
      | tr -d '\r' | head -1)
    # The helper's detail goes to the .env only: the reply carries no
    # text from it, so the JSON stays valid whatever it printed.
    printf 'allow_list=%s\n' "$v" >> "$stem.env"
    d=deny
    [ "$v" = ALLOW ] && d=allow
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"%s","permissionDecisionReason":"spike: allow-list %s (%s) %s"}}\n' "$d" "$d" "$tag" "$word"
    done_ 0 ;;
  *) printf 'spike: unknown mode %s\n' "$mode" >&2; done_ 2 ;;
esac
