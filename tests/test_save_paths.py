"""save (save.py): which paths need permission, --allow, merging.

The setup is in save_wiki.py."""

import itertools
import os
import shlex
import subprocess

import guard
import hookjson
import pytest
import save

from conftest import IS_WIN, PLUGIN_P, git, guard_verdict, posix, write
from test_guard import gbash, gw  # noqa: F401
import save_wiki
from save_wiki import CALL, Wiki, call_in, check, counted, file_url, names, out, refused, se, so

# save_wiki's fixtures, which pytest looks up in this module.
fakebin, built, wk, ghw, calls = save_wiki.fakebin, save_wiki.built, save_wiki.wk, save_wiki.ghw, save_wiki.calls


# --- paths ---------------------------------------------------------------------

@pytest.mark.checks("save/refuse-permission-tier", "save/permission-call-printed", "save/git-calls-refusal")
def test_permission_refused(wk, calls):
    """Refused in the call form with --e2e; then --check, in-process: its
    calls counted."""
    before = wk.remote()
    wk.commit("rules", "CLAUDE.md", ".gitattributes", "wiki/page.md")
    r = wk.save(launcher=True)
    refused(r, "these changes need your permission: .gitattributes CLAUDE.md")
    assert se(r) == (
        "save: refused: these changes need your permission: .gitattributes CLAUDE.md\n"
        "look: git diff %s %s -- .gitattributes CLAUDE.md\n"
        "commit: %s rules\n"
        "run: %s --allow '.gitattributes' 'CLAUDE.md'\n" % (wk.short(before), wk.short(), wk.short(), CALL))
    assert wk.remote() == before
    r, got = counted(wk, calls, "--check")
    refused(r, "these changes need your permission: .gitattributes CLAUDE.md")
    # 15: the refusal's commit: lines (one rev-list).
    check(got, 15)


@pytest.mark.checks("save/allow")
def test_allow(wk):
    wk.commit("rules", "CLAUDE.md", ".gitattributes", "wiki/page.md")
    r = wk.save("--allow", "CLAUDE.md", ".gitattributes")
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % wk.short()
    assert wk.remote() == wk.head()


@pytest.mark.parametrize("allow", [
    pytest.param(["CLAUDE.md"], id="save/refuse-allow-too-few"),
    pytest.param(["CLAUDE.md", ".gitattributes", ".mcp.json"], id="save/refuse-allow-too-many"),
    pytest.param(["CLAUDE.md", "wiki/page.md"], id="save/refuse-allow-wrong"),
])
def test_allow_wrong_set(allow, wk):
    before = wk.remote()
    wk.commit("rules", "CLAUDE.md", ".gitattributes", "wiki/page.md")
    r = wk.save("--allow", *allow)
    refused(r, "the --allow list isn't the set of paths that need permission")
    # A fresh look: line, as the plain refusal prints it, for the diff to show again.
    assert se(r) == (
        "save: refused: the --allow list isn't the set of paths that need permission\n"
        "need permission: .gitattributes CLAUDE.md\n"
        "look: git diff %s %s -- .gitattributes CLAUDE.md\n"
        "commit: %s rules\n"
        "run: %s --allow '.gitattributes' 'CLAUDE.md'\n" % (wk.short(before), wk.short(), wk.short(), CALL))
    assert wk.remote() == before


@pytest.mark.parametrize("path", [
    pytest.param("../CLAUDE.md", id="save/refuse-allow-dotdot"),
    pytest.param("wiki/../CLAUDE.md", id="save/refuse-allow-inner-dotdot"),
    pytest.param("/CLAUDE.md", id="save/refuse-allow-absolute"),
    pytest.param("--check", id="save/refuse-allow-flag"),
    pytest.param("-x", id="save/refuse-allow-dash"),
    pytest.param("*.md", id="save/refuse-allow-glob"),
    pytest.param("CLAUDE.md\nrm", id="save/refuse-allow-control"),
    pytest.param("", id="save/refuse-allow-empty"),
])
def test_allow_bad_path(path, tmp_path, cli, fakebin):
    """Refused before save looks at any repository: no wiki needed."""
    r = Wiki(tmp_path, cli, fakebin, build=False).save("--allow", "CLAUDE.md", path, cwd=tmp_path)
    refused(r, "not a plain relative path after --allow: ")


@pytest.mark.checks("save/refuse-allow-prose")
def test_allow_prose(wk):
    """Extra words in the list are refused: it must be exactly the set."""
    wk.commit("rules", "CLAUDE.md")
    before = wk.remote()
    r = wk.save("--allow", "CLAUDE.md", "and", "everything", "else")
    refused(r, "the --allow list isn't the set of paths that need permission")
    assert wk.remote() == before


@pytest.mark.checks("save/refuse-allow-nothing-needed")
def test_allow_nothing_needed(wk):
    wk.commit("page", "wiki/page.md")
    r = wk.save("--allow", "CLAUDE.md")
    refused(r, "no path needs permission")
    assert "run: %s\n" % CALL in se(r)


