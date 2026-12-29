"""wc_repo.py, the code repository the wiki-context server runs in: --repo
against an origin's URL (tables), and find, head and roots on one real
repository, built once: shop, on feat/invoices, with a linked worktree inside
it (detached) and a submodule. The home is a temporary folder."""

import os
from dataclasses import dataclass

import pytest

from conftest import git, posix
from wiki_context_story import wc_git, wc_pages

import wc_repo  # isort: skip  (wiki_context_story puts its folder on sys.path)

URL = "https://user:s3cret@git.example.com/Example/Shop.git"
REMOTE = ("git.example.com", "example", "shop")


def p(id_, *values):
    return pytest.param(*values, id="wc-repo/" + id_)


@dataclass(frozen=True)
class Shop:
    git: str
    base: object  # the folder that holds them all, in no repository
    top: str
    worktree: str
    submodule: str


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    base = tmp_path_factory.mktemp("wcrepo").resolve()
    with pytest.MonkeyPatch.context() as patch:
        for name in ("HOME", "USERPROFILE"):
            patch.setenv(name, str(base))
        top, lib = base / "shop", base / "library"
        for d in (top, lib):
            d.mkdir()
            git(d, "init", "-q")
            git(d, "commit", "-q", "--allow-empty", "-m", "first")
        git(top, "checkout", "-q", "-b", "feat/invoices")
        git(top, "config", "remote.origin.url", URL)
        (top / "web/src").mkdir(parents=True)
        worktree = top / ".worktrees/fix"
        git(top, "worktree", "add", "-q", "--detach", str(worktree))
        git(top, "-c", "protocol.file.allow=always", "submodule", "add", "-q", posix(lib), "libs/lib")
        yield Shop(wc_git.git_path(), base, posix(top), posix(worktree), posix(top / "libs/lib"))


# --- --repo ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,want", [
    p("segments-https", "https://git.example.com/Example/Shop.git", REMOTE),
    p("segments-slash-at-end", " https://git.example.com/example/shop.git/ ", REMOTE),
    p("segments-user-port", "https://u:p@w@git.example.com:8443/example/shop", REMOTE),
    p("segments-ssh", "ssh://git@git.example.com:22/example/shop.GIT", REMOTE),
    p("segments-scp", "git@git.example.com:Example/Shop.git", REMOTE),
    p("segments-scp-absolute", "git.example.com:/example/shop", REMOTE),
    p("segments-percent", "https://git.example.com/my%20project/_git/shop",
      ("git.example.com", "my project", "_git", "shop")),
    p("segments-ipv6", "https://[::1]:8443/shop", ("[::1]", "shop")),
    p("segments-file", "file:///srv/example/shop.git", ("srv", "example", "shop")),
    p("segments-drive", "C:\\repos\\example\\shop", ("c:", "repos", "example", "shop")),
    p("segments-relative", "./example//shop", ("example", "shop")),
    p("segments-git-folder", "/srv/shop/.git", ("srv", "shop")),
    p("segments-only-git", ".git", ()),
    p("segments-slash", "/", ()),
    p("segments-empty", " ", ()),
])
def test_segments(text, want):
    assert wc_repo.segments(text) == want


@pytest.mark.parametrize("wanted,origin,want", [
    p("match-https", "example/shop", "https://u:p@w@git.example.com:8443/a/example/shop.git", True),
    p("match-scp", "example/shop", "git@git.example.com:example/shop.git", True),
    p("match-ssh", "example/shop", "ssh://git@git.example.com:22/Example/Shop", True),
    p("match-case", "Example/SHOP", "https://git.example.com/example/shop", True),
    p("match-path", "example/shop", "C:\\repos\\example\\shop", True),
    p("match-alias", "example/shop", "gh:example/shop", True),
    p("match-host", "git.example.com/example/shop", "git@git.example.com:example/shop.git", True),
    p("match-url", "https://git.example.com/example/shop.git", "git@git.example.com:example/shop.git", True),
    p("match-percent", "my project/_git/shop", "https://git.example.com/org/my%20project/_git/shop", True),
    p("match-name", "shop", "https://git.example.com/example/shop.git", True),
    p("match-longer-name", "example/shop", "https://git.example.com/example/shop-old", False),
    p("match-longer-owner", "example/shop", "https://git.example.com/my-example/shop", False),
    p("match-part-of-owner", "ample/shop", "https://git.example.com/example/shop", False),
    p("match-no-owner", "example/shop", "https://git.example.com/shop", False),
    p("match-no-segments", "/", "https://git.example.com/example/shop", False),
])
def test_matches(wanted, origin, want):
    """By the origin alone: the folder's name doesn't count."""
    assert wc_repo.matches([wanted], wc_repo.Place("/srv/x", "x", wc_repo.segments(origin))) is want


