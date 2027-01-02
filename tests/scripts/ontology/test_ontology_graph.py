"""`ontology graph`: which file it draws, where the picture goes, what it
prints and when it leaves things alone. The layout and the SVG themselves:
test_ontology_graph_model.py."""

import json
import os
from pathlib import Path

import pytest
from wikiplugin.shared import sourcelib

from conftest import TESTS, copytree, git, home_env, posix, recorded, write

WIKI = TESTS / "ontology-wiki"
TEXT = (WIKI / "ontology.md").read_text(encoding="utf-8")
DATA = json.loads(TEXT.split("```json\n")[1].split("```")[0])
SUMMARY = "6 types, 5 relations."
NOTE = ("Note: question `who-decided` leaves out each `decision` page without `decided_by` (optional for the type); fine "
        "if the question means that.")


def document(**changes):
    return "# Ontology\n\n```json\n%s\n```\n" % json.dumps({**DATA, **changes})


class Place:
    """A wiki, the folders of its drafts and pictures, and the command run in it."""

    def __init__(self, tmp_path, cli, name="wiki"):
        self.root = copytree(WIKI, tmp_path / name)
        git(self.root, "init", "-q")
        self.home_folder = tmp_path / "home"
        self.drafts = self.home_folder / ".cache/wiki-sources" / name / "_ontology"
        self.pictures = Path(os.path.realpath(self.root)) / ".git/wiki-ontology"
        self.cli = cli

    def draw(self, *args):
        return self.cli("ontology", "graph", *args, cwd=self.root, env=home_env(posix(self.home_folder)))

    def draft(self, text):
        return write(self.drafts / "draft.md", text)

    def files(self):
        """The pictures."""
        return sorted(p.name for p in self.pictures.iterdir()) if self.pictures.is_dir() else []

    def status(self):
        """What git sees in the wiki, ignored files too."""
        return sourcelib.git_out(posix(self.root), "status", "--porcelain", "--untracked-files=all", "--ignored")


@pytest.fixture
def place(tmp_path, cli):
    return Place(tmp_path, cli)


def printed(picture, summary, *more):
    return "\n".join([summary, posix(picture), picture.as_uri(), *more, ""]).encode()


@pytest.mark.boundary("ontology-graph/call-form", "a command that writes a file git names the folder of, and prints its URL")
def test_graph(place, request):
    before = place.status()
    r = place.draw()
    picture = place.pictures / "graph.svg"
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(picture, f"Ontology v3 drawn from ontology.md: {SUMMARY}")
    recorded(request, TESTS / "fixtures/ontology/graph.svg", picture.read_bytes().decode("utf-8"))
    assert place.files() == ["graph.svg"] and not place.home_folder.exists()
    assert before and place.status() == before


@pytest.mark.checks("ontology-graph/draft", "ontology-graph/draft-filter-note")
def test_draft(place):
    """Drawn, with a note about a question's filter, which stops nothing."""
    draft = place.draft("\ufeff" + document(version=4).replace("\n", "\r\n"))
    (place.root / "ontology.md").unlink()
    r = place.draw("--draft")
    picture = place.pictures / "draft.svg"
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(picture, f"Ontology v4 drawn from {posix(draft)}: {SUMMARY}", NOTE)
    assert ">Ontology v4, draft</text>" in picture.read_text(encoding="utf-8")
    assert place.files() == ["draft.svg"] and [p.name for p in place.drafts.iterdir()] == ["draft.md"]


@pytest.mark.checks("ontology-graph/pictures-apart")
def test_pictures_apart(place):
    """Drawn again: the same bytes, the other picture untouched."""
    place.draft(document(version=4))
    assert place.draw().rc == place.draw("--draft").rc == 0
    before = {n: (place.pictures / n).read_bytes() for n in ("graph.svg", "draft.svg")}
    write(place.pictures / "draft.svg", "other")
    assert place.draw().rc == 0
    assert (place.pictures / "graph.svg").read_bytes() == before["graph.svg"]
    assert (place.pictures / "draft.svg").read_bytes() == b"other"
    write(place.pictures / "graph.svg", "other")
    assert place.draw("--draft").rc == 0
    assert (place.pictures / "draft.svg").read_bytes() == before["draft.svg"]
    assert (place.pictures / "graph.svg").read_bytes() == b"other"


@pytest.mark.checks("ontology-graph/unlisted-relation")
def test_unlisted_relation(place):
    types = {**DATA["types"], "person": {**DATA["types"]["person"], "optional": []}}
    write(place.root / "ontology.md", document(types=types))
    r = place.draw()
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(place.pictures / "graph.svg", "Ontology v3 drawn from ontology.md: 6 types, 4 relations.",
                            "Not drawn, no type lists it: works_for.")


@pytest.mark.checks("ontology-graph/no-ontology")
def test_no_ontology(place):
    (place.root / "ontology.md").unlink()
    r = place.draw()
    assert (r.rc, r.out, r.err) == (0, b"ontology: no ontology.md; nothing to draw.\n", b"")
    assert not place.home_folder.exists() and place.files() == []


