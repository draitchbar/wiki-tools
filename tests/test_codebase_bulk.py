"""codebase/git.py's bulk list (gitgrep.py): the pairs of a folder and an
extension a grep leaves out, the cap, the header, --bulk, a call's own
pathspec inside a bulk folder, and the cache file, in-process
(`codebase_story`).

One commit on the story's clone holds the files. "Large" is over BULK_MIN,
set to 1000 bytes here so the files stay small (bulk-real-threshold runs
at the real 1 MiB). Every large or small file has `needle` on its first
line, so a grep for it shows what was searched. git's own command lines
are recorded at gitrepo's subprocess.Popen (git runs as a process; nothing
else does)."""

import hashlib  # noqa: I001  # gitgrep needs codebase_story's sys.path

import pytest

from codebase_story import build, gitrepo, rev
from conftest import IS_WIN, git, write
from test_codebase import repo
import gitgrep  # git.py put its folder on sys.path (codebase_story loads it)

MIB = 1 << 20
BIG = "needle\n" + "pad pad pad\n" * 300  # 3607 bytes


def big(n):
    """A large file of its own size: the pairs' order is by large bytes."""
    return BIG + "pad\n" * n


# path: text. Large files by size, each pair another one.
FILES = {
    "data/a/b/c/d/e/f/big.json": big(90), "data/a/b/c/d/e/small.json": "needle\n", "data/a/b/c/d/keep.txt": "needle\n",
    "data/a/small2.json": "needle\n",
    "gen/big.min.js": big(80), "gen/deep/big2.js": big(80), "gen/x/small.js": "needle\n",
    "dump.sql": big(70), "top.sql": "needle\n", "other/other.sql": "needle\n",
    "noext/BIGFILE": big(60), "noext/other": "needle\n",
    "od[d]/big.dat": big(50), "od[d]/s.dat": "needle\n", "odd/s.dat": "needle\n",
    "gen2/big.a[b": big(40), "gen2/s.ab": "needle\n",
    "app/l1/l2/l3/l4/l5/l6/big.csv": big(30), "app/l1/s.csv": "needle\n",
    "app/rootbig.xml": big(20), "app/src/s.xml": "needle\n",
    "real/exact.e1": "needle\n" + "p" * (MIB - 7), "real/over.e2": "needle\n" + "p" * (MIB - 6),
}
# Names Windows can't hold.
LINUX = {"a*b/big.bin": big(10), "a*b/s.bin": "needle\n", "axb/s.bin": "needle\n",
         "back\\slash/big.json": big(5), "back\\slash/s.json": "needle\n",
         "ta\tb/big.json": big(1), "-dash/big.json": big(2)}
# (large files, small files, kind, folder, extension or path), the largest
# bytes first, for the instance `code` (its root is the repository).
PAIRS = [(1, 0, "glob", "real", "e2"), (1, 0, "glob", "real", "e1"), (2, 1, "glob", "gen", "js"),
         (1, 1, "glob", "data/a/b/c/d", "json"), (1, 1, "glob", ".", "sql"), (1, 0, "literal", "noext", "noext/BIGFILE"),
         (1, 1, "glob", "od[d]", "dat"), (1, 0, "literal", "gen2", "gen2/big.a[b"),
         (1, 0, "glob", "app/l1/l2/l3/l4", "csv"), (1, 1, "glob", "app", "xml")]
PAIRS_LINUX = [(1, 1, "glob", "a*b", "bin"), (1, 0, "literal", "back\\slash", "back\\slash/big.json")]
EXCLUSIONS = [":(exclude,glob)real/**/*.e2", ":(exclude,glob)real/**/*.e1", ":(exclude,glob)gen/**/*.js",
              ":(exclude,glob)data/a/b/c/d/**/*.json", ":(exclude,glob)*.sql", ":(exclude,literal)noext/BIGFILE",
              ":(exclude,glob)od[[]d]/**/*.dat", ":(exclude,literal)gen2/big.a[b",
              ":(exclude,glob)app/l1/l2/l3/l4/**/*.csv", ":(exclude,glob)app/**/*.xml"]
