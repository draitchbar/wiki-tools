"""record.py: the facts of one merged pull request, from what GitHub's REST
interface answers about it (`Reply`) and the commented files' texts. Pure
functions, no I/O. A sibling module of the type's folder, imported by the
wrapper, never run.

The wrapper calls `needed_texts` (which files to read, at which commits), then `build`;
record_view.py makes the result text. record_people.py holds the roles and
the masking, record_change.py the comparison of a commented file. Nothing is
judged here: the contract's `## Evidence` section does that.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, NamedTuple, TypeVar

from record_change import Change, change_near, compare_all, file_lines
from record_people import (
    AUTHOR,
    OTHER,
    REVIEWER,
    TEAM_MEMBER,
    Account,
    People,
    account,
    masks_of,
    named,
    other_mentions_masked,
)
from record_people import is_bot as is_bot  # the wrapper's names for them: record.is_bot
from record_people import on_team as on_team

COMMENT_MAX = 1_500
COMPARED_MAX = 10_000  # lines of a file

WHOLE_FILE = "comment on the whole file"
REMOVED_LINE = "comment on a removed line"

Node = dict[str, Any]
T = TypeVar("T")


class NoText(Enum):
    """Why a file's text at a commit can't be compared."""
    GONE = "commit or file gone"
    UNREADABLE = "binary or too large"
    TOO_MANY = "too many files"


class Version(NamedTuple):
    """A file at a commit."""
    commit: str
    path: str


Texts = Mapping[Version, str | NoText]

_TICKET = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]+-[0-9]+")


# --- what GitHub answers ---------------------------------------------------------

@dataclass(frozen=True)
class Flags:
    """GitHub's flags on a thread."""
    resolved: bool
    outdated: bool


@dataclass(frozen=True)
class Reply:
    """One pull request, its parts as GitHub's REST interface names them."""
    pull: Node
    reviews: Sequence[Node] = ()
    line_comments: Sequence[Node] = ()
    comments: Sequence[Node] = ()
    files: Sequence[str] = ()  # names, not necessarily all
    flags: Mapping[int, Flags] = field(default_factory=dict)  # by the id of a thread's first comment


# --- the facts -----------------------------------------------------------------

@dataclass(frozen=True)
class Shown(Generic[T]):
    items: tuple[T, ...]
    total: int  # what isn't shown included


@dataclass(frozen=True)
class Text:
    head: str
    cut: int = 0  # characters left out between head and tail
    tail: str = ""


@dataclass(frozen=True)
class Said:
    who: str
    text: Text
    state: str = ""  # a review's


@dataclass(frozen=True)
class Thread:
    path: str
    lines: tuple[int, int] | None  # None: a comment on the whole file
    flags: Flags | None  # None: GitHub gave none
    review: str
    comments: tuple[Said, ...]
    change: Change


@dataclass(frozen=True)
class Record:
    number: int
    title: str
    merged: str  # YYYY-MM-DD
    tickets: tuple[str, ...]
    refs: tuple[str, ...]
    files: Shown[str]
    description: Text
    threads: tuple[Thread, ...]
    reviews: Shown[Said]
    comments: Shown[Said]


# --- the threads -------------------------------------------------------------------

def _threads(reply: Reply) -> list[list[Node]]:
    """The comments on lines, each with its replies, oldest first. A reply
    names the thread's first comment, also when that one is gone: then the
    oldest left leads."""
    found: dict[int, list[Node]] = {}
    for c in sorted(reply.line_comments, key=lambda c: int(c["id"])):
        found.setdefault(c.get("in_reply_to_id") or c["id"], []).append(c)
    return list(found.values())


def _in_threads(reply: Reply) -> list[Node]:
    return [c for thread in _threads(reply) for c in thread]


def _body(node: Node) -> str:
    return (node.get("body") or "").replace("\r\n", "\n").strip()


def _is_silent(review: Node) -> bool:
    """A review that only carries line comments, which their threads show."""
    return review["state"] == "COMMENTED" and not _body(review)


# --- who -------------------------------------------------------------------------

def _authors(nodes: Iterable[Node]) -> list[Account]:
    return [who for who in (account(n["user"]) for n in nodes) if who]


def _numbered(role: str, accounts: Iterable[Account], known: Iterable[Account]) -> dict[Account, str]:
    return {who: f"{role}-{n}" for n, who in
            enumerate((who for who in dict.fromkeys(accounts) if who not in set(known)), 1)}


def _roles(reply: Reply) -> dict[Account, str]:
    """Numbered in the order the record shows them."""
    author = dict.fromkeys(_authors([reply.pull]), AUTHOR)
    reviewers = _numbered(REVIEWER, _authors(_in_threads(reply) + sorted(reply.reviews, key=_is_silent)), author)
    others = _numbered(OTHER, _authors(reply.comments), author | reviewers)
    return author | reviewers | others


def _people(reply: Reply, team: Iterable[str]) -> People:
    listed = frozenset(who for who in (named(t, bot=False) for t in team) if who.name)
    roles = _roles(reply)
    return People(roles, listed, masks_of(dict.fromkeys(listed, TEAM_MEMBER) | roles))


def _title(reply: Reply, people: People, repo: str) -> str:
    """Masked by the author and the team alone, everyone else `@other`: a
    listing knows no more, and a page cites the title as a listing has it."""
    masks = (dict.fromkeys(people.roles, OTHER) | dict.fromkeys(people.team, TEAM_MEMBER)
             | dict.fromkeys(_authors([reply.pull]), AUTHOR))
    return other_mentions_masked(People({}, people.team, masks_of(masks)).masker(repo)(reply.pull["title"]))


