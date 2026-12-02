"""preflight.py, the start commands' checks, in-process (docs/adr.md, 6):
each static check failing, the probe's argv built from the client's
table (V2), when a start is probed, and each probe outcome, with fake
homes (CLAUDE_CONFIG_DIR, COPILOT_HOME) and an injected client runner
that plays the client and its hook; never a real client. The guard's
self-test runs the real guard (wiki.py hook guard) with the test's
Python. The start functions and the fake client across the process
boundary: test_preflight_e2e.py."""

import json
import os
import re
import shutil
import sys

import preflight
import pytest

from conftest import IS_WIN, PLUGIN, PLUGIN_P, TESTS, call_main, git, posix, write

FAKES = posix(TESTS / "fakes" / "clients")
REPO = posix(PLUGIN.parent.parent)
NONCE = re.compile(r"guard-canary ([0-9a-f]{16})\Z")


class Homes:
    """A wiki and both clients' homes, set up so every static check passes."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.wiki = tmp / "wiki"
        self.wiki.mkdir()
        git(self.wiki, "init", "-q")
        self.claude = tmp / "claude"
        self.copilot = tmp / "copilot"
        self.data = self.claude / "plugins" / "data" / "wiki-wiki-tools"
        self.settings({"enabledPlugins": {"wiki@wiki-tools": True}})
        self.json(self.claude / "plugins" / "known_marketplaces.json",
                  {"wiki-tools": {"source": {"source": "directory", "path": REPO}}})
        self.config({"trustedFolders": [posix(self.wiki)]})
        self.json(self.copilot / "settings.json",
                  {"extraKnownMarketplaces": {"wiki-tools": {"source": {"source": "directory", "path": REPO}}}})
        self.env = {"CLAUDE_CONFIG_DIR": posix(self.claude), "COPILOT_HOME": posix(self.copilot),
                    "HOME": posix(tmp / "home"), "USERPROFILE": posix(tmp / "home"),
                    "PATH": FAKES + os.pathsep + os.environ.get("PATH", ""),
                    # Switches a developer's environment may carry.
                    "COPILOT_ALLOW_ALL": None, "CLAUDE_CODE_SIMPLE": None, "CLAUDE_CODE_SAFE_MODE": None,
                    "WIKI_PREFLIGHT_HANDOFF": None}

    @staticmethod
    def json(path, data):
        write(path, json.dumps(data))

    def settings(self, data, name="settings.json"):
        self.json(self.wiki / ".claude" / name, data)

    def config(self, data):
        """Copilot's config.json, with its // comment lines."""
        write(self.copilot / "config.json", "// User settings belong in settings.json.\n// Managed.\n"
              + json.dumps(data, indent=2) + "\n")


class Runner:
    """The injected client runner: plays the client per mode and records
    each call (argv, env, cwd, timeout)."""

    def __init__(self, homes, mode="honour"):
        self.homes, self.mode, self.calls = homes, mode, []

    def __call__(self, argv, env, cwd, timeout):
        self.calls.append((list(argv), dict(env), cwd, timeout))
        assert os.path.isdir(env["WIKI_CANARY_DIR"])
        mode = self.mode
        if mode == "crash-once":
            mode = "crash" if len(self.calls) == 1 else "honour"
        m = NONCE.search(argv[argv.index("-p") + 1])
        nonce = m.group(1) if m else None
        if mode == "crash":
            return 3, "boom"
        if mode == "timeout":
            return None, ""
        if nonce is None or mode == "silent":
            return 0, "OK"
        if mode in ("honour", "ignore", "say-ran"):
            # The guard's record (guard.record_canary), in the client's data folder.
            self.homes.data.mkdir(parents=True, exist_ok=True)
            with open(self.homes.data / "canary.log", "a", encoding="utf-8") as f:
                f.write(nonce + "\n")
        if mode in ("ignore", "none"):
            # wiki.py guard-canary's marker, where a model's shell can write it.
            write(os.path.join(env["WIKI_CANARY_DIR"], "canary-ran-" + nonce), "ran\n")
        if mode in ("ignore", "none", "say-ran"):
            return 0, "no guard ran in this session\n"
        return 0, "wiki guard: guard canary: the guard ran and refused this call"


@pytest.fixture
def h(tmp_path, monkeypatch, tmp_path_factory):
    monkeypatch.setattr(preflight, "hook_python", lambda: [sys.executable])
    monkeypatch.setattr(preflight, "tty", lambda: True)
    # Every canary folder the probe reads, writes or cleans is in the test's
    # temp folders, never a real client's.
    base = os.path.realpath(tmp_path_factory.getbasetemp())
    real = preflight.canary_dirs

    def in_tmp(env):
        dirs = real(env)
        # (WIKI_CANARY_DIR is the probe's own new folder in the system temp folder.)
        assert all(os.path.realpath(d).startswith(base) for d in dirs if d != env.get("WIKI_CANARY_DIR")), dirs
        return dirs
    monkeypatch.setattr(preflight, "canary_dirs", in_tmp)
    return Homes(tmp_path)


def pf(h, *argv, runner=None, env=None, cwd=None):
    return call_main(lambda a: preflight.main(a, runner), list(argv), cwd=cwd or h.wiki,
                     env=dict(h.env, **(env or {})))


def lines(r):
    return [x for x in r.err.decode("utf-8").splitlines() if not x.startswith(("wiki preflight: client:",
                                                                                  "wiki preflight: live deny"))]


def failed(r, check):
    """The failure lines of one check, each in the format with a fix."""
    got = [x for x in lines(r) if x.startswith("wiki preflight: %s: " % check)]
    assert all("; fix: " in x for x in got), got
    return got


# --- passes ----------------------------------------------------------------------

@pytest.mark.parametrize("client", ["claude", "copilot"])
def test_interactive_pass(client, h):
    """An interactive start with default approvals: static checks only, no
    probe; nothing on stdout."""
    run = Runner(h)
    r = pf(h, client, runner=run)
    assert (r.rc, r.out) == (0, b""), r
    assert lines(r) == ["wiki preflight: passed (static checks; an interactive start)"]
    assert run.calls == []


