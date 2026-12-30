"""wc_serve.py: one wiki-context server process, a wc_mcp.Handler.

Whether it answers here at all (--repo), the wikis it reads, a call from its
arguments to its text, and the call log. Everything outside itself goes
through a World. The server stays up whatever is wrong with its
registration: each call then says what to fix, and never names an absolute
folder. An error is not remembered, so a folder put right works at the next
call.
"""

from __future__ import annotations

import os
import re
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from time import monotonic
from typing import TYPE_CHECKING

import wc_git
import wc_log
import wc_render
import wc_repo
import wc_tools
from wc_mcp import NAME, Client, Reply
from wc_pages import (
    DEFAULT_REF,
    DRIVE,
    E_BAD_REF,
    E_NOT_IN_CLONE,
    Commit,
    Config,
    Source,
    ToolError,
    one_line,
)
from wc_queries import Ctx
from wc_render import SERVER_VERSION
from wc_repo import Head, Place

if TYPE_CHECKING:
    from wc_log import Seen, Session
    from wc_render import Answer, ToolResult
    from wc_tools import Tool

DEBUG = "WIKI_CONTEXT_DEBUG"
PROJECT = "CLAUDE_PROJECT_DIR"

AGAIN, CONFIGURE = "run setup again", "run /plugin configure"
WIKIS_MOST = 8

KEY_REFUSED = "--cite-key is refused: letters, digits, '.', '_' and '-' only"
KEY_FOR_ONE = "--cite-key is for one wiki: with several, each wiki's key is its folder's name"
KEY_TWICE = "--wiki gives two wikis the cite key {key}: rename one of the folders"
TOO_MANY = f"--wiki names {{n}} wikis: at most {WIKIS_MOST}"
E_NO_NAME = f"{NAME}'s --repo names no repository; {{again}}"
E_OUTSIDE = f"{NAME} is set up for {{repos}}; not this folder"
E_NO_WIKI = f"{NAME} has no wiki: its registration needs --wiki <folder>; {{again}}"
REF_FIX = f"; correct --ref in {NAME}'s registration"
E_INTERNAL = f"{NAME} hit an internal error ({{error}}); {DEBUG}=1 writes the details to its stderr"
E_BY_KIND = {
    wc_git.NO_FOLDER: f"the wiki folder in {NAME}'s registration is not there; "
                      "{again} with the wiki's folder",
    wc_git.NOT_CLONE: f"the wiki folder in {NAME}'s registration is not a git clone; "
                      "{again} with the wiki's clone",
    wc_git.NOT_TOP: f"the wiki folder in {NAME}'s registration is inside a git clone; "
                    "{again} with the clone's top folder",
    wc_git.NO_GIT: "git not found on PATH; install git and start a new session",
}
NO_LOG = f"{NAME}: no call log: {{why}}"

_CITE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_NOT_IN_KEY = re.compile(r"[^A-Za-z0-9._-]+")
_PLAIN_REPO = re.compile(r"[^/\\:@][^\\:@]*")


@dataclass(frozen=True)
class Setup:
    wikis: tuple[str, ...] = ()  # absolute, forward slashes; () when none was given
    ref: str = DEFAULT_REF  # of every wiki
    cite_key: str = "team"  # one wiki's; several have their folders' names
    repos: tuple[str, ...] = ()  # as given
    again: str = AGAIN  # how the user puts a wrong value right


@dataclass(frozen=True)
class World:
    """What the server does outside itself; a test gives its own."""

    open_wiki: Callable[[Config], Source | ToolError]
    wiki_there: Callable[[str], bool]  # the folder and its .git exist; no process
    find: Callable[[], Place | ToolError | None]
    head: Callable[[Place], Head]
    roots: Callable[[Place | None], tuple[str, ...]]
    append: Callable[[str, str, Mapping[str, object], float], str]  # (the wiki's folder, file, record, wait)
    now: Callable[[], str]  # the log's time
    clock: Callable[[], float]  # seconds, monotonic
    warn: Callable[[str], None]  # one line to stderr (with debug also a traceback)
    debug: bool = False  # WIKI_CONTEXT_DEBUG


def items(text: str) -> tuple[str, ...]:
    """A plugin setting's list as the client passes it, joined by commas;
    ("",) for an empty one, which is not the same as none given."""
    return tuple(filter(None, map(str.strip, text.split(",")))) or ("",)


def cite_key_ok(key: str) -> bool:
    return _CITE_KEY.fullmatch(key) is not None


