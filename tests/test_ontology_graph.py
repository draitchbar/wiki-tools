"""`ontology graph`: which file it draws, where the picture goes, what it
prints and when it leaves things alone. The layout and the SVG themselves:
test_ontology_graph_model.py."""

import json
from pathlib import Path

import pytest
import sourcelib

from conftest import TESTS, copytree, git, home_env, posix, recorded, write

WIKI = TESTS / "ontology-wiki"
TEXT = (WIKI / "ontology.md").read_text(encoding="utf-8")
DATA = json.loads(TEXT.split("```json\n")[1].split("```")[0])
SUMMARY = "6 types, 5 relations."


def document(**changes):
    return "# Ontology\n\n```json\n%s\n```\n" % json.dumps({**DATA, **changes})


class Place:
    """A wiki, its cache folder and the command run in it."""

    def __init__(self, tmp_path, cli, name="wiki"):
        self.root = copytree(WIKI, tmp_path / name)
        git(self.root, "init", "-q")
        self.home_folder = tmp_path / "home"
        self.folder = self.home_folder / ".cache/wiki-sources" / name / "_ontology"
        self.cli = cli

    def draw(self, *args):
        return self.cli("ontology", "graph", *args, cwd=self.root, env=home_env(posix(self.home_folder)))

    def draft(self, text):
        return write(self.folder / "draft.md", text)

    def files(self):
        return sorted(p.name for p in self.folder.iterdir()) if self.folder.is_dir() else []


@pytest.fixture
def place(tmp_path, cli):
    return Place(tmp_path, cli)


def printed(picture, summary, *more):
    return "\n".join([summary, posix(picture), picture.as_uri(), *more, ""]).encode()


@pytest.mark.boundary("ontology-graph/call-form", "a command that writes a file outside the wiki, and prints its URL")
def test_graph(place, request):
    before = sorted(place.root.rglob("*"))
    r = place.draw()
    picture = place.folder / "graph.svg"
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(picture, f"Ontology v3 drawn from ontology.md: {SUMMARY}")
    recorded(request, TESTS / "fixtures/ontology/graph.svg", picture.read_bytes().decode("utf-8"))
    assert place.files() == ["graph.svg"] and sorted(place.root.rglob("*")) == before


@pytest.mark.checks("ontology-graph/draft")
def test_draft(place):
    draft = place.draft("\ufeff" + document(version=4).replace("\n", "\r\n"))
    (place.root / "ontology.md").unlink()
    r = place.draw("--draft")
    picture = place.folder / "draft.svg"
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(picture, f"Ontology v4 drawn from {posix(draft)}: {SUMMARY}")
    assert ">Ontology v4, draft</text>" in picture.read_text(encoding="utf-8")
    assert place.files() == ["draft.md", "draft.svg"]


@pytest.mark.checks("ontology-graph/pictures-apart")
def test_pictures_apart(place):
    """Drawn again: the same bytes, the other picture untouched."""
    place.draft(document(version=4))
    assert place.draw().rc == place.draw("--draft").rc == 0
    before = {n: (place.folder / n).read_bytes() for n in ("graph.svg", "draft.svg")}
    write(place.folder / "draft.svg", "other")
    assert place.draw().rc == 0
    assert (place.folder / "graph.svg").read_bytes() == before["graph.svg"]
    assert (place.folder / "draft.svg").read_bytes() == b"other"
    write(place.folder / "graph.svg", "other")
    assert place.draw("--draft").rc == 0
    assert (place.folder / "draft.svg").read_bytes() == before["draft.svg"]
    assert (place.folder / "graph.svg").read_bytes() == b"other"


@pytest.mark.checks("ontology-graph/unlisted-relation")
def test_unlisted_relation(place):
    types = {**DATA["types"], "person": {**DATA["types"]["person"], "optional": []}}
    write(place.root / "ontology.md", document(types=types))
    r = place.draw()
    assert (r.rc, r.err) == (0, b"")
    assert r.out == printed(place.folder / "graph.svg", "Ontology v3 drawn from ontology.md: 6 types, 4 relations.",
                            "Not drawn, no type lists it: works_for.")


@pytest.mark.checks("ontology-graph/no-ontology")
def test_no_ontology(place):
    (place.root / "ontology.md").unlink()
    r = place.draw()
    assert (r.rc, r.out, r.err) == (0, b"ontology: no ontology.md; nothing to draw.\n", b"")
    assert not place.home_folder.exists()


@pytest.mark.checks("ontology-graph/no-draft")
def test_no_draft(place):
    r = place.draw("--draft")
    assert (r.rc, r.out) == (1, b"")
    assert r.err.decode() == ("ontology: no draft to draw; write the whole proposed ontology.md to "
                              f"{posix(place.folder)}/draft.md first.\n")
    assert not place.home_folder.exists()


@pytest.mark.checks("ontology-graph/malformed")
def test_malformed(place):
    """The problems `show` gives, with the file's name; an older picture stays."""
    bad = document(version=0, cqs=1)
    for args, file, name, picture in (((), place.root / "ontology.md", "ontology.md", "graph.svg"),
                                      (("--draft",), place.folder / "draft.md", f"{posix(place.folder)}/draft.md", "draft.svg")):
        write(file, bad)
        write(place.folder / picture, "older")
        r = place.draw(*args)
        assert (r.rc, r.out) == (1, b"")
        assert r.err.decode() == (f"ontology: {name} has 2 problems:\n"
                                  "- version: must be a whole number of 1 or more, not 0\n- cqs: must be a list, not 1\n")
        assert (place.folder / picture).read_bytes() == b"older"


@pytest.mark.checks("ontology-graph/cannot-write")
def test_cannot_write(place):
    """A folder where the picture goes, and a file where its folder goes."""
    picture = place.folder / "graph.svg"
    picture.mkdir(parents=True)
    r = place.draw()
    assert (r.rc, r.out) == (1, b"") and r.err.decode().startswith(f"ontology: can't write {posix(picture)}: ")
    assert place.files() == ["graph.svg"]
    picture.rmdir()
    place.folder.rmdir()
    write(place.folder, "")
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
    assert not place.home_folder.exists()


@pytest.mark.checks("ontology-graph/url-encoded")
def test_url_encoded(tmp_path, cli):
    place = Place(tmp_path, cli, "my wikø")
    r = place.draw()
    assert r.rc == 0 and r.out.decode().split("\n")[1] == f"{posix(place.folder)}/graph.svg"
    assert r.out.decode().split("\n")[2].endswith("/home/.cache/wiki-sources/my%20wik%C3%B8/_ontology/graph.svg")
    assert (place.folder / "graph.svg").is_file()


@pytest.mark.checks("ontology-graph/url-git-bash-home")
def test_url_git_bash_home(tmp_path, cli, monkeypatch):
    """HOME as Git Bash spells it: the path is shown as given, the URL is
    that of the real file."""
    given, real = "/c/Users/x", posix(tmp_path / "home")

    def native(path):
        found = path.replace(given, real)
        if found != path:
            sourcelib._shown.append((found, path))
        return found

    monkeypatch.setattr(sourcelib, "native", native)
    place = Place(tmp_path, cli)
    r = cli("ontology", "graph", cwd=place.root, env={"HOME": given})
    assert r.rc == 0
    assert r.out.decode().split("\n")[1:] == [f"{given}/.cache/wiki-sources/wiki/_ontology/graph.svg",
                                              Path(place.folder / "graph.svg").as_uri(), ""]
