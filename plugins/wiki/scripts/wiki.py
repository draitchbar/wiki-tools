"""wiki.py: the wiki plugin's one entry point (docs/adr.md, 4).

  <py> -I -S -X utf8 <plugin>/scripts/wiki.py [--] <command> [<arg>...]
  <py> -I -S -X utf8 <plugin>/scripts/wiki.py -h

<py> is `py -3` on Windows, `python3` elsewhere. Commands:

  sources, lint, wiki-check, save, file-snapshot, sync-status
                      the module's main(argv), in-process, argv unchanged
                      (a shim's `--plugin <dir>` passes through)
  decode-download, ocr
                      their .sh, through run-wrapper.sh
  install-source-file instances/<key>.md | types/<type>/<file> [<file>]
                      the user's installer, in-process
                      (install_source.main(["terminal", ...]), no bash):
                      the content from <file>, else stdin; the prompt
                      answered from stdin with <file>, else the terminal
  run <type> <wrapper> [<arg>...]
                      a wrapper the type's contract lists in `scripts:`
                      (standard or local type); a .sh through
                      run-wrapper.sh, a .py as `<this Python> -I -S -X utf8
                      <wrapper>`, never imported
  guard-canary [<nonce>]
                      prints "no guard ran in this session", exit 1: the
                      guard refuses every call of it, so the command runs
                      only where no guard did; with a nonce it first
                      leaves a marker file canary-ran-<nonce> in each
                      existing folder canary_dirs() names, for the start
                      command's probe (errors ignored)
  preflight claude|copilot [<client arg>...]
                      the start commands' checks before a session
                      (preflight.main; the client's arguments as given);
                      the guard refuses it from any tool call
  hook guard          the PreToolUse hook (guard.run(), fail closed)
  hook session-start wiki-conventions|wiki-layout|status
                      a SessionStart context hook (session_start.main)
  hook cloud-update   the cloud session's update hook (cloud_update.main;
                      exit 0 on every path)

Arguments follow POSIX's utility conventions (XBD 12.2; XCU 1.4):
wiki.py and its own commands (run, install-source-file, guard-canary,
preflight, hook) take no options, only operands, so each discards one
`--` as its first argument, and a first argument starting with `-` (but
`-` alone) is an unknown option; from the first operand on, every
argument is an operand (run's after <wrapper> go to the wrapper as given,
preflight's after the client to preflight). `-h` or
`--help` as wiki.py's first argument prints the usage on stdout, exit 0.
A module or script command's arguments are its own interface, passed on
unchanged (`wiki.py sources -- list` hands sources `--`).

Bad usage: `wiki: usage ...` on stderr (after `wiki: <command>: unknown
option '-x'` for an option), exit 2. Otherwise the exit code is the
module's or the program's (a signal: 128 + its number).

Bash, for the .sh scripts: `bash` on PATH on Linux; on Windows Git Bash,
<git install>/bin/bash.exe found from `git` on PATH (never PATH's `bash`,
which may be WSL's). Their arguments go NUL-separated on stdin to
run-wrapper.sh, never on bash's command line: Git Bash started from a
native program parses its own command line (globs, @file), and nothing
converts them (no MSYS2_ARG_CONV_EXCL in their environment).

The version gate comes first, with nothing but sys and os imported, and
this file must compile on Python 3.7 (no __future__ import, no walrus, no
match): an old Python gets a reply in the hook's own form. Annotations are
evaluated only after the gate.
"""

import os
import sys

FLOOR = (3, 11)


