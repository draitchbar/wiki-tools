"""lint.py: deterministic health checks for a raw/wiki-layout wiki.

`wiki.py lint` (docs/adr.md, 4). The controller: it reads the wiki, git and
the clock. The rules are lint/model.py's, the report's text lint/view.py's.

  wiki.py lint [--plugin DIR]

Run it from inside a wiki. Read-only: prints a Markdown findings report to
stdout and writes nothing. Exit 1: not in a git repo or a bad
WIKI_LINT_TODAY; exit 3: an internal error. wiki_check.py calls report()
in-process.

Checks (inspired by kfchou/wiki-skills' lint-mechanical.py, adapted to the
schema in schema/wiki-layout.md):
  ERROR  missing frontmatter, missing required fields, broken [[links]]
         (not in log.md), removed or changed lines in log.md (uncommitted
         or in the last 30 days of commits; a commit's error names the
         date it ages out of that window)
  WARN   orphan pages, pages missing from index.md, pages without sources,
         bad or inconsistent dates, stale pages, index.md rows whose
         Updated date differs from the page's updated: (only in tables of
         the one format /wiki:init writes: header `| Page | Summary |
         Updated |`, Page a [[link]], Updated a YYYY-MM-DD date; any other
         table or row is skipped), index.md over 300 lines, pages over 400 (not with as_of:),
         open questions (open-questions.md) raised more than 30 days ago,
         ^[open: <id>] markers below wiki/ (not in log.md) with no question
         and questions no file marks, a malformed open-questions.md
         (heading not an ID, duplicate ID, bad kind or raised, pages links
         to no page, merge-conflict lines)
  INFO   pages without status_as_of whose type carries it (its template,
         templates/<type>.md, has a status_as_of field), `sources:`
         entries that match no source of the wiki (only once it has
         .claude/sources/instances/)
In a wiki with an ontology.md, ontology_check.lint_sections adds its findings,
and the data model, not the templates, says which types carry status_as_of (a
missing required one is that module's ERROR, not an INFO).
A status_as_of older than 90 days is a warning on any page but one with
as_of: (a dated analysis, historical by design: no stale findings).

Environment (for tests): WIKI_LINT_TODAY=YYYY-MM-DD overrides today's date.

Which files are pages, and when two links are the same:
- pages are the regular files *.md below wiki/ (symlinks skipped, hidden
  ones included), in byte order of their path; index.md and log.md at the
  top are not pages;
- link targets and slugs are lowercased in ASCII only (tr), and a target is
  [[x]] up to the first | or #, after the last /, trimmed.
"""

from __future__ import annotations

import datetime
import os
from functools import partial

from wikiplugin.guard import contract
from wikiplugin.lint import model as lint_model
from wikiplugin.lint import view as lint_view
from wikiplugin.lint.model import Finding, LogEdit
from wikiplugin.ontology import check as ontology_check
from wikiplugin.shared import questions as shared_questions
from wikiplugin.shared import sourcelib, validation
from wikiplugin.shared.pagelib import pages_of, slug_of
from wikiplugin.shared.sourcelib import Die, git, read_text

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping

LOG_DAYS = 30


def parse_day(s: str) -> datetime.date:
    if not lint_model.DATE.fullmatch(s):
        raise ValueError
    return datetime.date(int(s[:4]), int(s[5:7]), int(s[8:]))


def days_since(today: datetime.date, v: str) -> int | None:
    """Calendar days from v (YYYY-MM-DD) to today, or None."""
    try:
        return (today - parse_day(v)).days
    except ValueError:
        return None


def _today() -> datetime.date:
    given = os.environ.get("WIKI_LINT_TODAY")
    try:
        return parse_day(given) if given else datetime.date.today()
    except ValueError:
        raise Die(f"bad WIKI_LINT_TODAY '{given}'") from None


def status_types(root: str) -> set[str]:
    """Page types whose template's frontmatter has status_as_of."""
    d = root + "/templates"
    try:
        names = os.listdir(d)
    except OSError:
        return set()
    return {n[:-3] for n in names if n.endswith(".md") and not n.startswith(".") and os.path.isfile(f"{d}/{n}")
            and lint_model.has_status_field(read_text(f"{d}/{n}"))}


