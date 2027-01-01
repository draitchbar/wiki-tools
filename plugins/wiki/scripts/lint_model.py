"""lint_model.py: lint's rules, as pure functions from a wiki's texts to
findings. lint.py reads the wiki and the clock, lint_view.py has the wording.

Days are counted by the caller: an `Age` gives the calendar days from a
YYYY-MM-DD date to today, below 0 for a later one, None for no such date.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal, NamedTuple

from hookjson import lower
from wikitext import _SP, links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence

    from ontology_check import LintPart
    from sourcelib import Question

    Age = Callable[[str], int | None]
    Value = str | int | tuple[str, ...] | tuple["Finding", ...]

INDEX, LOG = "index.md", "log.md"
NOT_PAGES = (INDEX, LOG)
STALE_DAYS = 90
QUESTION_DAYS = 30
PAGE_LINES = 400
INDEX_LINES = 300
REQUIRED = ("title", "type", "sources", "created", "updated")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
# Words that suggest a claim goes out of date (English and Danish).
STALE_WORDS = re.compile("pending|awaiting|not yet|currently|latest|expected|upcoming|"
                         "afventer|venter på|endnu ikke", re.IGNORECASE)

_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_KEY = re.compile(r"[A-Za-z_]+:", re.ASCII)
_VAL_HEAD = re.compile(r"[^:]*:[ \t\n\v\f\r]*")
_VAL_QUOTES = re.compile(r"^[\"']|[\"'][ \t\n\v\f\r]*$")
_DQ_ESC = re.compile(r'\\(["\\])')  # \" and \\ in a double-quoted YAML string
_SRC_ITEM = re.compile(r"[ \t\n\v\f\r]+-[ \t\n\v\f\r]*[^ \t\n\v\f\r]")
_LOG_OLD = re.compile(r"--- (a/|/dev/null)")
_IDX_CELL = re.compile(r"(?<!\\)\|")
_IDX_LINK = re.compile(r"\[\[[^\]\n]+\]\]")
_SKIP_SRC = ("raw/", "raw:", "Local file: raw/", "local file: raw/", "User statement",
             "http://", "https://")

Rule = Literal[
    "no-frontmatter", "missing-fields", "broken-link", "log-uncommitted", "log-commit",
    "orphan", "not-in-index", "index-date", "no-sources", "not-a-date", "future-date", "updated-before-created",
    "stale-words", "stale-status", "long-page", "long-index", "old-question", "marker-not-an-id", "marker-without-question",
    "question-without-marker", "conflict-lines", "bad-question",
    "no-status", "unknown-source"]
# What can be wrong with one question: the values of a bad-question.
Problem = Literal["not-an-id", "duplicate-id", "no-kind", "unknown-kind", "no-raised", "raised-not-a-date",
                  "raised-in-future", "links-to-no-page"]
Severity = Literal["ERROR", "WARN", "INFO"]
_ERRORS = frozenset({"no-frontmatter", "missing-fields", "broken-link", "log-uncommitted", "log-commit"})
_INFOS = frozenset({"no-status", "unknown-source"})


class Finding(NamedTuple):
    rule: Rule | Problem
    subject: str = ""  # the page (below wiki/), link target, commit or question it is about
    values: tuple[Value, ...] = ()  # the rest of its line, in lint_view.LINES' order


class LogEdit(NamedTuple):
    """A commit that removes or rewrites lines of wiki/log.md."""
    hash: str
    when: str  # its date and subject
    lines: int
    ages_out: str  # the date it leaves the window lint looks at


@dataclass(frozen=True)
class Page:
    path: str  # below wiki/
    slug: str
    text: str
    has_frontmatter: bool
    fields: Mapping[str, str]
    sources: int  # -1: no sources key


@dataclass(frozen=True)
class Wiki:
    pages: tuple[Page, ...]  # without index.md and log.md
    slugs: Mapping[str, str]  # path -> slug, those two included
    linked_from: Mapping[str, frozenset[str]]  # link target -> the paths that link to it
    index: str  # index.md's text


@dataclass(frozen=True)
class Questions:
    """The wiki's deferred questions, and their markers in every file but log.md."""
    asked: Sequence[Question]
    conflict: bool  # open-questions.md has merge-conflict lines
    kinds: tuple[str, ...]
    marked: Collection[tuple[str, str]]  # (path, question id)
    bad_markers: Collection[tuple[str, str]]  # (path, the marker as written)


class Counts(NamedTuple):
    errors: int
    warnings: int
    infos: int


