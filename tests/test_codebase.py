"""codebase/git.py's read operations, its refusals and its roots as
alternatives, in-process (`codebase_story`), with a few call-form lines
through bash and pwsh (--e2e). The fetch and status steps and gh.py are in
test_codebase_fetch.py, the grep patterns in test_codebase_grep.py.

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history and the cache the earlier ones leave.
Each check is its own test, named by the literal first argument of
has/chk/eq. A refusal one function decides without git is asked of that
function (`direct`), with one whole call per kind for the way there."""

import os
import re
import shutil
import subprocess
from unittest.mock import patch

import pytest
import wrapperlib

from codebase_story import build, cb_git, gitrepo, names, rev
from conftest import BASH, IS_WIN, PLUGIN_P, git, posix, story_assert, write

NAMES = names(__file__)


def repo(c, key="code"):
    """The instance's Repo, as git.py builds it."""
    got = []
    c.call(lambda _: got.append(gitrepo.Repo(wrapperlib.instance(key, "codebase"))) or 0, [])
    return got[0]


def direct(c, fn, *args):
    """fn(*args), a function git.py calls, where a whole call runs it: its
    refusal as that call gives it, `<output>|<exit code>`."""
    def body(_):
        fn(*args)
        return 0
    return "%s|%d" % c.call(lambda _: wrapperlib.main("codebase", body, []), [])


NOT_REL = ("codebase: '%s' must be a path relative to the repository's top folder (no leading -, :, / or ~, no "
           "backslashes).\n|1")
DRIVE = "codebase: '%s' must be relative to the repository's top folder.\n|1"
DOTS = "codebase: '.' and '..' are not allowed in paths.\n|1"


@pytest.fixture(scope="module")
def ctx(tmp_path_factory, run):
    return build(tmp_path_factory, run, "cbt")


