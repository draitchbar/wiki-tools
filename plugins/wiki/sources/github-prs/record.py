"""record.py: the facts of one merged pull request, from the PULL reply's
`pullRequest` object and the BLOBS texts. Pure functions, no I/O. A sibling
module of the type's folder, imported by the wrapper, never run.

The wrapper calls `blob_exprs` (which file texts to read), then `build`;
record_view.py makes the result text. record_people.py holds the roles and
the masking, record_change.py the comparison of a commented file. Nothing is
judged here: the contract's `## Evidence` section does that.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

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
from record_people import on_team as on_team  # the wrapper's name for it: record.on_team

COMMENT_MAX = 1_500
COMPARED_MAX = 10_000  # lines of a file

COMMIT_GONE = "commit gone"
FILE_GONE = "file gone or renamed at the head"
UNREADABLE = "binary or too large"
WHOLE_FILE = "comment on the whole file"
REMOVED_LINE = "comment on a removed line"

Node = dict[str, Any]
Blobs = Mapping[str, Mapping[str, Any] | None]
T = TypeVar("T")

_TICKET = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]+-[0-9]+")


# --- the facts -----------------------------------------------------------------

@dataclass(frozen=True)
class Shown(Generic[T]):
    items: tuple[T, ...]
    total: int  # GitHub's count, what was not fetched included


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
    resolved: bool
    outdated: bool
    reason: str
    resolver: str
    review: str
    comments: Shown[Said]
    change: Change


@dataclass(frozen=True)
class Record:
    number: int
    title: str
    merged: str  # YYYY-MM-DD
    tickets: tuple[str, ...]
    issues: Shown[int]
    refs: tuple[str, ...]
    files: Shown[str]
    description: Text
    threads: Shown[Thread]
    reviews: Shown[Said]
    comments: Shown[Said]


# --- the reply ---------------------------------------------------------------------

def _nodes(connection: Node | None) -> list[Node]:
    return [n for n in (connection or {}).get("nodes") or [] if n]


def _threads(pull: Node) -> list[Node]:
    return _nodes(pull.get("reviewThreads"))


def _line_comments(pull: Node) -> list[Node]:
    return [c for t in _threads(pull) for c in _nodes(t.get("comments"))]


def _first(thread: Node) -> Node:
    return next(iter(_nodes(thread.get("comments"))), {})


def _body(node: Node) -> str:
    return (node.get("body") or "").replace("\r\n", "\n").strip()


def _is_silent(review: Node) -> bool:
    """A review that only carries line comments, which their threads show."""
    return review.get("state") == "COMMENTED" and not _body(review)


# --- who -------------------------------------------------------------------------

def _authors(nodes: Iterable[Node]) -> list[Account]:
    return [who for who in (account(n.get("author")) for n in nodes) if who]


def _numbered(role: str, accounts: Iterable[Account], known: Iterable[Account]) -> dict[Account, str]:
    return {who: f"{role}-{n}" for n, who in
            enumerate((who for who in dict.fromkeys(accounts) if who not in set(known)), 1)}


def _roles(pull: Node) -> dict[Account, str]:
    """Numbered in the order the record shows them."""
    author = dict.fromkeys(_authors([pull]), AUTHOR)
    reviewers = _numbered(REVIEWER, _authors(_line_comments(pull) + sorted(_nodes(pull.get("reviews")), key=_is_silent)), author)
    others = _numbered(OTHER, _authors(_nodes(pull.get("comments"))), author | reviewers)
    return author | reviewers | others


def _everyone(pull: Node) -> list[Account]:
    """Every account that wrote or resolved something, the author's apart."""
    resolvers = [who for who in (account(t.get("resolvedBy")) for t in _threads(pull)) if who]
    return _authors(_line_comments(pull) + _nodes(pull.get("reviews")) + _nodes(pull.get("comments"))) + resolvers


def _people(pull: Node, team: Iterable[str]) -> People:
    listed = frozenset(who for who in (named(t, bot=False) for t in team) if who.name)
    roles = _roles(pull)
    masks = dict.fromkeys(_everyone(pull), OTHER) | dict.fromkeys(listed, TEAM_MEMBER) | roles
    return People(roles, listed, masks_of(masks))


def _title(pull: Node, team: frozenset[Account], repo: str) -> str:
    """Masked by the author and the team alone, everyone else `@other`: a
    listing knows no more, and a page cites the title as a listing has it."""
    masks = (dict.fromkeys(_everyone(pull), OTHER) | dict.fromkeys(team, TEAM_MEMBER)
             | dict.fromkeys(_authors([pull]), AUTHOR))
    return other_mentions_masked(People({}, team, masks_of(masks)).masker(repo)(pull["title"]))


# --- the change near a comment -----------------------------------------------------

def _lines_of(first: Node) -> tuple[int, int] | None:
    """None: a comment on the whole file, which has no line."""
    end = first.get("originalLine") or 0
    if end < 1:
        return None
    start = max(first.get("originalStartLine") or end, 1)
    return min(start, end), max(start, end)