def folder_key(name: str) -> str:
    """A wiki folder's name as a cite key."""
    return _NOT_IN_KEY.sub("-", name).strip("._-") or "wiki"


def configs(setup: Setup) -> tuple[Config, ...]:
    """Each wiki to read; without one, a Config with no folder."""
    if len(setup.wikis) < 2:
        return (Config(next(iter(setup.wikis), ""), setup.ref, setup.cite_key),)
    named = (Config(folder, setup.ref) for folder in setup.wikis)
    return tuple(replace(config, cite_key=folder_key(config.name)) for config in named)


def fault(setup: Setup) -> str:
    """What keeps these values from working whatever the folders hold, from
    the option's name on; "" for nothing."""
    if len(setup.wikis) < 2:
        return "" if cite_key_ok(setup.cite_key) else KEY_REFUSED
    if len(setup.wikis) > WIKIS_MOST:
        return TOO_MANY.format(n=len(setup.wikis))
    if setup.cite_key != Setup.cite_key:
        return KEY_FOR_ONE
    keys = [config.cite_key for config in configs(setup)]
    folded = [key.casefold() for key in keys]
    twice = next((key for n, key in enumerate(keys) if folded[n] in folded[:n]), "")
    return KEY_TWICE.format(key=twice) if twice else ""


def project_folder(env: Mapping[str, str], cwd: str, real_path: Callable[[str], str] = wc_git.real_path) -> str:
    """The session's folder as the client spells it, so that an absolute path
    below it is recognised: CLAUDE_PROJECT_DIR; without one (Copilot) PWD, when
    it is the working folder, whose own links the system has resolved."""
    if given := env.get(PROJECT):
        return given
    pwd = env.get("PWD", "")
    return pwd if cwd and os.path.isabs(pwd) and real_path(pwd) == real_path(cwd) else cwd


def real_world(setup: Setup, env: Mapping[str, str], cwd: str, warn: Callable[[str], None]) -> World:
    """cwd: "" when the working folder is gone. It never reaches git, which
    takes `-C ""` as the current folder."""
    logs = {config.folder: wc_log.target(env, config.name) for config in configs(setup)}
    project = project_folder(env, cwd)

    def open_wiki(config: Config) -> Source | ToolError:
        if not os.path.isabs(config.folder):  # a relative --wiki, and no working folder to put before it
            return ToolError(wc_git.E_NO_FOLDER.format(folder=config.folder), wc_git.NO_FOLDER)
        return wc_git.open_clone(config)

    def find() -> Place | ToolError | None:
        if not cwd:
            return None
        git = wc_git.git_path()
        return wc_repo.find(git, cwd) if git else ToolError(wc_git.E_NO_GIT, wc_git.NO_GIT)

    def head(place: Place) -> Head:
        git = wc_git.git_path()
        return wc_repo.head(git, place.top) if git else Head()

    def roots(place: Place | None) -> tuple[str, ...]:
        return wc_repo.roots(wc_git.git_path() or "git", place, project)

    def append(folder: str, file: str, record: Mapping[str, object], wait: float) -> str:
        log = logs[folder]
        return wc_log.append(log.folder, file, record, wait) if log.folder else log.why

    return World(
        open_wiki=open_wiki,
        wiki_there=lambda folder: os.path.isdir(folder) and os.path.exists(os.path.join(folder, ".git")),
        find=find, head=head, roots=roots, append=append,
        now=lambda: datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        clock=monotonic, warn=warn, debug=bool(env.get(DEBUG)))


def _shown_repo(repo: str) -> str:
    """A --repo value for a tool error: as given, but of a URL or an absolute
    folder, which could show a password or a user's folder, the last two parts."""
    return repo if _PLAIN_REPO.fullmatch(repo) else "/".join(wc_repo.segments(repo)[-2:])


def _absolute(path: str) -> bool:
    return path.startswith(("/", "\\")) or DRIVE.match(path) is not None


def _names_absolute(args: Mapping[str, object]) -> bool:
    paths = args.get("paths")
    return isinstance(paths, list) and any(map(_absolute, paths))


def _outcome(tool: Tool, result: ToolResult | ToolError, ms: int) -> wc_log.Outcome:
    if isinstance(result, ToolError):
        return wc_log.Outcome("error", error=result.message, ms=ms)
    empty = tool.name in (wc_tools.CONTEXT, wc_tools.SEARCH) and not result.pages
    return wc_log.Outcome("empty" if empty else "ok", result.commit, result.pages, result.tiers, result.cut, ms=ms)