@pytest.fixture(scope="module")
def story(ctx):
    c = ctx
    has, chk, eq, out, cbn, cbx = c.has, c.chk, c.eq, c.out, c.cbn, c.cbx
    clone, cbw, inst, cache, C, CB = c.clone, c.cbw, c.inst, c.cache, c.C, c.CB
    c1, c3, c4, t = c.c1, c.c3, c.c4, c.t

    s1 = c1[:12]
    o = out("code", "status")
    has("codebase/status-checkout", o, "checkout: local-work @")
    has("codebase/status-dirty", o, "1 uncommitted changes in the root")
    has("codebase/status-ref", out("two", "status"), "ref: origin/main @")  # no ref: the default branch
    has("codebase/status-shallow", o, "shallow: no")
    resolved, rc, asked = verifies(c, "code", "resolve", s1)
    has("codebase/resolve", resolved, "%s %s" % (s1, c1))
    # The choice of the root looked the SHA up: its answer is used, not asked for again.
    eq("codebase/resolve-one-rev-parse", (0, 1), (rc, asked))
    has("codebase/resolve-ref", out("code", "resolve", "ref"), "ref " + rev(clone, "origin/main"))
    has("codebase/grep", out("code", "grep", c1, "fo+"), "app/src/A.java#L2: foo")
    has("codebase/igrep", out("code", "igrep", "ref", "foo"), "app/src/A.java#L3: FOO")
    has("codebase/grep-pathspec", out("code", "grep", "ref", "b", "lib/*.java"), "lib/B2.java#L1: b1")
    # A regex that starts with - is read as one only after -e (K3: outside
    # it, -x is the exclusion flag and any other such word an unknown flag);
    # the refusal names the bracket form, which the call form takes. No line
    # has "-x".
    o = out("code", "grep", "ref", "-e", "-x")
    has("codebase/grep-dash-regex", o, "no matches")
    has("codebase/grep-none", o, "no matches")
    o, rc = cbn("code", "grep", "ref", "-q")
    chk("codebase/grep-dash-positional-refused", rc == 1 and o.startswith("codebase: '-q': grep takes -i -l ")
        and "(a regex that starts with - starts with a bracket instead: '[-]x')" in o, o)
    o = shown = out("code", "show", c1, "app/src/A.java", "L2-L3")
    has("codebase/show-header", o, "app/src/A.java#L2-L3 @%s (6 lines in the file)" % s1)
    has("codebase/show-lines", o, "     3  l3")
    has("codebase/show-more", o, "(more: show %s app/src/A.java L4-L6)" % c1)
    eq("codebase/show-folder", "1", cbx("code", "show", "ref", "app"))
    # A last line without a newline counts (and is cited below, verify-all).
    o, rc = cbn("code", "show", "ref", "lib/N.txt", "L3")
    chk("codebase/show-past-end", rc == 1 and o == "codebase: 'lib/N.txt' has only 2 lines.\n", o)
    # K3: the range as two numbers, or on the path as a citation has it.
    want = shown
    eq("codebase/show-two-numbers", want, out("code", "show", c1, "app/src/A.java", "2", "3"))
    o, rc = cbn("code", "show", c1, "app/src/A.java", "2", "L3")
    eq("codebase/show-two-numbers-bad", "codebase: '2 L3': 'show' takes the range as Lx-Ly or as two line numbers "
       "(show <rev> '<path>' 160 200).\n|1", "%s|%d" % (o, rc))
    eq("codebase/show-hash-range", want, out("code", "show", c1, "app/src/A.java#L2-L3"))
    eq("codebase/show-hash-one-line", "app/src/A.java#L2-L2 @%s (6 lines in the file)\n     2  foo\n"
       "(more: show %s app/src/A.java L3-L6)\n" % (s1, c1), out("code", "show", c1, "app/src/A.java#L2"))
    o, rc = cbn("code", "show", c1, "app/src/A.java#L3-L1")
    eq("codebase/show-hash-range-bad", "codebase: 'L3-L1': the range must start at 1 or later and not end before it "
       "starts.\n|1", "%s|%d" % (o, rc))
    # A range on the path and one after it: the path is taken as it is.
    o, rc = cbn("code", "show", c1, "app/src/A.java#L2-L3", "L1-L2")
    eq("codebase/show-hash-and-range", "codebase: 'app/src/A.java#L2-L3' is not a file at %s (a folder? use ls).\n|1"
       % s1, "%s|%d" % (o, rc))
    o, rc = cbn("code", "show", "ref", "-n", "app/src/A.java")
    eq("codebase/refuse-show-flag", "codebase: '-n': show takes no flags: the range goes after the path as Lx-Ly or "
       "as two numbers, or on it as '<path>#Lx-Ly'; for anything else see the contract.\n|1", "%s|%d" % (o, rc))
    has("codebase/ls", out("code", "ls", "ref", "lib"), "f 6 lib/B2.java")
    o, rc_file = cbn("code", "log", "ref", "app/src/A.java")
    has("codebase/log", o, "three: change foo")
    o_range, rc_range = cbn("code", "log", "ref", "app/src/A.java", "L3-L3")
    has("codebase/log-range", o_range, "three: change foo")
    o_all, rc_all = cbn("code", "log", "ref")
    eq("codebase/log-exit", (0, 0, 0), (rc_all, rc_file, rc_range))
    # K3: -n <k>, anywhere after the operation: the newest k commits.
    rs = rev(clone, "origin/main")[:12]

    def subjects(text):
        return [ln.split(": ", 1)[1] for ln in text.splitlines()[1:]]
    o, rc = cbn("code", "log", "-n", "1", "ref")
    eq("codebase/log-n", "@%s log of .|['six: change last line']|0" % rs,
       "%s|%s|%d" % (o.splitlines()[0], subjects(o), rc))
    eq("codebase/log-hash-12", rev(clone, "origin/main")[:12], o.splitlines()[1].split(" ", 1)[0])
    eq("codebase/log-range-hash-12", 12, len(o_range.splitlines()[1].split(" ", 1)[0]))
    o, rc = cbn("code", "log", "ref", "app/src/A.java", "-n", "2")
    eq("codebase/log-n-with-path", "@%s log of app/src/A.java|['six: change last line', 'three: change foo']|0" % rs,
       "%s|%s|%d" % (o.splitlines()[0], subjects(o), rc))
    o, rc = cbn("code", "log", "ref", "-n", "1", "app/src/A.java", "L3-L3")
    eq("codebase/log-n-with-range", "@%s log of app/src/A.java#L3-L3|['three: change foo']|0" % rs,
       "%s|%s|%d" % (o.splitlines()[0], subjects(o), rc))
    eq("codebase/log-n-50-is-the-default", o_all, out("code", "log", "ref", "-n", "50"))
    want = ("codebase: '%s': log -n takes a number of commits from 1 to 50 (at most 50 commits per call; narrow the "
            "path or the range for older ones).\n|1")
    o, rc = cbn("code", "log", "ref", "-n", "51")
    eq("codebase/log-n-over-50-refused", want % "51", "%s|%d" % (o, rc))

    def log_n(*args):
        """_log_n on the flags git.py's normalising gives it for these arguments of log."""
        opts = cb_git._flags("log", cb_git._no_bare(["code", "log", *args])[2:])[1]
        return direct(c, cb_git._log_n, opts)
    eq("codebase/log-n-not-a-number-refused", [want % "0", want % "x"], [log_n("ref", "-n", k) for k in ("0", "x")])
    o, rc = cbn("code", "log", "ref", "-n")
    eq("codebase/log-n-needs-number", "codebase: -n needs a number of commits after it.\n|1", "%s|%d" % (o, rc))
    # A `--` right after -n is its value, as after grep's flags that take one.
    eq("codebase/log-n-double-dash-is-its-value", want % "--", log_n("ref", "-n", "--", "5"))
    o, rc = cbn("code", "log", "ref", "--oneline")
    eq("codebase/refuse-log-flag", "codebase: '--oneline': log takes -n <k> (the newest k commits, k from 1 to 50) "
       "and no other flag; for anything else see the contract.\n|1", "%s|%d" % (o, rc))
    has("codebase/blame", out("code", "blame", "ref", "app/src/A.java", "L3-L3"), "FOO")
    eq("codebase/branches", "main",
       " ".join(ln.split(" ")[0].replace("origin/", "", 1) for ln in out("code", "branches").splitlines()))
    eq("codebase/contains", "origin/main", out("code", "contains", c1).rstrip("\n"))
    git(clone, "commit", "-q", "-m", "seven: local only", "--allow-empty")
    has("codebase/contains-unpushed", out("code", "contains", "local-work"), "unpushed:")
    eq("codebase/verify", "ok: app/src/A.java#L2-L3 @%s" % s1,
       out("code", "verify", c1, "app/src/A.java", "L2-L3").rstrip("\n"))
    eq("codebase/verify-missing", "1", cbx("code", "verify", c1, "app/src/Z.java", "L1-L1"))
    # A path ending in CR names no file (git's line input would drop the CR).
    o, rc = cbn("code", "verify", c1, "app/src/A.java\r", "L1-L1")
    eq("codebase/verify-cr-path", "broken: app/src/A.java\r does not exist at %s\n|1" % s1, "%s|%d" % (o, rc))
    # verify-all and drift-all check each citation as verify and drift do
    # (check_one), so the page cites one range per result: verify's past-end
    # range, and one per drift result. Its name has a space.
    rsha = rev(clone, "origin/main")
    page = "wiki/my page.md"
    write(cbw / page, "a (Codebase code: app/src/A.java#L2-L3 @%s) b app/src/A.java#L5-L9 @%s\n"
          "c lib/C.java#L1 @%s; again app/src/A.java#L2-L3 @%s\n"
          "d app/src/A.java#L1-L2 @%s, app/src/A.java#L4-L5 @%s, lib/B.java#L1-L2 @%s, app/src/A.java#L1-L2 @%s\n"
          "e lib/N.txt#L2 @%s\n"
          % (s1, s1, c4, s1, c3, s1, c3, rsha, rsha))
    write(cache / "runs/r2/answer.md", "C1: app/src/A.java#L2-L3 @%s\r\n" % s1)
    o, rc = cbn("code", "verify-all", page)
    o += "exit=%d\n" % rc
    chk("codebase/verify-all-quiet", "-> ok:" not in o, o)
    chk("codebase/verify-all-nofetch", "compared with" not in o, o)
    eq("codebase/refuse-all-flag", "1", cbx("code", "verify-all", page, "--quiet"))
    has("codebase/verify-all-broken", o, "app/src/A.java#L5-L9 @%s -> broken: app/src/A.java has 6 lines" % s1)
    has("codebase/verify-past-end", o, "app/src/A.java#L5-L9 @%s -> broken: app/src/A.java has 6 lines at %s, "
        "the citation ends at L9\n" % (s1, s1))
    has("codebase/verify-all-tally", o, "8 citations: 1 broken, 7 ok")
    has("codebase/verify-all-exit", o, "exit=1")
    has("codebase/verify-all-space", o, "citations: ")
    o = out("code", "drift-all", page, "--all")
    has("codebase/drift-all", o, "lib/C.java#L1 @%s -> deleted" % c4)
    has("codebase/drift-all-tally", o, "8 citations: 1 broken, 1 changed-elsewhere, 1 changed-overlap, 1 deleted, "
        "1 moved, 1 renamed, 2 unchanged")
    has("codebase/drift-all-fetch", o, "compared with origin/main as of the last fetch")
    has("codebase/drift-all-stamp", o, "last fetch: ")
    has("codebase/drift-elsewhere", o, "app/src/A.java#L1-L2 @%s -> changed-elsewhere" % c3)
    has("codebase/drift-moved", o, "app/src/A.java#L4-L5 @%s -> moved L5-L6" % s1)
    has("codebase/drift-overlap", o, "app/src/A.java#L2-L3 @%s -> changed-overlap" % s1)
    has("codebase/drift-renamed", o, "lib/B.java#L1-L2 @%s -> renamed lib/B2.java" % c3)
    has("codebase/drift-deleted", o, "lib/C.java#L1 @%s -> deleted" % c4)
    has("codebase/drift-all-same", o, "app/src/A.java#L1-L2 @%s -> unchanged" % rsha)
    # The drift op itself, once.
    o, rc = cbn("code", "drift", "ref", "app/src/A.java", "L1-L2")
    eq("codebase/drift-same", "unchanged (origin/main @%s)\n|0" % rsha[:12], "%s|%d" % (o, rc))
    o, rc = cbn("code", "verify-all", "@runs/r2/answer.md", "--all")
    has("codebase/verify-all-cache", o + "exit=%d" % rc, "1 citations: 1 ok\nexit=0")
    has("codebase/verify-all-ok", o, "app/src/A.java#L2-L3 @%s -> ok: app/src/A.java#L2-L3 @%s" % (s1, s1))
    # A leading .. or / fails the same name check; dots inside, a missing file.
    eq("codebase/refuse-all-paths", "1 1 1", " ".join(cbx("code", "verify-all", p) for p in
                                                   ("@runs/../../x", "/etc/passwd", "wiki/none.md")))
    has("codebase/sub-ls", out("sub", "ls", "ref"), "d - app/src")
    outside = "codebase: '%s' is outside the root of 'sub' (app/).\n|1"
    eq("codebase/sub-outside", outside % "lib/B2.java", "%s|%d" % cbn("sub", "show", "ref", "lib/B2.java"))
    eq("codebase/sub-sibling", outside % "apples/x", direct(c, repo(c, "sub").path_ok, "apples/x"))
    has("codebase/sub-grep-scoped", out("sub", "grep", "ref", "b1"), "no matches")
    eq("codebase/refuse-unknown-op", "1", cbx("code", "checkout", "ref"))
    eq("codebase/refuse-extra-args", "1", cbx("code", "show", "ref", "app/src/A.java", "L1-L2", "--output=x"))
    eq("codebase/refuse-few-args", "1", cbx("code", "show", "ref"))
    r = repo(c)
    eq("codebase/refuse-dotdot", DOTS, "%s|%d" % cbn("code", "show", "ref", "app/../lib/B2.java"))
    eq("codebase/refuse-abs", NOT_REL % "/etc/passwd", direct(c, r.path_ok, "/etc/passwd"))
    # show and grep refuse a word with a leading - as a flag (refuse-show-flag);
    # ls, blame, verify and drift take it to these two.
    eq("codebase/refuse-option-path", NOT_REL % "--output=x", direct(c, r.path_ok, "--output=x"))
    eq("codebase/refuse-option-rev", "codebase: '--output=x' is not a SHA or a plain ref name.\n|1",
       direct(c, r.rev_name, "--output=x"))
    eq("codebase/refuse-magic-spec", NOT_REL % ":(top)", direct(c, r.path_ok, ":(top)", True))
    eq("codebase/refuse-range-rev", "codebase: 'ref..HEAD' is not a plain ref name.\n|1",
       direct(c, r.rev_name, "ref..HEAD"))
    # Through show: show-hash-range-bad.
    eq("codebase/refuse-bad-range", [("codebase: 'L3-L1': the range must start at 1 or later and not end before it "
                                      "starts.\n|1"), "codebase: '3x' is not a line range Lx-Ly.\n|1"],
       [direct(c, gitrepo.rng, x) for x in ("L3-L1", "3x")])
    eq("codebase/refuse-unknown-rev", "1", cbx("code", "show", "deadbeef", "app/src/A.java"))
    eq("codebase/refuse-wrong-type", "1", cbx("mail", "status"))
    eq("codebase/refuse-no-instance", "1", cbx("nosuch", "status"))
    eq("codebase/refuse-outside-git", 1, c.cbn("code", "status", cwd=t)[1])
    rev_first(c)
    write(inst / "ph.md", "---\nkey: ph\ntype: codebase\nroots:\n  - %s\nref: TBD\n---\n" % C)
    has("codebase/refuse-invalid-instance", out("ph", "status"), "doesn't validate")
    (inst / "ph.md").unlink()
    has("codebase/refuse-newline-key", out("code\nx", "status"), "invalid instance key")
    # A root with backslashes, doubled slashes and a trailing one (expanded).
    write(inst / "bs.md", "---\nkey: bs\ntype: codebase\nroots:\n  - %s\\\\clone//app\\\\\nref: origin/main\n---\n" % CB)
    has("codebase/root-expanded", out("bs", "status"), "root: %s/clone/app (folder app of" % CB)
    (inst / "bs.md").unlink()
    roots(c)
    bare_double_dash(c, resolved)
    call_form_core(c, r)
    shallow(c)
    no_cache_folder(c)
    contains_filter(c)
    return c.st


