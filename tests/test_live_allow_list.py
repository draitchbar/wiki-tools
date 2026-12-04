"""tests/live/allow-list.py: the gate that keeps the live driver's
real-connector runs to reads named in advance (tests/live/README.md).
Every case in-process; paths and ids are made up."""

import importlib.util
import io
import json

import pytest

from conftest import TESTS

_spec = importlib.util.spec_from_file_location("allow_list", TESTS / "live" / "allow-list.py")
assert _spec and _spec.loader
allow_list = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(allow_list)

RULES = {"entityUrls": [r"/me/joinedTeams(\?.*)?", r"/teams/[^/]+/channels(\?.*)?"]}


def event(args):
    return {"tool_name": "workiq-fetch", "tool_input": args}


@pytest.mark.parametrize(("args", "want"), [
    ({"entityUrls": ["/me/joinedTeams"]}, "ALLOW"),
    ({"entityUrls": ["/me/joinedTeams?$select=id", "/teams/t1/channels"]}, "ALLOW"),
    ({"entityUrls": json.dumps(["/teams/t1/channels"])}, "ALLOW"),
    ({"entityUrls": "/me/joinedTeams", "other": "unchecked"}, "ALLOW"),
    ({"entityUrls": ["/me/joinedTeamsX"]}, "DENY"),
    ({"entityUrls": ["https://graph.example.com/teams/t1/channels"]}, "DENY"),
    ({"entityUrls": ["/me/joinedTeams", "/me/messages"]}, "DENY"),
    ({"entityUrls": ["/teams/../me/channels"]}, "DENY"),
    ({"entityUrls": ["/teams/%2E%2e/channels"]}, "DENY"),
    ({"entityUrls": [["/me/joinedTeams"]]}, "DENY"),
    ({"entityUrls": [7]}, "DENY"),
    ({"entityUrls": []}, "DENY"),
    ({"other": "x"}, "DENY"),
])
def test_check(args, want):
    assert allow_list.check(RULES, event(args)).split(":")[0] == want


def test_copilot_tool_args_string():
    ev = {"toolName": "workiq/fetch", "toolArgs": json.dumps({"entityUrls": ["/me/joinedTeams"]})}
    assert allow_list.check(RULES, ev) == "ALLOW"


@pytest.mark.parametrize("ev", [
    {"tool_input": "not json"},
    {"tool_input": None},
    "not an object",
])
def test_bad_input_denies(ev):
    assert allow_list.check(RULES, ev).startswith("DENY")


def test_empty_rules_deny():
    assert allow_list.check({}, event({"entityUrls": ["/me/joinedTeams"]})).startswith("DENY")


def test_main(tmp_path, monkeypatch, capsys):
    rules = tmp_path / "list"
    rules.write_text("# comment\n\nentityUrls /me/joinedTeams\n", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["allow-list.py", str(rules)])
    for stdin, want in ((json.dumps(event({"entityUrls": ["/me/joinedTeams"]})), "ALLOW"), ("{bad", "DENY")):
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        assert allow_list.main() == 0
        assert capsys.readouterr().out.startswith(want)
