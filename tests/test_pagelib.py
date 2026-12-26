"""pagelib.py: the frontmatter reader (props, raw_props) as a table. The page
list and slugs are lint's, tested through its report (test_lint)."""

import lint
import lint_model
import pagelib
import pytest


def page(*lines):
    return "\n".join(["---", *lines, "---", "", "body: not a key", ""])


PROPS = [
    ("scalar", ["title: Heat pump offer"], {"title": "Heat pump offer"}),
    ("scalar-colon", ["title: Offer: v2#3"], {"title": "Offer: v2#3"}),
    ("scalar-no-space", ["type:offer"], {"type": "offer"}),
    ("scalar-spaces", ["title:   Offer  \t"], {"title": "Offer"}),
    ("scalar-empty", ["title:", "type: "], {"title": "", "type": ""}),
    ("scalar-non-ascii", ["title: Søren Example"], {"title": "Søren Example"}),
    ("double-quoted", ['title: "Offer: v2"'], {"title": "Offer: v2"}),
    ("double-quoted-escapes", ['title: "\\"Re: offer\\" C:\\\\x"'], {"title": '"Re: offer" C:\\x'}),
    ("single-quoted", ["title: 'It''s \\\" here'"], {"title": "It's \\\" here"}),
    ("one-pair-only", ["title: \"'Offer'\""], {"title": "'Offer'"}),
    ("quote-unpaired", ["title: \"Offer", "role: \""], {"title": '"Offer', "role": '"'}),
    ("inline-list", ['aliases: [a, "b, c", \'d\']'], {"aliases": ["a", "b, c", "d"]}),
    ("inline-list-empty", ["related: []", "sources: [ ]"], {"related": [], "sources": []}),
    ("inline-list-inner-quotes", ['aliases: [it\'s, "a\\"b", 5" pipe]'], {"aliases": ["it's", 'a"b', '5" pipe']}),
    ("inline-list-links", ['about: ["[[a]]", [[b, c]]]'], {"about": ["[[a]]", "[[b, c]]"]}),
    ("bare-link", ["about: [[a]]"], {"about": "[[a]]"}),
    ("quoted-link", ['about: "[[a|A]]"'], {"about": "[[a|A]]"}),
    ("inline-list-unclosed", ["aliases: [a, b"], {"aliases": "[a, b"}),
    ("block-list", ["about:", '  - "[[a]]"', "  - b c", "type: x"], {"about": ["[[a]]", "b c"], "type": "x"}),
    ("block-list-no-indent", ["about:", "- a", "- b"], {"about": ["a", "b"]}),
    ("block-list-gaps", ["about:", "", "  # note", "  - a", "", "  - b"], {"about": ["a", "b"]}),
    ("block-list-empty-items", ["about:", "  -", '  - ""', "  - a"], {"about": ["a"]}),
    ("block-list-item-colon", ["sources:", "  - web: example.com"], {"sources": ["web: example.com"]}),
    ("block-list-deeper-items", ["about:", "  - a:", "    - x", "  - b"], {"about": ["a:", "b"]}),
    ("block-list-after-value", ["about: a", "  - b"], {"about": "a"}),
    ("dash-without-space", ["about:", "  -a"], {"about": ""}),
    ("nested-map", ["x:", "  y: 1", "  z:", "    - a", "type: offer"], {"x": "", "type": "offer"}),
    ("inline-map", ["x: {y: 1}"], {"x": ""}),
    ("comment-scalar", ["status: open # c", "role: a#b", "title:\t# c"], {"status": "open", "role": "a#b", "title": ""}),
    ("comment-after-quotes", ['title: "a # b" # c', "role: 'a # b'\t# c"], {"title": "a # b", "role": "a # b"}),
    ("comment-unpaired-quote", ["title: it's a \"draft # c"], {"title": 'it\'s a "draft'}),
    ("comment-inline-list", ['aliases: [a, "b # x", c#d] # c'], {"aliases": ["a", "b # x", "c#d"]}),
    ("comment-block-list", ["aliases: # c", '  - "b" # d', "  - # e", '  - "[[x#y]]"'], {"aliases": ["b", "[[x#y]]"]}),
    ("key-characters", ["due-date: 1", "Meeting_Note2: 2"], {"due-date": "1", "Meeting_Note2": "2"}),
    ("key-unreadable", ["due date: 1", "é: 2", " x: 3"], {}),
    ("key-repeated", ["title: a", "title: b"], {"title": "b"}),
    ("item-without-key", ["  - a", "title: b"], {"title": "b"}),
]


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="pagelib/" + n) for n, ls, w in PROPS])
def test_props(lines, want):
    assert pagelib.props(page(*lines)) == want


@pytest.mark.parametrize("text,want", [
    pytest.param("---\r\ntitle: A\r\nabout:\r\n  - b\r\n---\r\n", {"title": "A", "about": ["b"]}, id="pagelib/crlf"),
    pytest.param("---\ntitle: A\r\r\n---\n", {"title": "A"}, id="pagelib/cr-kept-is-space"),
    pytest.param("\ufeff---\ntitle: A\n---\n", {"title": "A"}, id="pagelib/bom"),
    pytest.param("--- \ntitle: A\n---\t\n", {"title": "A"}, id="pagelib/fence-spaces"),
    pytest.param("---\ntitle: A\n---", {"title": "A"}, id="pagelib/no-final-newline"),
    pytest.param("", {}, id="pagelib/empty"),
    pytest.param("---", {}, id="pagelib/fence-only"),
    pytest.param("title: A\n", {}, id="pagelib/no-frontmatter"),
    pytest.param("\n---\ntitle: A\n---\n", {}, id="pagelib/fence-not-first"),
    pytest.param("---\ntitle: A\n\nNote: text\n", {}, id="pagelib/not-closed"),
])
def test_page(text, want):
    assert pagelib.props(text) == want


@pytest.mark.checks("pagelib/raw-props")
def test_raw_props():
    """As written, so a caller can tell a block list of quoted links from
    any other spelling."""
    raw = pagelib.raw_props(page("about:", '  - "[[a]]"', "  - [[b]]", 'by: ["[[c]]"]', "role: 'x'", "to:", "  a: b"))
    assert raw == {"about": ("", ('"[[a]]"', "[[b]]"), False), "by": ('["[[c]]"]', (), False), "role": ("'x'", (), False),
                   "to": ("", (), True)}


@pytest.mark.checks("pagelib/lint-shares-the-helpers")
def test_lint_shares():
    assert (lint.pages_of, lint.slug_of) == (pagelib.pages_of, pagelib.slug_of)
    names = ["b", "B", "Æ", "\ue000", "\udcff", "a/b", "a b"]  # \udcff: a byte that isn't UTF-8, after \ue000
    assert sorted(names, key=lint_model.byte_order) == sorted(names, key=pagelib._key) != sorted(names)
