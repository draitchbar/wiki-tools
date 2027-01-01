"""merge_rules.py: resolve the rule-shaped hunks of a merge conflict.

Pure functions: text in, text and the rule's name out; no git, no I/O, no
printing. Save's merge (save/merge.py) passes in the working-tree file as git
left it and both whole sides (index stages :2: and :3:), and writes back
what `resolve` returns. A side holding a line the parser would read as a
start, end or base marker (or a malformed one) leaves the file: its hunks
can't be told from git's. None from `resolve` means: leave the
file exactly as git left it. Every hunk a rule below doesn't decide is left
for the model, re-emitted as git wrote it (base section included).

Markers: git's, of size seven: `<<<<<<< <label>`, an optional base section
`||||||| [<label>]` (merge.conflictStyle diff3 or zdiff3), `=======`,
`>>>>>>> <label>`. Ours (the local side) runs from the start marker to the
base or separator, theirs (the remote's) from the separator to the end
marker. Anything irregular leaves the whole file: a nested or unclosed hunk,
an end or base marker out of place, another marker size (also inside a base
section from a criss-cross merge), a `=======` line (or longer) inside a hunk
that isn't its one separator, a start marker with no label, a \\r or \\0
anywhere, bytes that aren't UTF-8. Outside a hunk a `=======` line is
content (a setext heading).

Rules, by path (the rule names are what save prints in
`resolved: <path>: <rule>`):

- raw/sync-log.md (RULE_SYNC_LOG). Known keys come from both whole sides:
  the key cell of each history row (`| YYYY-MM-DD | <key> | ... |`, the key
  a plain `[A-Za-z0-9_.-]+` token) and the <key> of each
  `last_checked_<key>:` line. If either side has a table-like line (one
  starting with `|`, or holding a `|` and a date) with a date that isn't
  such a row, no hunk of the file resolves: its dates can't be read. A hunk
  resolves when every line
  on both sides is a state line (`<field>_<key>: <value>`, the key the
  longest known key it ends with) or a history row, and each side has its
  state lines before its rows. Per key the winner is the side whose newest
  history row for it (whole side) is later; same date: theirs; no row on
  either side: theirs, unless a table-like line of either side names the key
  (then the hunk is left). State lines keep theirs' order, each taken from the winner,
  then the names only ours has; a name the winner lacks while the loser has
  it, a name twice on a side, or a line of an unknown key leaves the hunk.
  History rows: both sides', one copy of a row on both, merged by date
  (ascending, as the file is appended; ties theirs first), each side's order
  kept. A hunk with rows is left unless both whole sides' rows are oldest
  first (non-decreasing dates), and when a row of the same date and key
  differs between the sides (both edited it).
- wiki/index.md (RULE_INDEX). A hunk resolves when every line on both sides
  is a row `| [[link]] | summary | YYYY-MM-DD |` (a header or separator row
  leaves it). Pages are compared as lint compares links. A page on one side
  is kept; on both, with the same link spelling and summary, the row with the
  later date (same date: theirs); a different spelling or summary, or a page
  twice on a side, leaves the hunk, as does a page on one side that the other
  side's whole file lists in a table row (it was moved). Order: theirs' rows, then ours-only rows;
  sorted by page when both sides' rows were.
- wiki/**/*.md but wiki/index.md and wiki/log.md (RULE_DATES). A hunk inside
  the frontmatter (the file's first line `---` to the next `---` line, with
  no `---` line inside a hunk before it) whose sides pair up line by line,
  each pair identical or both `updated: <date>` or both
  `status_as_of: <date>`: the later date of each (same date: theirs). Body
  hunks are left.
- Any other path: no rule (wiki/log.md is the model's: it writes the merge
  entry). Control files (save.py's _CONTROL) are save_merge's to skip.

Example keys in this module's tests are made up (`mail`, `work_mail`).
"""

from __future__ import annotations

import heapq
import re
from collections import Counter
from itertools import pairwise
from typing import NamedTuple

from wikiplugin.shared.wikitext import links_of

SYNC_LOG = "raw/sync-log.md"
INDEX = "wiki/index.md"
LOG = "wiki/log.md"
# The rule names save prints in `resolved: <path>: <rule>`; the model copies them into its log entry.
RULE_SYNC_LOG = ("state lines from the side with the later history row; "
                 "both sides' history rows, by date")