@pytest.mark.parametrize("wanted,want", [
    p("match-folder", ["example/shop"], True),
    p("match-folder-second", ["example/other", "shop"], True),
    p("match-folder-other", ["shop/example"], False),
    p("match-folder-no-segments", ["/"], False),
    p("match-folder-none", [], False),
])
def test_matches_without_origin(wanted, want):
    """The last segment against the folder, which has no owner."""
    assert wc_repo.matches(wanted, wc_repo.Place("/srv/Shop", "Shop", ())) is want


@pytest.mark.parametrize("common,windows,want", [
    p("folder-main", "/srv/Shop/.git", False, "Shop"),
    p("folder-windows", "C:\\srv\\shop\\.git", True, "shop"),
    p("folder-backslash", "/srv/a\\b/.git", False, "a\\b"),
    p("folder-submodule", "/srv/shop/.git/modules/libs/lib", False, "lib"),
    p("folder-bare", "/srv/shop.git", False, "shop"),
    p("folder-named-git", "/srv/shop.git/.git", False, "shop"),
    p("folder-root", "/.git", False, ""),
])
def test_folder_name(common, windows, want):
    assert wc_repo.folder_name(common, windows) == want


# --- find -----------------------------------------------------------------------------

@pytest.mark.parametrize("below,top", [
    p("find-top", "", ""),
    p("find-subfolder", "web/src", ""),
    p("find-worktree", ".worktrees/fix", ".worktrees/fix"),
])
def test_find(shop, below, top):
    """A worktree has its main checkout's name; the password goes nowhere."""
    got = wc_repo.find(shop.git, os.path.join(shop.top, below))
    assert got == wc_repo.Place(posix(os.path.join(shop.top, top)).rstrip("/"), "shop", REMOTE)
    assert "s3cret" not in repr(got)


@pytest.mark.checks("wc-repo/find-submodule")
def test_find_submodule(shop):
    """Its own repository, with its own origin."""
    got = wc_repo.find(shop.git, shop.submodule)
    assert (got.top, got.folder, got.remote[-1]) == (shop.submodule, "lib", "library")


@pytest.mark.checks("wc-repo/find-no-origin")
def test_find_no_origin(shop):
    library = posix(shop.base / "library")
    assert wc_repo.find(shop.git, library) == wc_repo.Place(library, "library", ())


@pytest.mark.checks("wc-repo/find-several-urls")
def test_find_several_urls(shop, tmp_path):
    """The first, which git fetches from, not one added after it."""
    git(tmp_path, "init", "-q")
    with open(tmp_path / ".git/config", "a", encoding="utf-8", newline="\n") as f:
        f.write(f'[remote "origin"]\n\turl = {URL}\n\turl = https://mirror.example.com/copies/other.git\n')
    assert wc_repo.find(shop.git, str(tmp_path)).remote == REMOTE


@pytest.mark.parametrize("below", [p("find-outside", ""), p("find-in-git-folder", "shop/.git")])
def test_find_none(shop, below):
    assert wc_repo.find(shop.git, str(shop.base / below)) is None


@pytest.mark.parametrize("code,said", [p("find-slow", wc_git.TIMED_OUT, "took over 10 s"),
                                       p("find-not-started", wc_git.NOT_STARTED, "could not be started")])
