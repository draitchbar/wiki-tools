"""lint/model.py: lint's rules on plain values. Through the command, its
report and the files it reads: test_lint.py."""

import pytest
from wikiplugin.lint import model as lint_model
from wikiplugin.lint.model import Finding, LogEdit
from wikiplugin.shared import questions as shared_questions

TODAY, TOMORROW, DAY_90, DAY_91 = "2026-10-16", "2026-10-17", "2026-07-18", "2026-07-17"
# The days up to TODAY; any other text is no date.
age = {TODAY: 0, TOMORROW: -1, DAY_90: 90, DAY_91: 91, "2026-10-01": 15, "2026-09-16": 30, "2026-09-15": 31,
       "2026-12-01": -46}.get


def page(body="", **fields):
    fields = {"title": "T", "type": "note", "sources": "x", "created": DAY_91, "updated": DAY_90, **fields}
    return "\n".join(["---", *(f"{k}: {v}" for k, v in fields.items() if v is not None), "---", body, ""])


def wiki(**texts):
    """A wiki of these pages; __ in a name is a folder."""
    texts = {name.replace("__", "/") + ".md": text for name, text in texts.items()}
    return lint_model.wiki_of(texts, {p: p.rsplit("/", 1)[-1].removesuffix(".md") for p in texts})


def of_page(text, status_types=()):
    return [(f.rule, *f.values) for f in lint_model.page_findings(wiki(p=text).pages[0], age, status_types)]


STATUS = ("decision",)


@pytest.mark.parametrize("text, want", [
    pytest.param(page(), [], id="lint-model/page-clean"),
    pytest.param("text", [("no-frontmatter",)], id="lint-model/page-no-frontmatter"),
    pytest.param(page()[:-len("---\n\n")], [("unclosed-frontmatter",)], id="lint-model/page-unclosed"),
    pytest.param("\ufeff" + page(), [], id="lint-model/page-byte-order-mark"),
    pytest.param("\ufeff" + page("pending", updated=DAY_91), [("stale-words", 91, ("pending",))],
                 id="lint-model/page-byte-order-mark-body"),
    pytest.param(page(updated=DAY_90 + "  # reviewed"), [], id="lint-model/date-comment"),
    pytest.param(page(updated=DAY_90 + " "), [], id="lint-model/date-trailing-space"),
    pytest.param(page(updated=f"[{DAY_90}]"), [("not-a-date", "updated", f"[{DAY_90}]")], id="lint-model/date-in-list"),
    pytest.param(page(title="# later"), [("missing-fields", ("title",))], id="lint-model/title-only-comment"),
    pytest.param(page(title="''", sources=None), [("missing-fields", ("title", "sources"))], id="lint-model/page-missing"),
    pytest.param(page(sources="[]"), [("no-sources",)], id="lint-model/page-no-sources"),
    pytest.param(page(updated=TODAY, as_of="soon"), [("not-a-date", "as_of", "soon")], id="lint/as-of-bad-date"),
    pytest.param(page(updated=TOMORROW), [("future-date", "updated", TOMORROW)], id="lint-model/page-future"),
    pytest.param(page(created=DAY_90, updated=DAY_91), [("updated-before-created", DAY_91, DAY_90)],
                 id="lint-model/page-updated-before-created"),
    pytest.param(page("Pending, LATEST\npending", updated=DAY_91), [("stale-words", 91, ("latest", "pending"))],
                 id="lint-model/stale-words"),
    pytest.param(page("pending"), [], id="lint-model/stale-words-at-limit"),
    pytest.param(page(title="pending", updated=DAY_91), [], id="lint-model/stale-words-body-only"),
    pytest.param(page("pending", created=DAY_91, updated=DAY_91, as_of=DAY_91), [], id="lint/as-of-not-stale"),
    pytest.param(page(status_as_of=DAY_91), [("stale-status", "note", DAY_91, 91)], id="lint-model/stale-status"),
    pytest.param(page(status_as_of=DAY_90), [], id="lint-model/stale-status-at-limit"),
    pytest.param(page(status_as_of=DAY_91, as_of=DAY_91), [], id="lint/as-of-status-not-stale"),
    pytest.param(page(type="decision"), [("no-status", "decision")], id="lint-model/no-status"),
    pytest.param(page(type="decision", status_as_of=TODAY), [], id="lint-model/has-status"),
])
def test_page_findings(text, want):
    assert of_page(text, STATUS) == want


