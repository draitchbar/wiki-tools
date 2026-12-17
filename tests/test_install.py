"""`wiki.py install-source-file` (the user's installer) against throwaway
wikis (formerly the install and install-edge sections of run-tests.sh).
What install_source.py decides runs in-process through its main, in both
modes (docs/adr.md, 6); a few chosen cases of the installer's flow (the
refusal inside Claude, the paste, the diff, the prompt; INSTALL_BOUNDARY)
run through the call form, in both modes. The flow's whole output for odd
paths and inputs (install-edge) is test_install_terminal.py's
edge-parity.
decode-download's tests are in test_decode_download.py."""

import json
import re
import sys

import install_source
import pytest

from wiki_settings import CLOUD_NOTE

from conftest import (GMAIL_READER, PLUGIN_BASH, SCRIPTS_P, TESTS, Story, call_main, cloud_on, git, posix,
                      story_assert, write)

# The user's line: the call form, the content on stdin.
ISF = [sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "install-source-file"]
# gmail is access: tools (docs/adr.md 10): its rules come from the
# instance's reader binding, so the instance is bound.
GM = "---\nkey: gmail\ntype: gmail\nlabels: Projects\n" + GMAIL_READER + "---\n\nNotes.\n"
BK = (TESTS / "guard-wiki/.claude/sources/types/bookish/SOURCE.md").read_text(encoding="utf-8")

# The story's steps that run through the call form, in both modes: each
# covers something of the process the in-process check and write can't show.
INSTALL_BOUNDARY = {
    # The refusal inside Claude (CLAUDECODE set), before anything is read.
    "install/refused-in-claude",
    # A refusal of the check: exit 1, the reason on stderr.
    "install/key-mismatch",
    # The prompt answered no: "Not installed.", exit 1, nothing written.
    "install/answer-no",
    # The prompt answered yes: the new file shown, then check and write.
    "install/gmail-new",
    # The diff of the current and the pasted file, which the flow prints.
    "install/diff-shown",
}

# name, text, exit, target, content; the exit is install_source.py's (2:
# already exactly this), or the whole flow's for an INSTALL_BOUNDARY step.
IEXPECT = [
    ("no-frontmatter", 'first line pasted: "key: gmail"', 1, "instances/gmail.md", "key: gmail\ntype: gmail\n"),
    ("key-mismatch", "key 'mail' doesn't match the file name", 1, "instances/gmail.md",
     "---\nkey: mail\ntype: gmail\nlabels: X\n---\n"),
    ("unknown-type", "unknown source type 'nosuch' (looked in", 1, "instances/x.md", "---\nkey: x\ntype: nosuch\n---\n"),
    ("bad-target", "target must be instances/<key>.md", 1, "sources/instances/gmail.md", GM),
    ("dotdot-target", "must be a plain name", 1, "types/bookish/../x.sh", "x\n"),
    ("standard-name", "'gmail' is a standard type", 1, "types/gmail/SOURCE.md", "x\n"),
    ("empty-paste", "nothing pasted", 1, "instances/gmail.md", ""),
]
NAMES = (["install/" + n for n, *_ in IEXPECT]
         + ["install/answer-no", "install/no-frontmatter-not-written", "install/refused-in-claude",
            "install/gmail-new", "install/gmail-rules", "install/gmail-rules-cloud", "install/present-rule-omitted",
            "install/codebase-narrow", "install/broad-cache-rule-counts", "install/wiki-cache-rule-counts",
            "install/unchanged", "install/diff-shown", "install/crlf", "install/crlf-stripped",
            "install/crlf-checkout-unchanged", "install/crlf-checkout-diff", "install/fs-no-roots",
            "install/cut-contract", "install/cut-contract-not-written", "install/script-first",
            "install/contract-note", "install/script-unlisted", "install/script-ok", "install/local-instance",
            "install/breaks-other", "install/no-git", "install/rules-complete", "install/deny-blocks"])


def settings_with(out, have="{}"):
    """Settings.json have (text) plus every rule the installer's output says is missing."""
    lists = dict({"allow": [], "deny": []}, **json.loads(have).get("permissions", {}))
    cur = None
    for ln in out.splitlines():
        m = re.match(r'  under "permissions" -> "(allow|deny)":$', ln)
        if m:
            cur = m.group(1)
        elif cur and re.match(r'      ".*",$', ln):
            lists[cur].append(json.loads(ln.strip().rstrip(",")))
        else:
            cur = None
    return json.dumps({"permissions": lists}, indent=2) + "\n"