def verifies(c, *args):
    """One git.py call: (output, exit code, how many `git rev-parse
    --verify` it started)."""
    argvs, real = [], subprocess.Popen

    def counting(argv, **kw):
        argvs.append(argv)
        return real(argv, **kw)
    with patch.object(subprocess, "Popen", counting):
        o, rc = c.cbn(*args)
    return o, rc, sum("--verify" in a for a in argvs)


def rev_first(c):
    """#319: the revision left out, a pattern or a path in its place: the
    refusal says <rev> goes first, not to fetch. A hex string the clone
    lacks still says to fetch; a ref name still works."""
    def said(*args):
        o, rc = c.cbn("code", *args)
        return "%s|%d" % (o, rc)

    hint = " takes <rev> first (the run's pinned SHA), then its arguments; '%s' looks like a path or a pattern.\n|1"
    c.eq("codebase/rev-first-grep-word", "codebase: 'some_table' is not a commit in this clone. grep"
         + hint % "some_table", said("grep", "some_table", "app"))
    c.eq("codebase/rev-first-grep-regex", "codebase: 'fo+' is not a SHA or a plain ref name. grep" + hint % "fo+",
         said("grep", "fo+", "app"))
    c.eq("codebase/rev-first-files", "codebase: 'app/src' is not a commit in this clone. files" + hint % "app/src",
         said("files", "-e", "foo", "app/src"))
    c.eq("codebase/rev-first-ls", "codebase: 'app/src/' is not a commit in this clone. ls" + hint % "app/src/",
         said("ls", "app/src/"))
    c.eq("codebase/rev-first-verify", "codebase: 'app/src/A.java' is not a commit in this clone. verify"
         + hint % "app/src/A.java", said("verify", "app/src/A.java", "L1-L2", "x"))
    c.eq("codebase/rev-first-hex-fetch", "codebase: 'deadbeef' is not a commit in this clone (fetch first?).\n|1",
         said("ls", "deadbeef", "app"))
    c.has("codebase/rev-first-ref-name", c.out("code", "ls", "origin/main", "app"), "d - app/src")


