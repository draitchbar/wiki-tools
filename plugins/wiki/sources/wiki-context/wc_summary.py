"""wc_summary.py: the call log as `log-summary`'s text.

Pure: the records wc_log.read gave, counted per log and per branch. A field
of another type than the log writes counts as missing.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wc_pages import one_line

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

OUTCOMES = ("ok", "empty", "error")
ERRORS_SHOWN, PAGES_SHOWN = 5, 10
NO_BRANCH = "(none)"
NOTHING = "no calls logged"

_Records = tuple[dict[str, object], ...]


@dataclass(frozen=True)
class Log:
    name: str  # the log folder's name
    source: bool  # from source-calls.jsonl
    records: tuple[dict[str, object], ...]
    unread: int


def _text(record: Mapping[str, object], key: str) -> str:
    value = record.get(key)
    return value if isinstance(value, str) else ""


def _path(page: str) -> str:
    """A served page's path, without the section's slug, which holds no dot."""
    return page if page.endswith(".md") else page.rpartition("#")[0] or page


def _pages(records: Iterable[Mapping[str, object]]) -> Counter[str]:
    lists = [pages for r in records if isinstance(pages := r.get("pages"), list)]
    return Counter(_path(page) for pages in lists for page in pages if isinstance(page, str))


def _outside(record: Mapping[str, object]) -> bool:
    return record.get("outside") is True


def _inside(records: Iterable[dict[str, object]], event: str) -> _Records:
    return tuple(r for r in records if _text(r, "event") == event and not _outside(r))


def _sessions(records: Iterable[Mapping[str, object]]) -> set[str]:
    return {session for r in records if (session := _text(r, "session"))}


def _ranked(counts: Counter[str]) -> list[tuple[str, int]]:
    """Most first, then by name."""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _calls(calls: _Records) -> str:
    """`12 (ok 9, empty 2, error 1)`"""
    outcomes = Counter(_text(r, "outcome") for r in calls)
    return f"{len(calls)} ({', '.join(f'{name} {outcomes[name]}' for name in OUTCOMES)})"


def _branch(record: Mapping[str, object]) -> str:
    return _text(record, "branch") or NO_BRANCH


def _branch_line(branch: str, starts: _Records, calls: _Records) -> str:
    pages = _ranked(_pages(calls))
    more = [f"… {len(pages) - PAGES_SHOWN} more"] if len(pages) > PAGES_SHOWN else []
    named = ", ".join([*(f"{page} ({n})" for page, n in pages[:PAGES_SHOWN]), *more])
    return (f"  branch {branch}: sessions {len(_sessions([*starts, *calls]))}; "
            f"calls {_calls(calls)}; pages {named or 'none'}")


def _branch_lines(starts: _Records, calls: _Records) -> list[str]:
    """A session counts on each branch it called from; one without a call on
    its start's."""
    called = _sessions(calls)
    idle = tuple(r for r in starts if _text(r, "session") not in called)
    counts = Counter(_branch(r) for r in calls)
    counts.update({_branch(r): 0 for r in idle})
    return [_branch_line(branch, tuple(r for r in idle if _branch(r) == branch),
                         tuple(r for r in calls if _branch(r) == branch))
            for branch, _ in _ranked(counts)]


def _counted_lines(records: _Records, by_branch: bool) -> list[str]:
    starts, calls = _inside(records, "start"), _inside(records, "call")
    outside = Counter(_text(r, "event") for r in records if _outside(r))
    tools = _ranked(Counter(tool for r in calls if (tool := _text(r, "tool"))))
    pages = _pages(calls)
    errors = _ranked(Counter(error for r in calls if (error := _text(r, "error"))))[:ERRORS_SHOWN]
    days = sorted(_text(r, "time")[:10] for r in records)
    return [
        f"  sessions: {len(_sessions([*starts, *calls]))}; outside the repository: {outside['start']}",
        f"  calls: {_calls(calls)}; refused outside the repository: {outside['call']}",
        f"  tools: {', '.join(f'{tool} {n}' for tool, n in tools) or 'none'}",
        f"  pages: {pages.total()} served, {len(pages)} different",
        f"  first: {days[0]}; last: {days[-1]}",
        *([f"  errors: {'; '.join(f'{error} ({n})' for error, n in errors)}"] if errors else []),
        *(_branch_lines(starts, calls) if by_branch else []),
    ]


def _block(log: Log, since: str, by_branch: bool) -> list[str]:
    """One log's lines, none when it has nothing to show."""
    records = tuple(r for r in log.records if _text(r, "time")[:10] >= since)
    if not records and not log.unread:
        return []
    return [f"wiki: {log.name}{', calls from other wikis' if log.source else ''}",
            *(_counted_lines(records, by_branch) if records else []),
            *([f"  lines not read: {log.unread}"] if log.unread else [])]


def summary(logs: Sequence[Log], since: str, by_branch: bool) -> str:
    """since: "" or a UTC date, YYYY-MM-DD, the first day counted. Whatever a
    line holds, it stays one line; half of a surrogate pair, which UTF-8 can't
    hold, is `?`."""
    lines = [line for log in logs for line in _block(log, since, by_branch)]
    nothing = f"{NOTHING} since {since}" if since else NOTHING
    text = "".join(f"{one_line(line)}\n" for line in lines or [nothing])
    return text.encode("utf-8", "replace").decode("utf-8")