@pytest.mark.parametrize("template, want", [
    pytest.param("---\r\ntitle: x\r\nstatus_as_of:\r\n---\r\n", True, id="lint-model/template-status"),
    pytest.param("---\n---\nstatus_as_of: x\n", False, id="lint-model/template-status-in-body"),
    pytest.param("title: x\nstatus_as_of: y\n", False, id="lint-model/template-no-frontmatter"),
    pytest.param("--- \nstatus_as_of:\n---\n", True, id="lint-model/template-fence-spaces"),
    pytest.param("\ufeff---\nstatus_as_of:\n---\n", True, id="lint-model/template-byte-order-mark"),
    pytest.param("---\nstatus_as_of:\n", False, id="lint-model/template-unclosed"),
    pytest.param("", False, id="lint-model/template-empty"),
])
def test_has_status_field(template, want):
    assert lint_model.has_status_field(template) == want


@pytest.mark.parametrize("sources, entries", [
    pytest.param("\n- raw/a.md\n- b", ["raw/a.md", "b"], id="lint-model/sources-no-indent"),
    pytest.param('[raw/a.md, "b, c"]', ["raw/a.md", "b, c"], id="lint-model/sources-inline"),
    pytest.param("a, b", ["a, b"], id="lint-model/sources-one-value"),
    pytest.param("\n  - a  # c\nas-of: x\n  - d", ["a"], id="lint-model/sources-below-another-key"),
    pytest.param('\n  - ""\n  -\n  - # c', [], id="lint-model/sources-empty-items"),
    pytest.param("# none yet", [], id="lint-model/sources-only-comment"),
    pytest.param("{}", [], id="lint-model/sources-map"),
])
def test_sources(sources, entries):
    text = page(sources=sources)
    assert wiki(p=text).pages[0].sources == tuple(entries)
    assert of_page(text) == ([] if entries else [("no-sources",)])


@pytest.mark.checks("lint-model/broken-links")
def test_broken_links():
    """Grouped by target; a link in log.md or to index.md is not one."""
    w = wiki(a="[[gone]] [[gone]] [[b]] [[index]]", b="[[gone]] [[also gone]]", index="", log="[[old name]]")
    assert lint_model.broken_links(w) == [Finding("broken-link", "also gone", (("b.md",),)),
                                          Finding("broken-link", "gone", (("a.md", "b.md"),))]


@pytest.mark.checks("lint-model/unlinked-pages")
def test_unlinked_pages():
    """A page's own link, index.md's and log.md's don't save it from being an orphan."""
    w = wiki(a="[[a]] [[b]]", b="", c="", index="[[a]]", log="[[c]]")
    assert [(f.rule, f.subject) for f in lint_model.unlinked_pages(w)] == [
        ("orphan", "a.md"), ("not-in-index", "b.md"), ("orphan", "c.md"), ("not-in-index", "c.md")]


def of_length(lines, text=""):
    """text padded to this many lines."""
    return text + "x\n" * (lines - text.count("\n"))