@pytest.mark.parametrize("sub", ["rev-parse", "config"])
def test_find_git_failed(monkeypatch, sub, code, said):
    """An error, not None: nothing says where this is."""
    def answer(argv, data=None):
        return wc_git.Ran(code, b"", b"") if sub in argv else wc_git.Ran(0, b"/srv/shop\n.git\n", b"")
    monkeypatch.setattr(wc_git, "run", answer)
    assert wc_repo.find("git", "/srv/shop") == wc_pages.ToolError(f"git {sub} {said}")


@pytest.mark.checks("wc-repo/find-backslash")
def test_backslash(monkeypatch):
    """A folder's name can hold one on Linux: git's answer stays as it is, and
    the later calls run in that folder."""
    ran = []

    def answer(argv, data=None):
        ran.append(argv[2])
        said = {"rev-parse": b"/srv/a\\b\n.git\n", "worktree": b"worktree /srv/a\\b\n"}
        return wc_git.Ran(0, next((out for sub, out in said.items() if sub in argv), b"\n"), b"")

    monkeypatch.setattr(wc_git, "run", answer)
    place = wc_repo.find("git", "/srv/a\\b")
    wc_repo.head("git", place.top)
    assert wc_repo.roots("git", place, "") == ("/srv/a\\b",)
    assert ran == ["/srv/a\\b"] * 4


# --- head -----------------------------------------------------------------------------

@pytest.mark.checks("wc-repo/head")
def test_head(shop):
    """On a branch and detached, at the same commit."""
    on_branch, detached = wc_repo.head(shop.git, shop.top), wc_repo.head(shop.git, shop.worktree)
    assert on_branch.branch == "feat/invoices" and len(on_branch.sha) == 40
    assert detached == wc_repo.Head("", on_branch.sha)


@pytest.mark.checks("wc-repo/head-tag-named-like-the-branch")
def test_head_tag(shop, tmp_path):
    """The branch's own name, not git's heads/main."""
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    git(tmp_path, "tag", "main")
    assert wc_repo.head(shop.git, str(tmp_path)).branch == "main"


@pytest.mark.checks("wc-repo/head-unborn")
def test_head_unborn(shop, tmp_path):
    git(tmp_path, "init", "-q")
    assert wc_repo.head(shop.git, str(tmp_path)) == wc_repo.Head()


# --- roots ----------------------------------------------------------------------------

@pytest.mark.parametrize("project", [p("roots", ""), p("roots-project-is-top", "{top}"),
                                     p("roots-project-subfolder", "{top}/web")])
def test_roots(shop, project):
    """The worktree, inside the main checkout, comes first; from either one."""
    for top in (shop.top, shop.worktree):
        place = wc_repo.Place(top, "shop", REMOTE)
        assert wc_repo.roots(shop.git, place, project.format(top=shop.top)) == (shop.worktree, shop.top)


@pytest.mark.checks("wc-repo/roots-project-link")
def test_roots_project_link(shop, monkeypatch):
    """The project folder is another spelling of the top: both are roots."""
    real = wc_git.real_path
    monkeypatch.setattr(wc_git, "real_path", lambda path: real(shop.top if path == "/link/to/the/shop" else path))
    got = wc_repo.roots(shop.git, wc_repo.Place(shop.top, "shop", REMOTE), "/link/to/the/shop")
    assert set(got) == {"/link/to/the/shop", shop.top, shop.worktree}


@pytest.mark.checks("wc-repo/roots-submodule")
def test_roots_submodule(shop):
    """git lists the submodule's .git/modules folder; its top is there too."""
    assert shop.submodule in wc_repo.roots(shop.git, wc_repo.Place(shop.submodule, "lib", ()), "")


@pytest.mark.checks("wc-repo/roots-outside")
def test_roots_outside(monkeypatch):
    """No repository: the project folder alone, and no process."""
    monkeypatch.setattr(wc_git, "run", None)
    assert wc_repo.roots("git", None, "C:\\notes") == ("C:\\notes",)
    assert wc_repo.roots("git", None, "") == ()