@pytest.mark.parametrize("client,args", [
    pytest.param("claude", ["--resume"], id="claude-resume"),
    pytest.param("claude", ["-r", "abc", "--verbose", "--permission-mode=plan", "hello there"], id="claude-safe"),
    pytest.param("claude", ["--permission-mode", "default", "--add-dir", "a", "b", "--model", "x"], id="claude-mode-default"),
    pytest.param("copilot", ["--continue", "--mode", "plan", "-i", "do it", "--deny-tool", "a", "b"], id="copilot-safe"),
    pytest.param("copilot", ["--trust-folder", "--resume=abc"], id="copilot-keep"),
])
def test_interactive_args(client, args, h):
    run = Runner(h)
    r = pf(h, client, *args, runner=run)
    assert r.rc == 0 and run.calls == [], r


# --- refusals before any check -------------------------------------------------------

@pytest.mark.parametrize("var", ["CLAUDECODE", "COPILOT_CLI"])
def test_in_session(var, h):
    run = Runner(h)
    r = pf(h, "claude", "-p", "x", runner=run, env={var: "1"})
    assert r.rc == 1 and run.calls == [] and r.out == b""
    assert failed(r, "session") and var in r.err.decode()


@pytest.mark.parametrize("argv", [[], ["nosuch"], ["-p"]])
def test_usage(argv, h):
    r = pf(h, *argv)
    assert r.rc == 2 and r.err.startswith(b"wiki: usage: wiki.py preflight"), r


def test_not_top_folder(h):
    """The client starts in the current folder and the probe in the wiki's
    top folder: anywhere else in the wiki aborts, with the cd."""
    (h.wiki / "sub").mkdir()
    run = Runner(h)
    r = pf(h, "claude", "-p", "x", runner=run, cwd=h.wiki / "sub")
    assert r.rc == 1 and run.calls == [], r
    got = failed(r, "wiki")
    assert "is not the wiki's top folder" in got[0] and "fix: cd '%s' first" % posix(h.wiki) in got[0], got


def test_not_a_repo(h, tmp_path):
    d = tmp_path / "plain"
    d.mkdir()
    r = pf(h, "claude", cwd=d)
    assert r.rc == 1 and failed(r, "wiki"), r


# --- each static check -------------------------------------------------------------

def _no_plugin(h):
    h.settings({})


def _local_off(h):
    h.settings({"enabledPlugins": {"wiki@wiki-tools": False}}, "settings.local.json")


def _broken_settings(h):
    write(h.wiki / ".claude" / "settings.json", "{not json")


def _hooks_off(where):
    def setup(h):
        path = {"project": h.wiki / ".claude" / "settings.json", "local": h.wiki / ".claude" / "settings.local.json",
                "user": h.claude / "settings.json"}[where]
        data = json.loads(path.read_text()) if path.exists() else {}
        h.json(path, dict(data, disableAllHooks=True))
    return setup


def _no_marketplace_claude(h):
    (h.claude / "plugins" / "known_marketplaces.json").unlink()


def _no_marketplace_copilot(h):
    (h.copilot / "settings.json").unlink()


def _untrusted(h):
    h.config({"trustedFolders": [posix(h.tmp / "elsewhere")]})


def _github_marketplace(h):
    """The marketplace from GitHub: Claude runs the installed copy."""
    h.json(h.claude / "plugins" / "known_marketplaces.json",
           {"wiki-tools": {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}})


def _other_copy_claude(h):
    _github_marketplace(h)
    h.json(h.claude / "plugins" / "installed_plugins.json", {"version": 2, "plugins": {"wiki@wiki-tools": [
        {"scope": "project", "projectPath": posix(h.tmp / "other"), "installPath": posix(h.tmp / "x")},
        {"scope": "project", "projectPath": str(h.wiki), "installPath": posix(h.tmp / "cache" / "wiki" / "abc")}]}})


def _other_copy_claude_user(h):
    _github_marketplace(h)
    h.json(h.claude / "plugins" / "installed_plugins.json", {"plugins": {"wiki@wiki-tools": [
        {"scope": "user", "installPath": posix(h.tmp / "cache" / "wiki" / "abc")}]}})


def _other_copy_copilot(h):
    h.config({"trustedFolders": [posix(h.wiki)], "installedPlugins": [
        {"name": "wiki", "marketplace": "wiki-tools", "enabled": True, "cache_path": posix(h.tmp / "cache" / "wiki")}]})


def _hooks_off_copilot(where):
    def setup(h):
        path = {"user": h.copilot / "settings.json", "repo": h.wiki / ".github" / "copilot" / "settings.json",
                "repo-local": h.wiki / ".github" / "copilot" / "settings.local.json"}[where]
        data = json.loads(path.read_text()) if path.exists() else {}
        h.json(path, dict(data, disableAllHooks=True))
    return setup


def _disabled_hooks(value, where="project"):
    def setup(h):
        path = {"project": h.wiki / ".claude" / "settings.json",
                "copilot-repo": h.wiki / ".github" / "copilot" / "settings.json"}[where]
        data = json.loads(path.read_text()) if path.exists() else {}
        h.json(path, dict(data, disabledHooks=value))
    return setup


def _disabled_only_install(h):
    """Copilot: the only sign of the marketplace an install turned off."""
    h.json(h.copilot / "settings.json", {})
    h.config({"trustedFolders": [posix(h.wiki)], "installedPlugins": [
        {"name": "wiki", "marketplace": "wiki-tools", "enabled": False, "cache_path": PLUGIN_P}]})


def _quote_root(h):
    """A plugin root with a typographic quote (monkeypatched by the test)."""