def _unallowable(name):
    return ("can't be allowed by --allow: %s. Rename it, or save with --unattended (a holding branch "
            "for you to merge)" % shlex.quote(name))


@pytest.mark.checks("save/unallowable-space")
def test_unallowable_path(wk):
    """A path the guard wouldn't let through --allow gets no dead-end run:
    line, but the way out; in both refusals that print the call."""
    wk.commit("odd", "my notes.md", "CLAUDE.md")
    r = wk.save()
    refused(r, "these changes need your permission: ")
    assert "run:" not in se(r)
    assert _unallowable("my notes.md") in se(r)
    r = wk.save("--allow", "CLAUDE.md")
    refused(r, "the --allow list isn't the set of paths that need permission")
    assert "run:" not in se(r)


@pytest.mark.parametrize("name", [pytest.param("a(b).md", id="save/unallowable-paren"),
                                  pytest.param("it's.md", id="save/unallowable-quote"),
                                  pytest.param("x#1.md", id="save/unallowable-hash"),
                                  pytest.param("[x].md", id="save/unallowable-bracket")])
def test_unallowable_chars(name):
    """The other characters, in the line both refusals print (save.call,
    as test_unallowable_path shows end to end)."""
    perm = sorted([name, "CLAUDE.md"], key=save._key)
    assert save.call("/opt/plugins/wiki", perm) == _unallowable(name)


@pytest.fixture
def linux(monkeypatch):
    """os.name as on Linux for save.call (it reads only the name)."""
    monkeypatch.setattr(os, "name", "posix")


@pytest.fixture
def windows(monkeypatch):
    """os.name as on Windows for save.call (it reads only the name)."""
    monkeypatch.setattr(os, "name", "nt")


def _run(root, *paths, py="python3"):
    return "run: %s -I -S -X utf8 '%s/scripts/wiki.py' save%s" % (
        py, root, " --allow" + "".join(" '%s'" % p for p in paths) if paths else "")


@pytest.mark.parametrize("plugin,want", [
    pytest.param("/opt/plug ins/wiki", _run("/opt/plug ins/wiki", "CLAUDE.md"), id="save/call-path-space"),
    pytest.param("/opt/plugins/wiki", _run("/opt/plugins/wiki", "CLAUDE.md"), id="save/call-path-plain"),
    # In '...' $ and ` are plain characters, in bash and PowerShell alike.
    pytest.param("/opt/$x/wiki", _run("/opt/$x/wiki", "CLAUDE.md"), id="save/call-path-dollar"),
    pytest.param("/opt/it's/wiki", "the plugin's path /opt/it's/wiki holds a quote mark (' or a typographic one) or a control character, so "
                 "no call can name it; run save from a plugin path without that", id="save/call-path-unusable"),
])
def test_call_script_path(plugin, want, linux):
    """The line save.call prints for the plugin save.main passes it, in the
    call form (end to end in test_permission_refused, test_allow_wrong_set
    and test_call_form)."""
    assert save.call(plugin, ["CLAUDE.md"]) == want


@pytest.mark.checks("save/call-windows")
@pytest.mark.parametrize("plugin,want", [
    pytest.param("/c/Users/u/wiki-tools/plugins/wiki", _run("C:/Users/u/wiki-tools/plugins/wiki", "CLAUDE.md",
                                                            py="py -3"), id="save/call-windows-git-bash"),
    pytest.param("C:\\Users\\u\\plugins\\wiki", _run("C:/Users/u/plugins/wiki", "CLAUDE.md", py="py -3"),
                 id="save/call-windows-native"),
    pytest.param("C:/PROGRA~1/plugins/wiki", _run("C:/PROGRA~1/plugins/wiki", "CLAUDE.md", py="py -3"),
                 id="save/call-windows-short-name"),
    pytest.param("//server/share/wiki", "the plugin's path //server/share/wiki is not on a drive",
                 id="save/call-windows-unc"),
    pytest.param("//?/C:/plugins/wiki", "the plugin's path //?/C:/plugins/wiki is not on a drive",
                 id="save/call-windows-long-path"),
])
def test_call_windows(plugin, want, windows):
    """On Windows: py -3, the root as a drive path (Git Bash's /c/... as
    C:/..., an 8.3 name kept); a network or \\\\?\\ root has no call form
    (the session context's header says so too)."""
    line = save.call(plugin, ["CLAUDE.md"])
    assert line.startswith(want), line
    assert line.startswith("run: ") == want.startswith("run: ")
    assert save.call_root(plugin)[1] == ("" if want.startswith("run: ") else "is not on a drive (a network or "
                                                                            "\\\\?\\ path)")


