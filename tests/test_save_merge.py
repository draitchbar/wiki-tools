"""save (save.py, save_merge.py): the merge's rule-shaped conflicts resolved
by save itself (merge_rules.py), exit 3 still.

The setup is in save_wiki.py; every case with exact markers sets
merge.conflictStyle in the wiki (conflict_style), so a developer's global
diff3 or zdiff3 can't change them."""

import os
import subprocess

import merge_rules
import pytest

import save
from conftest import IS_WIN, call_main, git, write
import save_wiki
from save_wiki import check, conflict_style, counted, fake_run, out, se, so

# save_wiki's fixtures, which pytest looks up in this module.
fakebin, built, wk, calls = save_wiki.fakebin, save_wiki.built, save_wiki.wk, save_wiki.calls

SYNC_HEAD = "# Sync log\n\nlast_checked_mail: %s\ncursor_mail: %s\n\n| Date | Source | Note |\n|---|---|---|\n"
SYNC_BASE = SYNC_HEAD % ("2026-01-01", "a1") + "| 2026-01-01 | mail | first |\n"
SYNC_THEIRS = SYNC_HEAD % ("2026-01-02", "a2") + "| 2026-01-01 | mail | first |\n| 2026-01-02 | mail | theirs |\n"
SYNC_OURS = SYNC_HEAD % ("2026-01-03", "a3") + "| 2026-01-01 | mail | first |\n| 2026-01-03 | mail | ours |\n"
SYNC_DONE = (SYNC_HEAD % ("2026-01-03", "a3") + "| 2026-01-01 | mail | first |\n"
             "| 2026-01-02 | mail | theirs |\n| 2026-01-03 | mail | ours |\n")

INDEX_HEAD = "# Index\n\n| Page | Summary | Updated |\n|---|---|---|\n| [[a]] | A page | 2026-01-01 |\n"
INDEX_THEIRS = INDEX_HEAD + "| [[c]] | C page | 2026-01-02 |\n"
INDEX_OURS = INDEX_HEAD + "| [[b]] | B page | 2026-01-03 |\n"
INDEX_DONE = INDEX_HEAD + "| [[b]] | B page | 2026-01-03 |\n| [[c]] | C page | 2026-01-02 |\n"

PAGE = "---\ntitle: P\nupdated: %s\n---\n# P\n\none\ntwo\nthree\nfour\n%s\n"

ALL_DONE = ("save: merge conflict: the merge of main from the wiki's remote is left in progress; save "
            "resolved every file by its rules (the resolved: lines): log the merge, commit it, then "
            "save again\n")
SOME_LEFT = ("save: merge conflict: the merge of main from the wiki's remote is left in progress; "
             "resolve the files listed, commit the merge, then save again\n")


def commit_files(d, msg, files):
    for p, c in files.items():
        write(d / p, c)
    git(d, "add", "-A")
    git(d, "commit", "-qm", msg)


def setup(wk, base, theirs, ours, style="merge"):
    """base saved to the remote; theirs pushed from the other clone; ours
    committed in the wiki. The wiki's merge.conflictStyle set to style."""
    conflict_style(wk, style)
    commit_files(wk.w, "base", base)
    git(wk.w, "push", "-q", save_wiki.posix(wk.bare), "HEAD:refs/heads/main")
    git(wk.other, "pull", "-q", "--no-rebase", "origin", "main")
    commit_files(wk.other, "theirs", theirs)
    git(wk.other, "push", "-q", "origin", "HEAD:main")
    commit_files(wk.w, "ours", ours)


def resolver_calls(got):
    """The resolver's git calls: the index stages read, the add."""
    return [c for c in got if c[0] == "--literal-pathspecs" or c == ("cat-file", "--batch")]


def unmerged(wk):
    return out("ls-files", "-u", cwd=wk.w)


def model_commits(wk):
    """The model's part: the log entry, git add, the merge commit."""
    write(wk.w / "wiki/log.md", (wk.w / "wiki/log.md").read_text() + "\n## merge\n")
    git(wk.w, "add", "--", "wiki/log.md")
    git(wk.w, "commit", "-q", "--no-edit")


