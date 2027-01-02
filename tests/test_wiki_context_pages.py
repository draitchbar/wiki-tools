"""wc_pages.py, the wiki-context server's page reader and shared types:
frontmatter (parity with the plugin's), sections and slugs, links, the
served set, path confinement, and the story's FakeSource. Pure functions,
in-process; real git only in the story's smoke test (fast-import, three
ls-tree)."""

import subprocess
import unicodedata

import pytest
from wikiplugin.shared import frontmatter

from wiki_context_story import (
    FAKE_SHAS,
    FOLDER,
    NOT_SERVED,
    NOT_SHARED,
    PAGES_C1,
    PAGES_C2,
    PARITY,
    SYMLINK,
    built_wiki,  # noqa: F401  (a fixture)
    fake_wiki,
    wc_pages,
)

C1, SIDE, C2, NO_WIKI = (FAKE_SHAS[n] for n in ("C1", "side", "C2", "no-wiki"))


def p(id_, *values):
    return pytest.param(*values, id="wc-pages/" + id_)


def snap(sha=C2):
    f = fake_wiki()
    return f.snapshot(f.resolve(sha))


# --- frontmatter --------------------------------------------------------------------

@pytest.mark.parametrize("case,text", [p("parity-" + n, n, t) for n, t in PARITY])
def test_props_parity(case, text):
    if case in NOT_SHARED:
        pytest.skip(NOT_SHARED[case])
    assert wc_pages.props(text) == frontmatter.props(text)


@pytest.mark.checks("wc-pages/parity-table")
def test_parity_table():
    ids = [n for n, _ in PARITY]
    assert len(ids) == len(set(ids))
    assert set(NOT_SHARED) <= set(ids)
    assert not NOT_SHARED


@pytest.mark.parametrize("text,problem", [
    p("fm-none", "---\ntitle: A\n---\nbody\n", ""),
    p("fm-no-frontmatter", "title: A\n", ""),
    p("fm-not-closed", "---\ntitle: A\n\nbody\n", "no closing ---"),
    p("fm-unread-key", "---\ntitle: A\ndue date: 1\n---\n", "line 3 not read"),
    p("fm-unread-bom-crlf", "\ufeff---\r\ntitle: A\r\n\r\n# c\r\n\u00e9: 2\r\n---\r\n", "line 5 not read"),
    p("fm-nested-map", "---\nx:\n  y: 1\ntype: a\n---\n", "line 3 not read"),
    p("fm-deeper-item", "---\nabout:\n  - a\n    - x\n---\n", "line 4 not read"),
    p("fm-item-without-key", "---\n  - a\ntitle: b\n---\n", "line 2 not read"),
    p("fm-list-gaps-read", "---\nabout:\n\n  # note\n  - a\n  -\n---\n", ""),
])
def test_frontmatter_problem(text, problem):
    assert wc_pages.parse_page("wiki/a.md", text).frontmatter_problem == problem


@pytest.mark.checks("wc-pages/body-start")
def test_body_start():
    assert wc_pages.parse_page("wiki/a.md", "---\ntitle: A\n---\nbody\n").body_start == 4
    assert wc_pages.parse_page("wiki/a.md", "# A\n").body_start == 1
    broken = wc_pages.parse_page("wiki/a.md", PAGES_C1["wiki/topics/broken-frontmatter.md"])
    assert (broken.body_start, broken.props, broken.frontmatter_problem) == (1, {}, "no closing ---")


@pytest.mark.checks("wc-pages/values")
def test_values():
    page = wc_pages.parse_page("wiki/a.md", '---\nexplains: ["[[a]]", b]\nstatus: current\nempty:\n'
                                            "one: [x]\n---\n")
    assert wc_pages.values(page, "explains") == ("[[a]]", "b")
    assert wc_pages.values(page, "status") == ("current",)
    assert wc_pages.values(page, "empty") == wc_pages.values(page, "missing") == ()
    assert wc_pages.value(page, "status") == "current"
    assert wc_pages.value(page, "one") == "x"
    assert wc_pages.value(page, "explains") == "[[a]]"
    assert wc_pages.value(page, "empty") == wc_pages.value(page, "missing") == ""


