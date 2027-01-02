"""ontology/migrate_model.py and its view: the arguments, git's output, each
rewrite, move, refusal and note, on texts alone. Files, git and interrupted
runs: test_ontology_migrate.py."""

import pytest
from wikiplugin.ontology import migrate_model as model_
from wikiplugin.ontology import migrate_view as ontology_migrate_view
from wikiplugin.ontology.ontology import validate
from wikiplugin.shared import frontmatter

FIELDS = {"role": {"kind": "text"}, "held_on": {"kind": "date"}, "due_date": {"kind": "date"},
          "status": {"kind": "enum", "values": ["open", "on hold: x", "yes"],
                     "replaced_values": {"pending": "open", "waiting": "on hold: x", "ok": "yes"}}}
RELATIONS = {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"},
             "about": {"def": "d", "to": ["person"], "inverse": "discussed_in"}}
TYPES = {"person": {"def": "d", "folder": "people", "required": [], "optional": ["role"]},
         "meeting": {"def": "d", "folder": "meetings", "required": ["held_on"],
                     "optional": ["about", "status", "due_date"]}}


def old(kind, new):
    return {"kind": kind, "replaced_by": new, "since": 1, "reason": "r"}


DEPRECATED = {"call": old("type", "meeting_note"), "meeting_note": old("type", "meeting"), "memo": old("type", None),
              "date": old("field", "held_on"), "state": old("field", "status"), "due-date": old("field", "due_date"),
              "gone": old("field", None), "regards": old("relation", "about")}


def ontology(types=None, deprecated=None):
    return validate({"format": 1, "version": 1, "fields": FIELDS, "relations": RELATIONS, "types": types or TYPES,
                     "deprecated": DEPRECATED if deprecated is None else deprecated, "cqs": []})


MODEL = ontology()


def folders(**changed):
    return ontology({n: {**t, "folder": changed.get(n, t["folder"])} for n, t in TYPES.items()})


def page(*lines, body="Text.\n"):
    return "\n".join(["---", *lines, "---", body])


def git(*tracked, changed=(), gone=(), unwatched=()):
    return model_.Git(frozenset(tracked), frozenset(changed), frozenset(gone), frozenset(unwatched))


def plan(pages, state=None, model=MODEL, committed=None, templates=(), links=None, moves=()):
    """The plan for {path: text}, every page committed unless state says else."""
    return model_.plan(model_.Facts(
        model, committed, tuple(model_.Page(p, t, frontmatter.key_lines(t)) for p, t in pages.items()), tuple(templates),
        links or {}, state or git(*pages, *("templates/" + t for t in templates)), frontmatter.key_lines,
        moves if moves is None else frozenset(moves)))


def migrated(text, path="wiki/meetings/x.md"):
    """The page's text afterwards; planning that again finds nothing."""
    found = plan({path: text})
    assert not found.refused
    if not found.pages:
        return text
    (change,) = found.pages
    again = plan({change.target: change.after})
    assert not again.pages and not again.refused
    return change.after


def targets(found):
    return {c.path: c.target for c in found.pages}


# --- arguments and git's output ------------------------------------------------

@pytest.mark.parametrize("args,want", [pytest.param(a.split(), w, id="ontology-migrate/args-" + n) for n, a, w in (
    ("none", "", (False, None)), ("apply", "--apply", (True, None)), ("moves-all", "--moves", (False, ())),
    ("moves-all-apply", "--moves --apply", (True, ())), ("moves-named", "--moves a b --apply", (True, ("a", "b"))),
    ("apply-first", "--apply --moves a", (True, ("a",))), ("page-alone", "a", None),
    ("page-after-apply", "--moves a --apply b", None), ("twice", "--apply --apply", None),
    ("moves-twice", "--moves a --moves b", None), ("unknown", "--all", None), ("dashes", "-- a", None))])
def test_arguments(args, want):
    assert model_.arguments(args) == want