@pytest.mark.checks("save/allow-limits-as-guard")
def test_allow_limits_match_guard():
    """save.py can't import the guard's limits (a hook module): equal by test."""
    assert (save.ALLOW_MAX_PATHS, save.ALLOW_MAX_CHARS) == (guard.SAVE_MAX_PATHS, guard.SAVE_MAX_CHARS)


def _long_paths(total):
    """Paths whose --allow words are exactly `total` characters long."""
    paths, n = [], len("--allow")
    while n < total:
        p = "t/%02d" % len(paths) + "a" * min(150, total - n - 5)
        paths.append(p)
        n += 1 + len(p)
    assert n == total
    return paths


@pytest.mark.checks("save/allow-limits")
@pytest.mark.parametrize("paths,ok", [
    pytest.param(["t/%02d.md" % i for i in range(50)], True, id="save/allow-50-paths"),
    pytest.param(["t/%02d.md" % i for i in range(51)], False, id="save/allow-51-paths"),
    pytest.param(_long_paths(2000), True, id="save/allow-2000-chars"),
    pytest.param(_long_paths(2001), False, id="save/allow-2001-chars"),
])
def test_allow_limits(paths, ok, linux):
    """A run: line only where the guard lets the call through; past its
    limits, the way out instead of a call it would refuse."""
    line = save.call("/opt/plugins/wiki", paths)
    assert (guard.allow_problem(["--allow"] + paths) == "") == ok
    if ok:
        assert line == _run("/opt/plugins/wiki", *paths)
    else:
        assert line == ("can't be allowed by --allow: %d paths, more than one call carries (at most 50 "
                        "paths and 2000 characters). Save with --unattended (a holding branch for you "
                        "to merge)" % len(paths))


@pytest.mark.checks("save/refuse-too-many-to-allow")
def test_too_many_to_allow(wk):
    wk.commit("many", *["templates/%02d.md" % i for i in range(51)])
    r = wk.save()
    refused(r, "these changes need your permission: templates/00.md")
    assert "run:" not in se(r)
    assert "can't be allowed by --allow: 51 paths, more than one call carries" in se(r)


@pytest.mark.parametrize("plugin,paths,want", [
    pytest.param("/opt/git/wiki", ["CLAUDE.md", "templates/Push-plan.md"],
                 "can't be allowed by --allow: templates/Push-plan.md (the guard refuses a call that holds "
                 "the words git and push, as a git push). Rename it, or save with --unattended",
                 id="save/unallowable-push-word"),
    pytest.param("/opt/plugins/wiki", ["CLAUDE.md", "git/a.md", "templates/push.md"],
                 "can't be allowed by --allow: templates/push.md (the guard", id="save/unallowable-git-in-path"),
    pytest.param("/opt/push/wiki", ["CLAUDE.md", "templates/git/a.md"],
                 _run("/opt/push/wiki", "CLAUDE.md", "templates/git/a.md"), id="save/allow-git-after-push"),
    pytest.param("/opt/git/push/wiki", ["CLAUDE.md"],
                 "the plugin's path /opt/git/push/wiki holds the words git and push",
                 id="save/call-path-push-word"),
    pytest.param("/opt/plugins/wiki", ["CLAUDE.md", "templates/push-plan.md"],
                 _run("/opt/plugins/wiki", "CLAUDE.md", "templates/push-plan.md"),
                 id="save/allow-push-word-without-git"),
    pytest.param("/opt/git/wiki", ["CLAUDE.md", "templates/pushes.md"],
                 _run("/opt/git/wiki", "CLAUDE.md", "templates/pushes.md"), id="save/allow-push-in-longer-word"),
])
def test_push_word(plugin, paths, want, linux):
    """The guard's no_push refuses a command holding the words git and push:
    such an --allow call is a dead end, so save prints the way out instead
    (the line save.call gives the refusal, paths in save's order)."""
    perm = sorted(paths, key=save._key)
    line = save.call(plugin, perm)
    assert want in line
    # Agreement with the guard's own match on the call save would print.
    cmd = _run(plugin, *perm)[len("run: "):]
    refused_by_guard = bool(guard._PUSH.search(guard._STASH_PUSH.sub("git stash", hookjson.norm(cmd))))
    assert refused_by_guard == (not want.startswith("run: "))
    assert line.startswith("run: ") == want.startswith("run: ")


@pytest.mark.checks("save/call-root-unicode-space")
@pytest.mark.parametrize("ch", ["\u00a0", "\u200b", "\u3000"])
def test_call_root_unicode_space(ch, linux):
    """A root with a Unicode space or an invisible character has a call
    form (inside '...'), as the session context's header says; only a quote mark
    (' or a typographic one) and control characters (Cc) have none."""
    import session_start
    root = "/opt/a%sb/wiki" % ch
    assert save.call_root(root) == (root, "")
    assert save.call(root, ["CLAUDE.md"]) == _run(root, "CLAUDE.md")
    assert "Run the wiki's scripts as: python3 -I -S -X utf8 '%s/scripts/wiki.py'" % root in session_start.header(root)
    for bad in ("\x01", "\n", "\x85", "'", "‘", "’", "“", "‟", "«", "»"):
        bad_root = "/opt/a%sb/wiki" % bad
        assert save.call_root(bad_root) == ("", "holds a quote mark (' or a typographic one) or a control character")
        assert "no call is possible, the plugin root holds a quote mark" in session_start.header(bad_root), bad


