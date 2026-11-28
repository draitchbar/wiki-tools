"""The contract keys for a reader plugin (spike check 3 and 5,
docs/plans/teams-reader-plugin.md): `reader_interface`, the version of the
reader format a contract's reader plugin must be written for, and
`reader_plugin: required`, which makes a binding without a reader plugin a
Check needed line in `sources.sh show` (and a skip in `due`), never an
invalid instance. reader-check itself is in test_reader_check.py."""

import re

import pytest

import contract
import sourcelib
import sources
from conftest import PLUGIN, PLUGIN_BASH, TESTS, call_main, copytree, git, posix, write

REPO = TESTS.parent
READER = REPO / "plugins" / "teams-reader"
STD = PLUGIN / "sources"
INST = ".claude/sources/instances"
KEYS = re.compile(r"(reader_interface|reader_plugin):.*\n")
BOUND_WITHOUT = ("Check needed: %s takes a reader plugin (reader_plugin: required) and this instance is bound "
                 "without one: add 'reader_plugin' or %s.")


def _contract(tmp_path, base, *lines):
    """The standard contract `base` in a folder of its own name, without its
    reader plugin keys, then `lines` added before `platforms:`."""
    text = KEYS.sub("", (STD / base / "SOURCE.md").read_text(encoding="utf-8"))
    assert "\nplatforms:" in text
    text = text.replace("\nplatforms:", "".join("\n" + ln for ln in lines) + "\nplatforms:", 1)
    return posix(write(tmp_path / base / "SOURCE.md", text))


def _validate(f):
    return sourcelib.quietly(sourcelib.validate_contract, f)


# --- the keys in a contract --------------------------------------------------

@pytest.mark.parametrize("lines,want", [
    # Controls: the keys were ignored before they were read, so these passed already.
    pytest.param(["reader_interface: 1"], None, id="contract/reader-interface-1"),
    pytest.param(["reader_interface: 12"], None, id="contract/reader-interface-12"),
    pytest.param(["reader_interface: 1", "reader_plugin: required"], None, id="contract/reader-plugin-key-required"),
    *[pytest.param(["reader_interface: " + v], "reader_interface must be a positive integer",
                   id="contract/reader-interface-" + n)
      for n, v in (("0", "0"), ("01", "01"), ("minus", "-1"), ("decimal", "1.0"), ("word", "x"),
                   ("arabic-indic", "١"))],
    pytest.param(["reader_interface: 1", "reader_plugin: yes"], "reader_plugin must be 'required' or empty",
                 id="contract/reader-plugin-key-yes"),
    pytest.param(["reader_plugin: required"], "reader_plugin: required needs 'reader_interface'",
                 id="contract/reader-plugin-key-no-interface"),
])
def test_contract_keys(lines, want, tmp_path):
    ok, errs = _validate(_contract(tmp_path, "ms-teams", *lines))
    if want is None:
        assert ok, errs
    else:
        assert not ok and any(e.endswith(": " + want) for e in errs), errs


@pytest.mark.parametrize("lines", [
    pytest.param(["reader_interface: 1"], id="contract/reader-interface-filesystem"),
    pytest.param(["reader_plugin: required"], id="contract/reader-plugin-key-filesystem"),
])
def test_keys_only_for_tools(lines, tmp_path):
    """A reader plugin reads for a tool-neutral type only."""
    ok, errs = _validate(_contract(tmp_path, "local-folder", *lines))
    assert not ok, errs
    assert any(e.endswith(": only access: tools takes a reader plugin ('reader_interface', 'reader_plugin')")
               for e in errs), errs


LOOKS = "'%s' looks like %s; write it as '%s: <value>' at the start of the line"


