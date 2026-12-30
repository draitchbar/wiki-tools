"""wc_cli.py: wiki_context.py's commands, their options and output.

serve, setup, check and log-summary, each an op_*; wiki_context.py's docstring says
what they do and their exit codes.
"""

from __future__ import annotations

import errno
import os
import secrets
import sys
from datetime import date
from typing import TYPE_CHECKING, TextIO

import wc_check
import wc_git
import wc_log
import wc_mcp
import wc_render
import wc_serve
import wc_setup
import wc_summary
from wc_git import WINDOWS
from wc_pages import Config, ToolError, with_slashes

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from wc_render import CheckReport

NAME = wc_mcp.NAME
USAGE = """\
usage: wiki_context.py serve [--wiki <folder>]... [--ref <ref>] [--cite-key <key>] [--repo <owner/name>]...
       wiki_context.py serve --wikis <folder>,... --repos <owner/name>,...
       wiki_context.py setup --wiki <folder>... --repo <owner/name>... [--ref <ref>] [--cite-key <key>]
       wiki_context.py check --wiki <folder>... [--ref <ref>]
       wiki_context.py log-summary [--wiki <folder>] [--since <YYYY-MM-DD>] [--by-branch]
"""
HELP = ("-h", "--help")

ONCE, REPEATED, LIST, FLAG = "once", "repeated", "list", "flag"
OPTIONS = {
    "serve": {"--wiki": REPEATED, "--ref": ONCE, "--cite-key": ONCE, "--repo": REPEATED,
              "--wikis": LIST, "--repos": LIST},
    "setup": {"--wiki": REPEATED, "--repo": REPEATED, "--ref": ONCE, "--cite-key": ONCE},
    "check": {"--wiki": REPEATED, "--ref": ONCE},
    "log-summary": {"--wiki": ONCE, "--since": ONCE, "--by-branch": FLAG},
}
REQUIRED = {"setup": ("--wiki", "--repo"), "check": ("--wiki",)}
SCRIPT = with_slashes(os.path.join(os.path.dirname(os.path.realpath(__file__)), wc_setup.ENTRY), WINDOWS)

LOG_OFF = f"the call log is off ({wc_log.ENV}={wc_log.OFF})\n"
NO_LOG = "no call log: {why}\n"
READER_GONE = (errno.EPIPE, errno.EINVAL)  # EINVAL: Windows' name for it

Options = dict[str, tuple[str, ...]]


def _is_day(text: str) -> bool:
    """A date as YYYY-MM-DD; fromisoformat alone also takes 2026-W01-1."""
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def _options(kinds: Mapping[str, str], words: Sequence[str]) -> Options | None:
    """words as options, separate words only: each of kinds, each once but a
    REPEATED one, a value neither empty nor an option's (a leading -). A
    LIST's is any one word: a plugin setting nobody filled in arrives empty."""
    found: Options = {}
    rest = iter(words)
    for name in rest:
        kind = kinds.get(name)
        if kind is None or (name in found and kind != REPEATED):
            return None
        if kind == FLAG:
            found[name] = ()
            continue
        value = next(rest, None)
        if value is None or (kind != LIST and (not value or value.startswith("-"))):
            return None
        found[name] = (*found.get(name, ()), value)
    return found


def parse(argv: Sequence[str]) -> tuple[str, Options] | None:
    """(command, option -> its values, () for a flag); None for bad usage."""
    command = argv[0] if argv else ""
    found = _options(OPTIONS[command], argv[1:]) if command in OPTIONS else None
    if found is None or any(name not in found for name in REQUIRED.get(command, ())):
        return None
    return (command, found) if all(map(_is_day, found.get("--since", ()))) else None


def _asks_help(argv: Sequence[str]) -> bool:
    """-h or --help, alone or after a command."""
    before = argv[:-1]
    return bool(argv) and argv[-1] in HELP and (not before or (len(before) == 1 and before[0] in OPTIONS))