def contains_filter(c):
    """contains lists at most 50 branches: it says how many it left out, and
    takes a plain text that keeps only the branches holding it. Last in the
    story: it adds remote branches to the clone."""
    has, eq, out, cbn, clone, c1 = c.has, c.eq, c.out, c.cbn, c.clone, c.c1
    names = ["feature/b%02d" % i for i in range(52)] + ["release/1.0", "release/2.0"]
    for n in names:
        write(clone / ".git/refs/remotes/origin" / n, c1 + "\n")  # as update-ref would, without a process each
    every = ["origin/" + n for n in names] + ["origin/main"]  # as git sorts them
    o = out("code", "contains", c1)
    eq("codebase/contains-cut", every[:50] + ["(5 more; give a filter)"], o.splitlines())
    eq("codebase/contains-filter", "origin/release/1.0\norigin/release/2.0\n",
       out("code", "contains", c1, "release/"))
    has("codebase/contains-filter-cut", out("code", "contains", c1, "feature/"), "\n(2 more; give a filter)\n")
    # No branch with the text holds it: that is not "unpushed".
    eq("codebase/contains-filter-none", "|0", "%s|%d" % cbn("code", "contains", c1, "nosuch"))
    has("codebase/contains-filter-unpushed", out("code", "contains", "local-work", "release/"), "unpushed:")
    eq("codebase/contains-filter-refused", "codebase: the filter is a plain text (letters, digits, . _ / -).\n|1",
       "%s|%d" % cbn("code", "contains", c1, "release/*"))


