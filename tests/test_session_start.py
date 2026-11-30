"""session_start.py, the SessionStart context hooks (`wiki.py hook
session-start <part>`), in-process (docs/adr.md, 6): the schema parts
byte for byte as schema.sh printed them (fixtures recorded from schema.sh
before the port, on copies of the schema files of that day, so a schema
edit doesn't touch them), the real schema, the size budget, the status
part and usage errors. The process boundary: the schema.sh shim."""

import os
import sys

import pytest
import session_start
import sync_status
import wiki

from conftest import PLUGIN, PLUGIN_P, SCRIPTS_P, TESTS, call_main, git, posix, write

FIX = TESTS / "fixtures" / "session-start"
# The root the fixtures were recorded with (WIKI_SCHEMA_ROOT).
FIX_ROOT = "/opt/wiki-tools/plugins/wiki"
# edge.out's input, written by the test (the repo keeps LF only): CRLF and
# a lone CR, the variable twice on a line, near misses, non-ASCII, the
# characters sed's replacement would read, no final newline.
EDGE = (b"line one\r\n${CLAUDE_PLUGIN_ROOT}/a ${CLAUDE_PLUGIN_ROOT}/b\r\nlone\rcr\n"
        b"$CLAUDE_PLUGIN_ROOT ${CLAUDE_PLUGIN_ROOT ${claude_plugin_root} $${CLAUDE_PLUGIN_ROOT}}\n"
        b"\xc3\xa6\xc3\xb8\xc3\xa5 & # \\n \\1\nno final newline")
EDGE_ROOT = "/srv/wiki tools/pl\u00fcgin/wiki"
PARTS = ("wiki-conventions", "wiki-layout")


def hook(*args, env=None, cwd=None):
    return call_main(wiki.main, ["hook", "session-start"] + list(args), cwd=cwd, env=env)


@pytest.mark.parametrize("part", [pytest.param(p, id="session-start/as-schema-sh-" + p) for p in PARTS])
def test_as_schema_sh(part, monkeypatch):
    """Byte for byte schema.sh's output on the same files."""
    monkeypatch.setattr(session_start, "PLUGIN", posix(FIX))
    r = hook(part, env={"WIKI_SCHEMA_ROOT": FIX_ROOT})
    assert (r.rc, r.err) == (0, b"")
    assert r.out == (FIX / (part + ".out")).read_bytes()


@pytest.mark.checks("session-start/as-schema-sh-edge")
def test_as_schema_sh_edge(monkeypatch, tmp_path):
    write(tmp_path / "schema" / "wiki-layout.md", EDGE)
    monkeypatch.setattr(session_start, "PLUGIN", posix(tmp_path))
    r = hook("wiki-layout", env={"WIKI_SCHEMA_ROOT": EDGE_ROOT})
    assert (r.rc, r.err) == (0, b"")
    assert r.out == (FIX / "edge.out").read_bytes()


@pytest.mark.checks("session-start/root-literal")
def test_root_literal(monkeypatch, tmp_path):
    """The root goes in literally: characters sed's replacement read as
    special (&, the # delimiter, \\1) in schema.sh are plain text now (a
    fix: schema.sh garbled such a root)."""
    write(tmp_path / "schema" / "wiki-layout.md", b"run ${CLAUDE_PLUGIN_ROOT}/scripts/x.sh\n")
    monkeypatch.setattr(session_start, "PLUGIN", posix(tmp_path))
    r = hook("wiki-layout", env={"WIKI_SCHEMA_ROOT": "C:/a&b#c\\1"})
    assert (r.rc, r.err) == (0, b"")
    assert r.out.endswith(b"\n\nrun C:/a&b#c\\1/scripts/x.sh\n")


@pytest.mark.checks("schema/conventions", "schema/layout", "schema/root-filled")
def test_schema():
    """The real schema, the plugin folder filled in (an empty
    WIKI_SCHEMA_ROOT counts as unset, as in schema.sh)."""
    assert b"Ask for context, don't guess" in hook("wiki-conventions").out
    out = hook("wiki-layout").out
    assert b"Data model" in out and b"${CLAUDE_PLUGIN_ROOT}" not in out and b"\r" not in out
    assert (PLUGIN_P + "/scripts/").encode() in out
    assert hook("wiki-layout", env={"WIKI_SCHEMA_ROOT": ""}).out == out