@pytest.mark.checks("ontology-migrate/git-state")
def test_git_state():
    """Only an exact staged rename counts as committed; each name with a
    space, and the old name after a rename read as its own."""
    mode = "N... 100644 100644 100644"
    status = "\0".join([
        f"1 .M {mode} aa aa wiki/edited page.md", f"1 A. {mode} 00 aa wiki/new.md", f"1 .D {mode} aa aa wiki/gone.md",
        f"2 R. {mode} aa aa R100 wiki/to 1.md", "wiki/1 from.md", f"2 RM {mode} aa aa R100 wiki/to-2.md", "wiki/from-2.md",
        f"2 R. {mode} aa bb R090 wiki/to-3.md", "wiki/from-3.md", f"2 C. {mode} aa aa C100 wiki/copy.md", "wiki/orig.md",
        "u UU N... 100644 100644 100644 100644 aa bb cc wiki/a conflict.md", ""])
    assert model_.git_state("H wiki/a.md\0h wiki/b c.md\0S wiki/s.md\0s wiki/hs.md\0", status) == git(
        "wiki/a.md", "wiki/b c.md", "wiki/s.md", "wiki/hs.md", unwatched=["wiki/b c.md", "wiki/s.md", "wiki/hs.md"], gone=["wiki/gone.md"],
        changed=["wiki/edited page.md", "wiki/new.md", "wiki/gone.md", "wiki/to-2.md", "wiki/to-3.md", "wiki/copy.md",
                 "wiki/a conflict.md"])


# --- one line ------------------------------------------------------------------

@pytest.mark.parametrize("before,after", [pytest.param(b, a, id="ontology-migrate/line-" + n) for n, b, a in (
    ("type", "type: meeting_note", "type: meeting"),
    ("type-chain", "type: call", "type: meeting"),
    ("quotes-comment", "type: 'call'  # was a memo", "type: 'meeting'  # was a memo"),
    ("double-quotes", 'type: "call"', 'type: "meeting"'),
    ("field", "date:   2026-01-01 # sic", "held_on:   2026-01-01 # sic"),
    ("field-hyphen", "due-date: 2026-01-01", "due_date: 2026-01-01"),
    ("field-empty", "date:", "held_on:"),
    ("enum", "status: pending", "status: open"),
    ("enum-old-key", "state: pending", "status: open"),
    ("enum-needs-quotes", "status: waiting", 'status: "on hold: x"'),
    ("enum-word-yaml-reads", "status: ok", 'status: "yes"'),
    ("enum-single-quotes", "status: 'waiting'", "status: 'on hold: x'"),
    ("relation", 'about: "[[jane|J\\"]]"  # c', 'about:  # c\n  - "[[jane|J\\"]]"'),
    ("relation-old-key", "regards: '[[it''s]]'", 'about:\n  - "[[it\'s]]"'),
    ("relation-bare", "about: [[people/jane]]", 'about:\n  - "[[people/jane]]"'),
    ("relation-inline", 'about: ["[[a]]", [[b]], \'[[c "d"]]\', ""]',
     'about:\n  - "[[a]]"\n  - "[[b]]"\n  - "[[c \\"d\\"]]"'),
    ("relation-block", 'regards:\n  - "[[a]]"', 'about:\n  - "[[a]]"'),
)])
def test_line(before, after):
    """In a page with a byte order mark and CRLF, every other byte kept."""
    def text(lines):
        return ("\ufeff" + page("title: call", lines, "tags: [date]", body="date: \udcff\n type: call")).replace("\n", "\r\n")
    assert migrated(text(before)) == text(after)


@pytest.mark.parametrize("lines", [pytest.param(ls, id="ontology-migrate/kept-" + n) for n, ls in (
    ("live", "type: meeting\nstatus: open"), ("unknown-value", "status: maybe"), ("unknown-type", "type: Meeting_Note"),
    ("dropped", "type: memo\ngone: 1"), ("key-is-a-type", "call: 1"), ("list-value", "status: [pending]"),
    ("relation-text", "about: jane"), ("relation-mixed", 'about: ["[[a]]", b]'), ("relation-empty", "about: []"),
    ("relation-two-in-one", 'about: "[[a]], [[b]]"'), ("relation-heading", 'about: "[[#a]]"'),
    ("relation-goes-on", 'about: "[[a]]"\n  # c\n  - "[[b]]"'), ("other-key", 'related: "[[a]]"'))])
def test_line_kept(lines):
    """What is right, or not migrate's to decide."""
    text = page(*lines.split("\n"))
    assert plan({"wiki/meetings/x.md": text}).pages == ()


# --- moves ---------------------------------------------------------------------

CALL, MEETING = page("type: call", "held_on: 1"), page("type: meeting", "held_on: 1")