# --- title, type, summary -------------------------------------------------------------

@pytest.mark.parametrize("path,title,type_,summary", [
    p("title-prop", "wiki/components/billing.md", "Billing", "component",
      "Billing turns orders into invoices for customers of example.com. Every invoice is sent once."),
    p("title-h1", "wiki/topics/unresolved.md", "Unresolved links", "", "See [[nowhere]] and [[billing]]."),
    p("title-stem", "wiki/topics/fl\u00f8jn-guide.md", "fl\u00f8jn-guide", "",
      "A guide with a non-ASCII name and no heading."),
    p("title-unclosed-frontmatter", "wiki/topics/broken-frontmatter.md", "broken-frontmatter", "",
      "--- type: topic title: Broken"),
    p("summary-after-heading", "wiki/decisions/use-decimal-money.md", "Use decimal money", "decision",
      "Money is stored as integer cents, never as floats."),
    p("bom-page", "wiki/topics/bom-page.md", "BOM page", "topic", "Starts with a BOM."),
    p("crlf-page", "wiki/topics/crlf-page.md", "CRLF page", "topic", "Written on Windows."),
    p("ontology", "ontology.md", "Ontology", "", "Types: component, decision, topic."),
])
def test_page_fields(path, title, type_, summary):
    page = snap().pages[path]
    assert (page.title, page.type, page.summary) == (title, type_, summary)


@pytest.mark.checks("wc-pages/summary-rules")
def test_summary_rules():
    long = "word " * 60
    text = "# T\n\n- a list line\n```\nin a fence\n```\n## H\n" + long + "\nnext line\n\nlater\n"
    page = wc_pages.parse_page("wiki/a.md", text)
    assert page.summary == (long.strip() + " next line")[:200].rstrip()
    assert len(page.summary) <= wc_pages.SUMMARY_CHARS
    assert wc_pages.parse_page("wiki/a.md", "---\ntitle: '  '\n---\n").title == "a"
    assert wc_pages.parse_page("wiki/a.md", "before\n```\ncode\n```\nafter\n").summary == "before"
    assert wc_pages.parse_page("wiki/a.md", "before\n~~~\nunclosed\n").summary == "before"


@pytest.mark.checks("wc-pages/page-fields-lists")
def test_page_lists():
    billing = snap().pages["wiki/components/billing.md"]
    assert (billing.aliases, billing.updated) == (("invoicing",), "2026-01-09")
    notes = snap(C1).pages["wiki/topics/release-notes.md"]
    assert notes.sources == ("Ticket XYZ-9", "src/billing/invoice.py")


# --- sections and slugs ---------------------------------------------------------------

@pytest.mark.parametrize("headings,want", [
    p("slug-plain", ["Decisions"], ["decisions"]),
    p("slug-punctuation", ['Re: offer "v2"'], ["re-offer-v2"]),
    p("slug-latin", ["Gr\u00f8m \u00c6vel"], ["gr\u00f8m-\u00e6vel"]),
    p("slug-greek", ["\u0395\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac"], ["\u03b5\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac"]),
    p("slug-devanagari-marks", ["\u0939\u093f\u0928\u094d\u0926\u0940 \u0928\u094b\u091f\u094d\u0938"],
      ["\u0939\u093f\u0928\u094d\u0926\u0940-\u0928\u094b\u091f\u094d\u0938"]),
    p("slug-thai", ["\u0e44\u0e21\u0e49\u0e15\u0e23\u0e35"], ["\u0e44\u0e21\u0e49\u0e15\u0e23\u0e35"]),
    p("slug-nfc", ["Cafe\u0301", "Caf\u00e9"], ["caf\u00e9", "caf\u00e9-2"]),
    p("slug-dotted-i", ["\u0130lmo"], ["i\u0307lmo"]),
    p("slug-sharp-s", ["Stra\u00dfe"], ["strasse"]),
    p("slug-empty", ["One", "Two", "???"], ["one", "two", "section-3"]),
    p("slug-repeats", ["A", "A", "A 2"], ["a", "a-2", "a-2-2"]),
    p("slug-repeats-taken-first", ["A 2", "A", "A"], ["a-2", "a", "a-3"]),
    p("slug-repeats-around-empty", ["Intro", "???", "Intro"], ["intro", "section-2", "intro-2"]),
    p("slug-invisible", ["Star\ufe0fFall", "Star\ufe0f"], ["star-fall", "star"]),
    p("slug-digits-ends", ["  -- 2. Step (v3) --  "], ["2-step-v3"]),
    p("slug-colon-quotes", ["\u201cQuoted\u201d: 'yes'"], ["quoted-yes"]),
])
def test_slugs(headings, want):
    assert wc_pages.slugs(headings) == tuple(want)