EXCLUSIONS_LINUX = [":(exclude,glob)a[*]b/**/*.bin", ":(exclude,literal)back\\slash/big.json"]
# What a grep for `needle` finds with the bulk left out, and what only --bulk finds.
SEARCHED = ["data/a/b/c/d/keep.txt", "data/a/small2.json", "other/other.sql", "noext/other", "odd/s.dat", "gen2/s.ab",
            "app/l1/s.csv"]
HIDDEN = ["data/a/b/c/d/e/f/big.json", "data/a/b/c/d/e/small.json", "gen/big.min.js", "gen/deep/big2.js",
          "gen/x/small.js", "dump.sql", "top.sql", "noext/BIGFILE", "od[d]/big.dat", "od[d]/s.dat", "gen2/big.a[b",
          "app/l1/l2/l3/l4/l5/l6/big.csv", "app/rootbig.xml", "app/src/s.xml", "real/exact.e1", "real/over.e2"]
if not IS_WIN:
    PAIRS, EXCLUSIONS = PAIRS + PAIRS_LINUX, EXCLUSIONS + EXCLUSIONS_LINUX
    SEARCHED += ["axb/s.bin", "back\\slash/s.json", "ta\tb/big.json", "-dash/big.json"]
    HIDDEN += ["a*b/big.bin", "a*b/s.bin", "back\\slash/big.json"]
HEADER = "(bulk not searched: %d large and %d small files in %d folders; --bulk searches them)\n" % (
    sum(p[0] for p in PAIRS), sum(p[1] for p in PAIRS), len({p[3] for p in PAIRS}))


@pytest.fixture(scope="module")
def c(tmp_path_factory, run):
    c = build(tmp_path_factory, run, "cbb")
    for path, text in dict(FILES, **({} if IS_WIN else LINUX)).items():
        write(c.clone / path, text)
    git(c.clone, "add", "-A")
    git(c.clone, "commit", "-qm", "bulk")
    c.sha = rev(c.clone)
    return c


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(gitgrep, "BULK_MIN", 1000)


class Calls:
    """git.py calls on the bulk commit, with git's command lines recorded."""

    def __init__(self, c, monkeypatch, key="code"):
        self.c, self.key, self.argvs, self.repo = c, key, [], None
        real = gitrepo.subprocess.Popen
        monkeypatch.setattr(gitrepo.subprocess, "Popen", lambda argv, **kw: (self.argvs.append(list(argv)),
                                                                              real(argv, **kw))[1])
        self.file = c.cbhome / (".cache/wiki-sources/cbw/%s/bulk-%s.txt" % (key, c.sha[:12]))

    def git(self, *args, sha=None):
        """One git.py call: (its output, git's command lines by subcommand)."""
        del self.argvs[:]
        o, rc = self.c.cbn(self.key, args[0], sha or self.c.sha, *args[1:])
        assert rc == 0, o
        return o, {sub: [a for a in self.argvs if a[6:7] == [sub]] for sub in ("grep", "ls-tree")}

    def grep(self, *args, sha=None):
        """A grep for needle: (output, the paths found, the exclusions git got, how many ls-tree ran)."""
        o, ran = self.git("grep", "needle", *args, sha=sha)
        (argv,) = ran["grep"]
        return (o, [unq(ln.split("#L")[0]) for ln in o.split("\n")[1:] if "#L" in ln],
                [a for a in argv if a.startswith(":(exclude")], len(ran["ls-tree"]))

    def bulk(self, specs=(), pats=("needle",), argv=None):
        """The exclusions gitgrep._bulk gives a grep for pats with these
        pathspecs, without the grep (argv: git's arguments, as op_grep
        gives them; only their length counts)."""
        r = self.repo = self.repo or repo(self.c, self.key)
        got = []
        argv = [*(argv or []), *[w for p in pats for w in ("-e", p)]]
        self.c.call(lambda _: got.extend(gitgrep._bulk(r, self.c.sha, gitgrep._specs(r, list(specs)), argv)[0]) or 0, [])
        return got

    def fresh(self):
        if self.file.exists():
            self.file.unlink()
        return self