@pytest.mark.parametrize("path,text,facts,want", [pytest.param(*c, id="ontology-migrate/move-" + n) for n, *c in (
    ("retyped", "wiki/notes/sub/x y.md", CALL, {}, "wiki/meetings/x y.md"),
    ("retyped-inside", "wiki/meetings/sub/x.md", CALL, {}, "wiki/meetings/sub/x.md"),
    ("subfolder-kept", "wiki/calls/2026/x.md", CALL, {"committed": ontology(
        {**TYPES, "call": {**TYPES["meeting"], "folder": "calls"}}, {})}, "wiki/meetings/2026/x.md"),
    ("subfolder-kept-renamed-twice", "wiki/calls/sub/x.md", CALL, {"committed": folders(meeting="calls")},
     "wiki/meetings/sub/x.md"),
    ("folder-changed", "wiki/talks/a/x.md", MEETING, {"committed": folders(meeting="talks")}, "wiki/meetings/a/x.md"),
    ("folder-changed-elsewhere", "wiki/notes/a/x.md", MEETING, {"committed": folders(meeting="talks")},
     "wiki/meetings/x.md"),
    ("folder-changed-done", "wiki/meetings/a/x.md", MEETING, {"committed": folders(meeting="talks")}, None),
    ("folder-name-is-a-prefix", "wiki/meetings-2/x.md", MEETING, {"moves": None}, "wiki/meetings/x.md"),
    ("asked-all", "wiki/notes/x.md", MEETING, {"moves": None}, "wiki/meetings/x.md"),
    ("asked-named", "wiki/notes/x.md", MEETING, {"moves": ["wiki/notes/x.md"]}, "wiki/meetings/x.md"),
    ("asked-another", "wiki/notes/x.md", MEETING, {"moves": ["wiki/notes/y.md"]}, None),
    ("not-asked", "wiki/notes/x.md", MEETING, {"committed": MODEL}, None),
    ("asked-inside", "wiki/meetings/2026/x.md", MEETING, {"moves": None}, None),
    ("asked-dropped-type", "wiki/notes/x.md", page("type: memo"), {"moves": None}, None))])
def test_move(path, text, facts, want):
    found = plan({path: text}, **facts)
    assert targets(found) == ({path: want} if want else {})
    is_outside = want is None and text is MEETING and not path.startswith("wiki/meetings/")
    assert [o.path for o in found.outside] == ([path] if is_outside else [])


# --- refusals ------------------------------------------------------------------

X = "wiki/notes/x.md"


@pytest.mark.parametrize("pages,facts,path,why", [pytest.param(*c, id="ontology-migrate/refused-" + n) for n, *c in (
    ("untracked", {X: CALL}, {"state": git()}, X, "not in git (new, or ignored)"),
    ("changed", {X: CALL}, {"state": git(X, changed=[X])}, X, "has uncommitted changes"),
    ("cut-off", {"wiki/meetings/x.md": CALL}, {"state": git(X, gone=[X])}, "wiki/meetings/x.md",
     f"not in git, while `{X}` is gone: if a move from there was cut off, move the file back"),
    ("cut-off-only-moved", {"wiki/meetings/x.md": MEETING}, {"state": git(X, gone=[X]), "moves": None},
     "wiki/meetings/x.md", f"not in git, while `{X}` is gone"),
    ("same-name-gone-elsewhere", {"wiki/meetings/sub/x.md": CALL}, {"state": git(X, gone=[X])}, "wiki/meetings/sub/x.md",
     "not in git (new, or ignored)"),
    ("unwatched", {X: CALL}, {"state": git(X, unwatched=[X])}, X, "may have uncommitted changes, which git is told not"),
    ("case-in-git", {"wiki/Notes/x.md": CALL}, {"state": git(X)}, "wiki/Notes/x.md",
     f"git has it as `{X}`, which differs only in upper and lower case"),
    ("case-of-another-page", {"wiki/Notes/x.md": CALL, X: page("type: person")}, {"state": git(X)}, "wiki/Notes/x.md",
     "not in git (new, or ignored)"),
    ("both-keys", {X: page("date: 1", "held_on: 1")}, {}, X, "holds `date` and `held_on`, which both end as `held_on`"),
    ("old-key-twice", {X: page("date: 1", "date: 1")}, {}, X, "holds `date` twice"),
    ("type-twice", {X: page("type: call", "type: meeting")}, {}, X, "holds `type` twice"),
    ("target-exists", {X: CALL, "wiki/meetings/X.md": MEETING}, {}, X, "`wiki/meetings/x.md` exists already"),
    ("target-deleted", {X: CALL}, {"state": git(X, "wiki/meetings/x.md", gone=["wiki/meetings/x.md"])}, X,
     "`wiki/meetings/x.md` is deleted but not committed"),
    ("folder-case", {"wiki/Meetings/x.md": MEETING}, {"moves": None}, "wiki/Meetings/x.md", "only in upper and lower case"),
    ("asked-without-type", {X: page("type: nope")}, {"moves": [X]}, X, "it has no type of the data model"))])