@pytest.mark.checks("save/resolve-sync-log", "save/resolve-all-exit-3", "save/git-calls-resolve")
def test_sync_log_resolved(wk, calls):
    """Both sides' state lines and appended rows: resolved and staged, exit
    3, the all-resolved warning; the model logs and commits, then save
    saves. The conflict's git calls: one cat-file --batch and one add more."""
    setup(wk, {"raw/sync-log.md": SYNC_BASE}, {"raw/sync-log.md": SYNC_THEIRS},
          {"raw/sync-log.md": SYNC_OURS})
    r, got = counted(wk, calls)
    assert r.rc == 3, r
    assert so(r) == "resolved: raw/sync-log.md: %s\n" % merge_rules.RULE_SYNC_LOG
    assert se(r) == ALL_DONE
    assert unmerged(wk) == ""
    assert (wk.w / "raw/sync-log.md").read_bytes() == SYNC_DONE.encode()
    assert (wk.w / ".git/MERGE_HEAD").exists()
    new = resolver_calls(got)
    assert new == [("cat-file", "--batch"),
                   ("--literal-pathspecs", "add", "--pathspec-from-file=-", "--pathspec-file-nul")]
    check(got, 15)  # 13 to the conflict, then the two above
    model_commits(wk)
    r = wk.save()
    assert r.rc == 0, r
    assert so(r).startswith("saved ")
    assert wk.remote() == wk.head()


@pytest.mark.checks("save/resolve-index-and-dates")
def test_index_and_dates_resolved(wk):
    """Index rows and a page's frontmatter date, beside the sync-log: all
    three resolved, in path order."""
    setup(wk, {"raw/sync-log.md": SYNC_BASE, "wiki/index.md": INDEX_HEAD,
               "wiki/p.md": PAGE % ("2026-01-01", "five")},
          {"raw/sync-log.md": SYNC_THEIRS, "wiki/index.md": INDEX_THEIRS,
           "wiki/p.md": PAGE % ("2026-01-02", "five")},
          {"raw/sync-log.md": SYNC_OURS, "wiki/index.md": INDEX_OURS,
           "wiki/p.md": PAGE % ("2026-01-03", "five")})
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == ("resolved: raw/sync-log.md: %s\nresolved: wiki/index.md: %s\nresolved: wiki/p.md: %s\n"
                     % (merge_rules.RULE_SYNC_LOG, merge_rules.RULE_INDEX, merge_rules.RULE_DATES))
    assert unmerged(wk) == ""
    assert (wk.w / "wiki/index.md").read_text() == INDEX_DONE
    assert (wk.w / "wiki/p.md").read_text() == PAGE % ("2026-01-03", "five")


@pytest.mark.checks("save/resolve-partial")
def test_partial(wk):
    """A page with a frontmatter and a body conflict: the date resolved,
    the body hunk left marked (base included, diff3), not staged; with a
    second file left too, resolved: lines come first."""
    setup(wk, {"raw/sync-log.md": SYNC_BASE, "wiki/p.md": PAGE % ("2026-01-01", "five"),
               "notes.md": "base\n"},
          {"raw/sync-log.md": SYNC_THEIRS, "wiki/p.md": PAGE % ("2026-01-02", "theirs"),
           "notes.md": "theirs\n"},
          {"raw/sync-log.md": SYNC_OURS, "wiki/p.md": PAGE % ("2026-01-03", "ours"),
           "notes.md": "ours\n"}, style="diff3")
    r = wk.save("--allow", "notes.md")
    assert r.rc == 3, r
    assert so(r) == ("resolved: raw/sync-log.md: %s\nconflict: notes.md\nconflict: wiki/p.md\n"
                     % merge_rules.RULE_SYNC_LOG)
    assert se(r) == SOME_LEFT
    page = (wk.w / "wiki/p.md").read_text()
    assert page == ("---\ntitle: P\nupdated: 2026-01-03\n---\n# P\n\none\ntwo\nthree\nfour\n"
                    "<<<<<<< HEAD\nours\n||||||| %s\nfive\n=======\ntheirs\n>>>>>>> %s\n"
                    % (_base_label(page), wk.remote()))
    assert sorted({ln.split("\t")[1] for ln in unmerged(wk).split("\n")}) == ["notes.md", "wiki/p.md"]


