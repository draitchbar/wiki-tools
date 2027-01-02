"""ontology/migrate_lines.py: a list's replaced items, through the plan of
ontology/migrate_model.py, on texts alone."""

import pytest
from wikiplugin.ontology import migrate_model as model_
from wikiplugin.ontology import migrate_view as ontology_migrate_view
from wikiplugin.ontology.ontology import validate
from wikiplugin.shared import frontmatter

TYPES = {"plant": {"def": "d", "folder": "plants", "required": [], "optional": ["season"]}}
MODEL = validate({
    "format": 2, "version": 1, "types": TYPES, "cqs": [],
    "relations": {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"}},
    "fields": {"music": {"kind": "enum", "values": ["rock 'n roll"], "replaced_values": {"rock": "rock 'n roll"}},
               "season": {"kind": "list", "values": ["spring", "autumn", "mild, wet", "it's", "a: b"],
                          "replaced_values": {"fall": "autumn", "harvest": "autumn", "rainy": "mild, wet",
                                              "its": "it's", "ab": "a: b"}}},
    "deprecated": {"when": {"kind": "field", "replaced_by": "season", "since": 1, "reason": "r"}}})
PATH = "wiki/plants/x.md"


def plan(text, read=frontmatter.key_lines):
    page = model_.Page(PATH, text, frontmatter.key_lines(text))
    git = model_.Git(frozenset([PATH]), frozenset(), frozenset())
    return model_.plan(model_.Facts(MODEL, None, (page,), (), {}, git, read))


def text_of(lines):
    """A page with a byte order mark and CRLF."""
    return "\ufeff" + "\r\n".join(["---", "type: plant", *lines.split("\n"), "role: x  # fall", "---", "- fall", ""])


@pytest.mark.parametrize("before,after,value", [pytest.param(*c, id="ontology-migrate/items-" + n) for n, *c in (
    ("inline", "season: [spring, fall]  # fall", "season: [spring, autumn]  # fall", ["spring", "autumn"]),
    ("inline-quotes", "season: [ 'fall' , \"spring\" ]", "season: [ 'autumn' , \"spring\" ]", ["autumn", "spring"]),
    ("inline-comma", "season: [rainy, spring]", 'season: ["mild, wet", spring]', ["mild, wet", "spring"]),
    ("inline-single-quote", "season: ['its', its]", "season: ['it''s']", ["it's"]),
    ("inline-there-before", "season: [autumn, spring, fall]", "season: [autumn, spring]", ["autumn", "spring"]),
    ("inline-there-after", "season: [fall, spring , autumn]", "season: [autumn, spring]", ["autumn", "spring"]),
    ("inline-two-become-one", "season: [fall, harvest, spring]", "season: [autumn, spring]", ["autumn", "spring"]),
    ("inline-unknown-and-empty", 'season: ["", odd, fall]', 'season: ["", odd, autumn]', ["odd", "autumn"]),
    ("inline-old-key", "when: [fall]", "season: [autumn]", ["autumn"]),
    ("block", "season:  # c\n  - \"fall\"  # d\n\n  # e\n  -   spring", "season:  # c\n  - \"autumn\"  # d\n\n  # e\n  -   spring",
     ["autumn", "spring"]),
    ("block-no-indent", "season:\n- fall\n- spring", "season:\n- autumn\n- spring", ["autumn", "spring"]),
    ("block-comma", "season:\n  - rainy", "season:\n  - mild, wet", ["mild, wet"]),
    ("block-needs-quotes", "season:\n  - ab", 'season:\n  - "a: b"', ["a: b"]),
    ("block-there-before", "season:\n  - autumn # c\n  - fall\n  - spring", "season:\n  - autumn # c\n  - spring",
     ["autumn", "spring"]),
    ("block-two-become-one", "season:\n  - fall\n  - harvest", "season:\n  - autumn", ["autumn"]),
    ("block-each-value-once", "season:\n  - spring\n  - fall\n  - spring", "season:\n  - spring\n  - autumn",
     ["spring", "autumn"]),
    ("block-old-key", "when:\n  - spring\n  - fall", "season:\n  - spring\n  - autumn", ["spring", "autumn"]))])
def test_items(before, after, value):
    """Every other byte is kept, and planning the result finds nothing."""
    found = plan(text_of(before))
    assert not found.refused and not found.by_hand
    (change,) = found.pages
    assert change.after == text_of(after) and frontmatter.props(change.after)["season"] == value
    again = plan(change.after)
    assert not again.pages and not again.refused and not again.by_hand


COMMENT = "removing a second `autumn` would take a comment with it"
GOES_ON = "an item goes on below its line"


@pytest.mark.parametrize("lines,after,want", [pytest.param(*c, id="ontology-migrate/items-by-hand-" + n) for n, *c in (
    ("comment", "season:\n  - fall\n  - autumn  # c", None, [("fall", COMMENT)]),
    ("comment-above", "season:\n  - autumn\n  # c\n  - fall", None, [("fall", COMMENT)]),
    ("comment-above-blank", "season:\n  - autumn\n  # c\n\n  - fall\n  - spring", None, [("fall", COMMENT)]),
    ("comment-below-blank", "season:\n  - autumn\n  - fall\n\n    # c\n  - spring", None, [("fall", COMMENT)]),
    ("said-once", "season:\n  - fall # c\n  - fall # d", None, [("fall", COMMENT)]),
    ("comment-below", "season:\n  - autumn\n  - fall\n    # c", None, [("fall", COMMENT)]),
    ("two-old", "season:\n  - harvest\n  - fall # c", None, [("harvest", COMMENT), ("fall", COMMENT)]),
    ("goes-on", "season:\n  - fall\n    or so", None, [("fall", GOES_ON)]),
    ("goes-on-after-blank", "season:\n- fall\n\n  # c\n  or so", None, [("fall", GOES_ON)]),
    ("goes-on-in-the-other", "season:\n  - fall\n  - autumn\n    or so", None, [("fall", GOES_ON)]),
    ("inline-goes-on", "season: [fall]\n  - spring", None, [("fall", GOES_ON)]),
    ("inline-nested", "season: [spring, [odd, fall, odd]]", None, [("fall", "the list isn't a plain one")]),
    ("inline-map", "season: [{a: odd, fall, b: odd}]", None, [("fall", "the list isn't a plain one")]),
    ("the-rest-goes-on", "season:\n  - fall\n  - autumn # c\n  - its", "season:\n  - fall\n  - autumn # c\n  - it's",
     [("fall", COMMENT)]),
    ("old-key", "when:\n  - fall\n  - autumn # c", "season:\n  - fall\n  - autumn # c", [("fall", COMMENT)]))])
def test_items_by_hand(lines, after, want):
    """Said again by the next run, for as long as it holds."""
    found = plan(text_of(lines))
    assert not found.refused and [c.after for c in found.pages] == ([text_of(after)] if after else [])
    notes = tuple(f"`{PATH}`: holds `{old}` in `season`, now `autumn`: change it by hand, since {why}" for old, why in want)
    assert found.by_hand == notes == plan(text_of(after or lines)).by_hand


@pytest.mark.checks("ontology-migrate/items-live-twice-by-hand", "ontology-migrate/items-live-goes-on")
def test_items_live_twice():
    """A live value that can't be made one is said too, one that stands once isn't."""
    found = plan(text_of("season:\n  - spring\n  - spring # c\n  - fall\n  - odd\n    more"))
    assert found.pages[0].after == text_of("season:\n  - spring\n  - spring # c\n  - autumn\n  - odd\n    more")
    (note,) = found.by_hand
    assert note == (f"`{PATH}`: holds `spring` more than once in `season`: settle it by hand, since removing a second "
                    "`spring` would take a comment with it")


@pytest.mark.parametrize("lines", [pytest.param(ls, id="ontology-migrate/items-kept-" + n) for n, ls in (
    ("live-twice", "season: [spring, spring]"), ("unknown", "season:\n  - odd"), ("empty", "season: []"),
    ("one-value", "season: fall"), ("other-key", "related: [fall]"))])
def test_items_kept(lines):
    found = plan(text_of(lines))
    assert not found.pages and not found.refused and not found.by_hand


@pytest.mark.checks("ontology-migrate/items-read-back", "ontology-migrate/items-read-back-other-key",
                    "ontology-migrate/items-twice-the-key")
def test_items_refused():
    """A page whose list a reader would take for another one stays whole."""
    found = plan(text_of("season: [fall, spring]"), read=lambda text: frontmatter.key_lines(text.replace("spring", "odd")))
    assert not found.pages
    assert [r.reason for r in found.refused] == ["`season` would not be read back as meant: change this by hand"]
    other = plan(text_of("music: rock # it's\nseason: [fall]"))
    assert not other.pages
    assert [r.reason for r in other.refused] == ["`music` would not be read back as meant: change this by hand"]
    twice = plan(text_of("season: [fall]\nseason: [spring]"))
    assert not twice.pages and [r.reason for r in twice.refused] == ["holds `season` twice: keep one, by hand"]


@pytest.mark.checks("ontology-migrate/items-report")
def test_items_report():
    found = plan(text_of("when: [spring, fall, harvest]"))
    assert (f"- `{PATH}`: `when` -> `season`; `season`: `fall` -> `autumn`; `season`: `harvest` -> `autumn`; "
            "`season`: a second `autumn` removed") in ontology_migrate_view.report(found).split("\n")
