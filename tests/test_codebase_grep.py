"""codebase/git.py's grep patterns: pattern files in the cache, -e patterns,
several pathspecs, the flags, `files` and the refusals, in-process
(`codebase_story`). The bulk list is in test_codebase_bulk.py.

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history and the cache the earlier ones leave.
Each check is its own test, named by the literal first argument of
has/chk/eq. A refusal one function of gitgrep.py decides without git is
asked of that function (`direct`), with one whole call per function."""

import shlex  # noqa: I001  # gitgrep needs codebase_story's sys.path
import sys

import pytest

from wikiplugin.guard import guard
from codebase_story import CODEBASE, build, doc_regex_forms, names, rev
import gitgrep  # git.py put its folder on sys.path (codebase_story loads it)
from conftest import git, spellings, story_assert, write
from test_codebase import DOTS, direct, repo

NAMES = names(__file__)


@pytest.fixture(scope="module")
def story(tmp_path_factory, run):
    c = build(tmp_path_factory, run, "cbg")
    has, chk, eq, out, cbn, cbx = c.has, c.chk, c.eq, c.out, c.cbn, c.cbx
    cache, cbhome, r = c.cache, c.cbhome, repo(c)
    outside = "codebase: '%s' is outside the root of 'sub' (app/).\n|1"

    def refused(*args):
        """One call: its exit code for a tally, its message for a hint check."""
        o, rc = cbn(*args)
        return str(rc), o

    # A pattern file in a sub-folder, with a CRLF line, searched in two
    # pathspecs.
    write(cache / "runs/r1/p.txt", "FO+|zzz\r\n^L6$\nb1\n")
    o = out("code", "grep", "ref", "@runs/r1/p.txt", "lib/*", "app/*")
    has("codebase/grep-patfile", o, "app/src/A.java#L3: FOO")
    has("codebase/grep-patfile-or", o, "app/src/A.java#L7: L6")
    has("codebase/grep-patfile-head", o, "3 patterns from runs/r1/p.txt: FO+|zzz|^L6$|b1 in lib/* app/*\n")
    has("codebase/grep-patfile-sub", o, "lib/B2.java#L1: b1")
    # Every regex form SOURCE.md documents runs (the guard's side:
    # test_call_form's doc-regex cases).
    write(cache / "runs/r1/p1.txt", "FO+\n")
    runs = {k: cbn("code", *v) for k, v in doc_regex_forms().items()}
    chk("codebase/grep-doc-forms", all(rc == 0 and "\n" in o for o, rc in runs.values()), runs)
    write(cache / "many.txt", "".join("p%d\n" % i for i in range(21)))
    write(cache / "empty.txt", "")
    # Dots inside, the name check (a leading /), too many and no patterns;
    # not found through grep, its message checked at the end
    # (patfile-missing-hint, cache-shown-as-tilde).
    nosuch = refused("code", "grep", "ref", "@nosuch.txt")
    here = "~/.cache/wiki-sources/cbw/code"
    eq("codebase/refuse-patfile", ["1", "codebase: '.' and '..' are not allowed in a pattern file path.\n|1",
                                   "codebase: '@/etc/passwd': a pattern file is @<path below %s/> (letters, digits, "
                                   ". _ - /); for a regex starting with @, use -e.\n|1" % here,
                                   "codebase: a pattern file holds at most 20 patterns.\n|1",
                                   "codebase: pattern file '%s/empty.txt' has no patterns.\n|1" % here],
       [nosuch[0]] + [direct(c, gitgrep._patfile, r, p) for p in ("@runs/../p.txt", "@/etc/passwd", "@many.txt",
                                                                  "@empty.txt")])
    eq("codebase/refuse-patfile-other-key", "1", cbx("sub", "grep", "ref", "@runs/r1/p.txt"))
    # -e patterns, or-ed (with several pathspecs), a leading @ or - as a regex.
    o = out("code", "grep", "ref", "-e", "b1", "-e", "FO+", "-e", "^L6", "lib/*", "app/*")
    chk("codebase/grep-multi-e", all(s in o for s in ("app/src/A.java#L3: FOO", "app/src/A.java#L7: L6",
                                                      " grep b1|FO+|^L6 in ")), o)
    has("codebase/grep-multi-e-spec", o, "lib/B2.java#L1: b1")
    chk("codebase/grep-multi-spec", all(s in o for s in ("lib/B2.java#L1: b1", "app/src/A.java#L3: FOO",
                                                         " in lib/* app/*")), o)
    o, rc = cbn("code", "grep", "ref", "-e", "@x", "-e", "--output=x")
    chk("codebase/grep-e-at", " grep @x|" in o and rc == 0, o)
    chk("codebase/grep-e-dash", "|--output=x in " in o and rc == 0, o)
    # 20 -e patterns (igrep: case-insensitive); 21 are refused.
    many = ["-e", "zzz", "-e", "foo"] + [w for i in range(2, 20) for w in ("-e", "p%d" % i)]
    o, rc = cbn("code", "igrep", "ref", *many)
    has("codebase/igrep-multi-e", o, "app/src/A.java#L3: FOO")
    eq("codebase/grep-20-e", 0, rc)
    # Every pathspec after a -e is checked (through grep: refuse-grep-flags).
    eq("codebase/refuse-e-outside", [DOTS, outside % "lib/*"],
       [direct(c, gitgrep._specs, r, ["../x"]), direct(c, gitgrep._specs, repo(c, "sub"), ["lib/*"])])
    # A -e after a pathspec is refused: with -e, "foo" is a pathspec.
    mixed = refused("code", "grep", "ref", "foo", "-e", "bar")
    eq("codebase/refuse-e-mixed", "1", mixed[0])
    trailing_e = refused("code", "grep", "ref", "-e", "a", "-e")
    eq("codebase/refuse-multi-e", ["1", "1", "codebase: the regex must be 1 to 500 characters.\n|1"],
       [cbx("code", "grep", "ref", "-e"), trailing_e[0], "%s|%d" % cbn("code", "grep", "ref", "-e", "")])
    has("codebase/refuse-multi-e-msg", trailing_e[1], "-e needs a regex after it.")
    eq("codebase/refuse-21-e-msg", "codebase: at most 20 -e patterns.\n|1",
       direct(c, gitgrep._split, "grep", ["ref"], [("-e", "p%d" % i, 1) for i in range(21)]))
    # Several pathspecs, -i pointed at igrep, the cache folder shown as ~.
    has("codebase/grep-multi-spec-pos", out("code", "grep", "ref", "b1", "app/*", "lib/*"), "lib/B2.java#L1: b1")
    elev = ["d%d" % i for i in range(11)]
    # A flag git.py doesn't map is refused, naming the ones it takes.
    unknown = refused("code", "grep", "ref", "-e", "foo", "--ignore-case")
    eq("codebase/refuse-grep-flags", ["1", "1", "codebase: at most 10 pathspecs.\n|1"],
       [unknown[0], mixed[0], "%s|%d" % cbn("code", "grep", "ref", "foo", *elev)])
    eq("codebase/grep-unknown-flag-names-forms", "codebase: '--ignore-case': grep takes -i -l -n -w -F, -A/-B/-C <n>, "
       "-x '<path>', --bulk and -e '<regex>' (a regex that starts with - starts with a bracket instead: '[-]x'); "
       "for anything else see the contract.\n", unknown[1])
    eq("codebase/refuse-e-mixed-msg", "codebase: -e after 'foo': 'grep' takes every -e before the pathspecs, and "
       "with a -e every other argument after <rev> is a pathspec.\n", mixed[1])
    flags(c, r)
    files(c, r, {tuple(v): runs[k] for k, v in doc_regex_forms().items()})
    o = nosuch[1]
    has("codebase/patfile-missing-hint", o, "for a regex starting with @, use -e")
    chk("codebase/cache-shown-as-tilde", "'~/.cache/wiki-sources/cbw/code/nosuch.txt' not found" in o
        and not any(s in o for s in spellings(cbhome)), o)
    # The cap: git grep is stopped after 200 lines.
    write(c.clone / "lib/many.txt", "".join("m%d\n" % i for i in range(250)))
    write(c.clone / "lib/dash.txt", "a - b\na -- b\n")
    git(c.clone, "add", "lib/many.txt", "lib/dash.txt")
    git(c.clone, "commit", "-qm", "many")
    o = out("code", "grep", rev(c.clone), "^m", "lib/many.txt")
    chk("codebase/grep-cap", o.count("\nlib/many.txt#L") == 200 and o.endswith(
        "lib/many.txt#L200: m199\n(more matches not shown; narrow the regex or the path)\n"), o[-300:])
    # A regex git can't compile is an error with git's message, not "no
    # matches" (git grep: exit 1 is no match, above it an error). An
    # unclosed bracket: every regex library refuses it.
    o, rc = cbn("code", "grep", "ref", "b[")
    ln = o.split("\n")
    chk("codebase/grep-bad-regex", rc == 1 and "no matches" not in o and len(ln) == 3 and ln[1].startswith(
        "codebase: git grep failed: fatal: ") and "b[" in ln[1], o)
    write(cache / "bad.txt", "foo\nb[\n")
    o, rc = cbn("code", "grep", "ref", "@bad.txt")
    chk("codebase/grep-bad-regex-patfile", rc == 1 and "\ncodebase: git grep failed: fatal: " in o, o)
    eq("codebase/grep-none-exit", "@%s grep zzzz in .\nno matches\n|0" % rev(c.clone)[:12],
       "%s|%d" % cbn("code", "grep", rev(c.clone), "zzzz"))
    # The documented regex for a "--" finds one, not a "-".
    v = doc_regex_forms()["-e '[-]{2}'"]
    o = out("code", v[0], rev(c.clone), *v[2:], "lib/dash.txt")
    chk("codebase/grep-doc-dash", "lib/dash.txt#L2: a -- b" in o and "#L1" not in o, o)
    return c.st


