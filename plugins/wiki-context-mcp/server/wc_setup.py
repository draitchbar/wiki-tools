"""wc_setup.py: how a user puts the wiki-context server in their clients.

setup's text: the lines to run in Claude Code and Copilot CLI, quoted so that
PowerShell, cmd and Git Bash read them alike; it changes nothing itself. And
the other way round, for check: the plugin in Claude Code's settings, the
server's registrations in both clients', and what in each is no longer there.
Those files hold private things, so only found and installed see their
content: found keeps no more than the command and arguments of the entry
wiki-context, installed the plugin's own three settings and whether it is on.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

import wc_git
import wc_log
import wc_repo
from wc_mcp import NAME
from wc_pages import Commit, one_line, with_slashes
from wc_serve import AGAIN, CONFIGURE, Setup, configs, fault, items

CLAUDE, COPILOT = "Claude Code", "Copilot CLI"
USER, ONE_FOLDER = "user", "one folder"
ENTRY = "wiki_context.py"
TAIL = f"/plugins/wiki-context-mcp/server/{ENTRY}"  # the script in a clone of wiki-tools
REPOSITORY = "draitchbar/wiki-tools"
PLUGIN = "wiki-context-mcp@wiki-tools"
Serves = Callable[[Sequence[str]], Setup | None]  # a serve line's words -> what they set, None for bad usage
PY = ("py", "-3")  # py is also the plugin's own default
FLAGS = ("-I", "-S", "-X", "utf8")

E_NO_NAME = '--repo "{value}" names no repository'
FIRST_LINE = "; the first line only when it doesn't know the marketplace wiki-tools yet:"
BY_HAND = 'register the server by hand: docs/wiki-context.md, "By hand"'
NOT_POSSIBLE = f"not possible: the plugin's settings are split at commas, and a value has one; instead, {BY_HAND}"
NO_SETTING = ("The plugin has no setting for --ref or --cite-key: Claude Code then reads HEAD, "
              f"and cites one wiki as Wiki team; to set them, {BY_HAND}")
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
    commits: tuple[Commit, ...]  # one for each wiki


@dataclass(frozen=True)
class Registration:
    client: str  # CLAUDE or COPILOT
    scope: str  # USER or ONE_FOLDER
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True)
class Installed:
    """The plugin in Claude Code's user settings, its values as the server gets
    them; they are kept there in whatever scope the plugin is on."""

    on: bool  # for the user, so in every folder
    python: str
    wikis: tuple[str, ...]  # ("",) when not filled in, like repos
    repos: tuple[str, ...]


# --- setup ---------------------------------------------------------------------------------

def usable(words: tuple[str, ...]) -> bool:
    """Whether words start a Python new enough for the server: one process."""
    path = wc_git.tool_path(words[0])
    return path is not None and wc_git.run([path, *words[1:], "-c", _NEW_ENOUGH]).code == 0


def python(windows: bool, usable: Callable[[tuple[str, ...]], bool], executable: str) -> tuple[str, ...]:
    """The Python to register: by name, since its path moves with updates,
    else this one. Never python3 on Windows, where it can be the Store's alias."""
    named = PY if windows else ("python3",)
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


def marketplace(script: str) -> str:
    """What a client adds to know the plugin: this clone, else (the script is
    an installed copy) the repository."""
    clone = script.removesuffix(TAIL)
    return REPOSITORY if clone == script else clone


def _install(plan: Plan) -> tuple[str, ...]:
    """Claude Code's command that installs the plugin with its settings."""
    settings = {"wikis": ",".join(plan.setup.wikis), "repos": ",".join(plan.setup.repos),
                **({} if plan.python == PY else {"python": plan.python[0]})}
    return ("claude", "plugin", "install", PLUGIN, "--scope", USER,
            *(word for name, value in settings.items() for word in ("--config", f"{name}={value}")))


def _remove_claude(scope: str) -> tuple[str, ...]:
    """Claude Code's command that removes a registration made in scope."""
    return ("claude", "mcp", "remove", "--scope", "local" if scope == ONE_FOLDER else "user", NAME)