@dataclass(frozen=True)
class Report:
    name: str
    today: str
    pages: tuple[str, ...]
    findings: Sequence[Finding]
    ontology: LintPart

    @property
    def counts(self) -> Counts:
        of = [severity(f.rule) for f in self.findings]
        return Counts(of.count("ERROR") + self.ontology.errors, of.count("WARN") + self.ontology.warnings,
                      of.count("INFO") + self.ontology.infos)


def severity(rule: str) -> Severity:
    return "ERROR" if rule in _ERRORS else "INFO" if rule in _INFOS else "WARN"


def byte_order(s: str) -> bytes:
    """The sort key of `LC_ALL=C sort`; s may hold bytes that aren't UTF-8."""
    return s.encode("utf-8", errors="surrogateescape")


# --- reading the texts -------------------------------------------------------

def text_lines(text: str) -> list[str]:
    """awk's records: split on newline, no empty record after a final one."""
    ls = text.split("\n")
    if ls[-1] == "":
        ls.pop()
    return ls


def has_status_field(template: str) -> bool:
    """Whether the template's frontmatter has status_as_of."""
    first, *rest = text_lines(template.replace("\r", "")) or [""]
    fields = rest[:rest.index("---")] if "---" in rest else rest
    return first == "---" and any(ln.startswith("status_as_of:") for ln in fields)


def _val(s: str) -> str:
    m = _VAL_HEAD.match(s)
    assert m is not None  # the caller's _KEY match guarantees the ':'
    s = s[m.end():]
    return _VAL_QUOTES.sub("", s)


def facts(text: str) -> tuple[bool, dict[str, str], int]:
    """has_fm, the frontmatter values and the number of sources (-1: no
    sources key). Lint's own reading, not contract.py's: one CR is stripped
    per line, any `key:` line of [A-Za-z_] sets the current key, one quote is
    stripped at each end of a value, and an inline `sources: a, b` counts its
    commas."""
    f = {"title": "", "type": "", "created": "", "updated": "", "status_as_of": "", "as_of": ""}
    ls = [ln.removesuffix("\r") for ln in text_lines(text)]
    if not ls or not _FENCE.fullmatch(ls[0]):
        return False, f, -1
    nsrc, seen, cur = 0, False, ""  # cur: the current key ("": none yet)
    for ln in ls[1:]:
        if _FENCE.fullmatch(ln):
            break
        if _KEY.match(ln):
            key = ln.split(":", 1)[0]
            cur = key
            if key in f:
                f[key] = _val(ln)
            elif key == "sources":
                v, seen = _val(ln), True
                if v not in ("", "[]"):
                    nsrc += v.count(",") + 1
        elif cur == "sources" and _SRC_ITEM.match(ln):
            nsrc += 1
    return True, f, (nsrc if seen else -1)


def missing_fields(f: Mapping[str, str], nsrc: int) -> list[str]:
    """The REQUIRED fields that facts() found no value for; of sources, no key."""
    return [k for k in REQUIRED if (nsrc == -1 if k == "sources" else not f[k])]


def body_lines(text: str) -> list[str]:
    """The lines after the second one that starts with ---, but for those
    that start with it themselves."""
    n = 0
    res: list[str] = []
    for ln in text_lines(text):
        if ln.startswith("---"):
            n += 1
        elif n >= 2:
            res.append(ln)
    return res


def _cells(ln: str) -> list[str] | None:
    """The cells of a table row (| split, \\| kept), or None."""
    ln = ln.strip(_SP)
    if not (ln.startswith("|") and ln.endswith("|")) or len(ln) < 2:
        return None
    return [c.strip(_SP) for c in _IDX_CELL.split(ln[1:-1])]


def index_rows(text: str) -> list[tuple[str, str]]:
    """(link target, Updated date) of each row of index.md's
    `| Page | Summary | Updated |` tables whose Page cell is one [[link]]
    and whose Updated cell is a YYYY-MM-DD date. Other rows are skipped."""
    res: list[tuple[str, str]] = []
    in_table = False
    for ln in text_lines(text):
        cells = _cells(ln)
        if cells is None:
            in_table = False
        elif cells == ["Page", "Summary", "Updated"]:
            in_table = True
        elif in_table and len(cells) == 3 and _IDX_LINK.fullmatch(cells[0]) \
                and DATE.fullmatch(cells[2]):
            t = links_of(cells[0])
            if t:
                res.append((t[0], cells[2]))
    return res


def log_removed(diff: str) -> int:
    """Removed lines in a diff: ^- but not ^--- a/ or ^--- /dev/null."""
    return sum(1 for ln in text_lines(diff) if ln.startswith("-") and not _LOG_OLD.match(ln))