@pytest.fixture(scope="module")
def story(tmp_path_factory, run):
    t = tmp_path_factory.mktemp("inst")
    iw = t / "iw"
    git(t, "init", "-q", "iw")
    write(iw / "CLAUDE.md", "# W\n")
    cloud_on(iw)  # install/gmail-rules-cloud (off: fixtures/install/edge.out)
    write(iw / ".claude/settings.json",
          '{\n  "permissions": {\n    "allow": [\n      "mcp__claude_ai_Gmail__search_threads"\n    ]\n  }\n}\n')
    st = Story()
    # An empty HOME: a reader binding's rules may sit in the user's
    # settings, which would otherwise count as present.
    (t / "inst-home").mkdir()
    home = {"HOME": posix(t / "inst-home")}
    scratches = []

    def launched(answer, target, content, env=None):
        r = run(ISF + [target], cwd=iw, input=content.encode("utf-8"), merged=True,
                env=dict(dict(home, CLAUDECODE=None, WIKI_INSTALL_ANSWER=answer), **(env or {})))
        return r.merged.decode("utf-8", "surrogateescape"), r.rc

    def checked(target, content):
        """install_source.py check in-process: (output, exit, scratch)."""
        scratch = t / ("scratch-%d" % len(scratches))
        scratches.append(scratch)
        write(scratch / "pasted", content)
        r = call_main(install_source.main, ["--plugin", PLUGIN_BASH, "check", target, posix(scratch)],
                      cwd=iw, env=home)
        return r.merged.decode("utf-8", "surrogateescape"), r.rc, scratch

    def inst(target, content):
        """check, then write when the check passes (the prompt answered yes):
        (output, the exit of the last step run)."""
        o, rc, scratch = checked(target, content)
        if rc != 0:
            return o, rc
        r = call_main(install_source.main, ["--plugin", PLUGIN_BASH, "write", target, posix(scratch)],
                      cwd=iw, env=home)
        return o + r.merged.decode("utf-8", "surrogateescape"), r.rc

    def iexpect(name, text, code, target, content, answer="y"):
        if "install/" + name in INSTALL_BOUNDARY:
            o, rc = launched(answer, target, content)
        else:
            o, rc = inst(target, content)
        st.check("install/" + name, text in o and rc == code, "rc %d, output:\n%s" % (rc, o))
        return o

    gmail = iw / ".claude/sources/instances/gmail.md"
    for i, row in enumerate(IEXPECT):
        iexpect(*row)
        if i == 0:
            st.check("install/no-frontmatter-not-written", not gmail.exists())
    iexpect("answer-no", "Not installed.", 1, "instances/gmail.md", GM, answer="n")
    o, rc = launched("y", "instances/gmail.md", GM, env={"CLAUDECODE": "1"})
    st.check("install/refused-in-claude", "outside Claude" in o and rc == 1, o)
    iexpect("gmail-new", "New file .claude/sources/instances/gmail.md", 0, "instances/gmail.md", GM)
    o = iexpect("gmail-rules", '"mcp__claude_ai_Gmail__send_message",', 0, "instances/gmail.md", GM + "More.\n")
    # Its cloud name too (docs/adr.md, 17), and where those lines go.
    # Cloud sessions on: the missing lists hold cloud names, under allow and deny.
    miss = json.loads(settings_with(o))["permissions"]
    st.check("install/gmail-rules-cloud", '"mcp__Gmail__send_message",' in o and "\n  " + CLOUD_NOTE + "\n" in o
             and "mcp__Gmail__send_message" in miss["deny"] and "mcp__Gmail__get_thread" in miss["allow"], o)
    o, _ = inst("instances/gmail.md", GM + "More.\n")
    st.check("install/present-rule-omitted", '"mcp__claude_ai_Gmail__search_threads"' not in o, o)
    cbi = "---\nkey: code\ntype: codebase\nroots:\n  - %s\n---\n" % posix(iw)
    iexpect("codebase-narrow", '"Edit(~/.cache/wiki-sources/iw/code/**)",', 0, "instances/code.md", cbi)
    settings = iw / ".claude/settings.json"
    write(settings, settings.read_text().replace('"mcp__claude_ai_Gmail__search_threads"',
                                                 '"mcp__claude_ai_Gmail__search_threads", "Edit(~/.cache/wiki-sources/**)"'))
    o, _ = inst("instances/code.md", cbi + "Notes.\n")
    st.check("install/broad-cache-rule-counts", '"Edit(~/.cache/wiki-sources/iw/code/**)"' not in o, o)
    write(settings, settings.read_text().replace('"Edit(~/.cache/wiki-sources/**)"', '"Edit(~/.cache/wiki-sources/iw/**)"'))
    o, _ = inst("instances/code.md", cbi + "More notes.\n")
    st.check("install/wiki-cache-rule-counts", '"Edit(~/.cache/wiki-sources/iw/code/**)"' not in o, o)
    saved = settings.read_text()
    write(settings, settings_with(o, saved))
    o, _ = inst("instances/code.md", cbi + "Last notes.\n")
    st.check("install/rules-complete", "has every rule these sources need" in o and "still lacks" not in o, o)
    # A deny rule covering a needed allow rule blocks it: deny wins.
    write(settings, settings.read_text().replace('"deny": [', '"deny": ["Edit(~/.cache/wiki-sources/**)",', 1))
    o, _ = inst("instances/code.md", cbi + "Denied notes.\n")
    blocks = '"Edit(~/.cache/wiki-sources/**)" blocks "Edit(~/.cache/wiki-sources/iw/code/**)"'
    st.check("install/deny-blocks", blocks in o and "has every rule" not in o, o)
    write(settings, saved)
    (iw / ".claude/sources/instances/code.md").unlink()
    iexpect("unchanged", "already exactly this", 2, "instances/gmail.md", GM + "More.\n")
    iexpect("diff-shown", "+Changed.", 0, "instances/gmail.md", GM + "Changed.\n")
    iexpect("crlf", "Installed", 0, "instances/gmail.md", "---\r\nkey: gmail\r\ntype: gmail\r\nlabels: Y\r\n---\r\n")
    st.check("install/crlf-stripped", b"\r" not in gmail.read_bytes())
    # A CRLF checkout (core.autocrlf) without a final newline is the same file.
    write(gmail, "---\r\nkey: gmail\r\ntype: gmail\r\nlabels: Y\r\n---")
    o, rc, _ = checked("instances/gmail.md", "---\nkey: gmail\ntype: gmail\nlabels: Y\n---\n")
    st.check("install/crlf-checkout-unchanged", "already exactly this" in o and rc == 2, o)
    # Changed: the current file, which the flow diffs, is normalised
    # the same way, so only the changed line differs. Not written.
    o, rc, scratch = checked("instances/gmail.md", "---\nkey: gmail\ntype: gmail\nlabels: Z\n---\n")
    st.check("install/crlf-checkout-diff", rc == 0
             and (scratch / "current").read_bytes() == b"---\nkey: gmail\ntype: gmail\nlabels: Y\n---\n"
             and (scratch / "new").read_bytes() == b"---\nkey: gmail\ntype: gmail\nlabels: Z\n---\n", o)
    iexpect("fs-no-roots", "required parameter 'roots' is empty", 1, "instances/scans.md",
            "---\nkey: scans\ntype: local-folder\n---\n")
    iexpect("cut-contract", "missing section '## Resolve citation'", 1, "types/bookish/SOURCE.md",
            BK[:BK.index("## Resolve citation")])
    st.check("install/cut-contract-not-written", not (iw / ".claude/sources/types/bookish/SOURCE.md").exists())
    iexpect("script-first", "SOURCE.md doesn't exist yet", 1, "types/bookish/fetch.sh", "#!/bin/bash\n")
    iexpect("contract-note", "script 'fetch.sh' is listed but missing (install it next)", 0,
            "types/bookish/SOURCE.md", BK)
    iexpect("script-unlisted", "other.sh isn't listed under scripts", 1, "types/bookish/other.sh", "#!/bin/bash\n")
    iexpect("script-ok", "Installed .claude/sources/types/bookish/fetch.sh", 0, "types/bookish/fetch.sh",
            "#!/bin/bash\necho hi\n")
    iexpect("local-instance", "Installed .claude/sources/instances/books.md", 0, "instances/books.md",
            "---\nkey: books\ntype: bookish\nshelf: Byg\n---\n")
    iexpect("breaks-other", "required parameter 'colour' is empty", 1, "types/bookish/SOURCE.md",
            BK.replace("  - shelf (required): shelf name\n",
                       "  - shelf (required): shelf name\n  - colour (required): x\n", 1))
    import subprocess
    st_out = subprocess.run(["git", "-C", str(iw), "status", "--porcelain", "--", ".claude/sources"],
                            stdout=subprocess.PIPE).stdout.decode()
    st.check("install/no-git", not [ln for ln in st_out.splitlines() if not ln.startswith("??")], st_out)
    return st, t


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_install(name, story):
    story_assert(story[0], name)


