"""Parity: the guard decides a call the same way in Claude Code's spelling
and in Copilot CLI's (docs/guard.md, "How the guard works"). Each scenario
is written once, in neutral terms, and rendered by two renderers into hook
payloads: Claude's (file_path, content, new_string, Grep's and Glob's path,
a child with agent_id; the envelope of tests/fixtures/clients/claude-pre-
write.json) and Copilot's (path, file_text, new_str, old_str, Grep's and
Glob's paths as a string and as a list, a child with agent_id plus
parent_agent_id, the patch; the envelope of clients/copilot-pre-write.json).
Both run through guard_run on the guard wiki (test_guard's gw); a scenario
holds when both sides get the same decision, the expected one, with the
same reason. The wiki.py call form (allow, ask or deny) runs in the guard
wiki made a git repository, as the guard allows such a call only there.

A Copilot call Claude can't make in one call is compared with the Claude
calls that do the same: a Grep or Glob over several paths with one call per
path; a patch with a Write per added file, an Edit per updated file, and a
Write per Move target and per deleted file. The Claude side's verdict is
then the first refusal among its calls in order (else allow).

Patches: for a patch with exactly one refused target and no guard words,
the patch is denied iff one of the equivalent Claude calls is, and with the
same reason: that of the first check in guard.CHECKS that refuses the
target (protected_write before roots_write).

Known difference, stricter only: guard_words_write checks a patch's added
lines joined, against all its targets at once, so a patch adding a .md page
that mentions a guard word plus an ordinary .py file is denied as a whole,
though the two Claude Writes alone pass (the .md is exempt, the .py has no
guard word). test_patch_guard_word_mixed pins it as an expected deny.
"""

import json

import pytest

from conftest import TESTS, git, guard_verdict, norm
from test_guard import gw, subst  # noqa: F401

CLIENTS = TESTS / "fixtures" / "clients"
W = "@WIKI@"
ROOT = "/home/u/src/components"      # the guard wiki's agent_only root (instances/code.md)
SCANS = "/home/u/Scans"              # a filesystem instance's root (instances/scans.md)
GUARD_WORD = "bookish-cli rm all"    # bookish's guard_words (types/bookish/SOURCE.md)
WRAPPER = "bash .claude/sources/types/vault/peek.sh vault grep ref foo"   # a local agent_only type's reader
WIKI_PY = "py -3 -I -S -X utf8 '@PLUGIN_DRIVE@/scripts/wiki.py' "    # the call form


def _envelope(name):
    return json.loads((CLIENTS / name).read_text(encoding="utf-8"))


CLAUDE_ENV = _envelope("claude-pre-write.json")
COPILOT_ENV = _envelope("copilot-pre-write.json")
_cc = _envelope("claude-pre-bash-child.json")
CLAUDE_CHILD = {k: _cc[k] for k in ("agent_id", "agent_type")}
_pc = _envelope("copilot-pre-bash-child.json")
COPILOT_CHILD = {k: _pc[k] for k in ("agent_id", "agent_type", "parent_agent_id")}


# --- neutral scenarios -------------------------------------------------------
# A call: {"op": write|edit|multiedit|read|grep|glob|bash, "path", "text"
# (written content or new text), "texts" (MultiEdit), "paths" (read paths),
# "command", "child"}.

def _w(path, text="x\n"):
    return {"op": "write", "path": path, "text": text}


def _e(path, text="y"):
    return {"op": "edit", "path": path, "text": text}


