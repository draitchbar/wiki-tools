"""A reader that is a local command, in a cloud session: `sources list`,
`show` and `due` report an access: tools instance whose `reader` items are
all shell rules (`Bash(...)`, `PowerShell(...)`) as not available there; one bound to connector
tools (`mcp__...`) only stays available (Check names what's missing). One
bound to both kinds is out too when a required operation ('info' here) has
only a shell item: no reader in this session (readers.py). Keyed on the items' form, never on a type: all the
instances here are of one type. Locally nothing changes. Every case runs
in-process, in both modes (docs/adr.md, 6); CLAUDE_CODE_REMOTE through the
launcher is test_connectors.py's boundary case."""

import pytest

from conftest import TESTS, cloud_on, copytree, git, write

SHELL = "Bash(bash ~/.claude/skills/example-drive/drive.sh *)"
PWSH = "PowerShell(example-drive *)"
MCP = "mcp__example_drive__"
OPS = ("changed since", "list folder", "info", "size", "download")
READERS = {
    "bashread": dict.fromkeys(OPS, SHELL),
    "pwshread": dict.fromkeys(OPS, PWSH),
    "connread": {op: MCP + op.replace(" ", "_") for op in OPS},
    "mixread": {op: (SHELL if op in ("info", "size") else MCP + op.replace(" ", "_")) for op in OPS},
}
LOCAL = ("bashread", "pwshread")
OUT = dict.fromkeys(LOCAL, "its reader is a local command; not in a cloud session") | {
    "mixread": "no reader in this session (claude-cloud): 'info' (required) has no reader item usable here"}


@pytest.fixture
def wiki(tmp_path):
    """A committed copy of guard-wiki with four proton-files instances, one
    per reader form, each last checked 2026-10-01 in the same commit; cloud
    sessions on (the cloud-session cases)."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "cw")
    git(w, "init", "-q")
    for k, reader in READERS.items():
        write(w / ".claude/sources/instances" / (k + ".md"),
              "---\nkey: %s\ntype: proton-files\nroots:\n  - /my-files/Projects/alpha\nstate:\n  - last_checked\n"
              "reader:\n%s---\n" % (k, "".join("  - %s: %s\n" % it for it in reader.items())))
    write(w / "raw/sync-log.md", "".join("last_checked_%s: 2026-10-01\n" % k for k in READERS))
    git(w, "add", "-A")
    git(w, "commit", "-qm", "init", date="2026-10-01T10:00:00")
    cloud_on(w)
    return w


def _run(cli, w, remote, *args):
    r = cli("sources", *args, cwd=w, env={"CLAUDE_CODE_REMOTE": "true"} if remote else None)
    return r.rc, r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


@pytest.mark.parametrize("remote", [False, True], ids=["sources/reader-form-local", "sources/reader-form-cloud"])
def test_reader_form(cli, wiki, remote):
    rc, o = _run(cli, wiki, remote, "list")
    assert rc == 0, o
    for k in READERS:
        avail = "no (%s)" % OUT[k] if remote and k in OUT else "yes"
        assert ("- %s: type proton-files (standard), valid, available here: %s, last checked: 2026-10-01\n"
                % (k, avail)) in o, o

    rc, o = _run(cli, wiki, remote, "due")
    assert rc == 0, o
    due, skipped = o.split("Not due:")[0], o.split("Skipped (need the user or another skill):")[1]
    for k in READERS:
        if remote and k in OUT:
            assert "- %s: %s\n" % (k, OUT[k]) in skipped and "- %s:" % k not in due, o
        else:
            assert "- %s: last checked 2026-10-01\n" % k in due and "- %s:" % k not in skipped, o

    for k in READERS:
        rc, o = _run(cli, wiki, remote, "show", k)
        if remote and k in OUT:
            assert (rc, o) == (1, "sources: source '%s' (type proton-files) isn't available in this "
                                  "session: %s.\n" % (k, OUT[k]))
            continue
        head = o.split("=====")[0]
        assert rc == 0 and head.startswith("Source %s: valid, available on " % k), o
        assert "this session: %s" % ("cloud" if remote else "local") in head and "Check needed" not in head, o
        assert "- info: %s; cloud: " % READERS[k]["info"] in head, o