def _too_old(argv: "list[str]") -> int:
    """The reply on a Python older than FLOOR: a JSON deny for the guard
    hook, a line of session context for session-start (session_start's
    JSON, both clients' keys), nothing for cloud-update, else a message on
    stderr and exit 1."""
    msg = ("Python %d.%d or later is needed, %s is %d.%d. Install it (Windows: from python.org), "
           "then start the session again"
           % (FLOOR[0], FLOOR[1], sys.executable or "python", sys.version_info[0],
              sys.version_info[1]))
    if os.name == "nt":
        msg += (". The hooks start Python as `py -3`: a Python installed without the py launcher "
                "(conda, scoop, uv) needs the launcher installed too")
    if argv[:1] == ["--"]:
        argv = argv[1:]
    if argv[:2] == ["hook", "--"]:
        argv = argv[:1] + argv[2:]
    if argv[:2] == ["hook", "guard"]:
        import json
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "wiki guard: %s; refusing (fail closed)." % msg}}))
        return 0
    if argv[:2] == ["hook", "session-start"]:
        import json
        text = "wiki: %s.\n" % msg
        sys.stdout.write(json.dumps({"additionalContext": text, "hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": text}}) + "\n")
        return 0
    if argv[:2] == ["hook", "cloud-update"]:
        return 0
    sys.stderr.write("wiki: %s.\n" % msg)
    return 1


if sys.version_info < FLOOR:
    sys.exit(_too_old(sys.argv[1:]))

import re  # noqa: E402

# This folder, with forward slashes: bash gets the scripts' paths from it.
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
# -I leaves this folder off sys.path.
sys.path.insert(0, HERE)

# Command -> the module whose main(argv) it runs.
MODULES = {"sources": "sources", "lint": "lint", "wiki-check": "wiki_check", "save": "save",
           "file-snapshot": "file_snapshot", "sync-status": "sync_status"}
# Command -> the bash script behind it, run through run-wrapper.sh.
BASH_SCRIPTS = {"decode-download": "decode-download.sh", "ocr": "ocr.sh"}

USAGE = ("usage: wiki.py [--] <command> [<arg>...] | wiki.py -h; commands: %s, "
         "install-source-file <target> [<file>], run <type> <wrapper> [<arg>...], "
         "guard-canary [<nonce>], preflight claude|copilot [<client arg>...], "
         "hook guard|session-start <part>|cloud-update"
         % ", ".join(sorted(list(MODULES) + list(BASH_SCRIPTS))))

_TARGET = re.compile(r"instances/[a-z0-9][a-z0-9-]*\.md|types/[a-z0-9][a-z0-9-]*/[A-Za-z0-9_.-]+",
                     re.ASCII)
_WRAPPER = re.compile(r"[a-z0-9_-]+\.(sh|py)", re.ASCII)
# guard.py's _CANARY_NONCE is the same.
_NONCE = re.compile(r"[A-Za-z0-9-]{1,64}", re.ASCII)
CANARY_RAN = "canary-ran-"


def _usage(detail: str = "", problem: str = "") -> int:
    """Bad usage: the problem (if any) and the usage on stderr, exit 2."""
    sys.stderr.write(("wiki: %s\n" % problem if problem else "") + "wiki: %s\n" % (detail or USAGE))
    return 2


def _operands(args: list[str]) -> tuple[list[str], str]:
    """For a command that takes no options, only operands: (its operands,
    "") with one leading `--` discarded (XCU 1.4); or (args, the problem)
    when the first argument is an option (XBD 12.2, guideline 14; `-`
    alone is an operand)."""
    if args[:1] == ["--"]:
        return args[1:], ""
    if args and args[0].startswith("-") and args[0] != "-":
        return args, "unknown option '%s'" % args[0]
    return args, ""


def _fail(cmd: str, msg: str) -> int:
    sys.stderr.write("wiki: %s: %s\n" % (cmd, msg))
    return 1


def find_bash() -> str | None:
    """bash on PATH; on Windows Git Bash beside git (<git>/bin/bash.exe,
    git being in <git>/cmd, <git>/bin or <git>/mingw64/bin)."""
    import shutil
    if os.name != "nt":
        return shutil.which("bash")
    g = shutil.which("git")
    if not g:
        return None
    d = os.path.dirname(os.path.abspath(g))
    for _ in range(3):
        b = os.path.join(d, "bin", "bash.exe")
        if os.path.isfile(b):
            return b
        d = os.path.dirname(d)
    return None