def _base_label(text):
    return [ln for ln in text.split("\n") if ln.startswith("||||||| ")][0][len("||||||| "):]


@pytest.mark.checks("save/resolve-left-untouched")
def test_left_untouched(wk, calls):
    """A CRLF index, wiki/log.md, a control file under wiki/ with only a
    date conflict: each left exactly as git left it, unmerged; no side
    read (the CRLF file is skipped before any git call)."""
    page = "---\nupdated: %s\n---\nbody\n"
    setup(wk, {"wiki/index.md": INDEX_HEAD.replace("\n", "\r\n"), "wiki/log.md": "# Log\n\nbase\n",
               "wiki/claude.md": page % "2026-01-01"},
          {"wiki/index.md": INDEX_THEIRS.replace("\n", "\r\n"), "wiki/log.md": "# Log\n\ntheirs\n",
           "wiki/claude.md": page % "2026-01-02"},
          {"wiki/index.md": INDEX_OURS.replace("\n", "\r\n"), "wiki/log.md": "# Log\n\nours\n",
           "wiki/claude.md": page % "2026-01-03"})
    rs = wk.remote()
    r, got = counted(wk, calls)
    assert r.rc == 3, r
    assert not resolver_calls(got)
    assert so(r) == "conflict: wiki/claude.md\nconflict: wiki/index.md\nconflict: wiki/log.md\n"
    assert se(r) == SOME_LEFT
    assert (wk.w / "wiki/log.md").read_bytes() == (
        "# Log\n\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> %s\n" % rs).encode()
    assert (wk.w / "wiki/claude.md").read_bytes() == (
        "---\n<<<<<<< HEAD\nupdated: 2026-01-03\n=======\nupdated: 2026-01-02\n>>>>>>> %s\n---\nbody\n"
        % rs).encode()
    assert (wk.w / "wiki/index.md").read_bytes() == (
        INDEX_HEAD + "<<<<<<< HEAD\n| [[b]] | B page | 2026-01-03 |\n=======\n"
        "| [[c]] | C page | 2026-01-02 |\n").replace("\n", "\r\n").encode() + (">>>>>>> %s\r\n" % rs).encode()
    assert len(unmerged(wk).split("\n")) == 9


@pytest.mark.checks("save/resolve-control-not-read")
def test_control_not_read(wk, calls):
    """A control file under wiki/ is skipped before any git call."""
    page = "---\nupdated: %s\n---\nbody\n"
    setup(wk, {"wiki/.claude/x.md": page % "2026-01-01"}, {"wiki/.claude/x.md": page % "2026-01-02"},
          {"wiki/.claude/x.md": page % "2026-01-03"})
    r, got = counted(wk, calls)
    assert r.rc == 3, r
    assert so(r) == "conflict: wiki/.claude/x.md\n"
    assert not resolver_calls(got)


@pytest.mark.skipif(IS_WIN, reason="symlinks need a POSIX file system")
@pytest.mark.checks("save/resolve-symlink-skipped")
def test_symlink_skipped(wk, calls, monkeypatch):
    """A rule path that is a symlink in the working tree is never read."""
    setup(wk, {"wiki/p.md": PAGE % ("2026-01-01", "five")}, {"wiki/p.md": PAGE % ("2026-01-02", "five")},
          {"wiki/p.md": PAGE % ("2026-01-03", "five")})
    real = save_wiki.save.Git.run

    def run(self, *args, input=b""):
        r = real(self, *args, input=input)
        if args[:2] == ("diff", "--name-only"):  # the conflict: the file becomes a link
            os.remove(str(wk.w / "wiki/p.md"))
            os.symlink("q.md", str(wk.w / "wiki/p.md"))
        return r
    monkeypatch.setattr(save_wiki.save.Git, "run", run)
    r, got = counted(wk, calls)
    assert r.rc == 3, r
    assert so(r) == "conflict: wiki/p.md\n"
    assert os.readlink(str(wk.w / "wiki/p.md")) == "q.md"
    assert not resolver_calls(got)


