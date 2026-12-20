"""codebase/git.py's grep patterns: pattern files in the cache, -e patterns,
several pathspecs and the refusals, in-process (`codebase_story`).

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history and the cache the earlier ones leave.
Each check is its own test, named by the literal first argument of
has/chk/eq."""

import sys

import pytest

from codebase_story import build, doc_regex_forms, names, rev
from conftest import git, spellings, story_assert, write

NAMES = names(__file__)


@pytest.fixture(scope="module")
def story(tmp_path_factory, run):
    c = build(tmp_path_factory, run, "cbg")
    has, chk, eq, out, cbn, cbx = c.has, c.chk, c.eq, c.out, c.cbn, c.cbx
    cache, cbhome = c.cache, c.cbhome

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
    # One call per refusal: the name check (a leading / or ..), dots inside,
    # not found, too many and no patterns. @nosuch.txt's message is checked
    # at the end (patfile-missing-hint, cache-shown-as-tilde).
    nosuch = refused("code", "grep", "ref", "@nosuch.txt")
    rcs = [cbx("code", "grep", "ref", p) for p in ("@runs/../p.txt", "@/etc/passwd")] + [nosuch[0]]
    rcs += [cbx("code", "grep", "ref", p) for p in ("@many.txt", "@empty.txt")]
    eq("codebase/refuse-patfile", "1 1 1 1 1", " ".join(rcs))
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
    many += ["-e", "p20"]
    eq("codebase/refuse-e-outside", "1 1", cbx("code", "grep", "ref", "-e", "a", "../x") + " "
       + cbx("sub", "grep", "ref", "-e", "a", "lib/*"))
    # A flag after the regex is a pathspec that starts with -: refused, with
    # a hint (refuse-flag-hint).
    mixed = refused("code", "grep", "ref", "foo", "-e", "bar")
    eq("codebase/refuse-e-mixed", "1", mixed[0])
    trailing_e, too_many = refused("code", "grep", "ref", "-e", "a", "-e"), refused("code", "grep", "ref", *many)
    eq("codebase/refuse-multi-e", "1 1 1 1", " ".join([
        cbx("code", "grep", "ref", "-e"), trailing_e[0], cbx("code", "grep", "ref", "-e", ""), too_many[0]]))
    has("codebase/refuse-multi-e-msg", trailing_e[1], "-e needs a regex after it.")
    has("codebase/refuse-21-e-msg", too_many[1], "at most 20 -e patterns.")
    # Several pathspecs, -i pointed at igrep, the cache folder shown as ~.
    has("codebase/grep-multi-spec-pos", out("code", "grep", "ref", "b1", "app/*", "lib/*"), "lib/B2.java#L1: b1")
    elev = ["d%d" % i for i in range(11)]
    late_i = refused("code", "grep", "ref", "-e", "foo", "-i")
    # --ignore-case is the same case branch as -i.
    eq("codebase/refuse-grep-flags", "1 1 1", " ".join([late_i[0], mixed[0], cbx("code", "grep", "ref", "foo", *elev)]))
    has("codebase/refuse-i-hint", late_i[1], "use igrep for a case-insensitive search")
    has("codebase/refuse-flag-hint", mixed[1], "'-e': 'grep' takes no flags but -e")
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
    def bad_regex(op):
        o, rc = cbn("code", op, "ref", "b[")
        ln = o.split("\n")
        return rc == 1 and "no matches" not in o and len(ln) == 3 and ln[1].startswith(
            "codebase: git grep failed: fatal: ") and "b[" in ln[1], o
    chk("codebase/grep-bad-regex", *bad_regex("grep"))
    chk("codebase/igrep-bad-regex", *bad_regex("igrep"))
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
