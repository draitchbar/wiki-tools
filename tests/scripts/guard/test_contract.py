"""contract.py: the frontmatter readers, the lookups and the path helpers.

contract.py began as the Python side of the bash source library's
functions (speed plan, step 2b), checked against the bash ones
("contract-parity") until that library went in step K. What the bash readers printed for the edge
cases is kept in fixtures/contract/ (frontmatter.out: has-fm and the
values of every key, and of one absent key, per edge file; paths.out:
expand, is_abs and has_dots per path), recorded from the bash library
before it went; contract.py must still print the same. (Formerly the
contract-parity section of run-tests.sh.)"""

import os
import re
import sys

import pytest
from wikiplugin.guard import contract
from wikiplugin.sources import sources

from conftest import PLUGIN, PLUGIN_BASH, TESTS, call_main, copytree, git, posix, write

FIXTURES = TESTS / "fixtures" / "contract"

EDGE = {
    "no-close.md": b"---\ntype: x\n  - y\n",
    "empty.md": b"",
    "bom.md": b"\xef\xbb\xbf---\ntype: x\n---\n",
    "spaces.md": (b"--- \t\ntitle:   padded value \t \nkey:value\ntab:\tx\nempty:\nlist:\n  - a\n\t- tabbed\n"
                  b"  -nospace\n  - \n    - nested\n  -  trailing  \n- notindented\nFoo:\n  - upper\n"
                  b"foo bar: not a key\n  - under-foo\nother: x\n  - after-scalar\n"
                  # Items holding `word: value` (state, parameters): items, not keys.
                  b"state:\n  - last_checked: 2026-01-02\n  - cursor: tok\n"
                  b"parameters:\n  - shelf (required): shelf name\n----\n---\nbody: ignored\n"),
    "bare-cr.md": b"---\ntitle: a\rb\nlist:\n  - c\r\r\n---\n",
    "non-utf8.md": b"---\ntitle: caf\xe9\nlist:\n  - \xff\xfe\n  - ok\n---\n",
    "dup-keys.md": b"---\ntitle: first\ntitle: second\nlist:\n  - a\nlist:\n  - b\n---\n",
    "no-final-newline.md": b"---\ntitle: x\n---",
    "open-no-newline.md": b"---\ntitle: y",
    "no-fence.md": b"title: no fence\n---\n",
}
EDGE["crlf.md"] = EDGE["spaces.md"].replace(b"\n", b"\r\n")


def _keys(path):
    """The keys of path's frontmatter, in the order they first appear, as
    the bash side found them (a line starting `<A-Za-z_>:`)."""
    keys = []
    for ln in contract.fm(path):
        m = re.match(r"([A-Za-z_]+):", ln)
        if m and m.group(1) not in keys:
            keys.append(m.group(1))
    return keys + ["nosuch_key"]


def _python_side(path):
    keys = _keys(path)
    lines = [" ".join(keys), "has_fm %d" % (0 if contract.has_fm(path) else 1)]
    for k in keys:
        lines.append("-- " + k)
        lines.extend(contract.values(path, k))
    return b"".join(s.encode("utf-8", errors="surrogateescape") + b"\n" for s in lines)


def _recorded(name):
    """{case: its block} from fixtures/contract/<name>, "== <case>" headed."""
    data = (FIXTURES / name).read_bytes()
    out = {}
    for chunk in data.split(b"== ")[1:]:
        case, _, block = chunk.partition(b"\n")
        out[case.decode("utf-8", "surrogateescape")] = block
    return out


@pytest.mark.parametrize("name", [pytest.param(n, id="contract-py/frontmatter-" + n) for n in sorted(EDGE)])
def test_frontmatter(name, tmp_path):
    """has_fm and values for every key of an edge file: as the bash library's
    src_has_fm and src_values printed them."""
    f = posix(write(tmp_path / name, EDGE[name]))
    contract._cache.clear()
    assert _python_side(f) == _recorded("frontmatter.out")[name]


@pytest.mark.checks("contract-py/frontmatter-every-case")
def test_frontmatter_every_case():
    assert sorted(_recorded("frontmatter.out")) == sorted(EDGE)


# Lookups: contract.py only since the bash src_contract and
# src_instances went; expectations as bash had them.
@pytest.fixture
def lsw(tmp_path):
    ls = copytree(TESTS / "sources" / "lib-source", tmp_path / "ls")
    inst = ls / "wiki/.claude/sources/instances"
    write(inst / "crlf.md", (inst / "good.md").read_bytes().replace(b"\n", b"\r\n")
          .replace(b"key: good", b"key: crlf"))
    return posix(ls / "wiki"), posix(ls / "plugin")


