"""`wiki.py sync-status` (formerly the sync-status section of
run-tests.sh): in-process for the report, in both modes; the
plugin-working-tree note end to end, in the call form on copies of the
scripts (the note is about the folder the script runs from), and the tests
marked boundary also through the call form, in both modes (docs/adr.md,
6). What the command prints with a report, its `raw:` line and its open
questions each have a case through the command; the other cases call the
function that decides them (report, raw_unchanged, questions_line)."""

import datetime
import shutil
import sys

import contract
import pagelib
import pytest
import sync_status

from conftest import SCRIPTS, TESTS, git, posix, reset_modules, write

ENV = {"CLAUDE_PROJECT_DIR": ""}
SS_FILES = ("wiki.py", "sync_status.py", "sourcelib.py", "contract.py", "wiki_settings.py")  # sourcelib imports wiki_settings


def text(r):
    return r.merged.decode("utf-8", errors="surrogateescape")


def report(w):
    """sync_status.report for the wiki at w, today ("" for none)."""
    reset_modules()  # the contracts read before
    return sync_status.report(posix(w), contract.PLUGIN, datetime.date.today()) or ""


@pytest.fixture(scope="module")
def ss(tmp_path_factory, cli):
    """The wiki the old section built step by step, and the output after each step."""
    t = tmp_path_factory.mktemp("ss")
    w = t / "ss"
    git(t, "init", "-q", "ss")
    write(w / "raw/sync-log.md", "last_checked_gmail: never\nlast_checked_proton: 2026-10-01\nlast_checked_web: soon\n")
    out = {"plain": text(cli("sync-status", cwd=w, env=ENV))}
    inst = w / ".claude/sources/instances"
    write(inst / "scans.md", "---\nkey: scans\ntype: local-folder\nroots:\n  - /x\n---\n")
    out["instances"] = report(w)
    # A research instance (mode: research) is left out, line or no line.
    write(inst / "code.md", "---\nkey: code\ntype: codebase\nroots:\n  - /x\n---\n")
    write(inst / "repo.md", "---\nkey: repo\ntype: codebase\nroots:\n  - /y\n---\n")
    log = w / "raw/sync-log.md"
    write(log, log.read_bytes() + b"last_checked_code: 2026-01-01\n")
    out["research"] = report(w)
    return t, w, out


@pytest.mark.parametrize("step,want", [
    pytest.param("plain", "- gmail: never checked", id="sync-status/never"),
    pytest.param("plain", "- proton: last checked 2026-10-01", id="sync-status/date-still-works"),
    pytest.param("plain", "- web: unreadable date 'soon'", id="sync-status/unreadable"),
    pytest.param("instances", "- scans: no last_checked_scans line yet", id="sync-status/instance-without-line"),
    pytest.param("instances", "- gmail: never checked (manual key: enters via raw/ or user statements)",
                 id="sync-status/manual-never"),
    pytest.param("instances", "days ago) (manual key", id="sync-status/manual-dated"),
])
def test_report(step, want, ss):
    assert want in ss[2][step]


@pytest.mark.checks("sync-status/research-skipped")
def test_research_skipped(ss):
    out = ss[2]["research"]
    assert "- code:" not in out and "- repo:" not in out and "- scans:" in out


# The plugin running from a git working tree: a note only when it has
# uncommitted plugin changes (the plugin cache is no git repo: no note).
@pytest.mark.checks("sync-status/plugin-clean", "sync-status/plugin-dirty", "sync-status/plugin-cache")
def test_plugin_note(ss, run):
    t, w, _ = ss
    pt = t / "pt" / "plugins" / "wiki" / "scripts"
    pt.mkdir(parents=True)
    for f in SS_FILES:
        shutil.copy(SCRIPTS / f, pt / f)
    write(t / "pt/.gitignore", "__pycache__/\n")  # as wiki-tools' own
    git(t / "pt", "init", "-q")
    git(t / "pt", "add", "-A")
    git(t / "pt", "commit", "-qm", "init")

    def note(script, env=None):
        r = run([sys.executable, "-I", "-S", "-X", "utf8", posix(script), "sync-status"], cwd=w,
                env=dict(ENV, **(env or {})), merged=True)
        return text(r)

    o = note(pt / "wiki.py")
    assert "runs from the working tree" not in o and "Wiki sync status" in o
    write(pt / "sourcelib.py", (pt / "sourcelib.py").read_bytes() + b"\n")
    o = note(pt / "wiki.py")
    assert o.index("runs from the working tree") < o.index("sourcelib.py") < o.index("Wiki sync status")
    pc = t / "pc" / "scripts"
    pc.mkdir(parents=True)
    for f in SS_FILES:
        shutil.copy(SCRIPTS / f, pc / f)
    assert "runs from the working tree" not in note(pc / "wiki.py", {"GIT_CEILING_DIRECTORIES": posix(t)})


