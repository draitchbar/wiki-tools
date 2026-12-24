"""`wiki.py wiki-check`: a freshly initialised wiki passes; each planted
fault fails (formerly the wiki-check section of run-tests.sh). The good
wiki is built once; each fault gets its own copy. Every case runs
in-process in both modes; the tests marked boundary also run through the
call form in both modes (docs/adr.md, 6)."""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys

import lint
import pytest
import save
import session_start
import wiki_check

from conftest import GMAIL_READER, IS_WIN, PLUGIN, SCRIPTS, TESTS, cloud_on, copytree, git, home_env, posix, write


def text(r):
    return r.merged.decode("utf-8", errors="surrogateescape")


def _rules(out, lst):
    """The quoted rules in sources settings' "<lst>": [ ... ] block."""
    m = re.search(r'"%s": \[\n(.*?)\n\s*\]' % lst, out, re.S)
    return re.findall(r'"[^"]+"', m.group(1)) if m else []


@pytest.fixture(scope="module")
def good(tmp_path_factory, cli):
    t = tmp_path_factory.mktemp("wc")
    w = t / "good"
    git(t, "init", "-q", "good")
    write(w / "CLAUDE.md", "# Test wiki\n\n## Purpose\n\nTesting.\n")
    write(w / ".gitignore", ".obsidian/\n.claude/*\n!.claude/settings.json\n!.claude/sources/\n!.claude/skills/\n")
    write(w / "raw/sync-log.md", "# Sync Log\n\nlast_checked_raw: never\nlast_checked_gmail: never\nlast_checked_scans: never\n")
    # gmail is access: tools (docs/adr.md 10): bound, so it has rules.
    write(w / ".claude/sources/instances/gmail.md", "---\nkey: gmail\ntype: gmail\nlabels: Test\nstate:\n"
          "  - last_checked\n" + GMAIL_READER + "---\n")
    write(w / ".claude/sources/instances/scans.md",
          "---\nkey: scans\ntype: local-folder\nroots:\n  - /x/scans\nstate:\n  - last_checked\n---\n")
    write(w / "wiki/index.md", "# Index\n\n## Notes\n\n| Page | Summary |\n|---|---|\n")
    write(w / "wiki/log.md", "# Log\n\n## 2026-10-16 | init | Wiki created\n")
    write(w / "templates/entity.md", "---\ntitle: Name\ntype: entity\nsources: []\nrelated: []\n"
          "created: YYYY-MM-DD\nupdated: YYYY-MM-DD\n---\n")
    write(w / "outputs/.gitkeep", "")
    write(w / "wiki/notes/.gitkeep", "")
    # Template plus the rules of the two source types, in its allow and deny
    # lists, as `sources settings` prints them with cloud sessions on (in a
    # copy turned on): the good wiki, off itself, carries gmail's cloud-name
    # lines as a wiki that once ran in the cloud does, which pass and aren't
    # stale (docs/adr.md, 25); a test that turns it on keeps them.
    on = copytree(w, t / "on" / "good")
    cloud_on(on)
    rules = text(cli("sources", "settings", cwd=on))
    assert '"mcp__Gmail__send_message"' in rules, rules
    al, dn = ",".join(_rules(rules, "allow")), ",".join(_rules(rules, "deny"))
    tpl = (PLUGIN / "templates/project-settings.json").read_text()
    tpl = tpl.replace('"allow": [', '"allow": [' + (al + "," if al else ""), 1)
    tpl = tpl.replace('"deny": [', '"deny": [' + (dn + "," if dn else ""), 1)
    write(w / ".claude/settings.json", tpl)
    git(w, "add", "-A")
    git(w, "commit", "-qm", "init")
    return t, w


@pytest.fixture
def mk(good, tmp_path):
    """A fresh copy of the good wiki (named f<n> as the old fixtures were)."""
    def _mk(name):
        return copytree(good[1], tmp_path / name)
    return _mk


def wc(cli, w, env=None):
    return cli("wiki-check", cwd=w, env=env)


# The tests about check 10, the hooks' Python, probe it for real; every other
# in-process run gets the answer hook_python's shim would give, without
# starting it (a `py.cmd` start on Windows). Launcher runs keep the real probe.
# A name here that is no test of this module fails every test (a renamed probe
# test would otherwise be stubbed and still pass).
_PROBED = {"test_good", "test_hooks_python", "test_hooks_python_real"}


@pytest.fixture(autouse=True)
def _hooks_probe(request, monkeypatch):
    missing = sorted(n for n in _PROBED if not callable(getattr(request.module, n, None)))
    assert not missing, "_PROBED names no test of this module: %s" % missing
    if request.node.originalname not in _PROBED:
        v = sys.version_info
        line = "the hooks find Python %d.%d.%d %s" % (v[0], v[1], v[2], posix(sys.executable))
        monkeypatch.setattr(wiki_check.Check, "hooks_python", lambda self: self.ok(line))


@pytest.fixture(autouse=True)
def _no_copilot(monkeypatch, tmp_path):
    """A Check run in-process here (not through cli, which sets its own)
    finds no Copilot folder, so it doesn't read the machine's."""
    monkeypatch.setenv("COPILOT_HOME", posix(tmp_path / "no-copilot"))


@pytest.mark.checks("wiki-check/good-wiki-passes", "wiki-check/good-summary", "wiki-check/python-found",
                    "wiki-check/no-import")
@pytest.mark.boundary("wiki-check/boundary-pass", "success: exit 0, the report on stdout, nothing on stderr")
def test_good(good, cli, tmp_path):
    # An empty HOME: the user's settings count for the bound gmail's reader
    # rules (a deny there would block one), so the result would depend on them.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    r = wc(cli, good[1], env=dict(home_env(posix(home)), HOME=posix(home)))
    out = text(r)
    assert r.rc == 0, out
    assert r.err == b"", r
    assert "Failures: 0." in out
    assert "PASS the source scripts find Python 3." in out
    assert "PASS the hooks find Python 3." in out
    assert "PASS CLAUDE.md has no schema imports" in out
    assert "outside the wiki layout" not in out


GIT_CALLS = 8  # in the wiki (HEAD's settings file, wiki_settings); the plugin's commit (a clone's) is one more


def _counted(cli, w, monkeypatch, env=None):
    """One in-process run in w: (its report, the argv of every process it
    started), counted where every start goes (subprocess.Popen), lint's own
    git included."""
    calls = []
    real = subprocess.Popen

    class Counted(real):
        def __init__(self, args, *a, **k):
            calls.append(list(args))
            super().__init__(args, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "Popen", Counted)
        out = text(wc(cli, w, env))
    return out, calls


@pytest.mark.checks("wiki-check/git-calls")
@pytest.mark.usefixtures("real_git")
def test_git_calls(good, cli, monkeypatch):
    """A run on the good wiki starts only git, none twice: exactly GIT_CALLS
    in the wiki (`ls-files` and `status` once a run, not once a file), and
    at most the one `--git-dir` call for the plugin's commit (none in a
    copy that isn't a clone)."""
    out, calls = _counted(cli, good[1], monkeypatch)
    assert "Failures: 0." in out, out
    shown = "\n".join(" ".join(c) for c in calls)
    assert all(os.path.basename(c[0]).lower() in ("git", "git.exe") for c in calls), shown
    plugin = [c for c in calls if c[1].startswith("--git-dir=")]
    assert len(plugin) <= 1 and len(calls) - len(plugin) == GIT_CALLS, shown
    assert len({tuple(c) for c in calls}) == len(calls), shown


@pytest.mark.checks("wiki-check/renamed-staged", "wiki-check/renamed-worktree")
def test_renamed(mk, cli, monkeypatch):
    """Renames in `status -z` (`XY new NUL old`). Staged (X = R): the new
    path is uncommitted; the old one, gone from the index, is no entry of
    its own. In the work tree (Y = R, the new path added with -N): the old
    path, still in the index and gone from disk, is uncommitted."""
    w = mk("rn")
    inst = w / ".claude/sources/instances"
    git(w, "mv", ".claude/sources/instances/scans.md", ".claude/sources/instances/scanz.md")
    write(inst / "scanz.md", (inst / "scanz.md").read_text().replace("key: scans", "key: scanz"))
    write(w / "raw/sync-log.md", (w / "raw/sync-log.md").read_text() + "last_checked_scanz: never\n")
    t = w / ".claude/sources/types/tool"
    write(t / "SOURCE.md", (PLUGIN / "sources/local-folder/SOURCE.md").read_text(encoding="utf-8").replace(
        "type: local-folder\n", "type: tool\n", 1))
    shutil.copy(PLUGIN / "sources/local-folder/read.py", t / "read.py")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "tool", "--", ".claude/sources/types")
    os.rename(t / "read.py", t / "read2.py")
    git(w, "add", "-N", ".claude/sources/types/tool/read2.py")
    st = subprocess.run(["git", "-C", str(w), "status", "--porcelain", "-z"], capture_output=True, check=True).stdout
    assert b"R  .claude/sources/instances/scanz.md\0.claude/sources/instances/scans.md\0" in st, st
    assert b" R .claude/sources/types/tool/read2.py\0.claude/sources/types/tool/read.py\0" in st, st
    out, _ = _counted(cli, w, monkeypatch)
    assert "FAIL `.claude/sources/instances/scanz.md` has uncommitted changes" in out, out
    assert "PASS source `scanz` (type local-folder) is valid" in out, out
    assert "scans" not in out, out
    assert "FAIL `.claude/sources/types/tool/read.py` has uncommitted changes" in out, out
    assert "PASS `.claude/settings.json` is committed" in out, out