def wiki_of(texts: Mapping[str, str], slugs: Mapping[str, str]) -> Wiki:
    """texts and slugs: of every page, index.md and log.md, by path below
    wiki/, in byte order."""
    linked_from: dict[str, set[str]] = {}
    for path, text in texts.items():
        for target in links_of(text):
            linked_from.setdefault(target, set()).add(path)
    return Wiki(tuple(Page(p, slugs[p], text, *facts(text)) for p, text in texts.items() if p not in NOT_PAGES),
                slugs, {target: frozenset(paths) for target, paths in linked_from.items()}, texts.get(INDEX, ""))


# --- one page ----------------------------------------------------------------

def page_findings(page: Page, age: Age, status_types: Collection[str]) -> Iterator[Finding]:
    """What the page's own text shows; status_types: the page types that
    carry status_as_of."""
    if not page.has_frontmatter:
        yield Finding("no-frontmatter", page.path)
        return
    if missing := missing_fields(page.fields, page.sources):
        yield Finding("missing-fields", page.path, (tuple(missing),))
    if page.sources == 0:
        yield Finding("no-sources", page.path)
    yield from _bad_dates(page, age)
    if not page.fields["as_of"]:  # with it, a dated analysis: historical by design
        yield from _stale(page, age)
    page_type = page.fields["type"]
    if not page.fields["status_as_of"] and page_type and page_type in status_types:
        yield Finding("no-status", page.path, (page_type,))


def _bad_dates(page: Page, age: Age) -> Iterator[Finding]:
    for field in ("created", "updated", "status_as_of", "as_of"):
        if value := page.fields[field]:
            days = age(value)
            if days is None:
                yield Finding("not-a-date", page.path, (field, value))
            elif days < 0:
                yield Finding("future-date", page.path, (field, value))
    created, updated = page.fields["created"], page.fields["updated"]
    if created and updated and byte_order(updated) < byte_order(created):
        yield Finding("updated-before-created", page.path, (updated, created))


def _word_order(word: str) -> tuple[str, str]:
    """`sort -u` in a UTF-8 locale: case-blind first, then lower case before
    upper ("venter på" before "venter pÅ")."""
    return (word.lower(), word.swapcase())


def _stale(page: Page, age: Age) -> Iterator[Finding]:
    status = page.fields["status_as_of"]
    since_update, since_status = age(page.fields["updated"]) or 0, age(status) or 0
    if since_update > STALE_DAYS:
        words = {lower(m.group()) for ln in body_lines(page.text) for m in STALE_WORDS.finditer(ln)}
        if words:
            yield Finding("stale-words", page.path, (since_update, tuple(sorted(words, key=_word_order))))
    if since_status > STALE_DAYS:
        yield Finding("stale-status", page.path, (page.fields["type"], status, since_status))


# --- pages together ----------------------------------------------------------

def broken_links(wiki: Wiki) -> list[Finding]:
    """A finding per target without a page. log.md's links don't count: its
    entries are never edited, so after a rename they keep the old name."""
    known = set(wiki.slugs.values())
    pairs = sorted({f"{target}\t{path}" for target, paths in wiki.linked_from.items() if target not in known
                    for path in paths if path != LOG}, key=byte_order)
    linking: dict[str, list[str]] = {}
    for pair in pairs:
        target, path = pair.split("\t", 1)
        linking.setdefault(target, []).append(path)
    return [Finding("broken-link", target, (tuple(linking[target]),)) for target in sorted(linking, key=byte_order)]


def unlinked_pages(wiki: Wiki) -> Iterator[Finding]:
    """Pages no other page links to (index.md and log.md don't count), and
    pages index.md doesn't."""
    for page in wiki.pages:
        linking = wiki.linked_from.get(page.slug, frozenset())
        if not linking - {page.path, *NOT_PAGES}:
            yield Finding("orphan", page.path)
        if INDEX not in linking:
            yield Finding("not-in-index", page.path)


def index_dates(wiki: Wiki, age: Age) -> Iterator[Finding]:
    """The rows of index.md whose Updated isn't the page's `updated:`. A slug
    of two files, or of index.md or log.md, is skipped."""
    files = Counter(wiki.slugs.values())
    pages = {p.slug: p for p in wiki.pages if files[p.slug] == 1}
    for slug, date in index_rows(wiki.index):
        if slug in pages:
            updated = pages[slug].fields["updated"]
            if age(updated) is not None and updated != date:
                yield Finding("index-date", pages[slug].path, (date, updated))


