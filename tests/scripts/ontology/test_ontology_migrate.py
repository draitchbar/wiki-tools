"""`wiki.py ontology migrate` on a copy of tests/ontology-wiki: the files it
writes, the pages git couldn't give back, runs cut off half-way, exit codes.
The rules themselves: test_ontology_migrate_model.py.

One committed repository, copied per test; a case is planted in a copy's
work tree and shares a run with others where it can."""

import json
import os
import stat
import subprocess

import pytest
from wikiplugin.ontology import migrate as ontology_migrate
from wikiplugin.ontology.migrate_model import Change

from conftest import IS_WIN, TESTS, copytree, git, posix, write

WIKI = TESTS / "ontology-wiki"
CALL, CALL_TO = "wiki/notes/heat-pump-call.md", "wiki/meetings/heat-pump-call.md"
ODD, ODD_TO = "wiki/notes/sø møde.md", "wiki/meetings/sø møde.md"
STRAY, STRAY_TO = "wiki/topics/gammelt besøg.md", "wiki/meetings/gammelt besøg.md"
DECISION = "wiki/decisions/choose-loan.md"
LEFT_ALONE = ("ontology.md", "CLAUDE.md", "open-questions.md", "wiki/index.md", "wiki/log.md")
# Committed with LF; not UTF-8 throughout.
ODD_BYTES = ('\ufeff---\ntitle: "Sø møde"\ntype: meeting_note # was a note\ndate: 2026-01-02\nabout: "[[heating]]"\n---\n'
             "Tail \udcff\udcfe, no final newline").encode("utf-8", "surrogateescape")
ODD_AFTER = (b'\xef\xbb\xbf---\r\ntitle: "S\xc3\xb8 m\xc3\xb8de"\r\ntype: meeting # was a note\r\nheld_on: 2026-01-02\r\n'
             b'about:\r\n  - "[[heating]]"\r\n---\r\nTail \xff\xfe, no final newline')


def note(title, page_type="meeting_note", day="date"):
    return (f'---\ntitle: {title}\ntype: {page_type}\nsources:\n  - "User statement (2026-01-02)"\n{day}: 2026-01-02\n'
            "created: 2026-01-02\nupdated: 2026-01-02\n---\n\nText.\n")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    w = copytree(WIKI, tmp_path_factory.mktemp("migrate") / "wiki")
    (w / "wiki/notes").mkdir()
    text = (w / CALL_TO).read_text(encoding="utf-8")
    (w / CALL_TO).unlink()
    write(w / CALL, text.replace("type: meeting\n", "type: meeting_note\n").replace("held_on:", "date:"))
    write(w / ODD, ODD_BYTES)
    write(w / STRAY, note("Gammelt besøg", "meeting", "held_on"))
    write(w / DECISION, (w / DECISION).read_text(encoding="utf-8").replace("status: decided", "status: pending"))
    write(w / "open-questions.md", "# Open questions\n")
    (w / "templates/meeting.md").rename(w / "templates/meeting_note.md")
    git(w, "init", "-q")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "start")
    return w


@pytest.fixture
def wiki(base, tmp_path):
    return copytree(base, tmp_path / "wiki")


def migrate(cli, w, *args, **kwargs):
    r = cli("ontology", "migrate", *args, cwd=w, **kwargs)
    return r.rc, r.out.decode("utf-8"), r.err.decode("utf-8")


def files(w):
    """Every file but git's: path -> bytes."""
    return {posix(p.relative_to(w)): p.read_bytes() for p in w.rglob("*") if p.is_file() and ".git" not in p.parts}


def section(out, title):
    """The paths a section of the report starts its lines with."""
    part = next((p for p in out.split("\n## ") if p.startswith(title + " (")), "")
    return [ln.split("`")[1] for ln in part.split("\n") if ln.startswith("- `")]


def status(w):
    r = subprocess.run(["git", "-C", str(w), "-c", "core.quotepath=false", "status", "--porcelain", "--no-renames"],
                       capture_output=True, check=True)
    return r.stdout.decode("utf-8").splitlines()


