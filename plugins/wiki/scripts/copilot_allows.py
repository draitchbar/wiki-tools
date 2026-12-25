"""copilot_allows.py: the wiki's allows as Copilot CLI's saved approvals.

  wiki.py copilot-allows [--write]

Run by the user in a terminal, from inside the wiki (never from a
session: CLAUDECODE or COPILOT_CLI set is refused, and the guard refuses
the call). It adds approvals to the wiki's location entry of Copilot's
permissions-config.json, never removing one, none wider than the Claude
rule it comes from:
- commands, from the allows of the wiki's .claude/settings.json and the
  binding rules met only in ~/.claude/settings.json (as check-settings
  counts them): Bash(<w1> <w2> *) for a tool Copilot keys by its first
  subcommand gives the identifier "<w1> <w2>", Bash(<w1> *) "<w1>:*"
  (PowerShell(...) and the :* forms alike); every other rule is skipped
  with why: read-only git (Copilot runs it unasked), a command runner or
  interpreter (RUNNERS), a deeper or exact rule, a path, glob or quote, a match that
  covers a deny of the wiki's or the user's settings, mcp__ lines (MCP comes from the bindings), Read (never
  mapped), Edit and Write (Copilot has only a write approval for every
  file), anything else;
- mcp, from every bound mcp:<server>/<tool> reader item: the names the
  guard opens in Copilot (Sources.copilot_open), so none whose server part
  holds "github", and none any instance's reader_deny or a settings MCP
  deny (mcp__<server>__<tool>, mcp__<server>, mcp__<server>__*, any
  case) names.
Denies stay in the guard: Copilot reads none from that file.
The format is checked only in part: the spike recorded `commands` and
`write` entries saved by Copilot, never an `mcp` one or a `<w>:*`
identifier; those shapes follow `copilot help permissions`.

The file: $COPILOT_HOME/permissions-config.json (COPILOT_HOME as the guard
takes it), else ~/.copilot/; the folder must exist. The key: the main
worktree's root, so linked worktrees share it; an existing key that is
the same path (normcase, normpath) is used as written. Without --write:
exit 0 up to date, 1 something to add. --write: adds it (old bytes in
permissions-config.json.bak, a temp file, os.replace), exit 0; nothing
written when up to date; the replaced file and the .bak keep the old
file's mode. Refusals, nothing written (a wiki or user settings file
that isn't valid JSON, a file or key holding a lone
surrogate, a write the system refuses, too): exit 2, on stderr.
report is wiki-check's line: what is missing from the location, or why
it can't be compared; never a FAIL, never a write.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from types import ModuleType
from typing import Any, NoReturn

import contract
import save
import sourcelib
import wiki_settings
from hookjson import lower
from install_source import SESSION_VARS, wiki_root
from sourcelib import Die, home

FILE = "permissions-config.json"
# Copilot keys these by their first subcommand (copilot help permissions).
SUBCOMMAND_KEYED = frozenset({"git", "gh", "npm"})
# Read-only, run without a prompt in Copilot (tests/live/results.md, Spike S, S1).
UNASKED = frozenset({"git status", "git log", "git diff", "git branch"})
# Commands that run another command (a wrapper, a shell, a launcher):
# "<w>:*" for one would approve whatever it runs, denied or not.
# Interpreters too (and _INTERPRETER): "python:*" would approve any code it is given.
# Also every word of the guard's _CMD_WRAPPERS, shell keywords included (a test keeps it so).
RUNNERS = frozenset({"timeout", "env", "nohup", "nice", "time", "xargs", "sudo", "doas", "su", "runas", "bash", "sh",
                     "zsh", "dash", "pwsh", "powershell", "cmd", "eval", "exec", "command", "builtin", "npx", "uvx",
                     "deno", "bun", "uv", "watch", "flock", "wsl", "ssh", "find", "make", "iex", "invoke-expression",
                     "start-process", "invoke-command", "stdbuf", "setsid", "coproc", "trap", "then", "do",
                     "else", "if", "elif", "while", "until", "return", "busybox", "nodejs", "tsx", "ts-node",
                     "osascript", "cscript", "wscript", "mshta"})
# An interpreter by its stem, a version and Windows' "w" form allowed (python3.12, pythonw).
_INTERPRETER = re.compile(r"(python|pypy|py|node|perl|ruby|php|lua|rscript|java|dotnet)[0-9.]*w?\Z")
_SURROGATE = re.compile("[\ud800-\udfff]")
_SHELL = re.compile(r"(Bash|PowerShell)\((.*)\)\Z", re.DOTALL)
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*\Z", re.ASCII)
_ASKS = "Copilot asks"
# The guard's test for a folder it can't protect: the name may go on only
# past these characters (guard._NAME_END).
_NAME_GOES_ON = re.compile(r"[a-z0-9_.-]", re.ASCII)


def command_ident(rule: str) -> tuple[str | None, str]:
    """A shell allow's Copilot identifier, or (None, why it is skipped)."""
    m = _SHELL.match(rule)
    words = m.group(2).split(" ") if m else []
    tail = words[-1] if words else ""
    if tail == "*" or tail.endswith(":*"):
        words = words[:-1] + ([tail[:-2]] if tail != "*" else [])
    if not words or not all(_WORD.match(w) for w in words):
        return None, _ASKS + ": a path, glob, quote, variable or option Copilot's identifier can't hold"
    w1 = lower(words[0]).removesuffix(".exe")
    if w1 in RUNNERS or _INTERPRETER.match(w1):
        return None, "runs another command: " + _ASKS
    if " ".join(words[:2]) in UNASKED:
        return None, "read-only: Copilot runs it without asking"
    if tail != "*" and not tail.endswith(":*"):
        return None, _ASKS + ": an exact rule; Copilot's approval would cover every command it starts"
    keyed = words[0] in SUBCOMMAND_KEYED
    if len(words) == 1 or (len(words) == 2 and keyed):
        return (" ".join(words) if keyed and len(words) == 2 else words[0] + ":*"), ""
    return None, _ASKS + ": Copilot would approve every `%s` command" % " ".join(words[:2 if keyed else 1])


