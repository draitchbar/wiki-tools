"""cloud_update.py, the SessionStart hook that fast-forwards the wiki-tools
clone a cloud session's plugin runs from (cloud/SETUP.md, "Keeping the
plugin current"; docs/adr.md, 19). A local bare repository stands in for
GitHub, and a clone of it, on main, for the setup script's /opt/wiki-tools;
the hook runs for the clone's plugins/wiki. Every case in-process, through
`wiki.main(["hook", "cloud-update"])` with the module's plugin folder set
to the clone's (docs/adr.md, 6); the process boundary in a few cases:
`wiki.py hook cloud-update` started from the clone (the update replacing
the running files, the fetch timeout) and the cloud-update.sh shim."""

import ast
import json
import os
import shutil
import subprocess
import sys
import time

import cloud_update
import pytest
import wiki

from conftest import PLUGIN, SCRIPTS, call_main, copytree, git, posix, write

REMOTE = {"CLAUDE_CODE_REMOTE": "true"}
# The clone's scripts: the hook as hooks.json starts it, and the old shim.
FILES = {n: (SCRIPTS / n).read_bytes() for n in ("wiki.py", "cloud_update.py", "cloud-update.sh", "py-run.sh")}
FAILED = "wiki plugin: update check failed; this session runs %s\n"


def head(repo, ref="HEAD"):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", ref], stdout=subprocess.PIPE,
                          check=True).stdout.decode().strip()


def commit(work, files, msg, push=True):
    for name, text in files.items():
        write(work / name, text)
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", msg)
    if push:
        git(work, "push", "-q", "origin", "main")
    return head(work)


@pytest.fixture(scope="module")
def cu_template(tmp_path_factory):
    """upstream work tree, its bare origin, and the setup script's clone of
    it (on main), built once per module; `cu` copies it for each test."""
    t = tmp_path_factory.mktemp("cu")
    bare, work, clone = (t / n for n in ("origin.git", "work", "clone"))
    git(t, "init", "-q", "--bare", "-b", "main", posix(bare))
    git(t, "clone", "-q", posix(bare), posix(work))
    # No line-ending conversion in the clone, whatever git config the
    # machine has (the hook drops the tests' core.autocrlf=false).
    files = {"plugins/wiki/scripts/" + n: b for n, b in FILES.items()}
    first = commit(work, dict(files, **{
        ".gitattributes": "* -text\n",
        "plugins/wiki/.claude-plugin/plugin.json": '{"name": "wiki"}\n',
        "plugins/wiki/git-hooks-off/README": (PLUGIN / "git-hooks-off/README").read_bytes(),
        "plugins/wiki/schema/a.md": "old a\n",
        "plugins/wiki/sources/old/SOURCE.md": "a type removed upstream later\n",
        "README.md": "not the plugin\n"}), "first")
    git(t, "clone", "-q", posix(bare), posix(clone))
    return t, first


@pytest.fixture
def cu(cu_template, tmp_path):
    """A fresh copy of the template in tmp_path/cu; root is the clone's
    plugins/wiki. The clones' origin is an absolute path, so their config
    is pointed at the copy's origin.git."""
    t, first = cu_template
    d = copytree(t, tmp_path / "cu")
    for repo in ("work", "clone"):
        cfg = d / repo / ".git" / "config"
        text = cfg.read_text(encoding="utf-8")
        assert posix(t / "origin.git") in text
        cfg.write_text(text.replace(posix(t / "origin.git"), posix(d / "origin.git")), encoding="utf-8")
    return {"bare": d / "origin.git", "work": d / "work", "clone": d / "clone",
            "root": d / "clone" / "plugins" / "wiki", "first": first}


@pytest.fixture
def hook(cu, monkeypatch):
    """hook(env=REMOTE, root=None, cwd=None): the hook in-process for the
    plugin folder root (the clone's): its stdout; exit 0 and no stderr."""
    def _hook(env=REMOTE, root=None, cwd=None):
        monkeypatch.setattr(cloud_update, "PLUGIN", str(root or cu["root"]))
        r = call_main(wiki.main, ["hook", "cloud-update"], cwd=cwd, env=env)
        assert r.rc == 0 and r.err == b"", r
        return r.out.decode()
    return _hook


