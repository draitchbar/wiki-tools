"""The guard accepts the {wiki} line exactly as the session context prints
it (session_start.header), in-process: the plugin placed in folders with
awkward names, called from Bash and from PowerShell; on Windows also its
8.3 spelling (GetShortPathNameW), which a hook may be started with. A
name the call form can't carry gets no {wiki} line (session_start's
header says so instead), so only the names with one are run. The guard
wiki (a git repository) and each placed plugin are made once per module:
the cases only read them."""

import json
import os
import re

import pytest
from wikiplugin.guard import contract, guard, hookjson
from wikiplugin.session import start as session_start
from wikiplugin.shared import callform

from conftest import IS_WIN, call_main, guard_verdict, posix
from test_guard import _long_short, _place, gw_read  # noqa: F401

NAMES = ["plain", "with space", "plügin 日本", "Program Files (x86)", "a&b", "a#b", "a+b,c=d@e",
         "a!b", "a%b", "a;b", "a$b", "a`b", "a[1]", "a{b}", "x" * 100, "a-b_c.d",
         "é", "a^b", "~a", "$a", "-a"]


def wiki_line(root, monkeypatch):
    """The call form the header prints for root, without <command> <args>;
    None when it prints no {wiki} line."""
    monkeypatch.setattr(session_start, "commit", lambda p: "unknown")
    h = session_start.header(root)
    m = re.search(r"^Run the wiki's scripts as: (.*) <command> <args>   \(written", h, re.M)
    return m.group(1) if m else None


@pytest.fixture(scope="module")
def placed(tmp_path_factory):
    """placed(name) -> a copy of the plugin's contracts at
    <name>/plugins/wiki, made once per name and module (the Bash and the
    PowerShell case share it); in a folder from mktemp, else pytest's."""
    made = {}

    def _p(name, mktemp=tmp_path_factory.mktemp):
        if name not in made:
            made[name] = _place(mktemp("placed") / name / "plugins" / "wiki")
        return made[name]
    return _p


def run_guard(gw_read, command, plugin, monkeypatch, tool):  # noqa: F811
    """The guard's verdict on command, in the guard wiki made a git
    repository (the call form is allowed only in a wiki)."""
    gw = gw_read(True)
    monkeypatch.setattr(contract, "PLUGIN", plugin)
    data = json.dumps({"session_id": "t", "cwd": posix(gw), "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_input": {"command": command}})
    e = {"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw)}
    return guard_verdict(call_main(guard.main, None, env=e, input=data.encode("utf-8")))


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("name", NAMES)
def test_header_line_accepted(name, tool, placed, gw_read, monkeypatch):  # noqa: F811
    """The header's line, plus a command, is allowed as the call form."""
    plug = placed(name)
    root = os.path.abspath(str(plug)).replace("\\", "/")   # as session_start and contract spell it
    line = wiki_line(root, monkeypatch)
    assert line is not None, root
    v = run_guard(gw_read, line + " sources list", root, monkeypatch, tool)
    assert v[0] == "allow", (line, v)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("name", [pytest.param("a\u2019b", id="right-single-quote"),
                                  pytest.param("a\u201cb\u201d", id="double-quotes"),
                                  pytest.param("a\u00abb\u00bb", id="guillemets"),
                                  pytest.param("a\x7fb", id="control-del")])
def test_root_bad_char_refused(name, tool, placed, gw_read, monkeypatch):  # noqa: F811
    """A plugin root holding a typographic quote, a guillemet or a control
    character: the guard takes no call form of it as this plugin's
    (bad_root_char)."""
    plug = placed(name)
    root = os.path.abspath(str(plug)).replace("\\", "/")
    assert guard.bad_root_char(root)
    py = "py -3" if IS_WIN else "python3"
    v = run_guard(gw_read, "%s -I -S -X utf8 '%s/scripts/wiki.py' lint" % (py, root), root, monkeypatch, tool)
    assert v[0] == "deny", v


def test_bad_root_char():
    for c in "'\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f\u00ab\u00bb\x00\x1f\x7f\x85":
        assert guard.bad_root_char("/opt/a%sb" % c), repr(c)
    assert not guard.bad_root_char("/opt/plügin 日本 (x86) a&b")


def test_header_no_line_for_quote(monkeypatch):
    """A root holding a ' gets no {wiki} line, so nothing to accept."""
    assert wiki_line("/opt/it's/plugins/wiki", monkeypatch) is None


@pytest.mark.skipif(not IS_WIN, reason="8.3 names are Windows'")
@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_header_83(tool, placed, short_names_tmp, gw_read, monkeypatch):  # noqa: F811
    """The plugin started by its 8.3 spelling (the header keeps it) or its
    long one, a lower-case drive too: the line is allowed."""
    lp, sp = _long_short(placed("plugin folder long", short_names_tmp))
    assert "~" in sp
    for root in (sp, lp, lp[0].lower() + lp[1:]):
        line = wiki_line(root, monkeypatch)
        v = run_guard(gw_read, line + " sources list", root, monkeypatch, tool)
        assert v[0] == "allow", (line, v)


@pytest.mark.parametrize("root", ["/opt/wiki tools/plügin/plugins/wiki",
                                  "/home/u/.claude/plugins/cache/wiki-tools/wiki/0123456789ab",
                                  "/home/u/a~1/x (y)/wiki"])
def test_header_posix_parse(root, monkeypatch):
    """On Linux the line parses to the root as printed (a ~ inside a name
    is no 8.3 spelling there) and the guard takes it as this plugin's."""
    monkeypatch.setattr(os, "name", "posix")
    line = wiki_line(root, monkeypatch)
    assert line is not None and line.startswith("python3 ")
    argv, why = guard.parse_call_form(line + " sources list")
    assert why is None and argv == [root + "/scripts/wiki.py", "sources", "list"]
    call = hookjson.parse(json.dumps({"tool_name": "Bash", "tool_input": {"command": "x"}}).encode())
    ctx = guard.Context(call)
    ctx.plugin = root
    monkeypatch.setattr(guard, "real_path", lambda p: p)
    assert ctx.own_wiki_py(argv[0])


@pytest.mark.checks("guard-header/root-chars-agree")
def test_root_chars_agree():
    """The session header (callform.unquotable) and the guard
    (guard.bad_root_char) refuse exactly the same plugin-root characters,
    over every code point of the Basic Multilingual Plane."""
    differ = [hex(i) for i in range(0x10000) if not 0xD800 <= i <= 0xDFFF
              and callform.unquotable(chr(i)) != guard.bad_root_char(chr(i))]
    assert differ == []