RULE_INDEX = "both sides' index rows; the later Updated for a page on both"
RULE_DATES = "the later updated: and status_as_of: dates"

_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_START = re.compile(r"<{7} \S.*", re.ASCII)
_END = re.compile(r">{7} \S.*", re.ASCII)
_BASE = re.compile(r"\|{7}(?: .*)?", re.ASCII)
_ROW = re.compile(r"\| *(%s) *\| *([^|]*?) *\|.*\|" % _DATE, re.ASCII)
_STATE = re.compile(r"([A-Za-z0-9_.-]+):(?: (.*))?", re.ASCII)
_CHECKED = re.compile(r"last_checked_([A-Za-z0-9_.-]+):(?: .*)?", re.ASCII)
_INDEX_ROW = re.compile(r"\| *(\[\[[^\]]*\]\]) *\| *(.*?) *\| *(%s) *\|" % _DATE, re.ASCII)
_ANY_DATE = re.compile(_DATE, re.ASCII)
_KEY = re.compile(r"[A-Za-z0-9_.-]+", re.ASCII)
_FM_DATE = re.compile(r"(updated|status_as_of): (%s)" % _DATE, re.ASCII)

# The parser's states, and what each kind of line moves it to (a missing
# pair is irregular: the file is left).
_OUT, _OURS, _BASE_S, _THEIRS = range(4)
_MOVES = {
    (_OUT, "text"): _OUT, (_OUT, "sep"): _OUT, (_OUT, "eq"): _OUT, (_OUT, "start"): _OURS,
    (_OURS, "text"): _OURS, (_OURS, "base"): _BASE_S, (_OURS, "sep"): _THEIRS,
    (_BASE_S, "text"): _BASE_S, (_BASE_S, "sep"): _THEIRS,
    (_THEIRS, "text"): _THEIRS, (_THEIRS, "end"): _OUT,
}


class Resolved(NamedTuple):
    data: bytes   # the file's new bytes (UTF-8, LF, final newline as it was)
    rule: str     # one of the RULE_* strings
    left: int     # hunks still marked (0: the file is resolved)


class Hunk(NamedTuple):
    ours: list[str]
    base: list[str] | None
    theirs: list[str]
    lines: list[str]  # the hunk as git wrote it, markers included


Part = str | Hunk


def rule_for(path: str) -> str | None:
    """The rule for a repo-relative path (forward slashes), or None."""
    if path == SYNC_LOG:
        return RULE_SYNC_LOG
    if path == INDEX:
        return RULE_INDEX
    if path != LOG and path.startswith("wiki/") and path.endswith(".md"):
        return RULE_DATES
    return None


def needs_sides(path: str) -> bool:
    """True for every path with a rule: resolve needs the whole of each side
    (index stages :2: and :3:), to check that neither holds a line the parser
    would read as a marker, and for raw/sync-log.md its keys and dates."""
    return rule_for(path) is not None


def resolve(path: str, data: bytes, ours: bytes | None,
            theirs: bytes | None) -> Resolved | None:
    """The working-tree file (data, as git left it) with its rule-shaped hunks
    resolved, given both whole sides (ours, theirs: index stages :2: and :3:).
    None: no rule for the path; data or a side missing, not UTF-8, or holding
    \\0 or \\r; a side holding a marker-like line; markers irregular; no
    hunk; no hunk resolved. None means: leave the file exactly as git left it."""
    rule = rule_for(path)
    text, o, t = _decode(data), _decode(ours), _decode(theirs)
    if rule is None or text is None or o is None or t is None or _marked(o) or _marked(t):
        return None
    parts = parse(text)
    if parts is None:
        return None
    if rule == RULE_SYNC_LOG:
        done = _sync_log(parts, o, t)
    elif rule == RULE_INDEX:
        ol, tl = listed_pages(o), listed_pages(t)
        done = {i: index_hunk(p, ol, tl) for i, p in enumerate(parts) if isinstance(p, Hunk)}
    else:
        fm = frontmatter_hunks(parts)
        done = {i: (dates_hunk(p) if i in fm else None)
                for i, p in enumerate(parts) if isinstance(p, Hunk)}
    if not any(v is not None for v in done.values()):
        return None
    out: list[str | Hunk | list[str]] = []
    for i, p in enumerate(parts):
        r = done.get(i)
        out.append(p if r is None else r)
    left = sum(1 for v in done.values() if v is None)
    return Resolved(render(out).encode("utf-8"), rule, left)