@pytest.mark.checks("ontology-graph/no-draft")
def test_no_draft(place):
    r = place.draw("--draft")
    assert (r.rc, r.out) == (1, b"")
    assert r.err.decode() == ("ontology: no draft to draw; write the whole proposed ontology.md to "
                              f"{posix(place.drafts)}/draft.md first.\n")
    assert not place.home_folder.exists() and place.files() == []


@pytest.mark.checks("ontology-graph/malformed")
def test_malformed(place):
    """The problems `show` gives, with the file's name; an older picture stays."""
    bad = document(version=0, cqs=1)
    for args, file, name, picture in (((), place.root / "ontology.md", "ontology.md", "graph.svg"),
                                      (("--draft",), place.drafts / "draft.md", f"{posix(place.drafts)}/draft.md", "draft.svg")):
        write(file, bad)
        write(place.pictures / picture, "older")
        r = place.draw(*args)
        assert (r.rc, r.out) == (1, b"")
        assert r.err.decode() == (f"ontology: {name} has 2 problems:\n"
                                  "- version: must be a whole number of 1 or more, not 0\n- cqs: must be a list, not 1\n")
        assert (place.pictures / picture).read_bytes() == b"older"


@pytest.mark.checks("ontology-graph/cannot-write")
def test_cannot_write(place):
    """A folder where the picture goes, and a file where its folder goes."""
    picture = place.pictures / "graph.svg"
    picture.mkdir(parents=True)
    r = place.draw()
    assert (r.rc, r.out) == (1, b"") and r.err.decode().startswith(f"ontology: can't write {posix(picture)}: ")
    assert place.files() == ["graph.svg"]
    picture.rmdir()
    place.pictures.rmdir()
    write(place.pictures, "")
    r = place.draw()
    assert (r.rc, r.out) == (1, b"") and r.err.decode().startswith(f"ontology: can't write {posix(picture)}: ")


@pytest.mark.parametrize("args", [
    pytest.param(["x"], id="ontology-graph/usage-argument"),
    pytest.param(["--all"], id="ontology-graph/usage-option"),
    pytest.param(["--draft", "x"], id="ontology-graph/usage-draft-argument"),
])
def test_usage(args, place):
    r = place.draw(*args)
    assert (r.rc, r.out) == (2, b"") and r.err.startswith(b"usage: {wiki} ontology check ")
    assert not place.home_folder.exists() and place.files() == []


@pytest.mark.checks("ontology-graph/git-fails")
def test_git_fails(place, monkeypatch):
    monkeypatch.setattr(sourcelib, "git", lambda *_: (1, ""))
    r = place.draw()
    assert (r.rc, r.out, r.err) == (1, b"", (b"ontology: can't draw: `git rev-parse --absolute-git-dir` failed, "
                                            b"so there is no folder for the picture.\n"))
    assert place.files() == []


@pytest.mark.checks("ontology-graph/linked-worktree")
def test_linked_worktree(place, tmp_path):
    """Its pictures are its own: they go to its part of the main git folder."""
    git(place.root, "add", ".")
    git(place.root, "commit", "-q", "-m", "wiki")
    git(place.root, "worktree", "add", "-q", posix(tmp_path / "linked"))
    main = place.pictures.parent
    place.root = tmp_path / "linked"
    r = place.draw()
    picture = main / "worktrees/linked/wiki-ontology/graph.svg"
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(picture, f"Ontology v3 drawn from ontology.md: {SUMMARY}")
    assert picture.is_file() and place.files() == [] and place.status() == ""


@pytest.mark.checks("ontology-graph/url-encoded")
def test_url_encoded(tmp_path, cli):
    place = Place(tmp_path, cli, "my wikø")
    r = place.draw()
    assert r.rc == 0 and r.out.decode().split("\n")[1] == f"{posix(place.pictures)}/graph.svg"
    assert r.out.decode().split("\n")[2].endswith("/my%20wik%C3%B8/.git/wiki-ontology/graph.svg")
    assert place.files() == ["graph.svg"]


@pytest.mark.checks("ontology-graph/url-git-bash-home")
def test_url_git_bash_home(tmp_path, cli, monkeypatch):
    """HOME as Git Bash spells it, with the wiki below it: the draft's path is
    shown as given, the picture's path and URL are git's."""
    given, real = "/c/Users/x", posix(tmp_path)

    def native(path):
        found = path.replace(given, real)
        if found != path:
            sourcelib._shown.append((found, path))
        return found

    monkeypatch.setattr(sourcelib, "native", native)
    place = Place(tmp_path, cli)
    write(tmp_path / ".cache/wiki-sources/wiki/_ontology/draft.md", document())
    r = cli("ontology", "graph", "--draft", cwd=place.root, env={"HOME": given})
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(place.pictures / "draft.svg", f"Ontology v3 drawn from {given}/.cache/wiki-sources/wiki/"
                            f"_ontology/draft.md: {SUMMARY}", NOTE)