def map_allow(rule: str) -> tuple[str | None, str]:
    """An allow's Copilot identifier (a commands approval), or (None, why
    it is skipped), before the deny check."""
    if rule.startswith("mcp__"):
        return None, "MCP comes from the reader bindings"
    if rule.startswith(("Read(", "Edit(", "Write(")):
        return None, _ASKS + ": it has no approval for a path, and its write approval covers every file"
    if _SHELL.match(rule):
        return command_ident(rule)
    return None, "no Copilot counterpart"


def _unquoted(s: str) -> str:
    """s without one pair of matching quotes around it (guard._unquoted)."""
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s


def _glob(pat: str) -> re.Pattern[str]:
    return re.compile(".*".join(map(re.escape, pat.split("*"))) + r"\Z", re.DOTALL)


def covered_deny(ident: str, denies: list[str]) -> str | None:
    """The first deny rule a Copilot approval of ident would also approve
    (some of the commands it denies), ignoring case: word by word from the
    start as far as both go, a * a wildcard; or the deny's text up to its
    first * (which in Claude also crosses spaces) and ident's words agreeing
    as far as the shorter goes, so a deny starting with * covers every
    ident; a bare Bash or PowerShell deny covers all."""
    iw = ident[:-2].split(" ") if ident.endswith(":*") else ident.split(" ")
    text = lower(" ".join(iw))
    for d in denies:
        if d in ("Bash", "PowerShell"):
            return d
        m = _SHELL.match(d)
        if not m:
            continue
        dw = m.group(2).split()
        dw = [*dw[:-1], dw[-1][:-2]] if dw and dw[-1].endswith(":*") else dw
        pre = re.sub(r"\s+", " ", lower(m.group(2)).partition("*")[0]).lstrip()
        n = min(len(pre), len(text))
        if pre[:n] == text[:n] or all(_glob(lower(p)).match(lower(w)) for p, w in zip(dw, iw, strict=False)):
            return d
    return None


def mcp_items(root: str, plugin: str, denies: list[str] | None = None) -> tuple[
        list[tuple[str, str]], list[tuple[str, str]]]:
    """([(server, tool)] of every bound mcp: reader item the guard opens in
    Copilot that no reader_deny of any instance and no settings deny in
    denies names, [(item, why skipped)]), no repeats, in instance order."""
    res: list[tuple[str, str]] = []
    skips: list[tuple[str, str]] = []
    insts = sourcelib.tools_instances(root, plugin)
    # Every instance's reader_deny, as the guard reads them (type resolved or
    # not, one pair of quotes off).
    every = ["%s/%s.md" % (contract.instance_dir(root), k) for k in contract.instances(root)]
    denied = {e[1]: os.path.basename(f)[:-3] for f in every for e in map(contract.deny_entry, map(_unquoted, contract.list_(
        f, "reader_deny"))) if not isinstance(e, str)}
    for _, f in insts:
        for e in map(contract.reader_entry, contract.list_(f, "reader")):
            if isinstance(e, str) or e[1] != contract.MCP:
                continue
            server, _, tool = e[2][len("mcp__"):].partition("__")
            item = "mcp:%s/%s" % (server, tool)
            names = {lower(n) for n in (e[2], "mcp__" + server, "mcp__%s__*" % server)}
            rule = next((d for d in denies or [] if lower(d) in names), None)
            if e[2] in denied:
                skips.append((item, "in the reader_deny of instance %s" % denied[e[2]]))
            elif rule:
                skips.append((item, "denied in the settings: %s" % rule))
            elif "github" in lower(("%s-%s" % (server, tool)).rpartition("-")[0]):
                skips.append((item, "the guard never opens it in Copilot: github in its name"))
            elif (server, tool) not in res:
                res.append((server, tool))
    return res, skips


