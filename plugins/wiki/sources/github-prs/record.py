"""record.py: the facts of one merged pull request, from the PULL reply's
`pullRequest` object and the BLOBS texts. Pure functions, no I/O. A sibling
module of the type's folder, imported by the wrapper, never run.

The wrapper calls `blob_exprs` (which file texts to read), then `build`;
record_view.py makes the result text. record_people.py holds the roles and
the masking, record_change.py the comparison of a commented file. Nothing is
judged here: the contract's `## Evidence` section does that.

`build` applies the hold-out first, so that no role, reference or size shows
a withheld text. An account known from a withheld text alone gets no role,
but its login is still masked where another text mentions it, as `@other`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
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
from record_people import on_team as on_team  # the wrapper's name for it: record.on_team

COMMENT_MAX = 1_500
DESCRIPTION_MAX = 6_000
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
    total: int  # GitHub's count, what was withheld or not fetched included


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
    description: Text | None  # None: withheld
    threads: Shown[Thread]
    reviews: Shown[Said]
    comments: Shown[Said]
    withheld: int
    cutoff: str | None


# --- the hold-out ----------------------------------------------------------------

class RawThread(NamedTuple):
    node: Node
    comments: list[Node]


class Kept(NamedTuple):
    """The pull request's texts that may be shown."""
    body: str | None  # None: withheld
    threads: list[RawThread]
    reviews: list[Node]
    comments: list[Node]
    withheld: int


def _nodes(connection: Node | None) -> list[Node]:
    return [n for n in (connection or {}).get("nodes") or [] if n]


def _body(node: Node) -> str:
    return (node.get("body") or "").replace("\r\n", "\n").strip()


def _is_silent(review: Node) -> bool:
    """A review that only carries line comments, which their threads show."""
    return review.get("state") == "COMMENTED" and not _body(review)


def _may_show(node: Node, published: str, cutoff: str | None) -> bool:
    """Both dates before the cut-off. A text without a date (a draft of the
    account that reads) can't be shown to be older, so it is held out."""
    at: str = node.get(published) or ""
    edited: str = node.get("lastEditedAt") or ""
    return cutoff is None or (bool(at) and max(at, edited) < cutoff)


def _kept(pull: Node, cutoff: str | None) -> Kept:
    def shown(nodes: list[Node], published: str) -> list[Node]:
        return [n for n in nodes if _may_show(n, published, cutoff)]

    raw = [RawThread(n, _nodes(n.get("comments"))) for n in _nodes(pull.get("reviewThreads"))]
    threads = [RawThread(t.node, shown(t.comments, "publishedAt")) for t in raw
               if _may_show(t.comments[0] if t.comments else {}, "publishedAt", cutoff)]
    replies = sum(len(_nodes(t.node.get("comments"))) - len(t.comments) for t in threads)
    all_reviews, all_comments = _nodes(pull.get("reviews")), _nodes(pull.get("comments"))
    reviews = shown(all_reviews, "submittedAt")
    comments = shown(all_comments, "createdAt")
    held_reviews = sum(not _is_silent(r) and not _may_show(r, "submittedAt", cutoff) for r in all_reviews)
    body = _body(pull) if _may_show(pull, "mergedAt", cutoff) else None
    withheld = (len(raw) - len(threads) + replies + held_reviews
                + len(all_comments) - len(comments) + (body is None))
    return Kept(body, threads, reviews, comments, withheld)


# --- who -------------------------------------------------------------------------

def _authors(nodes: Iterable[Node]) -> list[Account]:
    return [who for who in (account(n.get("author")) for n in nodes) if who]


def _numbered(role: str, accounts: Iterable[Account], known: Iterable[Account]) -> dict[Account, str]:
    return {who: f"{role}-{n}" for n, who in
            enumerate((who for who in dict.fromkeys(accounts) if who not in set(known)), 1)}


def _roles(pull: Node, kept: Kept) -> dict[Account, str]:
    """Numbered in the order the record shows them."""
    author = dict.fromkeys(_authors([pull]), AUTHOR)
    reviewers = _numbered(REVIEWER, _authors([c for t in kept.threads for c in t.comments]
                                               + sorted(kept.reviews, key=_is_silent)), author)
    others = _numbered(OTHER, _authors(kept.comments), author | reviewers)
    return author | reviewers | others


def _everyone(pull: Node) -> list[Account]:
    """Every account in the reply, those of withheld texts included."""
    threads = _nodes(pull.get("reviewThreads"))
    said = [c for t in threads for c in _nodes(t.get("comments"))]
    resolvers = [who for who in (account(t.get("resolvedBy")) for t in threads) if who]
    return _authors(said + _nodes(pull.get("reviews")) + _nodes(pull.get("comments"))) + resolvers


def _people(pull: Node, kept: Kept, team: Iterable[str]) -> People:
    listed = frozenset(who for who in (named(t, bot=False) for t in team) if who.name)
    roles = _roles(pull, kept)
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