@pytest.mark.parametrize("lines,want", [
    pytest.param(["reader_interface: 1", "reader_interface: 2"], ["reader_interface is given more than once"],
                 id="contract/reader-interface-twice"),
    pytest.param(["reader_interface: 1", "reader_plugin: required", "reader_plugin: required"],
                 ["reader_plugin is given more than once"], id="contract/reader-plugin-key-twice"),
    pytest.param([" reader_interface: 2", "reader_interface: 1"],
                 [LOOKS % (" reader_interface: 2", "reader_interface", "reader_interface"),
                  "reader_interface is given more than once"], id="contract/reader-interface-indented"),
    pytest.param(["Reader_Interface: 0", "reader_interface: 1"],
                 [LOOKS % ("Reader_Interface: 0", "reader_interface", "reader_interface"),
                  "reader_interface is given more than once"], id="contract/reader-interface-case"),
    pytest.param(["reader_interface : x"],
                 [LOOKS % ("reader_interface : x", "reader_interface", "reader_interface")],
                 id="contract/reader-interface-space"),
    pytest.param(["reader_interface: 1", "Reader_Plugin: yes"],
                 [LOOKS % ("Reader_Plugin: yes", "reader_plugin", "reader_plugin")],
                 id="contract/reader-plugin-key-case"),
    pytest.param(["reader_interface: 1 "], ["reader_interface must be a positive integer"],
                 id="contract/reader-interface-nbsp"),
])
def test_contract_keys_strict(lines, want, tmp_path):
    """A wiki-local contract's reader plugin keys are read strictly: only
    the exact key at a line's start, once."""
    text = KEYS.sub("", (STD / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8"))
    text = text.replace("type: ms-teams\n", "type: teamsy\n", 1)
    text = text.replace("\nplatforms:", "".join("\n" + ln for ln in lines) + "\nplatforms:", 1)
    f = posix(write(tmp_path / "w" / ".claude/sources/types/teamsy/SOURCE.md", text))
    ok, errs = _validate(f)
    assert not ok and [e[len(f) + 2:] for e in errs if e.startswith(f + ": ")] == want, errs


@pytest.mark.checks("contract/ms-teams-reader-keys")
def test_standard_contracts():
    """ms-teams takes a reader plugin of interface 1; no other standard type
    takes one yet."""
    for d in sorted(p for p in STD.iterdir() if (p / "SOURCE.md").is_file()):
        f = posix(d / "SOURCE.md")
        fm = contract.fm(f)
        assert _validate(f)[0], d.name
        if d.name == "ms-teams":
            assert contract.field(f, "reader_interface") == "1"
            assert contract.field(f, "reader_plugin") == "required"
        else:
            assert not any(KEYS.match(ln + "\n") for ln in fm), d.name


@pytest.mark.checks("reader-plugin/interface-matches")
def test_reader_md_matches():
    """The repo's reader plugin is written for the interface its type's
    contract expects, and serves a type that requires a reader plugin."""
    r = posix(READER / "READER.md")
    c = posix(STD / contract.field(r, "serves") / "SOURCE.md")
    assert contract.field(c, "reader_plugin") == "required"
    assert contract.field(r, "interface") == contract.field(c, "reader_interface") != ""


# --- show and due ----------------------------------------------------------------

def _wiki(tmp_path):
    sw = copytree(TESTS / "guard-wiki", tmp_path / "sw")
    git(sw, "init", "-q")
    write(sw / "CLAUDE.md", "# W\n")
    return sw


def _run(sw, pydata, *args, remote=False):
    env = {"CLAUDE_PLUGIN_DATA": pydata}
    if remote:
        env["CLAUDE_CODE_REMOTE"] = "true"
    return call_main(sources.main, ["--plugin", PLUGIN_BASH] + list(args), cwd=sw, env=env)


def _status(r):
    """show's status lines, before the instance file and the contract."""
    assert r.rc == 0, r
    return r.out.decode("utf-8", "surrogateescape").split("\n=====")[0]


def _add_line(f, line):
    text = f.read_text(encoding="utf-8")
    assert "\nstate:" in text
    write(f, text.replace("\nstate:", "\n%s\nstate:" % line, 1))


@pytest.mark.checks("sources/show-bound-without-plugin")
def test_show_bound_without_plugin(tmp_path, pydata):
    """guard-wiki's teams is bound as before the reader plugin: still valid,
    with the Check needed line (locally and in a cloud session)."""
    sw = _wiki(tmp_path)
    o = _status(_run(sw, pydata, "show", "teams"))
    assert o.startswith("Source teams: valid"), o
    assert BOUND_WITHOUT % ("ms-teams", "rebind with /wiki:bind-reader teams") in o.split("\n"), o
    o = _status(_run(sw, pydata, "show", "teams", remote=True))
    assert BOUND_WITHOUT % ("ms-teams", "rebind in a local session") in o.split("\n"), o
    assert "/wiki:bind-reader" not in o, o


@pytest.mark.checks("sources/show-with-plugin-quiet")
def test_show_with_plugin_quiet(tmp_path, pydata):
    """Control: with reader_plugin, no Check needed line."""
    sw = _wiki(tmp_path)
    _add_line(sw / INST / "teams.md", "reader_plugin: teams-reader")
    o = _status(_run(sw, pydata, "show", "teams"))
    assert o.startswith("Source teams: valid") and "Check needed" not in o, o


@pytest.mark.checks("sources/show-unbound-only-unbound-line")
def test_show_unbound(tmp_path, pydata):
    """Control: an unbound instance of the type gets only the unbound line."""
    sw = _wiki(tmp_path)
    write(sw / INST / "t2.md", "---\nkey: t2\ntype: ms-teams\nchats:\n  - Chat | 19:x@thread.v2\nstate:\n"
          "  - last_checked\n  - cursor\n---\n")
    o = _status(_run(sw, pydata, "show", "t2"))
    lines = [ln for ln in o.split("\n") if ln.startswith("Check needed")]
    assert len(lines) == 1 and "has no reader binding yet" in lines[0], o
    assert "reader plugin" not in o, o


def _committed(sw, *keys):
    write(sw / "raw/sync-log.md", "".join("last_checked_%s: 2026-10-01\n" % k for k in keys))
    git(sw, "add", "-A")
    git(sw, "commit", "-qm", "init")


def _due_lines(r):
    assert r.rc == 0, r
    o = r.out.decode("utf-8", "surrogateescape")
    due = o.split("Due for ingest", 1)[1].split("\nNot due:", 1)[0]
    skipped = o.split("\nSkipped (need the user or another skill):\n", 1)[1]
    return due, skipped


@pytest.mark.checks("sources/due-bound-without-plugin")
def test_due_bound_without_plugin(tmp_path, pydata):
    """due skips a binding without its reader plugin as Check needed; with
    the line it is due again."""
    sw = _wiki(tmp_path)
    _committed(sw, "teams", "gmail")
    due, skipped = _due_lines(_run(sw, pydata, "due"))
    assert "- teams: Check needed (/wiki:ingest teams)\n" in skipped and "- teams:" not in due, (due, skipped)
    assert "- gmail: last checked 2026-10-01" in due, due
    sw2 = _wiki(tmp_path / "2")
    _add_line(sw2 / INST / "teams.md", "reader_plugin: teams-reader")
    _committed(sw2, "teams")
    due, skipped = _due_lines(_run(sw2, pydata, "due"))
    assert "- teams: last checked 2026-10-01" in due and "- teams:" not in skipped, (due, skipped)


@pytest.mark.checks("sources/generic-local-type")
def test_generic_local_type(tmp_path, pydata):
    """The rule is the contract's key, not the type: a wiki-local type that
    requires a reader plugin gets the same line."""
    sw = _wiki(tmp_path)
    text = KEYS.sub("", (STD / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8"))
    text = text.replace("type: ms-teams\n", "type: teamsy\n", 1)
    write(sw / ".claude/sources/types/teamsy/SOURCE.md",
          text.replace("\nplatforms:", "\nreader_interface: 3\nreader_plugin: required\nplatforms:", 1))
    inst = (sw / INST / "teams.md").read_text(encoding="utf-8")
    write(sw / INST / "ty.md", inst.replace("key: teams\ntype: ms-teams\n", "key: ty\ntype: teamsy\n", 1))
    o = _status(_run(sw, pydata, "show", "ty"))
    assert o.startswith("Source ty: valid"), o
    assert BOUND_WITHOUT % ("teamsy", "rebind with /wiki:bind-reader ty") in o.split("\n"), o


@pytest.mark.checks("sources/gmail-quiet")
def test_gmail_quiet(tmp_path, pydata):
    """Control: a bound instance of a type that takes no reader plugin."""
    o = _status(_run(_wiki(tmp_path), pydata, "show", "gmail"))
    assert o.startswith("Source gmail: valid") and "reader plugin" not in o and "Check needed" not in o, o