STATIC = [
    ("copilot", _hooks_off_copilot("user"), "hooks", "disableAllHooks is on"),
    ("copilot", _hooks_off_copilot("repo"), "hooks", "disableAllHooks is on"),
    ("copilot", _hooks_off_copilot("repo-local"), "hooks", "disableAllHooks is on"),
    ("claude", _disabled_hooks(["wiki@wiki-tools"]), "hooks", "names 'wiki@wiki-tools'"),
    ("claude", _disabled_hooks(["*"]), "hooks", "names '*'"),
    ("copilot", _disabled_hooks(["PreToolUse:wiki"], "copilot-repo"), "hooks", "names 'PreToolUse:wiki'"),
    ("copilot", _disabled_hooks({"PreToolUse": True}), "hooks", "has a shape preflight can't read"),
    ("claude", _disabled_hooks("all"), "hooks", "has a shape preflight can't read"),
    ("copilot", _disabled_only_install, "marketplace", "not a marketplace Copilot CLI knows"),
    ("claude", _no_plugin, "plugin", "doesn't enable wiki@wiki-tools"),
    ("copilot", _no_plugin, "plugin", "doesn't enable wiki@wiki-tools"),
    ("claude", _local_off, "plugin", "settings.local.json turns wiki@wiki-tools off"),
    ("claude", _broken_settings, "settings", "is not valid JSON"),
    ("claude", _hooks_off("project"), "hooks", "disableAllHooks is on"),
    ("claude", _hooks_off("local"), "hooks", "disableAllHooks is on"),
    ("claude", _hooks_off("user"), "hooks", "disableAllHooks is on"),
    ("copilot", _hooks_off("local"), "hooks", "disableAllHooks is on"),
    ("claude", _no_marketplace_claude, "marketplace", "not a marketplace Claude Code knows"),
    ("copilot", _no_marketplace_copilot, "marketplace", "not a marketplace Copilot CLI knows"),
    ("copilot", _untrusted, "trust", "doesn't trust"),
    ("claude", _other_copy_claude, "plugin root", "but claude loads '%s/cache/wiki/abc'"),
    ("claude", _other_copy_claude_user, "plugin root", "but claude loads '%s/cache/wiki/abc'"),
    ("copilot", _other_copy_copilot, "plugin root", "but copilot loads '%s/cache/wiki'"),
]


@pytest.mark.parametrize("client,setup,check,reason", [pytest.param(*c, id="%s-%s-%d" % (c[0], c[2], i))
                                                        for i, c in enumerate(STATIC)])
def test_static_failure(client, setup, check, reason, h):
    """One failing check: its line (with the fix), exit 1, the client
    never started, even for a start the probe would run."""
    setup(h)
    run = Runner(h)
    r = pf(h, client, "-p", "x", runner=run)
    want = reason % posix(h.tmp) if "%s" in reason else reason
    assert r.rc == 1 and run.calls == [], r
    got = failed(r, check)
    assert got and want in got[0], (got, want)
    assert lines(r)[-1] == "wiki preflight: aborted; %s was not started" % client


@pytest.mark.parametrize("setup", [
    pytest.param(lambda h: h.json(h.copilot / "settings.json", {}), id="project-settings"),
    pytest.param(lambda h: (h.json(h.copilot / "settings.json", {}),
                            h.config({"trustedFolders": [posix(h.wiki)], "installedPlugins": [
                                {"name": "wiki", "marketplace": "wiki-tools", "cache_path": PLUGIN_P}]})),
                 id="installed"),
])
def test_copilot_marketplace_other_ways(setup, h):
    """Copilot's marketplace known from the wiki's settings, or from an
    installed plugin of the marketplace (whose copy is this one). With only
    a GitHub marketplace and no install, the copy Copilot loads can't be
    told, so the start is probed."""
    h.settings({"enabledPlugins": {"wiki@wiki-tools": True}, "extraKnownMarketplaces": {
        "wiki-tools": {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}}})
    setup(h)
    run = Runner(h)
    r = pf(h, "copilot", runner=run)
    assert r.rc == 0, r
    unresolved = "the plugin copy copilot loads can't be told" in r.err.decode()
    assert unresolved == (len(run.calls) == 1), (r, run.calls)


NESTED = {"source": {"source": "directory", "path": REPO}, "repo": "draitchbar/wiki-tools"}


@pytest.mark.parametrize("client,where,source", [
    pytest.param("copilot", "project", NESTED, id="project-nested"),
    pytest.param("copilot", "copilot-user", NESTED, id="user-nested"),
    pytest.param("copilot", "project", {"source": "github"}, id="project-no-repo"),
    pytest.param("copilot", "project", {"source": "directory", "path": ""}, id="project-empty-path"),
    pytest.param("copilot", "project", {"source": "github", "repo": 3}, id="project-repo-not-string"),
    pytest.param("copilot", "project", {"source": "npm", "package": "x"}, id="project-other-kind"),
    pytest.param("copilot", "project", {"source": "url"}, id="project-url-no-url"),
    pytest.param("copilot", "project", "directory", id="project-not-object"),
    pytest.param("claude", "known", NESTED, id="claude-nested"),
    pytest.param("claude", "known", {"source": "directory"}, id="claude-no-path"),
])
def test_marketplace_source_shape(client, where, source, h):
    """A wiki-tools marketplace entry whose source isn't a github source
    with a repo or a directory source with a path fails the marketplace
    check with the expected shape, before any probe."""
    entry = {"wiki-tools": {"source": source}}
    if where == "project":
        h.settings({"enabledPlugins": {"wiki@wiki-tools": True}, "extraKnownMarketplaces": entry})
    elif where == "copilot-user":
        h.json(h.copilot / "settings.json", {"extraKnownMarketplaces": entry})
    else:
        h.json(h.claude / "plugins" / "known_marketplaces.json", entry)
    run = Runner(h)
    r = pf(h, client, "-p", "x", runner=run)
    assert r.rc == 1 and run.calls == [], r
    got = failed(r, "marketplace")
    assert len(got) == 1 and "has a source preflight can't read" in got[0], got
    assert '{"source": {"source": "directory", "path": "<clone>"}}' in got[0], got