def no_cache_folder(c):
    """Only fetch, and a grep's bulk list, make the cache folder: status, a
    pattern file (the grep is refused before its bulk list) and drift-all
    look in it, as the old bash wrapper's [ -f ] did."""
    sub = c.cbhome / ".cache/wiki-sources/cbw/sub"
    shutil.rmtree(sub, ignore_errors=True)  # sub-grep-scoped's bulk list
    o = c.out("sub", "status") + c.out("sub", "grep", "ref", "@p.txt") + c.out("sub", "drift-all", "@a.md")
    c.chk("codebase/no-cache-folder-made", not sub.exists() and "last fetch: none by git.py" in o
          and "pattern file '~/.cache/wiki-sources/cbw/sub/p.txt' not found" in o
          and "/.cache/wiki-sources/cbw/sub/a.md' not found." in o, o)


def shallow(c):
    """A shallow clone: status says from when, log says where it stops."""
    git(c.cb, "clone", "-q", "--depth", "1", "file://" + ("" if c.CB.startswith("/") else "/") + posix(c.remote),
        "shallow")
    write(c.inst / "sh.md", "---\nkey: sh\ntype: codebase\nroots:\n  - %s/shallow\n---\n" % c.CB)
    c.chk("codebase/status-shallow-yes", re.search(r"\nshallow: yes, history from [0-9]{4}-[0-9]{2}-[0-9]{2} \(older "
                                                   r"log and blame unavailable\)\n", c.out("sh", "status")))
    c.has("codebase/log-shallow", c.out("sh", "log", "ref"), "(shallow clone: history stops at the shallow boundary)\n")


