"""`wiki.py sync-status` (formerly the sync-status section of
run-tests.sh): in-process for the report, in both modes; the
plugin-working-tree note end to end, in the call form on copies of the
scripts (the note is about the folder the script runs from), and the tests
marked boundary also through the call form, in both modes (docs/adr.md,
6). What the command prints with a report, its `raw:` line and its open
questions each have a case through the command; the other cases call the
function that decides them (report, raw_unchanged, questions_line)."""

import datetime
import sys

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import pagelib, questions, synclog
from wikiplugin.sources import sync_status

from conftest import TESTS, copy_scripts, git, posix, reset_modules, write

ENV = {"CLAUDE_PROJECT_DIR": ""}
SOURCELIB = "wikiplugin/shared/sourcelib.py"
SS_FILES = ("wiki.py", "wikiplugin/sources/sync_status.py", SOURCELIB, "wikiplugin/guard/contract.py",
            *(f"wikiplugin/shared/{name}.py" for name in ("connectors", "questions", "synclog", "validation", "wiki_settings")))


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
    copy_scripts(SS_FILES, pt)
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
    write(pt / SOURCELIB, (pt / SOURCELIB).read_bytes() + b"\n")
    o = note(pt / "wiki.py")
    assert o.index("runs from the working tree") < o.index("sourcelib.py") < o.index("Wiki sync status")
    pc = t / "pc" / "scripts"
    copy_scripts(SS_FILES, pc)
    assert "runs from the working tree" not in note(pc / "wiki.py", {"GIT_CEILING_DIRECTORIES": posix(t)})


# Dates are real YYYY-MM-DD dates, counted in
# calendar days; a last line without a newline counts; a key with a dot is
# no source's; a CR line ending is dropped; a local research type is left out.
@pytest.fixture(scope="module")
def ss2(tmp_path_factory):
    w = tmp_path_factory.mktemp("ss2")
    d3 = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    write(w / "raw/sync-log.md", "last_checked_three: %s\r\nlast_checked_short: 2026-1-1\nlast_checked_empty:\n"
          "last_checked_word: yesterday\nlast_checked_notes: 2026-01-01\n"
          "last_checked_a.b: 2026-01-01\nlast_checked_tail: 2026-02-30" % d3)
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
    assert "- tail: unreadable date '2026-02-30'" in out and "- notes" not in out


@pytest.mark.checks("sync-status/key-with-dot")
def test_key_with_dot(ss2):
    assert "a.b" not in ss2[2]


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

def _questions(text):
    return sync_status.questions_line(questions.open_questions(text)[0], datetime.date.today())


@pytest.mark.checks("sync-status/questions-none")
def test_questions_none():
    assert _questions("") is None
    assert _questions("# Open questions\n\nNone yet.\n") is None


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
def test_questions_undated():
    assert _questions("### q-2026-01-01-x\n- raised: someday\n") == \
        "Open questions (open-questions.md): 1. Answer them with /wiki:clarify."


@pytest.mark.checks("sync-status/questions-no-sync-log")
def test_questions_no_sync_log(tmp_path):
    """No raw/sync-log.md: no report, so no questions either."""
    write(tmp_path / "open-questions.md", "### q-2026-01-01-x\n- raised: 2026-01-01, raw\n")
    assert report(tmp_path) == ""


@pytest.mark.checks("sync-status/questions-future")
def test_questions_future():
    assert _questions("### q-2026-01-01-x\n- raised: 2999-01-01, raw\n") == \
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
    """No ontology.md and a malformed one give the same report, byte for byte,
    in a wiki too small for the offer to derive one."""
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


# --- the offer to derive an ontology.md, in a wiki without one --------------

DATED = "last_checked_scans: 2026-01-02\n"
SCANS = "---\nkey: scans\ntype: local-folder\nroots:\n  - /x\n---\n"
CODE = "---\nkey: code\ntype: codebase\nroots:\n  - /x\n---\n"
BY_CHOICE = "No `ontology.md`, by choice (2026-01-02): `/wiki:init` doesn't offer one again; `/wiki:init review` does.\n"
YET = ("No `ontology.md` yet (2026-01-02, %s pages): the session start doesn't offer one again before the wiki has "
       "twice as many pages; `/wiki:init` does.\n")