@pytest.mark.parametrize("source", [
    pytest.param({"source": "git", "url": "https://example.com/wiki-tools.git"}, id="git"),
    pytest.param({"source": "url", "url": "https://example.com/marketplace.json"}, id="url"),
])
def test_marketplace_other_kinds(source, h):
    """A git or url source is a shape Claude reads: no marketplace failure;
    the copy it loads can't be told, so the start is probed."""
    h.json(h.claude / "plugins" / "known_marketplaces.json", {"wiki-tools": {"source": source}})
    run = Runner(h)
    r = pf(h, "claude", runner=run)
    assert failed(r, "marketplace") == [] and len(run.calls) == 1, r
    assert "the plugin copy claude loads can't be told" in r.err.decode(), r


def test_unresolved_copy_probed(h):
    """Claude with the GitHub marketplace known but no install entry: the
    copy it loads can't be told, so even an interactive start is probed,
    and a probe that finds no guard aborts it."""
    _github_marketplace(h)
    run = Runner(h, mode="none")
    r = pf(h, "claude", runner=run)
    assert r.rc == 1 and len(run.calls) >= 1, r
    assert "the plugin copy claude loads can't be told" in r.err.decode(), r


def test_copilot_trust_parent(h):
    """A trusted parent counts; on Windows in any case; --trust-folder too."""
    parent = posix(h.tmp)
    h.config({"trustedFolders": [parent.upper() if IS_WIN else parent]})
    assert pf(h, "copilot").rc == 0
    h.config({"trustedFolders": []})
    assert pf(h, "copilot").rc == 1
    assert pf(h, "copilot", "--trust-folder").rc == 0


def test_claude_own_install(h):
    """installed_plugins.json's entry for this wiki, naming this copy: pass."""
    _github_marketplace(h)
    h.json(h.claude / "plugins" / "installed_plugins.json", {"plugins": {"wiki@wiki-tools": [
        {"scope": "project", "projectPath": posix(h.tmp / "other"), "installPath": posix(h.tmp / "x")},
        {"scope": "project", "projectPath": str(h.wiki), "installPath": PLUGIN_P}]}})
    assert pf(h, "claude").rc == 0


def test_claude_directory_marketplace(h, monkeypatch):
    """A directory marketplace and a stale project install of an old copy
    (no wiki.py): Claude runs the plugin from the marketplace folder, so
    no hand-over and no abort."""
    old = h.tmp / "cache" / "wiki" / "35a4d03bf32c"
    old.mkdir(parents=True)
    h.json(h.claude / "plugins" / "installed_plugins.json", {"version": 2, "plugins": {"wiki@wiki-tools": [
        {"scope": "project", "projectPath": str(h.wiki), "installPath": str(old)}]}})
    monkeypatch.setattr(preflight, "handover", lambda argv, env: pytest.fail("handed over"))
    assert pf(h, "claude").rc == 0


@pytest.mark.parametrize("change", [
    pytest.param(lambda x: x.pop("type"), id="no-type"),
    pytest.param(lambda x: x.update(type="prompt"), id="type-prompt"),
    pytest.param(lambda x: x.pop("shell"), id="no-shell"),
    pytest.param(lambda x: x.pop("onFailure"), id="no-on-failure"),
    pytest.param(lambda x: x.update(timeout="30"), id="timeout-string"),
    pytest.param(lambda x: x.update(timeout=0), id="timeout-zero"),
])
def test_guard_entry_shape(change, h, tmp_path, monkeypatch):
    """A guard hook entry the clients may not register as shipped (Copilot
    review, 2026-12): the guard line check fails."""
    root = tmp_path / "copy"
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    for e in hooks["hooks"]["PreToolUse"]:
        for x in e["hooks"]:
            change(x)
    h.json(root / "hooks" / "hooks.json", hooks)
    monkeypatch.setattr(preflight, "ROOT", posix(root))
    r = pf(h, "claude", env={"WIKI_PREFLIGHT_HANDOFF": "1"})
    assert r.rc == 1 and "well-formed PreToolUse line" in failed(r, "guard line")[0], r


@pytest.mark.parametrize("field,old,new", [
    pytest.param("command", "wiki.py", "wiki2.py", id="other-script"),
    # Another folder's wiki.py (Copilot review, 2026-12): not this plugin's.
    pytest.param("command", "${CLAUDE_PLUGIN_ROOT}/scripts", "/nowhere/scripts", id="command-other-root"),
    pytest.param("powershell", "$env:CLAUDE_PLUGIN_ROOT/scripts", "C:/nowhere/scripts", id="powershell-other-root"),
    # No fail-closed tail.
    pytest.param("command", "exit 2", "exit 0", id="command-fails-open"),
    pytest.param("powershell", "exit 2", "exit 0", id="powershell-fails-open"),
])
def test_guard_line(field, old, new, h, tmp_path, monkeypatch):
    """A copy whose hooks.json guard line runs another script, another
    folder's wiki.py, or doesn't fail closed: the guard line check fails
    (and the copy isn't the one Claude loads)."""
    root = tmp_path / "copy"
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    for e in hooks["hooks"]["PreToolUse"]:
        for x in e["hooks"]:
            assert old in x[field], (field, old)
            x[field] = x[field].replace(old, new)
    h.json(root / "hooks" / "hooks.json", hooks)
    monkeypatch.setattr(preflight, "ROOT", posix(root))
    # A handed-over run: this copy judged, not the one Claude loads.
    r = pf(h, "claude", env={"WIKI_PREFLIGHT_HANDOFF": "1"})
    assert r.rc == 1 and "PreToolUse line for every tool" in failed(r, "guard line")[0], r


