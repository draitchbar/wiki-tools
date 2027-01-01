"""codebase/git.py's citation checks (gitcite.py): verify-all and drift-all
over one `git cat-file --batch` per clone, their results against the
one-citation verify and drift, and verify's wide note, in-process
(`codebase_story`). The git processes a call starts are counted where every
one of them starts, at `subprocess.Popen`. The expected result lines are
written out here, not taken from another call of the same code.

The steps run in order on one repository and wiki (`codebase_story.Ctx`):
later steps depend on the history the earlier ones leave. Each check is its
own test, named by the literal first argument of has/chk/eq."""

import hashlib
import os
import subprocess
from unittest.mock import patch

import pytest
from wikiplugin.guard import contract

from codebase_story import CODEBASE, build, names, rev
from conftest import git, story_assert, write

import gitcite  # isort: skip  # codebase_story put its folder on sys.path

NAMES = names(__file__)
A, B = "a/x.java#L1-L2 @1a2b3c4d5e6f", "b/y.java#L3 @1a2b3c4d5e6f"


def _sub(argv):
    """The subcommand of a counted git call: the first word after git's own options."""
    rest = list(argv[1:])
    while rest and rest[0].startswith("-"):
        del rest[:2 if rest[0] in ("-C", "-c") else 1]
    return rest[0] if rest else ""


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
        real = subprocess.Popen

        def counting(argv, **kw):
            argvs.append(argv)
            return real(argv, **kw)

        with patch.object(subprocess, "Popen", counting):
            o, rc = cbn(*args)
        return o, rc, [_sub(a) for a in argvs]

    def picks():
        """The last counted call's rev-parse calls that look for a SHA in the first root (_clone)."""
        return sum(a[3:4] == ["--no-pager"] and a[6:9] == ["rev-parse", "--verify", "--quiet"] for a in argvs)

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
    r12 = rsha[:12]
    at = "(origin/main @%s)" % r12
    same = {1: "broken: app/src/Z.java does not exist at " + s1,
            2: "broken: app/src/A.java has 6 lines at %s, the citation ends at L9" % s1,
            3: "'deadbeefdead' is not a commit in this clone (fetch first?).",
            4: "'.' and '..' are not allowed in paths.",
            5: "'L3-L1': the range must start at 1 or later and not end before it starts.",
            6: "'L0': the range must start at 1 or later and not end before it starts.",
            7: "broken: lib does not exist at " + s1,
            12: "broken: lib/N.txt has 2 lines at %s, the citation ends at L3" % s4}
    lines = {"verify": {**same, 0: "ok: app/src/A.java#L2-L3 @" + s1, 8: "ok: lib/B.java#L1-L2 @" + s1,
                                     9: "ok: app/src/A.java#L1-L1 @" + s1, 10: "ok: app/src/A.java#L6-L6 @" + s1,
                                     11: "ok: lib/N.txt#L2-L2 @" + s4, 13: "ok: lib/C.java#L1-L1 @" + s4,
                                     14: "ok: lib/B.java#L2-L2 @" + s3, 15: "ok: app/src/A.java#L4-L5 @" + s1,
                                     16: "ok: app/src/A.java#L1-L2 @" + r12},
             "drift": {**same, 0: "changed-overlap " + at, 8: "renamed lib/B2.java " + at,
                                    9: "moved L2-L2 " + at, 10: "changed-overlap " + at, 11: "unchanged " + at,
                                    13: "deleted " + at, 14: "renamed lib/B2.java " + at, 15: "moved L5-L6 " + at,
                                    16: "unchanged " + at}}
    got, ones = {}, []
    for op in ("verify", "drift"):
        want = ["%s -> %s" % (x, lines[op][i]) for i, x in enumerate(cites)]
        # The one-citation op gives the same line (a refusal with the label):
        # ok (drift: changed), an unknown commit, a range the check refuses,
        # moved. Every citation's line is asserted by the -all forms below,
        # whose judge is the same.
        for i in (0, 3, 5, 9):
            x = cites[i]
            p, span, sha = x.split("#")[0], x.split("#")[1].split(" @")[0], x.split(" @")[1]
            ones.append((op, x, lines[op][i], out("code", op, sha, p, span).rstrip("\n").removeprefix("codebase: ")))
        o, rc = cbn("code", op + "-all", both, "--all")
        got[op] = want, o.split("\n")[:len(cites)], rc, o
    eq("codebase/cite-one-results-equal", [], [x for x in ones if x[2] != x[3]])
    eq("codebase/verify-all-batch-results-equal", got["verify"][0], got["verify"][1])
    eq("codebase/drift-all-batch-results-equal", got["drift"][0], got["drift"][1])
    eq("codebase/cite-all-batch-exit", (1, 1), (got["verify"][2], got["drift"][2]))
    has("codebase/verify-all-folder-then-good", got["verify"][3], "lib#L1 @%s -> broken: lib does not exist at %s\n"
        "lib/B.java#L1-L2 @%s -> ok: lib/B.java#L1-L2 @%s\n" % (s1, s1, s1, s1))
    has("codebase/drift-all-batch-tally", got["drift"][3], "17 citations: ")
    # A cited SHA that is a file's: the refusal only, nothing of git's own.
    blob = rev(clone, c1 + ":lib/B.java")[:12]
    o, rc = cbn("code", "verify", blob, "lib/B.java", "L1")
    eq("codebase/verify-blob-sha-quiet", "codebase: '%s' is not a commit in this clone (fetch first?).\n|1" % blob,
       "%s|%d" % (o, rc))
    o, rc = cbn("code", "drift-all", page("wiki/blob.md", ["lib/B.java#L1 @" + blob]))
    eq("codebase/drift-all-blob-sha-quiet", "lib/B.java#L1 @%s -> '%s' is not a commit in this clone (fetch first?)."
       % (blob, blob), o.split("\n")[0])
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

    # Another instance's citations are skipped and counted; one that also
    # stands there with this key, or whose key is no codebase instance, is
    # checked. A file where all are skipped is not verified (exit 1).
    a1, b1 = "app/src/A.java#L1 @" + s1, "lib/B.java#L1 @" + s1
    gone = "gone.txt#L1 @deadbeefdead"
    mixed = page("wiki/mixed.md", ["Codebase code: " + a1, "Codebase hub: " + a1, "Codebase hub: " + gone,
                                   "Codebase two: " + gone, "Codebase mail: " + b1])
    o, rc = cbn("code", "verify-all", mixed)
    eq("codebase/verify-all-other-instance-skipped", "2 citations: 2 ok; 3 skipped, not checked: 2 hub, 1 two "
       "(run verify-all with each of these keys)\n|0", "%s|%d" % (o, rc))
    o, rc = cbn("hub", "verify-all", mixed)
    chk("codebase/verify-all-own-key-still-fails", rc == 1 and o.startswith(gone + " -> 'deadbeefdead' is not a commit")
        and "3 citations: 1 'deadbeefdead', 2 ok; 2 skipped, not checked: 1 code, 1 two (" in o, o)
    theirs = page("wiki/theirs.md", ["Codebase hub: %s#L%d @%s" % ("lib/B.java", n, s1) for n in range(1, 302)])
    eq("codebase/all-skipped-is-no-success", ["0 citations checked; 301 skipped, not checked: 301 hub (run %s with each "
       "of these keys)\n|1" % op for op in ("verify-all", "drift-all")],
       ["%s|%d" % cbn("code", op, theirs) for op in ("verify-all", "drift-all")])
    o, rc = cbn("code", "verify-all", page("wiki/limit.md", ["Codebase hub: " + a1] + [
        "lib/B.java#L%d @%s" % (n, s1) for n in range(1, 302)]))
    eq("codebase/verify-all-limit-counts-checked", "codebase: 301 citations in wiki/limit.md; at most 300 per call.\n|1",
       "%s|%d" % (o, rc))
    eq("codebase/verify-all-pull-request-ignored", "no citations found in wiki/pr.md\n|0", "%s|%d" % cbn(
        "code", "verify-all", page("wiki/pr.md", ["Codebase code: PR #12 Fix it (merged 2026-10-01)"])))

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

    # a citation under a hidden top-level folder is found whole; `../x` is no
    # parent-folder citation (a match from `x#L1` on, as before).
    write(clone / ".github/ci.yml", "a\nb\nc\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "a hidden folder")
    hg = rev(clone)[:12]
    hid = ".github/ci.yml#L1-L2 @" + hg
    o, rc = cbn("code", "verify-all", page("wiki/hidden.md", [hid, "see ../lib/long.txt#L1 @" + lg]), "--all")
    eq("codebase/verify-all-hidden-folder", [hid + " -> ok: " + hid, "lib/long.txt#L1 @%s -> ok: lib/long.txt#L1-L1 @%s"
                                             % (lg, lg), "2 citations: 2 ok", "0"], o.split("\n")[:-1] + [str(rc)])

    # A second root whose default branch can't be told, holding a SHA the
    # first lacks: that citation's line says so, the others are checked.
    lone = c.cb / "lone"
    git(c.cb, "init", "-q", "lone")
    write(lone / "x.txt", "x1\n")
    git(lone, "add", "-A")
    git(lone, "commit", "-qm", "alone")
    ls = rev(lone)[:12]
    write(c.inst / "lone.md", "---\nkey: lone\ntype: codebase\nroots:\n  - %s\n  - %s/lone\n---\n" % (c.C, c.CB))
    o, rc = cbn("lone", "verify-all", page("wiki/lone.md", ["x.txt#L1 @" + ls, "app/src/A.java#L1 @" + s1]), "--all")
    chk("codebase/verify-all-clone-refusal-is-a-line", rc == 1
        and o.startswith("x.txt#L1 @%s -> can't tell the default branch; set 'ref' in " % ls)
        and "\napp/src/A.java#L1 @%s -> ok: app/src/A.java#L1-L1 @%s\n2 citations: " % (s1, s1) in o, o)

    # A short SHA that is one commit's and also a tree's is the commit: the
    # file is found, and git's "ambiguous" text is not shown.
    amb = c.cb / "amb"
    git(c.cb, "init", "-q", "amb")
    stream = "".join("commit refs/heads/main\ncommitter T <t@example.com> %d +0000\ndata 2\nc\n"
                     "M 100644 inline f.txt\ndata %d\n%s\n" % (1700000000 + i, len("v%d\n" % i), "v%d\n" % i)
                     for i in range(2500))
    subprocess.run(["git", "-C", str(amb), "fast-import", "--quiet"], input=stream.encode(), check=True)
    objs = subprocess.run(["git", "-C", str(amb), "cat-file", "--batch-all-objects", "--batch-check"],
                          stdout=subprocess.PIPE, check=True).stdout.decode().split("\n")[:-1]
    kinds = {}
    for ln in objs:
        kinds.setdefault(ln[:4], []).append(ln.split(" ")[1])
    pre = sorted(k for k, v in kinds.items() if v.count("commit") == 1 and "tree" in v)[0]
    full = next(ln.split(" ")[0] for ln in objs if ln.startswith(pre) and " commit " in ln)
    write(c.inst / "amb.md", "---\nkey: amb\ntype: codebase\nroots:\n  - %s/amb\nref: main\n---\n" % c.CB)
    o, rc = cbn("amb", "verify", pre, "f.txt", "L1")
    eq("codebase/verify-short-sha-also-a-tree", "ok: f.txt#L1-L1 @%s\n|0" % full[:12], "%s|%d" % (o, rc))
    o, rc = cbn("amb", "verify", pre, "nope.txt", "L1")
    eq("codebase/verify-short-sha-also-a-tree-missing", "broken: nope.txt does not exist at %s\n|1" % full[:12],
       "%s|%d" % (o, rc))

    # drift: a file that is a submodule entry at the ref (its commit is not
    # in the clone) is a changed file, not a deleted one.
    git(clone, "update-index", "--add", "--cacheinfo", "160000,%s,lib/N.txt" % ("1" * 40))
    git(clone, "commit", "-qm", "N.txt becomes a submodule entry")
    write(c.inst / "loc.md", "---\nkey: loc\ntype: codebase\nroots:\n  - %s\nref: local-work\n---\n" % c.C)
    o, rc = cbn("loc", "drift", s4, "lib/N.txt", "L1")
    eq("codebase/drift-submodule-entry", "changed-overlap (local-work @%s)\n|0" % rev(clone)[:12], "%s|%d" % (o, rc))

    # Last (it damages the clone): an object git can't read to its end. The
    # call is refused with git's own line; no citation is judged from half
    # an answer (the cut file ok, the ones after it broken).
    write(clone / "lib/cut.txt", "".join(hashlib.sha256(b"%d" % n).hexdigest() + "\n" for n in range(400)))
    git(clone, "add", "lib/cut.txt")
    git(clone, "commit", "-qm", "a file whose object is cut below")
    cs, oid = rev(clone)[:12], rev(clone, "HEAD:lib/cut.txt")
    obj = clone / ".git/objects" / oid[:2] / oid[2:]
    os.chmod(obj, 0o644)
    obj.write_bytes(obj.read_bytes()[:len(obj.read_bytes()) // 2])
    cut = page("wiki/cut.md", ["app/src/A.java#L1 @" + s1, "lib/cut.txt#L1 @" + cs, "lib/B.java#L1 @" + s1,
                               "app/src/A.java#L2 @" + s3])
    o, rc = cbn("code", "verify-all", cut, "--all")
    chk("codebase/verify-all-cut-object-refused", rc == 1 and o.startswith("codebase: git cat-file failed: ")
        and " -> " not in o and "citations:" not in o, o)
    o, rc = cbn("code", "drift-all", cut, "--all")
    chk("codebase/drift-all-cut-object-refused", rc == 1 and o.startswith("codebase: git cat-file failed: ")
        and " -> " not in o, o)
    o, rc = cbn("code", "verify", cs, "lib/cut.txt", "L1")
    chk("codebase/verify-cut-object-refused", rc == 1 and o.startswith("codebase: git cat-file failed: "), o)
    has("codebase/verify-after-cut-object", out("code", "verify", s1, "lib/B.java", "L1"), "ok: lib/B.java#L1-L1 @" + s1)
    return c.st


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_codebase(name, story):
    story_assert(story, name)


@pytest.mark.checks("codebase/cite-every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == NAMES


@pytest.mark.parametrize("body, checked, skipped", [
    pytest.param("(Codebase two: %s) and\n  - \"Codebase two: %s\"" % (A, B), [], {"two": 2}, id="codebase/split-other-key"),
    pytest.param("(Codebase one: %s; %s)" % (A, B), [A, B], {}, id="codebase/split-own-and-no-key"),
    # Only the citation right behind the key is that key's.
    pytest.param("(Codebase two: %s; %s)" % (A, B), [B], {"two": 1}, id="codebase/split-second-in-brackets"),
    pytest.param("Codebase two: %s. Codebase one: %s." % (A, A), [A], {"two": 1}, id="codebase/split-same-under-both"),
    pytest.param("Codebase two: %s, %s" % (A, A), [A], {"two": 1}, id="codebase/split-same-without-key"),
    pytest.param("Codebase two: %s, Codebase two: %s, %s %s" % (A, A, B, B), [B], {"two": 1}, id="codebase/split-distinct"),
    pytest.param("Codebase nosuch: " + A, [A], {}, id="codebase/split-unknown-key"),
    pytest.param("Codebase two: .github/ci.yml#L1 @1a2b3c4", [], {"two": 1}, id="codebase/split-hidden-folder"),
    # Not as Cite writes it: checked.
    *(pytest.param(front + A, [A], {}, id="codebase/split-near-miss-%d" % i) for i, front in enumerate(
        ("two: ", "Codebase two ", "Codebase two:", "Codebase: ", "codebase two: ", "MyCodebase two: ", "Codebase Two: ",
         "Codebase -two: ", "Codebase two: see "))),
    pytest.param("Codebase two: PR #12 Fix a#L1 (merged 2026-10-01)", [], {}, id="codebase/split-pull-request"),
])
def test_split(body, checked, skipped):
    assert gitcite.split(gitcite.cited(body), {"two"}) == (checked, skipped)


@pytest.mark.checks("codebase/key-in-front-is-cites")
def test_key_in_front_is_cites():
    """The prefix gitcite looks for is the contract's cite_prefix, in Cite's form."""
    prefix = contract.field(str(CODEBASE / "SOURCE.md"), "cite_prefix")
    assert gitcite.cited("%s some-key2: %s" % (prefix, A)) == [("some-key2", A)]