def _exprs(pull: Node, thread: Node) -> tuple[str, str]:
    """The file at the first comment's commit and at the head."""
    path = thread["path"]
    return f"{_first(thread)['originalCommit']['oid']}:{path}", f"{pull['headRefOid']}:{path}"


def _unplaced(thread: Node) -> str:
    """Why the comment has no line to compare at, else ""."""
    first = _first(thread)
    if not (first.get("originalCommit") or {}).get("oid"):
        return COMMIT_GONE
    if _lines_of(first) is None:
        return WHOLE_FILE
    return REMOVED_LINE if thread.get("diffSide") == "LEFT" else ""


def _texts(pull: Node, thread: Node, blobs: Blobs) -> tuple[str, str] | str:
    """The two texts to compare, or why they can't be."""
    if why := _unplaced(thread):
        return why
    old, new = (blobs[e] for e in _exprs(pull, thread))
    # A folder or a submodule answers an object without a `text`.
    if old is None or "text" not in old:
        return COMMIT_GONE
    if new is None or "text" not in new:
        return FILE_GONE
    if any(b["text"] is None or b.get("isTruncated") or len(file_lines(b["text"])) > COMPARED_MAX for b in (old, new)):
        return UNREADABLE
    return old["text"], new["text"]


def _changes(pull: Node, blobs: Blobs, mask: Callable[[str], str]) -> list[Change]:
    threads = _threads(pull)
    texts = [_texts(pull, t, blobs) for t in threads]
    compared = compare_all(t for t in texts if isinstance(t, tuple))

    def change(thread: Node, pair: tuple[str, str] | str) -> Change:
        if isinstance(pair, str):
            return Change(f"not compared ({pair})")
        found, lines = compared[pair], _lines_of(_first(thread))
        if found is None or lines is None:
            return Change(f"not compared ({WHOLE_FILE if found else UNREADABLE})")
        return change_near(found, lines, mask)

    return [change(t, pair) for t, pair in zip(threads, texts, strict=True)]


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

def blob_exprs(pull: Node) -> list[str]:
    """The distinct `<oid>:<path>` texts `build` needs."""
    return list(dict.fromkeys(e for t in _threads(pull) if not _unplaced(t) for e in _exprs(pull, t)))


def _shortened(text: str) -> Text:
    half = COMMENT_MAX // 2
    return Text(text) if len(text) <= COMMENT_MAX else Text(text[:half], len(text) - 2 * half, text[-half:])


def _shown(items: Iterable[T], connection: Node | None) -> Shown[T]:
    found = tuple(items)
    return Shown(found, (connection or {}).get("totalCount", len(found)))


def _thread(node: Node, change: Change, people: People, said: Callable[[Node], Said]) -> Thread:
    first = _first(node)
    resolved = bool(node.get("isResolved"))
    return Thread(
        path=node["path"], lines=_lines_of(first), resolved=resolved, outdated=bool(node.get("isOutdated")),
        reason=node.get("resolutionReason") or "-",
        resolver=people.resolver(node.get("resolvedBy")) if resolved else "-",
        review=(first.get("pullRequestReview") or {}).get("state") or "-",
        comments=_shown(map(said, _nodes(node.get("comments"))), node.get("comments")), change=change)


def build(pull: Node, blobs: Blobs, repo: str, team: Iterable[str]) -> Record:
    """The record's facts. `blobs` answers every expression of `blob_exprs`,
    null for one GitHub doesn't have; `repo` is `owner/name`."""
    reviews, comments = _nodes(pull.get("reviews")), _nodes(pull.get("comments"))
    people = _people(pull, team)
    mask = people.masker(repo)

    def said(node: Node) -> Said:
        return Said(people.label(node.get("author")), _shortened(mask(_body(node))))

    def reviewed(node: Node) -> Said:
        spoken = said(node)
        return Said(spoken.who, spoken.text, node.get("state") or "-")

    title, body = _title(pull, people.team, repo), mask(_body(pull))
    branch = people.mask_branch(pull.get("headRefName") or "")
    logins = [name.removesuffix("[bot]") for name in people.masks]
    tickets = _distinct(_TICKET.findall("\n".join([title, branch, body])), logins)
    issues = _shown((n["number"] for n in _nodes(pull.get("closingIssuesReferences"))),
                    pull.get("closingIssuesReferences"))
    texts = [title, body, *(mask(_body(n)) for n in _line_comments(pull) + reviews + comments)]
    in_header = [*tickets, *logins, f"#{pull['number']}", *(f"#{n}" for n in issues.items)]
    changes = _changes(pull, blobs, people.masker(repo, code=True))
    return Record(
        number=pull["number"], title=title, merged=pull["mergedAt"][:10], tickets=tickets, issues=issues,
        refs=_distinct(_references(texts, repo), in_header),
        files=_shown((n["path"] for n in _nodes(pull.get("files"))), pull.get("files")),
        description=Text(body),
        threads=_shown((_thread(t, change, people, said) for t, change in zip(_threads(pull), changes, strict=True)),
                       pull.get("reviewThreads")),
        reviews=_shown((reviewed(r) for r in reviews if not _is_silent(r)), pull.get("reviews")),
        comments=_shown(map(said, comments), pull.get("comments")))