def _claude_lines(plan: Plan, shells: str, shown: Callable[[Sequence[str]], str]) -> tuple[str, ...]:
    setup = plan.setup
    if any("," in value for value in (*setup.wikis, *setup.repos)):
        return (f"{CLAUDE}:", f"  {NOT_POSSIBLE}")
    left_out = (setup.ref, setup.cite_key) != (Setup.ref, Setup.cite_key)
    return (
        f"{CLAUDE}{shells}{FIRST_LINE}",
        shown(("claude", "plugin", "marketplace", "add", marketplace(plan.script))),
        shown(_install(plan)),
        *([NO_SETTING] if left_out else []),
        "If you once registered the server with `claude mcp add`, remove that, or it runs twice:",
        shown(_remove_claude(USER)))


def _copilot_lines(plan: Plan, shells: str, shown: Callable[[Sequence[str]], str]) -> tuple[str, ...]:
    server = command(plan)
    commands = (("plugin", "marketplace", "add", marketplace(plan.script)), ("plugin", "install", PLUGIN),
                ("mcp", "add", NAME, "--", *server))
    entry = {"type": "local", "command": server[0], "args": server[1:], "tools": ["*"]}
    return (
        f"{COPILOT}{shells}{FIRST_LINE}",
        *(shown(("copilot", *words)) for words in commands),
        "If you start it as `gh copilot`:",
        *(shown(("gh", "copilot", "--", *words)) for words in commands),
        "`mcp add` refuses a name that is already there. Remove it first:",
        shown(("copilot", "mcp", "remove", NAME)),
        f'{COPILOT}, for one session: save the next line as a file and start `copilot --additional-mcp-config "@<file>"`:',
        f"  {json.dumps({'mcpServers': {NAME: entry}})}")


def _wiki_lines(plan: Plan) -> tuple[str, ...]:
    """Each wiki and its commit; of several also the name citations give it."""
    several = len(plan.setup.wikis) > 1
    return tuple(f"wiki: {one_line(config.folder)} at {commit.sha[:12]} ({commit.date})"
                 + (f", cited as Wiki {config.cite_key}" if several else "")
                 for config, commit in zip(configs(plan.setup), plan.commits, strict=True))