@pytest.mark.parametrize("name, text, found", [
    pytest.param("a", of_length(400, page()), [], id="lint-model/long-page-at-limit"),
    pytest.param("a", of_length(401, page()), [Finding("long-page", "a.md", (401,))], id="lint-model/long-page"),
    pytest.param("a", of_length(401), [Finding("long-page", "a.md", (401,))], id="lint-model/long-page-no-frontmatter"),
    pytest.param("a", of_length(401, page(as_of=DAY_91)), [], id="lint-model/long-page-as-of"),
    pytest.param("index", of_length(300), [], id="lint-model/long-index-at-limit"),
    pytest.param("index", of_length(301), [Finding("long-index", "index.md", (301,))], id="lint-model/long-index"),
    pytest.param("log", of_length(401), [], id="lint-model/long-log"),
])
def test_long_files(name, text, found):
    assert list(lint_model.long_files(wiki(**{name: text}))) == found


HEAD = "| Page | Summary | Updated |\n|---|---|---|\n"


@pytest.mark.parametrize("index, found", [
    pytest.param(HEAD + "| [[a]] | Matches | 2026-10-01 |", [], id="lint/index-date-match"),
    pytest.param(HEAD + "| [[a]] | Newer \\| than the page | 2026-10-05 |", ["2026-10-05"], id="lint/index-date-newer"),
    pytest.param((HEAD + "| [[a]] | CRLF | 2026-02-02 |").replace("\n", "\r\n"), ["2026-02-02"], id="lint/index-date-crlf"),
    pytest.param(HEAD + "| [[a]] | No date | |", [], id="lint/index-row-without-date"),
    pytest.param(HEAD + "| [[a]] and [[a]] | Two links | 2026-01-01 |\n| [[ghost]] | No page | 2026-01-01 |", [],
                 id="lint-model/index-row-not-one-page"),
    pytest.param("| Page | Notes | Date |\n|---|---|---|\n| [[a]] | Other table | 2026-01-01 |", [],
                 id="lint/index-other-table-skipped"),
    pytest.param(HEAD + "\nText\n| [[a]] | Not under a header | 2026-01-01 |", [], id="lint/index-row-without-header-skipped"),
    pytest.param(HEAD + "| [[twin]] | Two files | 2026-01-01 |\n| [[index]] | No page | 2026-01-01 |", [],
                 id="lint-model/index-slug-of-two"),
])
def test_index_dates(index, found):
    dated = page(updated="2026-10-01")
    w = wiki(a=dated, m__twin=dated, n__twin=dated, index=index)
    assert list(lint_model.index_dates(w, age)) == [Finding("index-date", "a.md", (d, "2026-10-01")) for d in found]


@pytest.mark.parametrize("entries, unknown", [
    pytest.param(['"Web: example.com"', '"gmail: B"', "Gmail B", '"Local file: raw/a.pdf"', "raw: b", "User statement x",
                  "https://e"], [], id="lint/prefix-case-and-local-file"),
    # A codebase instance's pull request, as its contract's Cite writes it.
    pytest.param(['"Codebase core: PR #12 Fix: it (merged 2026-10-01)"', '"core PR #12"'], ["core PR #12"],
                 id="lint-model/source-codebase-pull-request"),
    pytest.param(["Gmailx: a", "webb: a", "RAW/x", ": x"], ["Gmailx: a", "webb: a", "RAW/x", ": x"],
                 id="lint-model/source-near-miss"),
    # Unescaped only in double quotes.
    pytest.param(['"Brave \\"garden\\" C:\\\\x"', "'Brave \\\"kept\\\"'", 'Brave \\"kept\\" x'],
                 ['Brave "garden" C:\\x', 'Brave \\"kept\\"', 'Brave \\"kept\\" x'], id="lint/source-yaml-unescape"),
])
def test_unknown_sources(entries, unknown):
    cited = wiki(a=page(sources="".join(f"\n  - {e}" for e in entries)))
    found = lint_model.unknown_sources(cited, ["Gmail", "web", "Codebase", ""])
    assert list(found) == [Finding("unknown-source", "a.md", (s,)) for s in unknown]