@pytest.mark.checks("save/call-root-git-bash-anchored")
@pytest.mark.parametrize("plugin,want", [
    ("/c/x/wiki", ("C:/x/wiki", "")),
    ("/tmp/c/x", ("", "is not on a drive (a network or \\\\?\\ path)")),
    ("/cc/x", ("", "is not on a drive (a network or \\\\?\\ path)")),
    ("D:/x/c/y", ("D:/x/c/y", "")),
])
def test_call_root_git_bash_anchored(plugin, want, windows):
    """Only a leading /<letter>/ is Git Bash's drive: /tmp/c/x stays as it
    is (and is no drive path), never /tmpC:/x."""
    assert save.call_root(plugin) == want


def _generated_paths():
    alphabet = "aB1./_-=:@~#,+% *?[é^\\{"
    paths = ["".join(t) for n in (1, 2, 3) for t in itertools.product(alphabet, repeat=n)]
    paths += [chr(i) for i in range(0x80, 0x3100, 3)]
    paths += ["a%s/b" % chr(i) for i in range(0x80, 0x3100, 5)]
    return paths


@pytest.mark.checks("save/allow-path-as-guard-generated")
def test_allow_path_matches_guard_generated():
    """save's two path checks together agree with the guard's own (the
    call form's quoted argument and save's --allow words) over every
    string of length 1-3 over an awkward alphabet and a sample of code
    points: the duplicated grammar can't drift."""
    diff = [p for p in _generated_paths()
            if (save.allow_path_ok(p) and save.call_arg_ok(p))
            != (guard._cf_arg_problem(p, True) == "" and guard.allow_problem(["--allow", p]) == "")]
    assert diff == []


@pytest.mark.checks("save/call-form-constants-as-guard")
def test_call_form_constants_match_guard():
    """save.py can't import the guard's call-form grammar (a hook module):
    its copies are equal by test, but for the text set: save's is a subset,
    narrower by exactly the guard's R1 characters ^ \\ { } (copilot-readers
    step K), which a path save is given never needs."""
    assert save._CF_TEXT_ASCII <= guard._CF_TEXT_ASCII
    assert guard._CF_TEXT_ASCII - save._CF_TEXT_ASCII == frozenset("^\\{}")
    for name in ("_CF_INVISIBLE", "_CF_DRIVE", "_CF_DOTDOT"):
        assert getattr(save, name).pattern == getattr(guard, name).pattern, name


# Paths a save may need permission for that the call form or --allow
# can't carry, and some it can (non-ASCII letters, , + % @ : inside).
AWKWARD = ["_x/y.md", "a=b/c", "a=b.md", "@x.md", "a:b/c.md", "-x.md", "wiki/€.md", "wiki/a​b.md",
           "~x/y.md", "x/_y.md", "#x.md", "wiki/Æble.md", "wiki/a,b+c%d@e.test", ".hidden/x.md", "a:b.md",
           "x.md:y", "wiki/a..b.md", "1/2.md", "wiki/ünï cödé.md"]


@pytest.mark.checks("save/call-form-paths-as-guard")
@pytest.mark.parametrize("path", AWKWARD)
def test_call_arg_matches_guard(path):
    """save.call_arg_ok agrees with the guard's grammar for '<path>'."""
    assert save.call_arg_ok(path) == (guard._cf_arg_problem(path, True) == "")


@pytest.mark.checks("save/printed-line-passes-guard")
@pytest.mark.parametrize("path", [pytest.param(p, id="save/printed-line-" + str(i)) for i, p in enumerate(AWKWARD)])
def test_printed_line_guard(path, gw, guard_run):  # noqa: F811
    """The line save prints for CLAUDE.md and an awkward path, with this
    plugin's root: either a call the guard asks the user about (the
    permission prompt), or the way out, and then the guard would refuse
    the call written that way (so the way out is never needless)."""
    perm = sorted(["CLAUDE.md", path], key=save._key)
    line = save.call(PLUGIN_P, perm)
    if not (gw / ".git").exists():
        git(gw, "init", "-q")
    wiki = posix(gw)

    def verdict(cmd):
        data = gbash(cmd).replace("/home/u/wikis/mywiki", wiki)
        return guard_verdict(guard_run(data, wiki))[0]
    if line.startswith("run: "):
        assert save.allow_path_ok(path) and save.call_arg_ok(path)
        assert verdict(line[len("run: "):]) == "ask", line
    else:
        assert line.startswith("can't be allowed by --allow: %s. Rename it" % shlex.quote(path)), line
        root, _ = save.call_root(PLUGIN_P)
        cmd = save.wiki_call(root) + " save --allow" + "".join(" '%s'" % p for p in perm)
        assert verdict(cmd) == "deny", cmd


