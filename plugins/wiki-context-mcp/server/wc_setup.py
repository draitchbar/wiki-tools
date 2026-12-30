"""wc_setup.py: how a user registers the wiki-context server in their clients.

setup's text: the lines to run in Claude Code and Copilot CLI, quoted so that
PowerShell, cmd and Git Bash read them alike; it changes nothing itself. And
the other way round, for check: the server's registrations in the clients'
settings files, and what in each is no longer there. Those files hold private
things, so only found sees their content, and it keeps no more than the
command and arguments of the entry wiki-context.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass

import wc_git
import wc_log
import wc_repo
from wc_mcp import NAME
from wc_pages import Commit, one_line, with_slashes
from wc_serve import Setup, fault

CLAUDE, COPILOT = "Claude Code", "Copilot CLI"
USER, ONE_FOLDER = "user", "one folder"
ENTRY = "wiki_context.py"
Parse = Callable[[Sequence[str]], tuple[str, Mapping[str, tuple[str, ...]]] | None]  # wc_cli.parse
FLAGS = ("-I", "-S", "-X", "utf8")

E_NO_NAME = '--repo "{value}" names no repository'
E_CHARACTER = "{what} has the character {character}, which PowerShell, cmd and Git Bash don't read alike: {fix}"

_NEW_ENOUGH = "import sys; sys.exit(sys.version_info < (3, 11))"
_BARE = re.compile(r"[A-Za-z0-9_./:=+-][A-Za-z0-9_./:=@+-]*")
# PowerShell takes the curly double quotes for plain ones. It also drops the
# quotes of a word without a space when it starts a .cmd, and cmd then reads
# ^ | < > and & itself. & stays allowed: folders have it (R&D), and there the
# line fails with an error instead of passing another value.
_UNWRITABLE = re.compile('["$`%!^|<>\u201c\u201d\u201e\x00-\x1f\x7f-\x9f\u2028\u2029]|\\\\\\Z')


@dataclass(frozen=True)
class Plan:
    python: tuple[str, ...]  # ("py", "-3"), ("python3",) or (absolute path,)
    script: str  # wiki_context.py's real path, forward slashes
    setup: Setup
    commit: Commit


@dataclass(frozen=True)
class Registration:
    client: str  # CLAUDE or COPILOT
    scope: str  # USER or ONE_FOLDER
    command: str
    args: tuple[str, ...]


# --- setup ---------------------------------------------------------------------------------

def usable(words: tuple[str, ...]) -> bool:
    """Whether words start a Python new enough for the server: one process."""
    path = wc_git.tool_path(words[0])
    return path is not None and wc_git.run([path, *words[1:], "-c", _NEW_ENOUGH]).code == 0


def python(windows: bool, usable: Callable[[tuple[str, ...]], bool], executable: str) -> tuple[str, ...]:
    """The Python to register: by name, since its path moves with updates,
    else this one. Never python3 on Windows, where it can be the Store's alias."""
    named = ("py", "-3") if windows else ("python3",)
    if usable(named):
        return named
    return (with_slashes(executable, windows),)


def _ref_option(setup: Setup) -> tuple[str, ...]:
    return () if setup.ref == Setup.ref else ("--ref", setup.ref)


def _wiki_options(setup: Setup) -> tuple[str, ...]:
    return tuple(word for wiki in setup.wikis for word in ("--wiki", wiki))


def command(plan: Plan) -> tuple[str, ...]:
    """The server's whole command line."""
    setup = plan.setup
    return (*plan.python, *FLAGS, plan.script, "serve", *_wiki_options(setup),
            *(word for repo in setup.repos for word in ("--repo", repo)), *_ref_option(setup),
            *(() if setup.cite_key == Setup.cite_key else ("--cite-key", setup.cite_key)))


def unwritable(value: str) -> str:
    """The first character Windows' shells don't share, "" for none."""
    found = _UNWRITABLE.search(value)
    return found.group() if found else ""


def refusal(setup: Setup, script: str, python: Sequence[str], windows: bool) -> str:
    """Why these values can't be registered, "" when they can: the options in
    the usage's order, then this clone's path and Python's."""
    def character(what: str, value: str, fix: str) -> Iterator[str]:
        if windows and (bad := unwritable(value)):
            yield E_CHARACTER.format(what=what, character=one_line(bad), fix=fix)

    def every() -> Iterator[str]:
        other_value = "use a value without it"
        for wiki in setup.wikis:
            yield from character("--wiki", wiki, other_value)
        for repo in setup.repos:
            if not wc_repo.segments(repo):
                yield E_NO_NAME.format(value=one_line(repo))
            yield from character("--repo", repo, other_value)
        yield from character("--ref", setup.ref, other_value)
        if wrong := fault(setup):
            yield wrong
        yield from character(f"the path of {ENTRY}", script, "use a clone in another folder")
        yield from character("the path of Python", python[0], "use another Python")

    return next(every(), "")


def line(words: Sequence[str], windows: bool) -> str:
    """words as one command line; on Windows one that PowerShell, cmd and Git
    Bash read alike. A bare -- is quoted there: PowerShell drops it on the way
    to a .ps1, which an npm install of a client makes."""
    if not windows:
        return shlex.join(words)
    return " ".join(word if _BARE.fullmatch(word) and word != "--" else f'"{word}"' for word in words)