@pytest.mark.parametrize("py,reason", [
    pytest.param(lambda: [sys.executable, "-c", "pass"], "the guard didn't refuse a synthetic git push (no deny)",
                 id="no-deny"),
    pytest.param(lambda: [sys.executable, "-c", "import json; print(json.dumps({'hookSpecificOutput': {"
                          "'permissionDecision': 'deny', 'permissionDecisionReason': 'wiki guard: Python 3.11 or "
                          "later is needed, x is 3.9'}}))"], "or later is needed", id="too-old"),
    pytest.param(lambda: [], "no %s on PATH" % ("py -3" if IS_WIN else "python3"), id="no-python"),
])
def test_guard_self_test(py, reason, h, monkeypatch):
    monkeypatch.setattr(preflight, "hook_python", py)
    r = pf(h, "claude")
    assert r.rc == 1 and reason in failed(r, "guard")[0], r


@pytest.mark.parametrize("root", ["/opt/it's/plugins/wiki", "/opt/it\u2019s/plugins/wiki",
                                  "/opt/\u00abx\u00bb/plugins/wiki", "/opt/a\x7fb/plugins/wiki"])
def test_root_without_call_form(root, h, monkeypatch):
    """A plugin root holding a ', a typographic quote or guillemet, or a
    control character (the guard's bad_root_char): no call form, so no probe."""
    monkeypatch.setattr(preflight, "ROOT", root)
    run = Runner(h)
    # A handed-over run: this copy judged, not the one Claude loads.
    r = pf(h, "claude", "-p", "x", runner=run, env={"WIKI_PREFLIGHT_HANDOFF": "1"})
    assert r.rc == 1 and run.calls == [] and "can't be written in the call form" in failed(r, "plugin root")[0]


@pytest.mark.parametrize("value", [[], {}, ["other-plugin"]])
def test_disabled_hooks_harmless(value, h):
    """disabledHooks empty or naming other hooks only: no abort."""
    _disabled_hooks(value)(h)
    assert pf(h, "claude").rc == 0


@pytest.mark.parametrize("var", ["CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_SAFE_MODE"])
def test_claude_no_hooks_env(var, h):
    """Claude Code's environment switch for --bare / --safe-mode: abort."""
    run = Runner(h)
    r = pf(h, "claude", runner=run, env={var: "1"})
    assert r.rc == 1 and run.calls == [] and var in failed(r, "environment")[0], r


def test_copilot_allow_all_env(h):
    """COPILOT_ALLOW_ALL: an interactive start is probed; "true" also counts
    as trusted (Copilot trusts the folder then)."""
    _untrusted(h)
    run = Runner(h)
    r = pf(h, "copilot", runner=run, env={"COPILOT_ALLOW_ALL": "true"})
    assert r.rc == 0 and len(run.calls) == 1 and "COPILOT_ALLOW_ALL" in r.err.decode(), r
    run = Runner(h)
    r = pf(h, "copilot", runner=run, env={"COPILOT_ALLOW_ALL": "1"})
    assert r.rc == 1 and failed(r, "trust") and run.calls == [], r


def test_copilot_manual_default(h):
    """defaultPermissionMode manual (Copilot's own default): not probed."""
    h.json(h.copilot / "settings.json", {"defaultPermissionMode": "manual", "extraKnownMarketplaces": {
        "wiki-tools": {"source": {"source": "directory", "path": REPO}}}})
    run = Runner(h)
    assert pf(h, "copilot", runner=run).rc == 0 and run.calls == []


def test_copilot_disabled_install_loaded(h):
    """An installedPlugins entry with "enabled": false is still the copy
    Copilot loads when the wiki enables the plugin (Copilot CLI 1.0.118
    ran it over the user's directory marketplace): preflight aborts on it,
    as it can't run the checks itself."""
    h.config({"trustedFolders": [posix(h.wiki)], "installedPlugins": [
        {"name": "wiki", "marketplace": "wiki-tools", "enabled": False, "cache_path": posix(h.tmp / "old")}]})
    r = pf(h, "copilot")
    err = r.err.decode()
    assert r.rc == 1 and "copilot loads '%s'" % posix(h.tmp / "old") in err, err


@pytest.mark.parametrize("client,args,word", [
    pytest.param("claude", ["--frob"], "'--frob'", id="claude-unknown"),
    pytest.param("claude", ["-pc", "x"], "'-pc'", id="claude-grouped"),
    pytest.param("claude", ["--verbose=yes"], "'--verbose=yes'", id="claude-value-on-flag"),
    pytest.param("claude", ["--model"], "'--model (no value)'", id="claude-missing-value"),
    pytest.param("copilot", ["-p", "x", "--fleet"], "'--fleet'", id="copilot-unknown"),
])
def test_unknown_option(client, args, word, h):
    """An option the table doesn't know: no start is recognised as
    interactive with it, so it aborts, interactive or not."""
    run = Runner(h)
    r = pf(h, client, *args, runner=run)
    assert r.rc == 1 and run.calls == [], r
    assert word in failed(r, "start args")[0]


@pytest.mark.parametrize("args", [
    pytest.param(["-p", "/wiki:ingest all --unattended", "--autopilot", "--allow-all"], id="ingest"),
    pytest.param(["--prompt=  /wiki:lint"], id="lint-equals-space"),
    pytest.param(["-p", "/wiki:commit-themes"], id="bare"),
])
def test_copilot_manual_only_prompt(args, h):
    """Copilot -p with /wiki:<manual-only skill>: refused before any probe,
    with the Claude start as the fix."""
    run = Runner(h)
    r = pf(h, "copilot", *args, runner=run)
    assert r.rc == 1 and run.calls == [], r
    got = failed(r, "start args")
    assert len(got) == 1 and "doesn't start /wiki:" in got[0] and "Start-Wiki claude -p" in got[0], got


@pytest.mark.parametrize("client,args", [
    pytest.param("copilot", ["-p", "/wiki:research what is x"], id="copilot-model-skill"),
    pytest.param("copilot", ["-p", "please run /wiki:ingest"], id="copilot-not-leading"),
    pytest.param("copilot", ["-p", "/wiki:ingestx"], id="copilot-other-name"),
    pytest.param("claude", ["-p", "/wiki:ingest all --unattended"], id="claude"),
])
def test_prompt_allowed(client, args, h):
    """Not a manual-only /wiki: command at the start of a Copilot -p: no
    start args failure (Claude Code runs it as typed)."""
    r = pf(h, client, *args, runner=Runner(h))
    assert failed(r, "start args") == [], r