def unq(p):
    """A path, also when git C-quoted it (a tab or a backslash in it)."""
    return p[1:-1].replace("\\t", "\t").replace("\\\\", "\\") if p.startswith('"') else p


@pytest.fixture
def calls(c, monkeypatch):
    return Calls(c, monkeypatch).fresh()


def stored(f):
    """The cache file: (first line, [(large files, small files, kind, folder, name)], the large bytes in order)."""
    first, _, rest = f.read_bytes().partition(b"\n")
    rows = [ln.split("\t") for ln in rest.decode("utf-8").split("\n")[:-1]]
    return first.decode(), [(int(r[1]), int(r[2]), r[3], r[4], r[5]) for r in rows], [int(r[0]) for r in rows]


@pytest.mark.checks("codebase/bulk-globs", "codebase/bulk-cache-written", "codebase/bulk-cache-write-atomic")
def test_pairs_and_cache_file(calls):
    """A pair per folder (cut to five levels below the root) and extension
    of a large file, the same extension further down merged into it, the
    root's own glob for the root's files; stored as data, largest first,
    under a first line of the SHA and the hash of the rest."""
    calls.grep()
    first, rows, sizes = stored(calls.file)
    assert rows == PAIRS
    assert sizes == sorted(sizes, reverse=True)
    rest = calls.file.read_bytes().partition(b"\n")[2]
    assert first == "%s %s ." % (calls.c.sha, hashlib.sha256(rest).hexdigest())
    assert not [f.name for f in calls.file.parent.iterdir() if f.name.endswith(".tmp")]


@pytest.mark.checks("codebase/bulk-excluded-from-grep", "codebase/bulk-header", "codebase/bulk-odd-folder-escaped",
                    "codebase/bulk-no-extension-literal")
def test_grep_leaves_bulk_out(calls):
    """The exclusions git gets, and what is then found: `od[d]`'s glob
    doesn't hide `odd/`, a file without an extension (or with a glob
    character in it) is named itself."""
    o, found, excl, _ = calls.grep()
    assert excl == EXCLUSIONS
    assert o.split("\n")[1] + "\n" == HEADER and o.startswith("@%s grep needle in .\n(bulk " % calls.c.sha[:12])
    assert sorted(found) == sorted(SEARCHED)
    # igrep and a pattern file's grep too.
    write(calls.c.cache / "n.txt", "needle\n")
    assert calls.git("igrep", "NEEDLE")[0].split("\n")[1] + "\n" == HEADER
    assert calls.git("grep", "@n.txt", "-l")[0].split("\n")[1] + "\n" == HEADER


@pytest.mark.checks("codebase/bulk-flag-searches-all")
def test_bulk_flag(calls):
    o, found, excl, ls = calls.grep("--bulk")
    assert (excl, ls, "bulk not searched" in o) == ([], 0, False)
    assert sorted(found) == sorted(SEARCHED + HIDDEN)


@pytest.mark.checks("codebase/bulk-unstorable-left-searched")
@pytest.mark.skipif(IS_WIN, reason="a tab in a folder name is not a Windows name")
def test_unstorable_left_searched(calls):
    """A large file in a folder with a tab in its name, or one path_ok
    refuses (a leading -), is in no pair: it stays searched."""
    _, found, excl, _ = calls.grep()
    assert "ta\tb/big.json" in found and "-dash/big.json" in found
    assert not [x for x in excl + [r[3] for r in stored(calls.file)[1]] if "\t" in x or "-dash" in x]


