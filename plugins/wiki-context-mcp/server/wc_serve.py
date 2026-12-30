"""wc_serve.py: one wiki-context server process, a wc_mcp.Handler.

Whether it answers here at all (--repo), the wiki it reads, a call from its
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
    from wc_render import ToolResult
    from wc_tools import Tool

DEBUG = "WIKI_CONTEXT_DEBUG"
PROJECT = "CLAUDE_PROJECT_DIR"

E_NO_NAME = f"{NAME}'s --repo names no repository; run setup again"
E_OUTSIDE = f"{NAME} is set up for {{repos}}; not this folder"
E_CITE_KEY = f"{NAME}'s --cite-key is refused: letters, digits, '.', '_' and '-' only; run setup again"
E_NO_WIKI = f"{NAME} has no wiki: its registration needs --wiki <folder>; run setup again"
REF_FIX = f"; correct --ref in {NAME}'s registration"
E_INTERNAL = f"{NAME} hit an internal error ({{error}}); {DEBUG}=1 writes the details to its stderr"
E_BY_KIND = {
    wc_git.NO_FOLDER: f"the wiki folder in {NAME}'s registration is not there; "
                      "run setup again with the wiki's folder",
    wc_git.NOT_CLONE: f"the wiki folder in {NAME}'s registration is not a git clone; "
                      "run setup again with the wiki's clone",
    wc_git.NOT_TOP: f"the wiki folder in {NAME}'s registration is inside a git clone; "
                    "run setup again with the clone's top folder",
    wc_git.NO_GIT: "git not found on PATH; install git and start a new session",
}
NO_LOG = f"{NAME}: no call log: {{why}}"

_CITE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PLAIN_REPO = re.compile(r"[^/\\:@][^\\:@]*")


@dataclass(frozen=True)
class Setup:
    wiki: str = ""  # absolute, forward slashes; "" when none was given
    ref: str = DEFAULT_REF
    cite_key: str = "team"
    repos: tuple[str, ...] = ()  # as given


@dataclass(frozen=True)
class World:
    """What the server does outside itself; a test gives its own."""

    open_wiki: Callable[[Config], Source | ToolError]
    wiki_there: Callable[[str], bool]  # the folder and its .git exist; no process
    find: Callable[[], Place | ToolError | None]
    head: Callable[[Place], Head]
    roots: Callable[[Place | None], tuple[str, ...]]
    append: Callable[[str, Mapping[str, object], float], str]  # (file, record, wait)
    now: Callable[[], str]  # the log's time
    clock: Callable[[], float]  # seconds, monotonic
    warn: Callable[[str], None]  # one line to stderr (with debug also a traceback)
    debug: bool = False  # WIKI_CONTEXT_DEBUG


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
    log = wc_log.target(env, Config(folder=setup.wiki).name)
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

    def append(file: str, record: Mapping[str, object], wait: float) -> str:
        return wc_log.append(log.folder, file, record, wait) if log.folder else log.why

    return World(
        open_wiki=open_wiki,
        wiki_there=lambda folder: os.path.isdir(folder) and os.path.exists(os.path.join(folder, ".git")),
        find=find, head=head, roots=roots, append=append,
        now=lambda: datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        clock=monotonic, warn=warn, debug=bool(env.get(DEBUG)))


def cite_key_ok(key: str) -> bool:
    return _CITE_KEY.fullmatch(key) is not None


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
        self.tools: Sequence[Mapping[str, object]] = wc_tools.listing()
        self.instructions = wc_tools.INSTRUCTIONS
        self.version = SERVER_VERSION
        self._setup = setup
        self._config = Config(folder=setup.wiki, ref=setup.ref, cite_key=setup.cite_key)
        self._session = session
        self._world = world
        self._source: Source | None = None
        self._place: Place | None = None
        self._placed = False  # _place is settled for the process
        self._start_due = False  # the client said hello, and no full start line was tried yet
        self._start_written = False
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
                self._append(wc_log.outside_start(self._world.now()))
            else:
                self._log_start(self._seen(place))

    def call(self, name: str, arguments: object) -> Reply | None:
        tool = next((tool for tool in wc_tools.TOOLS if tool.name == name), None)
        if tool is None:
            return None
        began = self._world.clock()
        seen, given = wc_log.Seen(), dict[str, object]()
        outside = bool(self._setup.repos)  # until the folder is known to match
        result: ToolResult | ToolError
        try:
            place = self._locate()
            if isinstance(place, ToolError):
                result = place
            else:
                outside = False
                seen = self._seen(place)
                args = self._checked(tool, arguments)
                given = wc_tools.logged(tool, arguments)
                result = args if isinstance(args, ToolError) else self._run(tool, args, place)
        except Exception as e:  # noqa: BLE001  (the server outlives any call)
            self._explain()
            result = ToolError(E_INTERNAL.format(error=type(e).__name__))
        with self._outliving():
            if outside:
                self._append(wc_log.outside_call(self._world.now(), tool.name))
            else:
                outcome = _outcome(tool, result, round((self._world.clock() - began) * 1000))
                self._log_call(seen, (tool.name, given), outcome)
        return Reply(result.message, is_error=True) if isinstance(result, ToolError) else Reply(result.text)

    def end(self) -> None:
        with self._outliving():
            if self._start_written:
                self._append(wc_log.end_record(self._world.now(), self._session))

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
            return ToolError(E_NO_NAME)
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
        if not cite_key_ok(self._setup.cite_key):
            return ToolError(E_CITE_KEY)
        return wc_tools.arguments(tool, arguments)

    def _wiki(self) -> Source | ToolError:
        """The opened wiki, opened again when its folder went away meanwhile."""
        if not self._setup.wiki:
            return ToolError(E_NO_WIKI)
        if self._source is not None and self._world.wiki_there(self._setup.wiki):
            return self._source
        opened = self._world.open_wiki(self._config)
        self._source = None if isinstance(opened, ToolError) else opened
        return self._said(opened) if isinstance(opened, ToolError) else opened

    def _run(self, tool: Tool, args: Mapping[str, object], place: Place | None) -> ToolResult | ToolError:
        source = self._wiki()
        if isinstance(source, ToolError):
            return source
        needs_roots = _names_absolute(args) and not self._reads_for_a_wiki()
        roots = self._world.roots(place) if needs_roots else ()
        result = wc_tools.run(Ctx(source, self._config, roots), tool.name, args)
        if not isinstance(result, ToolError):
            return result
        return self._said(result, REF_FIX if self._blames_ref(result, args) else "")

    def _blames_ref(self, error: ToolError, args: Mapping[str, object]) -> bool:
        """Whether error is about the configured ref, not a revision of the call's own."""
        ref = self._setup.ref
        if "rev" in args:
            return False
        return error.message == E_BAD_REF.format(ref=ref) or (
            "at" not in args and error.message == E_NOT_IN_CLONE.format(x=ref))

    def _said(self, error: ToolError, fix: str = "") -> ToolError:
        """error as a tool result says it."""
        return ToolError(E_BY_KIND.get(error.kind) or one_line(error.message) + fix)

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

    def _append(self, record: Mapping[str, object]) -> bool:
        """record to the log; the first failure is said once on stderr. After
        giving up on a held lock it doesn't wait for one for LOCK_REST seconds."""
        wait = 0.0 if self._world.clock() < self._no_wait_until else wc_log.LOCK_WAIT
        why = self._world.append(wc_log.file_for(self._session.client), record, wait)
        if why == wc_log.LOCKED and wait:
            self._no_wait_until = self._world.clock() + wc_log.LOCK_REST
        if why and not self._warned:
            self._warned = True
            self._world.warn(NO_LOG.format(why=why))
        return not why

    def _commit(self) -> str:
        source = self._wiki()
        commit = source if isinstance(source, ToolError) else source.resolve(self._setup.ref)
        return commit.sha if isinstance(commit, Commit) else ""

    def _log_start(self, seen: Seen) -> None:
        self._start_due = False
        record = wc_log.start_record(self._world.now(), self._session, seen, self._commit())
        self._start_written = self._append(record)

    def _log_call(self, seen: Seen, call: tuple[str, Mapping[str, object]], outcome: wc_log.Outcome) -> None:
        """A session that began outside its repository has its start line first."""
        if self._start_due:
            with self._outliving():
                self._log_start(seen)
        self._append(wc_log.call_record(self._world.now(), self._session, seen, call, outcome))