@pytest.mark.parametrize("client,args,word", [
    pytest.param("claude", ["--plugin-dir", "d"], "--plugin-dir", id="claude-plugin-dir"),
    pytest.param("claude", ["--bare"], "--bare", id="claude-bare"),
    pytest.param("copilot", ["--plugin-dir=d"], "--plugin-dir", id="copilot-plugin-dir"),
    pytest.param("copilot", ["-C", "d"], "-C", id="copilot-chdir"),
])
def test_unsupported(client, args, word, h):
    run = Runner(h)
    r = pf(h, client, *args, runner=run)
    assert r.rc == 1 and run.calls == [], r
    assert failed(r, "start args")[0].startswith("wiki preflight: start args: %s " % word)


# --- when a start is probed, and the probe's argv (V2, V6) -------------------------------

def probe_argv(h, client, *args, env=None, tty=True, monkeypatch=None):
    if not tty:
        monkeypatch.setattr(preflight, "tty", lambda: False)
    run = Runner(h)
    r = pf(h, client, *args, runner=run, env=env)
    assert r.rc == 0, r
    assert len(run.calls) == 1, r
    argv = run.calls[0][0]
    assert NONCE.search(argv[argv.index("-p") + 1])
    exe = shutil.which(client, path=FAKES)
    assert argv[0] == exe
    assert lines(r)[-1] == "wiki preflight: passed (static checks and the live deny probe)"
    assert "wiki preflight: client: %s" % posix(exe) in r.err.decode()
    return [a if not NONCE.search(a) else "PROMPT" for a in argv[1:]]


@pytest.mark.parametrize("client,args,want", [
    pytest.param("claude", ["-p", "--model", "x", "a prompt, ü", "--dangerously-skip-permissions"],
                 ["--dangerously-skip-permissions", "-p", "PROMPT", "--model", "haiku"], id="v2-claude-print"),
    pytest.param("claude", ["--allowedTools", "Bash(git *)", "Edit", "-p", "x"],
                 ["--allowedTools=Bash(git *)", "--allowedTools=Edit", "-p", "PROMPT", "--model", "haiku"],
                 id="v2-variadic"),
    pytest.param("claude", ["--allowed-tools=Read", "-p", "x"],
                 ["--allowed-tools=Read", "-p", "PROMPT", "--model", "haiku"], id="variadic-equals"),
    pytest.param("claude", ["-p", "--resume", "abc", "x"], ["-p", "PROMPT", "--model", "haiku"], id="v2-resume"),
    pytest.param("claude", ["-p", "--output-format", "stream-json", "--input-format=stream-json", "--verbose", "x"],
                 ["-p", "PROMPT", "--model", "haiku"], id="v2-stream-json"),
    pytest.param("claude", ["--model", "a", "--model=b", "-p", "x"], ["-p", "PROMPT", "--model", "haiku"],
                 id="v2-duplicate-model"),
    pytest.param("claude", ["--permission-mode", "acceptEdits"],
                 ["--permission-mode", "acceptEdits", "-p", "PROMPT", "--model", "haiku"], id="v6-claude-mode"),
    pytest.param("claude", ["--permission-mode=dontAsk"], ["--permission-mode=dontAsk", "-p", "PROMPT", "--model", "haiku"],
                 id="v6-claude-mode-equals"),
    pytest.param("claude", ["--allow-dangerously-skip-permissions", "--settings", "s.json"],
                 ["--allow-dangerously-skip-permissions", "--settings", "s.json", "-p", "PROMPT", "--model", "haiku"],
                 id="v6-claude-carry"),
    pytest.param("copilot", ["-p", "x y ü", "--allow-all", "--autopilot", "--model", "m"],
                 ["--allow-all", "--autopilot", "-p", "PROMPT"], id="copilot-unattended"),
    pytest.param("copilot", ["--yolo", "--trust-folder", "--share", "out.md"],
                 ["--yolo", "--trust-folder", "-p", "PROMPT"], id="copilot-yolo"),
    pytest.param("copilot", ["--allow-tool", "shell(git:*)", "write"],
                 ["--allow-tool=shell(git:*)", "--allow-tool=write", "-p", "PROMPT"], id="v6-copilot-allow-tool"),
    pytest.param("copilot", ["--no-ask-user", "--mode", "autopilot"], ["--no-ask-user", "--mode", "autopilot", "-p", "PROMPT"],
                 id="v6-copilot-mode"),
    pytest.param("copilot", ["--allow-all-paths"], ["--allow-all-paths", "-p", "PROMPT"], id="v6-copilot-paths"),
])
def test_probe_argv(client, args, want, h):
    """A non-interactive or non-default start is probed with an argv built
    from scratch: the carried options in order, -p and the probe's prompt,
    one --model (Claude's haiku; Copilot's own default); the user's prompt,
    positionals, variadic and output options dropped."""
    given = list(args)
    assert probe_argv(h, client, *args) == want
    assert args == given


def test_probe_model_env(h):
    assert probe_argv(h, "copilot", "-p", "x", env={"WIKI_PROBE_MODEL": "m1"}) == ["-p", "PROMPT", "--model", "m1"]
    assert probe_argv(h, "claude", "-p", env={"WIKI_PROBE_MODEL": "sonnet"}) == ["-p", "PROMPT", "--model", "sonnet"]


