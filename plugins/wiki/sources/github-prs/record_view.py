"""record_view.py: a pull request's facts (record.py) as the printed record,
whole (`render`) or, for one over RECORD_MAX, its outline (`brief`). Pure.

What is quoted can't pass for the record's own lines: a text's first line
stands after its label, every later one after `|`, a changed line after `-`
or `+`, and a character that could end a line or show it in another order is
written as an escape.

In `(x of y)` y is GitHub's count, so x is lower also where a review without
a text, whose line comments stand in their threads, is left out.
"""

from __future__ import annotations

import re
from itertools import accumulate
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from record import Record, Said, Shown, Text, Thread
    from record_change import Block, Change

RECORD_MAX = 20_000  # characters: a longer record goes to a file, its outline is printed
LINE_MAX = 200
BRIEF_MAX = 8_000
BRIEF_LINE_MAX = 1_500  # a line of the brief's header; a longer one is only counted

_ESCAPED = re.compile(r"[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]")


def _one_line(text: str) -> str:
    return _ESCAPED.sub(lambda m: f"\\u{ord(m[0]):04x}", text)


def _of(shown: Shown[Any]) -> str:
    return f"({len(shown.items)} of {shown.total})"


def _quoted(text: Text, indent: str) -> list[str]:
    def part(piece: str) -> list[str]:
        return [f"{indent}| {_one_line(line)}" if line else f"{indent}|" for line in piece.split("\n")]

    return part(text.head) + ([f"{indent}[{text.cut} characters cut]", *part(text.tail)] if text.cut else [])


def _said_lines(said: Said) -> list[str]:
    label = f"  [{said.who}]" + (f" {said.state}" if said.state else "")
    if not said.text.head:
        return [label if said.state else f"{label} (no text)"]
    first, *more = _quoted(said.text, "    ")
    return [f"{label}{':' if said.state else ''} {first.removeprefix('    | ')}", *more]


def title(record: Record) -> str:
    """The title on one line, as the record's first line shows it."""
    return _one_line(record.title)


def _header(record: Record) -> list[str]:
    issues = ", ".join(f"#{n}" for n in record.issues.items)
    if len(record.issues.items) < record.issues.total:
        issues = f"{issues} {_of(record.issues)}".strip()
    tickets = "; ".join([*[", ".join(record.tickets)] * bool(record.tickets), *[f"issue {issues}"] * bool(issues)])
    return [f"#{record.number} {title(record)} (merged {record.merged})",
            f"tickets: {tickets or '-'}",
            f"refs: {', '.join(record.refs) or '-'}",
            f"files: {', '.join(map(_one_line, record.files.items)) or '-'} {_of(record.files)}"]


def _description(record: Record) -> list[str]:
    if record.description is None:
        return ["description: withheld"]
    return ["description:", *_quoted(record.description, "  ")] if record.description.head else ["description: -"]


def _thread_facts(number: int, thread: Thread) -> list[str]:
    start, end = thread.lines or (0, 0)
    at = "" if not end else f":{end}" if start == end else f":{start}-{end}"
    return [f"thread {number}: {_one_line(thread.path)}{at}",
            (f"  resolved {'yes' if thread.resolved else 'no'}; outdated {'yes' if thread.outdated else 'no'}; "
             f"reason {thread.reason}; resolved by {thread.resolver}; review {thread.review}")]


def _changed_line(sign: str, line: str) -> str:
    more = len(line) - LINE_MAX
    return f"    {sign}{_one_line(line[:LINE_MAX])}" + (f" [{more} characters cut]" if more > 0 else "")


def _block_header(block: Block) -> str:
    shown = len(block.removed) + len(block.added)
    part = f" {shown} of {block.size} changed lines" if shown < block.size else ""
    return f"    @@ -{block.old_at},{len(block.removed)} +{block.new_at},{len(block.added)} @@{part}"


def _change_lines(change: Change) -> list[str]:
    if change.note:
        return [f"  change near it: {change.note}"]
    blocks = [line for b in change.blocks for line in (
        _block_header(b),
        *(_changed_line("-", x) for x in b.removed), *(_changed_line("+", x) for x in b.added))]
    hidden = [f"    [{change.hidden} more changed lines near it]"] if change.hidden else []
    how = " (roughly compared)" if change.rough else ""
    return [f"  change near it{how}:", *blocks, *hidden]


def _thread_lines(number: int, thread: Thread) -> list[str]:
    comments = thread.comments
    capped = [f"  comments {_of(comments)}:"] if len(comments.items) < comments.total else []
    return [*_thread_facts(number, thread), *capped,
            *(line for c in comments.items for line in _said_lines(c)), *_change_lines(thread.change)]


def _threads_total(threads: Shown[Thread]) -> list[str]:
    return [f"threads {_of(threads)}:"] if len(threads.items) < threads.total else []


def _section(name: str, shown: Shown[Said]) -> list[str]:
    return [f"{name} {_of(shown)}:", *(line for s in shown.items for line in _said_lines(s))]


def _withheld(record: Record) -> list[str]:
    texts = "text" if record.withheld == 1 else "texts"
    return [f"withheld: {record.withheld} {texts} published or edited on or after {record.cutoff}"] * bool(record.withheld)


def render(record: Record) -> str:
    """The whole record: lines, each ending in a newline."""
    lines = [*_header(record), *_description(record), *_threads_total(record.threads),
             *(line for n, t in enumerate(record.threads.items, 1) for line in _thread_lines(n, t)),
             *_section("reviews", record.reviews), *_section("comments", record.comments), *_withheld(record)]
    return "\n".join(lines) + "\n"


def _brief_header(record: Record) -> list[str]:
    first, tickets, refs, files = _header(record)
    counted = [f"tickets: {len(record.tickets) + len(record.issues.items)}, in the full record",
               f"refs: {len(record.refs)}, in the full record",
               f"files: {_of(record.files)}, in the full record"]
    return [first, *(line if len(line) <= BRIEF_LINE_MAX else short
                     for line, short in zip((tickets, refs, files), counted, strict=True))]


def _brief_threads(threads: tuple[Thread, ...], room: int) -> list[str]:
    """The threads' places and facts in `room` characters, the rest named."""
    count = len(threads)
    facts = ["\n".join(_thread_facts(n, t)) for n, t in enumerate(threads, 1)]
    ends = list(accumulate(len(f) + 1 for f in facts))
    if not facts or ends[-1] <= room:
        return facts
    fitting = sum(end <= room - len(f"threads {count} to {count}: in the full record\n") for end in ends)
    rest = f"thread {count}" if fitting + 1 == count else f"threads {fitting + 1} to {count}"
    return [*facts[:fitting], f"{rest}: in the full record"]


def brief(record: Record) -> str:
    """The header and each thread's place and facts, without a quoted text or
    a change, for a record the caller writes to a file: under BRIEF_MAX
    characters, what is left out named."""
    before = [*_brief_header(record), *_threads_total(record.threads)]
    after = _withheld(record)
    room = BRIEF_MAX - 1 - sum(len(line) + 1 for line in before + after)
    return "\n".join([*before, *_brief_threads(record.threads.items, room), *after]) + "\n"