def hook_process(run, cu, entry="wiki.py", env=REMOTE):
    """The hook as a process from the clone: `wiki.py hook cloud-update`
    with this Python, or the cloud-update.sh shim; its merged output."""
    scripts = posix(cu["root"] / "scripts")
    if entry == "wiki.py":
        argv = [sys.executable, "-I", "-S", "-X", "utf8", scripts + "/wiki.py", "hook", "cloud-update"]
    else:
        argv = ["bash", scripts + "/cloud-update.sh"]
    r = run(argv, env=env, merged=True)
    assert r.rc == 0, r
    return r.merged.decode()


def new_commit(cu):
    git(cu["work"], "rm", "-q", "plugins/wiki/sources/old/SOURCE.md")
    return commit(cu["work"], {"plugins/wiki/schema/a.md": "new a\n", "plugins/wiki/new.md": "added\n"},
                  "second")


def unchanged(cu):
    assert head(cu["clone"]) == cu["first"]
    assert (cu["root"] / "schema/a.md").read_text() == "old a\n"
    assert not (cu["root"] / "new.md").exists()


@pytest.mark.checks("cloud-update/updates")
def test_updates(hook, cu):
    new = new_commit(cu)
    assert hook() == "wiki plugin updated %s -> %s\n" % (cu["first"][:7], new[:7])
    root = cu["root"]
    assert (root / "schema/a.md").read_text() == "new a\n"
    assert (root / "new.md").read_text() == "added\n"
    # git removes what the commit dropped: a removed source type goes.
    assert not (root / "sources").exists()
    assert head(cu["clone"]) == new
    sym = subprocess.run(["git", "-C", str(cu["clone"]), "symbolic-ref", "-q", "HEAD"],
                         stdout=subprocess.PIPE).stdout.decode().strip()
    assert sym == "refs/heads/main"
    # Current now: a second start says nothing.
    assert hook() == ""


@pytest.mark.parametrize("entry,size", [
    pytest.param("wiki.py", "larger", id="cloud-update/self-overwrite-larger"),
    pytest.param("wiki.py", "smaller", id="cloud-update/self-overwrite-smaller"),
    pytest.param("shim", "larger", id="cloud-update/shim-self-overwrite-larger"),
    pytest.param("shim", "smaller", id="cloud-update/shim-self-overwrite-smaller"),
])
def test_self_overwrite(run, cu, entry, size):
    """The merge replaces the running files (wiki.py, cloud_update.py, the
    shim); Python has read its own before, bash has parsed the shim's
    function, so neither a larger nor a smaller new version changes this
    run."""
    bad = {"wiki.py": b"print('BAD')\n", "cloud_update.py": b"print('BAD')\n",
           "cloud-update.sh": b"#!/bin/sh\necho BAD\n"}
    if size == "larger":
        bad = {n: b * 2000 + FILES[n] for n, b in bad.items()}
    new = commit(cu["work"], {"plugins/wiki/scripts/" + n: b for n, b in bad.items()}, "new scripts")
    assert hook_process(run, cu, entry) == "wiki plugin updated %s -> %s\n" % (cu["first"][:7], new[:7])
    for n, b in bad.items():
        assert (cu["root"] / "scripts" / n).read_bytes() == b


@pytest.mark.checks("cloud-update/current")
def test_current(hook, cu):
    assert hook() == ""
    unchanged(cu)


@pytest.mark.parametrize("env", [
    pytest.param({}, id="cloud-update/not-remote"),
    pytest.param({"CLAUDE_CODE_REMOTE": "false"}, id="cloud-update/remote-false"),
])
def test_not_remote(hook, cu, env):
    new_commit(cu)
    assert hook(env) == ""
    unchanged(cu)


@pytest.mark.checks("cloud-update/shim-not-remote")
def test_shim_not_remote(run, cu):
    """Outside a cloud session the shim starts nothing (a clone that would
    update stays)."""
    new_commit(cu)
    assert hook_process(run, cu, "shim", env={}) == ""
    unchanged(cu)


@pytest.mark.checks("cloud-update/shim-no-python")
def test_shim_no_python(run, cu, tmp_path):
    """The shim without Python: silent, exit 0, the clone left alone."""
    for c in ("python", "python3", "py"):
        write(tmp_path / "bin" / c, "#!/bin/sh\nexit 1\n").chmod(0o755)
    env = dict(REMOTE, CLAUDE_PLUGIN_DATA=posix(tmp_path / "data"), CLAUDE_CONFIG_DIR=posix(tmp_path / "cfg"),
               PATH=str(tmp_path / "bin") + os.pathsep + os.environ.get("PATH", ""))
    new_commit(cu)
    assert hook_process(run, cu, "shim", env=env) == ""
    unchanged(cu)