def reference_slugs(headings):
    """The slug rule written plainly, character by character."""
    taken, found = set(), []
    for n, h in enumerate(headings, 1):
        out, dash = [], False
        for c in unicodedata.normalize("NFC", h).casefold():
            keep = unicodedata.category(c)[0] in "LMN" and not wc_pages.INVISIBLE.match(c)
            out.append(c if keep else "" if dash else "-")
            dash = not keep
        base = "".join(out).strip("-") or "section-%d" % n
        slug, i = base, 2
        while slug in taken:
            slug, i = "%s-%d" % (base, i), i + 1
        taken.add(slug)
        found.append(slug)
    return tuple(found)


@pytest.mark.checks("wc-pages/slug-rule-reference")
def test_slug_reference():
    """The rule against the plain reference, over the zoo's headings and the
    table's, together and alone."""
    zoo = [s.heading for s in snap(C1).pages["wiki/topics/heading-zoo.md"].sections]
    for headings in (zoo, zoo[::-1], *([h] for h in zoo)):
        assert wc_pages.slugs(headings) == reference_slugs(headings)


@pytest.mark.checks("wc-pages/invisible-is-the-guards")
def test_invisible_copy():
    from wikiplugin.guard import guard
    assert wc_pages.INVISIBLE.pattern == guard._CF_INVISIBLE.pattern


@pytest.mark.checks("wc-pages/sections-zoo")
def test_sections_zoo():
    zoo = snap(C1).pages["wiki/topics/heading-zoo.md"]
    assert [s.slug for s in zoo.sections] == [
        "heading-zoo", "decisions", "re-offer-v2", "gr\u00f8m-\u00e6vel",
        "\u03b5\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac",
        "\u0939\u093f\u0928\u094d\u0926\u0940-\u0928\u094b\u091f\u094d\u0938",
        "\u0e44\u0e21\u0e49\u0e15\u0e23\u0e35", "caf\u00e9", "caf\u00e9-2", "i\u0307lmo", "strasse",
        "section-12", "a", "a-2", "a-2-2", "a-2-3", "a-3", "a-4", "intro", "section-20", "intro-2",
        "star-fall", "closing"]
    assert "not a heading" not in [s.heading for s in zoo.sections]
    assert zoo.sections[-1].heading == "Closing"
    assert zoo.sections[0].end == len(zoo.lines)
    star = next(s for s in zoo.sections if s.slug == "star-fall")
    assert (star.level, star.end) == (3, star.start)
    assert "strasse" not in [s.slug for s in snap(C2).pages["wiki/topics/heading-zoo.md"].sections]


@pytest.mark.checks("wc-pages/sections-ranges")
def test_section_ranges():
    text = "---\ntitle: T\n---\n# Top\nintro\n## One\na\n### Deep\nb\n## Two ##\nc\n#NotAHeading\n####### seven\n"
    page = wc_pages.parse_page("wiki/a.md", text)
    got = [(s.heading, s.level, s.slug, s.start, s.end) for s in page.sections]
    assert got == [("Top", 1, "top", 4, 14), ("One", 2, "one", 6, 9), ("Deep", 3, "deep", 8, 9),
                   ("Two", 2, "two", 10, 14)]
    assert page.lines[3] == "# Top" and len(page.lines) == 14


@pytest.mark.checks("wc-pages/sections-fences")
def test_section_fences():
    text = ("# A\n~~~~\n# no\n```\n# still no\n~~~~\n## B\n```python\n## no\n``\n~~~\n## no either\n"
            "```` x\n## no, a closing fence holds nothing more\n````\n## C\n```\n## unclosed\n")
    assert [s.heading for s in wc_pages.parse_page("wiki/a.md", text).sections] == ["A", "B", "C"]