# --- the change near a comment -----------------------------------------------------

def _lines_of(first: Node) -> tuple[int, int] | None:
    """None: a comment on the whole file, which has no line."""
    end = first.get("original_line") or 0
    if end < 1 or first.get("subject_type") == "file":
        return None
    start = max(first.get("original_start_line") or end, 1)
    return min(start, end), max(start, end)


def _unplaced(first: Node) -> str:
    """Why the comment has no line to compare at, else ""."""
    if not first["original_commit_id"]:
        return NoText.GONE.value
    if _lines_of(first) is None:
        return WHOLE_FILE
    return REMOVED_LINE if first["side"] == "LEFT" else ""


def _versions(reply: Reply, first: Node) -> tuple[Version, Version]:
    """The file at the comment's commit and at the head."""
    return Version(first["original_commit_id"], first["path"]), Version(reply.pull["head"]["sha"], first["path"])


def _texts(reply: Reply, first: Node, texts: Texts) -> tuple[str, str] | str:
    """The two texts to compare, or why they can't be."""
    if why := _unplaced(first):
        return why
    old, new = (texts[v] for v in _versions(reply, first))
    if isinstance(old, NoText):
        return old.value
    if isinstance(new, NoText):
        return new.value
    if any(len(file_lines(text)) > COMPARED_MAX for text in (old, new)):
        return NoText.UNREADABLE.value
    return old, new


def _changes(reply: Reply, texts: Texts, mask: Callable[[str], str]) -> list[Change]:
    firsts = [thread[0] for thread in _threads(reply)]
    pairs = [_texts(reply, first, texts) for first in firsts]
    compared = compare_all(p for p in pairs if isinstance(p, tuple))

    def change(first: Node, pair: tuple[str, str] | str) -> Change:
        if isinstance(pair, str):
            return Change(f"not compared ({pair})")
        found, lines = compared[pair], _lines_of(first)
        if found is None or lines is None:
            return Change(f"not compared ({WHOLE_FILE if found else NoText.UNREADABLE.value})")
        return change_near(found, lines, mask)

    return [change(first, pair) for first, pair in zip(firsts, pairs, strict=True)]


# --- tickets and references ----------------------------------------------------------

def _distinct(found: Iterable[str], without: Iterable[str]) -> tuple[str, ...]:
    left_out = {w.casefold() for w in without}
    return tuple(f for f in dict.fromkeys(found) if f.casefold() not in left_out)


def _references(texts: Iterable[str], repo: str) -> list[str]:
    """Ticket keys, and this repository's issues and pull requests as #<n>,
    in the texts' order. Another repository's `owner/name#<n>` is none."""
    here = re.escape(repo)
    number = r"([1-9][0-9]*)(?![A-Za-z0-9])"
    reference = re.compile(rf"(?i:(?<![A-Za-z0-9.-])(?:www\.)?github\.com/{here}/(?:issues|pull)/){number}"
                           rf"|(?<![A-Za-z0-9./-])(?i:{here})#{number}"
                           rf"|(?<![A-Za-z0-9&/#])#{number}"
                           rf"|({_TICKET.pattern})")
    return [m[4] or f"#{m[1] or m[2] or m[3]}" for text in texts for m in reference.finditer(text)]


# --- the record ------------------------------------------------------------------------

def needed_texts(reply: Reply) -> list[Version]:
    """The distinct files `build` needs the text of."""
    firsts = [thread[0] for thread in _threads(reply)]
    return list(dict.fromkeys(v for first in firsts if not _unplaced(first) for v in _versions(reply, first)))


def _shortened(text: str) -> Text:
    half = COMMENT_MAX // 2
    return Text(text) if len(text) <= COMMENT_MAX else Text(text[:half], len(text) - 2 * half, text[-half:])


def build(reply: Reply, texts: Texts, repo: str, team: Iterable[str]) -> Record:
    """The record's facts. `texts` answers every version of `needed_texts`;
    `repo` is `owner/name`."""
    pull, people = reply.pull, _people(reply, team)
    mask = people.masker(repo)
    states = {r["id"]: r["state"] for r in reply.reviews}

    def said(node: Node, state: str = "") -> Said:
        return Said(people.label(node["user"]), _shortened(mask(_body(node))), state)

    def threaded(comments: list[Node], change: Change) -> Thread:
        first = comments[0]
        return Thread(
            path=first["path"], lines=_lines_of(first), flags=reply.flags.get(first["id"]),
            review=states.get(first["pull_request_review_id"], "-"), comments=tuple(map(said, comments)), change=change)

    title, body = _title(reply, people, repo), mask(_body(pull))
    branch = people.mask_branch(pull["head"]["ref"])
    logins = [name.removesuffix("[bot]") for name in people.masks]
    tickets = _distinct(_TICKET.findall("\n".join([title, branch, body])), logins)
    spoken = [*_in_threads(reply), *reply.reviews, *reply.comments]
    changes = _changes(reply, texts, people.masker(repo, code=True))
    return Record(
        number=pull["number"], title=title, merged=pull["merged_at"][:10], tickets=tickets,
        refs=_distinct(_references([title, body, *(mask(_body(n)) for n in spoken)], repo),
                       [*tickets, *logins, f"#{pull['number']}"]),
        files=Shown(tuple(reply.files), pull.get("changed_files", len(reply.files))),
        description=Text(body),
        threads=tuple(map(threaded, _threads(reply), changes)),
        reviews=Shown(tuple(said(r, r["state"]) for r in reply.reviews if not _is_silent(r)), len(reply.reviews)),
        comments=Shown(tuple(map(said, reply.comments)), len(reply.comments)))
