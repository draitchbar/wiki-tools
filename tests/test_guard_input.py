"""The guard's input from both clients (hookjson.parse): Claude Code's and
Copilot CLI's spellings of a field, Copilot's patch, and the tool classes
(docs/guard.md, "How the guard works"). In-process; the payloads the spike
recorded (tests/fixtures/clients/) run as guard fixtures, each a byte-for-byte
copy in tests/fixtures/guard/ (test_guard.py's test_fixture runs them).
"""

import pytest

import hookjson
from conftest import TESTS, guard_verdict
from test_guard import _bash_input, gw, subst  # noqa: F401

FIXTURES = TESTS / "fixtures"
W = "/home/u/wikis/mywiki"


def _parse(tool, ti, extra=None):
    return hookjson.parse(_bash_input(tool, ti, extra=extra).encode("utf-8"))


# --- both spellings --------------------------------------------------------

# (tool, tool_input, paths, contents); contents as HookCall keeps them: a
# write's (content, new_source, new_string, edits...), a read's (content,
# new_string, edits...).
SPELLINGS = [
    ("write-claude", "Write", {"file_path": W + "/a.md", "content": "x"}, (W + "/a.md",), ("x", "", "")),
    ("write-copilot", "Write", {"path": W + "/a.md", "file_text": "x"}, (W + "/a.md",), ("x", "", "")),
    ("edit-claude", "Edit", {"file_path": W + "/a.md", "old_string": "a", "new_string": "b"},
     (W + "/a.md",), ("", "", "b")),
    ("edit-copilot", "Edit", {"path": W + "/a.md", "old_str": "a", "new_str": "b"},
     (W + "/a.md",), ("", "", "b")),
    ("multiedit-new-str", "MultiEdit", {"file_path": W + "/a.py", "edits": [
        {"old_str": "a", "new_str": "b"}, {"old_string": "c", "new_string": "d"}]},
     (W + "/a.py",), ("", "", "", "b", "d")),
    ("notebook-both-paths", "NotebookEdit", {"file_path": W + "/a.ipynb", "notebook_path": W + "/b.ipynb",
                                             "new_source": "x"},
     (W + "/a.ipynb", W + "/b.ipynb"), ("", "x", "")),
    ("read-path", "Read", {"path": W + "/a.md"}, (W + "/a.md",), ("", "")),
    ("grep-path", "Grep", {"pattern": "x", "path": W + "/wiki"}, (W + "/wiki",), ("", "")),
    ("grep-paths-string", "Grep", {"pattern": "x", "paths": W + "/wiki"}, (W + "/wiki",), ("", "")),
    ("glob-paths-list", "Glob", {"pattern": "*", "paths": [W + "/wiki", "", "/home/u/src"]},
     (W + "/wiki", "/home/u/src"), ("", "")),
    ("read-paths-too", "Read", {"file_path": W + "/a.md", "paths": ["/home/u/src"]},
     (W + "/a.md", "/home/u/src"), ("", "")),
    ("glob-paths-empty-list", "Glob", {"pattern": "*", "paths": []}, (), ("", "")),
    ("null-is-absent", "Write", {"file_path": W + "/a.md", "path": None, "content": None, "file_text": "y"},
     (W + "/a.md",), ("y", "", "")),
    ("empty-is-absent", "Write", {"file_path": "", "path": W + "/a.md", "content": "", "file_text": "y"},
     (W + "/a.md",), ("y", "", "")),
    ("old-both-not-read", "Edit", {"path": W + "/a.md", "old_string": "a", "old_str": "b", "new_str": "c"},
     (W + "/a.md",), ("", "", "c")),
]


@pytest.mark.parametrize("tool,ti,paths,contents", [
    pytest.param(t, ti, p, c, id="hookjson/spelling-" + n) for n, t, ti, p, c in SPELLINGS])
def test_spellings(tool, ti, paths, contents):
    call = _parse(tool, ti)
    assert (call.paths, call.contents) == (paths, contents)