def flags(c, r):
    """K3: the git-native flags, each mapped; anywhere after the operation."""
    has, eq, out, cbn = c.has, c.eq, c.out, c.cbn
    s = rev(c.clone, "origin/main")[:12]
    A = "app/src/A.java"
    eq("codebase/grep-flag-i", out("code", "igrep", "ref", "foo"), out("code", "grep", "ref", "-i", "foo"))
    eq("codebase/grep-flag-l", "@%s grep l1|b1 in .\n%s @%s\nlib/B2.java @%s\n" % (s, A, s, s),
       out("code", "grep", "ref", "-l", "-e", "l1", "-e", "b1"))
    eq("codebase/grep-flag-n-noop", out("code", "grep", "ref", "FOO"), out("code", "grep", "ref", "-n", "FOO"))
    eq("codebase/grep-flag-w", "@%s grep b in .\nno matches\n|lib/B2.java#L1: b1" % s,
       out("code", "grep", "ref", "-w", "b") + "|" + out("code", "grep", "ref", "b", "lib/*").split("\n")[1])
    eq("codebase/grep-flag-F", "@%s grep l. in .\nno matches\n|%s#L1: l0" % (s, A),
       out("code", "grep", "ref", "-F", "l.") + "|" + out("code", "grep", "ref", "l.").split("\n")[1])
    eq("codebase/grep-context-A", "@%s grep FOO in .\n%s#L3: FOO\n%s#L4- l3\n" % (s, A, A),
       out("code", "grep", "ref", "FOO", "-A", "1"))
    eq("codebase/grep-context-B", "@%s grep FOO in .\n%s#L2- l1\n%s#L3: FOO\n" % (s, A, A),
       out("code", "grep", "ref", "-B", "1", "FOO"))
    # Two groups, git's -- between them; a context line reads #L<n>- .
    eq("codebase/grep-context-C", "@%s grep l1|l5 in .\n%s#L1- l0\n%s#L2: l1\n%s#L3- FOO\n--\n%s#L5- l4\n"
       "%s#L6: l5\n%s#L7- L6\n" % (s, A, A, A, A, A, A), out("code", "grep", "ref", "-C", "1", "-e", "l1", "-e", "l5"))
    over = ("codebase: '%s': %s takes a number of lines from 0 to 10 (at most 10 lines of context; for more, show the "
            "range).\n|1")
    eq("codebase/grep-context-over-10-refused", [over % ("11", "-C"), over % ("x", "-A"), over % ("-1", "-B")],
       ["%s|%d" % cbn("code", "grep", "ref", "foo", "-C", "11")]
       + [direct(c, gitgrep._context, [(f, n, 2)]) for f, n in (("-A", "x"), ("-B", "-1"))])
    o, rc = cbn("code", "grep", "ref", "-l", "foo", "-C", "2")
    eq("codebase/grep-l-with-context-refused", "codebase: -l takes no -C: it prints file names only; leave one of "
       "them out.\n|1", "%s|%d" % (o, rc))
    eq("codebase/grep-x-excludes", "@%s grep b1|FOO in . (not lib/*)\n%s#L3: FOO\n" % (s, A),
       out("code", "grep", "ref", "-e", "b1", "-e", "FOO", "-x", "lib/*"))
    eq("codebase/grep-x-folder", "@%s grep b1|FOO in . (not app)\nlib/B2.java#L1: b1\n" % s,
       out("code", "grep", "ref", "-x", "app", "-e", "b1", "-e", "FOO"))
    eq("codebase/grep-x-over-10-refused", "codebase: at most 10 -x exclusions.\n|1",
       direct(c, gitgrep._excluded, r, [("-x", "d%d" % i, 2) for i in range(11)]))
    o, rc = cbn("sub", "grep", "ref", "foo", "-x", "lib/*")
    eq("codebase/grep-x-outside-root-refused", "codebase: 'lib/*' is outside the root of 'sub' (app/).\n|1",
       "%s|%d" % (o, rc))
    o, rc = cbn("code", "grep", "ref", "foo", "-x")
    eq("codebase/grep-x-needs-path", "codebase: -x needs a path after it.\n|1", "%s|%d" % (o, rc))
    eq("codebase/grep-dot-is-root", "@%s grep b1 in .\nlib/B2.java#L1: b1\n|@%s grep FOO in app\n%s#L3: FOO\n"
       % (s, s, A), out("code", "grep", "ref", "b1", ".") + "|" + out("sub", "grep", "ref", "FOO", "."))
    want = "@%s grep foo in app/*\n%s @%s\n" % (s, A, s)
    eq("codebase/grep-flags-anywhere", [want] * 3, [out("code", "grep", "-i", "ref", "-l", "foo", "app/*"),
                                                    out("code", "grep", "ref", "foo", "app/*", "-l", "-i"),
                                                    out("code", "igrep", "-l", "ref", "foo", "app/*")])
    # The cap counts printed lines, not git's (a heading per file): three
    # matches in three files.
    three = ("code", "grep", "ref", "-e", "l1", "-e", "b1", "-e", "n1")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gitgrep, "GREP_CAP", 2)
        capped = out(*three)
        mp.setattr(gitgrep, "GREP_CAP", 3)
        eq("codebase/grep-cap-counts-printed", ["@%s grep l1|b1|n1 in .\n%s#L2: l1\nlib/B2.java#L1: b1\n(more matches "
                                                "not shown; narrow the regex or the path)\n" % (s, A),
                                                "@%s grep l1|b1|n1 in .\n%s#L2: l1\nlib/B2.java#L1: b1\nlib/N.txt#L1: "
                                                "n1\n" % (s, A)], [capped, out(*three)])
    # No regex at all, and no <rev>.
    o, rc = cbn("code", "grep", "ref", "-i")
    eq("codebase/grep-no-regex", "codebase: 'grep' takes a regex after <rev>: '<regex>', or -e '<regex>' "
       "(several).\n|1", "%s|%d" % (o, rc))
    o, rc = cbn("code", "grep", "-i")
    has("codebase/grep-no-rev", "%s|%d" % (o, rc), "codebase: 'grep' takes a <rev> first, got none. usage: ")