@pytest.mark.checks("save/resolve-side-missing")
def test_side_missing(wk):
    """raw/sync-log.md deleted on the remote, changed here: no stage 3, the
    file left as git left it."""
    conflict_style(wk, "merge")
    commit_files(wk.w, "base", {"raw/sync-log.md": SYNC_BASE})
    git(wk.w, "push", "-q", save_wiki.posix(wk.bare), "HEAD:refs/heads/main")
    git(wk.other, "pull", "-q", "--no-rebase", "origin", "main")
    git(wk.other, "rm", "-q", "raw/sync-log.md")
    git(wk.other, "commit", "-qm", "gone")
    git(wk.other, "push", "-q", "origin", "HEAD:main")
    commit_files(wk.w, "ours", {"raw/sync-log.md": SYNC_OURS})
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "conflict: raw/sync-log.md\n"
    assert (wk.w / "raw/sync-log.md").read_bytes() == SYNC_OURS.encode()


def _git_at_least(major, minor):
    v = subprocess.run(["git", "--version"], stdout=subprocess.PIPE, check=True).stdout.decode().split()[2]
    return tuple(int(x) for x in v.split(".")[:2]) >= (major, minor)


@pytest.mark.parametrize("style", [
    pytest.param("diff3", id="save/resolve-diff3"),
    pytest.param("zdiff3", id="save/resolve-zdiff3",
                 marks=pytest.mark.skipif(not _git_at_least(2, 35), reason="zdiff3 needs git 2.35")),
])
def test_conflict_styles(style, wk):
    setup(wk, {"raw/sync-log.md": SYNC_BASE}, {"raw/sync-log.md": SYNC_THEIRS},
          {"raw/sync-log.md": SYNC_OURS}, style=style)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "resolved: raw/sync-log.md: %s\n" % merge_rules.RULE_SYNC_LOG
    assert (wk.w / "raw/sync-log.md").read_bytes() == SYNC_DONE.encode()


@pytest.mark.parametrize("args", [
    pytest.param(["--update"], id="save/resolve-update"),
    pytest.param(["--unattended"], id="save/resolve-unattended"),
    pytest.param(["--update", "--unattended"], id="save/resolve-update-unattended"),
    pytest.param(["--allow", "notes.md"], id="save/resolve-allow"),
])
def test_every_merging_form(args, wk):
    setup(wk, {"wiki/index.md": INDEX_HEAD}, {"wiki/index.md": INDEX_THEIRS}, {"wiki/index.md": INDEX_OURS})
    r = wk.save(*args)
    assert r.rc == 3, r
    assert so(r) == "resolved: wiki/index.md: %s\n" % merge_rules.RULE_INDEX
    assert unmerged(wk) == ""


@pytest.mark.checks("save/resolve-call-form")
def test_resolved_call_form(wk):
    """Exit 3 with a resolved: line, in the call form with --e2e."""
    setup(wk, {"wiki/index.md": INDEX_HEAD}, {"wiki/index.md": INDEX_THEIRS}, {"wiki/index.md": INDEX_OURS})
    r = wk.save(launcher=True)
    assert r.rc == 3, r
    assert so(r) == "resolved: wiki/index.md: %s\n" % merge_rules.RULE_INDEX
    assert se(r) == ALL_DONE