def _settings(path: str) -> list[str]:
    """The settings file's rules ("<list>\t<rule>"); [] if missing; Die
    if it isn't valid JSON."""
    if not os.path.isfile(path):
        return []
    have, e = sourcelib.settings_rules(sourcelib.read_text(path))
    if e is not None:
        raise Die("%s isn't valid JSON (%s); fix it first." % (path, e))
    return have


def _of(lines: list[str], lst: str) -> list[str]:
    return [r for ln in lines for got, _, r in [ln.partition("\t")] if got == lst]


def wanted(root: str, plugin: str) -> tuple[list[str], list[dict[str, str]], list[tuple[str, str]]]:
    """(the command identifiers, the mcp approvals, [(rule or item, why
    skipped)]) the wiki's allows and bindings give: the seam for a report."""
    have = _settings(root + "/.claude/settings.json")
    allows = _of(have, "allow")
    reader: set[str] = set()
    try:
        need = sourcelib.needed_rules(root, plugin, reader)
    except (sourcelib.BindingMixError, sourcelib.ConnectorsError) as e:
        raise Die(str(e)) from None
    # As sourcelib.user_rules reads it, but a file that isn't valid is refused:
    # its denies would be lost.
    user = _settings(sourcelib.native(contract.raw_home() + "/.claude/settings.json"))
    denies = [r for f in wiki_settings.SETTINGS for r in _of(_settings(root + "/" + f), "deny")] + _of(user, "deny")
    # A binding's allow met only in the user's settings (check-settings counts it met).
    allows += [r for ln in need if ln in reader and ln.startswith("allow\t") for r in [ln.split("\t")[1]]
               if r not in allows and sourcelib.missing_rules([ln], have) and not sourcelib.missing_rules([ln], user)]
    idents: list[str] = []
    skips: list[tuple[str, str]] = []
    for r in allows:
        ident, why = map_allow(r)
        d = covered_deny(ident, denies) if ident else None
        if d:
            ident, why = None, "Copilot's approval `%s` would also approve the deny %s" % (ident, d)
        if ident is None:
            skips.append((r, why))
        elif ident not in idents:
            idents.append(ident)
    items, mskips = mcp_items(root, plugin, denies)
    return idents, [{"kind": "mcp", "serverName": s, "toolName": t} for s, t in items], skips + mskips


def copilot_dir(root: str) -> str:
    """Copilot's folder, as the guard protects it: COPILOT_HOME when set
    (absolute, no '.' or '..', not a filesystem root, home, the wiki or a
    folder above either), else ~/.copilot. Die on a COPILOT_HOME the guard
    wouldn't protect, and on a folder Python can't open (on Windows a
    drive-less /x, sourcelib.native)."""
    try:
        d = _folder(root)
        sourcelib.native(d)
    except sourcelib.GitBashPath as e:
        raise Die("%s; fix COPILOT_HOME or HOME first." % e) from None
    return d


def _folder(root: str) -> str:
    v = os.environ.get("COPILOT_HOME", "")
    if not v:
        return home() + "/.copilot"
    x = contract.expand(v)
    n = lower(x)
    # As the guard's safe_folder: home and the wiki, each also as its realpath.
    above = [lower(contract.expand(b)) for a in (home(), root) for b in (a, os.path.realpath(sourcelib.native(a)))]
    if (not contract.is_abs(x) or contract.has_dots(x) or re.fullmatch(r"/|/[a-z]|[a-z]:", n)
            or any(a.startswith(n) and not _NAME_GOES_ON.match(a[len(n):len(n) + 1]) for a in above)):
        raise Die("COPILOT_HOME '%s' isn't a folder the wiki guard protects (absolute, without '.' or '..', "
                  "not a drive or filesystem root, home, the wiki or a folder above either); fix it first." % v)
    return x