def log_history(root: str) -> list[LogEdit]:
    """The commits of the last LOG_DAYS days (of the real clock, not
    WIKI_LINT_TODAY) that remove or rewrite lines of wiki/log.md. Restoring
    the lines can't clear these: the commit stays in the window until its
    date plus LOG_DAYS."""
    _, d = git(root, "log", "--no-merges", f"--since={LOG_DAYS} days ago", "--no-color", "-U0",
               "--date=short", "--format=%x01%h%x02%cd%x02%ad, %s", "-p", "--", "wiki/log.md")
    res: list[LogEdit] = []
    for chunk in ("\n" + d).split("\n\x01")[1:]:
        head, _, diff = chunk.partition("\n")
        h, _, rest = head.partition("\x02")
        cd, _, when = rest.partition("\x02")
        n = lint_model.log_removed(diff)
        if n:
            out = (parse_day(cd) + datetime.timedelta(days=LOG_DAYS)).isoformat()
            res.append(LogEdit(h, when, n, out))
    return res


def _uncommitted(root: str) -> int:
    """The lines of wiki/log.md that uncommitted changes remove or rewrite."""
    return lint_model.log_removed(git(root, "diff", "--no-color", "-U0", "HEAD", "--", "wiki/log.md")[1])


def _questions(root: str, texts: Mapping[str, str]) -> lint_model.Questions:
    asked, conflict = shared_questions.read_questions(root) or ([], False)
    searched = [(p, text) for p, text in texts.items() if p != lint_model.LOG]
    return lint_model.Questions(
        asked, conflict, shared_questions.KINDS,
        marked=[(p, m.group(1)) for p, text in searched for m in shared_questions.MARKER.finditer(text)],
        bad_markers=[(p, m.group()) for p, text in searched for m in shared_questions.MARKER_ANY.finditer(text)
                     if not shared_questions.MARKER.fullmatch(m.group())])


def _unknown_sources(root: str, plugin: str | None, pages: tuple[str, ...]) -> list[Finding]:
    """The citations that match no source; none in a wiki without instances."""
    keys = contract.instances(root)
    if not keys:
        return []
    prefixes = {*validation.manual_keys(root),
                *(contract.field(c, "cite_prefix") for _, _, c in sourcelib.contracts_of(root, plugin, keys))}
    cited = {p: contract.list_(f"{root}/wiki/{p}", "sources") for p in pages}
    return list(lint_model.unknown_sources(cited, prefixes))


def report(root: str, plugin: str | None, history: list[LogEdit] | None = None) -> tuple[str, int]:
    """lint's report for the wiki at root: (text, number of errors).
    history: log_history(root), when the caller already has it.
    Raises Die for a bad WIKI_LINT_TODAY."""
    today = _today()
    texts = {p: read_text(f"{root}/wiki/{p}") for p in pages_of(root + "/wiki")}
    ontology = ontology_check.lint_sections(root, texts)
    with_status = status_types(root) if ontology.status_types is None else ontology.status_types
    questions = _questions(root, texts)

    age = partial(days_since, today)
    wiki = lint_model.wiki_of(texts, {p: slug_of(p) for p in texts})
    pages = tuple(p.path for p in wiki.pages)
    findings = [
        *(f for page in wiki.pages for f in lint_model.page_findings(page, age, with_status)),
        *_unknown_sources(root, plugin, pages),
        *lint_model.broken_links(wiki),
        *lint_model.unlinked_pages(wiki),
        *lint_model.index_dates(wiki, age),
        *lint_model.long_files(wiki),
        *lint_model.old_questions(questions, age),
        *lint_model.marker_findings(questions),
        *lint_model.bad_questions(questions, {p.slug for p in wiki.pages}, age),
        *lint_model.log_edits(_uncommitted(root), log_history(root) if history is None else history)]
    result = lint_model.Report(root.rstrip("/").rsplit("/", 1)[-1], today.isoformat(), pages, findings, ontology)
    return lint_view.text(result), result.counts.errors


def wiki_root() -> str:
    top = sourcelib.toplevel(os.getcwd())
    if not top:
        raise Die("not inside a git repo; run from a wiki.")
    return top


def _main(argv: list[str]) -> int:
    given, argv = contract.plugin_arg(argv)
    plugin = contract.PLUGIN if given is None else sourcelib.native(given)
    root = wiki_root()
    if not os.path.isdir(root + "/wiki"):
        sourcelib.out(f"lint: no wiki/ folder in {root}; this wiki does not use the raw/wiki layout.")
        return 0
    text, _ = report(root, plugin)
    sourcelib.out(text)
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("lint", _main, argv)  # an internal error is never a finding