def test_refused(pages, facts, path, why):
    """The page is left whole and in no other list; the other pages go on."""
    other = "wiki/meetings/other.md"
    state = facts.get("state") or git(*pages)
    found = plan({**pages, other: CALL}, **{**facts, "state": git(*state.tracked, other, changed=state.changed,
                                                                 gone=state.gone, unwatched=state.unwatched)})
    assert [r.path for r in found.refused] == [path] and why in found.refused[0].reason
    assert targets(found) == {other: other} and path not in {o.path for o in found.outside}


@pytest.mark.checks("ontology-migrate/refused-same-target")
def test_two_pages_one_target():
    found = plan({X: CALL, "wiki/calls/X.md": CALL})
    assert not found.pages and [r.path for r in found.refused] == [X, "wiki/calls/X.md"]


# --- templates -----------------------------------------------------------------

@pytest.mark.parametrize("names,facts,want", [pytest.param(*c, id="ontology-migrate/template-" + n) for n, *c in (
    ("renamed", ["call.md", "person.md"], {}, ("templates/call.md -> templates/meeting.md", "", "")),
    ("dropped-type", ["memo.md"], {}, ("", "", "")),
    ("target-exists", ["call.md", "meeting.md"], {},
     ("", "", "`templates/call.md`: merge its body into `templates/meeting.md`, then `git rm` it")),
    ("two-for-one", ["call.md", "meeting_note.md"], {}, ("", "templates/call.md templates/meeting_note.md", "")),
    ("untracked", ["call.md"], {"state": git()}, ("", "templates/call.md", "")),
    ("edited", ["call.md"], {"state": git("templates/call.md", changed=["templates/call.md"])},
     ("templates/call.md -> templates/meeting.md", "", "")),
    ("target-deleted", ["call.md"], {"state": git("templates/call.md", "templates/meeting.md", gone=["templates/meeting.md"])},
     ("", "templates/call.md", "")),
    ("cut-off", ["meeting.md"], {"state": git("templates/call.md", gone=["templates/call.md"])},
     ("", "templates/meeting.md", "")),
    ("case-only", ["Meeting.md"], {"model": ontology(deprecated={"Meeting": old("type", "meeting")})},
     ("templates/Meeting.md -> templates/meeting.md", "", "")))])
def test_template(names, facts, want):
    found = plan({}, templates=names, **facts)
    assert (" ".join(f"{t.path} -> {t.target}" for t in found.templates), " ".join(r.path for r in found.refused),
            " ".join(found.by_hand)) == want


# --- by hand -------------------------------------------------------------------

@pytest.mark.parametrize("pages,links,want", [pytest.param(*c, id="ontology-migrate/by-hand-" + n) for n, *c in (
    ("dropped", {X: page("type: memo", "gone: 1")}, {},
     [f"`{X}`: holds `memo`, `gone`, dropped without a replacement: choose another type, or move or remove the value"]),
    ("retyped-unfit", {X: page("type: call", "role: x", "date:")}, {},
     ["`wiki/meetings/x.md`: lacks `held_on`, required for type `meeting`",
      "`wiki/meetings/x.md`: holds `role`, not declared for type `meeting`"]),
    ("retyped-fits", {X: page("type: call", "date: 1", "title: x")}, {}, []),
    ("index-rows", {X: CALL, "wiki/notes/y.md": CALL},
     {"wiki/index.md": "[[x]]\n## Calls\r\n[[X]] [[z]]\n| [[y\\|Y]] |\n## Notes\n[[z]]\n"},
     ["`wiki/index.md`: `[[x]]`, above its sections, moved: check that each row's section still fits",
      "`wiki/index.md`: `[[x]]`, `[[y]]`, under `## Calls`, moved: check that each row's section still fits"]),
    ("path-links", {X: CALL, "wiki/people/a.md": page(body="[[x]] [[notes/X|n]] ![[notes/x.md#h]] [[notes/xx]]")},
     {"CLAUDE.md": "[a](wiki/notes/x.md#h) [b](https://example.com/x.md) [c](<x.md>) [d](xx.md)"},
     ["`CLAUDE.md`: links by path to a moved page: `](wiki/notes/x.md#h)`, `](<x.md>)`",
      "`wiki/people/a.md`: links by path to a moved page: `[[notes/X|n]]`, `[[notes/x.md#h]]`"]),
    ("path-link-escaped", {"wiki/notes/sø (1).md": CALL}, {"CLAUDE.md": "[a](notes/s%C3%B8%20(1).md)"},
     ["`CLAUDE.md`: links by path to a moved page: `](notes/s%C3%B8%20(1).md)`"]),
    ("relative-links", {"wiki/notes/sub/x.md": page(
        "type: call", "date: 1", body="[a](../a.pdf) [b](../../raw/a.pdf) [c](/a) [d](#h) [e](mailto:x@example.com)")}, {},
     ["`wiki/meetings/x.md`: relative links written for `wiki/notes/sub/`: `](../a.pdf)`, `](../../raw/a.pdf)`"]),
    ("relative-links-still-right", {X: page("type: call", "date: 1", body="[a](../../raw/a.pdf) [b](../people/a.md)")},
     {}, []),
    ("not-moved", {"wiki/meetings/x.md": CALL, "wiki/people/a.md": page(body="[[meetings/x]]")},
     {"wiki/index.md": "[[x]]"}, []))])