SCENARIOS = [
    # id, call, expected decision
    ("write-protected-settings", _w(W + "/.claude/settings.json", "{}\n"), "deny"),
    ("write-ordinary-page", _w(W + "/wiki/note.md", "hello\n"), "allow"),
    ("write-into-root", _w(SCANS + "/new.txt"), "deny"),
    ("edit-ordinary-page", _e(W + "/wiki/note.md", "goodbye"), "allow"),
    ("edit-git-hook", _e(W + "/.git/hooks/pre-commit", "exit 0"), "deny"),
    ("edit-guard-word-py", _e(W + "/tools/run.py", 'os.system("%s")' % GUARD_WORD), "deny"),
    ("edit-guard-word-md", _e(W + "/wiki/note.md", GUARD_WORD), "allow"),
    ("multiedit-ordinary-page", {"op": "multiedit", "path": W + "/wiki/note.md", "texts": ["a", "b"]}, "allow"),
    ("multiedit-guard-word-py", {"op": "multiedit", "path": W + "/tools/run.py", "texts": ["a", GUARD_WORD]},
     "deny"),
    ("read-ordinary-page", {"op": "read", "paths": [W + "/wiki/index.md"]}, "allow"),
    ("read-agent-only-main", {"op": "read", "paths": [ROOT + "/README.md"]}, "deny"),
    ("read-agent-only-child", {"op": "read", "paths": [ROOT + "/README.md"], "child": True}, "allow"),
    ("grep-wiki", {"op": "grep", "paths": [W + "/wiki"]}, "allow"),
    ("grep-agent-only-main", {"op": "grep", "paths": [ROOT]}, "deny"),
    ("grep-agent-only-child", {"op": "grep", "paths": [ROOT], "child": True}, "allow"),
    ("grep-agent-only-second-main", {"op": "grep", "paths": [W + "/wiki", ROOT]}, "deny"),
    ("glob-agent-only-second-main", {"op": "glob", "paths": [W + "/wiki", ROOT]}, "deny"),
    ("glob-agent-only-second-child", {"op": "glob", "paths": [W + "/wiki", ROOT], "child": True}, "allow"),
    ("bash-agent-only-main", {"op": "bash", "command": "cat %s/README.md" % ROOT}, "deny"),
    # A child may not cat the root either: roots_shell sends it to the wrapper.
    ("bash-agent-only-child", {"op": "bash", "command": "cat %s/README.md" % ROOT, "child": True}, "deny"),
    ("bash-agent-only-wrapper-main", {"op": "bash", "command": WRAPPER}, "deny"),
    ("bash-agent-only-wrapper-child", {"op": "bash", "command": WRAPPER, "child": True}, "allow"),
    ("bash-git-push", {"op": "bash", "command": "git push origin main"}, "deny"),
    ("bash-git-push-child", {"op": "bash", "command": "git push origin main", "child": True}, "deny"),
    ("bash-ordinary", {"op": "bash", "command": "git status --short"}, "allow"),
    ("wiki-call", {"op": "bash", "command": WIKI_PY + "lint", "wiki": True}, "allow"),
    ("wiki-call-child", {"op": "bash", "command": WIKI_PY + "sources list", "wiki": True, "child": True},
     "allow"),
    ("wiki-run-agent-only-main", {"op": "bash", "command": WIKI_PY + "run codebase git.py code grep ref foo",
                                  "wiki": True}, "deny"),
    ("wiki-run-agent-only-child", {"op": "bash", "command": WIKI_PY + "run codebase git.py code grep ref foo",
                                   "wiki": True, "child": True}, "allow"),
    ("wiki-save-allow", {"op": "bash", "command": WIKI_PY + "save --allow .gitattributes", "wiki": True},
     "ask"),
    ("wiki-canary", {"op": "bash", "command": WIKI_PY + "guard-canary", "wiki": True}, "deny"),
    ("wiki-lookalike", {"op": "bash", "command": "py -3 -I -S -X utf8 '/home/u/x/scripts/wiki.py' lint",
                        "wiki": True}, "deny"),
    ("wiki-grammar", {"op": "bash", "command": WIKI_PY + "lint '/api/v1'", "wiki": True}, "deny"),
]


# --- renderers ---------------------------------------------------------------

def _payload(env, child, tool, ti):
    d = dict(env)
    if child:
        d.update(child)
    d["tool_name"] = tool
    d["tool_input"] = ti
    return json.dumps(d)