@pytest.mark.checks("wc-pages/crlf-bom")
def test_crlf_and_bom():
    crlf = snap().pages["wiki/topics/crlf-page.md"]
    lf = wc_pages.parse_page("wiki/topics/crlf-page.md", PAGES_C2["wiki/topics/crlf-page.md"].replace("\r\n", "\n"))
    assert crlf == lf
    assert not any("\r" in ln for ln in crlf.lines)
    bom = snap().pages["wiki/topics/bom-page.md"]
    assert bom.lines[0] == "---" and bom.props["title"] == "BOM page"
    assert [(s.heading, s.start) for s in bom.sections] == [("BOM page", 5)]


# --- links ----------------------------------------------------------------------------

@pytest.mark.checks("wc-pages/links")
def test_links():
    billing = snap().pages["wiki/components/billing.md"]
    assert [(lk.target, lk.text) for lk in billing.links] == [
        ("use-decimal-money", "use-decimal-money"), ("floats-for-money", "the float idea")]
    assert billing.links[0].line == billing.lines.index("- [[use-decimal-money]]") + 1
    page = wc_pages.parse_page("wiki/a.md", "---\nexplains: [[x]]\n---\n[[a#s|T]] [[ b ]] [[#own]]\n"
                                            "```\n[[fenced]]\n```\n")
    assert page.links == (wc_pages.Link("a", "T", 4), wc_pages.Link("b", "b", 4))


@pytest.mark.parametrize("value,target", [
    p("target-bracketed", "[[billing]]", "billing"),
    p("target-anchor-text", " [[billing#pitfalls|Billing]] ", "billing"),
    p("target-plain", "billing", "billing"),
    p("target-path", "[[wiki/decisions/csv-export-v1]]", "wiki/decisions/csv-export-v1"),
    p("target-empty", "[[#x]]", ""),
])
def test_link_target(value, target):
    assert wc_pages.link_target(value) == target


@pytest.mark.parametrize("target,path", [
    p("resolve-stem", "use-decimal-money", "wiki/decisions/use-decimal-money.md"),
    p("resolve-stem-tie", "billing", "wiki/components/billing.md"),
    p("resolve-casefold", "BILLING-EXPORT", "wiki/components/billing-export.md"),
    p("resolve-title", "use a money TYPE", "wiki/decisions/use-money-type.md"),
    p("resolve-alias", "Invoicing", "wiki/components/billing.md"),
    p("resolve-non-ascii-stem", "FL\u00d8JN-GUIDE", "wiki/topics/fl\u00f8jn-guide.md"),
    p("resolve-ontology", "ontology", "ontology.md"),
    p("resolve-path", "wiki/decisions/csv-export-v1", "wiki/decisions/csv-export-v1.md"),
    p("resolve-path-relative", "../decisions/CSV-export-v1.md", "wiki/decisions/csv-export-v1.md"),
    p("resolve-path-other", "other/billing", "wiki/other/billing.md"),
    p("resolve-path-fallback", "nowhere/use-decimal-money", "wiki/decisions/use-decimal-money.md"),
    p("resolve-path-fallback-title", "x/Billing export.md", "wiki/components/billing-export.md"),
    p("resolve-path-dot-slash", "./wiki/decisions/use-decimal-money.md", "wiki/decisions/use-decimal-money.md"),
    p("resolve-path-inner-dotdot", "decisions/../csv-export-v1", "wiki/decisions/csv-export-v1.md"),
    p("resolve-path-trailing-slash", "decisions/", None),
    p("resolve-none", "nowhere", None),
    p("resolve-empty", "  ", None),
])
def test_resolve_link(target, path):
    assert wc_pages.resolve_link(target, snap()) == path
    assert wc_pages.resolver(snap())(target) == path


ONTOLOGY_PAGE = "---\ntitle: The model\naliases: [schema]\n---\n# Ontology\n"