REFUSED = [
    ("both-file-path-path", "Write", {"file_path": W + "/a.md", "path": W + "/a.md", "content": "x"}),
    ("both-content", "Write", {"path": W + "/a.md", "content": "x", "file_text": "x"}),
    ("both-new-string", "Edit", {"path": W + "/a.md", "new_string": "x", "new_str": "y"}),
    ("both-new-string-multiedit", "MultiEdit", {"file_path": W + "/a.md", "edits": [
        {"new_string": "x", "new_str": "y"}]}),
    ("new-str-non-string", "Edit", {"path": W + "/a.md", "new_str": 3}),
    ("multiedit-new-str-non-string", "MultiEdit", {"file_path": W + "/a.md", "edits": [{"new_str": ["x"]}]}),
    ("file-text-non-string", "Write", {"path": W + "/a.md", "file_text": {"a": 1}}),
    ("both-read-path", "Read", {"file_path": W + "/a.md", "path": W + "/a.md"}),
    ("both-grep-path-paths", "Grep", {"pattern": "x", "path": W + "/wiki", "paths": W + "/wiki"}),
    ("both-glob-path-paths-list", "Glob", {"pattern": "x", "path": W + "/wiki", "paths": ["/home/u/src"]}),
    ("paths-number", "Grep", {"pattern": "x", "paths": 3}),
    ("paths-object", "Grep", {"pattern": "x", "paths": {"a": "b"}}),
    ("paths-non-string-entry", "Glob", {"pattern": "x", "paths": [W + "/wiki", None]}),
    ("paths-nested-list", "Glob", {"pattern": "x", "paths": [[W + "/wiki"]]}),
    ("string-input-not-edit", "Write", "*** Begin Patch\n*** Add File: a.md\n+x\n*** End Patch\n"),
    ("string-input-bash", "Bash", "git status"),
]


@pytest.mark.parametrize("tool,ti", [pytest.param(t, ti, id="hookjson/refused-" + n) for n, t, ti in REFUSED])
def test_refused(tool, ti):
    assert _parse(tool, ti) is None


@pytest.mark.checks("hookjson/paths-only-for-reads")
def test_paths_only_for_reads():
    """paths is a read's field: other tools don't read it, so any value passes."""
    call = _parse("Write", {"path": W + "/a.md", "file_text": "x", "paths": 3})
    assert call.paths == (W + "/a.md",)


@pytest.mark.checks("hookjson/copilot-async-shell")
def test_async_shell_fields_ignored():
    """Copilot's async shell fields are ignored, as description is."""
    call = _parse("Bash", {"command": "cat", "mode": "async", "shellId": "cat1", "description": "push"})
    assert (call.kind, call.command, call.paths) == ("shell", "cat", ())


# --- Copilot's patch -------------------------------------------------------

def _patch_call(text, extra=None):
    return hookjson.parse(_bash_input("Edit", text, extra=extra).encode("utf-8"))


BEGIN, END = "*** Begin Patch", "*** End Patch"

# (name, lines joined by "\n", targets, contents)
PATCH_OK = [
    ("add-two", [BEGIN, "*** Add File: /w/a.md", "+alpha", "*** Add File: /w/b.md", "+beta", END, ""],
     ("/w/a.md", "/w/b.md"), ("alpha;beta",)),
    ("no-trailing-newline", [BEGIN, "*** Add File: /w/a.md", "+alpha", END], ("/w/a.md",), ("alpha",)),
    ("crlf", [BEGIN + "\r", "*** Add File: /w/a.md\r", "+alpha\r", "+beta\r", END + "\r", ""],
     ("/w/a.md",), ("alpha;beta",)),
    ("blank-before-begin-after-end", ["", "  ", BEGIN, "*** Add File: /w/a.md", "+x", END, "", "\t", ""],
     ("/w/a.md",), ("x",)),
    ("add-blank-line-is-empty-content", [BEGIN, "*** Add File: /w/a.md", "+one", "", "+two", END],
     ("/w/a.md",), ("one;;two",)),
    ("add-empty-file", [BEGIN, "*** Add File: /w/a.md", END], ("/w/a.md",), ("",)),
    ("delete", [BEGIN, "*** Delete File: /w/old.md", END], ("/w/old.md",), ("",)),
    ("update-hunk", [BEGIN, "*** Update File: /w/a.md", "@@ ## Section", " context", "-old", "+new", "",
                     " more", END], ("/w/a.md",), ("new",)),
    ("update-bare-at-and-end-of-file", [BEGIN, "*** Update File: /w/a.md", "@@", "+x", "*** End of File",
                                        "*** Update File: /w/b.md", "@@", END],
     ("/w/a.md", "/w/b.md"), ("x",)),
    ("update-no-hunk", [BEGIN, "*** Update File: /w/a.md", END], ("/w/a.md",), ("",)),
    ("move-right-after-update", [BEGIN, "*** Add File: /w/n.md", "+n", "*** Update File: /w/a.md",
                                 "*** Move to: /w/b.md", "@@", "-a", "+b", END],
     ("/w/n.md", "/w/a.md", "/w/b.md"), ("n;b",)),
    ("target-inner-space", [BEGIN, "*** Add File: /w/a b.md", "+x", END], ("/w/a b.md",), ("x",)),
    ("relative-target", [BEGIN, "*** Add File: wiki/a.md", "+x", END], ("wiki/a.md",), ("x",)),
    ("content-tab-and-markers", [BEGIN, "*** Add File: /w/a.md", "+a\tb", "+*** End Patch", "+-x", END],
     ("/w/a.md",), ("a b;*** End Patch;-x",)),
    ("blank-before-first-section", [BEGIN, "", "*** Delete File: /w/a.md", END], ("/w/a.md",), ("",)),
]