def emit(stream: TextIO, text: str) -> None:
    """text to stdout or stderr: to a console as text, which Python writes in
    Unicode on Windows; else as UTF-8 with LF line ends on every platform,
    whatever the encoding (a Windows text stream writes CRLF)."""
    if getattr(stream, "isatty", bool)():
        stream.write(text)
    else:
        stream.buffer.write(text.encode("utf-8"))
    stream.flush()


def error_text(error: ToolError) -> str:
    """A ToolError as check's stderr: its message, then git's detail."""
    detail = f"{NAME}: git said: {error.detail}\n" if error.detail else ""
    return f"{NAME}: {error.message}\n{detail}"


def _value(options: Options, name: str, default: str = "") -> str:
    return next(iter(options.get(name, ())), default)


def _listed(options: Options, name: str) -> tuple[str, ...]:
    """A LIST option's items."""
    return tuple(item for text in options.get(name, ()) for item in wc_serve.items(text))


def _absolute(folder: str) -> str:
    """A relative folder stays as given when the working folder is gone."""
    try:
        return with_slashes(os.path.abspath(folder), WINDOWS)
    except OSError:
        return with_slashes(folder, WINDOWS)


def _once(folders: Sequence[str], windows: bool) -> tuple[str, ...]:
    """Each folder once, as first written; on Windows case doesn't tell two apart."""
    same = [folder.casefold() if windows else folder for folder in folders]
    return tuple(folder for n, folder in enumerate(folders) if same[n] not in same[:n])


def _folders(options: Options) -> tuple[str, ...]:
    """--wiki's and --wikis' folders, absolute, each once."""
    given = (*options.get("--wiki", ()), *_listed(options, "--wikis"))
    return _once([_absolute(folder) for folder in given if folder], WINDOWS)


def _folder(options: Options) -> str:
    """The first of _folders, "" without one."""
    return next(iter(_folders(options)), "")


def _working_folder() -> str:
    """"" when it is gone."""
    try:
        return os.getcwd()
    except OSError:
        return ""


def _to_null_device(stream: TextIO) -> None:
    """For a stream whose reader is gone: Python's own flush at exit would
    fail too, with exit code 120."""
    os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())


def _setup(options: Options) -> wc_serve.Setup:
    default = wc_serve.Setup()
    from_plugin = "--wikis" in options or "--repos" in options
    return wc_serve.Setup(wikis=_folders(options), ref=_value(options, "--ref", default.ref),
                          cite_key=_value(options, "--cite-key", default.cite_key),
                          repos=(*options.get("--repo", ()), *_listed(options, "--repos")),
                          again=wc_serve.CONFIGURE if from_plugin else default.again)


def tell(stream: TextIO, text: str) -> None:
    """emit to a reader who may be gone (`-h | true`): then nobody is left to
    tell, and that is no error. A full disk is one."""
    try:
        emit(stream, text)
    except OSError as e:
        _to_null_device(stream)
        if e.errno not in READER_GONE:
            raise


def op_serve(options: Options) -> int:
    def warn(text: str) -> None:
        tell(sys.stderr, f"{text}\n")

    setup = _setup(options)
    world = wc_serve.real_world(setup, os.environ, _working_folder(), warn)
    server = wc_serve.Server(setup, wc_log.Session(secrets.token_hex(4), os.getpid()), world)
    try:
        if not wc_mcp.serve(sys.stdin.buffer, sys.stdout.buffer, server):
            _to_null_device(sys.stdout)
    except KeyboardInterrupt:
        return 0
    return 0


def _report(config: Config) -> CheckReport | ToolError:
    clone = wc_git.open_clone(config)
    return clone if isinstance(clone, ToolError) else wc_check.check(clone, config)


def _reports(folders: Sequence[str], ref: str) -> tuple[list[CheckReport], list[ToolError]]:
    """The wikis that can be read, and why each other one can't."""
    reports = [_report(Config(folder, ref)) for folder in folders]
    return ([report for report in reports if not isinstance(report, ToolError)],
            [report for report in reports if isinstance(report, ToolError)])


