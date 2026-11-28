"""Moving a bound ms-teams instance to a reader plugin
(docs/plans/teams-reader-plugin.md, Migration): adding `reader_plugin:
teams-reader` to an instance that was bound before changes nothing but the
Check needed line. Regression pins, not fail-first:
the base already behaves this way. Every case runs in-process in both modes
(docs/adr.md, 6). The check-settings pin is in test_sources.py."""

import pytest

import contract
import file_snapshot
import sourcelib
from conftest import PLUGIN, TESTS, call_main, copytree, git, posix, write
from test_reader_check import fake_reader

BOUND = "Check needed: ms-teams takes a reader plugin (reader_plugin: required) and this instance is bound without one"
CHANGED = "Check needed: the instance file changed (2026-10-04) since the last ingest (2026-10-03)."
TEAMS_CONTRACT = posix(PLUGIN / "sources/ms-teams/SOURCE.md")


@pytest.fixture
def wiki(tmp_path):
    w = copytree(TESTS / "guard-wiki", tmp_path / "mw")
    git(w, "init", "-q")
    write(w / "raw/sync-log.md", "last_checked_teams: 2026-10-01\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "init", date="2026-10-01T10:00:00")
    return w


def instance(w):
    return w / ".claude/sources/instances/teams.md"


def add_line(w):
    text = instance(w).read_text(encoding="utf-8")
    assert "\nstate:" in text
    write(instance(w), text.replace("\nstate:", "\nreader_plugin: teams-reader\nstate:", 1))


def commit(w, date, msg):
    git(w, "add", "-A")
    git(w, "commit", "-qm", msg, date=date)


def needed(out):
    """The Check needed lines (the contract text shown below them names the phrase too)."""
    return [ln for ln in out.split("\n") if ln.startswith("Check needed")]


def run(cli, w, *args):
    r = cli("sources", *args, cwd=w)
    return r.rc, r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


@pytest.mark.checks("migration/show-sequence")
def test_show_sequence(cli, wiki, tmp_path, monkeypatch):
    # The reader plugin the line names, installed (a fake: show and due check it).
    fake_reader(monkeypatch, tmp_path)
    log = wiki / "raw/sync-log.md"
    write(log, "last_checked_teams: 2026-10-03\ncursor_teams: 2026-10-03T08:00:00Z\n\n"
               "## History\n| Date | Source | What |\n|---|---|---|\n| 2026-10-03 | teams | 4 messages |\n")
    commit(wiki, "2026-10-03T09:00:00", "Ingest teams")
    out = run(cli, wiki, "show", "teams")[1]
    assert [ln.split(":")[0] for ln in needed(out)] == ["Check needed"] and BOUND in needed(out)[0]
    assert "the instance file changed" not in out

    add_line(wiki)
    commit(wiki, "2026-10-04T10:00:00", "Name the reader plugin")
    out = run(cli, wiki, "show", "teams")[1]
    assert BOUND not in out
    assert [ln for ln in out.split("\n") if ln.startswith("Check needed")] == [CHANGED]

    write(log, log.read_text().replace("last_checked_teams: 2026-10-03", "last_checked_teams: 2026-10-05")
          + "| 2026-10-05 | teams | nothing new |\n")
    commit(wiki, "2026-10-05T10:00:00", "Ingest teams again")
    assert needed(run(cli, wiki, "show", "teams")[1]) == []
    rc, out = run(cli, wiki, "due")
    assert rc == 0
    assert "- teams: last checked 2026-10-05\n" in out.split("Not due:")[0]


@pytest.mark.checks("migration/binding-unchanged")
def test_binding_unchanged(wiki):
    f = posix(instance(wiki))

    def binding():
        contract._cache.clear()  # the file is read once per path
        return ([contract.list_(f, k) for k in ("reader", "reader_deny", "reader_allow")],
                sourcelib.reader_errors(f, TEAMS_CONTRACT))
    before = binding()
    assert before[0][0] and before[0][1] and before[1] == []
    add_line(wiki)
    contract._cache.clear()
    assert sourcelib.reader_plugin(f) == "teams-reader"
    assert binding() == before


@pytest.mark.checks("migration/snapshot-unchanged")
def test_snapshot_unchanged(wiki, tmp_path):
    home = tmp_path / "home"
    write(home / ".cache/wiki-sources/mw/teams/walk.tsv",
          "file:///b!drive/1\tTeam files/a.pdf\t10\nfile:///b!drive/2\tTeam files/b.md\t5\n")

    def compare():
        r = call_main(file_snapshot.main, ["teams", "compare"], cwd=wiki, env={"HOME": posix(home)})
        return r.rc, r.out, r.err
    before = compare()
    assert before[0] == 0 and b"new\tTeam files/a.pdf\t10" in before[1]
    add_line(wiki)
    assert compare() == before