def claude_calls(call):
    """The Claude payloads that make the call: one, or one per read path for
    a Grep or Glob over several."""
    child = CLAUDE_CHILD if call.get("child") else None
    op = call["op"]
    if op == "write":
        return [_payload(CLAUDE_ENV, child, "Write", {"file_path": call["path"], "content": call["text"]})]
    if op == "edit":
        return [_payload(CLAUDE_ENV, child, "Edit", {"file_path": call["path"], "old_string": "x",
                                                     "new_string": call["text"], "replace_all": False})]
    if op == "multiedit":
        return [_payload(CLAUDE_ENV, child, "MultiEdit", {"file_path": call["path"], "edits": [
            {"old_string": "x%d" % i, "new_string": t} for i, t in enumerate(call["texts"])]})]
    if op == "read":
        return [_payload(CLAUDE_ENV, child, "Read", {"file_path": p}) for p in call["paths"]]
    if op in ("grep", "glob"):
        tool = op.capitalize()
        return [_payload(CLAUDE_ENV, child, tool, {"pattern": "x", "path": p}) for p in call["paths"]]
    return [_payload(CLAUDE_ENV, child, "Bash", {"command": call["command"], "description": "<description>"})]


def copilot_variants(call):
    """(variant, payload) pairs, each one Copilot call making the whole call:
    Grep and Glob as paths, a string when there is one path, and a list."""
    child = COPILOT_CHILD if call.get("child") else None
    op = call["op"]
    if op == "write":
        return [("", _payload(COPILOT_ENV, child, "Write", {"path": call["path"], "file_text": call["text"]}))]
    if op == "edit":
        return [("", _payload(COPILOT_ENV, child, "Edit", {"path": call["path"], "old_str": "x",
                                                           "new_str": call["text"]}))]
    if op == "multiedit":
        return [("", _payload(COPILOT_ENV, child, "MultiEdit", {"path": call["path"], "edits": [
            {"old_str": "x%d" % i, "new_str": t} for i, t in enumerate(call["texts"])]}))]
    if op == "read":
        assert len(call["paths"]) == 1
        return [("", _payload(COPILOT_ENV, child, "Read", {"path": call["paths"][0]}))]
    if op in ("grep", "glob"):
        tool = op.capitalize()
        out = []
        if len(call["paths"]) == 1:
            out.append(("paths-string", _payload(COPILOT_ENV, child, tool,
                                                 {"pattern": "x", "paths": call["paths"][0]})))
        out.append(("paths-list", _payload(COPILOT_ENV, child, tool, {"pattern": "x", "paths": call["paths"]})))
        return out
    return [("", _payload(COPILOT_ENV, child, "Bash", {"command": call["command"],
                                                       "description": "<description>"}))]


def _verdict(payload, wiki, guard_run):
    v = guard_verdict(guard_run(subst(payload, wiki), wiki))
    return v[0], norm(v[1], wiki) if v[1] is not None else None


def _verdicts(payloads, wiki, guard_run):
    return [_verdict(p, wiki, guard_run) for p in payloads]


def _first_refusal(verdicts):
    """The first verdict that isn't an allow, else the allow: one call's own
    (a wiki.py call's JSON allow keeps its reason), ("allow", None) for
    several."""
    return next((v for v in verdicts if v[0] != "allow"),
                verdicts[0] if len(verdicts) == 1 else ("allow", None))


def _params():
    out = []
    for n, call, want in SCENARIOS:
        for variant, payload in copilot_variants(call):
            cid = "guard-parity/" + n + ("-" + variant if variant else "")
            out.append(pytest.param(call, payload, want, id=cid))
    return out


@pytest.mark.parametrize("call,copilot,want", _params())
def test_parity(call, copilot, want, gw, guard_run):  # noqa: F811
    wiki = str(gw).replace("\\", "/")
    if call.get("wiki"):
        git(gw, "init", "-q")
    claude = _first_refusal(_verdicts(claude_calls(call), wiki, guard_run))
    pilot = _verdict(copilot, wiki, guard_run)
    assert claude[0] == want, claude
    assert pilot == claude


# --- the patch ---------------------------------------------------------------
# A section: ("add", path, lines), ("update", path, lines, move_to or None),
# ("delete", path). Lines are the added ones, without the "+".

def patch_text(sections):
    out = ["*** Begin Patch"]
    for s in sections:
        if s[0] == "add":
            out.append("*** Add File: " + s[1])
            out += ["+" + t for t in s[2]]
        elif s[0] == "update":
            out.append("*** Update File: " + s[1])
            if s[3]:
                out.append("*** Move to: " + s[3])
            out.append("@@")
            out += ["-old"] + ["+" + t for t in s[2]]
        else:
            out.append("*** Delete File: " + s[1])
    out.append("*** End Patch")
    return "\n".join(out) + "\n"