def _marked(text: str) -> bool:
    """A line of text the parser would take for a conflict marker (a start,
    end or base marker, or a malformed one): a hunk's lines can't be told
    from git's markers."""
    return any(_kind(line) in ("start", "end", "base", "bad") for line in text.split("\n"))


def _decode(data: bytes | None) -> str | None:
    """data as strict UTF-8 text, or None (also with a \\0 or \\r in it)."""
    if data is None:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\0" in text or "\r" in text:
        return None
    return text


# --- parsing ---------------------------------------------------------------

def _kind(line: str) -> str:
    """start, end, base, sep (exactly seven =), eq (eight or more =), bad (a
    malformed marker) or text."""
    for head, pat, kind in (("<" * 7, _START, "start"), (">" * 7, _END, "end"),
                            ("|" * 7, _BASE, "base")):
        if line.startswith(head):
            return kind if pat.fullmatch(line) else "bad"
    if line.startswith("=" * 7):
        return "sep" if line == "=" * 7 else "eq"
    return "text"


def parse(text: str) -> list[Part] | None:
    """The file as lines (str) and hunks, or None when the markers are
    irregular or there is no hunk."""
    parts: list[Part] = []
    state = _OUT
    cur: list[list[str]] = [[], [], []]  # ours, base, theirs
    raw: list[str] = []
    has_base = False
    for line in text.split("\n"):
        kind = _kind(line)
        nxt = _MOVES.get((state, kind))
        if nxt is None:
            return None
        if state == _OUT and nxt == _OUT:
            parts.append(line)
            continue
        raw.append(line)
        if nxt == _BASE_S and state == _OURS:
            has_base = True
        elif nxt == _OUT:
            parts.append(Hunk(cur[0], cur[1] if has_base else None, cur[2], raw))
            cur, raw, has_base = [[], [], []], [], False
        elif nxt == state:
            cur[(_OURS, _BASE_S, _THEIRS).index(state)].append(line)
        state = nxt
    if state != _OUT or not any(isinstance(p, Hunk) for p in parts):
        return None
    return parts


def render(parts: list[str | Hunk | list[str]]) -> str:
    """The file's text: lines as they are, a hunk as git wrote it, a list as
    the lines a hunk resolved to."""
    out: list[str] = []
    for p in parts:
        if isinstance(p, Hunk):
            out.extend(p.lines)
        elif isinstance(p, list):
            out.extend(p)
        else:
            out.append(p)
    return "\n".join(out)


# --- raw/sync-log.md -------------------------------------------------------

class SideInfo(NamedTuple):
    """What one whole side of raw/sync-log.md tells the rule."""
    ok: bool                 # every table-like line is a history row with a plain key
    ascending: bool          # its history rows are non-decreasing by date
    keys: set[str]           # keys of its history rows and last_checked_ lines
    newest: dict[str, str]   # key -> its newest history row's date
    tables: list[str]        # its table-like lines, lowercased (key mentions)


def side_info(text: str) -> SideInfo:
    """One whole side's keys, newest row dates and table shape. A line is
    table-like when it starts with `|` (after spaces) or holds a `|` and a
    date; one holding a date must be a history row (`_ROW`) whose key is a
    plain `[A-Za-z0-9_.-]+` token, else the side isn't ok."""
    keys: set[str] = set()
    newest: dict[str, str] = {}
    tables: list[str] = []
    dates: list[str] = []
    ok = True
    for line in text.split("\n"):
        c = _CHECKED.fullmatch(line)
        if c:
            keys.add(c.group(1))
        dated = "|" in line and _ANY_DATE.search(line) is not None
        if not (dated or line.lstrip(" ").startswith("|")):
            continue
        tables.append(line.lower())
        if not dated:
            continue  # a header or separator row
        m = _ROW.fullmatch(line)
        if m is None or not _KEY.fullmatch(m.group(2)):
            ok = False
            continue
        k, d = m.group(2), m.group(1)
        keys.add(k)
        newest[k] = max(d, newest.get(k, d))
        dates.append(d)
    ascending = all(x <= y for x, y in pairwise(dates))
    return SideInfo(ok, ascending, keys, newest, tables)