def test_by_hand(pages, links, want):
    assert list(plan(pages, links=links).by_hand) == want


# --- a replacement per type ----------------------------------------------------

def split(by, **deprecated):
    """A model whose `status` is replaced per type."""
    return validate({
        "format": 2, "version": 1,
        "relations": {**RELATIONS, "about": {"def": "d", "to": ["rule"], "inverse": "discussed_in"}},
        "fields": {"plant_status": {"kind": "enum", "values": ["sown", "gone"]},
                   "task_status": {"kind": "enum", "values": ["open", "done"], "replaced_values": {"pending": "open"}}},
        "types": {"plant": {"def": "d", "folder": "plants", "required": ["plant_status"], "optional": []},
                  "task": {"def": "d", "folder": "tasks", "required": ["task_status"], "optional": ["about"]},
                  "rule": {"def": "d", "folder": "rules", "required": [], "optional": []}},
        "deprecated": {"status": old("field", by), "state": old("field", "status"), "job": old("type", "task"),
                       "norm": old("type", "rule"), "memo": old("type", None), **deprecated}, "cqs": []})


SPLIT = split({"plant": "plant_status", "task": "task_status"})


@pytest.mark.parametrize("before,after", [pytest.param(b, a, id="ontology-migrate/split-" + n) for n, b, a in (
    ("one-type", "type: plant\nstatus: sown # c", "type: plant\nplant_status: sown # c"),
    ("other-type-and-value", "type: task\nstatus: 'pending'", "type: task\ntask_status: 'open'"),
    ("renamed-type", "status: pending\ntype: job", "task_status: open\ntype: task"),
    ("chain", "type: plant\nstate: gone", "type: plant\nplant_status: gone"),
    ("value-of-another-type", "type: plant\nstatus: pending", "type: plant\nplant_status: pending"),
    ("relation", "type: task\nin: '[[a]]'", 'type: task\nabout:\n  - "[[a]]"'))])
def test_split(before, after):
    """Each page by its own type, also one renamed in the same version; then
    there is nothing left to do."""
    model = split({"plant": "plant_status", "task": "task_status"}, **{"in": old("relation", {"task": "about"})})
    path = "wiki/tasks/x.md" if "plant" not in before else "wiki/plants/x.md"
    found = plan({path: page(*before.split("\n"))}, model=model)
    (change,) = found.pages
    assert change.after == page(*after.split("\n")) and not found.refused and not found.by_hand
    again = plan({path: change.after}, model=model)
    assert not again.pages and not again.refused and not again.by_hand