@pytest.mark.checks("ontology-migrate/dry-run")
def test_dry_run(wiki, cli):
    before, index = files(wiki), (wiki / ".git/index").read_bytes()
    assert migrate(cli, wiki) == (0, f"""\
Ontology v3: what migrate would do (write it with --apply)

## Pages (3)

- `{DECISION}`: `status`: `pending` -> `open`
- `{CALL}` -> `{CALL_TO}`: type `meeting_note` -> `meeting`; `date` -> `held_on`
- `{ODD}` -> `{ODD_TO}`: type `meeting_note` -> `meeting`; `date` -> `held_on`; `about` as a list

## Templates (1)

- `templates/meeting_note.md` -> `templates/meeting.md`

## By hand (1)

- `wiki/index.md`: `[[heat-pump-call]]`, under `## Meetings`, moved: check that each row's section still fits

## Outside their type's folder (1), moved only with --moves ['<page>'...]

- `{STRAY}`: type `meeting`, folder `wiki/meetings/`
""", "")
    assert files(wiki) == before and (wiki / ".git/index").read_bytes() == index


@pytest.mark.checks("ontology-migrate/apply", "ontology-migrate/bytes-kept", "ontology-migrate/crlf-work-tree",
                    "ontology-migrate/checks-touched-pages-only")
def test_apply(wiki, cli):
    """In a work tree git checked out with CRLF, which is no change to it."""
    (wiki / ODD).unlink()
    git(wiki, "-c", "core.autocrlf=true", "checkout", "--", ODD)
    assert (wiki / ODD).read_bytes() == ODD_BYTES.replace(b"\n", b"\r\n")
    write(wiki / "wiki/topics/nope.md", "An error of a page not touched.\n")
    before = files(wiki)
    rc, out, err = migrate(cli, wiki, "--apply", env={"GIT_CONFIG_VALUE_0": "true"})
    # The odd page lacks fields every page has, an error it had before.
    assert (rc, err) == (1, "") and out.startswith("Ontology v3: migrated.\n") and "Refused" not in out
    assert out.endswith("- `meetings/sø møde.md`: missing `sources`, `created`, `updated`\n\nErrors: 1. Warnings: 0.\n"), out
    after = files(wiki)
    assert after[ODD_TO] == ODD_AFTER
    assert after[CALL_TO] == (WIKI / CALL_TO).read_bytes()
    assert b"\nstatus: open\n" in after[DECISION]
    assert after["templates/meeting.md"] == before["templates/meeting_note.md"]
    moved = {CALL: CALL_TO, ODD: ODD_TO, "templates/meeting_note.md": "templates/meeting.md"}
    assert set(after) == {moved.get(p, p) for p in before}
    assert {p for p in before if after.get(p) != before[p]} == {*moved, DECISION}


@pytest.mark.checks("ontology-migrate/refuses-untracked", "ontology-migrate/refuses-ignored", "ontology-migrate/refuses-edited",
                    "ontology-migrate/refuses-staged-new", "ontology-migrate/refuses-target", "ontology-migrate/rest-goes-on")
def test_refused(wiki, cli):
    kept = {"wiki/notes/untracked.md": note("a"), "wiki/notes/ignored.md": note("b"), "wiki/notes/staged.md": note("c"),
            CALL_TO: "Another page.\n"}
    write(wiki / ".git/info/exclude", "ignored.md\n")
    for path, text in kept.items():
        write(wiki / path, text)
    git(wiki, "add", "wiki/notes/staged.md")
    with open(wiki / DECISION, "ab") as f:
        f.write(b"x\n")
    git(wiki, "update-index", "--assume-unchanged", DECISION)
    before = files(wiki)
    rc, out, _ = migrate(cli, wiki, "--apply")
    assert rc == 1 and section(out, "Pages") == [ODD]
    assert set(section(out, "Refused")) == {CALL, DECISION, *(p for p in kept if p != CALL_TO)}
    assert f"`{CALL}`: `{CALL_TO}` exists already" in out and "git is told not to look" in out
    assert "`wiki/notes/ignored.md`: not in git (new, or ignored)" in out
    after = files(wiki)
    assert all(after[p] == before[p] for p in (CALL, DECISION, *kept)) and ODD_TO in after


@pytest.mark.checks("ontology-migrate/folder-changed", "ontology-migrate/exit-clean", "ontology-migrate/staged",
                    "ontology-migrate/touches-no-list")
