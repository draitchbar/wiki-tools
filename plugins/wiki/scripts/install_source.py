"""install_source.py: the user's installer (docs/adr.md, 2), in Python.

The user installs one file into a wiki's protected .claude/sources/ tree
from a terminal outside the agent session, in one of two ways:

  wiki.py install-source-file TARGET [FILE]
      -> install_source.main(["terminal", TARGET] + [FILE]): the whole
      flow here, no bash (works in PowerShell on Windows). Refused when
      CLAUDECODE or COPILOT_CLI is set (inside a session). On a terminal
      without FILE, TARGET is checked before the paste is asked for. The
      content is FILE, else stdin (on a terminal: paste, then Ctrl-D, or
      Ctrl-Z and Enter on Windows). Then `check`, the new file or the diff
      (`--- current` / `+++ pasted`), `Install it? [y/N]`, and `write`.
      The answer: WIKI_INSTALL_ANSWER (tests); with FILE, a line of stdin;
      else the terminal (CONIN$ on Windows, /dev/tty elsewhere), since
      stdin carried the content; no terminal: refused before stdin is
      read, "pass the file as an argument". On Windows CONIN$ only when
      stdin is the console (a paste): in Git Bash's mintty, a redirect or a
      pipe, CONIN$ would be a hidden console nobody can type into. A
      closed stdin is end of input. Exit: 0 installed or already exactly this; 1 refused or
      not installed; `write`'s, 3 an internal error.
The steps the terminal flow runs, each callable on its own (the tests
use them):

  install_source.py [--plugin DIR] target TARGET
      check TARGET only (run before asking for a paste on a terminal);
      exit 0, or 1 with the reason on stderr
  install_source.py [--plugin DIR] check TARGET SCRATCH
      SCRATCH/pasted holds what was given. Checks it in a scratch copy of
      .claude/sources/ (SCRATCH/wiki): frontmatter, key matches the file
      name, the type exists, required parameters, roots of filesystem
      instances, the contract of a local type, no new reader item naming
      a GitHub server (a Note for one that needs a newer wiki plugin); and
      re-checks every instance, so one file can't break another: an error
      of the target refuses, one of another file only when it is new (the
      same check on the wiki as it is gives no such line; then marked
      "caused by this file"), an old one is a Note. Writes
      SCRATCH/new (the file to install: no CR, a final newline) and, if the file exists,
      SCRATCH/current (normalised the same way). Exit 0: ready; 1: refused
      (reasons on stderr); 2: already exactly this (said on stdout)
  install_source.py [--plugin DIR] write TARGET SCRATCH
      install SCRATCH/new, then print the settings rules
      (.claude/settings.json) the wiki's source types need that are
      still missing, and how to commit; exit 1 (the file is installed)
      when the wiki's bindings name one connector under its local and its
      cloud name, so the rules can't be given

TARGET is instances/<key>.md or types/<type>/<file>, relative to
.claude/sources/ (a leading ./ or .claude/sources/ is dropped). Run from
inside the wiki. Never touches git. Exit 3: an internal error.

--plugin is the plugin folder as messages spell it (default: this file's
plugin): files are opened through its native form. SCRATCH is passed in
native form (`pwd -W` on Windows).

Same output as the bash version it replaced, install-source-file.sh
(tests/fixtures/install/edge.out was recorded from it).
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import sys
import tempfile
from typing import BinaryIO

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import reader_checks
import sourcelib
import wiki_settings
from sourcelib import Die

_FILE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", re.ASCII)


def _grep(rx: re.Pattern[str], s: str) -> bool:
    """printf '%s' "$s" | grep -Eq '^rx$': any line matches."""
    return any(rx.fullmatch(ln) for ln in s.split("\n"))


def parse_target(arg: str, plugin: str) -> tuple[str, str, str, str]:
    """(target, kind, key-or-type, file name) or Die; the file name is ""
    for an instance."""
    t = arg[2:] if arg.startswith("./") else arg
    if t.startswith(".claude/sources/"):
        t = t[len(".claude/sources/"):]
    if t.startswith("instances/") and t.endswith(".md") and len(t) >= len("instances/.md"):
        key = t[len("instances/"):-3]
        if not _grep(contract.NAME_RE, key):
            raise Die("instance key '%s' must be kebab-case (a-z, 0-9, -)." % key)
        return t, "instance", key, ""
    if t.startswith("types/") and "/" in t[len("types/"):]:
        typ, name = t[len("types/"):].split("/", 1)
        if not _grep(contract.NAME_RE, typ):
            raise Die("type name '%s' must be kebab-case." % typ)
        if not _grep(_FILE_NAME, name):
            raise Die("file name '%s' must be a plain name in types/%s/ (no subfolders)."
                      % (name, typ))
        if os.path.isfile("%s/sources/%s/SOURCE.md" % (plugin, typ)):
            raise Die("'%s' is a standard type; a local type can't use its name." % typ)
        return t, "type", typ, name
    raise Die("target must be instances/<key>.md or types/<type>/<file>, relative to "
              ".claude/sources/.")


def wiki_root() -> str:
    top = sourcelib.toplevel(os.getcwd())
    if not top:
        raise Die("not inside a git repo; run it from the wiki.")
    if not os.path.isfile(top + "/CLAUDE.md"):
        raise Die("%s has no CLAUDE.md; run it from the wiki." % top)
    return top


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _normal(data: bytes) -> bytes:
    """No CR; a final newline unless empty."""
    data = data.replace(b"\r", b"")
    if data and not data.endswith(b"\n"):
        data += b"\n"
    return data


def instance_lines(w: str, plugin: str) -> dict[str, list[str]]:
    """The errors of each instance of the wiki at w that has any, one per
    line as validation gives them, w's own prefix removed (so the lines of
    the scratch copy and of the wiki compare), and a filesystem instance
    without roots."""
    res: dict[str, list[str]] = {}
    idir = contract.instance_dir(w)
    for k in sourcelib.words(contract.instances(w)):
        f = "%s/%s.md" % (idir, k)
        ok, lines = sourcelib.quietly(reader_checks.validate_instance, w, k, plugin)
        if not ok:
            res[k] = [ln for ln in "\n".join(lines).replace(w + "/", "").split("\n") if ln]
            continue
        c = contract.contract(w, contract.field(f, "type"), plugin)
        if contract.field(c, "access") == "filesystem" and not contract.values(f, "roots"):
            res[k] = [".claude/sources/instances/%s.md: a filesystem instance needs roots" % k]
    return res


def check(target_arg: str, scratch: str, plugin: str) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    target, kind, tk, name = parse_target(target_arg, plugin)
    root = wiki_root()
    sw = scratch + "/wiki"
    os.makedirs(sw + "/.claude/sources", exist_ok=True)
    if os.path.isdir(root + "/.claude/sources"):
        shutil.copytree(root + "/.claude/sources", sw + "/.claude/sources",
                        symlinks=True, dirs_exist_ok=True)
    new = "%s/.claude/sources/%s" % (sw, target)
    os.makedirs(new.rsplit("/", 1)[0], exist_ok=True)
    data = _read(scratch + "/pasted").replace(b"\r", b"")
    if not data:
        raise Die("nothing pasted; nothing installed.")
    data = _normal(data)
    with open(new, "wb") as fh:
        fh.write(data)

    # 1. Check, in the scratch copy. A contract may list scripts not
    # installed yet (contract first, then its scripts): that is a warning,
    # everything else an error.
    errs, warns = "", ""

    def add_err(text: str) -> None:
        nonlocal errs, warns
        for ln in text.split("\n"):
            if not ln:
                continue
            if "is listed but missing" in ln:
                if ln not in warns:
                    warns += "\n  - %s (install it next)" % ln
            else:
                errs += "\n  - " + ln

    def scrubbed(lines: list[str]) -> str:
        return "\n".join(lines).replace(sw + "/", "")

    if kind == "instance":
        if not contract.has_fm(new):
            first = data.split(b"\n", 1)[0].decode("utf-8", errors="surrogateescape")[:60]
            add_err("no frontmatter: the file must start with a line '---' and close the "
                    "block with another '---' (first line pasted: \"%s\")" % first)
        dest = "%s/.claude/sources/%s" % (root, target)
        for m in reader_checks.install_errors(new, dest if os.path.isfile(dest) else None):
            add_err(m)
        warns += "".join("\n  - reader item '%s' needs a newer wiki plugin: this copy can't use it, and never "
                         "uses it (a typo such as 'mpc:' reads the same way)" % it
                         for it in reader_checks.newer_items(new))
    elif name == "SOURCE.md":
        ok, lines = sourcelib.quietly(reader_checks.validate_contract, new)
        if not ok:
            add_err(scrubbed(lines))
    else:
        c = "%s/.claude/sources/types/%s/SOURCE.md" % (sw, tk)
        if not os.path.isfile(c):
            add_err("types/%s/SOURCE.md doesn't exist yet; install the contract first." % tk)
        elif name.endswith((".sh", ".py")) and name not in contract.list_(c, "scripts"):
            add_err("%s isn't listed under scripts: in types/%s/SOURCE.md, so the guard "
                    "won't let Claude run it." % (name, tk))
    # Every instance must still validate (the new file included). The
    # target's own errors refuse; another file's only if this install
    # causes them (not there before it), else they are a note.
    before = {ln for ls in instance_lines(root, plugin).values() for ln in ls}
    noted = ""
    for k, ls in instance_lines(sw, plugin).items():
        for ln in ls:
            if (kind == "instance" and k == tk) or "is listed but missing" in ln:
                add_err(ln)
            elif ln not in before:
                add_err(ln + " (caused by this file)")
            elif ln not in noted:
                noted += "\n  - %s (already there, not from this file; fix that file next)" % ln
    if errs:
        raise Die("not installed; fix these and run it again:" + errs)
    warns += noted
    if warns:
        sourcelib.out("Note:" + warns)

    # 2. What the terminal flow shows: the new file, and the current one
    # normalised as the pasted one was (a CRLF checkout of the same file is
    # no change).
    with open(scratch + "/new", "wb") as fh:
        fh.write(data)
    dest = "%s/.claude/sources/%s" % (root, target)
    if os.path.isfile(dest):
        cur = _normal(_read(dest))
        if cur == data:
            sourcelib.out("install-source-file: .claude/sources/%s is already exactly this; "
                          "nothing to do." % target)
            return 2
        with open(scratch + "/current", "wb") as fh:
            fh.write(cur)
    return 0


def write(target_arg: str, scratch: str, plugin: str) -> int:  # noqa: C901  # docs/adr.md, 22
    target = parse_target(target_arg, plugin)[0]
    root = wiki_root()
    dest = "%s/.claude/sources/%s" % (root, target)
    d = dest.rsplit("/", 1)[0]
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        raise Die("cannot create %s" % d) from None
    try:
        with open(dest, "wb") as fh:
            fh.write(_read(scratch + "/new"))
    except OSError:
        raise Die("cannot write %s" % dest) from None
    sourcelib.out("Installed .claude/sources/%s." % target)

    # 3. Settings rules the wiki's source types need that settings.json
    # lacks (a broader Read/Edit rule, e.g. the contract's own form, covers
    # one too), and those a deny rule blocks (deny wins).
    sf = root + "/.claude/settings.json"
    rc = 0
    try:
        miss: list[tuple[str, str]] | None
        miss, blocked, _ = sourcelib.settings_check(root, plugin, sf)
    except sourcelib.BindingMixError as e:  # the wiki's bindings, not a bug
        sourcelib.err("install-source-file: %s" % e)
        miss, blocked, rc = None, [], 1
    except Exception as e:  # noqa: BLE001  # the file is installed: a bug in the settings check is reported, the rest still runs
        sourcelib.err("sourcelib: internal error: %s: %s" % (type(e).__name__, e))
        miss, blocked = None, []
    lists: dict[str, list[str]] = {}
    for lst, r in miss or []:
        ls = lists.setdefault(lst, [])
        ln = '      "%s",' % r
        if ln not in ls:
            ls.append(ln)
    allow, deny = lists.get("allow", []), lists.get("deny", [])
    if allow or deny:
        sourcelib.out("\n.claude/settings.json still lacks rules these sources need. "
                      "Add them by hand:")
        if allow:
            sourcelib.out('  under "permissions" -> "allow":\n' + "\n".join(allow))
        if deny:
            sourcelib.out('  under "permissions" -> "deny":\n' + "\n".join(deny))
        # settings_check got this far, so the table read (if any) worked and is cached.
        pairs = sourcelib.wiki_pairs(root, plugin)
        if any(sourcelib.is_cloud(r, pairs) for _, r in miss or []):
            sourcelib.out("  " + wiki_settings.CLOUD_NOTE)
    elif miss is not None and not blocked:
        sourcelib.out("\n.claude/settings.json has every rule these sources need.")
    if blocked:
        sourcelib.out("\n.claude/settings.json denies rules these sources need (deny wins over "
                      "allow). Remove or narrow these deny rules by hand:\n"
                      + "\n".join('  "%s" blocks "%s"' % (d, r) for r, d in blocked))
    sourcelib.out("\nWhen all files are in, commit them yourself, e.g.\n  git add -- "
                  ".claude/sources/%s && git commit -m \"Add source files\"" % target)
    return rc


# Inside an agent session (Claude Code, Copilot CLI) these are set.
SESSION_VARS = ("CLAUDECODE", "COPILOT_CLI")
YES = ("y", "Y", "yes", "Yes")


def _w(s: str) -> None:
    sys.stdout.buffer.write(s.encode("utf-8", errors="surrogateescape"))


def _isatty(stream: object) -> bool:
    f = getattr(stream, "isatty", None)
    try:
        return bool(f and f())
    except (ValueError, OSError):  # a closed stream
        return False


def terminal_path(name: str = os.name) -> str:
    """The terminal to ask on when stdin carried the content."""
    return "CONIN$" if name == "nt" else "/dev/tty"


def open_terminal() -> BinaryIO | None:
    """The terminal, opened for reading; None when there is none."""
    try:
        return open(terminal_path(), "rb")
    except OSError:
        return None


def _windows() -> bool:
    return os.name == "nt"


def _lines(s: str) -> list[str]:
    """s split after each \\n only, as sed and diff split it (str.splitlines
    also splits on \\f, \\v, \\x1c-\\x1e, U+0085, U+2028 and U+2029)."""
    parts = s.split("\n")
    return [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _stdin() -> BinaryIO | None:
    """stdin's bytes; None when stdin is closed."""
    return sys.stdin.buffer if sys.stdin is not None else None