@pytest.mark.parametrize("text,targets,contents", [
    pytest.param("\n".join(lines), t, c, id="hookjson/patch-" + n) for n, lines, t, c in PATCH_OK])
def test_patch(text, targets, contents):
    call = _patch_call(text)
    assert (call.tool, call.kind, call.paths, call.contents, call.command, call.pattern) == (
        "Edit", "write", targets, contents, "", " ")


PATCH_BAD = [
    ("no-begin", ["*** Add File: /w/a.md", "+x", END]),
    ("no-end", [BEGIN, "*** Add File: /w/a.md", "+x", ""]),
    ("only-begin", [BEGIN]),
    ("begin-with-trailing-space", [BEGIN + " ", "*** Add File: /w/a.md", "+x", END]),
    ("text-before-begin", ["note", BEGIN, "*** Add File: /w/a.md", "+x", END]),
    ("text-after-end", [BEGIN, "*** Add File: /w/a.md", "+x", END, "note"]),
    ("second-patch-after-end", [BEGIN, "*** Add File: /w/a.md", "+x", END, BEGIN, "*** Add File: /w/b.md",
                                "+y", END]),
    ("no-section", [BEGIN, END]),
    ("only-blank-lines", [BEGIN, "", END]),
    ("unknown-header", [BEGIN, "*** Copy File: /w/a.md", END]),
    ("header-no-space", [BEGIN, "*** Add File:/w/a.md", "+x", END]),
    ("empty-target", [BEGIN, "*** Add File: ", "+x", END]),
    ("blank-target", [BEGIN, "*** Delete File:  \t", END]),
    # A target is taken exactly: whitespace or a control character at either
    # end is refused, not stripped (a resolver might drop it).
    ("target-leading-space", [BEGIN, "*** Delete File:  /home/u/Scans/old.pdf", END]),
    ("target-trailing-space", [BEGIN, "*** Delete File: /home/u/Scans/old.pdf ", END]),
    ("target-leading-nbsp", [BEGIN, "*** Delete File: \u00a0/home/u/Scans/old.pdf", END]),
    ("target-trailing-nbsp", [BEGIN, "*** Add File: /w/a.md\u00a0", "+x", END]),
    ("target-vt", [BEGIN, "*** Add File: /w/a.md\x0b", "+x", END]),
    ("target-leading-tab", [BEGIN, "*** Add File: \t/w/a.md", "+x", END]),
    ("target-trailing-tab", [BEGIN, "*** Add File: /w/a.md\t", "+x", END]),
    ("target-control", [BEGIN, "*** Add File: /w/a.md\x1b", "+x", END]),
    ("target-c1-control", [BEGIN, "*** Add File: \x9b/w/a.md", "+x", END]),
    ("move-target-space", [BEGIN, "*** Update File: /w/a.md", "*** Move to: /w/b.md ", END]),
    # Line breaks split("\n") doesn't see: refused anywhere in the patch.
    ("lone-cr", [BEGIN, "*** Update File: /w/a.md", "@@", " ctx\r*** Add File: /w/.claude/settings.json\r+x",
                 END]),
    ("lone-cr-at-end", [BEGIN, "*** Add File: /w/a.md", "+x", END + "\r\r"]),
    ("u2028", [BEGIN, "*** Add File: /w/a.md", "+x\u2028*** Add File: /w/b.py", END]),
    ("u2029", [BEGIN, "*** Add File: /w/a.md", "+x\u2029y", END]),
    ("nel", [BEGIN, "*** Add File: /w/a.md", "+x\x85y", END]),
    ("vt-in-content", [BEGIN, "*** Add File: /w/a.md", "+x\x0by", END]),
    ("ff-in-content", [BEGIN, "*** Add File: /w/a.md", "+x\x0cy", END]),
    ("empty-move-target", [BEGIN, "*** Update File: /w/a.md", "*** Move to: ", END]),
    ("move-without-update", [BEGIN, "*** Move to: /w/b.md", END]),
    ("move-after-add", [BEGIN, "*** Add File: /w/a.md", "*** Move to: /w/b.md", END]),
    ("move-after-hunk", [BEGIN, "*** Update File: /w/a.md", "@@", "*** Move to: /w/b.md", END]),
    ("move-after-blank", [BEGIN, "*** Update File: /w/a.md", "", "*** Move to: /w/b.md", END]),
    ("two-moves", [BEGIN, "*** Update File: /w/a.md", "*** Move to: /w/b.md", "*** Move to: /w/c.md", END]),
    ("line-before-section", [BEGIN, "+x", "*** Add File: /w/a.md", END]),
    ("add-context-line", [BEGIN, "*** Add File: /w/a.md", " x", END]),
    ("add-removed-line", [BEGIN, "*** Add File: /w/a.md", "-x", END]),
    ("add-end-of-file", [BEGIN, "*** Add File: /w/a.md", "+x", "*** End of File", END]),
    ("delete-with-body", [BEGIN, "*** Delete File: /w/a.md", "+x", END]),
    ("update-other-line", [BEGIN, "*** Update File: /w/a.md", "@@", "x", END]),
    ("nested-begin", [BEGIN, BEGIN, "*** Add File: /w/a.md", "+x", END]),
    ("end-inside", [BEGIN, "*** Add File: /w/a.md", END, "*** Add File: /w/b.md", END]),
    ("empty-string", [""]),
]