@pytest.mark.checks("lint-model/log-edits")
def test_log_edits():
    edit = LogEdit("abc1234", "2026-10-01, Rewrite", 2, "2026-10-31")
    assert lint_model.log_edits(0, []) == []
    assert lint_model.log_edits(1, [edit]) == [
        Finding("log-uncommitted", "log.md", (1,)), Finding("log-commit", "abc1234", ("2026-10-01, Rewrite", 2, "2026-10-31"))]
    assert lint_model.log_removed("--- a/wiki/log.md\n+++ b/wiki/log.md\n-old\n+new\n--- dashes\n") == 2


def questions(text, marked=(), bad_markers=()):
    asked, conflict = shared_questions.open_questions(text)
    return lint_model.Questions(asked, conflict, shared_questions.KINDS, marked, bad_markers)


def question(qid, kind="unclear", raised="2026-10-01, raw", pages="[[a]]"):
    return f"### {qid}\n- kind: {kind}\n- raised: {raised}\n- pages: {pages}\n\n"


@pytest.mark.checks("lint-model/old-questions")
def test_old_questions():
    asked = questions(question("q-2026-09-16-fresh", raised="2026-09-16") + question("q-2026-09-15-old", raised="2026-09-15")
                      + question("q-2026-09-01-undated", raised="soon"))
    assert list(lint_model.old_questions(asked, age)) == [Finding("old-question", "q-2026-09-15-old", ("2026-09-15", 31))]


@pytest.mark.checks("lint-model/marker-findings")
def test_marker_findings():
    """A marker in index.md counts; an unmarked duplicate is reported once,
    a suspicious question or a bad ID not at all."""
    dup = question("q-2026-10-09-dup")
    asked = questions(question("q-2026-10-01-in-index") + dup + dup + question("q-2026-10-02-planted", "suspicious")
                      + question("Bad heading"),
                      [("index.md", "q-2026-10-01-in-index"), ("b.md", "q-2026-10-05-gone"), ("b.md", "q-2026-10-05-gone")],
                      [("a.md", "^[open: q-2026-10-1-bad]")])
    assert lint_model.marker_findings(asked) == [
        Finding("marker-not-an-id", "a.md", ("^[open: q-2026-10-1-bad]",)),
        Finding("marker-without-question", "b.md", ("q-2026-10-05-gone",)),
        Finding("question-without-marker", "q-2026-10-09-dup")]


@pytest.mark.parametrize("text, problems", [
    pytest.param(question("q-2026-10-01-ok"), [], id="lint-model/question-ok"),
    pytest.param(question("Bad heading"), [Finding("not-an-id")], id="lint-model/question-id"),
    pytest.param(question("q-2026-10-01-ok", kind="guess"), [Finding("unknown-kind", "guess", (shared_questions.KINDS,))],
                 id="lint-model/question-kind"),
    pytest.param("### q-2026-10-01-ok\n", [Finding("no-kind"), Finding("no-raised")], id="lint-model/question-empty"),
    pytest.param(question("q-2026-10-01-ok", raised="soon"), [Finding("raised-not-a-date", "soon")],
                 id="lint-model/question-raised"),
    pytest.param(question("q-2026-10-05-later", raised="2026-12-01, raw"), [Finding("raised-in-future", "2026-12-01")],
                 id="lint/questions-raised-in-future"),
    pytest.param(question("q-2026-10-01-in-index", pages="[[a]] [[index]]"), [Finding("links-to-no-page", "index")],
                 id="lint/questions-index-is-no-page"),
])
def test_bad_questions(text, problems):
    found = [f.values[0] for f in lint_model.bad_questions(questions(text), {"a"}, age)]
    assert found == ([tuple(problems)] if problems else [])


@pytest.mark.checks("lint-model/question-file")
def test_bad_question_file():
    text = "=======\n" + 2 * question("q-2026-10-01-ok")
    assert list(lint_model.bad_questions(questions(text), {"a"}, age)) == [
        Finding("conflict-lines"), Finding("bad-question", "q-2026-10-01-ok", ((Finding("duplicate-id"),),))]