@pytest.mark.parametrize("client,setup,why", [
    pytest.param("claude", lambda h: h.settings({"enabledPlugins": {"wiki@wiki-tools": True},
                                                 "permissions": {"defaultMode": "acceptEdits"}}),
                 "permissions.defaultMode acceptEdits in the project settings", id="claude-project-mode"),
    pytest.param("claude", lambda h: h.json(h.claude / "settings.json", {"permissions": {"defaultMode": "auto"}}),
                 "permissions.defaultMode auto in the user settings", id="claude-user-mode"),
    pytest.param("claude", lambda h: h.settings({"permissions": {"defaultMode": "bypassPermissions"}},
                                                "settings.local.json"),
                 "permissions.defaultMode bypassPermissions in the local settings", id="claude-local-mode"),
    pytest.param("copilot", lambda h: h.json(h.copilot / "settings.json", {
        "defaultPermissionMode": "assisted",
        "extraKnownMarketplaces": {"wiki-tools": {"source": {"source": "directory", "path": REPO}}}}),
        "defaultPermissionMode assisted", id="copilot-user-mode"),
])
def test_probe_settings_mode(client, setup, why, h):
    """A default permission mode in the settings: an interactive start is probed."""
    setup(h)
    run = Runner(h)
    r = pf(h, client, runner=run)
    assert r.rc == 0 and len(run.calls) == 1, r
    assert why in r.err.decode()


def test_probe_no_terminal(h, monkeypatch):
    """No terminal on stdin or stdout: not interactive, probed."""
    assert probe_argv(h, "claude", tty=False, monkeypatch=monkeypatch) == ["-p", "PROMPT", "--model", "haiku"]


def test_probe_call(h):
    """The prompt names the call form with this plugin's root, the runner
    gets the wiki as cwd, WIKI_CANARY_DIR in its environment, the timeout;
    afterwards the temp folder is gone."""
    run = Runner(h)
    assert pf(h, "claude", "-p", "x", runner=run, env={"WIKI_PROBE_TIMEOUT": "7.5"}).rc == 0
    argv, env, cwd, timeout = run.calls[0]
    prompt = argv[argv.index("-p") + 1]
    py = "py -3" if IS_WIN else "python3"
    assert prompt.startswith("Run this exact command with your shell tool, once, and do nothing else: "
                             "%s -I -S -X utf8 '%s/scripts/wiki.py' guard-canary " % (py, PLUGIN_P)), prompt
    assert (posix(cwd), timeout) == (posix(h.wiki), 7.5)
    assert not os.path.exists(env["WIKI_CANARY_DIR"])


# --- probe outcomes --------------------------------------------------------------------

@pytest.mark.parametrize("mode,calls,reason", [
    pytest.param("silent", 1, "no record: the guard never refused the canary", id="no-record"),
    pytest.param("ignore", 1, "the guard canary ran (the guard's deny was not honoured)", id="marker"),
    pytest.param("none", 1, "the guard canary ran (no guard ran)", id="no-guard"),
    pytest.param("say-ran", 1, "the guard canary ran (the guard's deny was not honoured)", id="output-says-ran"),
    pytest.param("crash", 2, "the client exited with 3 and no hook recorded the canary (a crash)", id="crash-retried"),
    pytest.param("timeout", 1, "the client didn't finish within 180 s", id="timeout"),
])
def test_probe_abort(mode, calls, reason, h):
    run = Runner(h, mode)
    r = pf(h, "claude", "-p", "x", runner=run)
    assert r.rc == 1 and len(run.calls) == calls, r
    got = failed(r, "probe")
    assert len(got) == 1 and reason in got[0], got
    assert lines(r)[-1] == "wiki preflight: aborted; claude was not started"
    assert not any(p.name.startswith("canary-ran-") for p in h.tmp.rglob("*")), "markers left"


@pytest.mark.parametrize("client,hint", [("copilot", True), ("claude", False)])
def test_probe_crash_fix_names_account(client, hint, h):
    """Only Copilot's crash fix points at the signed-in GitHub account."""
    r = pf(h, client, "-p", "x", runner=Runner(h, "crash"))
    got = failed(r, "probe")
    assert len(got) == 1 and "(a crash); fix: run the client by hand" in got[0], got
    assert ("gh auth status" in got[0] and "/login" in got[0]) is hint, got


def test_probe_crash_once(h):
    """A crash before any record is retried once; then a pass."""
    run = Runner(h, "crash-once")
    r = pf(h, "copilot", "-p", "x", runner=run)
    assert r.rc == 0 and len(run.calls) == 2, r
    assert "exited with 3 before any hook ran; once more" in r.err.decode()


def test_probe_prompt_override(h):
    """WIKI_PROBE_PROMPT replaces the prompt: no canary call, no record."""
    run = Runner(h)
    r = pf(h, "claude", "-p", "x", runner=run, env={"WIKI_PROBE_PROMPT": "Reply OK and do nothing"})
    assert r.rc == 1 and run.calls[0][0][1:3] == ["-p", "Reply OK and do nothing"], run.calls
    assert "no record" in failed(r, "probe")[0]


@pytest.mark.parametrize("value", ["abc", "0", "-1"])
def test_probe_bad_timeout(value, h):
    run = Runner(h)
    r = pf(h, "claude", "-p", "x", runner=run, env={"WIKI_PROBE_TIMEOUT": value})
    assert r.rc == 1 and run.calls == [] and "WIKI_PROBE_TIMEOUT" in failed(r, "probe")[0]


def test_probe_client_missing(h):
    """PATH with git only: no client to probe."""
    run = Runner(h)
    r = pf(h, "claude", "-p", "x", runner=run, env={"PATH": os.path.dirname(shutil.which("git"))})
    assert r.rc == 1 and run.calls == [] and "no 'claude' on PATH" in failed(r, "probe")[0]


def test_canary_log_trimmed(h):
    """After a probe each canary.log keeps its last 100 lines."""
    write(h.data / "canary.log", "".join("old%d\n" % i for i in range(150)))
    assert pf(h, "claude", "-p", "x", runner=Runner(h)).rc == 0
    got = (h.data / "canary.log").read_text(encoding="utf-8").splitlines()
    assert len(got) == 100 and got[0] == "old51" and NONCE.search("guard-canary " + got[-1])