def roots(c):
    """`roots:` as alternatives: the first usable item; a later clone that
    has the SHA asked for; skipped items, with why, in status."""
    has, eq, out, cbn, inst, C, CB = c.has, c.eq, c.out, c.cbn, c.inst, c.C, c.CB
    clone = c.clone
    eq("codebase/two-roots-first", "root: %s (folder . of %s)" % (C, C),
       [ln for ln in out("two", "status").split("\n") if ln.startswith("root:")][0])
    missing = CB + "/nowhere"
    write(inst / "alt.md", "---\nkey: alt\ntype: codebase\nroots:\n  - %s\n  - %s/ghclone\n  - %s\n"
          "ref: origin/main\n---\n" % (missing, CB, C))
    o = out("alt", "status")
    has("codebase/roots-first-missing", o, "root: %s/ghclone (folder . of %s/ghclone)" % (CB, CB))
    has("codebase/status-chosen-and-skipped", o, "root skipped: %s (is not a folder on this machine)\n"
        "remote: origin " % missing)
    # A commit only in the clone (not pushed, so not in ghclone): the later root.
    local = rev(clone, "local-work")
    o, rc, asked = verifies(c, "alt", "resolve", local[:12])
    eq("codebase/roots-sha-in-later-clone", "%s %s|0" % (local[:12], local), "%s|%d" % (o.split(" (")[0], rc))
    eq("codebase/roots-sha-in-later-clone-rev-parses", 2, asked)  # one per root
    # verify-all and drift-all pick the clone per citation, as verify and
    # drift do: c1 is in both clones, local only in the later one.
    cited = "app/src/A.java#L1-L2 @%s" % local[:12]
    write(c.cbw / "wiki/alt.md", "%s and lib/B.java#L1 @%s.\n" % (cited, c.c1[:12]))
    o, rc = cbn("alt", "verify", local[:12], "app/src/A.java", "L1-L2")
    eq("codebase/roots-verify-sha-in-later-clone", "ok: %s\n|0" % cited, "%s|%d" % (o, rc))
    o, rc = cbn("alt", "verify-all", "wiki/alt.md", "--all")
    eq("codebase/roots-verify-all-sha-in-later-clone",
       "%s -> ok: %s\nlib/B.java#L1 @%s -> ok: lib/B.java#L1-L1 @%s\n2 citations: 2 ok\n|0"
       % (cited, cited, c.c1[:12], c.c1[:12]), "%s|%d" % (o, rc))
    o, rc = cbn("alt", "drift-all", "wiki/alt.md", "--all")
    c.chk("codebase/roots-drift-all-sha-in-later-clone", rc == 0 and "not a commit" not in o
          and o.split("\n")[0] == "%s -> %s" % (cited, c.out("alt", "drift", local[:12], "app/src/A.java",
                                                               "L1-L2").rstrip("\n")), o)
    write(c.cbw / "wiki/alt2.md", "%s, lib/B.java#L1 @deadbeefdead\n" % cited)
    o, rc = cbn("alt", "verify-all", "wiki/alt2.md")
    eq("codebase/roots-verify-all-sha-in-none", "lib/B.java#L1 @deadbeefdead -> 'deadbeefdead' is not a commit in "
       "this clone (fetch first?).\n2 citations: 1 'deadbeefdead', 1 ok\n|1", "%s|%d" % (o, rc))
    # A flag before <rev> (K3): the clone is still chosen by the SHA.
    o, rc = cbn("alt", "grep", "-i", local[:12], "foo", "app/*")
    eq("codebase/grep-flag-before-rev-second-root", "@%s grep foo in app/*\napp/src/A.java#L3: FOO\n|0" % local[:12],
       "%s|%d" % (o, rc))
    o, rc, asked = verifies(c, "alt", "resolve", "deadbeefdead")
    eq("codebase/roots-sha-in-none", "codebase: 'deadbeefdead' is not a commit in this clone (fetch first?).\n|1",
       "%s|%d" % (o, rc))
    eq("codebase/roots-sha-in-none-asked-again", 3, asked)  # one per root, then the first root's own answer
    other = "/home/u/src/clone" if IS_WIN else "C:/src/clone"
    write(inst / "plat.md", "---\nkey: plat\ntype: codebase\nroots:\n  - %s\n  - %s\n---\n" % (other, C))
    # A /home/... item on Windows, a C:/... item on Linux.
    has("codebase/roots-other-platform-path", out("plat", "status"), "root skipped: %s (is not a path on this machine)\nremote:" % other)
    notgit = posix(c.t / "notgit")
    os.makedirs(notgit, exist_ok=True)
    write(inst / "none.md", "---\nkey: none\ntype: codebase\nroots:\n  - %s\n  - %s\n  - %s\n---\n"
          % (missing, other, notgit))
    o, rc = cbn("none", "status")
    eq("codebase/roots-none-found", "codebase: no root of 'none' is usable on this machine: '%s' is not a folder on "
       "this machine; '%s' is not a path on this machine; '%s' is not inside a git work tree.\n|1"
       % (missing, other, notgit), "%s|%d" % (o, rc))
    write(inst / "one.md", "---\nkey: one\ntype: codebase\nroots:\n  - %s\n---\n" % missing)
    o, rc = cbn("one", "status")
    eq("codebase/roots-one-not-found", "codebase: root '%s' of 'one' is not a folder on this machine.\n|1"
       % missing, "%s|%d" % (o, rc))
    o, rc = cbn("alt", "fetch")
    has("codebase/roots-fetch-by-path", o + "|%d" % rc, "fetched origin (using the user's git credentials")


def bare_double_dash(c, resolved):
    """R1: a bare `--` is ignored anywhere, but right after a -e, where it
    is that -e's regex (an option's value is taken first). resolved: what
    `resolve <s1>` gave."""
    s1 = c.c1[:12]
    c.eq("codebase/bare-double-dash", resolved, c.out("--", "code", "--", "resolve", "--", s1, "--"))
    write(c.clone / "lib/dd.txt", "a -- b\nfoo\n-e\n")
    git(c.clone, "add", "lib/dd.txt")
    git(c.clone, "commit", "-qm", "dd")
    sha = rev(c.clone)
    o, rc = c.cbn("code", "grep", sha, "-e", "--", "-e", "foo", "lib/dd.txt")
    c.eq("codebase/double-dash-after-e-is-its-regex",
         "@%s grep --|foo in lib/dd.txt\nlib/dd.txt#L1: a -- b\nlib/dd.txt#L2: foo\n|0" % sha[:12], "%s|%d" % (o, rc))
    o, rc = c.cbn("code", "--", "grep", sha, "--", "-e", "--", "--", "-e", "foo", "--", "lib/dd.txt", "--")
    c.eq("codebase/double-dash-free-standing-ignored",
         "@%s grep --|foo in lib/dd.txt\nlib/dd.txt#L1: a -- b\nlib/dd.txt#L2: foo\n|0" % sha[:12], "%s|%d" % (o, rc))
    # A -e that is a -e's regex takes no value of its own.
    o, rc = c.cbn("code", "igrep", sha, "-e", "-e", "--", "-e", "--", "lib/dd.txt")
    c.eq("codebase/double-dash-after-e-value",
         "@%s grep -e|-- in lib/dd.txt\nlib/dd.txt#L1: a -- b\nlib/dd.txt#L3: -e\n|0" % sha[:12], "%s|%d" % (o, rc))
    # The same after K3's other flags with a value: the -- is the value.
    o, rc = c.cbn("code", "grep", sha, "foo", "-C", "--", "--", "-x", "--")
    c.eq("codebase/double-dash-after-flag-value", "codebase: '--': -C takes a number of lines from 0 to 10 (at most "
         "10 lines of context; for more, show the range).\n|1", "%s|%d" % (o, rc))
    # grep's -n takes no value: a `--` after it is free-standing.
    c.eq("codebase/double-dash-after-grep-n-ignored", c.out("code", "grep", sha, "foo", "lib/dd.txt"),
         c.out("code", "grep", sha, "-n", "--", "foo", "lib/dd.txt"))
    o, rc = c.cbn("code", "grep", sha, "-e", "--")
    c.eq("codebase/double-dash-only-regex", "0 True", "%d %s" % (rc, "lib/dd.txt#L1: a -- b" in o))