@pytest.mark.checks("session-start/parts-are-schema-files")
def test_parts_are_schema_files():
    """Every schema file is a part, and nothing else."""
    assert sorted(session_start.SCHEMA_PARTS) == sorted(p.stem for p in (PLUGIN / "schema").glob("*.md"))


# Each under the 10,000-character cap on hook context with room to spare,
# even with a long install path (a Windows plugin cache).
@pytest.mark.parametrize("part", [pytest.param(p, id="schema/%s-under-9000-bytes" % p) for p in PARTS])
def test_schema_size(part):
    long = "C:/Users/firstname.lastname/.claude/plugins/cache/wiki-tools/wiki/1.0.0"
    r = hook(part, env={"WIKI_SCHEMA_ROOT": long})
    assert r.rc == 0 and long.encode() in r.out
    assert len(r.out) <= 9000


@pytest.mark.checks("session-start/status")
def test_status(monkeypatch):
    """status is sync_status.main([]): its output and exit code."""
    seen = []

    def fake(argv):
        seen.append(argv)
        sys.stdout.buffer.write(b"status out\n")
        return 0
    monkeypatch.setattr(sync_status, "main", fake)
    r = hook("status")
    assert (r.rc, r.out, r.err, seen) == (0, b"status out\n", b"", [[]])


@pytest.mark.checks("session-start/status-wiki")
def test_status_wiki(tmp_path):
    """status in a wiki, as sync-status prints it."""
    git(tmp_path, "init", "-q", "w")
    write(tmp_path / "w" / "raw" / "sync-log.md", "# Sync log\n\nlast_checked_notes: never\n")
    want = call_main(wiki.main, ["sync-status"], cwd=tmp_path / "w")
    r = hook("status", cwd=tmp_path / "w")
    assert r.rc == 0 and b"- notes: never checked" in r.out
    assert (r.out, r.err) == (want.out, want.err)


@pytest.mark.parametrize("args", [
    pytest.param([], id="session-start/usage-bare"),
    pytest.param(["../README"], id="schema/refuse-other-name"),
    pytest.param(["nosuch"], id="session-start/usage-unknown"),
    pytest.param(["wiki-layout", "x"], id="session-start/usage-extra"),
    pytest.param(["status", "x"], id="session-start/usage-status-extra"),
])
def test_usage(args):
    r = hook(*args)
    assert (r.rc, r.out) == (2, b"")
    assert r.err == b"wiki: usage: wiki.py hook session-start wiki-conventions|wiki-layout|status\n"


# --- the schema.sh shim, at the process boundary ----------------------------

@pytest.mark.parametrize("part", [pytest.param(p, id="schema/shim-" + p) for p in PARTS])
def test_shim(part, run):
    """bash schema.sh <part> prints what the hook prints in-process."""
    r = run(["bash", SCRIPTS_P + "/schema.sh", part])
    assert (r.rc, r.err) == (0, b"")
    assert r.out == hook(part).out


@pytest.mark.checks("schema/shim-refuse-other-name")
def test_shim_refuse(run):
    r = run(["bash", SCRIPTS_P + "/schema.sh", "../README"])
    assert (r.rc, r.out, r.err) == (1, b"", b"schema: usage: schema.sh wiki-conventions|wiki-layout\n")


@pytest.mark.checks("schema/shim-no-python")
def test_shim_no_python(run, tmp_path):
    for c in ("python", "python3", "py"):
        write(tmp_path / "bin" / c, "#!/bin/sh\nexit 1\n").chmod(0o755)
    env = {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "data"), "CLAUDE_CONFIG_DIR": posix(tmp_path / "cfg"),
           "PATH": str(tmp_path / "bin") + os.pathsep + os.environ.get("PATH", "")}
    r = run(["bash", SCRIPTS_P + "/schema.sh", "wiki-layout"], env=env)
    assert r.rc == 1 and r.out == b"" and r.err.startswith(b"schema: no Python 3.11 or later found")