# Paths that need permission, as the guard sees them in a command: those it
# refuses (protected), and those it doesn't, which the look: line keeps.
LOOK = [(".claude/sources/instances/k.md", ".claude"), (".claude/settings.json", ".claude"),
        (".claude/settings.local.json", ".claude"), (".claude/skills/a/SKILL.md", ".claude"),
        (".claude/agents/a.md", ".claude"), (".claude/plugins/x.json", ".claude"),
        (".claude/commands/x.md", ".claude"), ("wiki/.claude/settings.json", "wiki/.claude"),
        (".Claude/Settings.json", ".Claude"), (".mcp.json", "."), ("wiki/.mcp.json", "wiki"),
        (".github/hooks/x.json", ".github"), (".github/copilot/x.md", ".github"),
        (".github/skills/a/SKILL.md", ".github"), (".github/agents/a.md", ".github"),
        (".github/mcp.json", ".github"), (".github/workflows/ci.yml", ".github/workflows/ci.yml"),
        ("CLAUDE.md", "CLAUDE.md"), (".gitattributes", ".gitattributes"), ("wiki/page.md", "wiki/page.md")]


@pytest.mark.checks("save/look-folder")
@pytest.mark.parametrize("path,folder", [pytest.param(p, f, id="save/look-folder-" + str(i))
                                         for i, (p, f) in enumerate(LOOK)])
def test_look_folder(path, folder):
    assert save.look_folder(path) == folder


@pytest.mark.checks("save/look-line-deduplicated")
def test_look_line_dedup():
    """Each folder once, in the order of the paths; other paths as they are."""
    perm = [".claude/settings.json", ".claude/sources/instances/k.md", "CLAUDE.md", "wiki/a b.md"]
    assert save.look_line("abc1234", "def5678", perm) == (
        "look: git diff abc1234 def5678 -- .claude CLAUDE.md 'wiki/a b.md'")


@pytest.mark.checks("save/look-line-passes-guard")
@pytest.mark.parametrize("path,folder", [pytest.param(p, f, id="save/look-line-guard-" + str(i))
                                         for i, (p, f) in enumerate(LOOK)])
def test_look_line_guard(path, folder, gw, guard_run):  # noqa: F811
    """The look: line save prints passes the guard as printed; where it
    names a folder in place of the path, the guard refuses the path (so
    the folder form is never needless), but under .claude/: every path
    there names .claude, the simpler rule (.claude/commands passes)."""
    if not (gw / ".git").exists():
        git(gw, "init", "-q")
    wiki = posix(gw)

    def verdict(line):
        assert line.startswith("look: ")
        data = gbash(line[len("look: "):]).replace("/home/u/wikis/mywiki", wiki)
        return guard_verdict(guard_run(data, wiki))[0]
    line = save.look_line("abc1234", "def5678", sorted(["CLAUDE.md", path], key=save._key))
    assert verdict(line) == "allow", line
    if folder != path and not path.startswith(".claude/commands/"):
        assert verdict("look: git diff abc1234 def5678 -- %s" % path) == "deny", path


@pytest.mark.checks("save/look-line-folder-printed")
def test_look_line_printed(wk):
    """A protected path that needs permission: the look: line names .claude,
    the run: line and the --allow list keep the file (issue #288)."""
    before = wk.remote()
    wk.commit("bind", ".claude/sources/instances/k.md", "wiki/page.md")
    r = wk.save()
    refused(r, "these changes need your permission: .claude/sources/instances/k.md")
    assert se(r) == (
        "save: refused: these changes need your permission: .claude/sources/instances/k.md\n"
        "look: git diff %s %s -- .claude\n"
        "commit: %s bind\n"
        "run: %s --allow '.claude/sources/instances/k.md'\n" % (wk.short(before), wk.short(), wk.short(), CALL))
    assert wk.save("--allow", ".claude/sources/instances/k.md").rc == 0
    assert wk.remote() == wk.head()


def _commit_lines(r):
    return [ln for ln in se(r).split("\n") if ln.startswith("commit: ")]


def _between(r):
    """The commit: lines sit between look: and the last line (run: or the way out)."""
    lines = se(r).rstrip("\n").split("\n")
    i = [n for n, ln in enumerate(lines) if ln.startswith("look: ")][0]
    return lines[i + 1:-1]