def call_form_core(c, r):
    """git.py is the boundary for what the call form's quoted text lets
    through (`\\`, drives, UNC paths, `..` with backslashes, `:` magic):
    path_ok (r's), with one whole call each for show, ls and grep."""
    eq, cbn = c.eq, c.cbn

    def path(p, glob=False):
        return direct(c, r.path_ok, p, glob)
    eq("codebase/backslash-path-refused", NOT_REL % "app\\src\\A.java", path("app\\src\\A.java"))
    eq("codebase/drive-path-refused", [DRIVE % "C:/x", DRIVE % "C:x"],
       ["%s|%d" % cbn("code", "show", "ref", "C:/x"), path("C:x", glob=True)])
    eq("codebase/unc-path-refused", [NOT_REL % "\\\\srv\\share\\x", NOT_REL % "//srv/share"],
       [path("\\\\srv\\share\\x"), "%s|%d" % cbn("code", "ls", "ref", "//srv/share")])
    eq("codebase/dotdot-backslash-refused", [NOT_REL % "..\\x", NOT_REL % "a\\..\\b"],
       [path("..\\x"), path("a\\..\\b")])
    eq("codebase/rootrel-backslash-refused", NOT_REL % "\\x", path("\\x"))
    o, rc = cbn("code", "grep", "ref", "@..\\x")
    eq("codebase/pattern-file-dotdot-backslash-refused", "1 True", "%d %s" % (rc, "a pattern file is @<path" in o))
    eq("codebase/colon-magic-refused", [NOT_REL % ":^lib", NOT_REL % ":(exclude)lib"],
       ["%s|%d" % cbn("code", "grep", "ref", "x", ":^lib"), path(":(exclude)lib", glob=True)])


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_codebase(name, story):
    story_assert(story, name)


