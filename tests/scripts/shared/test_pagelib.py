"""pagelib.py: the frontmatter reader (props, raw_props) as a table. The page
list and slugs are lint's, tested through its report (test_lint)."""

import pytest
from wikiplugin.lint import lint
from wikiplugin.lint import model as lint_model
from wikiplugin.shared import pagelib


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
    # The list below an unreadable key is not the key before it's.
    ("key-unreadable-list", ["about:", "  - a", "due date:", "  - b"], {"about": ["a"]}),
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


UNREAD = [
    ("space", ["due date: 1", "title: a"], ("due date",)),
    ("non-ascii", ["prisgrundlag_pr_m\u00e5ned: 2", "\u00e9:"], ("prisgrundlag_pr_m\u00e5ned", "\u00e9")),
    ("quoted", ['"due date": 1'], ('"due date"',)),
    ("space-before-colon", ["due : 1", "owner.name:\tx # c"], ("due", "owner.name")),
    ("repeated", ["due date: 1", "due date: 2"], ("due date",)),
    ("readable", ["due-date: 1", "Meeting_Note2:x", "title:"], ()),
    ("not-a-key", [" due date: 1", "- a b: 1", "# a b: 1", "see https://example.com", "a b:c", "plain words", ""], ()),
]


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="pagelib/unread-" + n) for n, ls, w in UNREAD])
def test_unread_keys(lines, want):
    assert pagelib.unread_keys(page(*lines)) == want


@pytest.mark.checks("pagelib/raw-props")
def test_raw_props():
    """As written, so a caller can tell a block list of quoted links from
    any other spelling."""
    raw = pagelib.raw_props(page("about:", '  - "[[a]]"', "  - [[b]]", 'by: ["[[c]]"]', "role: 'x'", "to:", "  a: b"))
    assert raw == {"about": ("", ('"[[a]]"', "[[b]]"), False), "by": ('["[[c]]"]', (), False), "role": ("'x'", (), False),
                   "to": ("", (), True)}


KEY_LINES = [
    ("scalar", "role:  'x y'  # c", "'x y'", "x y", ("'x y'",)),
    ("no-space", "role:x", "x", "x", ("x",)),
    ("empty", "role:   ", "", "", ()),
    ("comment-only", "role: # c", "", "", ()),
    ("inline-list", 'about: ["[[a]]", "", [[b, c]]]\t# c', '["[[a]]", "", [[b, c]]]', ["[[a]]", "[[b, c]]"],
     ('"[[a]]"', "[[b, c]]")),
    ("bare-link", "about: [[a]]", "[[a]]", "[[a]]", ("[[a]]",)),
]


@pytest.mark.parametrize("line,written,value,items", [pytest.param(*c, id="pagelib/key-lines-" + n)
                                                      for n, *c in KEY_LINES])
def test_key_lines(line, written, value, items):
    """The span holds the value as written, also behind a byte order mark
    and with a CR, both left outside it."""
    text = "\ufeff" + page("title: a", line).replace("\n", "\r\n")
    found = pagelib.key_lines(text)[1]
    at = text.split("\n")[found.line]
    assert at == line + "\r" and at[found.start:found.end] == written
    assert (found.key, found.value, found.items) == (line.split(":")[0], value, items)


@pytest.mark.checks("pagelib/key-lines-each")
def test_key_lines_each():
    """A repeated key's lines too; the items below a key are its value."""
    lines = pagelib.key_lines(page("role: a", "about:", "  - b", "due date: 1", "role: c"))
    assert [(k.line, k.key, k.value, k.items) for k in lines] == [
        (1, "role", "a", ("a",)), (2, "about", ["b"], ()), (5, "role", "c", ("c",))]


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="pagelib/key-lines-places-" + n) for n, ls, w in (
    ("block", ["about:  # c", "  - 'b, c'  # d", "", "    more", '  - ""', "  -", "    - deeper", "  - e\t"],
     [("'b, c'", "b, c"), ('""', ""), ("", ""), ("e", "e")]),
    ("block-no-indent", ["about:", "- b", "-   c"], [("b", "b"), ("c", "c")]),
    ("inline", ['about: [ b , "", "c, d" ,[[e, f]]]  # g'],
     [("b", "b"), ('""', ""), ('"c, d"', "c, d"), ("[[e, f]]", "[[e, f]]")]),
    ("none", ["about: b"], []), ("bare-link", ["about: [[b]]"], []))])
def test_key_lines_places(lines, want):
    """Each item's span holds it as written, also with a CR; its own text for
    an empty one."""
    text = page("title: a", *lines, "role: [x]").replace("\n", "\r\n")
    key = pagelib.key_lines(text)[1]
    at = text.split("\n")
    found = [(at[i.line][i.start:i.end], i.value) for i in key.places]
    assert [f for f in found if f != ("", "")] == [w for w in want if w != ("", "")]
    assert [i.value for i in key.places if i.value] == (key.value if isinstance(key.value, list) else [])


@pytest.mark.checks("pagelib/lint-shares-the-helpers")
def test_lint_shares():
    assert (lint.pages_of, lint.slug_of) == (pagelib.pages_of, pagelib.slug_of)
    names = ["b", "B", "Æ", "\ue000", "\udcff", "a/b", "a b"]  # \udcff: a byte that isn't UTF-8, after \ue000
    assert sorted(names, key=lint_model.byte_order) == sorted(names, key=pagelib._key) != sorted(names)


@pytest.mark.checks("pagelib/page-names")
def test_page_names():
    assert pagelib.page_names("ada", ["Ada Byron"], ["A. Byron", "Ada"]) == ("ada", "Ada Byron", "A. Byron", "Ada")
    assert pagelib.page_names("ada", [], []) == ("ada",)