# Dates are real YYYY-MM-DD dates, counted in
# calendar days; a last line without a newline isn't read (as bash's
# `while read`); a CR line ending is dropped; a local research type is left out.
@pytest.fixture(scope="module")
def ss2(tmp_path_factory):
    w = tmp_path_factory.mktemp("ss2")
    d3 = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    write(w / "raw/sync-log.md", "last_checked_three: %s\r\nlast_checked_short: 2026-1-1\nlast_checked_empty:\n"
          "last_checked_word: yesterday\nlast_checked_notes: 2026-01-01\nlast_checked_tail: never" % d3)
    write(w / ".claude/sources/types/notes/SOURCE.md", "---\ntype: notes\nmode: research\n---\n")
    write(w / ".claude/sources/instances/notes.md", "---\nkey: notes\ntype: notes\n---\n")
    return w, d3, report(w)


@pytest.mark.checks("sync-status/calendar-days-crlf")
def test_calendar_days(ss2):
    _, d3, out = ss2
    assert "- three: last checked %s (3 days ago) (manual key" % d3 in out


@pytest.mark.checks("sync-status/strict-date")
def test_strict_date(ss2):
    for v in ("short: unreadable date '2026-1-1'", "empty: unreadable date ''",
              "word: unreadable date 'yesterday'"):
        assert "- " + v in ss2[2], v


@pytest.mark.checks("sync-status/unterminated-and-local-research")
def test_unterminated(ss2):
    out = ss2[2]
    assert "- tail" not in out and "- notes" not in out