@pytest.mark.checks("codebase/bulk-own-pathspec-inside")
def test_own_pathspec_inside(calls):
    """A pathspec inside a pair's folder (its part before the first glob
    character equals the folder or lies below it) keeps that pair searched;
    one that only reaches into it doesn't. Two greps; the other pathspecs
    are asked of _bulk."""
    json, xml = ":(exclude,glob)data/a/b/c/d/**/*.json", ":(exclude,glob)app/**/*.xml"
    o, found, excl, _ = calls.grep("data/a/b/c/d/e/*", "app/*")
    assert excl == [x for x in EXCLUSIONS if x not in (json, xml)]
    assert sorted(found) == ["app/l1/s.csv", "app/rootbig.xml", "app/src/s.xml", "data/a/b/c/d/e/f/big.json",
                             "data/a/b/c/d/e/small.json"]  # big.csv: app/* is not inside app/l1/l2/l3/l4
    assert "large and" in o
    # Something in the root itself, by name: the root's own glob is dropped, nothing else.
    no_sql = [x for x in EXCLUSIONS if x != ":(exclude,glob)*.sql"]
    _, found, excl, _ = calls.grep("dump.sql")
    assert (excl, found) == (no_sql, ["dump.sql"])
    assert calls.bulk(["du*"]) == no_sql
    # The folder itself, without a glob.
    assert calls.bulk(["data/a/b/c/d"]) == [x for x in EXCLUSIONS if x != json]
    # data/* reaches into data/a/b/c/d from above: the pair stays out.
    assert calls.bulk(["data/*"]) == EXCLUSIONS
    # *.sql names nothing in the root, nor does app/*: the root's own glob stays, the bulk SQL out.
    assert calls.bulk(["*.sql"]) == EXCLUSIONS
    assert calls.bulk(["app/*", "*.sql"]) == [x for x in EXCLUSIONS if x != xml]
    # `.` is the whole root: nothing is asked for by name.
    assert calls.bulk(["."]) == EXCLUSIONS


def _line(argv):
    """The command line's length as gitgrep counts it."""
    return sum(gitgrep._sent(a) for a in argv)


@pytest.mark.checks("codebase/bulk-cap-smallest-left-searched")
def test_cap_leaves_the_smallest_searched(calls, monkeypatch):
    """Past the cap, the pairs with the fewest large bytes stay searched;
    none is widened to a whole folder."""
    monkeypatch.setattr(gitgrep, "EXCL_MAX", _line(EXCLUSIONS[:3]) + 1)
    o, found, excl, _ = calls.grep()
    assert excl == EXCLUSIONS[:3]
    assert o.split("\n")[1] == "(bulk not searched: 4 large and 1 small files in 2 folders; --bulk searches them)"
    assert "dump.sql" in found and "data/a/b/c/d/e/f/big.json" in found and "gen/x/small.js" not in found


@pytest.mark.checks("codebase/bulk-command-line-budget")
def test_command_line_budget(calls, monkeypatch):
    """The cap is on git's whole command line: long patterns leave fewer
    characters for the exclusions."""
    (argv,) = calls.git("grep", "needle")[1]["grep"]
    whole = _line(argv)
    monkeypatch.setattr(gitgrep, "CMD_MAX", whole + 1)
    given = [a for a in argv[6:] if not a.startswith(":(exclude")]
    assert calls.bulk(pats=(), argv=given) == EXCLUSIONS
    _, ran = calls.git("grep", "-e", "needle", "-e", "x" * 60)
    (argv,) = ran["grep"]
    excl = [a for a in argv if a.startswith(":(exclude")]
    assert 0 < len(excl) < len(EXCLUSIONS) and excl == EXCLUSIONS[:len(excl)] and _line(argv) < whole + 1


@pytest.mark.checks("codebase/bulk-cache-reused")
def test_cache_reused(calls):
    """The list is made once per SHA: one ls-tree, then none."""
    first, again = calls.grep(), calls.grep("-i")
    assert (first[3], again[3]) == (1, 0) and again[2] == EXCLUSIONS


