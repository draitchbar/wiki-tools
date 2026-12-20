"""codebase/git.py's citation checks (gitcite.py): verify-all and drift-all
over one `git cat-file --batch` per clone, their results against the
one-citation verify and drift, and verify's wide note, in-process
(`codebase_story`). The git processes a call starts are counted through
`gitrepo.run`, which starts every one of them here.

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history the earlier ones leave. Each check is its
own test, named by the literal first argument of has/chk/eq."""

from unittest.mock import patch

import pytest

from codebase_story import build, gitrepo, names, rev
from conftest import git, story_assert, write

NAMES = names(__file__)


def _sub(argv):
    """The git subcommand of a counted call (Repo.g's form, or pick_root's)."""
    return argv[6] if argv[3] == "--no-pager" else argv[3]


@pytest.fixture(scope="module")
def story(tmp_path_factory, run):
    c = build(tmp_path_factory, run, "cbc")
    has, chk, eq, out, cbn = c.has, c.chk, c.eq, c.out, c.cbn
    clone, cbw, c1, c3, c4 = c.clone, c.cbw, c.c1, c.c3, c.c4
    s1, s3, s4 = c1[:12], c3[:12], c4[:12]
    rsha = rev(clone, "origin/main")
    argvs = []

    def counted(*args):
        """One git.py call: (output, exit code, the git subcommands it
        started); the calls themselves are left in `argvs`."""
        argvs.clear()
        real = gitrepo.run

        def counting(argv, env, data=b""):
            argvs.append(argv)
            return real(argv, env, data)

        with patch.object(gitrepo, "run", counting):
            o, rc = cbn(*args)
        return o, rc, [_sub(a) for a in argvs]

    def picks():
        """The last counted call's rev-parse calls that look for a SHA in the first root (_clone)."""
        return sum(a[3] == "--no-pager" and a[6:9] == ["rev-parse", "--verify", "--quiet"] for a in argvs)

    def page(name, cites):
        write(cbw / name, "".join("- %s.\n" % x for x in cites))
        return name

    # A.java has 6 lines at c1 and 7 from c3 on: every range of up to 3 lines.
    spans = ["L%d-L%d" % (x, y) for x in range(1, 7) for y in range(x, min(x + 3, 7))]

    # verify-all: one batch, and as many git processes for 3 citations as for 45.
    few = page("wiki/few.md", ["app/src/A.java#L1-L2 @" + s1, "lib/B.java#L1 @" + s3, "lib/N.txt#L2 @" + s4])
    many = page("wiki/many.md", ["app/src/A.java#%s @%s" % (sp, sha) for sha in (s1, s3, c4) for sp in spans])
    o1, rc1, few_calls = counted("code", "verify-all", few)
    o2, rc2, many_calls = counted("code", "verify-all", many)
    chk("codebase/verify-all-one-batch", few_calls.count("cat-file") == 1 and many_calls.count("cat-file") == 1
        and sorted(few_calls) == sorted(many_calls) and (rc1, rc2) == (0, 0)
        and "3 citations: 3 ok\n" in o1 and "45 citations: 45 ok\n" in o2, (few_calls, many_calls, o1, o2))

    # drift-all: a diff only for a file that changed, once per file and SHA
    # however the SHA is written; none when nothing changed.
    few = page("wiki/dfew.md", ["app/src/A.java#L1-L2 @" + s3, "lib/C.java#L1 @" + s4, "lib/N.txt#L1 @" + s4])
    many = page("wiki/dmany.md", ["app/src/A.java#%s @%s" % (sp, sha) for sha in (s3, c3[:20], rsha) for sp in spans]
                + ["lib/C.java#L1 @" + sha for sha in (s4, c4[:14], c4)] + ["lib/N.txt#%s @%s" % (sp, s4)
                                                                           for sp in ("L1", "L2", "L1-L2")])
    same = page("wiki/dsame.md", ["app/src/A.java#%s @%s" % (sp, rsha) for sp in spans] + ["lib/N.txt#L1 @" + s4])
    o1, rc1, few_calls = counted("code", "drift-all", few)
    o2, rc2, many_calls = counted("code", "drift-all", many)
    o3, rc3, same_calls = counted("code", "drift-all", same)
    chk("codebase/drift-all-diff-only-changed", few_calls.count("diff") == 2 and many_calls.count("diff") == 2
        and same_calls.count("diff") == 0 and sorted(few_calls) == sorted(many_calls)
        and [x.count("cat-file") for x in (few_calls, many_calls, same_calls)] == [1, 1, 1]
        and (rc1, rc2, rc3) == (0, 0, 0) and "16 citations: 16 unchanged\n" in o3,
        (few_calls, many_calls, same_calls, o1, o2, o3))
    has("codebase/drift-all-many-tally", o2, "51 citations: 30 changed-elsewhere, 3 deleted, 18 unchanged\n")

    # Each citation's line is the one-citation result: ok, a missing file,
    # past the end, a SHA no clone has, a path and ranges the check refuses,
    # a folder (the batch answers a tree, with a body) with a good citation
    # after it, one file cited three times, a last line without a newline.
    cites = ["app/src/A.java#L2-L3 @" + s1, "app/src/Z.java#L1 @" + s1, "app/src/A.java#L5-L9 @" + s1,
             "lib/B.java#L1 @deadbeefdead", "app/../lib/B.java#L1 @" + s1, "app/src/A.java#L3-L1 @" + s1,
             "app/src/A.java#L0 @" + s1, "lib#L1 @" + s1, "lib/B.java#L1-L2 @" + s1, "app/src/A.java#L1 @" + s1,
             "app/src/A.java#L6 @" + s1, "lib/N.txt#L2 @" + s4, "lib/N.txt#L3 @" + s4, "lib/C.java#L1 @" + c4,
             "lib/B.java#L2 @" + s3, "app/src/A.java#L4-L5 @" + s1, "app/src/A.java#L1-L2 @" + rsha]
    both = page("wiki/both.md", cites)
    got = {}
    for op in ("verify", "drift"):
        want = []
        for x in cites:
            p, span, sha = x.split("#")[0], x.split("#")[1].split(" @")[0], x.split(" @")[1]
            line = out("code", op, sha, p, span).rstrip("\n")
            want.append("%s -> %s" % (x, line.removeprefix("codebase: ")))
        o, rc = cbn("code", op + "-all", both, "--all")
        got[op] = want, o.split("\n")[:len(cites)], rc, o
    eq("codebase/verify-all-batch-results-equal", got["verify"][0], got["verify"][1])
    eq("codebase/drift-all-batch-results-equal", got["drift"][0], got["drift"][1])
    eq("codebase/cite-all-batch-exit", (1, 1), (got["verify"][2], got["drift"][2]))
    has("codebase/verify-all-folder-then-good", got["verify"][3], "lib#L1 @%s -> broken: lib does not exist at %s\n"
        "lib/B.java#L1-L2 @%s -> ok: lib/B.java#L1-L2 @%s\n" % (s1, s1, s1, s1))
    has("codebase/drift-all-batch-tally", got["drift"][3], "17 citations: ")
    o, rc, calls = counted("code", "verify", c1, "app/src/A.java", "L2-L3")
    eq("codebase/verify-one-batch", ["cat-file"], [x for x in calls if x in ("cat-file", "diff")])

    # Two roots (the `two` instance): a batch per clone, however a SHA is
    # written, and one rev-parse per distinct SHA to pick its clone.
    gh = c.cb / "ghclone"
    write(gh / "lib/only.txt", "o1\no2\n")
    git(gh, "add", "-A")
    git(gh, "commit", "-qm", "only in the second clone")
    only = rev(gh)

    def two(k):
        return page("wiki/two%d.md" % k, ["app/src/A.java#%s @%s" % (sp, s1) for sp in spans[:k]]
                    + ["lib/only.txt#L%d @%s" % (n, sha) for sha in (only[:12], only) for n in (1, 2)[:k]])

    o1, rc1, few_calls = counted("two", "verify-all", two(1), "--all")
    few_picks = picks()
    o2, rc2, many_calls = counted("two", "verify-all", two(2), "--all")
    many_picks = picks()
    chk("codebase/verify-all-two-clones", few_calls.count("cat-file") == 2 and many_calls.count("cat-file") == 2
        and sorted(few_calls) == sorted(many_calls) and (rc1, rc2) == (0, 0)
        and "lib/only.txt#L2 @%s -> ok: lib/only.txt#L2-L2 @%s\n" % (only, only[:12]) in o2
        and "6 citations: 6 ok\n" in o2, (few_calls, many_calls, o1, o2))
    counted("two", "verify-all", page("wiki/two0.md", ["app/src/A.java#%s @%s" % (sp, s1) for sp in spans]))
    eq("codebase/verify-all-rev-parse-per-sha", (3, 3, 1), (few_picks, many_picks, picks()))

    # wide: a range over 60 lines is noted; its kind stays ok.
    write(clone / "lib/long.txt", "".join("line %d\n" % n for n in range(1, 101)))
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "a long file")
    lg = rev(clone)[:12]
    o, rc = cbn("code", "verify", lg, "lib/long.txt", "L1-L61")
    eq("codebase/verify-wide", "ok: lib/long.txt#L1-L61 @%s (wide: 61 lines)\n|0" % lg, "%s|%d" % (o, rc))
    o, rc = cbn("code", "verify", lg, "lib/long.txt", "L41-L100")
    eq("codebase/verify-not-wide-at-60", "ok: lib/long.txt#L41-L100 @%s\n|0" % lg, "%s|%d" % (o, rc))
    wide = page("wiki/wide.md", ["lib/long.txt#L1-L100 @" + lg, "lib/long.txt#L2-L3 @" + lg,
                                 "lib/long.txt#L10-L70 @" + lg])
    o, rc = cbn("code", "verify-all", wide)
    eq("codebase/verify-all-wide-listed", ["lib/long.txt#L1-L100 @%s -> ok: lib/long.txt#L1-L100 @%s (wide: 100 lines)"
                                           % (lg, lg), "lib/long.txt#L10-L70 @%s -> ok: lib/long.txt#L10-L70 @%s "
                                           "(wide: 61 lines)" % (lg, lg)], o.split("\n")[:-2])
    eq("codebase/verify-all-wide-tally", "3 citations: 3 ok; 2 wide (over 60 lines)", o.split("\n")[-2])
    eq("codebase/verify-all-wide-exit-0", 0, rc)
    o, rc = cbn("code", "verify-all", page("wiki/wide2.md", ["lib/long.txt#L1-L100 @" + lg,
                                                             "lib/long.txt#L90-L101 @" + lg]))
    eq("codebase/verify-all-wide-with-broken", "2 citations: 1 broken, 1 ok; 1 wide (over 60 lines)\n|1",
       "%s|%d" % (o.split("\n", 2)[2], rc))
    chk("codebase/drift-all-no-wide", "wide" not in out("code", "drift-all", wide, "--all"))
    return c.st


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_codebase(name, story):
    story_assert(story, name)


@pytest.mark.checks("codebase/cite-every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == NAMES