def test_folder_changed(wiki, cli):
    """The committed model says which folder it was. git mv stages the
    moves; a rewrite is left to the session to stage."""
    data = json.loads((wiki / "ontology.md").read_text(encoding="utf-8").split("```json\n")[1].split("```")[0])
    data["version"], data["types"]["meeting"]["folder"] = 4, "møder/alle"
    write(wiki / "ontology.md", "# Ontology\n\n```json\n%s\n```\n" % json.dumps(data))
    (wiki / ODD).unlink()  # its byte order mark is an error
    before = files(wiki)
    rc, out, _ = migrate(cli, wiki, "--apply")
    assert rc == 0 and out.endswith("\n## Check of these pages\n\nErrors: 0. Warnings: 0.\n")
    after = files(wiki)
    assert all(after[p] == before[p] for p in LEFT_ALONE)
    new = "wiki/møder/alle/"
    assert sorted(ln.replace('"', "") for ln in status(wiki)) == sorted([
        " M ontology.md", f" D {ODD}", f" M {DECISION}", "D  templates/meeting_note.md", "A  templates/meeting.md",
        f"D  {CALL}", f"AM {new}heat-pump-call.md", f"D  {STRAY}", f"A  {new}gammelt besøg.md",
        "D  wiki/meetings/site-visit.md", f"A  {new}site-visit.md"])


def split_status(data):
    """Version 4: `status` split by type, `decision` renamed in the same
    version, and a list of fixed values on topics."""
    values = {"kind": "enum", "values": ["open", "decided", "dropped"], "replaced_values": {"pending": "open"}}
    types = {**data["types"], "choice": data["types"]["decision"]}
    del types["decision"]
    optional = {"topic": ["seasons"]}
    new = {"offer": "offer_status", "choice": "choice_status"}
    return {
        **data, "format": 2, "version": 4,
        "fields": {**{n: f for n, f in data["fields"].items() if n != "status"}, **dict.fromkeys(new.values(), values),
                   "seasons": {"kind": "list", "values": ["autumn", "spring"], "replaced_values": {"fall": "autumn"}}},
        "types": {n: {**t, "required": [new.get(n, "") if r == "status" else r for r in t["required"]],
                      "optional": t["optional"] + optional.get(n, [])} for n, t in types.items()},
        "deprecated": {**data["deprecated"],
                       "status": {"kind": "field", "replaced_by": new, "since": 4, "reason": "two different statuses"},
                       "decision": {"kind": "type", "replaced_by": "choice", "since": 4, "reason": "r"}},
        "cqs": [{**q, "query": {**q["query"], "type": q["query"]["type"].replace("decision", "choice")}}
                if "query" in q else q for q in data["cqs"]]}


@pytest.mark.checks("ontology-migrate/split-apply", "ontology-migrate/items-apply", "ontology-migrate/split-again")
def test_split(wiki, cli):
    """A format 2 model over a whole wiki, one page of it with CRLF; the
    second run plans nothing."""
    data = json.loads((wiki / "ontology.md").read_text(encoding="utf-8").split("```json\n")[1].split("```")[0])
    offer, topic = "wiki/offers/kitchen-offer.md", "wiki/topics/heating.md"
    listed = (wiki / topic).read_bytes().replace(b"type: topic\n", b"type: topic\nseasons:\n  - fall\n  - 'spring'\n  - autumn\n")
    write(wiki / topic, listed.replace(b"\n", b"\r\n"))
    (wiki / ODD).unlink()  # its byte order mark is an error
    git(wiki, "add", "-A")
    git(wiki, "commit", "-qm", "seasons")
    write(wiki / "ontology.md", "# Ontology\n\n```json\n%s\n```\n" % json.dumps(split_status(data)))
    before = files(wiki)
    rc, out, err = migrate(cli, wiki, "--apply")
    assert (rc, err) == (0, "") and "Refused" not in out, out
    after = files(wiki)
    assert after[offer] == before[offer].replace(b"\nstatus: ", b"\noffer_status: ")
    assert after[DECISION] == before[DECISION].replace(b"\nstatus: pending", b"\nchoice_status: open").replace(
        b"type: decision", b"type: choice")
    assert after[topic] == before[topic].replace(b"  - fall\r\n", b"  - autumn\r\n").replace(
        b"  - 'spring'\r\n  - autumn\r\n", b"  - 'spring'\r\n")
    assert not [p for p, text in after.items() if p.startswith("wiki/") and b"\nstatus: " in text]
    git(wiki, "add", "-A")
    git(wiki, "commit", "-qm", "migrated")
    rc, out, _ = migrate(cli, wiki)
    assert rc == 0 and not section(out, "Pages") and not section(out, "Templates")