@pytest.mark.checks("codebase/bulk-cache-tampered-rebuilt")
def test_cache_tampered_rebuilt(calls):
    """A cache file that doesn't check is rebuilt and rewritten: an edited
    line, another SHA, and, under a right hash, a line that is no pair of
    this root (agents can write the cache)."""
    calls.grep()
    good = calls.file.read_bytes()
    first, _, rest = good.partition(b"\n")

    def signed(body, sha=calls.c.sha):
        return ("%s %s %s\n" % (sha, hashlib.sha256(body).hexdigest(), root)).encode() + body

    root = "."
    assert signed(rest) == good
    forged = [b"9\t1\t0\tglob\t../x\tjson\n", b"9\t1\t0\tglob\t/etc\tjson\n", b"9\t1\t0\tglob\tgen\tjs/../../x\n",
              b"9\t1\t0\tglob\tgen\t*\n", b"9\t1\t0\texclude\tgen\tjs\n", b"9\t1\t0\texclude\tgen\tgen/x.js\n",
              b"9\t1\t0\tliteral\tgen\t../x\n",
              b"9\t1\t0\tliteral\tapp\tgen/x.js\n", b":(exclude)app\n", b"9\t1\t0\tglob\tgen\n",
              b"x\t1\t0\tglob\tgen\tjs\n", b"9\t1\t0\tglob\tgen\tjs"]
    bad = [first + b"\n" + rest.replace(b"\tgen\t", b"\tapp\t"), first[:-1] + (b"1" if first.endswith(b"0") else b"0") + b"\n" + rest, signed(rest, "0" * 40),
           b"", first, good.replace(b" .\n", b"\n", 1), good.replace(b" .\n", b" app\n", 1)]
    bad += [signed(rest + ln) for ln in forged]
    r = repo(calls.c)
    for data in bad:
        calls.file.write_bytes(data)
        assert gitgrep._read(r, calls.c.sha, str(calls.file)) is None, data
    calls.file.write_bytes(good)
    assert [tuple(p)[1:] for p in gitgrep._read(r, calls.c.sha, str(calls.file)) or []] == PAIRS
    # A list that doesn't check is made again and saved: an edited one, and a forged line under a right hash.
    for data in (bad[0], bad[-1]):
        calls.file.write_bytes(data)
        _, _, excl, ls = calls.grep()
        assert (excl, ls, calls.file.read_bytes() == good) == (EXCLUSIONS, 1, True), data
    # A file that checks is used as it is (the hash guards against stale and
    # half-written files, not a deliberate edit): at most it hides files.
    calls.file.write_bytes(signed(b"9\t1\t0\tglob\tgen\tjs\n"))
    assert calls.grep()[2:] == ([":(exclude,glob)gen/**/*.js"], 0)


@pytest.mark.checks("codebase/bulk-cache-write-fails-ignored")
def test_cache_write_fails(calls, monkeypatch):
    """A list that can't be saved is used unsaved; no temporary file stays."""
    def no(*a):
        raise OSError("no")
    monkeypatch.setattr(gitgrep.os, "replace", no)
    assert calls.grep()[2] == EXCLUSIONS
    assert [f.name for f in calls.file.parent.iterdir() if f.name.startswith(calls.file.name)] == []


@pytest.mark.checks("codebase/bulk-none")
def test_no_bulk(calls):
    """A commit without a large file: no header, no exclusion; the empty list is cached too."""
    c1 = calls.c.c1
    f = calls.file.with_name("bulk-%s.txt" % c1[:12])
    if f.exists():
        f.unlink()
    o, ran = calls.git("grep", "foo", sha=c1)
    assert o == "@%s grep foo in .\napp/src/A.java#L2: foo\n" % c1[:12]
    assert [a for a in ran["grep"][0] if a.startswith(":(")] == [] and len(ran["ls-tree"]) == 1
    assert f.read_bytes() == ("%s %s .\n" % (c1, hashlib.sha256(b"").hexdigest())).encode()
    assert calls.git("grep", "foo", sha=c1)[1]["ls-tree"] == []