@pytest.mark.parametrize("body,fails", [
    pytest.param('. "${0%/*}/../../../../../plugin/scripts/lib-source.sh"\necho x\n', True,
                 id="wiki-check/local-sh-sources-lib-source"),
    pytest.param('#!/usr/bin/env bash\n  source "$HOME/x/lib-source.sh"\n', True,
                 id="wiki-check/local-sh-sources-lib-source-source"),
    pytest.param('#!/usr/bin/env bash\ncd "${0%/*}" && . ../lib-source.sh\n', True,
                 id="wiki-check/local-sh-sources-lib-source-after-and"),
    pytest.param('#!/usr/bin/env bash\nset -u; source lib-source.sh\n', True,
                 id="wiki-check/local-sh-sources-lib-source-after-semicolon"),
    pytest.param('#!/usr/bin/env bash\n# once used lib-source.sh\necho "lib-source.sh"; echo . lib\n', False,
                 id="wiki-check/local-sh-plain"),
])
def test_local_sh_lib_source(body, fails, mk, cli):
    """A wiki's local .sh wrapper that sources lib-source.sh (gone from the
    plugin in step K) is a FAIL with the fix; one that only names it, or a
    plain .sh wrapper, isn't."""
    w = mk("lsh")
    t = w / ".claude/sources/types/bookish"
    write(t / "SOURCE.md", (TESTS / "guard-wiki/.claude/sources/types/bookish/SOURCE.md").read_bytes())
    write(t / "fetch.sh", body)
    git(w, "add", "-A")
    git(w, "commit", "-qm", "bookish")
    out = text(wc(cli, w))
    assert "PASS local source type `bookish` is valid" in out, out
    line = ("- FAIL `.claude/sources/types/bookish/fetch.sh` sources lib-source.sh, which the plugin no longer "
            "has. Fix: port it to Python on wrapperlib (`/new-source-type` in a wiki-tools session)\n")
    assert (line in out) == fails, out
    assert ("FAIL" in out) == fails, out


def _fake_python(d, sh, cmd):
    """A folder whose `python3` (sh) and `py.cmd` (Windows) run sh / cmd."""
    write(d / "python3", "#!/bin/sh\n%s\n" % sh).chmod(0o755)
    write(d / "py.cmd", "@%s\r\n" % cmd)
    return d


def _git_only(d):
    """A PATH folder with git and no Python: git's own folder on Windows
    (Git's cmd/ or bin/), a link to git elsewhere."""
    g = shutil.which("git")
    if IS_WIN:
        assert not shutil.which("py", path=os.path.dirname(g)), "git's folder has a py"
        return os.path.dirname(g)
    d.mkdir(parents=True, exist_ok=True)
    os.symlink(g, d / "git")
    return str(d)


@pytest.mark.checks("wiki-check/hooks-python-real")
def test_hooks_python_real(good, cli):
    """The one case with the machine's own `py -3` / `python3` (every other
    wiki-check runs with hook_python's, or in-process with _hooks_probe's
    answer): found, 3.11 or later, as the hooks need it."""
    out = text(wc(cli, good[1], {"PATH": os.environ.get("PATH", "")}))
    assert re.search(r"^- PASS the hooks find Python 3\.[0-9]+\.[0-9]+ ", out, re.M), out


@pytest.mark.checks("wiki-check/hooks-python-found", "wiki-check/hooks-python-old",
                    "wiki-check/hooks-python-fails", "wiki-check/hooks-python-missing")
def test_hooks_python(good, cli, tmp_path, hook_python):
    """Check 10: the Python the hooks start (`py -3` on Windows, `python3`
    elsewhere, from PATH), found, too old, failing or missing; each failure
    with the fix."""
    label = "py -3" if IS_WIN else "python3"
    path = os.environ.get("PATH", "")
    out = text(wc(cli, good[1], hook_python.env()))
    exe = re.escape(posix(sys.executable))
    assert re.search(r"^- PASS the hooks find Python 3\.[0-9]+\.[0-9]+ %s$" % exe, out, re.M), out
    assert "Failures: 0." in out
    old = _fake_python(tmp_path / "old", 'echo "3.9.0 /opt/py/python3"', "echo 3.9.0 /opt/py/python3")
    out = text(wc(cli, good[1], {"PATH": str(old) + os.pathsep + path}))
    assert ("- FAIL the hooks find Python 3.9.0 as `%s` (/opt/py/python3), older than 3.11. Fix: install "
            "Python 3.11" % label) in out
    assert "until then the guard refuses every call and the SessionStart hooks fail" in out
    assert "Failures: 1." in out
    fails = _fake_python(tmp_path / "fails", "exit 1", "exit /b 1")
    out = text(wc(cli, good[1], {"PATH": str(fails) + os.pathsep + path}))
    assert "- FAIL the hooks find no Python as `%s`. Fix: install Python 3.11" % label in out
    out = text(wc(cli, good[1], {"PATH": _git_only(tmp_path / "gitonly")}))
    assert "- FAIL the hooks find no Python as `%s`. Fix: install Python 3.11" % label in out
    if IS_WIN:
        assert ("with its py launcher (a Python without the launcher, from conda, scoop or uv, needs the "
                "launcher installed too)") in out


@pytest.mark.checks("wiki-check/hooks-python-floor")
def test_hooks_python_floor():
    """wiki-check's floor is the one wiki.py's version gate uses."""
    import wiki
    assert wiki_check.FLOOR == wiki.FLOOR



def _append(rel, data):
    return lambda w: write(w / rel, (w / rel).read_bytes() + data.encode())


def _edit(rel, fn):
    return lambda w: write(w / rel, fn((w / rel).read_text()))


def _drop_line(rel, needle):
    return _edit(rel, lambda s: "".join(ln for ln in s.splitlines(True) if needle not in ln))


def _untrack(rel):
    return lambda w: git(w, "rm", "-q", "--cached", rel)


def _code_rules(w, cli=None):
    write(w / ".claude/sources/instances/code.md", "---\nkey: code\ntype: codebase\nroots:\n  - /x/code\n---\n")


SETTINGS = ".claude/settings.json"
CLOUD_MISSING = ('FAIL source permission rules missing from .claude/settings.json: "mcp__Gmail__send_message". '
                 "Fix: add them as `{wiki} sources settings` prints (allow: read and bookkeeping tools, deny: "
                 "forbidden tools); Cloud names (the plugin's sources/connectors.md) go in this wiki's "
                 ".claude/settings.json even when the local names are in ~/.claude/settings.json: a cloud session "
                 "reads no other settings file.\n")
FAULTS = [  # name, change, text
    ("old-import", _append("CLAUDE.md", "@~/src/wiki-tools/schema/wiki-layout.md\n"),
     "FAIL CLAUDE.md still imports the schema by path: @~/src/wiki-tools/schema/wiki-layout.md"),
    ("bad-sync-value", _append("raw/sync-log.md", "last_checked_web: soon\n"), "FAIL `last_checked_web: soon` in raw/sync-log.md"),
    ("missing-permission", _drop_line(SETTINGS, "Bash(git push *)"),
     'FAIL permission rules missing from .claude/settings.json: "Bash(git push *)"'),
    ("plugin-disabled", _edit(SETTINGS, lambda s: s.replace('"wiki@wiki-tools": true', '"wiki@wiki-tools": false')),
     "FAIL plugin `wiki@wiki-tools` is not enabled"),
    ("settings-uncommitted", _untrack(SETTINGS), "FAIL `.claude/settings.json` isn't committed"),
    ("roots-relative", _edit(".claude/sources/instances/scans.md", lambda s: s.replace("  - /x/scans", "  - relative/path")),
     "root 'relative/path' isn't an absolute path"),
    ("no-templates", lambda w: shutil.rmtree(w / "templates"),
     "FAIL folder `templates/` is missing"),
    ("uncommitted-setup", _append("CLAUDE.md", "extra\n"), "FAIL uncommitted setup files: CLAUDE.md"),
    ("lint-error", lambda w: write(w / "wiki/notes/x.md", "---\ntitle: X\ntype: entity\nsources: []\n"
                                   "created: 2026-10-16\nupdated: 2026-10-16\n---\nSee [[nowhere]].\n"),
     "FAIL lint finds 1 structural error(s)"),
    ("instance-uncommitted", _untrack(".claude/sources/instances/scans.md"),
     "FAIL `.claude/sources/instances/scans.md` isn't committed"),
    ("instance-no-sync-line", _drop_line("raw/sync-log.md", "last_checked_scans"),
     "FAIL source `scans` has no `last_checked_scans` line"),
    ("source-rule-missing", _edit(SETTINGS, lambda s: s.replace('"mcp__claude_ai_Gmail__send_message",', "", 1)),
     'FAIL source permission rules missing from .claude/settings.json: "mcp__claude_ai_Gmail__send_message"'),
    # A cloud name (docs/adr.md, 17), with cloud sessions on: the fix says where those lines go.
    ("cloud-rule-missing", lambda w: (_edit(SETTINGS, lambda s: s.replace('"mcp__Gmail__send_message",', "", 1))(w),
                                      cloud_on(w)),
     CLOUD_MISSING),
    ("settings-not-json", _edit(SETTINGS, lambda s: s.replace('"allow": [', '"allow": [,', 1)),
     'FAIL `.claude/settings.json` is not valid JSON: unexpected ","'),
    ("gitignore-sources", _drop_line(".gitignore", "!.claude/sources"), "FAIL `.gitignore` lacks `!.claude/sources/`"),
    ("gitignore-skills", _drop_line(".gitignore", "!.claude/skills"), "FAIL `.gitignore` lacks `!.claude/skills/`"),
    ("instance-invalid", lambda w: write(w / ".claude/sources/instances/bad.md", "---\nkey: bad\ntype: nosuch\n---\n"),
     "FAIL source `bad` doesn't validate: unknown source type 'nosuch'"),
    ("instance-dirty", _append(".claude/sources/instances/scans.md", "\nNotes.\n"),
     "FAIL `.claude/sources/instances/scans.md` has uncommitted changes"),
    ("settings-dirty", _edit(SETTINGS, lambda s: s.replace('"wiki@wiki-tools": true', '"wiki@wiki-tools": true ')),
     "FAIL `.claude/settings.json` has uncommitted changes"),
    ("no-raw-line", _drop_line("raw/sync-log.md", "last_checked_raw"), "FAIL raw/sync-log.md has no `last_checked_raw` line"),
]


