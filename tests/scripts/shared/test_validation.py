"""Contract and instance validation and lookups (validation.py,
contract.py), in-process, against the fixture plugin and wiki in
tests/sources/lib-source (formerly the bridged half of run-tests.sh's
lib-source section; the bash library itself went in step K)."""

import re

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib, validation

from conftest import TESTS, copytree, git, posix, write


@pytest.fixture
def ls(tmp_path):
    d = copytree(TESTS / "sources" / "lib-source", tmp_path / "ls")
    git(d / "wiki", "init", "-q")
    return posix(d / "wiki"), posix(d / "plugin")


def vc(path):
    """src_validate_contract: (errors as text, exit code)."""
    contract._cache.clear()
    ok, lines = sourcelib.quietly(validation.validate_contract, path)
    return "\n".join(lines), 0 if ok else 1


def vi(w, key, plug):
    contract._cache.clear()
    ok, lines = sourcelib.quietly(validation.validate_instance, w, key, plug)
    return "\n".join(lines), 0 if ok else 1


@pytest.mark.checks("lib-source/instances")
def test_instances(ls):
    w, _ = ls
    assert contract.instances(w) == ["bad-root", "good", "loc1", "missing-param", "unknown-type",
                                     "uses-broken", "wrong-key"]


@pytest.mark.checks("lib-source/contract-std", "lib-source/contract-local", "lib-source/contract-unknown",
                    "lib-source/contract-badname")
def test_contract(ls):
    w, plug = ls
    assert contract.contract(w, "std", plug) == plug + "/sources/std/SOURCE.md"
    assert contract.contract(w, "loc", plug) == w + "/.claude/sources/types/loc/SOURCE.md"
    for t in ("nosuch", "../std"):
        with pytest.raises(contract.ContractError):
            contract.contract(w, t, plug)