def _offer(n):
    return ("Ontology: none yet. %d pages: unless this run is unattended, tell the user in your first reply to run "
            '/wiki:init, which offers to derive an ontology.md from them (or notes "not now" or "no").' % n)


def _grow(w, n):
    """The wiki at w with n pages in all, index.md and log.md beside them."""
    for name in ("index", "log", *("topics/p%d" % i for i in range(n))):
        page = w / "wiki" / (name + ".md")
        if not page.exists():
            write(page, "---\ntype: topic\n---\n")


def _wiki(w, log=DATED, claude_md="", **instances):
    write(w / "raw/sync-log.md", log)
    write(w / "CLAUDE.md", claude_md)
    for key, body in (instances or {"scans": SCANS}).items():
        write(w / ".claude/sources/instances" / (key + ".md"), body)
    return w


def _offered(w):
    return [ln for ln in report(w).split("\n") if ln.startswith("Ontology")]


@pytest.mark.parametrize("log,instances,start", [
    pytest.param(DATED, {}, 30, id="sync-status/offer-all-ingested"),
    pytest.param("last_checked_scans: never\n", {}, 50, id="sync-status/offer-source-at-never"),
    pytest.param("last_checked_old: 2026-01-02\n", {}, 50, id="sync-status/offer-instance-without-line"),
    pytest.param("last_checked_raw: never\n" + DATED, {}, 30, id="sync-status/offer-raw-never"),
    pytest.param("last_checked_old: never\n" + DATED, {}, 30, id="sync-status/offer-manual-key-never"),
    pytest.param("last_checked_scans: soon\n", {}, 30, id="sync-status/offer-unreadable-date"),
    pytest.param("last_checked_raw: never\n", {"code": CODE}, 30, id="sync-status/offer-research-only"),
    pytest.param("", {"odd": "---\nkey: odd\ntype: no-such-type\n---\n"}, 50, id="sync-status/offer-unknown-type"),
])
def test_offer_threshold(log, instances, start, tmp_path):
    """One page below the threshold nothing, at it the line, once and last."""
    w = _wiki(tmp_path, log, **instances)
    _grow(w, start - 1)
    assert _offered(w) == []
    _grow(w, start)
    assert _offered(w) == [_offer(start)]
    assert report(w).endswith("\n" + _offer(start))


@pytest.mark.parametrize("text,waits", [
    pytest.param("", True, id="sync-status/waits-no-line"),
    pytest.param("last_checked_scans: never\r\n", True, id="sync-status/waits-never"),
    pytest.param("last_checked_scans: never", True, id="sync-status/waits-unterminated"),
    pytest.param("last_checked_scans2: 2026-01-02\n", True, id="sync-status/waits-longer-key"),
    pytest.param("last_checked_scans: 2026-01-02", False, id="sync-status/ingested-dated"),
    pytest.param("last_checked_scans: soon\n", False, id="sync-status/ingested-unreadable"),
])
def test_waits_for_ingest(text, waits):
    assert sync_status.waits_for_ingest(synclog.last_checked(text), "scans") is waits


@pytest.mark.parametrize("claude_md,start", [
    pytest.param("", 30, id="sync-status/note-none"),
    pytest.param("## Pages\n" + BY_CHOICE, None, id="sync-status/note-by-choice"),
    pytest.param("## Sider\r\nNo `ontology.md`,\r\nby choice (2026-01-02).\r\n", None,
                 id="sync-status/note-by-choice-other-heading-crlf"),
    pytest.param(BY_CHOICE + YET % 40, None, id="sync-status/note-by-choice-and-yet"),
    pytest.param(YET % 40, 80, id="sync-status/note-yet"),
    pytest.param(YET % 12, 30, id="sync-status/note-yet-small"),
    pytest.param(YET % 40 + YET % 45 + YET % 41, 90, id="sync-status/note-yet-highest"),
    pytest.param("No ontology.md yet (40\r\npages)", 80, id="sync-status/note-yet-loose"),
    pytest.param("No `ontology.md` yet (2026-01-02,43 pages): x", 86, id="sync-status/note-yet-comma-after-date"),
    pytest.param(YET % "1,200", 30, id="sync-status/note-yet-thousands"),
    pytest.param("No `ontology.md` yet (1,200 pages): x", 30, id="sync-status/note-yet-thousands-no-date"),
    pytest.param(YET % "many", 30, id="sync-status/note-yet-words"),
    pytest.param(YET % "1234567", 30, id="sync-status/note-yet-seven-digits"),
    pytest.param("No `ontology.md` yet (2026-01-02): the wiki has 40 pages.", 30, id="sync-status/note-yet-no-number"),
])
def test_offer_notes(claude_md, start):
    """What CLAUDE.md's two notes do to the threshold, with nothing waiting."""
    assert sync_status.offer_from(claude_md, False) == start