@pytest.mark.checks("save/commit-lines-capped")
def test_commit_lines_capped(wk):
    """More than 20 commits: 20 lines, oldest first, then the rest counted."""
    for n in range(22):
        wk.commit("rule %02d" % n, "CLAUDE.md")
    r = wk.save("--check")
    refused(r, "these changes need your permission: CLAUDE.md")
    got = _between(r)
    assert got == _commit_lines(r)
    assert [ln.split(" ", 2)[2] for ln in got[:20]] == ["rule %02d" % n for n in range(20)]
    assert got[20:] == ["commit: ... and 2 more"]


@pytest.mark.checks("save/commit-lines-subject")
def test_commit_lines_subject(wk):
    """A control character in a subject is ?; a latin1 log encoding in the
    wiki's config still gives UTF-8."""
    git(wk.w, "config", "i18n.logOutputEncoding", "latin1")
    write(wk.w / "CLAUDE.md", "x\n")
    git(wk.w, "add", "-A")
    git(wk.w, "commit", "-qm", "caf\u00e9 \x1b[31mred")
    r = wk.save()
    refused(r, "these changes need your permission: CLAUDE.md")
    assert _between(r) == ["commit: %s caf\u00e9 ?[31mred" % wk.short()]


@pytest.mark.checks("save/commit-lines-local-only")
def test_commit_lines_local_only(wk):
    """After the merge only the local commits that change the paths are
    listed: not the remote's, not the merge, not a content commit."""
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("rules", "CLAUDE.md")
    rules = wk.short()
    wk.commit("page", "wiki/page.md")
    r = wk.save()
    refused(r, "these changes need your permission: CLAUDE.md")
    assert _between(r) == ["commit: %s rules" % rules]


@pytest.mark.checks("save/commit-lines-literal")
def test_commit_lines_literal(wk):
    """Literal pathspecs: notes/[ab].md doesn't match notes/a.md (changed
    and changed back, so it needs no permission itself)."""
    wk.commit("a", "notes/a.md")
    git(wk.w, "rm", "-q", "notes/a.md")
    git(wk.w, "commit", "-qm", "a gone")
    wk.commit("glob", "notes/[ab].md")
    r = wk.save()
    refused(r, "these changes need your permission: notes/[ab].md")
    assert _between(r) == ["commit: %s glob" % wk.short()]


@pytest.mark.checks("save/commit-lines-subject-cut")
def test_commit_lines_subject_cut(wk):
    """A long subject is cut to 200 characters, the last one an ellipsis."""
    write(wk.w / "CLAUDE.md", "x\n")
    git(wk.w, "add", "-A")
    git(wk.w, "commit", "-qm", "x" * 5000 + "\nmore of the paragraph\n\nbody")
    r = wk.save()
    refused(r, "these changes need your permission: CLAUDE.md")
    got = _between(r)
    assert got == ["commit: %s %s\u2026" % (wk.short(), "x" * 199)]


@pytest.mark.parametrize("fake", [
    pytest.param(lambda r: subprocess.CompletedProcess(r.args, 128, b"", b"fatal: bad\n"),
                 id="save/commit-lines-git-fails"),
    pytest.param(lambda r: subprocess.CompletedProcess(r.args, 0, b"not a commit header\n", b""),
                 id="save/commit-lines-bad-output"),
])
def test_commit_lines_none(fake, wk, monkeypatch):
    """rev-list failing or printing something else: no commit: lines, the
    refusal otherwise as before."""
    wk.commit("rules", "CLAUDE.md")
    save_wiki.fake_run(monkeypatch, ("--literal-pathspecs", "rev-list"), fake)
    r = wk.save()
    refused(r, "these changes need your permission: CLAUDE.md")
    assert _between(r) == []


@pytest.mark.skipif(IS_WIN, reason="a newline in a file name needs a POSIX file system")
@pytest.mark.checks("save/commit-lines-newline-path")
def test_commit_lines_newline_path(wk):
    """A path holding a newline: no commit: lines, the refusal otherwise as before."""
    wk.commit("nl", "notes/a\nb.md")
    r = wk.save()
    refused(r, "these changes need your permission: notes/a")
    assert _commit_lines(r) == []
    assert se(r) == (
        "save: refused: these changes need your permission: notes/a\nb.md\n"
        "look: git diff %s %s -- 'notes/a\nb.md'\n"
        "can't be allowed by --allow: 'notes/a\nb.md'. Rename it, or save with --unattended (a holding "
        "branch for you to merge)\n" % (wk.short("HEAD~1"), wk.short()))