@pytest.mark.parametrize("change,want", [pytest.param(c, t, id="wiki-check/" + n) for n, c, t in FAULTS])
def test_fault(change, want, mk, cli, tmp_path):
    w = mk("f")
    change(w)
    # An empty HOME: a reader binding's rules may sit in the user's
    # settings, which would otherwise hide source-rule-missing.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    out = text(wc(cli, w, env=dict(home_env(posix(home)), HOME=posix(home))))
    assert want in out, out


@pytest.mark.checks("wiki-check/cloud-rule-only-in-user")
def test_cloud_rule_only_in_user(mk, cli, tmp_path):
    """A cloud name in the user's settings doesn't count: a cloud session
    reads only the wiki's."""
    w = mk("f2")
    FAULTS[[n for n, *_ in FAULTS].index("cloud-rule-missing")][1](w)
    home = tmp_path / "home"
    write(home / ".claude/settings.json", '{"permissions": {"deny": ["mcp__Gmail__send_message"]}}\n')
    out = text(wc(cli, w, env=dict(home_env(posix(home)), HOME=posix(home))))
    assert CLOUD_MISSING in out, out


@pytest.mark.checks("wiki-check/fault-exits-1")
@pytest.mark.boundary("wiki-check/boundary-fail-exit", "a FAIL: exit 1 through the launcher")
def test_fault_exit(mk, cli):
    w = mk("f1")
    FAULTS[0][1](w)
    assert wc(cli, w).rc == 1


@pytest.mark.checks("wiki-check/broad-cache-rules")
def test_broad_cache_rules(mk, cli):
    """Broader settings rules count."""
    w = mk("f21")
    _code_rules(w)
    dn = _rules(text(cli("sources", "settings", "codebase", cwd=w)), "deny")
    s = (w / SETTINGS).read_text()
    s = s.replace('"allow": [', '"allow": ["Read(~/.cache/wiki-sources/**)", "Edit(~/.cache/wiki-sources/f21/**)",', 1)
    s = s.replace('"deny": [', '"deny": [' + ",".join(dn) + ",", 1)
    write(w / SETTINGS, s)
    git(w, "add", "-A")
    git(w, "commit", "-qm", "code")
    assert "PASS all permission rules of the sources' types are present" in text(wc(cli, w))


@pytest.mark.checks("wiki-check/log-history-not-failure", "wiki-check/log-history-info",
                    "wiki-check/log-uncommitted-counts")
def test_log_history(mk, cli):
    """A past commit that rewrote wiki/log.md isn't a setup failure, only an
    INFO line with its age-out date; an uncommitted rewrite still counts."""
    w = mk("f22")
    log = w / "wiki/log.md"
    when = datetime.date.today() - datetime.timedelta(days=5)
    write(log, log.read_text().replace("Wiki created", "Wiki made"))
    git(w, "commit", "-qam", "Rewrite log", date=when.isoformat() + "T12:00:00")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert "PASS lint finds no structural errors" in out
    assert ("INFO lint flags 1 past commit(s) that rewrote `wiki/log.md`; not a setup failure, "
            "restoring the lines won't clear it, the last ages out on %s"
            % (when + datetime.timedelta(days=30)).isoformat()) in out, out
    write(log, log.read_text().replace("Wiki made", "Wiki made again"))
    out = text(wc(cli, w))
    assert "FAIL lint finds 1 structural error(s). Fix: run /wiki:lint" in out, out
    assert "INFO lint flags 1 past commit(s)" in out


@pytest.mark.parametrize("deny", ["Edit(~/.cache/wiki-sources/**)", "Edit(~/.cache/wiki-sources/f23/code/**)"],
                         ids=["wiki-check/deny-broad", "wiki-check/deny-exact"])
def test_deny_blocks(mk, cli, deny):
    """A deny rule covering a needed allow rule fails: deny wins."""
    w = mk("f23")
    _code_rules(w)
    rules = text(cli("sources", "settings", "codebase", "--key", "code", cwd=w))
    s = (w / SETTINGS).read_text()
    s = s.replace('"allow": [', '"allow": [' + ",".join(_rules(rules, "allow")) + ",", 1)
    s = s.replace('"deny": [', '"deny": ["%s",' % deny + ",".join(_rules(rules, "deny")) + ",", 1)
    write(w / SETTINGS, s)
    git(w, "add", "-A")
    git(w, "commit", "-qm", "deny")
    r = wc(cli, w)
    assert "PASS all permission rules of the sources' types are present" in text(r)
    assert r.rc == 1
    assert ('FAIL source permission rules blocked by a deny rule in .claude/settings.json: '
            '"Edit(~/.cache/wiki-sources/f23/code/**)" (deny "%s")' % deny) in text(r)