def long_files(wiki: Wiki) -> Iterator[Finding]:
    """Pages and index.md over their line limit; not log.md, which only grows."""
    for page in wiki.pages:
        lines = len(text_lines(page.text))
        if lines > PAGE_LINES and not page.fields["as_of"]:  # a dated analysis isn't rewritten
            yield Finding("long-page", page.path, (lines,))
    if (lines := len(text_lines(wiki.index))) > INDEX_LINES:
        yield Finding("long-index", INDEX, (lines,))


def unknown_sources(cited: Mapping[str, Iterable[str]], prefixes: Iterable[str]) -> Iterator[Finding]:
    """The `sources:` entries that start with no prefix (a source type's
    cite_prefix, a manual key), "raw/" or "raw:", "User statement" or a URL.
    cited: path -> its entries as written, quotes included."""
    known = tuple(lower(p) + end for p in prefixes if p for end in (":", " "))
    for path, entries in cited.items():
        for entry in entries:
            source = _unquoted(entry)
            if not source.startswith(_SKIP_SRC) and not lower(source).startswith(known):
                yield Finding("unknown-source", path, (source,))


def _unquoted(entry: str) -> str:
    """The entry without a quote at either end; \\" and \\\\ unescaped in a
    double-quoted one."""
    inner = re.sub(r"[\"']$", "", re.sub(r"^[\"']", "", entry))
    return _DQ_ESC.sub(r"\1", inner) if len(entry) > 1 and entry[0] == entry[-1] == '"' else inner


def log_edits(uncommitted: int, history: Iterable[LogEdit]) -> list[Finding]:
    """log.md is append-only: every removed or rewritten line is an error."""
    return [*([Finding("log-uncommitted", LOG, (uncommitted,))] if uncommitted else []),
            *(Finding("log-commit", e.hash, (e.when, e.lines, e.ages_out)) for e in history)]


# --- the open questions ------------------------------------------------------

def old_questions(questions: Questions, age: Age) -> Iterator[Finding]:
    for q in questions.asked:
        raised = q.raised_date.isoformat() if q.raised_date else ""
        days = age(raised) or 0
        if days > QUESTION_DAYS:
            yield Finding("old-question", q.id, (raised, days))


def marker_findings(questions: Questions) -> list[Finding]:
    """Markers that are no question ID, markers without a question, and
    questions without a marker (a suspicious one needs none)."""
    ids = [q.id for q in questions.asked]
    marked = {i for _, i in questions.marked}
    return [*(Finding("marker-not-an-id", path, (marker,)) for path, marker in questions.bad_markers),
            *(Finding("marker-without-question", path, (i,))
              for path, i in sorted(set(questions.marked), key=lambda m: (byte_order(m[0]), m[1])) if i not in ids),
            *(Finding("question-without-marker", q.id) for n, q in enumerate(questions.asked)
              if q.valid and q.kind != "suspicious" and q.id not in marked and q.id not in ids[:n])]


def bad_questions(questions: Questions, page_slugs: Collection[str], age: Age) -> Iterator[Finding]:
    """What is wrong with open-questions.md itself, a finding per question."""
    if questions.conflict:
        yield Finding("conflict-lines")
    ids = [q.id for q in questions.asked]
    for n, q in enumerate(questions.asked):
        problems = (*([] if q.valid else [Finding("not-an-id")]),
                    *([Finding("duplicate-id")] if q.id in ids[:n] else []),
                    *_kind_problems(q, questions.kinds), *_raised_problems(q, age),
                    *(Finding("links-to-no-page", t) for t in links_of(q.pages) if t not in page_slugs))
        if problems:
            yield Finding("bad-question", q.id, (problems,))


def _kind_problems(q: Question, kinds: tuple[str, ...]) -> list[Finding]:
    if q.kind in kinds:
        return []
    return [Finding("unknown-kind", q.kind, (kinds,)) if q.kind else Finding("no-kind")]


def _raised_problems(q: Question, age: Age) -> list[Finding]:
    if q.raised_date is None:
        return [Finding("raised-not-a-date", q.raised) if q.raised else Finding("no-raised")]
    raised = q.raised_date.isoformat()
    return [Finding("raised-in-future", raised)] if (age(raised) or 0) < 0 else []


# --- the judgement pass ------------------------------------------------------

def clusters(paths: Iterable[str]) -> dict[str, list[str]]:
    """The pages to read side by side for contradictions: one group per
    top-level folder of wiki/."""
    found: dict[str, list[str]] = {}
    for path in paths:
        found.setdefault(path.split("/", 1)[0] if "/" in path else "(top level)", []).append(path)
    return found