def _exprs(pull: Node, thread: RawThread) -> tuple[str, str]:
    """The file at the first comment's commit and at the head."""
    path = thread.node["path"]
    return f"{thread.comments[0]['originalCommit']['oid']}:{path}", f"{pull['headRefOid']}:{path}"


def _unplaced(thread: RawThread) -> str:
    """Why the comment has no line to compare at, else ""."""
    first = thread.comments[0] if thread.comments else {}
    if not (first.get("originalCommit") or {}).get("oid"):
        return COMMIT_GONE
    if _lines_of(first) is None:
        return WHOLE_FILE
    return REMOVED_LINE if thread.node.get("diffSide") == "LEFT" else ""


def _texts(pull: Node, thread: RawThread, blobs: Blobs) -> tuple[str, str] | str:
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


def _changes(pull: Node, threads: list[RawThread], blobs: Blobs, mask: Callable[[str], str]) -> list[Change]:
    texts = [_texts(pull, t, blobs) for t in threads]
    compared = compare_all(t for t in texts if isinstance(t, tuple))

    def change(thread: RawThread, pair: tuple[str, str] | str) -> Change:
        if isinstance(pair, str):
            return Change(f"not compared ({pair})")
        found, lines = compared[pair], _lines_of(thread.comments[0])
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

def blob_exprs(pull: Node, cutoff: str | None) -> list[str]:
    """The distinct `<oid>:<path>` texts `build` needs."""
    return list(dict.fromkeys(e for t in _kept(pull, cutoff).threads if not _unplaced(t) for e in _exprs(pull, t)))


def _shortened(text: str, limit: int) -> Text:
    half = limit // 2
    return Text(text) if len(text) <= limit else Text(text[:half], len(text) - 2 * half, text[-half:])


def _shown(items: Iterable[T], connection: Node | None) -> Shown[T]:
    found = tuple(items)
    return Shown(found, (connection or {}).get("totalCount", len(found)))


def _thread(raw: RawThread, change: Change, people: People, said: Callable[[Node], Said]) -> Thread:
    node, first = raw.node, raw.comments[0] if raw.comments else {}
    resolved = bool(node.get("isResolved"))
    return Thread(
        path=node["path"], lines=_lines_of(first), resolved=resolved, outdated=bool(node.get("isOutdated")),
        reason=node.get("resolutionReason") or "-",
        resolver=people.resolver(node.get("resolvedBy")) if resolved else "-",
        review=(first.get("pullRequestReview") or {}).get("state") or "-",
        comments=_shown(map(said, raw.comments), node.get("comments")), change=change)


def build(pull: Node, blobs: Blobs, repo: str, team: Iterable[str], cutoff: str | None) -> Record:
    """The record's facts. `blobs` answers every expression of `blob_exprs`,
    null for one GitHub doesn't have; `repo` is `owner/name`; `cutoff` is
    `YYYY-MM-DD`, None without a hold-out."""
    kept = _kept(pull, cutoff)
    people = _people(pull, kept, team)
    mask = people.masker(repo)

    def said(node: Node) -> Said:
        return Said(people.label(node.get("author")), _shortened(mask(_body(node)), COMMENT_MAX))

    def reviewed(node: Node) -> Said:
        spoken = said(node)
        return Said(spoken.who, spoken.text, node.get("state") or "-")

    title, body = _title(pull, people.team, repo), mask(kept.body or "")
    branch = people.mask_branch(pull.get("headRefName") or "")
    logins = [name.removesuffix("[bot]") for name in people.masks]
    tickets = _distinct(_TICKET.findall("\n".join([title, branch, body])), logins)
    issues = _shown((n["number"] for n in _nodes(pull.get("closingIssuesReferences"))),
                    pull.get("closingIssuesReferences"))
    said_nodes = [*(c for t in kept.threads for c in t.comments), *kept.reviews, *kept.comments]
    texts = [title, body, *(mask(_body(n)) for n in said_nodes)]
    in_header = [*tickets, *logins, f"#{pull['number']}", *(f"#{n}" for n in issues.items)]
    changes = _changes(pull, kept.threads, blobs, people.masker(repo, code=True))
    return Record(
        number=pull["number"], title=title, merged=pull["mergedAt"][:10], tickets=tickets, issues=issues,
        refs=_distinct(_references(texts, repo), in_header),
        files=_shown((n["path"] for n in _nodes(pull.get("files"))), pull.get("files")),
        description=None if kept.body is None else _shortened(body, DESCRIPTION_MAX),
        threads=_shown((_thread(t, change, people, said) for t, change in zip(kept.threads, changes, strict=True)),
                       pull.get("reviewThreads")),
        reviews=_shown((reviewed(r) for r in kept.reviews if not _is_silent(r)), pull.get("reviews")),
        comments=_shown(map(said, kept.comments), pull.get("comments")),
        withheld=kept.withheld, cutoff=cutoff)