class Server:
    def __init__(self, setup: Setup, session: Session, world: World) -> None:
        self._configs = configs(setup)
        self._tools = wc_tools.tools(tuple(dict.fromkeys(config.cite_key for config in self._configs)))
        self.tools: Sequence[Mapping[str, object]] = wc_tools.listing(self._tools)
        self.instructions = wc_tools.INSTRUCTIONS
        self.version = SERVER_VERSION
        self._setup = setup
        self._session = session
        self._world = world
        self._sources: dict[str, Source] = {}  # by the wiki's folder
        self._place: Place | None = None
        self._placed = False  # _place is settled for the process
        self._start_due = False  # the client said hello, and no full start line was tried yet
        self._started: set[str] = set()  # the wikis, by folder, whose log has the start line
        self._no_wait_until = float("-inf")  # after giving up on a held log lock
        self._warned = False

    # --- wc_mcp.Handler ---

    def start(self, client: Client) -> None:
        with self._outliving():
            self._session = replace(self._session, client=client.name, client_version=client.version,
                                    protocol=client.protocol)
            self._start_due = True
            place = self._locate()
            if isinstance(place, ToolError):
                self._append_to_each(wc_log.outside_start(self._world.now()))
            else:
                self._log_start(self._seen(place))

    def call(self, name: str, arguments: object) -> Reply | None:
        tool = next((tool for tool in self._tools if tool.name == name), None)
        if tool is None:
            return None
        began = self._world.clock()
        seen, given = wc_log.Seen(), dict[str, object]()
        outside = bool(self._setup.repos)  # until the folder is known to match
        answers: Sequence[Answer]
        try:
            place = self._locate()
            if isinstance(place, ToolError):
                answers = self._from_each(place)
            else:
                outside = False
                seen = self._seen(place)
                args = self._checked(tool, arguments)
                given = wc_tools.logged(tool, arguments)
                answers = (self._from_each(args) if isinstance(args, ToolError)
                           else self._answers(tool, args, place))
        except Exception as e:  # noqa: BLE001  (the server outlives any call)
            self._explain()
            answers = self._from_each(ToolError(E_INTERNAL.format(error=type(e).__name__)))
        with self._outliving():
            if outside:
                self._append_to_each(wc_log.outside_call(self._world.now(), tool.name))
            else:
                ms = round((self._world.clock() - began) * 1000)
                self._log_call(seen, (tool.name, given),
                               [(config, _outcome(tool, result, ms)) for config, result in answers])
        text, is_error = wc_render.answer(answers)
        return Reply(text, is_error=is_error)

    def end(self) -> None:
        with self._outliving():
            for config in self._configs:
                if config.folder in self._started:
                    self._append(config, wc_log.end_record(self._world.now(), self._session))

    # --- where the call comes from ---

    def _reads_for_a_wiki(self) -> bool:
        """Another wiki's wrapper is the client: its working folder says nothing."""
        return self._session.client == wc_log.SOURCE_CLIENT and not self._setup.repos

    def _locate(self) -> Place | ToolError | None:
        """The code repository; None outside one; a ToolError when --repo
        refuses this folder, or git couldn't tell. A match is kept, a refusal
        never: the repository can appear, or get its origin."""
        if self._placed:
            return self._place
        if self._setup.repos:
            return self._match()
        if self._reads_for_a_wiki():
            return None
        found = self._world.find()
        if isinstance(found, ToolError):
            return None
        self._place, self._placed = found, True
        return found

    def _match(self) -> Place | ToolError:
        repos = [repo for repo in self._setup.repos if wc_repo.segments(repo)]
        if not repos:
            return ToolError(E_NO_NAME.format(again=self._setup.again))
        found = self._world.find()
        if isinstance(found, ToolError):
            return self._said(found)
        if found is None or not wc_repo.matches(repos, found):
            return ToolError(one_line(E_OUTSIDE.format(repos=", ".join(map(_shown_repo, repos)))))
        self._place, self._placed = found, True
        return found

    def _seen(self, place: Place | None) -> Seen:
        if place is None:
            return wc_log.Seen()
        head = self._world.head(place)
        return wc_log.Seen(place.folder, head.branch, head.sha)

    # --- the call ---

    def _checked(self, tool: Tool, arguments: object) -> dict[str, object] | ToolError:
        if wrong := fault(self._setup):
            return ToolError(f"{NAME}'s {wrong}; {self._setup.again}")
        return wc_tools.arguments(tool, arguments)

    def _from_each(self, error: ToolError) -> list[Answer]:
        return [(config, error) for config in self._configs]

    def _answers(self, tool: Tool, args: Mapping[str, object], place: Place | None) -> list[Answer]:
        """What each wiki asked says: the one that `wiki` names, else all."""
        asked = [config for config in self._configs if args.get(wc_tools.WIKI) in (None, config.cite_key)]
        needs_roots = _names_absolute(args) and not self._reads_for_a_wiki()
        roots = self._world.roots(place) if needs_roots else ()

        def answer(config: Config) -> ToolResult | ToolError:
            source = self._wiki(config)
            if isinstance(source, ToolError):
                return source
            ctx = Ctx(source, config, roots, share=len(asked), keyed=len(self._configs) > 1,
                      is_here=lambda repository: place is not None and wc_repo.matches([repository], place))
            result = wc_tools.run(ctx, tool.name, args)
            if not isinstance(result, ToolError):
                return result
            return self._said(result, REF_FIX if self._blames_ref(result, args) else "")

        return [(config, answer(config)) for config in asked]

    def _wiki(self, config: Config) -> Source | ToolError:
        """The opened wiki, opened again when its folder went away meanwhile."""
        if not config.folder:
            return ToolError(E_NO_WIKI.format(again=self._setup.again))
        source = self._sources.pop(config.folder, None)
        if source is None or not self._world.wiki_there(config.folder):
            opened = self._world.open_wiki(config)
            if isinstance(opened, ToolError):
                return self._said(opened)
            source = opened
        self._sources[config.folder] = source
        return source

    def _blames_ref(self, error: ToolError, args: Mapping[str, object]) -> bool:
        """Whether error is about the configured ref, not a revision of the call's own."""
        ref = self._setup.ref
        if "rev" in args:
            return False
        return error.message == E_BAD_REF.format(ref=ref) or (
            "at" not in args and error.message == E_NOT_IN_CLONE.format(x=ref))

    def _said(self, error: ToolError, fix: str = "") -> ToolError:
        """error as a tool result says it."""
        known = E_BY_KIND.get(error.kind, "").format(again=self._setup.again)
        return ToolError(known or one_line(error.message) + fix)

    # --- the log ---

    @contextmanager
    def _outliving(self) -> Iterator[None]:
        """The server outlives its log: nothing raised in here leaves."""
        try:
            yield
        except Exception:  # noqa: BLE001  (the server outlives its log)
            self._explain()

    def _explain(self) -> None:
        """The exception being handled, to stderr when asked for."""
        if self._world.debug:
            with suppress(Exception):  # stderr may be closed
                self._world.warn(traceback.format_exc().rstrip("\n"))

    def _append(self, config: Config, record: Mapping[str, object]) -> bool:
        """record to the wiki's log; the first failure is said once on stderr. After
        giving up on a held lock it doesn't wait for one for LOCK_REST seconds."""
        wait = 0.0 if self._world.clock() < self._no_wait_until else wc_log.LOCK_WAIT
        why = self._world.append(config.folder, wc_log.file_for(self._session.client), record, wait)
        if why == wc_log.LOCKED and wait:
            self._no_wait_until = self._world.clock() + wc_log.LOCK_REST
        if why and not self._warned:
            self._warned = True
            self._world.warn(NO_LOG.format(why=why))
        return not why

    def _append_to_each(self, record: Mapping[str, object]) -> None:
        for config in self._configs:
            self._append(config, record)

    def _commit(self, config: Config) -> str:
        source = self._wiki(config)
        commit = source if isinstance(source, ToolError) else source.resolve(config.ref)
        return commit.sha if isinstance(commit, Commit) else ""

    def _log_start(self, seen: Seen) -> None:
        """The start line in each wiki's log; one wiki's failure costs only its own."""
        self._start_due = False
        for config in self._configs:
            with self._outliving():
                record = wc_log.start_record(self._world.now(), self._session, seen, self._commit(config))
                if self._append(config, record):
                    self._started.add(config.folder)

    def _log_call(self, seen: Seen, call: tuple[str, Mapping[str, object]],
                  outcomes: Sequence[tuple[Config, wc_log.Outcome]]) -> None:
        """A line in the log of each wiki asked. A session that began outside
        its repository has its start lines first."""
        if self._start_due:
            self._log_start(seen)
        for config, outcome in outcomes:
            self._append(config, wc_log.call_record(self._world.now(), self._session, seen, call, outcome))
