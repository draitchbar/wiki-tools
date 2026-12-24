"""The shared setup of the codebase tests (test_codebase*.py): a throwaway
repo with a bare "remote", a fake gh first on PATH, and a wiki with
codebase instances. Each test module builds its own copy (`build`) and
replays its own steps on it, so the modules run in parallel (xdist
--dist loadfile).

In-process: git.py's and gh.py's main(argv), loaded from their files as
wiki.py never does (it runs them as subprocesses), with WIKI_PLUGIN_SCRIPTS
set as `wiki.py run` sets it, and HOME, PATH and the working folder set
per call (call_main). Only git and the fake gh run as processes.

The fake gh (B1): on Linux the bash script itself, as `gh`; on Windows,
where Python can't start a bash script, `gh.cmd` beside it runs it with
the test bash. Before anything runs, the build aborts the run unless
shutil.which, the wrappers' own lookup, finds the fake on the story's PATH
(`gh/fake-is-what-the-wrapper-runs` checks the wrappers' own function).

A module's check names are read from its own text: the literal first
arguments of has/chk/eq (`names`)."""

import importlib.util
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from conftest import (
    BASH,
    IS_WIN,
    NO_MAINTENANCE,
    PLUGIN,
    SCRIPTS_P,
    TESTS,
    Story,
    call_main,
    git,
    posix,
    write,
)

CODEBASE = PLUGIN / "sources" / "codebase"


def _load(name):
    spec = importlib.util.spec_from_file_location("cb_" + name, CODEBASE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, {"WIKI_PLUGIN_SCRIPTS": SCRIPTS_P}):
        spec.loader.exec_module(mod)
    return mod


cb_git, cb_gh = _load("git"), _load("gh")
import gitrepo  # noqa: E402  (git.py put its folder on sys.path)


def doc_regex_forms():
    """Every regex form codebase's SOURCE.md documents in its paragraph on
    what the call form refuses, as {code span: git.py argv after the key}:
    a span that is a whole grep call (<sha> -> ref, <run> -> r1), or an
    argument (-e '<regex>' or '<regex>') given to `grep ref`. Pinned through
    the guard (test_call_form) and through git.py (test_codebase_grep)."""
    text = (CODEBASE / "SOURCE.md").read_text(encoding="utf-8")
    para = next(p for p in text.split("\n\n") if p.startswith("**Alternatives and regexes"))
    forms = {}
    for span in re.findall(r"`([^`]+)`", para):
        if re.match(r"i?grep ", span):
            forms[span] = shlex.split(span.replace("<sha>", "ref").replace("<run>", "r1"))
        elif re.match(r"(-e )?'[^'…]+'$", span):
            forms[span] = ["grep", "ref"] + shlex.split(span)
    return forms


def names(module_file):
    return sorted(set(re.findall(r'(?:has|chk|eq)\(\s*"((?:codebase|gh)/[^"]+)"', Path(module_file).read_text())))


def rev(d, ref="HEAD"):
    return subprocess.run(["git", "-C", str(d), "rev-parse", ref], stdout=subprocess.PIPE).stdout.decode().strip()


def _msys_bash():
    """The MSYS bash itself (<git>/usr/bin), not Git's launcher."""
    u = Path(BASH).parent.parent / "usr" / "bin" / "bash.exe"
    return str(u if u.is_file() else BASH)


def fake_gh(fakebin):
    """The fake gh in fakebin; its environment."""
    fakebin.mkdir()
    if IS_WIN:
        shutil.copy(TESTS / "sources/codebase/fake-gh", fakebin / "fake-gh")
        shutil.copy(TESTS / "sources/codebase/gh.cmd", fakebin / "gh.cmd")
        return fakebin / "gh.cmd", {"FAKE_GH_BASH": _msys_bash()}
    shutil.copy(TESTS / "sources/codebase/fake-gh", fakebin / "gh")
    (fakebin / "gh").chmod(0o755)
    return fakebin / "gh", {}


def _same(p):
    return os.path.normcase(os.path.realpath(str(p)))