def _shown(scratch: str, target: str) -> None:
    """The new file, or the diff of the current and the new one."""
    new = _read(scratch + "/new").decode("utf-8", errors="surrogateescape")
    if os.path.isfile(scratch + "/current"):
        cur = _read(scratch + "/current").decode("utf-8", errors="surrogateescape")
        _w("\nChanges to .claude/sources/%s:\n" % target)
        _w("".join(difflib.unified_diff(_lines(cur), _lines(new),
                                        "current", "pasted", lineterm="\n")))
    else:
        _w("\nNew file .claude/sources/%s:\n" % target)
        _w("".join("  " + ln for ln in _lines(new)))


def terminal(target_arg: str, file: str | None, plugin: str) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    """The whole flow for `wiki.py install-source-file` (see the docstring)."""
    if any(os.environ.get(v) for v in SESSION_VARS):
        raise Die("run this in a terminal outside Claude Code and Copilot CLI; it writes "
                  "protected files.")
    target = parse_target(target_arg, plugin)[0]
    answer = os.environ.get("WIKI_INSTALL_ANSWER") or None
    tty = None
    if file is None:
        if _isatty(sys.stdin):
            wiki_root()  # check the target before asking for the paste
        if answer is None:
            # Windows: CONIN$ opens even with no console anyone can type into.
            tty = open_terminal() if _isatty(sys.stdin) or not _windows() else None
            if tty is None:
                raise Die("no terminal to ask on; pass the file as an argument: "
                          "wiki.py install-source-file %s <file>" % target)
    try:
        if file is not None:
            try:
                data = _read(file)
            except OSError as e:
                raise Die("cannot read %s: %s" % (file, e.strerror or e)) from None
        else:
            if _isatty(sys.stdin):
                end = "Ctrl-Z and Enter" if os.name == "nt" else "Ctrl-D"
                sys.stderr.write("Paste the content of .claude/sources/%s, then press %s on an "
                                 "empty line\n(safer for a long file: save it and run this again "
                                 "with the file as an argument):\n" % (target, end))
                sys.stderr.flush()
            stdin = _stdin()
            data = stdin.read() if stdin is not None else b""
        scratch = tempfile.mkdtemp(prefix="wiki-install-").replace("\\", "/")
        try:
            with open(scratch + "/pasted", "wb") as fh:
                fh.write(data)
            # 1. Check.
            rc = check(target_arg, scratch, plugin)
            if rc == 2:
                return 0
            if rc:
                return rc
            # 2. Show and confirm.
            _shown(scratch, target)
            _w("\nInstall it? [y/N] ")
            if answer is not None:
                _w(answer + "\n")
            else:
                sys.stdout.flush()
                sys.stdout.buffer.flush()
                src = tty if tty is not None else _stdin()
                line = src.readline() if src is not None else b""
                answer = line.decode("utf-8", errors="replace").strip()
            if answer not in YES:
                _w("Not installed.\n")
                return 1
            # 3. Install, and the settings rules still missing.
            return write(target_arg, scratch, plugin)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
    finally:
        if tty is not None:
            tty.close()


def _main(argv: list[str]) -> int:
    given, argv = contract.plugin_arg(argv)
    plugin = contract.PLUGIN if given is None else sourcelib.native(given)
    op, args = (argv[0], argv[1:]) if argv else ("", [])
    if op == "target" and len(args) == 1:
        parse_target(args[0], plugin)
        wiki_root()
        return 0
    if op == "check" and len(args) == 2:
        return check(args[0], sourcelib.native(args[1]), plugin)
    if op == "write" and len(args) == 2:
        return write(args[0], sourcelib.native(args[1]), plugin)
    if op == "terminal" and len(args) in (1, 2):
        return terminal(args[0], args[1] if len(args) == 2 else None, plugin)
    sourcelib.err("usage: see the docstring of install_source.py")
    return 3


def _interruptible(argv: list[str]) -> int:
    try:
        return _main(argv)
    except KeyboardInterrupt:  # Ctrl-C at the paste or the prompt
        sourcelib.err("\ninstall-source-file: interrupted.")
        return 130


def main(argv: list[str]) -> int:
    return sourcelib.run_main("install-source-file", _interruptible, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