@pytest.mark.parametrize("target,path", [
    p("resolve-ontology-stem-to-page", "ontology", "wiki/ontology.md"),
    p("resolve-ontology-path-to-page", "wiki/ontology", "wiki/ontology.md"),
    p("resolve-ontology-relative-to-page", "../ontology", "wiki/ontology.md"),
    p("resolve-ontology-title-to-page", "The Model", "wiki/ontology.md"),
    p("resolve-ontology-alias-to-page", "SCHEMA", "wiki/ontology.md"),
    p("resolve-ontology-page-path", "wiki/ontology.md", "wiki/ontology.md"),
    p("resolve-ontology-own-path", "ontology.md", "ontology.md"),
    p("resolve-ontology-own-path-dot-slash", "./Ontology.md", "ontology.md"),
])
def test_resolve_ontology_is_no_page(target, path):
    """ontology.md is the data model, no page: a wiki page wins over it by
    path, stem, title and alias; its own path still names it."""
    commit = wc_pages.Commit(C2, "2026-02-20")
    pages = {p: wc_pages.parse_page(p, ONTOLOGY_PAGE) for p in ("ontology.md", "wiki/ontology.md")}
    assert wc_pages.resolve_link(target, wc_pages.Snapshot(commit, pages)) == path


# --- confinement and the served set ---------------------------------------------------

@pytest.mark.parametrize("arg,want", [
    p("path-plain", "src/billing/invoice.py", "src/billing/invoice.py"),
    p("path-backslashes", "src\\billing\\", "src/billing"),
    p("path-dot-slash", "././wiki/a.md", "wiki/a.md"),
    p("path-dot-backslash", ".\\wiki\\a.md", "wiki/a.md"),
    p("path-empty", "", "empty"),
    p("path-only-dot-slash", "./", "empty"),
    p("path-absolute", "/srv/app/x.py", "absolute"),
    p("path-unc", "\\\\server\\share", "absolute"),
    p("path-drive", "C:/code/app/x.py", "a drive"),
    p("path-drive-backslash", "c:\\code\\app", "a drive"),
    p("path-colon", "wiki/a:b.md", "has ':'"),
    p("path-dotdot", "../etc/passwd", "has a '.' or '..' segment"),
    p("path-inner-dotdot", "wiki/../raw/x.md", "has a '.' or '..' segment"),
    p("path-dot", ".", "has a '.' or '..' segment"),
    p("path-inner-dot", "wiki/./a.md", "has a '.' or '..' segment"),
    p("path-dotfile", ".claude/x.md", ".claude/x.md"),
    p("path-newline", "wiki/a.md\nx", "has a control character"),
    p("path-nul", "wiki/\x00a.md", "has a control character"),
    p("path-tab", "\twiki/a.md", "has a control character"),
])
def test_normal_path(arg, want):
    got = wc_pages.normal_path(arg)
    if isinstance(got, wc_pages.ToolError):
        shown = "".join("\\x%02x" % ord(c) if ord(c) < 32 else c for c in arg)
        assert got.message == f'path "{shown}" refused: {want}'
        assert "\n" not in got.message and "\x00" not in got.message
        assert got.kind == ""
    else:
        assert got == want


@pytest.mark.checks("wc-pages/one-line")
def test_one_line():
    assert wc_pages.one_line("a\nb\rc\td\x00e\x7ff\x85g\x9fh\u2028i\u2029j") == (
        "a\\x0ab\\x0dc\\x09d\\x00e\\x7ff\\x85g\\x9fh\\u2028i\\u2029j")
    kept = "plain \u00e9 \u0939\u093f \u00a0\u200b\u00ad \\x0a | \U0001f600"
    assert wc_pages.one_line(kept) == kept and wc_pages.one_line(wc_pages.one_line("a\nb")) == "a\\x0ab"


@pytest.mark.parametrize("arg,why", [
    p("refusal-none", "wiki\\a.md", ""),
    p("refusal-dot-slash", "./wiki/a.md", ""),
    p("refusal-empty", "./", "empty"),
    p("refusal-absolute", "/a", "absolute"),
    p("refusal-drive", "C:\\a", "a drive"),
    p("refusal-dots", "a/../b", "has a '.' or '..' segment"),
    p("refusal-control", "a\tb", "has a control character"),
])
def test_refusal_reason(arg, why):
    """normal_path's reason, by itself: what check and the roots rule say."""
    assert wc_pages.refusal_reason(arg) == why
    refused = wc_pages.normal_path(arg)
    assert (refused.message == 'path "%s" refused: %s' % (wc_pages.one_line(arg), why)) if why else isinstance(refused, str)