@pytest.mark.checks("save/resolve-stage-fails")
def test_stage_fails(wk, monkeypatch):
    """A failing git add: the files are conflict: lines, the warning after
    the merge warning."""
    setup(wk, {"wiki/index.md": INDEX_HEAD}, {"wiki/index.md": INDEX_THEIRS}, {"wiki/index.md": INDEX_OURS})

    def fail(r):
        return subprocess.CompletedProcess(r.args, 128, b"", b"fatal: index.lock exists\n")
    fake_run(monkeypatch, ("--literal-pathspecs", "add"), fail)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "conflict: wiki/index.md\n"
    assert se(r) == SOME_LEFT + ("save: warning: couldn't stage wiki/index.md (fatal: index.lock exists); "
                                 "stage them with the merge\n")
    assert (wk.w / "wiki/index.md").read_text() == INDEX_DONE


@pytest.mark.checks("save/resolve-write-fails")
def test_write_fails(wk, monkeypatch):
    """A failing os.replace: the file as git left it, no temporary file left."""
    setup(wk, {"wiki/index.md": INDEX_HEAD}, {"wiki/index.md": INDEX_THEIRS}, {"wiki/index.md": INDEX_OURS})
    real = os.replace

    def replace(a, b):
        if ".save-merge-" in str(a):
            raise OSError("no")
        return real(a, b)
    monkeypatch.setattr(os, "replace", replace)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "conflict: wiki/index.md\n"
    assert (wk.w / "wiki/index.md").read_text() == (
        INDEX_HEAD + "<<<<<<< HEAD\n| [[b]] | B page | 2026-01-03 |\n=======\n"
        "| [[c]] | C page | 2026-01-02 |\n>>>>>>> %s\n" % wk.remote())
    assert sorted(os.listdir(str(wk.w / "wiki"))) == ["index.md", "log.md"]


@pytest.mark.skipif(IS_WIN, reason="file modes need a POSIX file system")
@pytest.mark.checks("save/resolve-keeps-mode")
def test_keeps_mode(wk):
    setup(wk, {"wiki/p.md": PAGE % ("2026-01-01", "five")}, {"wiki/p.md": PAGE % ("2026-01-02", "five")},
          {"wiki/p.md": PAGE % ("2026-01-03", "five")})
    (wk.w / "wiki/p.md").chmod(0o755)
    git(wk.w, "commit", "-qam", "exec")
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "resolved: wiki/p.md: %s\n" % merge_rules.RULE_DATES
    assert os.stat(str(wk.w / "wiki/p.md")).st_mode & 0o111
    assert out("ls-files", "-s", "--", "wiki/p.md", cwd=wk.w).startswith("100755 ")


@pytest.mark.checks("save/resolve-rule-fails")
def test_rule_fails(wk, monkeypatch):
    """A rule that raises leaves its file as git left it, with a warning;
    the other files are still resolved, exit 3."""
    setup(wk, {"wiki/index.md": INDEX_HEAD, "wiki/p.md": PAGE % ("2026-01-01", "five")},
          {"wiki/index.md": INDEX_THEIRS, "wiki/p.md": PAGE % ("2026-01-02", "five")},
          {"wiki/index.md": INDEX_OURS, "wiki/p.md": PAGE % ("2026-01-03", "five")})
    real = merge_rules.resolve

    def boom(path, *a):
        if path == "wiki/p.md":
            raise IndexError("list index out of range")
        return real(path, *a)
    monkeypatch.setattr(merge_rules, "resolve", boom)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "resolved: wiki/index.md: %s\nconflict: wiki/p.md\n" % merge_rules.RULE_INDEX
    assert se(r) == SOME_LEFT + ("save: warning: couldn't apply the merge rules to wiki/p.md (IndexError); "
                                 "resolve it by hand\n")
    assert "<<<<<<< HEAD\n" in (wk.w / "wiki/p.md").read_text()
    assert [ln.split("\t")[1] for ln in unmerged(wk).split("\n")] == ["wiki/p.md"] * 3


