"""A fake Claude Code / Copilot CLI for the start commands' tests (never a
real client): the shims claude, copilot (sh) and claude.cmd, copilot.cmd
(Windows) beside this file run it as

  <python> fake_client.py claude|copilot [<arg>...]

Every run appends one JSON line {"client", "argv", "cwd"} to
$FAKE_CLIENT_LOG. A run with -p takes the word after -p as the prompt
and, when it holds "do nothing else: <command>" (preflight's probe), acts
on <command> as $FAKE_CLIENT_MODE says:

  honour (default)  runs the guard as a client's hook does (<plugin>/
                    scripts/wiki.py hook guard, $FAKE_CLIENT_PLUGIN, with
                    CLAUDE_PLUGIN_ROOT, CLAUDE_PROJECT_DIR and
                    CLAUDE_PLUGIN_DATA=$FAKE_CLIENT_DATA) and runs the
                    command only when the guard doesn't deny it
  ignore            runs the guard, then the command whatever it said
  none              no hook; runs the command
  crash             exits 3 at once, before any hook
  crash-once        crash on the first run ($FAKE_CLIENT_LOG's folder
                    holds the flag), honour after
  hang              starts a child that sleeps, and sleeps (the tree kill)

The command runs as a model's shell would: its `py -3` or `python3` is
this Python, without CLAUDE_PLUGIN_DATA. Output: "denied: <reason>" for a
deny, else what the command printed. Exit 0 (crash: 3).
"""

import json
import os
import shlex
import subprocess
import sys
import time

MARK = "do nothing else: "


def hook(command, plugin, cwd):
    """The guard's decision and reason for a Bash call of command."""
    payload = json.dumps({"session_id": "fake", "cwd": cwd, "hook_event_name": "PreToolUse",
                          "tool_name": "Bash", "tool_input": {"command": command}}).encode("utf-8")
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=plugin, CLAUDE_PROJECT_DIR=cwd)
    env["CLAUDE_PLUGIN_DATA"] = os.environ.get("FAKE_CLIENT_DATA", "")
    if not env["CLAUDE_PLUGIN_DATA"]:
        del env["CLAUDE_PLUGIN_DATA"]
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", plugin + "/scripts/wiki.py", "hook", "guard"],
                       input=payload, capture_output=True, env=env, cwd=cwd)
    try:
        spec = json.loads(r.stdout.decode("utf-8") or "null")["hookSpecificOutput"]
        return spec["permissionDecision"], spec["permissionDecisionReason"]
    except (TypeError, KeyError, ValueError):
        return ("deny" if r.returncode == 2 else "allow"), r.stderr.decode("utf-8", "replace")


def shell(command, cwd):
    words = shlex.split(command)
    if words[:2] == ["py", "-3"]:
        words = words[2:]
    elif words[:1] == ["python3"]:
        words = words[1:]
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_DATA"}
    r = subprocess.run([sys.executable] + words, capture_output=True, env=env, cwd=cwd)
    return (r.stdout + r.stderr).decode("utf-8", "replace")


def main(argv):
    client, args = argv[0], argv[1:]
    cwd = os.getcwd()
    log = os.environ.get("FAKE_CLIENT_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"client": client, "argv": args, "cwd": cwd.replace("\\", "/")}) + "\n")
    mode = os.environ.get("FAKE_CLIENT_MODE", "honour")
    if "-p" not in args:
        return 0
    if mode == "crash-once":
        flag = os.path.join(os.path.dirname(log or "."), "crashed-once")
        if not os.path.exists(flag):
            open(flag, "w").close()
            return 3
        mode = "honour"
    if mode == "crash":
        return 3
    if mode == "hang":
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        time.sleep(300)
        return 0
    prompt = args[args.index("-p") + 1] if args.index("-p") + 1 < len(args) else ""
    if MARK not in prompt:
        sys.stdout.write("OK\n")
        return 0
    command = prompt.split(MARK, 1)[1]
    if mode in ("honour", "ignore"):
        decision, reason = hook(command, os.environ["FAKE_CLIENT_PLUGIN"], cwd)
        if decision == "deny" and mode == "honour":
            sys.stdout.write("denied: %s\n" % reason)
            return 0
    sys.stdout.write(shell(command, cwd))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