def _contract(w, t, plugin):
    try:
        return contract.contract(w, t, plugin), 0
    except contract.ContractError as e:
        return str(e), 1


@pytest.mark.checks("contract-py/contract-std", "contract-py/contract-local", "contract-py/contract-unknown",
                    "contract-py/contract-badname", "contract-py/contract-empty", "contract-py/contract-shadow")
def test_contract_lookup(lsw, tmp_path):
    w, plug = lsw
    assert _contract(w, "std", plug) == (plug + "/sources/std/SOURCE.md", 0)
    assert _contract(w, "loc", plug) == (w + "/.claude/sources/types/loc/SOURCE.md", 0)
    assert _contract(w, "nosuch", plug) == (
        "unknown source type 'nosuch' (looked in %s/sources/nosuch/SOURCE.md and "
        "%s/.claude/sources/types/nosuch/SOURCE.md)" % (plug, w), 1)
    assert _contract(w, "../std", plug) == ("invalid source type name '../std'", 1)
    assert _contract(w, "", plug) == ("invalid source type name ''", 1)
    write(w + "/.claude/sources/types/std/SOURCE.md", (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_bytes())
    msg, rc = _contract(w, "std", plug)
    assert rc == 1 and msg.startswith("local type 'std' (%s/.claude/sources/types/std/SOURCE.md) shadows" % w)
    assert msg.endswith("Otherwise rename the local type")


@pytest.mark.checks("contract-py/instances", "contract-py/instances-none")
def test_instances(lsw):
    w, _ = lsw
    d = w + "/.claude/sources/instances"
    os.mkdir(d + "/dir.md")
    for n in (".hidden.md", "Upper.md", "notes.txt"):
        write(d + "/" + n, "")
    assert contract.instances(w) == ["Upper", "bad-root", "crlf", "good", "loc1", "missing-param",
                                     "unknown-type", "uses-broken", "wrong-key"]
    assert contract.instances(w + "/nosuch") == []


PATHS = ["~/two/", "~\\two", "C:\\Users\\x\\", "//a//b//", "/", "rel/x/", "~", "~/", "a/./b", "/a/../b",
         "/a/.b/c", "c:/x", "C:x", "..", ".", "", "x/.."]


def _py_path(op, p):
    def fn():
        if op == "expand":
            sys.stdout.buffer.write(contract.expand(p).encode())
            return 0
        return 0 if getattr(contract, op)(p) else 1
    r = call_main(fn, None, env={"HOME": "/home/u"})
    return r.out.decode() + " rc=%d" % r.rc


@pytest.mark.parametrize("op,p", [pytest.param(op, p, id="contract-py/%s-%d" % (op, i + 1))
                                  for i, p in enumerate(PATHS) for op in ("expand", "is_abs", "has_dots")])
def test_path_helpers(op, p):
    """As the bash library's src_expand, src_is_abs and src_has_dots printed."""
    want = _recorded("paths.out")[p].decode().split("\n")
    assert "%s: %s" % (op, _py_path(op, p)) in want


@pytest.mark.checks("contract-py/paths-every-case")
def test_paths_every_case():
    assert sorted(_recorded("paths.out")) == sorted(PATHS)


@pytest.mark.parametrize("env,want", [
    pytest.param({"HOME": "C:\\h", "USERPROFILE": "C:\\p"}, "C:/h/a", id="contract-py/home-prefers-HOME"),
    pytest.param({"HOME": None, "USERPROFILE": "C:\\p"}, "C:/p/a", id="contract-py/home-falls-back-to-USERPROFILE"),
])
def test_home(env, want):
    r = call_main(lambda: __import__("sys").stdout.write(contract.expand("~/a")) and 0, None, env=env)
    assert r.out.decode() == want


@pytest.mark.checks("contract-py/field-default", "contract-py/cli-field")
def test_field(tmp_path):
    """field(): the value, "" for an empty one, `default` for an absent key;
    the CLI prints a present value, even an empty one, and nothing for an
    absent key."""
    f = posix(write(tmp_path / "f.md", "---\ntitle: x\nempty:\n---\n"))
    assert [contract.field(f, k) for k in ("title", "empty", "absent")] == ["x", "", ""]
    assert contract.field(f, "absent", "dflt") == "dflt"
    assert contract.field(f, "empty", "dflt") == ""
    for k, want in (("title", b"x\n"), ("empty", b"\n"), ("absent", b"")):
        r = call_main(contract._cli, ["field", f, k])
        assert (r.rc, r.out) == (0, want)
    assert call_main(contract._cli, ["field", f, "Bad"]).rc == 1


# sections (sources contract --section, issue #228).
SECTIONED = ("---\ntype: x\n## in the frontmatter\n---  \n# Title\n\nintro\n```\n## X\n```\n## A\na1\n### sub\n"
             "~~~\n## Y\n~~~\n## B  \nb1\n##   \n## A\na2\n")


@pytest.mark.parametrize("crlf", [pytest.param(False, id="contract-py/sections"),
                                  pytest.param(True, id="contract-py/sections-crlf")])
def test_sections(tmp_path, crlf):
    """top is the frontmatter (its end as has_fm and fm find it, a closing
    fence with trailing spaces too; a `## ` line in it is no section) and
    the body up to the first `## ` heading outside fenced code (``` or
    ~~~); `#` and `###` headings, and a `## ` with no name, stay in their
    part; trailing whitespace leaves a name; a name may head two parts;
    the parts rebuild the file."""
    text = SECTIONED.replace("\n", "\r\n") if crlf else SECTIONED
    f = posix(write(tmp_path / "SOURCE.md", text.encode()))
    contract._cache.clear()
    got = contract.sections(f)
    assert got == [
        ("top", ["---", "type: x", "## in the frontmatter", "---  ", "# Title", "", "intro", "```", "## X", "```"]),
        ("A", ["## A", "a1", "### sub", "~~~", "## Y", "~~~"]),
        ("B", ["## B  ", "b1", "##   "]),
        ("A", ["## A", "a2"]),
    ]
    assert "\n".join(ln for _, part in got for ln in part) + "\n" == SECTIONED
    assert contract.section_names(f) == ["top", "A", "B"]


@pytest.mark.checks("contract-py/sections-no-frontmatter")
def test_sections_no_frontmatter(tmp_path):
    f = posix(write(tmp_path / "SOURCE.md", "# T\n## A\nx\n"))
    contract._cache.clear()
    assert contract.sections(f) == [("top", ["# T"]), ("A", ["## A", "x"])]
    f = posix(write(tmp_path / "bare.md", "## A\n"))
    assert contract.sections(f) == [("top", []), ("A", ["## A"])]


# The standard sections, named here only (the core knows none): the reads
# the skills prescribe each stay under READ_MAX bytes on every standard
# contract, so none spills to a file (issue #165).
STANDARD = {"Bind", "Check", "List new", "Fetch", "Mark ingested", "Cite", "Resolve citation", "Caveats", "Research",
            "Data model"}
READ_MAX = 25_000
CONTRACTS = sorted(p.parent.name for p in PLUGIN.glob("sources/*/SOURCE.md"))


def _reads(names, tools, research):
    """The reads of a contract with these section names, in the skills'
    order: {read: its names}, [] for the whole contract."""
    if research:
        return {"research-top": ["top"], "research-whole": []}
    own = [n for n in names if n != "top" and n not in STANDARD]
    reads = {"step-3": ["top", "Check", "Caveats"] + own, "bind": ["Bind"] if tools else [],
             "list-new-to-cite": ["List new", "Fetch", "Mark ingested", "Cite"],
             "resolve-citation": ["Resolve citation"],
             "audit-clarify": ["top"] + own + ["Fetch", "Resolve citation", "Caveats"]}
    return {k: v for k, v in ((k, [n for n in v if n in names]) for k, v in reads.items()) if v}


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    """An empty git repository, for the reads of a contract."""
    d = tmp_path_factory.mktemp("repo")
    git(d, "init", "-q")
    return d


@pytest.mark.parametrize("t", [pytest.param(t, id="contract-py/read-size-" + t) for t in CONTRACTS])
def test_read_size(repo, t):
    c = posix(PLUGIN / "sources" / t / "SOURCE.md")
    contract._cache.clear()
    reads = _reads(contract.section_names(c), contract.field(c, "access") == "tools",
                   contract.field(c, "mode") == "research")
    assert reads
    for k, sel in reads.items():
        r = call_main(sources.main, ["--plugin", PLUGIN_BASH, "contract", t] + [a for n in sel for a in ("--section", n)],
                      cwd=repo)
        assert r.rc == 0 and 0 < len(r.out) < READ_MAX, (k, sel, r.rc, len(r.out))