def patch_claude_calls(sections):
    """The Claude calls a patch's sections stand for, in patch order, one per
    target: a Write per added file, an Edit per updated file, a Write per
    Move target and per deleted file."""
    out = []
    for s in sections:
        if s[0] == "add":
            out.append(claude_calls(_w(s[1], "\n".join(s[2])))[0])
        elif s[0] == "update":
            out.append(claude_calls(_e(s[1], "\n".join(s[2])))[0])
            if s[3]:
                out.append(claude_calls(_w(s[3], "\n".join(s[2])))[0])
        else:
            out.append(claude_calls(_w(s[1], ""))[0])
    return out


def patch_payload(sections):
    return json.dumps(dict(COPILOT_ENV, tool_name="Edit", tool_input=patch_text(sections)))


PROTECTED = "is protected ("
IN_ROOT = "is inside the read-only source folder"

# id, sections, expected (decision, the part of the reason naming the check:
# protected_write's or roots_write's message). Exactly one refused target
# each, and no guard words.
PATCHES = [
    ("all-ordinary", [("add", W + "/wiki/a.md", ["alpha"]),
                      ("update", W + "/wiki/log.md", ["Patched."], None),
                      ("update", W + "/templates/entity.md", ["x"], W + "/templates/person.md"),
                      ("delete", W + "/wiki/old.md")], ("allow", None)),
    ("protected-among-ordinary", [("add", W + "/wiki/a.md", ["alpha"]),
                                  ("update", W + "/.claude/settings.json", ['{"x": 1}'], None),
                                  ("add", W + "/wiki/b.md", ["beta"])], ("deny", PROTECTED)),
    ("protected-add-last", [("add", W + "/wiki/a.md", ["alpha"]),
                            ("add", W + "/.git/hooks/post-commit", ["exit 0"])], ("deny", PROTECTED)),
    ("move-to-protected", [("update", W + "/wiki/a.md", ["x"], W + "/.git/hooks/pre-commit")],
     ("deny", PROTECTED)),
    ("delete-protected", [("add", W + "/wiki/a.md", ["alpha"]),
                          ("delete", W + "/.claude/settings.json")], ("deny", PROTECTED)),
    ("only-bad-root-delete", [("add", W + "/wiki/a.md", ["alpha"]),
                              ("delete", SCANS + "/old.pdf")], ("deny", IN_ROOT)),
    ("only-bad-root-add", [("add", "~/Pictures/Receipts/new.txt", ["x"]),
                           ("add", W + "/wiki/a.md", ["alpha"])], ("deny", IN_ROOT)),
]


@pytest.mark.parametrize("sections,want", [pytest.param(s, w, id="guard-parity/patch-" + n)
                                           for n, s, w in PATCHES])
def test_patch_parity(sections, want, gw, guard_run):  # noqa: F811
    wiki = str(gw).replace("\\", "/")
    claude = _verdicts(patch_claude_calls(sections), wiki, guard_run)
    refused = [v for v in claude if v[0] != "allow"]
    # The table's own rule: at most one refused target, and a deny is the
    # right check's.
    assert len(refused) == (0 if want[0] == "allow" else 1), claude
    pilot = _verdict(patch_payload(sections), wiki, guard_run)
    assert pilot[0] == want[0], pilot
    # Denied iff a Claude call is, with that call's reason.
    assert pilot == _first_refusal(claude)
    if want[1]:
        assert want[1] in pilot[1], pilot


@pytest.mark.checks("guard-parity/patch-guard-word-mixed")
def test_patch_guard_word_mixed(gw, guard_run):  # noqa: F811
    """The known stricter-only difference (module docstring): a patch adding a
    .md page that mentions a guard word and an ordinary .py file is denied by
    guard_words_write; the equivalent Claude Writes pass."""
    wiki = str(gw).replace("\\", "/")
    sections = [("add", W + "/wiki/a.md", [GUARD_WORD]), ("add", W + "/tools/b.py", ["print(1)"])]
    claude = _verdicts(patch_claude_calls(sections), wiki, guard_run)
    assert claude == [("allow", None), ("allow", None)]
    pilot = _verdict(patch_payload(sections), wiki, guard_run)
    assert pilot[0] == "deny" and "bookish-cli" in pilot[1], pilot