def files(c, r, ran_before):
    """K3: files, a search of path names (Python regexes; no blob read).
    ran_before: git.py's arguments after the key -> (output, exit code)."""
    has, eq, out, cbn = c.has, c.eq, c.out, c.cbn
    s = rev(c.clone, "origin/main")[:12]
    eq("codebase/files", "@%s files A[.]java in .\napp/src/A.java @%s\n" % (s, s), out("code", "files", "ref", "A[.]java"))
    eq("codebase/files-pathspec-folder", "@%s files [.] in lib\nlib/B2.java @%s\nlib/N.txt @%s\n" % (s, s, s),
       out("code", "files", "ref", "[.]", "lib"))
    eq("codebase/files-pathspec-glob", "@%s files java in app/*\napp/src/A.java @%s\n" % (s, s),
       out("code", "files", "ref", "java", "app/*"))
    eq("codebase/files-multi-e", "@%s files B2|^app/.*A in .\napp/src/A.java @%s\nlib/B2.java @%s\n" % (s, s, s),
       out("code", "files", "ref", "-e", "B2", "-e", "^app/.*A"))
    eq("codebase/files-flag-i", "@%s files b2 in .\nno matches\n|lib/B2.java @%s" % (s, s),
       out("code", "files", "ref", "b2") + "|" + out("code", "files", "-i", "ref", "b2").split("\n")[1])
    eq("codebase/files-none", "@%s files zzz in .\nno matches\n|0" % s, "%s|%d" % cbn("code", "files", "ref", "zzz"))
    eq("codebase/files-sub-root", "@%s files java in app\napp/src/A.java @%s\n|1" % (s, s),
       out("sub", "files", "ref", "java", ".") + "|" + c.cbx("sub", "files", "ref", "java", "lib"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gitgrep, "FILES_CAP", 2)
        eq("codebase/files-cap", "@%s files . in .\napp/src/A.java @%s\nlib/B2.java @%s\n(1 more not shown; narrow "
           "the regex or the path)\n" % (s, s, s), out("code", "files", "ref", "."))
    o, rc = cbn("code", "files", "ref", "b[")
    eq("codebase/files-pattern-file-refused", "codebase: '@p.txt': files takes no pattern file; give each alternative "
       "in its own -e, and a regex that starts with @ too: -e '@p.txt'.\n|1", "%s|%d" % cbn("code", "files", "ref", "@p.txt"))
    eq("codebase/files-at-regex-by-e", "@%s files @p in .\nno matches\n|0" % rev(c.clone, "origin/main")[:12],
       "%s|%d" % cbn("code", "files", "ref", "-e", "@p"))
    has("codebase/files-bad-regex", "%s|%d" % (o, rc), "codebase: 'b[' is not a regex Python's re can compile (")
    unknown, rc = cbn("code", "files", "ref", "x", "-l")
    eq("codebase/files-refusals", [
        1, DOTS, "codebase: 'files' takes a regex after <rev>: '<regex>', or -e '<regex>' (several).\n|1",
        "codebase: at most 10 pathspecs.\n|1"], [
        rc, "%s|%d" % cbn("code", "files", "ref", "x", "../y"), direct(c, gitgrep._split, "files", ["ref"], []),
        direct(c, gitgrep._specs, r, ["d%d" % i for i in range(11)])])
    has("codebase/files-unknown-flag", unknown, "'-l': files takes -i and -e '<regex>' (")
    # Every call the contract documents for K3's forms fits the call form's
    # grammar (the guard is unchanged) and runs.
    text = (CODEBASE / "SOURCE.md").read_text(encoding="utf-8")
    bad = {}
    for call in DOC_FORMS:
        argv, why = guard.parse_call_form("py -3 -I -S -X utf8 '/p/scripts/wiki.py' run codebase git.py code "
                                          + call.replace("<sha>", "ref"))
        want = ["run", "codebase", "git.py", "code"] + shlex.split(call.replace("<sha>", "ref"))
        ran = ran_before.get(tuple(want[4:])) or cbn("code", *want[4:])
        if "`%s`" % call not in text or why or (argv or [])[1:] != want or ran[1] != 0:
            bad[call] = (why, argv, ran)
    c.chk("codebase/forms-fit-call-form", not bad, bad)


# K3's forms as codebase's SOURCE.md writes them.
DOC_FORMS = ("files <sha> 'FooService'", "files <sha> -e 'Foo' -e 'Bar' 'app/*'",
             "grep <sha> -i -C 2 'fooservice' 'app/*' -x 'app/test/*'", "grep <sha> -l 'Foo' .",
             "grep <sha> --bulk 'Foo' '*.json'")


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_codebase(name, story):
    story_assert(story, name)


@pytest.mark.checks("codebase/grep-every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == NAMES


def test_head_reports_the_fatal_line_not_a_warning(monkeypatch):
    """A failed git grep is reported by its fatal: line even when a warning: comes first."""
    from codebase_story import gitrepo
    script = ("import sys; sys.stderr.write('warning: a note\\nfatal: bad regex\\n'); sys.exit(128)")
    real = gitrepo.subprocess.Popen
    monkeypatch.setattr(gitrepo.subprocess, "Popen", lambda argv, **kw: real([sys.executable, "-c", script], **kw))
    repo = object.__new__(gitrepo.Repo)
    repo.exe, repo.top, repo.env = "git", ".", None
    with pytest.raises(gitrepo.Refused, match=r"^git grep failed: fatal: bad regex$"):
        repo.head(5, "grep", "x", ok=(0, 1))


def test_head_stops_a_slow_git(monkeypatch, capsys):
    """A git that runs past HEAD_TIMEOUT (#315) is killed and reaped while
    its output blocks, and the call is refused (exit 1) with the subcommand
    and the limit, not left running."""
    import time

    import wrapperlib

    from codebase_story import gitrepo
    script = "import sys, time; print('a:1: x', flush=True); time.sleep(20)"
    real, kids = gitrepo.subprocess.Popen, []
    monkeypatch.setattr(gitrepo.subprocess, "Popen",
                        lambda argv, **kw: kids.append(real([sys.executable, "-c", script], **kw)) or kids[-1])
    monkeypatch.setattr(gitrepo, "HEAD_TIMEOUT", 0.5)
    repo = object.__new__(gitrepo.Repo)
    repo.exe, repo.top, repo.env = "git", ".", None
    start = time.monotonic()
    rc = wrapperlib.main("codebase", lambda _: repo.head(5, "grep", "x", ok=(0, 1)) and 0, [])
    took = time.monotonic() - start
    assert rc == 1 and took < 10, (rc, took)
    assert capsys.readouterr().err == "codebase: git grep stopped after 0.5 s; narrow the pathspec or the regex.\n"
    assert len(kids) == 1 and kids[0].returncode is not None