def spawn(argv: list[str], stdin: bytes | None = None) -> int:
    """Run argv with this process's stdout and stderr; stdin is `stdin`, or
    this process's own when None. MSYS2_ARG_CONV_EXCL is dropped from its
    environment. The exit code; a signal is 128 + its number."""
    import subprocess  # not on the guard's path
    env = dict(os.environ)
    env.pop("MSYS2_ARG_CONV_EXCL", None)
    sys.stdout.flush()
    sys.stderr.flush()
    if stdin is None:
        rc = subprocess.run(argv, env=env).returncode
    else:
        rc = subprocess.run(argv, env=env, input=stdin).returncode
    return 128 - rc if rc < 0 else rc


def run_bash(cmd: str, script: str, args: list[str]) -> int:
    """script with args, by bash through run-wrapper.sh: the script's path
    and args NUL-separated on its stdin."""
    bash = find_bash()
    if bash is None:
        return _fail(cmd, "no bash found (Windows: install Git for Windows, which brings Git Bash, "
                          "and put git on PATH)")
    data = b"".join(a.encode("utf-8", "surrogateescape") + b"\0" for a in [script] + args)
    return spawn([bash, HERE + "/run-wrapper.sh"], data)


def _run(args: list[str]) -> int:
    """run [--] <type> <wrapper> [<arg>...]: a wrapper the type's contract
    lists; the arguments after <wrapper> are the wrapper's, as given."""
    args, bad = _operands(args)
    if bad or len(args) < 2:
        return _usage("usage: wiki.py run [--] <type> <wrapper> [<arg>...]", bad and "run: " + bad)
    t, wrapper, rest = args[0], args[1], args[2:]
    import contract as C
    import sourcelib
    root = sourcelib.toplevel(None)
    if not root:
        return _fail("run", "not inside a git repo; run from a wiki.")
    if not C.NAME_RE.fullmatch(t):
        return _fail("run", "invalid source type name '%s'" % t)
    try:
        c = C.contract(root, t)
    except C.ContractError as e:
        return _fail("run", str(e))
    if not _WRAPPER.fullmatch(wrapper) or wrapper not in C.list_(c, "scripts"):
        return _fail("run", "'%s' is not a script of type '%s' (its contract's scripts: list)"
                     % (wrapper, t))
    path = os.path.dirname(c) + "/" + wrapper
    if not os.path.isfile(path):
        return _fail("run", "no script %s" % path)
    if wrapper.endswith(".py"):
        return spawn([sys.executable, "-I", "-S", "-X", "utf8", path] + rest)
    return run_bash("run", path, rest)


def _install(args: list[str]) -> int:
    """install-source-file [--] <target> [<file>]: the user's installer,
    in Python (install_source.py's terminal flow)."""
    args, bad = _operands(args)
    if bad or len(args) not in (1, 2) or not _TARGET.fullmatch(args[0]) or "" in args:
        return _usage("usage: wiki.py install-source-file [--] instances/<key>.md | "
                      "types/<type>/<file> [<file>]", bad and "install-source-file: " + bad)
    import install_source
    rc: int = install_source.main(["terminal"] + args)
    return rc