class SyncContext(NamedTuple):
    """Both whole sides, as sync_log_hunk needs them."""
    keys: set[str]
    ours_new: dict[str, str]
    theirs_new: dict[str, str]
    ascending: bool          # both sides' tables are oldest first
    tables: list[str]        # both sides' table-like lines, lowercased

    def mentioned(self, key: str) -> bool:
        """A table-like line of either side names key (any case)."""
        pat = re.compile(r"(?<![A-Za-z0-9_.-])%s(?![A-Za-z0-9_.-])" % re.escape(key.lower()))
        return any(pat.search(t) for t in self.tables)


def _sync_log(parts: list[Part], ours: str,
              theirs: str) -> dict[int, list[str] | None]:
    o, t = side_info(ours), side_info(theirs)
    hunks = [i for i, p in enumerate(parts) if isinstance(p, Hunk)]
    if not (o.ok and t.ok):
        return dict.fromkeys(hunks)
    ctx = SyncContext(o.keys | t.keys, o.newest, t.newest, o.ascending and t.ascending,
                      o.tables + t.tables)
    return {i: sync_log_hunk(p, ctx) for i, p in enumerate(parts) if isinstance(p, Hunk)}


def _state_key(name: str, keys: set[str]) -> str | None:
    """The longest known key name ends with (`_<key>`, a field before it)."""
    hits = [k for k in keys if len(name) > len(k) + 1 and name.endswith("_" + k)]
    return max(hits, key=len) if hits else None


class _Side(NamedTuple):
    states: dict[str, tuple[str, str]]  # name -> (key, line), in the side's order
    rows: list[tuple[str, str, str]]    # (date, key, line)


def _sync_side(lines: list[str], keys: set[str]) -> _Side | None:
    """A hunk side as state lines then history rows, or None when it isn't."""
    states: dict[str, tuple[str, str]] = {}
    rows: list[tuple[str, str, str]] = []
    for line in lines:
        r = _ROW.fullmatch(line)
        if r and _KEY.fullmatch(r.group(2)):
            rows.append((r.group(1), r.group(2), line))
            continue
        s = _STATE.fullmatch(line)
        key = _state_key(s.group(1), keys) if s else None
        if s is None or key is None or rows or s.group(1) in states:
            return None
        states[s.group(1)] = (key, line)
    return _Side(states, rows)


def _winner(key: str, ctx: SyncContext) -> str | None:
    """'ours' or 'theirs' for key, or None when neither side has a row for
    it while a table line names it (the default would be a guess)."""
    on, tn = ctx.ours_new.get(key), ctx.theirs_new.get(key)
    if on is None and tn is None and ctx.mentioned(key):
        return None
    return "ours" if on is not None and (tn is None or on > tn) else "theirs"


def _merged_states(o: _Side, t: _Side, ctx: SyncContext) -> list[str] | None:
    """The state lines, each from its key's winner; None when the winner
    lacks a name the loser has, or a key's winner is unclear."""
    win = {key: _winner(key, ctx) for key, _ in [*t.states.values(), *o.states.values()]}
    if None in win.values():
        return None
    out: list[str] = []
    for name, (key, line) in t.states.items():
        if win[key] == "theirs":
            out.append(line)
        elif name in o.states:
            out.append(o.states[name][1])
        else:
            return None
    for name, (key, line) in o.states.items():
        if name in t.states:
            continue
        if win[key] == "theirs":
            return None
        out.append(line)
    return out


def _merged_rows(o: _Side, t: _Side) -> list[str] | None:
    """Both sides' rows by date, one copy of a row on both; None when a row
    of the same date and key differs between the sides (both edited it)."""
    seen = Counter(line for _, _, line in t.rows)
    mine: list[tuple[str, str, str]] = []
    for row in o.rows:
        if seen[row[2]]:
            seen[row[2]] -= 1
        else:
            mine.append(row)
    theirs_left = {(d, k) for d, k, line in t.rows if seen[line]}
    if any((d, k) in theirs_left for d, k, _ in mine):
        return None
    return [line for _, _, line in heapq.merge(t.rows, mine, key=lambda r: r[0])]