@pytest.mark.checks("codebase/every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == NAMES


@pytest.mark.parametrize("body, x, c, room, rows, rest", [
    pytest.param(["ab", "", "cdef"], 1, 1, 6, [(1, "ab"), (2, ""), (3, "cdef")], "", id="codebase/whole-fits"),
    pytest.param(["ab", "", "cdef"], 1, 1, 5, [(1, "ab"), (2, ""), (3, "cde …")], "L3-L3 C4", id="codebase/whole-capped"),
    pytest.param(["ab", "", "cdef"], 1, 1, 2, [(1, "ab"), (2, "")], "L3-L3 C1", id="codebase/whole-capped-between-lines"),
    pytest.param(["ab", "cdef"], 1, 2, 9, [(1, "b"), (2, "cdef")], "", id="codebase/whole-from-first-line-only"),
    pytest.param(["abcdef"], 1, 3, 2, [(1, "cd …")], "L1-L1 C5", id="codebase/whole-goes-on"),
    # Characters, not bytes.
    pytest.param(["æ€🙂øå"], 1, 2, 2, [(1, "€🙂 …")], "L1-L1 C4", id="codebase/whole-utf-8"),
])
def test_whole(body, x, c, room, rows, rest):
    assert gitrepo.whole(body, x, len(body), c, room) == (rows, rest)


@pytest.mark.checks("codebase/show-long-lines")
def test_show_long_lines(ctx):
    """show cuts at 300 characters; C<n> prints the rest, in parts of
    20,000 characters whose last line names the next call. On a branch of
    its own, made by one process, and one Repo (process_starts.py)."""
    text = "æ€🙂x" * 11000
    blob = ("one\n%s\nthree\n" % text).encode()
    subprocess.run(["git", "-C", str(ctx.clone), "fast-import", "--quiet"], check=True, input=(
        b"commit refs/heads/long\ncommitter T <t@example.com> 1700000000 +0000\ndata 1\nc\n"
        b"M 100644 inline p.md\ndata %d\n%s\n" % (len(blob), blob)))
    r = repo(ctx)

    def show(*args):
        o, rc = ctx.call(lambda _: wrapperlib.main("codebase", lambda _: cb_git.op_show(r, ["long", *args]), []), [])
        return re.sub(r"@[0-9a-f]{12} ", "@SHA ", o, count=1), rc

    head = "p.md#%s @SHA (3 lines in the file)%s\n"
    assert show("p.md", "L2") == (head % ("L2-L2", "") + "     2  %s …\n(more: show long p.md L3-L3)\n" % text[:300], 0)
    assert show("p.md#L2-L3", "C19998") == (
        head % ("L2-L3", ", from character 19998") + "     2  %s …\n(more, at most 20000 characters per call: show "
        "long p.md L2-L3 C39998)\n" % text[19997:39997], 0)
    assert show("p.md", "2", "2", "C39998") == (
        head % ("L2-L2", ", from character 39998") + "     2  %s\n(more: show long p.md L3-L3 C1)\n" % text[39997:], 0)
    assert show("p.md", "L1", "C4") == ("codebase: L1 of 'p.md' has only 3 characters.\n", 1)


@pytest.mark.checks("codebase/show-takes-five")
def test_show_takes_five():
    """<rev>, the path, two numbers and C<n> pass the count."""
    five = ["ref", "p", "1", "2", "C1"]
    cb_git._counts("show", five, five)
    with pytest.raises(wrapperlib.Refused):
        cb_git._counts("show", [*five, "x"], [*five, "x"])


@pytest.mark.parametrize("args, want", [
    pytest.param(["p", "C1"], ("p", "", 1), id="codebase/show-args-c-alone"),
    pytest.param(["C1"], ("C1", "", 0), id="codebase/show-args-path-named-c1"),
    pytest.param(["p", "1", "2", "3"], "'show' takes one range (Lx-Ly or two line numbers), then C<n> or nothing.",
                 id="codebase/show-args-two-ranges"),
    pytest.param(["p", "C0"], "'C0': characters are counted from C1.", id="codebase/show-args-c-zero"),
])
def test_show_args(args, want):
    if isinstance(want, tuple):
        assert cb_git._show_args(args) == want
    else:
        with pytest.raises(wrapperlib.Refused) as e:
            cb_git._show_args(args)
        assert str(e.value) == want


@pytest.mark.checks("codebase/git-exe-only")
def test_git_exe_only(ctx, tmp_path):
    """On Windows only a git.exe runs: a git.cmd first on PATH (which would
    hand regexes to cmd.exe) is refused."""
    if not IS_WIN:
        pytest.skip("PATHEXT and batch files are Windows'")
    write(tmp_path / "git.cmd", "@exit /b 0\n")
    o, rc = ctx.cbn("code", "status", extra={"PATH": str(tmp_path) + os.pathsep + ctx.path})
    assert (rc, "not a program (.exe)" in o) == (1, True), o


# --- end to end: the call form in a real shell --------------------------------

PY = "py -3" if IS_WIN else "python3"


def _shell(name):
    if name == "pwsh":
        pwsh = shutil.which("pwsh")
        if pwsh is None:
            if IS_WIN:
                pytest.fail("pwsh (PowerShell 7) not on PATH")
            pytest.skip("pwsh not on PATH")
        return lambda f: [pwsh, "-NoProfile", "-NonInteractive", "-File", posix(f)]
    return lambda f: [BASH, posix(f)]


@pytest.mark.parametrize("shell", [
    pytest.param("bash", id="codebase/e2e-bash", marks=pytest.mark.e2e_only("a shell")),
    pytest.param("pwsh", id="codebase/e2e-pwsh", marks=pytest.mark.e2e_only("another shell")),
])
def test_e2e_call_form(shell, ctx, tmp_path):
    """The contract's lines as a session runs them: status, a grep whose
    quoted regex has a backslash and braces, a refusal, and K3's forms (grep
    flags and `.`, a citation's range on show's path, files, log -n)."""
    head = "%s -I -S -X utf8 '%s/scripts/wiki.py' run codebase git.py code " % (PY, PLUGIN_P)
    want = (("status", 0, "instance: code\n"), ("grep ref '^\\s{2}x'", 0, " grep ^\\s{2}x in .\n"),
            ("show ref '../x'", 1, "codebase: '.' and '..' are not allowed in paths.\n"),
            # K3's forms, as the contract writes them.
            ("grep ref -i -C 1 'foo' .", 0, "app/src/A.java#L3: FOO\napp/src/A.java#L4- l3\n"),
            ("show ref 'app/src/A.java#L1-L2'", 0, "app/src/A.java#L1-L2 @"),
            ("files ref 'A[.]java'", 0, "\napp/src/A.java @"),
            ("log ref -n 1 'app/src/A.java'", 0, "six: change last line\n"))
    for i, (args, rc, sub) in enumerate(want):
        f = write(tmp_path / ("call%d.%s" % (i, "ps1" if shell == "pwsh" else "sh")),
                  head + args + ("\nexit $LASTEXITCODE\n" if shell == "pwsh" else "\n"))
        r = subprocess.run(_shell(shell)(f), cwd=str(ctx.cbw), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, env=dict(os.environ, **ctx.env), timeout=120)
        assert (r.returncode, sub in r.stdout.decode("utf-8", "replace")) == (rc, True), (args, r)