def op_setup(options: Options) -> int:
    setup = _setup(options)
    python = wc_setup.python(WINDOWS, wc_setup.usable, sys.executable)
    if refusal := wc_setup.refusal(setup, SCRIPT, python, WINDOWS):
        emit(sys.stderr, f"{NAME}: {refusal}\n")
        return 2
    reports, errors = _reports(setup.wikis, setup.ref)
    if errors:
        emit(sys.stderr, "".join(map(error_text, errors)))
        return 1
    commits = tuple(report.commit for report in reports)
    tell(sys.stdout, wc_setup.text(wc_setup.Plan(python, SCRIPT, setup, commits), WINDOWS))
    return 0


def _served(words: Sequence[str]) -> wc_serve.Setup | None:
    """What a serve command's words set; None when they aren't one."""
    parsed = parse(words)
    return _setup(parsed[1]) if parsed and parsed[0] == "serve" else None


def _registrations(env: Mapping[str, str]) -> str:
    settings = wc_setup.plugin_file(env, WINDOWS)
    plugin = wc_setup.read_config(settings) if settings else b"{}"
    configs = [(client, wc_setup.read_config(path))
               for client, path in wc_setup.config_files(env, WINDOWS)]
    return wc_setup.registrations(
        [(client, None if data is None else wc_setup.found(client, data)) for client, data in configs],
        None if plugin is None else wc_setup.installed(plugin), wc_setup.there, wc_setup.on_path, _served)


def op_check(options: Options) -> int:
    setup = _setup(options)
    if fault := wc_serve.fault(setup):
        emit(sys.stderr, f"{NAME}: {fault}\n")
        return 2
    reports, errors = _reports(setup.wikis, setup.ref)
    if errors:
        emit(sys.stderr, "".join(map(error_text, errors)))
    if reports:
        tell(sys.stdout, "\n".join(map(wc_render.render_check, reports)) + _registrations(os.environ))
    return 1 if errors else 0


def _log_folders(env: Mapping[str, str], wiki: str) -> tuple[str, ...] | wc_log.Target:
    """The logs to sum up: the one folder WIKI_CONTEXT_LOG names, else that
    wiki's, else every wiki's by name; the Target when there is no log."""
    target = wc_log.target(env, Config(folder=wiki).name)
    if not target.folder:
        return target
    if wiki or env.get(wc_log.ENV, "").strip():
        return (target.folder,)
    every = os.path.dirname(target.folder)
    try:
        names = sorted(os.listdir(every)) if os.path.isdir(every) else []
    except OSError as e:
        return wc_log.Target("", wc_log.reason(e))
    return tuple(folder for name in names if os.path.isdir(folder := f"{every}/{name}"))


def _logs(folder: str) -> tuple[wc_summary.Log, ...]:
    name = os.path.basename(os.path.normpath(folder))
    return tuple(wc_summary.Log(name, file == wc_log.SOURCE_CALLS, *wc_log.read(folder, file))
                 for file in (wc_log.CALLS, wc_log.SOURCE_CALLS))


def op_log_summary(options: Options) -> int:
    folders = _log_folders(os.environ, _folder(options))
    if isinstance(folders, wc_log.Target):
        tell(sys.stdout, NO_LOG.format(why=folders.why) if folders.why else LOG_OFF)
        return 0
    logs = [log for folder in folders for log in _logs(folder)]
    tell(sys.stdout, wc_summary.summary(logs, _value(options, "--since"), by_branch="--by-branch" in options))
    return 0


OPERATIONS = {"serve": op_serve, "setup": op_setup, "check": op_check, "log-summary": op_log_summary}


def main(argv: list[str]) -> int:
    if _asks_help(argv):
        tell(sys.stdout, USAGE)
        return 0
    parsed = parse(argv)
    if parsed is None:
        emit(sys.stderr, f"{NAME}: {USAGE}")
        return 2
    command, options = parsed
    return OPERATIONS[command](options)