@pytest.mark.checks("cloud-update/pinned-detached")
def test_pinned(hook, cu):
    """A detached clone (a commit checked out) is left alone."""
    git(cu["clone"], "checkout", "-q", "--detach")
    new_commit(cu)
    assert hook() == ""
    unchanged(cu)


@pytest.mark.checks("cloud-update/main-only")
def test_main_only(hook, cu):
    """main is the only branch followed: a clone on another branch, even
    one origin has with newer commits, is left alone."""
    git(cu["clone"], "checkout", "-q", "-b", "other")
    commit(cu["clone"], {"plugins/wiki/schema/a.md": "other a\n"}, "on other")
    git(cu["clone"], "push", "-q", "origin", "other")
    git(cu["clone"], "reset", "-q", "--hard", cu["first"])
    new_commit(cu)
    assert hook() == ""
    unchanged(cu)


@pytest.mark.checks("cloud-update/not-a-clone")
def test_not_a_clone(hook, cu, tmp_path):
    """A plugin folder that isn't plugins/wiki of a git clone (an installed
    copy, a plugin directory elsewhere): nothing."""
    root = tmp_path / "copy" / "plugins" / "wiki"
    shutil.copytree(cu["root"], root)
    new_commit(cu)
    assert hook(root=root) == ""
    assert (root / "schema/a.md").read_text() == "old a\n"


@pytest.mark.checks("cloud-update/not-at-plugins-wiki")
def test_not_at_plugins_wiki(hook, cu, tmp_path):
    """A clone whose plugin folder is somewhere else in it: nothing."""
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", posix(cu["bare"]), posix(other))
    root = other / "vendor" / "plugins" / "wiki"
    shutil.copytree(cu["root"], root)
    new_commit(cu)
    assert hook(root=root) == ""
    assert head(other) == cu["first"]


@pytest.mark.parametrize("env,out", [
    pytest.param(REMOTE, "wiki plugin: this environment copies the plugin, so it can't update; "
                 "see the setup script in cloud/SETUP.md\n", id="cloud-update/old-style-copy"),
    pytest.param({}, "", id="cloud-update/old-style-copy-not-remote"),
])
def test_old_style_copy(hook, cu, tmp_path, env, out):
    """An environment made with the first setup script (a copy of the
    plugin with .wiki-tools-ref, beside its clone): a hint, nothing else."""
    root = tmp_path / "wiki-plugin"
    shutil.copytree(cu["root"], root)
    write(root / ".wiki-tools-ref", cu["first"] + "\n")
    write(root / ".wiki-tools-setup", "clone=%s\nkind=branch\n" % posix(cu["clone"]))
    new_commit(cu)
    assert hook(env, root=root) == out
    assert (root / "schema/a.md").read_text() == "old a\n"
    unchanged(cu)


@pytest.mark.checks("cloud-update/fetch-fails")
def test_fetch_fails(hook, cu, tmp_path):
    git(cu["clone"], "remote", "set-url", "origin", posix(tmp_path / "gone.git"))
    assert hook() == FAILED % cu["first"][:7]
    unchanged(cu)


@pytest.mark.checks("cloud-update/diverged")
def test_diverged(hook, cu):
    """A clone with a commit of its own can't fast-forward: it says so and
    leaves the clone's files."""
    mine = commit(cu["clone"], {"plugins/wiki/schema/a.md": "local a\n"}, "local", push=False)
    new_commit(cu)
    assert hook() == FAILED % mine[:7]
    assert head(cu["clone"]) == mine
    assert (cu["root"] / "schema/a.md").read_text() == "local a\n"
    assert not (cu["root"] / "new.md").exists()


@pytest.mark.checks("cloud-update/clone-unreadable")
def test_clone_unreadable(hook, cu):
    """git can't read the clone (as with dubious ownership): not a silent
    no-op, the check failed."""
    write(cu["clone"] / ".git/HEAD", "not a ref\n")
    new_commit(cu)
    assert hook() == FAILED % "an unreadable clone"


@pytest.mark.checks("cloud-update/no-git")
def test_no_git(hook, tmp_path):
    """git can't be started at all: the check failed, exit 0."""
    assert hook(dict(REMOTE, PATH=str(tmp_path))) == FAILED % "an unreadable clone"


@pytest.mark.checks("cloud-update/internal-error")
def test_internal_error(hook, monkeypatch):
    """Anything else going wrong: silent, exit 0 (fails open)."""
    def boom(root):
        raise RuntimeError("x")
    monkeypatch.setattr(cloud_update, "update", boom)
    assert hook() == ""