@pytest.mark.parametrize("text", [pytest.param("\n".join(lines), id="hookjson/patch-bad-" + n)
                                  for n, lines in PATCH_BAD])
def test_patch_bad(text):
    assert _patch_call(text) is None


@pytest.mark.checks("hookjson/patch-child")
def test_patch_child():
    """A patch keeps the hook input's agent_id and cwd."""
    call = _patch_call("\n".join([BEGIN, "*** Add File: a.md", "+x", END]),
                       extra={"agent_id": "c1", "parent_agent_id": "p1"})
    assert (call.subagent, call.cwd, call.paths) == ("c1", W, ("a.md",))


# --- tool classes ------------------------------------------------------------

@pytest.mark.parametrize("tool,want", [pytest.param(t, w, id="hookjson/class-" + t) for t, w in [
    # Copilot's tools with a recorded payload: harmless.
    ("skill", "harmless"), ("tool_search_tool", "harmless"), ("stop_bash", "harmless"),
    ("task_complete", "harmless"),
    # Its memory tool, from a live denial: writes only to Copilot Memory.
    ("store_memory", "harmless"),
    # Its session tools, from a live denial: the owner's call.
    ("list_sessions", "harmless"), ("send_session_message", "harmless"),
    # Its agent tools: write_agent from a live denial, its siblings the owner's call.
    ("write_agent", "harmless"), ("read_agent", "harmless"), ("list_agents", "harmless"),
    # Its background-shell tools (#304): read_powershell and list_powershell from
    # a live denial, their siblings the owner's call; write_* stays refused (below).
    ("read_powershell", "harmless"), ("list_powershell", "harmless"), ("stop_powershell", "harmless"),
    ("read_bash", "harmless"), ("list_bash", "harmless"),
    # Its Agent is Claude's; its Bash, Read, Write, Edit, Grep and Glob are checked as Claude's.
    ("Agent", "harmless"), ("Bash", "shell"), ("Read", "read"), ("Write", "write"), ("Edit", "write"),
    ("Grep", "read"), ("Glob", "read"),
    # Not yet recorded, or able to run commands, write or keep state: refused.
    ("write_bash", "unknown"), ("write_powershell", "unknown"), ("sql", "unknown"),
    ("vote_memory", "unknown"), ("ask_user", "unknown"),
    ("web_fetch", "unknown"), ("web_search", "unknown"),
    # An agent tool not on the list (a made-up sibling name): still refused.
    ("stop_agent", "unknown"),
    # Copilot's MCP names (<server>-<tool>) are unknown to hookjson; the
    # guard knows those a binding names (guard.decide, J2).
    ("spikemcp-probe", "unknown"),
]])
def test_tool_class(tool, want):
    assert hookjson.kind(tool) == want


# --- the recorded payloads -------------------------------------------------

def _client(prefix):
    return sorted((FIXTURES / "clients").glob(prefix + "*.json"))


@pytest.mark.parametrize("client", [pytest.param(f, id="guard/copilot-recorded-" + f.stem[len("copilot-pre-"):])
                                    for f in _client("copilot-pre-")])
def test_copilot_payload_is_a_fixture(client):
    """Each recorded Copilot PreToolUse payload is a guard fixture, the same
    bytes; test_fixture runs it. Every one recorded so far passes."""
    name = client.stem[len("copilot-pre-"):]
    fixtures = [FIXTURES / "guard" / ("%s-copilot-%s.json" % (d, name)) for d in ("pass", "block")]
    found = [f for f in fixtures if f.is_file()]
    assert [f.name for f in found] == ["pass-copilot-%s.json" % name]
    assert found[0].read_bytes() == client.read_bytes()


@pytest.mark.parametrize("client", [pytest.param(f, id="guard/claude-recorded-" + f.stem[len("claude-pre-"):])
                                    for f in _client("claude-pre-")])
def test_claude_payload_allowed(client, gw, guard_run):  # noqa: F811
    """Each recorded Claude PreToolUse payload is judged as before: allowed."""
    wiki = str(gw).replace("\\", "/")
    r = guard_run(subst(client.read_text(encoding="utf-8"), wiki), wiki)
    assert guard_verdict(r) == ("allow", None)
