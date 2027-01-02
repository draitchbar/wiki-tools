"""frontmatter.py: the reader of a page's frontmatter as a table."""

import pytest
from wikiplugin.shared import frontmatter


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


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="frontmatter/" + n) for n, ls, w in PROPS])
def test_props(lines, want):
    assert frontmatter.props(page(*lines)) == want


@pytest.mark.parametrize("text,want", [
    pytest.param("---\r\ntitle: A\r\nabout:\r\n  - b\r\n---\r\n", {"title": "A", "about": ["b"]}, id="frontmatter/crlf"),
    pytest.param("---\ntitle: A\r\r\n---\n", {"title": "A"}, id="frontmatter/cr-kept-is-space"),
    pytest.param("\ufeff---\ntitle: A\n---\n", {"title": "A"}, id="frontmatter/bom"),
    pytest.param("--- \ntitle: A\n---\t\n", {"title": "A"}, id="frontmatter/fence-spaces"),
    pytest.param("---\ntitle: A\n---", {"title": "A"}, id="frontmatter/no-final-newline"),
    pytest.param("", {}, id="frontmatter/empty"),
    pytest.param("---", {}, id="frontmatter/fence-only"),
    pytest.param("title: A\n", {}, id="frontmatter/no-frontmatter"),
    pytest.param("\n---\ntitle: A\n---\n", {}, id="frontmatter/fence-not-first"),
    pytest.param("---\ntitle: A\n\nNote: text\n", {}, id="frontmatter/not-closed"),
])
def test_page(text, want):
    assert frontmatter.props(text) == want


UNREAD = [
    ("space", ["due date: 1", "title: a"], ("due date",)),
    ("non-ascii", ["prisgrundlag_pr_m\u00e5ned: 2", "\u00e9:"], ("prisgrundlag_pr_m\u00e5ned", "\u00e9")),
    ("quoted", ['"due date": 1'], ('"due date"',)),
    ("space-before-colon", ["due : 1", "owner.name:\tx # c"], ("due", "owner.name")),
    ("repeated", ["due date: 1", "due date: 2"], ("due date",)),
    ("readable", ["due-date: 1", "Meeting_Note2:x", "title:"], ()),
    ("not-a-key", [" due date: 1", "- a b: 1", "# a b: 1", "see https://example.com", "a b:c", "plain words", ""], ()),
]


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="frontmatter/unread-" + n) for n, ls, w in UNREAD])
def test_unread_keys(lines, want):
    assert frontmatter.unread_keys(page(*lines)) == want


@pytest.mark.checks("frontmatter/raw-props")
def test_raw_props():
    """As written, so a caller can tell a block list of quoted links from
    any other spelling."""
    raw = frontmatter.raw_props(page("about:", '  - "[[a]]"', "  - [[b]]", 'by: ["[[c]]"]', "role: 'x'", "to:", "  a: b"))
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


@pytest.mark.parametrize("line,written,value,items", [pytest.param(*c, id="frontmatter/key-lines-" + n)
                                                      for n, *c in KEY_LINES])
def test_key_lines(line, written, value, items):
    """The span holds the value as written, also behind a byte order mark
    and with a CR, both left outside it."""
    text = "\ufeff" + page("title: a", line).replace("\n", "\r\n")
    found = frontmatter.key_lines(text)[1]
    at = text.split("\n")[found.line]
    assert at == line + "\r" and at[found.start:found.end] == written
    assert (found.key, found.value, found.items) == (line.split(":")[0], value, items)


@pytest.mark.checks("frontmatter/key-lines-each")
def test_key_lines_each():
    """A repeated key's lines too; the items below a key are its value."""
    lines = frontmatter.key_lines(page("role: a", "about:", "  - b", "due date: 1", "role: c"))
    assert [(k.line, k.key, k.value, k.items) for k in lines] == [
        (1, "role", "a", ("a",)), (2, "about", ["b"], ()), (5, "role", "c", ("c",))]


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="frontmatter/key-lines-places-" + n) for n, ls, w in (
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
    key = frontmatter.key_lines(text)[1]
    at = text.split("\n")
    found = [(at[i.line][i.start:i.end], i.value) for i in key.places]
    assert [f for f in found if f != ("", "")] == [w for w in want if w != ("", "")]
    assert [i.value for i in key.places if i.value] == (key.value if isinstance(key.value, list) else [])


@pytest.mark.parametrize("text,lines,fault", [
    pytest.param("---\na: b\r\n---\nc: d\n", ["a: b"], "", id="frontmatter/fences"),
    pytest.param("---\n---\n", [], "", id="frontmatter/fences-empty"),
    pytest.param("\ufeff--- \na: b\n---\t", ["a: b"], "", id="frontmatter/fences-bom-spaces"),
    pytest.param("---\na: b\n", [], "unclosed", id="frontmatter/fences-unclosed"),
    pytest.param("----\na: b\n---\n", [], "missing", id="frontmatter/fences-four-dashes"),
    pytest.param("", [], "missing", id="frontmatter/fences-no-text"),
])
def test_fences(text, lines, fault):
    assert (frontmatter.lines_of(text), frontmatter.fault_of(text)) == (lines, fault)


@pytest.mark.parametrize("lines,want", [pytest.param(ls, w, id="frontmatter/scalar-" + n) for n, ls, w in (
    ("quoted", ["a: 'b'  # c"], "b"), ("inline-list", ['a: [b, "c"]'], '[b, "c"]'), ("inline-map", ["a: {b: c}"], "{b: c}"),
    ("block-list", ["a:", "  - b"], ""), ("nested-map", ["a:", "  b: c"], ""))])
def test_scalar(lines, want):
    assert frontmatter.scalar(frontmatter.raw_props(page(*lines))["a"]) == want


def test_scalars():
    assert frontmatter.scalars(frontmatter.raw_props(page("a: 'b'  # c", "d:", "  - e"))) == {"a": "b", "d": ""}