@pytest.mark.checks("sync-status/offer-waiting-and-yet")
def test_offer_waiting_and_yet():
    assert sync_status.offer_from(YET % 24, True) == 50
    assert sync_status.offer_from(YET % 26, True) == 52


@pytest.mark.checks("sync-status/offer-declined")
def test_offer_declined(tmp_path):
    """The notes are read from the wiki's CLAUDE.md."""
    w = _wiki(tmp_path, claude_md="# Wiki\n\n## Pages\n" + BY_CHOICE)
    _grow(w, 60)
    assert _offered(w) == []
    write(w / "CLAUDE.md", "# Wiki\n\n## Pages\n" + YET % 40)
    _grow(w, 79)
    assert _offered(w) == []
    _grow(w, 80)
    assert _offered(w) == [_offer(80)]


@pytest.mark.checks("sync-status/offer-only-without-a-model")
def test_offer_only_without_a_model(tmp_path):
    """Anything named ontology.md ends the offer: a malformed file, a folder;
    a valid one has its own line."""
    w = _wiki(tmp_path)
    _grow(w, 60)
    assert _offered(w) == [_offer(60)]
    write(w / "ontology.md", "# Ontology\n\n```json\n{\n```\n")
    assert _offered(w) == []
    write(w / "ontology.md", ONTOLOGY)
    assert _offered(w) == [VOCABULARY]
    (w / "ontology.md").unlink()
    (w / "ontology.md").mkdir()
    assert _offered(w) == []


@pytest.mark.checks("sync-status/offer-alone")
def test_offer_alone(tmp_path):
    """With nothing else to say, the offer is a report of its own; without a
    sync-log there is none."""
    _grow(tmp_path, 30)
    assert report(tmp_path) == ""
    write(tmp_path / "raw/sync-log.md", "")
    assert report(tmp_path) == "Wiki sync status (raw/sync-log.md):\n" + _offer(30)


@pytest.mark.checks("sync-status/offer-after-questions")
def test_offer_after_questions(tmp_path):
    """The Open questions line is the one of a wiki without a model."""
    w = _wiki(tmp_path)
    write(w / "open-questions.md", _filing(3))
    before = report(w)
    assert before.endswith("\nOpen questions (open-questions.md): 4. " + CLARIFY)
    _grow(w, 30)
    assert report(w) == before + "\n" + _offer(30)


@pytest.mark.checks("sync-status/offer-reads-no-page")
def test_offer_reads_no_page(tmp_path, monkeypatch):
    w = _wiki(tmp_path)
    _grow(w, 50)
    real_open = open

    def guarded(file, *args, **kwargs):
        assert not str(file).replace("\\", "/").startswith(posix(w) + "/wiki/"), "a page was read"
        return real_open(file, *args, **kwargs)

    # The failure is seen, not turned into no line.
    monkeypatch.setattr(sync_status, "_ontology_offer", sync_status.ontology_offer)
    monkeypatch.setattr("builtins.open", guarded)
    assert _offered(w) == [_offer(50)]


@pytest.mark.checks("sync-status/offer-failure")
def test_offer_failure(tmp_path, monkeypatch):
    """A failure costs the offer, not the report."""
    w = _wiki(tmp_path)
    before = report(w)
    _grow(w, 30)

    def fail(_):
        raise RuntimeError("no listing")

    monkeypatch.setattr(pagelib, "pages_of", fail)
    assert before
    assert report(w) == before