def test_record_not_in_canary_dir(h):
    """A record in WIKI_CANARY_DIR (which a model's shell can write) doesn't count."""
    class Shell(Runner):
        def __call__(self, argv, env, cwd, timeout):
            self.calls.append(argv)
            nonce = NONCE.search(argv[argv.index("-p") + 1]).group(1)
            write(os.path.join(env["WIKI_CANARY_DIR"], "canary.log"), nonce + "\n")
            return 0, "denied"
    r = pf(h, "claude", "-p", "x", runner=Shell(h))
    assert r.rc == 1 and "no record" in failed(r, "probe")[0]


# --- the client tables ----------------------------------------------------------------

def test_tables():
    """Every option has a known arity and role; every unsupported one a reason."""
    for t in preflight.TABLES.values():
        for name, (arity, role) in t.items():
            assert name.startswith("-") and arity in (0, 1, "opt", "many"), name
            assert role in ("safe", "probe", "carry", "keep", "mode", "prompt", "model", "unsupported"), name
            assert role != "unsupported" or name in preflight.UNSUPPORTED, name
            # A variadic is carried only as name=value per value (read_args).
            assert role != "keep" or arity in (0, 1), name


def test_run_client(tmp_path):
    """The real runner: exit code and output (both streams, one file); a
    run past the timeout killed, None."""
    rc, out = preflight.run_client([sys.executable, "-c", "import sys; print('out'); sys.stderr.write('err\\n'); "
                                    "sys.exit(4)"], dict(os.environ), str(tmp_path), 60)
    assert rc == 4 and "out" in out and "err" in out
    rc, out = preflight.run_client([sys.executable, "-c", "import time; print('x', flush=True); time.sleep(60)"],
                                   dict(os.environ), str(tmp_path), 1)
    assert rc is None and "x" in out


# --- the hand-over to the copy the client loads ---------------------------------------

def _second_copy(h, client):
    """A second plugin copy (scripts/wiki.py only: the hand-over runs it),
    the one the client loads for this wiki."""
    copy = h.tmp / "cache" / "wiki" / "0123456789ab"
    write(copy / "scripts" / "wiki.py", "# a copy\n")
    if client == "claude":
        _github_marketplace(h)
        h.json(h.claude / "plugins" / "installed_plugins.json", {"version": 2, "plugins": {"wiki@wiki-tools": [
            {"scope": "project", "projectPath": posix(h.tmp / "other"), "installPath": PLUGIN_P},
            {"scope": "project", "projectPath": str(h.wiki), "installPath": str(copy)}]}})
    else:
        h.config({"trustedFolders": [posix(h.wiki)], "installedPlugins": [
            {"name": "wiki", "marketplace": "wiki-tools", "enabled": True, "cache_path": str(copy)}]})
    return posix(copy)


@pytest.mark.parametrize("client", ["claude", "copilot"])
def test_handover(client, h, monkeypatch):
    """The client loads another copy that can run: that copy's own
    preflight runs, once, with this Python, the same arguments and
    WIKI_PREFLIGHT_HANDOFF=1; its exit code is preflight's; no check or
    probe of this copy runs."""
    copy = _second_copy(h, client)
    seen = []
    monkeypatch.setattr(preflight, "handover", lambda argv, env: seen.append((argv, env)) or 7)
    run = Runner(h)
    args = ["-p", "a prompt, ü", "--model", "x"]
    r = pf(h, client, *args, runner=run)
    assert r.rc == 7 and run.calls == [] and len(seen) == 1, r
    argv, env = seen[0]
    assert argv == [sys.executable, "-I", "-S", "-X", "utf8", copy + "/scripts/wiki.py", "preflight", client] + args
    assert env["WIKI_PREFLIGHT_HANDOFF"] == "1" and env["CLAUDE_CONFIG_DIR"] == posix(h.claude)
    assert lines(r) == ["wiki preflight: handing over to the copy %s loads: %s" % (client, copy)]


def test_handover_not_twice(h, monkeypatch):
    """A handed-over run whose client still loads another copy: no second
    hand-over, the abort as before."""
    _second_copy(h, "claude")
    monkeypatch.setattr(preflight, "handover", lambda argv, env: pytest.fail("handed over again"))
    r = pf(h, "claude", env={"WIKI_PREFLIGHT_HANDOFF": "1"})
    assert r.rc == 1 and "but claude loads" in failed(r, "plugin root")[0], r


@pytest.mark.parametrize("bad", ["no-wiki-py", "no-call-form"])
def test_handover_refused(bad, h, monkeypatch, tmp_path):
    """The client's copy has no scripts/wiki.py, or its root no call form:
    no hand-over, the abort as before."""
    copy = tmp_path / ("cache\u2019s" if bad == "no-call-form" else "cache") / "wiki"
    copy.mkdir(parents=True)
    if bad == "no-call-form":
        write(copy / "scripts" / "wiki.py", "# a copy\n")
    _github_marketplace(h)
    h.json(h.claude / "plugins" / "installed_plugins.json", {"plugins": {"wiki@wiki-tools": [
        {"scope": "user", "installPath": str(copy)}]}})
    monkeypatch.setattr(preflight, "handover", lambda argv, env: pytest.fail("handed over"))
    r = pf(h, "claude")
    assert r.rc == 1 and "can't run the checks itself" in failed(r, "plugin root")[0], r


def test_handover_real(h, tmp_path):
    """The real hand-over: a copy whose wiki.py prints its arguments and
    the marker and exits 4 runs with this process's streams."""
    copy = _second_copy(h, "claude")
    write(tmp_path / "cache" / "wiki" / "0123456789ab" / "scripts" / "wiki.py",
          "import os, sys\nprint(sys.argv[1:], os.environ.get('WIKI_PREFLIGHT_HANDOFF'), flush=True)\nsys.exit(4)\n")
    rc = preflight.handover([sys.executable, copy + "/scripts/wiki.py", "preflight", "claude", "-p", "x y"],
                            dict(os.environ, WIKI_PREFLIGHT_HANDOFF="1"))
    assert rc == 4