@pytest.mark.checks("install/every-check-run")
def test_every_check_run(story):
    assert sorted(story[0].results) == sorted(NAMES)


# --- errors in other files ---------------------------------------------------

def _other_wiki(tmp_path, mail):
    """A wiki with one installed instance, mail.md (text mail): (wiki, home env)."""
    git(tmp_path, "init", "-q", "w")
    w = tmp_path / "w"
    write(w / "CLAUDE.md", "# W\n")
    write(w / ".claude/sources/instances/mail.md", mail)
    (tmp_path / "home").mkdir()
    return w, {"HOME": posix(tmp_path / "home")}


def _check(w, home, target, content, scratch):
    """install_source.py check in-process: (output, exit)."""
    write(scratch / "pasted", content)
    r = call_main(install_source.main, ["--plugin", PLUGIN_BASH, "check", target, posix(scratch)], cwd=w, env=home)
    return r.merged.decode("utf-8", "surrogateescape"), r.rc


MAIL = GM.replace("key: gmail\n", "key: mail\n")
# Two pairs of mcp: items whose Copilot names collide: two errors, found by
# reader_checks only.
OLD_ERRORS = MAIL.replace("reader:\n", "reader:\n" + "".join("  - search threads: mcp:%s\n" % i for i in (
    "ex-a/b-c", "ex/a-b-c", "ex-d/e-f", "ex/d-e-f")))