@pytest.mark.checks("cloud-update/import-fails")
def test_import_fails(monkeypatch):
    """cloud_update.py can't be imported (a broken update): silent, exit 0."""
    monkeypatch.setitem(sys.modules, "cloud_update", None)
    r = call_main(wiki.main, ["hook", "cloud-update"], env=REMOTE)
    assert (r.rc, r.out, r.err) == (0, b"", b"")


@pytest.mark.checks("cloud-update/usage-extra")
def test_usage_extra(hook, cu):
    """An extra argument: silent, exit 0, nothing done (a SessionStart hook
    never fails)."""
    assert hook() == ""  # the module's plugin folder is the clone's from here
    new_commit(cu)
    r = call_main(wiki.main, ["hook", "cloud-update", "x"], env=REMOTE)
    assert (r.rc, r.out, r.err) == (0, b"", b"")
    unchanged(cu)


class _HangingFetch:
    """A Popen stand-in for the fetch (the real Popen for the other git
    calls, which subprocess.run makes through it): never ends by itself;
    terminate() ends it unless `stubborn`, then only kill() does. Records
    the calls."""
    calls: list = []
    stubborn = False
    real = subprocess.Popen

    def __new__(cls, argv, **kw):
        if "fetch" not in argv:
            return cls.real(argv, **kw)
        return super().__new__(cls)

    def __init__(self, argv, **kw):
        self.done = False

    def wait(self, timeout=None):
        self.calls.append(("wait", timeout))
        if not self.done:
            raise subprocess.TimeoutExpired("git", timeout)
        return -15

    def terminate(self):
        self.calls.append(("terminate",))
        self.done = not self.stubborn

    def kill(self):
        self.calls.append(("kill",))
        self.done = True


@pytest.mark.parametrize("stubborn,want", [
    pytest.param(False, [("wait", 15), ("terminate",), ("wait", 2)], id="cloud-update/timeout-terminates"),
    pytest.param(True, [("wait", 15), ("terminate",), ("wait", 2), ("kill",), ("wait", None)],
                 id="cloud-update/timeout-kills-lingering"),
])
def test_timeout_terminate_first(hook, cu, monkeypatch, stubborn, want):
    """A fetch past the limit gets SIGTERM first (git can remove its locks),
    SIGKILL only if it is still there 2 s later; the check failed."""
    monkeypatch.setattr(_HangingFetch, "calls", [])
    monkeypatch.setattr(_HangingFetch, "stubborn", stubborn)
    monkeypatch.setattr(cloud_update.subprocess, "Popen", _HangingFetch)
    new_commit(cu)
    assert hook() == FAILED % cu["first"][:7]
    assert _HangingFetch.calls == want
    unchanged(cu)


@pytest.mark.checks("cloud-update/no-git-hooks")
def test_no_git_hooks(hook, cu, tmp_path):
    """The clone's own hooks never run (core.hooksPath is the empty folder)."""
    mark = tmp_path / "hook-ran"
    for h in ("post-merge", "post-checkout", "reference-transaction"):
        write(cu["clone"] / ".git/hooks" / h, "#!/bin/sh\necho x > '%s'\n" % posix(mark))
        (cu["clone"] / ".git/hooks" / h).chmod(0o755)
    new_commit(cu)
    assert hook().startswith("wiki plugin updated ")
    assert not mark.exists()


@pytest.mark.e2e_only("a real 15 s wait; the timeout's steps are test_timeout_terminate_first's, in-process")
@pytest.mark.checks("cloud-update/fetch-timeout")
def test_fetch_timeout(run, cu):
    """A fetch that hangs is stopped after about 15 s; the session goes on.
    At the process boundary: the hook process itself ends."""
    git(cu["clone"], "remote", "set-url", "origin", "ssh://example.invalid/x.git")
    # Hangs a little longer than the limit, so no long-lived leftover
    # process holds the test folder (Windows).
    git(cu["clone"], "config", "core.sshCommand", "sleep 20;:")
    git(cu["clone"], "config", "ssh.variant", "simple")
    t = time.monotonic()
    out = hook_process(run, cu)
    took = time.monotonic() - t
    assert out == FAILED % cu["first"][:7]
    assert 10 < took < 19, took


# --- the cleaned git environment ------------------------------------------