@pytest.mark.checks("wiki-check/stray-markdown", "wiki-check/stray-markdown-not-failure")
def test_stray_markdown(mk, cli):
    """Tracked Markdown outside the layout is listed as INFO, not a failure;
    the layout's folders, work/, dot folders and dot files, untracked files
    and the root's CLAUDE.md, README.md and open-questions.md aren't."""
    w = mk("f24")
    for rel in ("draft.md", "notes/mail.MD", "notes/CLAUDE.md", "README.md", "open-questions.md", "work/deck.md",
                "raw/note.md", "outputs/r.md", ".hidden.md", "notes/.drafts/x.md", "notes/a.txt"):
        write(w / rel, "Draft.\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "more")
    write(w / "untracked.md", "x\n")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert ("INFO 3 Markdown file(s) outside the wiki layout: `draft.md` `notes/CLAUDE.md` `notes/mail.MD`. "
            "Move each to `work/` (drafts) or `raw/` (source material), or delete it") in out, out
    assert "Failures: 0." in out


@pytest.mark.checks("wiki-check/copilot-reads-broken-row", "wiki-check/copilot-reads-not-failure")
def test_copilot_reads_broken_row(mk, tmp_path, monkeypatch):
    """A row of the plugin's sources/copilot-reads.md that opens nothing is
    a WARN (the plugin's to fix; the wiki isn't broken), one per row; the
    shipped file gives none."""
    monkeypatch.chdir(mk("f26"))
    c = wiki_check.Check(posix(PLUGIN))
    assert c.run() == 0
    assert not [ln for ln in c.out if "copilot-reads" in ln], c.out
    p = copytree(PLUGIN, tmp_path / "plugin")
    write(p / "sources/copilot-reads.md", "---\nservers:\n  - server=a tools=x\n  - server=b tools=\n"
          "  - server=a tools=y\n---\n")
    c = wiki_check.Check(posix(p))
    assert c.run() == 0
    warns = [ln for ln in c.out if "copilot-reads" in ln]
    assert warns == [
        "- WARN the plugin's sources/copilot-reads.md: servers item 'server=b tools=' must be 'server=<key> "
        "tools=<tool>[,<tool>...]' with an optional ' connector=<prefix><hex>-'; its tools don't pass; update "
        "or reinstall the wiki plugin",
        "- WARN the plugin's sources/copilot-reads.md: server 'a' is listed again in 'server=a tools=y'; that "
        "row's tools don't pass; update or reinstall the wiki plugin"], warns


@pytest.mark.checks("wiki-check/lint-internal-error")
def test_lint_failure_is_named(mk, monkeypatch):
    """A bug in lint is a failure that names the error, on one line."""
    def boom(*_args):
        raise RuntimeError("no\nluck")
    monkeypatch.setattr(lint, "report", boom)
    monkeypatch.chdir(mk("f25"))
    c = wiki_check.Check(posix(PLUGIN))
    c.run()
    assert any(ln.startswith("- FAIL lint didn't run (internal error: RuntimeError: no luck). Fix: ")
               for ln in c.out), c.out


@pytest.mark.checks("wiki-check/outside-git")
@pytest.mark.boundary("wiki-check/boundary-outside-git", "a refusal before any check: exit 1, its one line on stderr, nothing on stdout")
def test_outside_git(cli, tmp_path):
    (tmp_path / "plain").mkdir()
    r = wc(cli, tmp_path / "plain", {"GIT_CEILING_DIRECTORIES": posix(tmp_path)})
    assert r.rc == 1
    assert r.out == b"", r
    assert text(r) == "wiki-check: not inside a git repo; run from a wiki.\n"


@pytest.mark.checks("wiki-check/outside-git-plugin-enabled", "wiki-check/outside-git-plugin-disabled")
def test_outside_git_not_initialised(cli, tmp_path):
    """No repo yet, but the folder's settings enable the plugin: point to /wiki:init."""
    w = tmp_path / "new"
    env = {"GIT_CEILING_DIRECTORIES": posix(tmp_path)}
    write(w / SETTINGS, '{"enabledPlugins": {"wiki@wiki-tools": true}}\n')
    r = wc(cli, w, env)
    assert r.rc == 1
    assert text(r) == ("wiki-check: not inside a git repo, but `.claude/settings.json` here enables the wiki "
                       "plugin: this wiki isn't initialised yet. Run (or finish) `/wiki:init`.\n")
    write(w / SETTINGS, '{"enabledPlugins": {"wiki@wiki-tools": false}}\n')
    assert text(wc(cli, w, env)) == "wiki-check: not inside a git repo; run from a wiki.\n"


# --- the save config (save) ----------------------------------------------------

SAVE = ".claude/settings.wiki.json"
SAVE_GOOD = '{"save": {"enabled": true, "url": "https://example.com/wiki.git", "base": "main"}}\n'


@pytest.mark.checks("wiki-check/save-off", "wiki-check/save-gitignore-line")
def test_save_off(good, cli):
    out = text(wc(cli, good[1]))
    assert "- INFO saving to the wiki's remote is off (no `.claude/settings.wiki.json`)" in out
    assert ("- INFO `.gitignore` lacks `!.claude/settings.wiki.json`, so it can't be committed; add the line "
            "before turning saving or cloud sessions on") in out
    assert "Failures: 0." in out


def _saving(w, cfg=SAVE_GOOD, attrs=True, commit=True):
    write(w / ".gitignore", (w / ".gitignore").read_text() + "!" + SAVE + "\n")
    write(w / SAVE, cfg)
    if attrs:
        write(w / ".gitattributes", "wiki/log.md  merge=union\n")
    if commit:
        git(w, "add", "-A")
        git(w, "commit", "-qm", "save")


@pytest.mark.checks("wiki-check/save-on", "wiki-check/save-committed")
def test_save_on(mk, cli):
    w = mk("s1")
    _saving(w)
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert "- PASS saving is on: `main` at https://example.com/wiki.git" in out
    assert "- PASS `.claude/settings.wiki.json` is committed" in out
    assert "settings.wiki.json`, so" not in out and "merge=union" not in out
    assert "INFO saving to the wiki's remote is off" not in out


@pytest.mark.checks("wiki-check/save-gitattributes-line")
def test_save_no_union(mk, cli):
    w = mk("s2")
    _saving(w, attrs=False)
    r = wc(cli, w)
    assert r.rc == 0
    assert "- INFO `.gitattributes` lacks `wiki/log.md merge=union`" in text(r)


@pytest.mark.checks("wiki-check/gitattributes-lf-line")
def test_gitattributes_lf_line(mk, cli):
    w = mk("lf1")
    r = wc(cli, w)
    assert r.rc == 0
    assert "- INFO `.gitattributes` lacks `* text=auto eol=lf`" in text(r)
    write(w / ".gitattributes", "*  text=auto   eol=lf\n")
    r = wc(cli, w)
    assert r.rc == 0
    assert "text=auto eol=lf" not in text(r)


@pytest.mark.parametrize("cfg,want", [
    # Each field's refusals are save.validate's, tested in test_save.py
    # (save/refuse-*): here, that they reach the check, with its fix.
    pytest.param('{"save": {"enabled": "yes", "url": "git@example.com:w.git", "base": "-x", '
                 '"content_paths": "wiki/"}}\n',
                 "- FAIL `.claude/settings.wiki.json` is invalid: `save.enabled` must be true or false; "
                 "`save.base` must be a branch name; `save.content_paths` must be a list of paths. "
                 "Fix: correct it (you, not Claude)", id="wiki-check/save-bad-fields"),
    pytest.param("{enabled}\n", "- FAIL `.claude/settings.wiki.json` is not valid JSON: ",
                 id="wiki-check/save-not-json"),
    pytest.param('[{"save": {"enabled": true}}]\n',
                 "- FAIL `.claude/settings.wiki.json` is invalid: not a JSON object", id="wiki-check/save-not-object"),
    pytest.param('{"save": true}\n',
                 "- FAIL `.claude/settings.wiki.json` is invalid: `save` must be a JSON object",
                 id="wiki-check/save-section-not-object"),
    pytest.param('{"save": {"enabled": false, "url": "ssh://git@example.com/w.git", "base": "main", "push": 1}}\n',
                 "- INFO `.claude/settings.wiki.json` has unknown key(s) `save.push`; saving ignores them",
                 id="wiki-check/save-unknown-key"),
    pytest.param('{"save": {"enabled": false, "url": "ssh://git@example.com/w.git", "base": "main"}}\n',
                 "- INFO saving to the wiki's remote is off (`save.enabled` is false",
                 id="wiki-check/save-disabled"),
    pytest.param('{"later": {"x": 1}}\n',
                 "- INFO saving to the wiki's remote is off (no `save` section in `.claude/settings.wiki.json`)",
                 id="wiki-check/save-no-section"),
])
def test_save_config(cfg, want, mk, cli):
    w = mk("s3")
    _saving(w, cfg)
    assert want in text(wc(cli, w))


@pytest.mark.checks("wiki-check/save-other-sections-ignored")
def test_save_other_sections(mk, cli):
    """Other top-level keys are reserved for later features: no message."""
    w = mk("s5")
    _saving(w, '{"later": {"x": 1}, "save": {"enabled": true, "url": "https://example.com/wiki.git", '
               '"base": "main"}}\n')
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert "- PASS saving is on: `main` at https://example.com/wiki.git" in out
    assert "later" not in out and "unknown" not in out


@pytest.mark.checks("wiki-check/save-flat-format")
def test_save_flat_format(mk, cli):
    """The first, flat format: saving is off, and a FAIL says to move the
    fields under `save`."""
    w = mk("s6")
    _saving(w, SAVE_GOOD.replace('{"save": ', "")[:-2] + "\n")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 1, out
    assert "- INFO saving to the wiki's remote is off (no `save` section in `.claude/settings.wiki.json`)" in out
    assert ("- FAIL `.claude/settings.wiki.json` has `enabled` `url` `base` at its top level, where saving "
            "ignores them. Fix: move them into a `save` object (you, not Claude)") in out
    assert "saving is on" not in out


@pytest.mark.checks("wiki-check/save-uncommitted", "wiki-check/save-dirty")
def test_save_uncommitted(mk, cli):
    w = mk("s4")
    _saving(w, commit=False)
    out = text(wc(cli, w))
    assert "- FAIL `.claude/settings.wiki.json` isn't committed" in out
    git(w, "add", "-A")
    git(w, "commit", "-qm", "save")
    write(w / SAVE, SAVE_GOOD.replace("main", "trunk"))
    assert "- FAIL `.claude/settings.wiki.json` has uncommitted changes" in text(wc(cli, w))


# --- cloud sessions (the `cloud` section, wiki_settings.report) -------------------

CLOUD_INFO = ("- INFO cloud sessions are off (%s); turn them on only for a wiki that runs at claude.ai/code or in a "
              "routine (the plugin's cloud/SETUP.md); `{wiki} sources check-settings` lists cloud-name rules no "
              "longer needed\n")
CLOUD_PASS = "- PASS cloud sessions are on (the committed `.claude/settings.wiki.json`)\n"


@pytest.mark.parametrize("cfg,want,rc", [
    pytest.param(None, CLOUD_INFO % "no committed .claude/settings.wiki.json", 0, id="wiki-check/cloud-no-file"),
    pytest.param('{"cloud": {"enabled": true}}\n', CLOUD_PASS, 0, id="wiki-check/cloud-on"),
    pytest.param(SAVE_GOOD, CLOUD_INFO % "no `cloud` section in the committed .claude/settings.wiki.json", 0,
                 id="wiki-check/cloud-no-section"),
    pytest.param('{"cloud": {"enabled": false}}\n',
                 CLOUD_INFO % "`cloud.enabled` isn't true in the committed .claude/settings.wiki.json", 0,
                 id="wiki-check/cloud-disabled"),
    pytest.param('{"cloud": {"enabled": "true"}}\n',
                 "- FAIL `.claude/settings.wiki.json` is invalid: `cloud.enabled` must be true or false. Fix: "
                 "correct it (you, not Claude); until then cloud sessions are off\n", 1,
                 id="wiki-check/cloud-enabled-not-boolean"),
    pytest.param('{"cloud": "on"}\n',
                 "- FAIL `.claude/settings.wiki.json` is invalid: `cloud` must be a JSON object. Fix: "
                 "correct it (you, not Claude); until then cloud sessions are off\n", 1,
                 id="wiki-check/cloud-not-object"),
    pytest.param('{"cloud": {"enabled": true, "x": 1}}\n',
                 CLOUD_PASS + "- INFO `.claude/settings.wiki.json` has unknown key(s) `cloud.x`; cloud sessions "
                 "ignore them\n", 0, id="wiki-check/cloud-unknown-key"),
])
def test_cloud(cfg, want, rc, mk, cli):
    """The setting's line, from HEAD's file, after the save config's."""
    w = mk("c0")
    if cfg is not None:
        _saving(w, cfg)
    r = wc(cli, w)
    out = text(r)
    assert r.rc == rc, out
    assert want in out, out
    assert out.index(want) > out.index("settings.wiki.json`"), out
    assert "this session" not in out and "working-tree" not in out, out


@pytest.mark.checks("wiki-check/cloud-not-json-one-fail")
def test_cloud_not_json(mk, cli):
    """The file's JSON error is save_config's FAIL; the cloud line only says off."""
    w = mk("c1")
    _saving(w, "{enabled}\n")
    out = text(wc(cli, w))
    assert CLOUD_INFO % "the committed .claude/settings.wiki.json is not UTF-8 JSON" in out, out
    assert out.count("- FAIL ") == 1, out


@pytest.mark.checks("wiki-check/cloud-worktree-on", "wiki-check/cloud-worktree-off")
def test_cloud_worktree_differs(mk, cli):
    """Only the committed file counts; an uncommitted copy that turns cloud
    sessions on or off is named, beside the FAIL for the uncommitted file."""
    w = mk("c2")
    _saving(w, '{"cloud": {"enabled": false}}\n')
    write(w / SAVE, '{"cloud": {"enabled": true}}\n')
    out = text(wc(cli, w))
    assert CLOUD_INFO % "`cloud.enabled` isn't true in the committed .claude/settings.wiki.json" in out, out
    assert ("- INFO the working-tree `.claude/settings.wiki.json` turns cloud sessions on, the committed one "
            "doesn't: commit it (you, not Claude); only the committed file counts\n") in out, out
    assert "- FAIL `.claude/settings.wiki.json` has uncommitted changes" in out, out
    git(w, "commit", "-qam", "on")
    write(w / SAVE, '{"cloud": {"enabled": false}}\n')
    out = text(wc(cli, w))
    assert CLOUD_PASS in out, out
    assert "- INFO the working-tree `.claude/settings.wiki.json` turns cloud sessions off, the committed" in out, out


@pytest.mark.checks("wiki-check/cloud-session-off", "wiki-check/cloud-session-on")
def test_cloud_session(mk, cli):
    """In a cloud session with cloud sessions off, one more INFO: no source
    runs here; none with them on, and none locally."""
    line = "- INFO no source runs in this session: cloud sessions are off for this wiki\n"
    w = mk("c3")
    assert line not in text(wc(cli, w))
    assert line in text(wc(cli, w, {"CLAUDE_CODE_REMOTE": "TRUE"}))
    cloud_on(w)
    out = text(wc(cli, w, {"CLAUDE_CODE_REMOTE": "true"}))
    assert CLOUD_PASS in out and line not in out, out


@pytest.mark.checks("wiki-check/cloud-on-helper", "wiki-check/cloud-on-keeps-save")
def test_cloud_on_helper(mk, cli):
    """conftest's cloud_on: the wiki passes with the file committed (the
    .gitignore line added, as the good wiki ignores .claude/*), and an
    existing `save` section is kept."""
    w = mk("c4")
    cloud_on(w)
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert CLOUD_PASS in out and "- PASS `.claude/settings.wiki.json` is committed" in out, out
    assert (w / ".gitignore").read_text().endswith("\n!.claude/settings.wiki.json\n")
    w = mk("c5")
    _saving(w)
    cloud_on(w)
    out = text(wc(cli, w))
    assert CLOUD_PASS in out and "- PASS saving is on: `main` at https://example.com/wiki.git" in out, out
    assert (w / ".gitignore").read_text().count("!.claude/settings.wiki.json") == 1


# --- the wiki's settings denies as the guard reads them (wiki_settings.report) ---

def _deny_lines(w, *rules):
    st = w / ".claude/settings.json"
    data = json.loads(st.read_text(encoding="utf-8"))
    data["permissions"]["deny"] += list(rules)
    write(st, json.dumps(data, indent=2) + "\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "deny")


@pytest.mark.checks("wiki-check/settings-denies-unenforced")
def test_settings_denies_unenforced(mk, cli):
    """INFO for the wiki's deny lines the guard doesn't enforce (only
    Claude Code holds them); none for the template's or shell and MCP rules."""
    w = mk("sd0")
    out = text(wc(cli, w))
    assert "only Claude Code holds" not in out, out
    _deny_lines(w, "Read(./secret/**)", "WebFetch", "Bash(rm *)", "mcp__zz_srv__wipe")
    write(w / ".claude/settings.local.json", '{"permissions": {"deny": ["Edit(./x/**)", "WebFetch"]}}\n')
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert ("- INFO deny rules in the wiki's settings that only Claude Code holds (the wiki guard enforces "
            "Bash(...), PowerShell(...) and mcp__ rules in both clients; Copilot CLI reads no settings deny): "
            '"Read(./secret/**)" "WebFetch" "Edit(./x/**)"\n') in out, out


@pytest.mark.checks("wiki-check/settings-local-broken")
def test_settings_local_broken(mk, cli):
    """A settings file the guard can't use is a FAIL naming it: the guard
    treats the wiki as broken."""
    w = mk("sd1")
    write(w / ".claude/settings.local.json", '{"permissions": {"deny": "Bash(rm *)"}}\n')
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 1, out
    assert ("- FAIL `.claude/settings.local.json` can't be used by the wiki guard: it isn't a JSON object whose "
            "`permissions.deny` is a list of UTF-8 strings; until it is fixed, the guard refuses every shell command "
            "and Write/Edit but a few read-only diagnostics, and Copilot MCP tools no binding opens. Fix: correct it in an editor (you, not Claude)\n") in out, out
    write(w / ".claude/settings.local.json", "{\n")
    assert "- FAIL `.claude/settings.local.json` can't be used by the wiki guard: it isn't UTF-8 JSON;" in text(wc(cli, w))
    # A lone surrogate in a deny line: the file is broken, wiki-check runs on.
    write(w / ".claude/settings.local.json", '{"permissions": {"deny": ["Read(\\ud800)"]}}\n')
    r = wc(cli, w)
    assert r.rc == 1 and "can't be used by the wiki guard: it isn't a JSON object whose `permissions.deny` is a " \
        "list of UTF-8 strings" in text(r), text(r)
    assert "Traceback" not in text(r)


WIDE = ("- INFO the wiki guard matches the settings' Bash(...) and PowerShell(...) deny rules anywhere in a command: "
        "`Bash(rm *)` also refuses `git rm`; rephrase a command a rule wasn't written for\n")


@pytest.mark.checks("wiki-check/settings-denies-wide")
def test_settings_denies_wide(mk, cli):
    """The widening note, only for a shell deny the guard enforces beyond the
    settings template's own (Bash(git push *))."""
    w = mk("sd2")
    assert WIDE not in text(wc(cli, w))
    _deny_lines(w, "Read(./x/**)", "mcp__zz_srv__wipe")
    assert WIDE not in text(wc(cli, w))
    _deny_lines(w, "Bash(rm *)")
    assert WIDE in text(wc(cli, w))


# --- Copilot's saved approvals (#311, copilot_allows.report) --------------------

def _approvals_line(w, cli, env):
    return [ln for ln in text(wc(cli, w, env)).split("\n") if "Copilot's saved approvals" in ln]


@pytest.mark.checks("wiki-check/copilot-approvals-no-folder", "wiki-check/copilot-approvals-missing",
                    "wiki-check/copilot-approvals-complete", "wiki-check/copilot-approvals-unreadable",
                    "wiki-check/copilot-approvals-in-session", "wiki-check/copilot-approvals-git-call",
                    "wiki-check/copilot-approvals-malformed-approval")
@pytest.mark.usefixtures("real_git")
def test_copilot_approvals(mk, cli, tmp_path, monkeypatch):
    """No Copilot folder: no line. Approvals missing: INFO with the terminal
    line, also inside a session (read-only: only the write command refuses
    there), never a failure. After `copilot-allows --write`: OK. A file it
    can't read: INFO with why. A Copilot folder costs one git call (the key)."""
    w = mk("ca0")
    cop = tmp_path / "cop"
    env = dict(_empty_home(tmp_path), COPILOT_HOME=posix(cop))
    assert _approvals_line(w, cli, env) == []
    cop.mkdir()
    line = "%s copilot-allows --write" % save.wiki_call(save.call_root(posix(PLUGIN))[0])
    want = ["- INFO Copilot's saved approvals lack 3 approvals the wiki's allows and bindings give; Copilot will ask "
            "for them. Run in a terminal outside the session, from inside the wiki: `%s`" % line]
    assert _approvals_line(w, cli, env) == want
    r = wc(cli, w, dict(env, CLAUDECODE="1"))
    assert r.rc == 0 and want[0] + "\n" in text(r), text(r)
    assert not (cop / "permissions-config.json").exists()
    assert cli("copilot-allows", "--write", cwd=w, env=env).rc == 0
    assert _approvals_line(w, cli, env) == ["- PASS Copilot's saved approvals (%s) have the wiki's allows"
                                            % posix(cop / "permissions-config.json")]
    before = (cop / "permissions-config.json").read_bytes()
    write(cop / "permissions-config.json", "{")
    r = wc(cli, w, env)
    assert r.rc == 0, text(r)
    got = _approvals_line(w, cli, env)
    assert len(got) == 1 and got[0].startswith("- INFO Copilot's saved approvals can't be compared with the wiki's "
                                               "allows: %s isn't UTF-8 JSON (" % posix(cop / "permissions-config.json")), got
    assert got[0].endswith(").") and "nothing written" not in got[0], got
    raw = json.dumps({"locations": {"/x.invalid": {"tool_approvals": [{"kind": "mcp", "serverName": [1], "toolName": "x"}]}}})
    write(cop / "permissions-config.json", raw)
    r = wc(cli, w, env)
    got = _approvals_line(w, cli, env)
    assert r.rc == 0 and "internal error" not in text(r) and len(got) == 1, text(r)
    assert got[0].startswith("- INFO Copilot's saved approvals can't be compared") and "isn't the shape Copilot writes" in got[0], got
    write(cop / "permissions-config.json", before.decode())
    _, calls = _counted(cli, w, monkeypatch, env)
    assert len([c for c in calls if not c[1].startswith("--git-dir=")]) == GIT_CALLS + 1, calls


# --- phase 1c: the guard section, the marketplace, stale rules, the root --------

def _empty_home(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    return dict(home_env(posix(home)), HOME=posix(home))


@pytest.mark.checks("wiki-check/marketplace-template")
def test_marketplace_template():
    """The settings template carries the marketplace entry wiki-check asks for."""
    tpl = json.loads((PLUGIN / "templates/project-settings.json").read_text(encoding="utf-8"))
    assert tpl["extraKnownMarketplaces"] == wiki_check.MARKETPLACE
    assert tpl["enabledPlugins"] == {"wiki@wiki-tools": True}


@pytest.mark.checks("wiki-check/marketplace-present", "wiki-check/marketplace-missing")
def test_marketplace(good, mk, cli):
    """A wiki made from the template has the entry; without it, an INFO with
    the lines to add, not a failure."""
    assert "extraKnownMarketplaces" not in text(wc(cli, good[1]))
    w = mk("m1")
    s = json.loads((w / SETTINGS).read_text())
    del s["extraKnownMarketplaces"]
    write(w / SETTINGS, json.dumps(s, indent=2) + "\n")
    git(w, "commit", "-qam", "no marketplace")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0, out
    assert ("- INFO `.claude/settings.json` has no `extraKnownMarketplaces.wiki-tools`, so Claude Code on a "
            "machine that hasn't added the marketplace can't find the plugin from the wiki (Copilot CLI ignores the "
            "entry); add `\"extraKnownMarketplaces\": {\"wiki-tools\": {\"source\": {\"source\": \"github\", \"repo\": "
            "\"draitchbar/wiki-tools\"}}}` at its top level, as the settings template has it, and commit it "
            "(you, not Claude)\n") in out, out


@pytest.mark.checks("wiki-check/stale-launcher-rule", "wiki-check/stale-not-failure")
def test_stale_read_sh(mk, cli, tmp_path):
    """local-folder's old read.sh allow rule (its contract's read_tools are
    empty now: the call form needs no rule) is reported as no longer
    needed, as INFO; the wiki still passes."""
    env = _empty_home(tmp_path)
    # Nor are gmail's cloud-name allow lines, with cloud sessions off (stale
    # counts them as needed with cloud sessions on; check-settings lists them).
    out = text(wc(cli, mk("st0"), env))
    assert '"mcp__Gmail__search_threads"' in (tmp_path / "st0" / SETTINGS).read_text(), out
    assert "allow rules in .claude/settings.json no longer needed" not in out and "cloud sessions are off" in out, out
    w = mk("st1")
    s = (w / SETTINGS).read_text().replace('"allow": [', '"allow": ["Bash(bash */sources/local-folder/read.sh *)", ', 1)
    write(w / SETTINGS, s)
    git(w, "commit", "-qam", "old rule")
    r = wc(cli, w, env)
    out = text(r)
    assert r.rc == 0, out
    assert ('- INFO allow rules in .claude/settings.json no longer needed (no source uses them; a script run '
            'as `{wiki} ...` needs no rule): "Bash(bash */sources/local-folder/read.sh *)"; remove any that '
            "nothing else needs\n") in out, out


def _with_code(w, cli, allow=()):
    """A codebase instance (root /x/code, not on this machine) with its
    settings rules, plus the allow rules given; committed."""
    _code_rules(w)
    _append("raw/sync-log.md", "last_checked_code: never\n")(w)
    rules = text(cli("sources", "settings", "codebase", "--key", "code", cwd=w))
    s = (w / SETTINGS).read_text()
    s = s.replace('"allow": [', '"allow": [' + ",".join(['"%s"' % a for a in allow] + _rules(rules, "allow")) + ",", 1)
    s = s.replace('"deny": [', '"deny": [' + ",".join(_rules(rules, "deny")) + ",", 1)
    write(w / SETTINGS, s)
    git(w, "add", "-A")
    git(w, "commit", "-qm", "code")


NO_ROOT_INFO = ("- INFO source `%s` (type %s) isn't available here: no root is on this machine; to use it here, add "
                "this machine's path to its roots: (drafted, installed with {wiki} install-source-file, committed), "
                "see {wiki} sources contract %s\n")


@pytest.mark.checks("wiki-check/no-root-here-info", "wiki-check/no-root-one-of-two")
def test_no_root_here(mk, cli, tmp_path):
    """An access: filesystem instance none of whose roots is on this machine
    (whatever its type) gets an INFO line with the setup step, and the wiki
    still passes; with one root here nothing is said."""
    w = mk("nr")
    _with_code(w, cli)
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0 and "Failures: 0" in out, out
    for k, t in (("code", "codebase"), ("scans", "local-folder")):
        assert "- PASS source `%s` (type %s) is valid\n" % (k, t) + NO_ROOT_INFO % (k, t, t) in out, out
    here = tmp_path / "clone"
    here.mkdir()
    for k in ("code", "scans"):
        f = w / (".claude/sources/instances/%s.md" % k)
        write(f, f.read_text().replace("roots:\n", "roots:\n  - /x/elsewhere\n  - %s\n" % posix(here), 1))
    git(w, "commit", "-qam", "this machine's roots")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0 and "- PASS source `code` (type codebase) is valid\n" in out, out
    assert "isn't available here" not in out, out


@pytest.mark.checks("wiki-check/no-root-platform-first")
def test_no_root_unsupported_platform(mk, monkeypatch):
    """On a platform the type doesn't support, only the platform line: the
    setup step wouldn't help (the order of `sources`)."""
    monkeypatch.setattr(wiki_check.sources, "platform", lambda: "macos")
    monkeypatch.chdir(mk("np"))
    c = wiki_check.Check(posix(PLUGIN))
    c.run()
    out = "".join(ln + "\n" for ln in c.out)
    assert ("- PASS source `scans` (type local-folder) is valid\n- INFO source `scans` (type local-folder) isn't "
            "available on macos; it supports linux windows\n") in out, out
    assert "isn't available here" not in out, out


@pytest.mark.checks("wiki-check/no-root-cloud-off", "wiki-check/no-root-cloud-on")
def test_no_root_cloud(mk, cli):
    """In a cloud session with cloud sessions off no source runs (5c says
    so): no line per source; with them on, the line as locally."""
    line = NO_ROOT_INFO % ("scans", "local-folder", "local-folder")
    w = mk("nc0")
    out = text(wc(cli, w, {"CLAUDE_CODE_REMOTE": "true"}))
    assert "- INFO no source runs in this session: cloud sessions are off for this wiki\n" in out, out
    assert "- PASS source `scans` (type local-folder) is valid\n" in out and line not in out, out
    cloud_on(w)
    out = text(wc(cli, w, {"CLAUDE_CODE_REMOTE": "true"}))
    assert CLOUD_PASS in out and line in out, out


@pytest.mark.checks("wiki-check/no-root-tools-type-unaffected")
def test_no_root_tools_type(mk, cli):
    """An access: tools instance's roots are remote paths: no such line."""
    w = mk("nt")
    shell = "Bash(bash ~/.claude/skills/example-drive/drive.sh *)"
    write(w / ".claude/sources/instances/drive.md",
          "---\nkey: drive\ntype: proton-files\nroots:\n  - /my-files/Projects/alpha\nstate:\n  - last_checked\n"
          "reader:\n%s---\n" % "".join("  - %s: %s\n" % (o, shell) for o in
                                       ("changed since", "list folder", "info", "size", "download")))
    out = text(wc(cli, w))
    assert "- PASS source `drive` (type proton-files) is valid\n" in out, out
    assert "`drive` (type proton-files) isn't available" not in out, out
    assert NO_ROOT_INFO % ("scans", "local-folder", "local-folder") in out, out


@pytest.mark.checks("wiki-check/stale-codebase-sh-rules")
def test_stale_codebase_sh(mk, cli, tmp_path):
    """The allow rules of codebase's retired bash wrappers (its contract
    lists none since step K2) are reported as no longer needed, as INFO."""
    w = mk("sc")
    old = ["Bash(bash */sources/codebase/git.sh *)", "Bash(bash */sources/codebase/gh.sh *)"]
    _with_code(w, cli, old)
    r = wc(cli, w, _empty_home(tmp_path))
    out = text(r)
    assert r.rc == 0, out
    assert ("- INFO allow rules in .claude/settings.json no longer needed (no source uses them; a script run "
            "as `{wiki} ...` needs no rule):%s; remove any that nothing else needs\n"
            % "".join(' "%s"' % o for o in old)) in out, out


@pytest.mark.checks("wiki-check/local-sh-run-hint")
def test_local_sh_run_hint(mk, cli):
    """A local type's .sh wrapper whose contract still has the plain Bash
    rule gets an INFO line naming the call form; without the rule, none."""
    w = mk("rh")
    t = w / ".claude/sources/types/bookish"
    src = (TESTS / "guard-wiki/.claude/sources/types/bookish/SOURCE.md").read_text()
    rule = "  - Bash(bash .claude/sources/types/bookish/fetch.sh *)\n"
    assert rule in src
    write(t / "SOURCE.md", src)
    write(t / "fetch.sh", "#!/usr/bin/env bash\necho x\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "bookish")
    line = ("- INFO local source type `bookish`: `fetch.sh` also runs as `{wiki} run bookish fetch.sh <arguments>`, "
            "from any shell and with no permission rule; its contract can name that form and drop the Bash rule\n")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0 and "- PASS local source type `bookish` is valid\n" + line in out, out
    write(t / "SOURCE.md", src.replace(rule, "", 1))
    git(w, "commit", "-qam", "call form")
    r = wc(cli, w)
    out = text(r)
    assert r.rc == 0 and "- PASS local source type `bookish` is valid\n" in out, out
    assert "also runs as" not in out, out
    # Another script's rule with the same folder and file name, or the path as an argument: not this wrapper's.
    write(t / "SOURCE.md", src.replace(rule, "  - Bash(bash ~/.claude/skills/bookish/fetch.sh *)\n"
                                       "  - Bash(bash ~/tools/run.sh .claude/sources/types/bookish/fetch.sh *)\n", 1))
    git(w, "commit", "-qam", "other rules")
    out = text(wc(cli, w))
    assert "- PASS local source type `bookish` is valid\n" in out and "also runs as" not in out, out


GUARD_SECTION = ("## Wiki guard\n\nIf your context lacks the line `Wiki guard: active`, the wiki plugin didn't load: "
                 "do no wiki work, say so, and stop.\n\n")


@pytest.mark.checks("wiki-check/guard-section-missing", "wiki-check/guard-section-present")
def test_guard_section(mk, cli):
    """CLAUDE.md without init's `## Wiki guard` section (its heading and the
    marker line it names): INFO; with it, nothing."""
    w = mk("g1")
    out = text(wc(cli, w))
    assert ("- INFO CLAUDE.md lacks the `## Wiki guard` section (the first one in /wiki:init's CLAUDE.md "
            "template): without it a session the wiki plugin didn't load doesn't stop") in out, out
    assert "Failures: 0." in out
    cm = w / "CLAUDE.md"
    write(cm, cm.read_text().replace("## Purpose", GUARD_SECTION + "## Purpose"))
    git(w, "commit", "-qam", "guard section")
    assert "Wiki guard" not in text(wc(cli, w))
    # The heading without the marker line isn't the section.
    write(cm, cm.read_text().replace("`Wiki guard: active`", "the marker"))
    git(w, "commit", "-qam", "no marker")
    assert "INFO CLAUDE.md lacks the `## Wiki guard` section" in text(wc(cli, w))


def _root_line(root, commit):
    return "- INFO plugin root `%s`, commit `%s`" % (root, commit)


@pytest.mark.checks("wiki-check/plugin-root")
def test_plugin_root(good, cli):
    """The last line: the plugin root as the call form names it (C:/... on
    Windows), its commit, and nothing else (no start-command advice); not
    a failure."""
    out = text(wc(cli, good[1]))
    assert out.rstrip("\n").split("\n")[-1] == _root_line(posix(PLUGIN), session_start.commit(posix(PLUGIN))), out
    assert "Failures: 0." in out


@pytest.mark.checks("wiki-check/plugin-root-call-form")
def test_plugin_root_call_form(good, run):
    """Through the call form (no --plugin: wiki.py's own folder) the root is
    printed as the call form names it."""
    r = run([sys.executable, "-I", "-S", "-X", "utf8", posix(SCRIPTS / "wiki.py"), "wiki-check"], cwd=good[1])
    assert "- INFO plugin root `%s`, commit `" % posix(PLUGIN) in r.out.decode("utf-8"), r


@pytest.mark.checks("wiki-check/plugin-root-quote")
def test_plugin_root_quote(good, tmp_path, monkeypatch):
    """A plugin root holding a ' has no call form: a FAIL (the session
    context says no call is possible)."""
    plug = posix(copytree(PLUGIN, tmp_path / "it's" / "wiki"))
    monkeypatch.chdir(good[1])
    c = wiki_check.Check(plug)
    assert c.run() == 1
    assert c.out[-1] == ("- FAIL the plugin root %s holds a quote mark (' or a typographic one) or a control character, so no session can run the "
                         "wiki's scripts (the session context says no call is possible). Fix: install the "
                         "plugin's marketplace in a folder without a ' (on Windows, on a local drive), then "
                         "re-run wiki-check" % plug), c.out


@pytest.mark.checks("wiki-check/plugin-root-not-drive")
@pytest.mark.parametrize("root", ["//server/share/plugins/wiki", "//?/C:/plugins/wiki"])
def test_plugin_root_not_drive(root, good, monkeypatch):
    """On Windows a network or \\\\?\\ root has no call form (the guard takes
    only a drive path): a FAIL, as the context's header says."""
    monkeypatch.chdir(good[1])
    c = wiki_check.Check(posix(PLUGIN))
    c.plugin_shown = root
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        c.plugin_root()
    assert c.out == ["- FAIL the plugin root %s is not on a drive (a network or \\\\?\\ path), so no session can "
                     "run the wiki's scripts (the session context says no call is possible). Fix: install the "
                     "plugin's marketplace in a folder without a ' (on Windows, on a local drive), then re-run "
                     "wiki-check" % root]
    assert c.fails == 1


# A contract's recommended_tools (gmail: the cache Edit rule for its
# download attachment operation): WARN when the instance binds the
# operation, INFO otherwise, never a failure; met by the wiki's settings
# or by the instance's reader_allow (then a required rule).

REC = ("`gmail`: without the cache rule a download whose path needs a path file prompts, and an unattended run "
       "is denied it; rebind with `/wiki:bind-reader gmail` (its `reader_allow` item: "
       "`Edit(~/.cache/wiki-sources/*/*/**)`), or add the settings line `{wiki} sources settings gmail --key "
       "gmail` prints\n")
GMAIL_INST = ".claude/sources/instances/gmail.md"


def _commit(w, msg):
    git(w, "add", "-A")
    git(w, "commit", "-qm", msg)


@pytest.mark.checks("wiki-check/recommended-warn", "wiki-check/warn-exit-unchanged")
def test_recommended_warn(mk, cli, tmp_path):
    """The good wiki binds download attachment: a WARN, exit 0; with a
    planted failure too, exit 1 as before."""
    env = _empty_home(tmp_path)
    w = mk("r1")
    r = wc(cli, w, env)
    out = text(r)
    assert r.rc == 0 and "Failures: 0." in out and "- WARN " + REC in out, out
    FAULTS[0][1](w)
    r = wc(cli, w, env)
    assert r.rc == 1 and "- WARN " + REC in text(r), text(r)


@pytest.mark.checks("wiki-check/recommended-info")
def test_recommended_info(mk, cli, tmp_path):
    """An instance that doesn't bind the operation: INFO, not WARN."""
    w = mk("r2")
    f = w / GMAIL_INST
    write(f, f.read_text(encoding="utf-8").replace(
        "  - download attachment: mcp__claude_ai_Gmail__download_gmail_attachment\n", ""))
    _commit(w, "unbind download")
    r = wc(cli, w, _empty_home(tmp_path))
    out = text(r)
    assert r.rc == 0 and "- INFO " + REC in out and "WARN" not in out, out


@pytest.mark.checks("wiki-check/recommended-in-settings")
def test_recommended_in_settings(mk, cli, tmp_path):
    """The line `sources settings gmail --key gmail` prints, in the wiki's
    settings: nothing reported."""
    w = mk("r3")
    rule = '"Edit(~/.cache/wiki-sources/r3/gmail/**)"'
    assert rule in _rules(text(cli("sources", "settings", "gmail", "--key", "gmail", cwd=w)), "allow")
    s = (w / SETTINGS).read_text().replace('"allow": [', '"allow": [%s, ' % rule, 1)
    write(w / SETTINGS, s)
    _commit(w, "cache rule")
    r = wc(cli, w, _empty_home(tmp_path))
    out = text(r)
    assert r.rc == 0 and "without the cache rule" not in out, out


@pytest.mark.checks("wiki-check/recommended-in-user")
def test_recommended_in_user(mk, cli, tmp_path):
    """The rule in the user's settings counts, as every binding rule does."""
    env = _empty_home(tmp_path)
    write(tmp_path / "home/.claude/settings.json", '{"permissions": {"allow": ["Edit(~/.cache/wiki-sources/**)"]}}\n')
    r = wc(cli, mk("r5"), env)
    assert r.rc == 0 and "without the cache rule" not in text(r), text(r)


@pytest.mark.checks("wiki-check/recommended-in-reader-allow")
def test_recommended_in_reader_allow(mk, cli, tmp_path):
    """Rebound with the rule as a reader_allow item: no WARN, and the rule
    is then required like every reader_allow rule."""
    w = mk("r4")
    f = w / GMAIL_INST
    write(f, f.read_text(encoding="utf-8").replace(
        "reader_deny:\n", "reader_allow:\n  - Edit(~/.cache/wiki-sources/*/*/**)\nreader_deny:\n", 1))
    _commit(w, "rebind")
    env = _empty_home(tmp_path)
    out = text(wc(cli, w, env))
    assert ('FAIL source permission rules missing from .claude/settings.json: '
            '"Edit(~/.cache/wiki-sources/r4/gmail/**)"') in out and "without the cache rule" not in out, out
    s = (w / SETTINGS).read_text().replace('"allow": [', '"allow": ["Edit(~/.cache/wiki-sources/r4/gmail/**)", ', 1)
    write(w / SETTINGS, s)
    _commit(w, "cache rule")
    r = wc(cli, w, env)
    assert r.rc == 0 and "without the cache rule" not in text(r), text(r)


@pytest.mark.checks("wiki-check/legacy-helper-item", "wiki-check/legacy-helper-rule")
def test_legacy_helper(mk, cli, tmp_path):
    """A reader_allow item for a helper script (and its settings rule): valid,
    INFO no longer needed, the wiki still passes."""
    w = mk("l1")
    snap = "Bash(bash */scripts/file-snapshot.sh *)"
    f = w / GMAIL_INST
    write(f, f.read_text(encoding="utf-8").replace("reader_deny:\n", "reader_allow:\n  - %s\nreader_deny:\n" % snap, 1))
    write(w / SETTINGS, (w / SETTINGS).read_text().replace('"allow": [', '"allow": ["%s", ' % snap, 1))
    _commit(w, "legacy")
    r = wc(cli, w, _empty_home(tmp_path))
    out = text(r)
    assert r.rc == 0, out
    assert ('- INFO source `gmail`: `reader_allow` items no longer needed (a helper run as `{wiki} ...` needs no '
            'rule): "%s"; /wiki:bind-reader gmail drops them\n' % snap) in out, out
    assert ('- INFO allow rules in .claude/settings.json no longer needed (no source uses them; a script run '
            'as `{wiki} ...` needs no rule): "%s"' % snap) in out, out


@pytest.mark.checks("wiki-check/not-enabled-both-clients")
def test_not_enabled_fix(mk, cli):
    """The fix for a disabled plugin names both clients."""
    w = mk("e1")
    FAULTS[[n for n, *_ in FAULTS].index("plugin-disabled")][1](w)
    out = text(wc(cli, w))
    assert ("- FAIL plugin `wiki@wiki-tools` is not enabled. Fix: run `claude plugin install wiki@wiki-tools "
            "--scope project` in the wiki (Claude Code), or set `\"enabledPlugins\": {\"wiki@wiki-tools\": true}` "
            "in `.claude/settings.json` by hand (Copilot CLI reads the same line), then commit it") in out, out


@pytest.mark.checks("wiki-check/local-reader-cloud", "wiki-check/local-reader-local")
def test_local_reader_in_cloud(mk, cli):
    """An access: tools instance whose reader items are all shell rules is
    valid, and in a cloud session also gets an INFO line (the `sources`
    wording), no failure; locally nothing is said."""
    w = mk("lr")
    shell = "Bash(bash ~/.claude/skills/example-drive/drive.sh *)"
    ops = ("changed since", "list folder", "info", "size", "download")
    write(w / ".claude/sources/instances/drive.md",
          "---\nkey: drive\ntype: proton-files\nroots:\n  - /my-files/Projects/alpha\nstate:\n  - last_checked\n"
          "reader:\n%s---\n" % "".join("  - %s: %s\n" % (o, shell) for o in ops))
    git(w, "add", "-A")
    git(w, "commit", "-qm", "drive")
    line = ("- INFO source `drive` (type proton-files) isn't available in this session: "
            "its reader is a local command; not in a cloud session")
    outs = {r: text(wc(cli, w, env={"CLAUDE_CODE_REMOTE": "true"} if r else None)) for r in (False, True)}
    for o in outs.values():
        assert "- PASS source `drive` (type proton-files) is valid" in o, o
    assert line not in outs[False], outs[False]
    assert line in outs[True], outs[True]
    # Only an info line: the failures are the same in both sessions.
    fails = [re.search(r"Failures: \d+", o).group() for o in outs.values()]
    assert fails[0] == fails[1], outs[True]


@pytest.mark.checks("wiki-check/no-reader-copilot")
def test_no_reader_copilot(mk, cli):
    """In a Copilot session the good wiki's gmail (Claude tool names) has no
    reader: an INFO line, no failure."""
    w = mk("nc")
    line = ("- INFO source `gmail` (type gmail) isn't available in this session: no reader in this session "
            "(copilot): none of its reader items can be used here")
    outs = {c: text(wc(cli, w, env={"COPILOT_CLI": "1"} if c else None)) for c in (False, True)}
    assert line not in outs[False] and line in outs[True], outs[True]
    fails = [re.search(r"Failures: \d+", o).group() for o in outs.values()]
    assert fails[0] == fails[1], outs[True]


def _jira(key, reader):
    return ("---\nkey: %s\ntype: jira\nsite: example.atlassian.net\nscopes:\n  - s | project = ABC\nstate:\n"
            "  - last_checked\nreader:\n%s---\n" % (key, "".join("  - %s\n" % r for r in reader)))


_JIRA = ("search: mcp:example_srv/search_issues", "read issue: mcp:example_srv/get_issue",
         "list comments: mcp:example_srv/list_comments")


@pytest.mark.checks("wiki-check/reader-newer-info")
def test_reader_newer_info(mk, cli):
    """A reader item of a form this plugin doesn't know: valid, and an INFO
    line names it."""
    w = mk("rn")
    write(w / ".claude/sources/instances/tracker.md", _jira("tracker", [*_JIRA, "search: future:find"]))
    o = text(wc(cli, w))
    assert "- PASS source `tracker` (type jira) is valid" in o, o
    assert ("- INFO source `tracker`: reader items this copy of the wiki plugin can't use yet (needs a newer wiki "
            'plugin): "search: future:find"; update the plugin, or correct a typo') in o, o


@pytest.mark.checks("wiki-check/not-bound-for-copilot")
def test_not_bound_for_copilot(mk, cli):
    """O1 (#311): an access: tools source not bound for Copilot (a plain
    mcp: item of a server copilot_names doesn't list) gets an INFO line
    naming it (gmail's literals too); with the marker, none."""
    w = mk("nb")
    f = w / ".claude/sources/instances/tracker.md"
    write(f, _jira("tracker", _JIRA))
    o = text(wc(cli, w))
    line = ("- INFO source `tracker` isn't bound for Copilot: if the wiki is used there, bind it in Copilot "
            "(`/wiki:bind-reader tracker`) to open other servers' tools there")
    assert line in o, o
    write(f, _jira("tracker", _JIRA).replace("type: jira\n", "type: jira\ncopilot_names: example_srv\n"))
    o = text(wc(cli, w))
    assert "- PASS source `tracker` (type jira) is valid" in o and "`tracker` isn't bound" not in o, o


@pytest.mark.checks("wiki-check/local-type-probe-groups")
def test_local_type_probe_groups(mk, cli):
    """A local type with a bad probe and a bad cursor group fails."""
    w = mk("pg")
    src = (PLUGIN / "sources/onenote/SOURCE.md").read_text(encoding="utf-8").replace(
        "type: onenote\n", "type: notes-tool\n", 1)
    src = src.replace("probe: show scope, list notebooks\noperations:\n",
                      "probe: show scope\ncursor_groups:\n  - pages: list pages, nosuch (cursor)\noperations:\n", 1)
    assert src.count("probe:") == 1, "the contract's own probe line is replaced"
    write(w / ".claude/sources/types/notes-tool/SOURCE.md", src)
    o = text(wc(cli, w))
    assert "- FAIL local source type `notes-tool` doesn't validate: " in o, o
    assert "probe must end in a required operation (its last, 'show scope', is optional)" in o, o
    assert "cursor group 'pages' names 'nosuch', which isn't an operation of the contract" in o, o


@pytest.mark.checks("wiki-check/reader-copilot-collision")
def test_reader_copilot_collision(mk, cli):
    """Two mcp: items whose Copilot names are equal: both instances fail."""
    w = mk("rc")
    write(w / ".claude/sources/instances/a.md", _jira("a", ["search: mcp:ex-a/b", *_JIRA[1:]]))
    write(w / ".claude/sources/instances/b.md", _jira("b", ["search: mcp:ex/a-b", *_JIRA[1:]]))
    o = text(wc(cli, w))
    for k in ("a", "b"):
        assert "- FAIL source `%s` doesn't validate: " % k in o, o
    assert "both have the Copilot name ex-a-b; rename one server and bind it again" in o, o