def text(plan: Plan, windows: bool) -> str:
    """What setup prints."""
    server = command(plan)
    shells = " (PowerShell, cmd or Git Bash)" if windows else ""
    copilot = ("mcp", "add", NAME, "--", *server)
    entry = {"type": "local", "command": server[0], "args": server[1:], "tools": ["*"]}
    check = line((*plan.python, *FLAGS, plan.script, "check", *_wiki_options(plan.setup),
                  *_ref_option(plan.setup)), windows)

    def claude(scope: str) -> str:
        return line(("claude", "mcp", "add", "--scope", scope, NAME, "--", *server), windows)

    return "\n".join((
        "Nothing was changed: run the lines you want yourself.",
        f"wiki: {one_line(plan.setup.wikis[0])} at {plan.commit.sha[:12]} ({plan.commit.date})",
        f"answers only in: {', '.join(map(one_line, plan.setup.repos))}",
        "",
        f"Claude Code, in every folder{shells}:",
        f"  {claude('user')}",
        "Claude Code, in one folder only (run it there):",
        f"  {claude('local')}",
        "",
        f"Copilot CLI, in every folder{shells}:",
        f"  {line(('copilot', *copilot), windows)}",
        "  If you start it as `gh copilot`:",
        f"  {line(('gh', 'copilot', '--', *copilot), windows)}",
        'Copilot CLI, for one session: save the next line as a file and start `copilot --additional-mcp-config "@<file>"`:',
        f"  {json.dumps({'mcpServers': {NAME: entry}})}",
        "",
        "A name that is already there is refused. Remove it first:",
        f"  claude mcp remove --scope user {NAME}",
        f"  copilot mcp remove {NAME}",
        "Then start a new session. To check the wiki and the registrations later:",
        f"  {check}",
        *(["  In PowerShell, put & and a space before it."] if check.startswith('"') else []),
        ""))


# --- check's registrations -----------------------------------------------------------------

def config_files(env: Mapping[str, str], windows: bool) -> tuple[tuple[str, str], ...]:
    """(client, the settings file it keeps its servers in)."""
    home = wc_log.home(env, windows)
    folders = ((CLAUDE, env.get("CLAUDE_CONFIG_DIR") or home, ".claude.json"),
               (COPILOT, env.get("COPILOT_HOME") or (home and f"{home}/.copilot"), "mcp-config.json"))
    return tuple((client, f"{folder}/{name}") for client, folder, name in folders if folder)


def read_config(path: str) -> bytes | None:
    """A settings file's bytes: a missing one's are those of one without
    servers; None when it can't be opened."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except (FileNotFoundError, NotADirectoryError):
        return b"{}"
    except OSError:
        return None


def there(path: str) -> bool:
    """Whether path exists; a name the system can't look up (a NUL in it) doesn't."""
    try:
        return os.path.exists(path)
    except (OSError, ValueError):
        return False


def on_path(name: str) -> bool:
    """Whether the program name is on PATH; one that can't be looked up isn't."""
    try:
        return wc_git.tool_path(name) is not None
    except (OSError, ValueError):
        return False


def _object(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _registration(client: str, scope: str, entry: object) -> Registration:
    given = _object(entry)
    command, args = given.get("command"), given.get("args")
    if isinstance(command, str) and isinstance(args, list) and all(isinstance(arg, str) for arg in args):
        return Registration(client, scope, command, tuple(args))
    return Registration(client, scope, "", ())


def found(client: str, data: bytes) -> tuple[Registration, ...] | None:
    """The server's registrations in a client's settings file; None when it
    can't be read. Of Claude Code's folders not which one it is."""
    try:
        config = _object(json.loads(data.decode("utf-8-sig")))
        projects = _object(config.get("projects")) if client == CLAUDE else {}
        holders = ((USER, config), *((ONE_FOLDER, _object(project)) for project in projects.values()))
        servers = ((scope, _object(holder.get("mcpServers"))) for scope, holder in holders)
        return tuple(_registration(client, scope, named[NAME]) for scope, named in servers if NAME in named)
    except Exception:  # noqa: BLE001  (whatever the file holds, check goes on and quotes none of it)
        return None


def _shown(value: str) -> str:
    """value on one line, and writable: JSON can hold half a character."""
    return one_line(value.encode("utf-8", "replace").decode("utf-8"))


def problem(reg: Registration, there: Callable[[str], bool], on_path: Callable[[str], bool], parse: Parse) -> str:
    """What keeps a registration from working, "" when nothing does."""
    at = next((n for n, arg in enumerate(reg.args) if re.split(r"[/\\]", arg)[-1] == ENTRY), None)
    if at is None:
        return f"it starts no {ENTRY}"
    script, words = reg.args[at], reg.args[at + 1:]
    is_path = "/" in reg.command or "\\" in reg.command
    if not (there if is_path else on_path)(reg.command):
        return f"{_shown(reg.command)} is not there"
    if not there(script):
        return f"{_shown(script)} is not there"
    after = reg.args[reg.args.index("--wiki") + 1:] if "--wiki" in reg.args else ()
    if not after:
        return "it names no --wiki"
    if not there(after[0]):
        return f"{_shown(after[0])} is not there"
    parsed = parse(words)
    return "" if parsed and parsed[0] == "serve" else "it doesn't start serve with options it knows"


def registrations(files: Sequence[tuple[str, tuple[Registration, ...] | None]], there: Callable[[str], bool],
                  on_path: Callable[[str], bool], parse: Parse) -> str:
    """check's last lines; files: each client and what found gave for it."""
    regs = [reg for _, in_file in files for reg in in_file or ()]
    problems = [problem(reg, there, on_path, parse) for reg in regs]
    return "".join(f"{row}\n" for row in (
        f"registrations: {len(regs) or 'none'}",
        *(f"  {reg.client} ({reg.scope}): {f'stale: {why}; run setup again' if why else 'ok'}"
          for reg, why in zip(regs, problems, strict=True)),
        *(f"  {client}: its settings file can't be read" for client, in_file in files if in_file is None)))