@pytest.mark.checks("cloud-update/env-config-global")
def test_env_config_global(hook, cu, tmp_path):
    """An inherited GIT_CONFIG_GLOBAL can't redirect the fetch."""
    g = write(tmp_path / "gitconfig", "[url \"%s\"]\n\tinsteadOf = %s\n"
              % (posix(tmp_path / "elsewhere.git"), posix(cu["bare"])))
    new = new_commit(cu)
    out = hook(dict(REMOTE, GIT_CONFIG_GLOBAL=posix(g)))
    assert out == "wiki plugin updated %s -> %s\n" % (cu["first"][:7], new[:7])


@pytest.mark.checks("cloud-update/env-config-count")
def test_env_config_count(hook, cu, tmp_path):
    """Config from GIT_CONFIG_COUNT/KEY/VALUE doesn't apply: an fsmonitor
    command never runs."""
    mark = tmp_path / "fsmonitor-ran"
    script = write(tmp_path / "fsmon.sh", "#!/bin/sh\necho x > '%s'\n" % posix(mark))
    script.chmod(0o755)
    new_commit(cu)
    env = dict(REMOTE, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_1="core.fsmonitor",
               GIT_CONFIG_VALUE_1=posix(script))
    assert hook(env).startswith("wiki plugin updated ")
    assert not mark.exists()


@pytest.mark.checks("cloud-update/env-git-dir")
def test_env_git_dir(hook, cu, tmp_path):
    """Inherited GIT_DIR/GIT_WORK_TREE, run from another repo: that repo is
    untouched, the clone is updated."""
    other = tmp_path / "other"
    git(tmp_path, "init", "-q", posix(other))
    write(other / "f.txt", "mine\n")
    git(other, "add", "f.txt")
    git(other, "commit", "-q", "-m", "other")
    before = head(other)
    new = new_commit(cu)
    env = dict(REMOTE, GIT_DIR=posix(other / ".git"), GIT_WORK_TREE=posix(other))
    assert hook(env, cwd=str(other)).startswith("wiki plugin updated ")
    assert head(other) == before and (other / "f.txt").read_text() == "mine\n"
    assert head(cu["clone"]) == new


@pytest.mark.checks("cloud-update/env-kept")
def test_env_kept(monkeypatch):
    """Git's environment: every GIT_* dropped but the proxy's CA, no prompt,
    no replace objects; the rest kept."""
    monkeypatch.setenv("GIT_DIR", "x")
    monkeypatch.setenv("GIT_SSL_CAINFO", "ca.pem")
    monkeypatch.setenv("GIT_SSL_CAPATH", "ca")
    monkeypatch.setenv("WIKI_TEST_OTHER", "kept")
    env = cloud_update._git_env()
    assert sorted(k for k in env if k.startswith("GIT_")) == [
        "GIT_NO_REPLACE_OBJECTS", "GIT_SSL_CAINFO", "GIT_SSL_CAPATH", "GIT_TERMINAL_PROMPT"]
    assert (env["GIT_SSL_CAINFO"], env["GIT_TERMINAL_PROMPT"], env["GIT_NO_REPLACE_OBJECTS"]) == ("ca.pem", "0", "1")
    assert env["WIKI_TEST_OTHER"] == "kept"


@pytest.mark.checks("cloud-update/standalone")
def test_standalone():
    """Everything is imported before the merge may replace the files: the
    module imports only the standard library, at its top."""
    tree = ast.parse(FILES["cloud_update.py"].decode())
    imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    names = {a.name if isinstance(n, ast.Import) else n.module for n in imports for a in n.names}
    assert names == {"__future__", "os", "subprocess", "sys"}
    assert all(n in tree.body for n in imports)


# --- hooks.json -----------------------------------------------------------

@pytest.mark.checks("hooks-json/cloud-update-first")
def test_hooks_json_cloud_update_first():
    """The update runs first, at startup and resume (a resumed session in a
    fresh container starts from the snapshot), not on /clear or compaction,
    with a timeout; the schema and the sync status keep their groups."""
    groups = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"]
    first = groups[0]
    assert first.get("matcher") == "startup|resume"
    assert len(first["hooks"]) == 1
    hook = first["hooks"][0]
    assert hook["command"].endswith('/scripts/wiki.py" hook cloud-update')
    assert hook["powershell"].endswith('/scripts/wiki.py" hook cloud-update')
    assert 15 < hook["timeout"] <= 60
    assert "onFailure" not in hook
    later = [h[k] for g in groups[1:] for h in g["hooks"] for k in ("command", "powershell")]
    assert not any("cloud-update" in c for c in later)
    assert sum(" hook session-start wiki-" in c for c in later) == 4
    assert sum(c.endswith(" hook session-start status") for c in later) == 2