@pytest.mark.checks("codebase/bulk-sub-root")
def test_sub_root(c, monkeypatch):
    """An instance whose root is a sub-folder: only the pairs inside it,
    the five levels counted from the root, the root's own glob for its
    own files only."""
    calls = Calls(c, monkeypatch, "sub").fresh()
    _, found, excl, _ = calls.grep()
    assert excl == [":(exclude,glob)app/l1/l2/l3/l4/l5/**/*.csv", ":(exclude,glob)app/*.xml"]
    assert stored(calls.file)[1] == [(1, 0, "glob", "app/l1/l2/l3/l4/l5", "csv"), (1, 0, "glob", "app", "xml")]
    assert found == ["app/l1/s.csv", "app/src/s.xml"]


@pytest.mark.checks("codebase/bulk-cache-other-root-rebuilt")
def test_cache_of_another_root(c, monkeypatch):
    """The first line names the root the list was made for: the list of
    the sub-folder instance, every pair of which checks in the whole
    repository too, is rebuilt there."""
    sub = Calls(c, monkeypatch, "sub").fresh()
    sub.grep()
    code = Calls(c, monkeypatch).fresh()
    assert sub.file.read_bytes().partition(b"\n")[0].endswith(b" app")
    write(code.file, sub.file.read_bytes())
    assert code.grep()[2:] == (EXCLUSIONS, 1)


@pytest.mark.checks("codebase/bulk-command-line-quotes")
def test_command_line_counts_quotes(calls, monkeypatch):
    """A `"` in a pattern (from a pattern file) is sent as two characters on Windows: counted so."""
    (argv,) = calls.git("grep", "needle")[1]["grep"]
    monkeypatch.setattr(gitgrep, "CMD_MAX", _line(argv) + 200)
    given = [a for a in argv[6:] if not a.startswith(":(exclude")]
    n = [len(calls.bulk(pats=(ch * 150,), argv=given)) for ch in ("x", '"', "\\")]
    assert n[0] == len(EXCLUSIONS) and 0 < n[1] < n[0] and n[2] == n[1]


@pytest.mark.checks("codebase/bulk-backslash-folder-literal-not-windows")
def test_backslash_folder(monkeypatch):
    """A folder with a backslash: its large files are named one by one
    where git takes the backslash as a character, and stay searched (and
    uncounted) on Windows, where git reads it as a separator."""
    import types

    def refuse(p, glob=False):
        raise gitgrep.Refused("no backslashes")
    r = types.SimpleNamespace(here=".", path_ok=refuse)
    assert gitgrep._BACKSLASH == (not IS_WIN)
    monkeypatch.setattr(gitgrep, "_BACKSLASH", True)
    assert gitgrep._literal_ok(r, "back\\slash") and not gitgrep._literal_ok(r, "-dash")
    monkeypatch.setattr(gitgrep, "_BACKSLASH", False)
    assert not gitgrep._literal_ok(r, "back\\slash")


@pytest.mark.checks("codebase/bulk-real-threshold")
def test_real_threshold(calls, monkeypatch):
    """At the real size: a file over 1 MiB is bulk, one of exactly 1 MiB is not."""
    monkeypatch.undo()
    assert gitgrep.BULK_MIN == MIB
    calls = Calls(calls.c, monkeypatch).fresh()
    o, found, excl, _ = calls.grep()
    assert excl == [":(exclude,glob)real/**/*.e2"] and "real/exact.e1" in found
    assert o.split("\n")[1] == "(bulk not searched: 1 large and 0 small files in 1 folders; --bulk searches them)"
    calls.fresh()