@pytest.mark.parametrize("mode,kind,path,is_served", [
    p("served-regular", "100644", "blob", "wiki/x.md", True),
    p("served-executable", "100755", "blob", "wiki/a/b.md", True),
    p("served-ontology", "100644", "blob", "ontology.md", True),
    p("served-symlink", "120000", "blob", "wiki/link.md", False),
    p("served-submodule", "160000", "commit", "wiki/sub.md", False),
    p("served-tree", "040000", "tree", "wiki/d.md", False),
    p("served-wiki-md", "100644", "blob", "wiki.md", False),
    p("served-wikix", "100644", "blob", "wikix/a.md", False),
    p("served-nested-ontology", "100644", "blob", "wiki/ontology.txt", False),
    p("served-raw", "100644", "blob", "raw/x.md", False),
    p("served-claude", "100644", "blob", ".claude/x.md", False),
    p("served-open-questions", "100644", "blob", "open-questions.md", False),
    p("served-txt", "100644", "blob", "wiki/notes.txt", False),
    p("served-bare-md", "100644", "blob", "wiki/.md", False),
    p("served-newline", "100644", "blob", "wiki/new\nline.md", False),
    p("served-tab", "100644", "blob", "wiki/a\tb.md", False),
    p("served-escape", "100644", "blob", "wiki/a\x1b.md", False),
    p("served-del", "100644", "blob", "wiki/a\x7f.md", False),
    p("served-c1-control", "100644", "blob", "wiki/a\x85.md", False),
])
def test_served(mode, kind, path, is_served):
    assert wc_pages.served([(mode, kind, path)]) == ((path,) if is_served else ())


@pytest.mark.checks("wc-pages/served-order")
def test_served_order():
    entries = [("100644", "blob", p) for p in ("wiki/\u00e9.md", "wiki/z.md", "ontology.md", "wiki/Z.md", "wiki/z.md")]
    assert wc_pages.served(entries) == ("ontology.md", "wiki/Z.md", "wiki/z.md", "wiki/\u00e9.md")


@pytest.mark.checks("wc-pages/config-name")
def test_config():
    assert wc_pages.Config(folder="/srv/wikis/team-wiki/").name == "team-wiki"
    assert wc_pages.Config(folder="C:/code/wiki").name == "wiki"
    assert wc_pages.Config(folder="/srv/a\\b").name == "a\\b"
    assert (wc_pages.Config(folder="/srv/w").ref, wc_pages.Config(folder="/srv/w").cite_key) == ("HEAD", "team")


@pytest.mark.checks("wc-pages/with-slashes")
def test_with_slashes():
    """Elsewhere a backslash is part of a folder's name."""
    assert wc_pages.with_slashes("C:\\wikis\\team", windows=True) == "C:/wikis/team"
    assert wc_pages.with_slashes("/srv/a\\b", windows=False) == "/srv/a\\b"


# --- FakeSource ---------------------------------------------------------------------

@pytest.mark.parametrize("rev,want", [
    p("fake-resolve-head", "HEAD", C2),
    p("fake-resolve-branch", "side", SIDE),
    p("fake-resolve-remote", "origin/main", C1),
    p("fake-resolve-full-ref", "refs/heads/main", C2),
    p("fake-resolve-parent", "main~1", C1),
    p("fake-resolve-full-sha", C1, C1),
    p("fake-resolve-short-sha", SIDE[:7], SIDE),
    p("fake-resolve-upper-sha", C2[:8].upper(), C2),
    p("fake-resolve-unknown-hex", "1234567", wc_pages.ToolError("commit 1234567 not in this clone", wc_pages.NOT_IN_CLONE)),
    p("fake-resolve-bad-ref", "nope", wc_pages.ToolError("ref nope is not a commit in this clone")),
    p("fake-resolve-short-hex-bad-ref", "abc", wc_pages.ToolError("ref abc is not a commit in this clone")),
    p("fake-resolve-option", "-x", wc_pages.ToolError("ref -x is not a commit in this clone")),
    p("fake-resolve-odd-chars", "a b", wc_pages.ToolError("ref a b is not a commit in this clone")),
    p("fake-resolve-root-parent", "no-wiki^", wc_pages.ToolError("ref no-wiki^ is not a commit in this clone")),
])
def test_fake_resolve(rev, want):
    got = fake_wiki().resolve(rev)
    assert got == (wc_pages.Commit(want, fake_wiki().commits[want].date) if isinstance(want, str) else want)