@pytest.mark.parametrize("model,lines,want", [pytest.param(*c, id="ontology-migrate/split-by-hand-" + n) for n, *c in (
    ("type-not-named", SPLIT, "type: rule\nstatus: x", ["holds `status`, which has no replacement for type `rule`"]),
    ("chain", SPLIT, "type: rule\nstate: x\nstatus: x",
     ["holds `state`, which has no replacement for type `rule`", "holds `status`, which has no replacement for type `rule`"]),
    ("no-type", SPLIT, "status: x", ["holds `status`, which has no replacement for a page without a type"]),
    ("unknown-type", SPLIT, "type: nope\nstatus: x", ["holds `status`, which has no replacement for type `nope`"]),
    ("dropped-type", SPLIT, "type: memo\nstatus: x",
     ["holds `memo`, dropped without a replacement: choose another type, or move or remove the value",
      "holds `status`, which has no replacement for type `memo`"]),
    ("swapped", split({"plant": "task_status", "task": "plant_status"}), "type: plant\nstate: pending",
     ["holds `state`, whose replacement for type `plant`, `task_status`, the type doesn't list: "
      + "correct `deprecated.status.replaced_by`"]))])
def test_split_by_hand(model, lines, want):
    path = "wiki/notes/x.md"
    found = plan({path: page(*lines.split("\n"))}, model=model)
    assert not found.pages and not found.refused
    assert list(found.by_hand) == [f"`{path}`: {w}" for w in want]


@pytest.mark.checks("ontology-migrate/split-retyped-not-named")
def test_split_retyped():
    """The type is named as it is afterwards, and the key isn't called undeclared too."""
    found = plan({"wiki/rules/x.md": page("type: norm", "status: x")}, model=SPLIT)
    assert found.pages[0].after == page("type: rule", "status: x")
    assert found.by_hand == ("`wiki/rules/x.md`: holds `status`, which has no replacement for type `rule`",)


@pytest.mark.parametrize("lines,why", [pytest.param(*c, id="ontology-migrate/split-refused-" + n) for n, *c in (
    ("both-keys", ["type: plant", "status: sown", "plant_status: gone"],
     "holds `status` and `plant_status`, which both end as `plant_status`"),
    ("two-old-keys", ["type: plant", "status: sown", "state: gone"], "both end as `plant_status`"),
    ("two-types", ["type: plant", "type: task", "status: open"], "holds `type` twice"))])
def test_split_refused(lines, why):
    found = plan({X: page(*lines)}, model=SPLIT)
    assert not found.pages and [r.path for r in found.refused] == [X] and why in found.refused[0].reason


# --- the report ----------------------------------------------------------------

@pytest.mark.checks("ontology-migrate/report", "ontology-migrate/report-applied", "ontology-migrate/report-nothing")
def test_report():
    pages = {"wiki/notes/x\ny.md": page("type: call", "state: pending", 'about: "[[a]]"'), X: MEETING}
    found = plan(pages, templates=["call.md"])
    edits = "type `call` -> `meeting`; `state` -> `status`; `status`: `pending` -> `open`; `about` as a list"
    rest = ["", "## By hand (1)", "", r"- `wiki/meetings/x\ny.md`: lacks `held_on`, required for type `meeting`",
            "", "## Outside their type's folder (1), moved only with --moves ['<page>'...]", "",
            "- `wiki/notes/x.md`: type `meeting`, folder `wiki/meetings/`"]
    templates = ["", "## Templates (1)", "", "- `templates/call.md` -> `templates/meeting.md`"]
    assert ontology_migrate_view.report(found).split("\n") == [
        "Ontology v1: what migrate would do (write it with --apply)", "", "## Pages (1)", "",
        rf"- `wiki/notes/x\ny.md` -> `wiki/meetings/x\ny.md`: {edits}", *templates, *rest]
    assert ontology_migrate_view.report(found, applied=True, failed={"wiki/notes/x\ny.md": "why"}).split("\n") == [
        "Ontology v1: migrated.", *templates, "", "## Failed (1)", "", r"- `wiki/notes/x\ny.md`: why", *rest]
    assert ontology_migrate_view.report(plan({})) == "ontology v1: nothing to migrate."
    for pages, title in (({X: MEETING}, "Outside"), ({X: page("type: memo")}, "By hand")):
        report = ontology_migrate_view.report(plan(pages))
        assert report.startswith(f"ontology v1: nothing migrate can do by itself.\n\n## {title}")


@pytest.mark.checks("ontology-migrate/report-already-moved", "ontology-migrate/report-already-moved-refused")
def test_report_already_moved():
    """Not said of a page that is refused as cut off on its way."""
    there = "wiki/meetings/x.md"
    refused = plan({there: MEETING}, git(X, gone=[X]), moves=None)
    assert ontology_migrate_view.report(plan({there: MEETING}), already={X: there}) == (
        f"already moved: `{X}` is `{there}`\nontology v1: nothing to migrate.")
    assert "already moved" not in ontology_migrate_view.report(refused, already={X: there})