@pytest.mark.checks("ontology-migrate/read-only-page")
def test_read_only_page(wiki, monkeypatch):
    """As on Windows, which neither replaces nor deletes a read-only file."""
    page, unlink = wiki / CALL, os.unlink

    def refuse(*_):
        raise PermissionError(13, "Permission denied")

    def unlink_writable(path):
        if not os.stat(path).st_mode & stat.S_IWRITE:
            refuse()
        unlink(path)
    text = page.read_text(encoding="utf-8")
    page.chmod(stat.S_IREAD)
    monkeypatch.setattr(ontology_migrate.os, "replace", refuse)
    monkeypatch.setattr(ontology_migrate.os, "unlink", unlink_writable)
    assert ontology_migrate._write(posix(wiki), Change(CALL, CALL, (), text, "new")) == (
        "can't be written (the file is read-only; make it writable): run this again")
    assert not list(wiki.rglob(".ontology-migrate-*"))
    page.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.checks("ontology-migrate/moves-unknown")
def test_moves_unknown(wiki, cli):
    rc, out, err = migrate(cli, wiki, "--moves", STRAY, "wiki/topics/nope.md", "--apply")
    assert (rc, out) == (1, "") and err.startswith("ontology: no such page: 'wiki/topics/nope.md' (a page is")


@pytest.mark.checks("ontology-migrate/cut-off-in-git-mv", "ontology-migrate/git-mv-fails", "ontology-migrate/moves-named",
                    "ontology-migrate/moves-again")
def test_moves_and_cut_off_in_git_mv(wiki, cli):
    """The file moved, git's index not and its lock left: refused, and told
    how to go back; with the lock there no page moves. Then the whole run,
    and once more: a named page that is moved by then is done."""
    (wiki / STRAY).rename(wiki / STRAY_TO)
    write(wiki / ".git/index.lock", "")
    before = files(wiki)
    rc, out, _ = migrate(cli, wiki, "--moves", STRAY, "--apply")
    assert rc == 1 and section(out, "Refused") == [STRAY_TO] and f"`{STRAY}` is gone" in out
    assert section(out, "Failed") == [CALL, ODD, "templates/meeting_note.md"] and ".git/index.lock" in out
    assert {p for p, data in files(wiki).items() if data != before.get(p)} == {DECISION}
    (wiki / ".git/index.lock").unlink()
    (wiki / STRAY_TO).rename(wiki / STRAY)
    rc, out, _ = migrate(cli, wiki, "--moves", STRAY, CALL, "--apply")
    assert section(out, "Pages") == [CALL, ODD, STRAY] and "Refused" not in out and "Failed" not in out
    assert (wiki / STRAY_TO).is_file()
    assert migrate(cli, wiki, "--moves", STRAY, CALL, "--apply") == (0, (
        f"already moved: `{STRAY}` is `{STRAY_TO}`\nalready moved: `{CALL}` is `{CALL_TO}`\n"
        "ontology v3: nothing to migrate.\n"), "")


@pytest.mark.checks("ontology-migrate/changed-meanwhile", "ontology-migrate/folder-is-a-link")
def test_not_written(wiki):
    root, text = posix(wiki), (wiki / CALL).read_text(encoding="utf-8")
    change = Change(CALL, "wiki/elsewhere/a/x.md", (), text, "new")
    assert ontology_migrate._write(root, change._replace(before="old")) == "changed while migrate ran: run it again"
    if not IS_WIN:
        os.symlink(wiki / "templates", wiki / "wiki/elsewhere")
        assert ontology_migrate._write(root, change) == "`wiki/elsewhere` is a link to another place: move it by hand"
    assert (wiki / CALL).read_text(encoding="utf-8") == text


@pytest.mark.checks("ontology-migrate/no-ontology", "ontology-migrate/malformed", "ontology-migrate/git-fails")
def test_nothing_to_go_by(wiki, cli):
    before = (wiki / ".git/index").read_bytes()
    write(wiki / ".git/index", "broken")
    assert migrate(cli, wiki, "--apply") == (1, "", f"ontology: {ontology_migrate.NO_GIT_STATE}\n")
    write(wiki / ".git/index", before)
    write(wiki / "ontology.md", "# Ontology\n")
    assert migrate(cli, wiki) == (1, "", "ontology: ontology.md: must hold exactly one ```json block, not 0\n")
    (wiki / "ontology.md").unlink()
    assert migrate(cli, wiki, "--moves", "wiki/nope.md") == (0, "ontology: no ontology.md; nothing to migrate.\n", "")