COLLIDE = "mcp:ex-a/b-c and mcp:ex/a-b-c both have the Copilot name ex-a-b-c"
ALREADY = "(already there, not from this file; fix that file next)"


@pytest.mark.checks("install/old-error-other-file-noted")
def test_old_error_in_other_file_is_a_note(tmp_path):
    """Errors another instance already had before the install don't refuse
    it: they come out as notes, and the file goes through."""
    w, home = _other_wiki(tmp_path, OLD_ERRORS)
    scans = "---\nkey: scans\ntype: local-folder\nroots:\n  - %s\n---\n" % posix(w)
    o, rc = _check(w, home, "instances/scans.md", scans, tmp_path / "s")
    assert rc == 0 and "not installed" not in o, o
    assert "Note:\n  - .claude/sources/instances/mail.md: " + COLLIDE in o, o
    assert o.count(ALREADY) == 2, o
    assert (tmp_path / "s" / "new").read_text() == scans


@pytest.mark.checks("install/own-error-refused")
def test_own_error_still_refused(tmp_path):
    """The target's own errors refuse, also when the installed file had them."""
    w, home = _other_wiki(tmp_path, OLD_ERRORS)
    o, rc = _check(w, home, "instances/mail.md", OLD_ERRORS + "More.\n", tmp_path / "s")
    assert rc == 1 and o.startswith("install-source-file: not installed; fix these and run it again:\n"), o
    assert "mail.md: " + COLLIDE in o and ALREADY not in o, o


@pytest.mark.checks("install/new-error-other-file-refused")
def test_new_error_in_other_file_refused(tmp_path):
    """An error in another instance that this file causes still refuses,
    and says it comes from this install."""
    w, home = _other_wiki(tmp_path, MAIL)
    item = "  - search threads: mcp__claude_ai_Gmail__search_threads\n"
    assert item in GM
    mixed = GM.replace("key: gmail\n", "key: mail2\n").replace(
        item, "  - search threads: mcp:claude_ai_Gmail/search_threads @copilot\n")
    o, rc = _check(w, home, "instances/mail2.md", mixed, tmp_path / "s")
    assert rc == 1 and o.startswith("install-source-file: not installed; fix these and run it again:\n"), o
    assert re.search(r"\n  - \.claude/sources/instances/mail\.md: .*@copilot.* \(caused by this file\)\n", o), o
    assert ALREADY not in o, o