def text(plan: Plan, windows: bool) -> str:
    """What setup prints."""
    shells = " (PowerShell, cmd or Git Bash)" if windows else ""
    check = line((*plan.python, *FLAGS, plan.script, "check", *_wiki_options(plan.setup),
                  *_ref_option(plan.setup)), windows)

    def shown(words: Sequence[str]) -> str:
        return f"  {line(words, windows)}"

    return "\n".join((
        "Nothing was changed: run the lines you want yourself.",
        *_wiki_lines(plan),
        f"answers only in: {', '.join(map(one_line, plan.setup.repos))}",
        "",
        *_claude_lines(plan, shells, shown),
        "",
        *_copilot_lines(plan, shells, shown),
        "",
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


def plugin_file(env: Mapping[str, str], windows: bool) -> str:
    """The settings file Claude Code keeps the plugin's settings in, "" without a home."""
    home = wc_log.home(env, windows)
    folder = env.get("CLAUDE_CONFIG_DIR") or (home and f"{home}/.claude")
    return folder and f"{folder}/settings.json"


def read_config(path: str) -> bytes | None:
    """A settings file's bytes: a missing one's are those of an empty
    one; None when it can't be opened."""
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


def _settings(data: bytes) -> Mapping[str, object] | None:
    try:
        return _object(json.loads(data.decode("utf-8-sig")))
    except Exception:  # noqa: BLE001  (whatever the file holds, check goes on and quotes none of it)
        return None


def found(client: str, data: bytes) -> tuple[Registration, ...] | None:
    """The server's registrations in a client's settings file; None when it
    can't be read. Of Claude Code's folders not which one it is."""
    config = _settings(data)
    if config is None:
        return None
    projects = _object(config.get("projects")) if client == CLAUDE else {}
    holders = ((USER, config), *((ONE_FOLDER, _object(project)) for project in projects.values()))
    servers = ((scope, _object(holder.get("mcpServers"))) for scope, holder in holders)
    return tuple(_registration(client, scope, named[NAME]) for scope, named in servers if NAME in named)


def _list_setting(value: object) -> tuple[str, ...]:
    """A list setting as the server gets it: Claude Code joins an array by commas."""
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return items(",".join(value))
    return items(value if isinstance(value, str) else "")


def installed(data: bytes) -> tuple[Installed, ...] | None:
    """The plugin in Claude Code's user settings, () when they don't name it;
    None when they can't be read."""
    settings = _settings(data)
    if settings is None:
        return None
    enabled, configured = (_object(settings.get(key)) for key in ("enabledPlugins", "pluginConfigs"))
    if PLUGIN not in enabled and PLUGIN not in configured:
        return ()
    options = _object(_object(configured.get(PLUGIN)).get("options"))
    python = options.get("python")
    return (Installed(enabled.get(PLUGIN) is True, python if isinstance(python, str) and python else PY[0],
                      _list_setting(options.get("wikis")), _list_setting(options.get("repos"))),)


def _shown(value: str) -> str:
    """value on one line, and writable: JSON can hold half a character."""
    return one_line(value.encode("utf-8", "replace").decode("utf-8"))


def _program_there(command: str, there: Callable[[str], bool], on_path: Callable[[str], bool]) -> bool:
    return (there if "/" in command or "\\" in command else on_path)(command)


def problem(reg: Registration, there: Callable[[str], bool], on_path: Callable[[str], bool], serves: Serves) -> str:
    """What keeps a registration from working, "" when nothing does."""
    at = next((n for n, arg in enumerate(reg.args) if re.split(r"[/\\]", arg)[-1] == ENTRY), None)
    if at is None:
        return f"it starts no {ENTRY}"
    script, words = reg.args[at], reg.args[at + 1:]
    if not _program_there(reg.command, there, on_path):
        return f"{_shown(reg.command)} is not there"
    if not there(script):
        return f"{_shown(script)} is not there"
    wikis = [after for option, after in pairwise((*reg.args, "")) if option == "--wiki"]
    if not all(wikis) or not wikis:
        return "it names no --wiki"
    if missing := [wiki for wiki in wikis if not there(wiki)]:
        return f"{_shown(missing[0])} is not there"
    setup = serves(words)
    return fault(setup) if setup else "it doesn't start serve with options it knows"


def plugin_problem(plugin: Installed, there: Callable[[str], bool], on_path: Callable[[str], bool],
                   serves: Serves) -> str:
    """What keeps the plugin's server from working, "" when nothing does."""
    if ("",) in (plugin.wikis, plugin.repos):
        return "its settings are not filled in"
    if not _program_there(plugin.python, there, on_path):
        return f"{_shown(plugin.python)} is not there"
    if missing := [wiki for wiki in plugin.wikis if not there(wiki)]:
        return f"{_shown(missing[0])} is not there"
    if nameless := [repo for repo in plugin.repos if not wc_repo.segments(repo)]:
        return f'"{_shown(nameless[0])}" names no repository'
    setup = serves(("serve", "--wikis", ",".join(plugin.wikis), "--repos", ",".join(plugin.repos)))
    return fault(setup) if setup else ""


def _state(why: str, again: str) -> str:
    return f"stale: {why}; {again}" if why else "ok"


def _twice(regs: Sequence[Registration]) -> Iterator[str]:
    """A line for each scope with a registration beside a plugin that works."""
    scopes = {reg.scope for reg in regs if reg.client == CLAUDE}
    for scope, where in ((USER, ""), (ONE_FOLDER, " in that folder")):
        if scope in scopes:
            yield (f"  {CLAUDE} has the server twice: keep the plugin and run "
                   f"`{' '.join(_remove_claude(scope))}`{where}")


def registrations(files: Sequence[tuple[str, tuple[Registration, ...] | None]], plugin: tuple[Installed, ...] | None,
                  there: Callable[[str], bool], on_path: Callable[[str], bool], serves: Serves) -> str:
    """check's last lines; files: each client and what found gave for it."""
    regs = [reg for _, in_file in files for reg in in_file or ()]
    plugins = [(one, plugin_problem(one, there, on_path, serves)) for one in plugin or ()]
    return "".join(f"{row}\n" for row in (
        f"registrations: {len(plugins) + len(regs) or 'none'}",
        *(f"  {CLAUDE} (plugin, {'user' if one.on else 'not on for the user'}): "
          f"{_state(why, CONFIGURE)}" for one, why in plugins),
        *(f"  {reg.client} ({reg.scope}): {_state(problem(reg, there, on_path, serves), AGAIN)}" for reg in regs),
        *([f"  {CLAUDE}: its settings.json can't be read"] if plugin is None else []),
        *(f"  {client}: its settings file can't be read" for client, in_file in files if in_file is None),
        *(_twice(regs) if any(one.on and not why for one, why in plugins) else ())))