def canary_dirs(env: dict[str, str] | None = None) -> list[str]:
    """The folders the canary's files go in, without repeats: the plugin
    data folders the clients give their hooks ($CLAUDE_PLUGIN_DATA,
    $COPILOT_PLUGIN_DATA), the start command's own $WIKI_CANARY_DIR (below
    the system temp folder, which a sandboxed shell may write), and each
    client's default plugin data folder for this plugin:
    ${CLAUDE_CONFIG_DIR:-~/.claude}/plugins/data/wiki-wiki-tools and
    ${COPILOT_HOME:-~/.copilot}/plugin-data/wiki-tools/wiki. env: os.environ
    when None."""
    e = dict(os.environ) if env is None else env
    home = os.path.expanduser("~")
    dirs = [e.get("CLAUDE_PLUGIN_DATA", ""), e.get("COPILOT_PLUGIN_DATA", ""), e.get("WIKI_CANARY_DIR", ""),
            (e.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")) + "/plugins/data/wiki-wiki-tools",
            (e.get("COPILOT_HOME") or os.path.join(home, ".copilot")) + "/plugin-data/wiki-tools/wiki"]
    return list(dict.fromkeys(d for d in dirs if d))


def _canary(args: list[str]) -> int:
    args, bad = _operands(args)
    if bad or len(args) > 1 or (args and not _NONCE.fullmatch(args[0])):
        return _usage("usage: wiki.py guard-canary [--] [<nonce>]", bad and "guard-canary: " + bad)
    if args:
        # It ran, so no guard refused it: say so where the start command's
        # probe looks (preflight.py), whatever the model reports.
        for d in canary_dirs():
            try:
                if os.path.isdir(d):
                    with open(os.path.join(d, CANARY_RAN + args[0]), "w", encoding="utf-8") as f:
                        f.write("ran\n")
            except (OSError, ValueError):
                pass
    sys.stdout.write("no guard ran in this session\n")
    return 1


def _preflight(args: list[str]) -> int:
    """preflight [--] claude|copilot [<client arg>...]: the client's
    arguments go to preflight.main as given."""
    args, bad = _operands(args)
    if bad or not args or args[0] not in ("claude", "copilot"):
        return _usage("usage: wiki.py preflight [--] claude|copilot [<client arg>...]",
                      bad and "preflight: " + bad)
    import preflight
    rc: int = preflight.main(args)
    return rc


def _hook(args: list[str]) -> int:
    args, bad = _operands(args)
    if bad:
        return _usage("usage: wiki.py hook [--] guard|session-start <part>|cloud-update",
                      "hook: " + bad)
    if args == ["guard"]:
        # Fail closed: a guard that can't be imported, or that fails in a
        # way its own run() doesn't catch, exits 2 (the call is blocked).
        try:
            import guard
            guard.run()
        except SystemExit:
            raise
        except BaseException as e:  # noqa: BLE001 - any failure blocks
            try:
                sys.stderr.write("wiki guard: guard.py failed (%s); refusing (fail closed).\n"
                                 % type(e).__name__)
            finally:
                os._exit(2)
    if args[:1] == ["session-start"]:
        import session_start
        return session_start.main(args[1:])
    if args[:1] == ["cloud-update"]:
        # Exit 0 on every path, bad usage too: a SessionStart hook that
        # must never fail (docs/adr.md, 19).
        if args[1:]:
            return 0
        try:
            import cloud_update
        except Exception:  # noqa: BLE001 - fails open (docs/adr.md, 19)
            return 0
        return cloud_update.main([])
    return _usage("usage: wiki.py hook [--] guard|session-start <part>|cloud-update")


def main(argv: list[str]) -> int:
    if argv[:1] in (["-h"], ["--help"]):
        sys.stdout.write(USAGE + "\n")
        return 0
    argv, bad = _operands(argv)
    if bad or not argv:
        return _usage("", bad)
    cmd, args = argv[0], argv[1:]
    if cmd in MODULES:
        mod = __import__(MODULES[cmd])
        rc: int = mod.main(args)
        return rc
    if cmd in BASH_SCRIPTS:
        return run_bash(cmd, HERE + "/" + BASH_SCRIPTS[cmd], args)
    if cmd == "run":
        return _run(args)
    if cmd == "install-source-file":
        return _install(args)
    if cmd == "guard-canary":
        return _canary(args)
    if cmd == "preflight":
        return _preflight(args)
    if cmd == "hook":
        return _hook(args)
    return _usage()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