# The raw line says "nothing new in raw/" when git shows no change under
# raw/ since last_checked_raw but raw/sync-log.md: committed that day or
# later, staged, modified, untracked, or ignored and modified or created
# since that day. raw_unchanged decides; the first two steps go through the
# command (their output, else True or False).
@pytest.fixture(scope="module")
def ss_raw(tmp_path_factory, cli):
    t = tmp_path_factory.mktemp("ssraw")
    w = t / "w"
    git(t, "init", "-q", "w")
    log = w / "raw/sync-log.md"

    def status():
        return text(cli("sync-status", cwd=w, env=ENV))

    def unchanged(day):
        return sync_status.raw_unchanged(posix(w), datetime.date.fromisoformat(day))

    write(w / "raw/old.md", "old\n")
    write(log, "last_checked_raw: 2026-10-18\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "old", date="2026-10-01T12:00:00")
    write(log, "last_checked_raw: 2026-10-18\nlast_checked_gmail: 2026-10-18\n")
    git(w, "commit", "-qam", "sync-log only", date="2026-10-20T12:00:00")
    write(w / "notes.md", "outside raw/\n")
    out = {"quiet": status()}
    write(w / "raw/new.md", "new\n")
    out["untracked"] = status()
    git(w, "add", "-A")
    out["staged"] = unchanged("2026-10-18")
    git(w, "commit", "-qm", "new", date="2026-10-20T12:00:00")
    out["committed"] = unchanged("2026-10-18")
    write(log, "last_checked_raw: 2026-10-20\n")
    out["same-day"] = "nothing new in raw/" in status()
    out["before"] = unchanged("2026-10-21")
    # raw/state/ is script-written state, not a new download: untracked,
    # modified, and committed on a day after the check, it is not new.
    write(w / "raw/state/x.tsv", "a\t1\n")
    out["state-untracked"] = unchanged("2026-10-21")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "state", date="2026-10-22T12:00:00")
    write(w / "raw/state/x.tsv", "a\t2\n")
    out["state-modified"] = unchanged("2026-10-21")
    git(w, "commit", "-qam", "state again", date="2026-10-23T12:00:00")
    out["state-committed"] = unchanged("2026-10-21")
    write(w / ".gitignore", "*.pdf\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "ignore", date="2026-10-01T12:00:00")
    write(w / "raw/scan.pdf", "pdf\n")
    out["ignored"] = unchanged("2026-10-21")
    # An ignored file older than the check day (its times are now, so the
    # check day is tomorrow) is not new: raw/ PDFs are ignored in wikis.
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    out["ignored-old"] = unchanged(tomorrow)
    write(w / "raw/scans/a.pdf", "pdf\n")
    out["ignored-dir-old"] = unchanged(tomorrow)
    (w / "raw/scan.pdf").unlink()
    out["ignored-dir"] = unchanged("2026-10-21")
    (w / "raw/scans/a.pdf").unlink()
    write(w / "raw/old.md", "changed\n")
    out["modified"] = unchanged("2026-10-21")
    write(log, "last_checked_raw: never\n")
    out["never"] = report(w)
    return out


@pytest.mark.parametrize("step,quiet", [
    pytest.param("quiet", True, id="sync-status/raw-sync-log-only"),
    pytest.param("untracked", False, id="sync-status/raw-untracked"),
])
def test_raw_nothing_new(step, quiet, ss_raw):
    """The line, through the command."""
    lines = ss_raw[step].split("\n")
    raw = [ln for ln in lines if ln.startswith("- raw: last checked ")]
    assert len(raw) == 1 and raw[0].endswith(", nothing new in raw/") == quiet
    assert not any("nothing new" in ln for ln in lines if not ln.startswith("- raw:"))


@pytest.mark.parametrize("step,quiet", [
    pytest.param("staged", False, id="sync-status/raw-staged"),
    pytest.param("committed", False, id="sync-status/raw-committed"),
    pytest.param("same-day", False, id="sync-status/raw-committed-same-day"),
    pytest.param("before", True, id="sync-status/raw-committed-before"),
    pytest.param("state-untracked", True, id="sync-status/raw-state-untracked"),
    pytest.param("state-modified", True, id="sync-status/raw-state-modified"),
    pytest.param("state-committed", True, id="sync-status/raw-state-committed"),
    pytest.param("ignored", False, id="sync-status/raw-ignored"),
    pytest.param("ignored-old", True, id="sync-status/raw-ignored-old"),
    pytest.param("ignored-dir-old", True, id="sync-status/raw-ignored-dir-old"),
    pytest.param("ignored-dir", False, id="sync-status/raw-ignored-dir"),
    pytest.param("modified", False, id="sync-status/raw-modified"),
])
def test_raw_unchanged(step, quiet, ss_raw):
    assert ss_raw[step] is quiet


@pytest.mark.checks("sync-status/raw-never")
def test_raw_never(ss_raw):
    assert "- raw: never checked" in ss_raw["never"] and "nothing new" not in ss_raw["never"]


# --- open questions (open-questions.md) ------------------------------------

def _questions(tmp_path, questions):
    write(tmp_path / "open-questions.md", questions)
    return sync_status.questions_line(posix(tmp_path), datetime.date.today())


@pytest.mark.checks("sync-status/questions-none")
def test_questions_none(tmp_path):
    assert sync_status.questions_line(posix(tmp_path), datetime.date.today()) is None
    assert _questions(tmp_path, "# Open questions\n\nNone yet.\n") is None


@pytest.mark.checks("sync-status/questions-oldest")
@pytest.mark.boundary("sync-status/boundary-questions", "success: the report with its open-questions line, dates counted from today; exit 0 and nothing on stderr, as a SessionStart hook must")
def test_questions_oldest(tmp_path, cli):
    d = datetime.date.today()
    d5, d40 = ((d - datetime.timedelta(days=n)).isoformat() for n in (5, 40))
    w = tmp_path / "qw"
    git(tmp_path, "init", "-q", "qw")
    write(w / "raw/sync-log.md", "last_checked_raw: never\n")
    write(w / "open-questions.md", "# Open questions\n\n### q-%s-new\n- kind: unclear\n- raised: %s, gmail\n\n"
                         "### q-2026-01-01-bad\n- raised: someday\n\n"
                         "### q-%s-old\n- kind: conflict\n- raised: %s, raw\n" % (d5, d5, d40, d40))
    r = cli("sync-status", cwd=w, env=ENV)
    assert r.rc == 0 and r.err == b"", r
    out = text(r)
    assert ("- raw: never checked (first ingest asks for a starting point)\nOpen questions (open-questions.md): 3, "
            "oldest q-%s-old (raised %s, 40 days ago). Answer them with /wiki:clarify.\n" % (d40, d40)) in out


@pytest.mark.checks("sync-status/questions-undated")
def test_questions_undated(tmp_path):
    assert _questions(tmp_path, "### q-2026-01-01-x\n- raised: someday\n") == \
        "Open questions (open-questions.md): 1. Answer them with /wiki:clarify."


@pytest.mark.checks("sync-status/questions-no-sync-log")
def test_questions_no_sync_log(tmp_path):
    """No raw/sync-log.md: no report, so no questions either."""
    assert _questions(tmp_path, "### q-2026-01-01-x\n- raised: 2026-01-01, raw\n")
    assert report(tmp_path) == ""


@pytest.mark.checks("sync-status/questions-future")
def test_questions_future(tmp_path):
    assert _questions(tmp_path, "### q-2026-01-01-x\n- raised: 2999-01-01, raw\n") == \
        "Open questions (open-questions.md): 1. Answer them with /wiki:clarify."


@pytest.mark.checks("sync-status/core-project-root")
def test_core_project_root(tmp_path, monkeypatch):
    """The wiki: CLAUDE_PROJECT_DIR when it is a folder, else the work tree
    around the current folder, else none."""
    git(tmp_path, "init", "-q", "w")
    (tmp_path / "w/sub").mkdir()
    (tmp_path / "plain").mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    other = posix(tmp_path / "plain")
    assert sync_status.project_root(other, posix(tmp_path / "w/sub")) == other
    for given in ("", posix(tmp_path / "missing")):
        assert sync_status.project_root(given, posix(tmp_path / "w/sub")) == posix(tmp_path / "w")
    assert sync_status.project_root("", other) == ""


# --- the ontology line (ontology.md) ---------------------------------------

ONTOLOGY = (TESTS / "ontology-wiki" / "ontology.md").read_bytes()
VOCABULARY = "Ontology v3: person, organisation, offer, decision, meeting, topic ({wiki} ontology show <type>)."


def _filing(n):
    """n open filing questions and one of another kind."""
    return "".join("### q-2026-01-0%d-x\n- kind: %s\n- raised: someday\n\n" % (i, "filing" if i <= n else "unclear")
                   for i in range(1, n + 2))


CLARIFY = "Answer them with /wiki:clarify."
REVIEW_FIRST = "Run /wiki:init review first, then /wiki:clarify."
SUGGESTION = (" 3 filing questions: unless this run is unattended, tell the user in your first reply to run "
              "/wiki:init review first (it settles them together), then /wiki:clarify for the rest.")


@pytest.mark.parametrize("filing,advice,suffix", [
    pytest.param(0, CLARIFY, "", id="sync-status/ontology-no-filing"),
    pytest.param(2, CLARIFY, "", id="sync-status/ontology-two-filing"),
    pytest.param(3, REVIEW_FIRST, SUGGESTION, id="sync-status/ontology-review"),
])
def test_ontology_line(filing, advice, suffix, tmp_path):
    write(tmp_path / "ontology.md", ONTOLOGY)
    write(tmp_path / "raw/sync-log.md", "last_checked_gmail: never\n")
    write(tmp_path / "open-questions.md", _filing(filing))
    assert report(tmp_path).endswith("\nOpen questions (open-questions.md): %d. %s\n%s%s"
                                     % (filing + 1, advice, VOCABULARY, suffix))


@pytest.mark.checks("sync-status/ontology-alone")
def test_ontology_alone(tmp_path):
    """With nothing else to say, the line is a report of its own; without a
    sync-log there is none."""
    write(tmp_path / "ontology.md", ONTOLOGY)
    assert report(tmp_path) == ""
    write(tmp_path / "raw/sync-log.md", "")
    assert report(tmp_path) == "Wiki sync status (raw/sync-log.md):\n" + VOCABULARY


@pytest.mark.checks("sync-status/ontology-unusable")
def test_ontology_unusable(tmp_path):
    """No ontology.md and a malformed one give the same report, byte for byte."""
    write(tmp_path / "raw/sync-log.md", "last_checked_gmail: never\n")
    write(tmp_path / "open-questions.md", _filing(3))
    want = ("Wiki sync status (raw/sync-log.md):\n"
            "- gmail: never checked (first ingest asks for a starting point)\n"
            "Open questions (open-questions.md): 4. Answer them with /wiki:clarify.")
    assert report(tmp_path) == want
    write(tmp_path / "ontology.md", "# Ontology\n\n```json\n{\n```\n")
    assert report(tmp_path) == want


@pytest.mark.checks("sync-status/ontology-reads-no-page")
def test_ontology_reads_no_page(tmp_path, monkeypatch):
    write(tmp_path / "ontology.md", ONTOLOGY)
    write(tmp_path / "raw/sync-log.md", "")
    write(tmp_path / "wiki/meetings/a.md", "---\ntype: meeting\n---\n")
    real_open = open

    def refuse(*_):
        raise AssertionError("a page was read")

    def guarded(file, *args, **kwargs):
        if "/wiki/" in str(file).replace("\\", "/")[len(posix(tmp_path)):]:
            refuse()
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(pagelib, "pages_of", refuse)
    monkeypatch.setattr("builtins.open", guarded)
    assert report(tmp_path).endswith(VOCABULARY)