def location_key(root: str) -> str:
    """The main worktree's root, native spelling (Copilot's key)."""
    def git(*args: str) -> str:
        try:
            r = subprocess.run(["git", "-C", root, *args], stdin=subprocess.DEVNULL, capture_output=True,
                               env=wiki_settings.clean_env(), timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Die("git can't be run: %s" % e) from None
        if r.returncode != 0:
            raise Die("git can't find the wiki's repository: %s" % r.stderr.decode("utf-8", "replace").strip())
        o = r.stdout.decode("utf-8", "surrogateescape").rstrip("\n")
        if _SURROGATE.search(o):
            raise Die("the wiki's path isn't UTF-8; Copilot's file can't hold it as its key.")
        return o
    d = git("rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("/\\")
    top = os.path.dirname(d) if os.path.basename(d) == ".git" else git("rev-parse", "--show-toplevel")
    # Copilot keys the long form (spike S3): resolve 8.3 names on Windows.
    return os.path.normpath(os.path.realpath(top) if os.name == "nt" else top)


def find_key(locations: dict[str, Any], key: str, path: ModuleType = os.path) -> str:
    """The key of locations that is the same path as key (normcase and
    normpath of path, os.path or ntpath), as written; else key."""
    def same(p: str) -> str:
        return str(path.normcase(path.normpath(p)))
    return next((k for k in locations if same(k) == same(key)), key)


def _no_dupes(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("a key twice in one object")
    return dict(pairs)


def load(path: str) -> tuple[bytes | None, dict[str, Any]]:
    """(the file's bytes or None if missing, its data); Die on a file that
    isn't UTF-8 JSON of the shape Copilot writes."""
    try:
        with open(path, "rb") as fh:
            old = fh.read()
    except FileNotFoundError:
        return None, {"locations": {}}
    except OSError as e:
        raise Die("%s can't be read (%s)." % (path, e.strerror)) from None
    try:
        data = json.loads(old.decode("utf-8"), object_pairs_hook=_no_dupes, parse_constant=_nan)
    except (ValueError, RecursionError) as e:
        raise Die("%s isn't UTF-8 JSON (%s); nothing written." % (path, e)) from None
    bad = not isinstance(data, dict) or not isinstance(data.setdefault("locations", {}), dict)
    for entry in [] if bad else data["locations"].values():
        apps = entry.get("tool_approvals", []) if isinstance(entry, dict) else None
        bad = bad or not isinstance(apps, list) or not all(isinstance(a, dict) for a in apps) or any(
            a.get("kind") == "commands" and not (isinstance(a.get("commandIdentifiers"), list) and all(
                isinstance(i, str) for i in a["commandIdentifiers"])) for a in apps) or any(
            not isinstance(a.get(f, ""), str) for a in apps for f in ("kind", "serverName", "toolName"))
    if not bad and _SURROGATE.search(json.dumps(data, ensure_ascii=False)):
        raise Die("%s holds a lone surrogate (\\ud800-\\udfff), which can't be written back as UTF-8; "
                  "nothing written." % path)
    if bad:
        raise Die("%s isn't the shape Copilot writes (locations.<path>.tool_approvals, a list of objects); "
                  "nothing written." % path)
    return old, data


def _nan(s: str) -> NoReturn:
    raise ValueError("%s isn't JSON" % s)


def missing(data: dict[str, Any], key: str, idents: list[str],
            mcps: list[dict[str, str]]) -> tuple[str, list[str], list[dict[str, str]]]:
    """(the location's key as the file has it, the identifiers no
    commands approval lists, the mcp approvals not there) for data (load)."""
    locs = data["locations"]
    k = find_key(locs, key)
    apps = locs.get(k, {}).get("tool_approvals", [])
    have = {i for a in apps if a.get("kind") == "commands" for i in a["commandIdentifiers"]}
    got = {(a.get("kind"), a.get("serverName"), a.get("toolName")) for a in apps}
    return k, [i for i in idents if i not in have], [
        m for m in mcps if (m["kind"], m["serverName"], m["toolName"]) not in got]


def write(path: str, old: bytes | None, data: dict[str, Any]) -> None:
    """data to path atomically, the old bytes kept in <path>.bak, both with
    the old file's mode (a new file: mkstemp's, owner only); Die naming the
    file when the system refuses a step, the temp file removed."""
    tmp = ""
    try:
        mode: int | None = None
        if old is not None:
            mode = os.stat(path).st_mode & 0o7777
            with open(path + ".bak", "wb") as fh:
                fh.write(old)
            os.chmod(path + ".bak", mode)
        fd, tmp = tempfile.mkstemp(prefix=FILE + ".", suffix=".tmp", dir=os.path.dirname(path))
        # Copilot's own layout isn't recorded (values hidden): two-space
        # indent and a final newline, which json.loads reads the same.
        with os.fdopen(fd, "wb") as fh:
            fh.write((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError as e:
        raise Die("can't write %s (%s); it is unchanged. Is Copilot holding it, or the folder read-only?"
                  % (path, e.strerror or e)) from None
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def run(root: str, plugin: str, do_write: bool) -> int:
    folder = copilot_dir(root)
    if not os.path.isdir(sourcelib.native(folder)):
        raise Die("no Copilot folder %s: start Copilot once first." % folder)
    path = sourcelib.native(folder + "/" + FILE)
    old, data = load(path)
    idents, mcps, skips = wanted(root, plugin)
    k, ids, ms = missing(data, location_key(root), idents, mcps)
    out = ["Copilot's saved approvals: %s" % path, "Location: %s" % k]
    out += ["Add: commands %s" % ", ".join(ids)] if ids else []
    out += ["Add: mcp %s/%s" % (m["serverName"], m["toolName"]) for m in ms]
    out += ["Skip: %s (%s)" % s for s in skips]
    n = len(ids) + len(ms)
    if not n:
        sourcelib.out("\n".join([*out, "Up to date: nothing to add."]))
        return 0
    if not do_write:
        sourcelib.out("\n".join([*out, "%d approval(s) to add; run again with --write to add them." % n]))
        return 1
    entry = data["locations"].setdefault(k, {})
    apps = entry.setdefault("tool_approvals", [])
    apps += ([{"kind": "commands", "commandIdentifiers": ids}] if ids else []) + ms
    write(path, old, data)
    sourcelib.out("\n".join([*out, "Added %d approval(s)%s." % (n, "; the old file is %s.bak" % path if old else "")]))
    return 0


def terminal_line(shown: str) -> str:
    """The copilot-allows --write line for the plugin folder as given
    (shown: a Git Bash /c/... too), as the session context's {wiki} line
    names it (save.call_root: C:/... on Windows)."""
    croot, bad = save.call_root(shown)
    return ("`%s copilot-allows --write`" % save.wiki_call(croot) if not bad else
            "the plugin's `scripts/wiki.py copilot-allows --write` (its path %s, so no line is given)" % bad)


def report(root: str, plugin: str, shown: str | None = None) -> list[tuple[str, str, str]]:
    """wiki-check's line, (level OK/INFO, text, ""), as wiki_settings.report,
    for the plugin at plugin (native) shown as shown (default: plugin):
    none without a Copilot folder (a machine without Copilot), or without
    its file when there is nothing to add; OK when the
    wiki's location has every approval the command would add; else INFO,
    with the terminal line, or why the file can't be compared (a refusal of
    the command's). Read-only, so it also runs inside a session."""
    try:
        folder = copilot_dir(root)
        if not os.path.isdir(sourcelib.native(folder)):
            return []
        path = sourcelib.native(folder + "/" + FILE)
        old, data = load(path)
        idents, mcps, _ = wanted(root, plugin)
        if old is None and not idents and not mcps:
            return []  # no file, and nothing to add to one
        _, ids, ms = missing(data, location_key(root), idents, mcps)
    except Die as e:
        why = re.sub(r"; nothing written\.\Z", ".", str(e))
        return [("INFO", "Copilot's saved approvals can't be compared with the wiki's allows: %s" % why, "")]
    if not ids and not ms:
        return [("OK", "Copilot's saved approvals (%s) have the wiki's allows" % path, "")]
    line = terminal_line(plugin if shown is None else shown)
    n = len(ids) + len(ms)
    return [("INFO", "Copilot's saved approvals lack %d approval%s the wiki's allows and bindings give; Copilot will "
             "ask for them. Run in a terminal outside the session, from inside the wiki: %s"
             % (n, "" if n == 1 else "s", line), "")]


def _main(argv: list[str]) -> int:
    if argv not in ([], ["--write"]):
        sourcelib.err("usage: wiki.py copilot-allows [--write]")
        return 2
    if any(os.environ.get(v) for v in SESSION_VARS):
        sourcelib.err("copilot-allows: run this in a terminal outside Claude Code and Copilot CLI; it writes "
                      "Copilot's saved approvals.")
        return 2
    try:
        return run(wiki_root(), contract.PLUGIN, argv == ["--write"])
    except Die as e:
        sourcelib.err("copilot-allows: %s" % e)
        return 2


def main(argv: list[str]) -> int:
    return sourcelib.run_main("copilot-allows", _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