@pytest.mark.checks("wc-pages/fake-snapshot")
def test_fake_snapshot():
    f = fake_wiki()
    c1, c2 = f.snapshot(f.resolve("main~1")), f.snapshot(f.resolve("HEAD"))
    assert list(c1.pages) == sorted(PAGES_C1, key=str.encode)
    assert list(c2.pages) == sorted(PAGES_C2, key=str.encode)
    assert not set(NOT_SERVED) & set(c2.pages)
    assert (c2.commit.sha, c2.commit.date) == (C2, "2026-02-20")
    assert f.snapshot(f.resolve("no-wiki")) == wc_pages.ToolError("no wiki/ folder at d4d4d4d4d4d4 in team-wiki")
    assert f.snapshot(wc_pages.Commit("e5" * 20, "2026-01-01")).kind == wc_pages.NOT_IN_CLONE
    assert FOLDER not in f.snapshot(f.resolve("no-wiki")).message


@pytest.mark.parametrize("sha,path,want", [
    p("fake-changed-here", C2, "wiki/components/billing.md", C2),
    p("fake-changed-before", C2, "wiki/components/api-docs.md", C1),
    p("fake-changed-deleted", C2, "wiki/topics/release-notes.md", C2),
    p("fake-changed-side", SIDE, "wiki/components/bill.md", SIDE),
    p("fake-changed-not-on-side", SIDE, "wiki/components/billing.md", C1),
    p("fake-changed-never", C2, "wiki/nowhere.md", None),
    p("fake-changed-unknown-sha", "e5" * 20, "wiki/components/billing.md", None),
])
def test_fake_last_changed(sha, path, want):
    f = fake_wiki()
    assert f.last_changed(sha, path) == (wc_pages.Change(want, f.commits[want].date) if want else None)


@pytest.mark.checks("wc-pages/fake-ancestry")
def test_fake_ancestry():
    f = fake_wiki()
    assert f.is_ancestor(C1, C2) and f.is_ancestor(C1, SIDE)
    assert not f.is_ancestor(SIDE, C2) and not f.is_ancestor(C2, C1) and not f.is_ancestor(NO_WIKI, C2)
    assert f.is_ancestor(C2, C2) and f.is_ancestor("e5" * 20, "e5" * 20)
    assert not f.is_ancestor("e5" * 20, C2)
    assert f.pushed(C1) and not f.pushed(C2) and not f.pushed(SIDE) and not f.pushed("e5" * 20)


# --- the real repository --------------------------------------------------------------

@pytest.mark.checks("wc-pages/story-repository")
def test_built_wiki(built_wiki):  # noqa: F811  (the fixture)
    """For C1, side and C2: the raw tree holds the symlink entry and every
    NOT_SERVED path, and the served set is the FakeSource's."""
    f = fake_wiki()
    for name in ("C1", "side", "C2"):
        raw = subprocess.run(["git", "-C", str(built_wiki.path), "-c", "core.quotepath=off", "ls-tree", "-r", "-z",
                              "--full-tree", built_wiki.shas[name]], stdout=subprocess.PIPE, check=True).stdout
        entries = [(meta.split(" ")[0], meta.split(" ")[1], path)
                   for meta, _, path in (e.decode().partition("\t") for e in raw.split(b"\0") if e)]
        modes = {path: mode for mode, _, path in entries}
        assert modes["wiki/link.md"] == SYMLINK
        assert set(NOT_SERVED) <= set(modes)
        assert modes["wiki/topics/unresolved.md"] == "100755"
        assert wc_pages.served(entries) == tuple(f.snapshot(f.resolve(FAKE_SHAS[name])).pages)
    assert len(set(built_wiki.shas.values())) == 4
    assert built_wiki.real(C1) == built_wiki.shas["C1"]