class Ctx:
    """The repo, the wiki and the calls a module's steps use."""

    def __init__(self, t, run):
        self.t, self.run, self.st = t, run, Story()
        self.fakegh, extra = fake_gh(t / "bin")
        self.path = path = str(t / "bin") + os.pathsep + os.environ.get("PATH", "")
        found = shutil.which("gh", path=path)
        if not found or _same(found) != _same(self.fakegh):
            pytest.exit("ABORT: the fake gh is not first on PATH; refusing to run codebase tests against a real gh.",
                        3)

        self.cb = cb = t / "cb"
        cb.mkdir()
        git(cb, "init", "-q", "--bare", "remote.git")
        git(cb, "init", "-q", "clone")
        self.clone, self.remote = clone, remote = cb / "clone", cb / "remote.git"
        write(clone / "app/src/A.java", "l1\nfoo\nl3\nl4\nl5\nl6\n")
        write(clone / "lib/B.java", "b1\nb2\n")
        git(clone, "add", "-A")
        git(clone, "commit", "-qm", "one")
        git(clone, "remote", "add", "origin", posix(remote))
        git(clone, "push", "-q", "origin", "HEAD:main")
        git(clone, "fetch", "-q", "origin")
        git(clone, "remote", "set-head", "origin", "main")
        self.c1 = rev(clone)
        write(clone / "app/src/A.java", "l0\nl1\nfoo\nl3\nl4\nl5\nl6\n")
        git(clone, "commit", "-qam", "two: insert at top")
        write(clone / "app/src/A.java", "l0\nl1\nFOO\nl3\nl4\nl5\nl6\n")
        git(clone, "commit", "-qam", "three: change foo")
        self.c3 = rev(clone)
        write(clone / "lib/C.java", "c1\n")
        write(clone / "lib/N.txt", "n1\nn2")  # its last line has no newline
        git(clone, "add", "-A")
        git(clone, "commit", "-qm", "four: add C")
        self.c4 = rev(clone)
        git(clone, "mv", "lib/B.java", "lib/B2.java")
        git(clone, "rm", "-q", "lib/C.java")
        git(clone, "commit", "-qm", "five: rename B, delete C")
        write(clone / "app/src/A.java", "l0\nl1\nFOO\nl3\nl4\nl5\nL6\n")
        git(clone, "commit", "-qam", "six: change last line")
        git(clone, "push", "-q", "origin", "HEAD:main")
        git(clone, "fetch", "-q", "origin")
        git(clone, "checkout", "-q", "-b", "local-work")
        write(clone / "lib/local.txt", "local\n")  # uncommitted, unpushed branch
        git(cb, "clone", "-q", posix(remote), "ghclone")
        git(cb / "ghclone", "remote", "set-url", "origin", "https://github.com/acme/widgets.git")
        git(cb, "init", "-q", "cbw")
        self.cbw = cbw = cb / "cbw"
        self.inst = inst = cbw / ".claude/sources/instances"
        self.C, self.CB = C, CB = posix(clone), posix(cb)
        # code and hub give a ref, so a call needn't ask git for the default
        # branch; two has none.
        write(inst / "code.md", "---\nkey: code\ntype: codebase\nroots:\n  - %s\nref: origin/main\n---\n" % C)
        write(inst / "sub.md", "---\nkey: sub\ntype: codebase\nroots:\n  - %s/app\nref: origin/main\n---\n" % C)
        write(inst / "hub.md", "---\nkey: hub\ntype: codebase\nroots:\n  - %s/ghclone\nref: origin/main\n"
              "gh_user: reader\n---\n" % CB)
        # Alternatives: the same repository on two machines; both are here.
        write(inst / "two.md", "---\nkey: two\ntype: codebase\nroots:\n  - %s\n  - %s/ghclone\n---\n" % (C, CB))
        write(inst / "mail.md", "---\nkey: mail\ntype: gmail\nlabels: X\n---\n")
        # HOME is a test folder: the instance cache (pattern files, last-fetch)
        # and a .gitconfig that sends the https GitHub remote of "hub" to the
        # local bare repo and turns git's background maintenance off.
        self.cbhome = cbhome = cb / "home"
        self.cache = cbhome / ".cache/wiki-sources/cbw/code"
        self.cache.mkdir(parents=True)
        write(cbhome / ".gitconfig", NO_MAINTENANCE)
        git(cb, "config", "-f", posix(cbhome / ".gitconfig"), "url.%s.insteadOf" % posix(remote),
            "https://github.com/acme/widgets.git")
        # Git's global and system config: the test home's only, so a
        # developer's own (an insteadOf, a credential helper) can't send a
        # fetch to the network.
        self.env = dict(extra, HOME=posix(cbhome), PATH=path, GIT_CONFIG_GLOBAL=posix(cbhome / ".gitconfig"),
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_SYSTEM=posix(cb / "no-system-config"))
        found = self.wrapper_gh()
        if not found or _same(found) != _same(self.fakegh):
            pytest.exit("ABORT: the wrappers would run %s, not the fake gh." % found, 3)

    def call(self, main, args, extra=None, cwd=None):
        r = call_main(main, [str(a) for a in args], cwd=cwd or self.cbw, env=dict(self.env, **(extra or {})))
        return r.merged.decode("utf-8", "surrogateescape"), r.rc

    def wrapper_gh(self):
        """The gh the wrappers would run here (gitrepo.tool), as a path."""
        got = []
        call_main(lambda _: got.append(gitrepo.tool("gh")) or 0, [], cwd=self.cbw, env=self.env)
        return got[0]

    def cbn(self, *args, extra=None, cwd=None):
        """git.py: (merged output, exit code)."""
        return self.call(cb_git.main, args, extra, cwd)

    def out(self, *args):
        return self.cbn(*args)[0]

    def cbx(self, *args):
        return str(self.cbn(*args)[1])

    def ghn(self, *args, extra=None):
        """gh.py: (merged output, exit code). Its HOME has no .gitconfig,
        whose insteadOf would turn hub's GitHub remote into the local one."""
        home = posix(self.cb / "ghhome")
        return self.call(cb_gh.main, args, dict({"HOME": home, "GIT_CONFIG_GLOBAL": home + "/.gitconfig"},
                                                **(extra or {})))

    def ghx(self, *args):
        return str(self.ghn(*args)[1])

    def has(self, name, text, sub):
        self.st.check(name, sub in text, "%r missing in:\n%s" % (sub, text))

    def chk(self, name, ok, detail=""):
        self.st.check(name, ok, detail)

    def eq(self, name, want, got):
        self.st.eq(name, want, got)


def build(tmp_path_factory, run, name):
    return Ctx(tmp_path_factory.mktemp(name), run)