def sync_log_hunk(h: Hunk, ctx: SyncContext) -> list[str] | None:
    """The lines a sync-log hunk resolves to, or None to leave it."""
    o, t = _sync_side(h.ours, ctx.keys), _sync_side(h.theirs, ctx.keys)
    if o is None or t is None or ((o.rows or t.rows) and not ctx.ascending):
        return None
    states = _merged_states(o, t, ctx)
    rows = _merged_rows(o, t)
    if states is None or rows is None:
        return None
    return states + rows


# --- wiki/index.md ---------------------------------------------------------

class _Row(NamedTuple):
    page: str     # lint's identity of the link
    link: str     # the link cell as written
    summary: str
    date: str
    line: str


def _index_rows(lines: list[str]) -> list[_Row] | None:
    """A hunk side's index rows, or None when a line isn't one, a link names
    no page, or a page is there twice."""
    rows: list[_Row] = []
    for line in lines:
        m = _INDEX_ROW.fullmatch(line)
        pages = links_of(m.group(1)) if m else []
        if m is None or not pages or any(r.page == pages[0] for r in rows):
            return None
        rows.append(_Row(pages[0], m.group(1), m.group(2), m.group(3), line))
    return rows


def _sorted(rows: list[_Row]) -> bool:
    return all(a.page <= b.page for a, b in pairwise(rows))


def listed_pages(text: str) -> set[str]:
    """The pages a whole side of the index lists: each table row's first link."""
    return {page for line in text.split("\n") if line.startswith("|")
            for page in links_of(line)[:1]}


def index_hunk(h: Hunk, ours_listed: set[str], theirs_listed: set[str]) -> list[str] | None:
    """The lines an index hunk resolves to, or None to leave it. A page only
    one side has here, listed elsewhere by the other side, was moved or is in
    two hunks: keeping the row would list it twice."""
    o, t = _index_rows(h.ours), _index_rows(h.theirs)
    if o is None or t is None:
        return None
    ours_here, theirs_here = {r.page for r in o}, {r.page for r in t}
    if (ours_here - theirs_here) & theirs_listed or (theirs_here - ours_here) & ours_listed:
        return None
    mine = {r.page: r for r in o}
    out: list[_Row] = []
    for r in t:
        m = mine.get(r.page)
        if m is not None and (m.link != r.link or m.summary != r.summary):
            return None
        out.append(m if m is not None and m.date > r.date else r)
    out.extend(r for r in o if r.page not in theirs_here)
    if _sorted(o) and _sorted(t):
        out.sort(key=lambda r: r.page)
    return [r.line for r in out]


# --- page frontmatter --------------------------------------------------------

def frontmatter_hunks(parts: list[Part]) -> set[int]:
    """The indexes of the hunks inside the page's frontmatter: the file's first
    line `---` to the next plain `---` line. None (an empty set) when the file
    doesn't start with a plain `---`, the frontmatter isn't closed, or a hunk
    before the closing line holds a `---` line on any side."""
    if not parts or parts[0] != "---":
        return set()
    found: set[int] = set()
    for i, p in enumerate(parts[1:], 1):
        if isinstance(p, Hunk):
            if "---" in p.ours or "---" in p.theirs or "---" in (p.base or []):
                return set()
            found.add(i)
        elif p == "---":
            return found
    return set()


def dates_hunk(h: Hunk) -> list[str] | None:
    """The lines a frontmatter hunk resolves to (the later date of each
    updated:/status_as_of: pair), or None to leave it."""
    if len(h.ours) != len(h.theirs):
        return None
    out: list[str] = []
    for a, b in zip(h.ours, h.theirs, strict=True):
        if a == b:
            out.append(b)
            continue
        ma, mb = _FM_DATE.fullmatch(a), _FM_DATE.fullmatch(b)
        if ma is None or mb is None or ma.group(1) != mb.group(1):
            return None
        out.append(a if ma.group(2) > mb.group(2) else b)
    return out