@pytest.mark.checks("save/resolve-stage-not-started")
def test_stage_not_started(wk, monkeypatch):
    """git add that can't be started (a Refused) is a failed stage: every
    resolved file back to conflict:, the warning, exit 3."""
    setup(wk, {"raw/sync-log.md": SYNC_BASE, "wiki/index.md": INDEX_HEAD},
          {"raw/sync-log.md": SYNC_THEIRS, "wiki/index.md": INDEX_THEIRS},
          {"raw/sync-log.md": SYNC_OURS, "wiki/index.md": INDEX_OURS})
    real = save.Git.run

    def run(self, *args, input=b""):
        if args[:2] == ("--literal-pathspecs", "add"):
            raise save.Refused("git can't be started: too long")
        return real(self, *args, input=input)
    monkeypatch.setattr(save.Git, "run", run)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "conflict: raw/sync-log.md\nconflict: wiki/index.md\n"
    assert se(r) == SOME_LEFT + ("save: warning: couldn't stage raw/sync-log.md wiki/index.md (git can't be "
                                 "started: too long); stage them with the merge\n")


@pytest.mark.checks("save/resolve-stage-other-refused")
def test_stage_other_refused(wk, monkeypatch):
    """A Refused of another copy of save (save.py run as __main__ while
    save_merge imports save) is a failed stage too, not a refusal."""
    setup(wk, {"raw/sync-log.md": SYNC_BASE}, {"raw/sync-log.md": SYNC_THEIRS}, {"raw/sync-log.md": SYNC_OURS})
    real = save.Git.run

    class Refused(Exception):
        def __init__(self, reason):
            super().__init__(reason)
            self.reason = reason

    def run(self, *args, input=b""):
        if args[:2] == ("--literal-pathspecs", "add"):
            raise Refused("git can't be started: gone")
        return real(self, *args, input=input)
    monkeypatch.setattr(save.Git, "run", run)
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "conflict: raw/sync-log.md\n"
    assert se(r) == SOME_LEFT + ("save: warning: couldn't stage raw/sync-log.md (git can't be started: gone); "
                                 "stage them with the merge\n")


@pytest.mark.checks("save/resolve-stage-literal")
def test_stage_literal(wk):
    """The add takes its paths literally: wiki/[ab].md staged, wiki/a.md
    (a body conflict, left) not."""
    setup(wk, {"wiki/[ab].md": PAGE % ("2026-01-01", "five"), "wiki/a.md": PAGE % ("2026-01-01", "five")},
          {"wiki/[ab].md": PAGE % ("2026-01-02", "five"), "wiki/a.md": PAGE % ("2026-01-01", "theirs")},
          {"wiki/[ab].md": PAGE % ("2026-01-03", "five"), "wiki/a.md": PAGE % ("2026-01-01", "ours")})
    r = wk.save()
    assert r.rc == 3, r
    assert so(r) == "resolved: wiki/[ab].md: %s\nconflict: wiki/a.md\n" % merge_rules.RULE_DATES
    assert [ln.split("\t")[1] for ln in unmerged(wk).split("\n")] == ["wiki/a.md"] * 3


@pytest.mark.skipif(IS_WIN, reason="a tab in a file name needs a POSIX file system")
@pytest.mark.checks("save/resolve-unprintable-path")
def test_unprintable_path(wk, calls):
    """A path holding a control character is never resolved, nor read."""
    p = "wiki/a\tb.md"
    setup(wk, {p: PAGE % ("2026-01-01", "five")}, {p: PAGE % ("2026-01-02", "five")},
          {p: PAGE % ("2026-01-03", "five")})
    r, got = counted(wk, calls)
    assert r.rc == 3, r
    assert so(r) == "conflict: %s\n" % p
    assert not resolver_calls(got)


@pytest.mark.parametrize("resolved, want", [
    pytest.param([], SOME_LEFT, id="save/conflict-nothing-listed"),
    pytest.param([("wiki/index.md", "r")], ALL_DONE, id="save/conflict-all-resolved"),
])
def test_report_wording(resolved, want):
    """The all-resolved wording only when save resolved files and none is left."""
    r = call_main(lambda: save._report_conflict(save.Conflict("main", [], resolved)), None)
    assert r.rc == 3
    assert se(r) == want