@pytest.mark.checks("lib-source/valid-std", "lib-source/cut-body")
def test_validate_contract(ls, tmp_path):
    _, plug = ls
    assert vc(plug + "/sources/std/SOURCE.md") == ("", 0)
    std = (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_text()
    cut = write(tmp_path / "cut/std/SOURCE.md", std[:std.index("## Fetch\n")])
    write(tmp_path / "cut/std/read.sh", "")
    msg, rc = vc(posix(cut))
    assert rc == 1 and "missing section '## Fetch'" in msg and "missing section '## Caveats'" in msg


@pytest.mark.parametrize("scripts,msg", [
    pytest.param(["read.py", "read.sh"], "", id="lib-source/contract-script-py"),
    pytest.param(["read.rb"], "script name 'read.rb' must be a plain <name>.sh or <name>.py",
                 id="lib-source/contract-script-other"),
    pytest.param(["gone.py"], "script 'gone.py' is listed but missing", id="lib-source/contract-script-py-missing"),
])
def test_contract_scripts(scripts, msg, ls, tmp_path):
    """A contract's scripts: <name>.sh or <name>.py, each on disk."""
    _, plug = ls
    std = (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_text()
    c = write(tmp_path / "py/std/SOURCE.md", std.replace("  - read.sh\n", "".join("  - %s\n" % s for s in scripts)))
    for f in ("read.py", "read.sh", "read.rb"):
        write(tmp_path / "py/std" / f, "")
    got, rc = vc(posix(c))
    if msg:
        assert rc == 1 and msg in got, got
    else:
        assert (rc, got) == (0, ""), got


BAD = [  # name, key, text
    ("missing-param", "missing-param", "required parameter 'roots' is empty"),
    ("relative-root", "bad-root", "root 'relative/path' isn't an absolute path"),
    ("dotdot-root", "bad-root", "root '/data/../etc' contains '.' or '..'"),
    ("wrong-key", "wrong-key", "key 'other' doesn't match the file name"),
    ("unknown-type", "unknown-type", "unknown source type 'nosuch'"),
    ("broken-folder", "uses-broken", "type 'other' doesn't match its folder 'broken'"),
    ("broken-access", "uses-broken", "access must be mcp, script, filesystem or tools"),
    ("broken-platform", "uses-broken", "unknown platform 'beos'"),
    ("broken-state", "uses-broken", "state must include last_checked"),
    ("broken-prefix", "uses-broken", "missing 'cite_prefix'"),
    ("broken-script", "uses-broken", "script name '../evil.sh' must be a plain <name>.sh"),
    ("missing-script", "uses-broken", "script 'missing.sh' is listed but missing"),
]


@pytest.mark.parametrize("key", [pytest.param(k, id="lib-source/valid-" + k) for k in ("good", "loc1")])
def test_valid_instance(key, ls):
    assert vi(*ls[:1], key, ls[1]) == ("", 0)


@pytest.mark.parametrize("key,text", [pytest.param(k, t, id="lib-source/" + n) for n, k, t in BAD])
def test_bad_instance(key, text, ls):
    msg, rc = vi(ls[0], key, ls[1])
    assert rc == 1 and text in msg


@pytest.mark.checks("lib-source/shadowing")
def test_shadowing(ls, tmp_path):
    w, plug = ls
    write(w + "/.claude/sources/types/std/SOURCE.md", (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_bytes())
    msg, rc = vi(w, "good", plug)
    assert rc == 1 and "shadows the standard type" in msg


@pytest.mark.checks("lib-source/crlf")
def test_crlf_instance(ls):
    w, plug = ls
    inst = w + "/.claude/sources/instances/"
    data = open(inst + "good.md", "rb").read().replace(b"\n", b"\r\n").replace(b"key: good", b"key: crlf")
    write(inst + "crlf.md", data)
    assert vi(w, "crlf", plug) == ("", 0)


# Contract keys for research types.
def _variant(tmp_path, name, fm_add, body_add=None):
    std = (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_text()
    text = re.sub(r"(?m)^cite_prefix:", fm_add + "\ncite_prefix:", std, count=1)
    text = re.sub(r"(?m)^type: .*$", "type: " + name, text, count=1)
    if body_add:
        text += "\n## Research\n%s\n" % body_add
    f = write(tmp_path / "rk" / name / "SOURCE.md", text)
    m = re.search(r"(?ms)^scripts:\n((?:  - .*\n)*)", text)
    for s in re.findall(r"  - (.*)", m.group(1)) if m else []:
        write(tmp_path / "rk" / name / s, "")
    return posix(f)


LSC = [
    ("research-ok", "mode: research\nmain_ops:\n  - status", None, "How to research."),
    ("agent-only-fs", "agent_only: yes", "agent_only: yes needs access: filesystem", None),
    ("research-nobody", "mode: research", "mode: research needs a '## Research' section", None),
    ("bad-mode", "mode: sometimes", "mode must be ingest or research", None),
    ("bad-agent-only", "agent_only: maybe", "agent_only must be yes or no", None),
    ("bad-main-op", "main_ops:\n  - rm -rf", "main_ops item '-rf' must be a plain operation name", None),
]


@pytest.mark.parametrize("name,fm_add,text,body", [pytest.param(*c, id="lib-source/" + c[0]) for c in LSC])
def test_research_keys(name, fm_add, text, body, ls, tmp_path):
    msg, rc = vc(_variant(tmp_path, name, fm_add, body))
    if text is None:
        assert (msg, rc) == ("", 0)
    else:
        assert rc == 1 and text in msg


# access: tools names no tools: no scripts or bookkeeping tools, but it may
# deny and guard a CLI its reader wraps (proton-files: its reader wraps proton-drive).
@pytest.fixture
def tools_out(ls, tmp_path):
    std = (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_text()
    text = std.replace("type: std", "type: tl", 1).replace("access: script", "access: tools", 1)
    write(tmp_path / "at/tl/read.sh", "")
    return vc(posix(write(tmp_path / "at/tl/SOURCE.md", text)))


@pytest.mark.checks("lib-source/tools-scripts", "lib-source/tools-forbidden_tools-allowed",
                    "lib-source/tools-guard_words-allowed", "lib-source/tools-read_tools",
                    "lib-source/tools-empty-ok")
def test_tools_rules(tools_out):
    msg, rc = tools_out
    assert rc == 1
    assert "access: tools names no tools, so 'scripts' must be empty" in msg
    assert "so 'forbidden_tools' must be empty" not in msg
    assert "so 'guard_words' must be empty" not in msg
    assert "'read_tools' may hold only Read/Edit rules on ~/.cache/wiki-sources/" in msg
    assert "'bookkeeping_tools' must be empty" not in msg


@pytest.mark.checks("lib-source/tools-valid", "lib-source/tools-cache-rules")
def test_tools_valid(ls, tmp_path):
    std = (tmp_path / "ls/plugin/sources/std/SOURCE.md").read_text()
    out, skip = [], False
    for ln in std.split("\n"):
        if re.match(r"(read_tools|forbidden_tools|guard_words|scripts):", ln):
            out.append(ln)
            skip = True
            continue
        if skip and ln.startswith("  - "):
            continue
        skip = False
        out.append(ln)
    text = "\n".join(out).replace("type: std", "type: tl", 1).replace("access: script", "access: tools", 1)
    f = write(tmp_path / "at/tl/SOURCE.md", text)
    # access: tools lists its operations (docs/adr.md, 11).
    assert "access: tools needs 'operations'" in vc(posix(f))[0]
    text = text.replace("read_tools:", "operations:\n  - read (required)\n  - count (optional)\nread_tools:", 1)
    write(f, text)
    assert vc(posix(f)) == ("", 0)
    write(f, text.replace("read_tools:", "read_tools:\n  - Read(~/.cache/wiki-sources/*/*/**)\n"
                                         "  - Edit(~/.cache/wiki-sources/*/*/**)", 1))
    assert vc(posix(f)) == ("", 0)