def _index_entry(wk, mode, sha, path):
    git(wk.w, "update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, sha, path))


@pytest.mark.checks("save/refuse-symlink")
def test_symlink(wk):
    blob = subprocess.run(["git", "-C", str(wk.w), "hash-object", "-w", "--stdin"], input=b"index.md",
                          stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    _index_entry(wk, "120000", blob, "wiki/link.md")
    git(wk.w, "commit", "-qm", "link")
    refused(wk.save(), "symlinks and submodules are never saved: wiki/link.md")


@pytest.mark.checks("save/delete-symlink-needs-permission")
def test_delete_symlink(wk):
    """Removing a symlink the remote already has needs permission; it isn't
    'never'."""
    blob = subprocess.run(["git", "-C", str(wk.w), "hash-object", "-w", "--stdin"], input=b"index.md",
                          stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    _index_entry(wk, "120000", blob, "wiki/link.md")
    git(wk.w, "commit", "-qm", "link")
    git(wk.w, "push", "-q", posix(wk.bare), "HEAD:refs/heads/main")
    git(wk.w, "rm", "-q", "--cached", "wiki/link.md")
    git(wk.w, "commit", "-qm", "unlink")
    refused(wk.save(), "these changes need your permission: wiki/link.md")
    assert wk.save("--allow", "wiki/link.md").rc == 0


@pytest.mark.checks("save/refuse-submodule")
def test_submodule(wk):
    _index_entry(wk, "160000", wk.head(), "wiki/sub")
    write(wk.w / ".gitmodules", '[submodule "sub"]\n\tpath = wiki/sub\n\turl = https://example.com/s.git\n')
    git(wk.w, "add", ".gitmodules")
    git(wk.w, "commit", "-qm", "sub")
    refused(wk.save("--allow", ".gitmodules", "wiki/sub"),
            "symlinks and submodules are never saved: .gitmodules wiki/sub")


@pytest.mark.checks("save/nested-control-files")
def test_nested_control_files(wk):
    """Files that configure Claude or git need permission at any depth,
    inside content folders too."""
    paths = ["wiki/CLAUDE.md", "wiki/notes/claude.local.md", "wiki/.claude/settings.json", "raw/x/.gitattributes",
             "outputs/.gitignore", "wiki/.MCP.json", "wiki/.github/workflows/a.yml", "raw/.githooks/pre-push"]
    for p in paths:
        write(wk.w / p, "x\n")
    write(wk.w / "wiki/claude-notes.md", "x\n")
    git(wk.w, "add", "-A")
    git(wk.w, "commit", "-qm", "nested")
    r = wk.save()
    refused(r, "these changes need your permission: " + " ".join(sorted(paths)))


@pytest.mark.checks("save/refuse-nested-gitmodules")
def test_nested_gitmodules(wk):
    wk.commit("m", "wiki/.gitmodules")
    refused(wk.save("--allow", "wiki/.gitmodules"), "symlinks and submodules are never saved: wiki/.gitmodules")


@pytest.mark.checks("save/config-autocrlf", "save/git-calls-config-status-listed")
def test_config_autocrlf(wk, calls):
    """A checkout with core.autocrlf=true has CRLF in the config; git
    still sees it unchanged. Status lists it, so the two diffs decide: 2
    calls more."""
    git(wk.w, "config", "core.autocrlf", "true")
    p = wk.w / save.CONFIG
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
    write(wk.w / "wiki/page.md", "page\n")
    git(wk.w, "add", "wiki/page.md")   # (the test's git turns autocrlf off)
    git(wk.w, "commit", "-qm", "page")
    r, got = counted(wk, calls)
    assert r.rc == 0, r
    check(got, 18)
    assert [c[:3] for c in got if c[0] in ("status", "diff")][:3] == [
        ("status", "--porcelain", "-z"), ("diff", "--quiet", "--no-ext-diff"),
        ("diff", "--quiet", "--no-ext-diff")]


@pytest.mark.checks("save/refuse-config-staged", "save/git-calls-config-status-listed")
def test_config_staged(wk, calls):
    p = wk.w / save.CONFIG
    good = p.read_bytes()
    wk.config(enabled=True, url=file_url(wk.t / "elsewhere.git"), base="main")
    git(wk.w, "add", save.CONFIG)
    p.write_bytes(good)
    r, got = counted(wk, calls)
    refused(r, ".claude/settings.wiki.json differs from the committed one")
    check(got, 5)


@pytest.mark.checks("save/setext-heading-not-a-marker")
def test_setext_heading(wk):
    wk.commit("h", "wiki/page.md", content="Title\n=======\n\ntext\n")
    wk.commit("h2", "wiki/half.md", content="<<<<<<< not a conflict on its own\n")
    assert wk.save().rc == 0


@pytest.mark.checks("save/markers-fail-closed")
def test_markers_fail_closed(wk):
    """A blob that can't be read refuses (never counts as clean)."""
    g = call_in(wk, save.Git)
    with pytest.raises(save.Refused, match="can't read wiki/x.md"):
        call_in(wk, save.marked, g, [("100644", "100644", "1" * 40, "wiki/x.md")])


@pytest.mark.checks("save/refuse-conflict-markers")
def test_markers(wk):
    wk.commit("m", "wiki/page.md", content="a\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> theirs\n")
    refused(wk.save(), "conflict markers left in wiki/page.md")


# --- merging -----------------------------------------------------------------------

@pytest.mark.checks("save/merge-then-push", "save/git-calls-merge")
def test_non_ff_merge(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    r, got = counted(wk, calls)
    assert r.rc == 0, r
    check(got, 18)
    assert names(got).count("rev-parse") == 3
    assert so(r) == "saved %s to main\nmerged main from the wiki's remote first (merge)\n" % wk.short()
    assert wk.remote() == wk.head()
    assert out("log", "-1", "--format=%s", cwd=wk.w) == "Merge main from the wiki's remote"
    assert len(out("log", "-1", "--format=%P", cwd=wk.w).split()) == 2


@pytest.mark.checks("save/conflict-exit-3", "save/refuse-merge-in-progress", "save/refuse-merge-head-not-a-commit")
def test_non_ff_conflict(wk, calls):
    """A conflict is left in progress (in the call form with --e2e); a save
    then refuses. MERGE_HEAD is checked as a file: one that names no commit
    (which `rev-parse --verify MERGE_HEAD` let through) refuses too, after
    the one start call."""
    wk.other_push("theirs", "wiki/index.md", content="# Index\n\ntheirs\n")
    wk.commit("mine", "wiki/index.md", content="# Index\n\nmine\n")
    before = wk.remote()
    r = wk.save(launcher=True)
    assert r.rc == 3, r
    assert so(r) == "conflict: wiki/index.md\n"
    assert se(r) == ("save: merge conflict: the merge of main from the wiki's remote is left in progress; "
                     "resolve the files listed, commit the merge, then save again\n")
    assert (wk.w / ".git/MERGE_HEAD").exists()
    assert wk.remote() == before
    refused(wk.save(), "a merge is in progress")
    refused(wk.save("--update"), "a merge is in progress")
    write(wk.w / ".git/MERGE_HEAD", "not a sha\n")
    r, got = counted(wk, calls)
    refused(r, "a merge is in progress")
    check(got, 1)


@pytest.mark.checks("save/update-ff", "save/update-up-to-date", "save/update-no-gh", "save/git-calls-update",
                    "save/fetch-head-read")
def test_update_ff(wk, calls, tmp_path):
    """The remote ahead. The fetched sha is FETCH_HEAD's first; a FETCH_HEAD
    that can't be read or names no sha refuses. --update fast-forwards."""
    wk.other_push("theirs", "wiki/theirs.md")
    g = call_in(wk, save.Git)
    assert call_in(wk, save.fetch_base, g, wk.url, "main")[0] == wk.remote()
    write(tmp_path / "FETCH_HEAD", "not a sha\t\tbranch 'main'\n")
    for g.fetch_head in (str(tmp_path / "FETCH_HEAD"), str(tmp_path / "none")):
        with pytest.raises(save.Refused, match="^can't fetch main from the wiki's remote$"):
            call_in(wk, save.fetch_base, g, wk.url, "main")
    r, got = counted(wk, calls, "--update")
    assert r.rc == 0, r
    assert so(r) == "updated main: ff\n"
    check(got, 12)
    assert wk.head() == wk.remote()
    r = wk.save("--update")
    assert so(r) == "updated main: up to date\n"
    assert se(r) == ""


@pytest.mark.checks("save/update-merge")
def test_update_merge(wk):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    before = wk.remote()
    r = wk.save("--update")
    assert so(r) == "updated main: merge\n"
    assert wk.remote() == before
    assert out("merge-base", "--is-ancestor", before, "HEAD", cwd=wk.w) == ""


@pytest.mark.checks("save/update-conflict")
def test_update_conflict(wk):
    wk.other_push("theirs", "wiki/index.md", content="# Index\n\ntheirs\n")
    wk.commit("mine", "wiki/index.md", content="# Index\n\nmine\n")
    r = wk.save("--update")
    assert r.rc == 3
    assert so(r) == "conflict: wiki/index.md\n"


@pytest.mark.checks("save/shallow-unshallow")
def test_shallow(wk):
    """A shallow clone whose merge base lies below its boundary is
    deepened once (the cloud's clones are shallow)."""
    a = wk.head()
    wk.commit("b", "wiki/b.md")
    git(wk.w, "push", "-q", posix(wk.bare), "HEAD:refs/heads/main")
    git(wk.t, "clone", "-q", "--depth", "1", file_url(wk.bare), "shallow")
    s = wk.t / "shallow"
    Wiki.ident(s)
    # The remote's main moves to a sibling of b (set up by force here).
    git(wk.w, "checkout", "-q", a)
    wk.commit("c", "wiki/c.md")
    git(wk.w, "push", "-q", "-f", posix(wk.bare), "HEAD:refs/heads/main")
    wk.commit("d", "wiki/d.md", d=s)
    r = wk.save(cwd=s)
    assert r.rc == 0, r
    assert out("rev-parse", "--is-shallow-repository", cwd=s) == "false"
    assert wk.remote() == out("rev-parse", "HEAD", cwd=s)
