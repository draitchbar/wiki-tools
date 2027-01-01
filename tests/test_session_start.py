"""session/start.py, the SessionStart context hooks (`wiki.py hook
session-start <part>`), in-process (docs/adr.md, 6): the JSON shape with
both clients' keys, the context header (marker, plugin root, the {wiki}
line, the arguments rule) on Linux and Windows, the commit in the marker,
the real schema and its size budget, the status part filtered by the
hook's input, and usage errors. The process boundary: the hook lines
(test_hooks_e2e.py)."""

import io
import json
import os
import subprocess
import sys

import pytest
import wiki
from wikiplugin.session import start as session_start
from wikiplugin.shared import wiki_settings
from wikiplugin.sources import sync_status

from conftest import GMAIL_READER, PLUGIN, TESTS, call_main, cloud_on, git, posix, write

PARTS = ("wiki-conventions", "wiki-layout")
CLIENTS = TESTS / "fixtures" / "clients"
# A long Windows install path, 120 characters (V16: the budget's case).
LONG_ROOT = ("C:/Users/firstname.lastname/AppData/Local/claude-config-example/plugins/cache/"
             "wiki-tools/wiki/0123456789ab").ljust(120, "x")
ARGS_LINE = ("Arguments: plain words or '<text>' (letters, digits, space, _ . , : + @ % = / - * ? [ ] #), "
             "paths relative to the wiki (never starting with / or ~); anything else goes in a file "
             "passed as '@<path>'.")


def hook(*args, env=None, cwd=None, input=b""):
    return call_main(wiki.main, ["hook", "session-start"] + list(args), cwd=cwd, env=env, input=input)


def context(r):
    """The additionalContext of a hook's output, after checking the shape:
    one line of ASCII JSON, both keys, the same text, no CR."""
    assert r.out.endswith(b"\n") and r.out.count(b"\n") == 1, r.out
    assert all(b < 0x80 for b in r.out)
    obj = json.loads(r.out)
    assert set(obj) == {"additionalContext", "hookSpecificOutput"}
    assert obj["hookSpecificOutput"] == {"hookEventName": "SessionStart",
                                         "additionalContext": obj["additionalContext"]}
    text = obj["additionalContext"]
    assert text and "\r" not in text
    return text


# --- the JSON shape ----------------------------------------------------------

@pytest.mark.parametrize("part", [pytest.param(p, id="session-start/json-" + p) for p in PARTS])
def test_json_shape(part):
    r = hook(part)
    assert (r.rc, r.err) == (0, b"")
    text = context(r)
    assert ("# Shared wiki schema: %s (loaded by the wiki plugin)\n\n" % part) in text


@pytest.mark.checks("session-start/edge")
def test_edge(monkeypatch, tmp_path):
    """A schema file as it is: CRs dropped, non-ASCII escaped in the JSON
    and back after parsing, ${CLAUDE_PLUGIN_ROOT} and {wiki} left as
    written (no substitution), no final newline kept as is."""
    write(tmp_path / "wiki-layout.md", b"line one\r\n${CLAUDE_PLUGIN_ROOT}/a {wiki} x {plugin}/y\r\nlone\rcr\n"
          b"\xc3\xa6\xc3\xb8\xc3\xa5 & # \\n \\1 \"q\"\nno final newline")
    monkeypatch.setattr(session_start, "SCHEMA", posix(tmp_path))
    r = hook("wiki-layout")
    assert (r.rc, r.err) == (0, b"")
    assert context(r) == ("# Shared wiki schema: wiki-layout (loaded by the wiki plugin)\n\nline one\n"
                          "${CLAUDE_PLUGIN_ROOT}/a {wiki} x {plugin}/y\nlonecr\n"
                          "\u00e6\u00f8\u00e5 & # \\n \\1 \"q\"\nno final newline")
    assert b"\\u00e6\\u00f8\\u00e5" in r.out


@pytest.mark.checks("session-start/empty-prints-nothing")
def test_empty_prints_nothing(monkeypatch):
    """Nothing left after the CRs are dropped: no output at all."""
    monkeypatch.setattr(session_start, "schema", lambda part: "\r")
    r = hook("wiki-layout")
    assert (r.rc, r.out, r.err) == (0, b"", b"")


# --- the context header ------------------------------------------------------

@pytest.mark.parametrize("osname,py", [pytest.param("posix", "python3", id="session-start/header-linux"),
                                       pytest.param("nt", "py -3", id="session-start/header-windows")])
def test_header(osname, py, monkeypatch):
    """The four lines, the root quoted, then a blank line."""
    monkeypatch.setattr(session_start, "commit", lambda plugin: "0123456789ab")
    root = "/opt/wiki-tools/plugins/wiki" if osname == "posix" else "C:/Users/user/plugins/wiki"
    monkeypatch.setattr(os, "name", osname)
    assert session_start.header(root) == (
        "Wiki guard: active (0123456789ab)\n"
        "Plugin root: '%s'   (written {plugin} in skills)\n"
        "Run the wiki's scripts as: %s -I -S -X utf8 '%s/scripts/wiki.py' <command> <args>   "
        "(written {wiki} in skills)\n%s\n\n" % (root, py, root, ARGS_LINE))


@pytest.mark.parametrize("root,osname", [
    pytest.param("C:/PROGRA~1/AppData/Local/my plugins/wiki", "nt", id="session-start/header-root-8.3-space"),
    pytest.param("/home/u/wiki tools/pl\u00fcgin/wiki", "posix", id="session-start/header-root-space-unicode"),
])
def test_header_root_quoted(root, osname, monkeypatch):
    """The root as received, 8.3 `~` and spaces kept, always in '...'."""
    monkeypatch.setattr(session_start, "commit", lambda plugin: "unknown")
    monkeypatch.setattr(os, "name", osname)
    lines = session_start.header(root).split("\n")
    assert lines[1].startswith("Plugin root: '%s'   " % root)
    assert (" -I -S -X utf8 '%s/scripts/wiki.py' <command> <args>   " % root) in lines[2]


@pytest.mark.checks("session-start/header-root-quote")
def test_header_root_quote(monkeypatch):
    """A root holding ' can't be quoted: no {wiki} line, but a line saying
    no call is possible; the marker stays first (V15)."""
    monkeypatch.setattr(session_start, "commit", lambda plugin: "unknown")
    h = session_start.header("/home/u/o'brien/plugins/wiki")
    lines = h.split("\n")
    assert lines[0] == "Wiki guard: active (unknown)"
    assert lines[1] == "Plugin root: /home/u/o'brien/plugins/wiki   (written {plugin} in skills)"
    assert lines[2].startswith("Run the wiki's scripts as: no call is possible, the plugin root holds a quote mark")
    assert "wiki.py" not in h and "Arguments:" not in h


@pytest.mark.parametrize("root", [
    pytest.param("//server/share/plugins/wiki", id="session-start/header-root-unc"),
    pytest.param("//?/C:/Users/user/plugins/wiki", id="session-start/header-root-extended"),
    pytest.param("/c/Users/a.b/plugins/wiki", id="session-start/header-root-msys"),
])
def test_header_root_not_drive(root, monkeypatch):
    """On Windows the guard takes only a drive path as the call form's
    root: any other root gets no {wiki} line, but a line saying no call is
    possible (as a root holding ')."""
    monkeypatch.setattr(session_start, "commit", lambda plugin: "unknown")
    monkeypatch.setattr(os, "name", "nt")
    lines = session_start.header(root).split("\n")
    assert lines[:2] == ["Wiki guard: active (unknown)", "Plugin root: '%s'   (written {plugin} in skills)" % root]
    assert lines[2] == ("Run the wiki's scripts as: no call is possible from a network or \\\\?\\ path (written "
                        "{wiki} in skills). Do no wiki work; tell the user to install the plugin on a local drive.")
    assert lines[3:] == ["", ""]


@pytest.mark.checks("session-start/header-root-posix-double-slash")
def test_header_root_posix_double_slash(monkeypatch):
    """Elsewhere an absolute root is a call form's root as it is."""
    monkeypatch.setattr(session_start, "commit", lambda plugin: "unknown")
    monkeypatch.setattr(os, "name", "posix")
    assert "python3 -I -S -X utf8 '//srv/plugins/wiki/scripts/wiki.py'" in session_start.header("//srv/plugins/wiki")


@pytest.mark.checks("session-start/marker-first")
def test_marker_first():
    """The real conventions part opens with the header; layout has none."""
    text = context(hook("wiki-conventions"))
    lines = text.split("\n")
    assert lines[0].startswith("Wiki guard: active (") and lines[0].endswith(")")
    assert lines[1] == "Plugin root: '%s'   (written {plugin} in skills)" % session_start.PLUGIN
    assert lines[3] == ARGS_LINE and lines[4] == ""
    assert "Wiki guard:" not in context(hook("wiki-layout"))


# --- the commit in the marker (V14) ------------------------------------------

@pytest.mark.checks("session-start/commit-clone")
def test_commit_clone(tmp_path):
    """plugins/wiki of a git clone: HEAD, 12 hex digits."""
    c = tmp_path / "clone"
    write(c / "plugins" / "wiki" / "x", "x\n")
    git(c, "init", "-q")
    git(c, "add", "-A")
    git(c, "commit", "-q", "-m", "x")
    sha = subprocess.run(["git", "-C", str(c), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                         text=True, check=True).stdout.strip()
    assert len(sha) == 12 and session_start.commit(posix(c / "plugins" / "wiki")) == sha


@pytest.mark.parametrize("name,want", [
    pytest.param("0123456789ab", "0123456789ab", id="session-start/commit-hex-folder"),
    pytest.param("ABCDEF0", "ABCDEF0", id="session-start/commit-hex-7"),
    pytest.param("0123456789abcdef0123456789abcdef01234567", "0123456789abcdef0123456789abcdef01234567",
                 id="session-start/commit-hex-40"),
    pytest.param("012345", "unknown", id="session-start/commit-hex-too-short"),
    pytest.param("1.0.0", "unknown", id="session-start/commit-version-folder"),
    pytest.param("wiki", "unknown", id="session-start/commit-unknown"),
])
def test_commit_folder(name, want, tmp_path):
    """No clone above: the install folder's name if hex (7-40), else unknown."""
    (tmp_path / name).mkdir()
    assert session_start.commit(posix(tmp_path / name)) == want


def record(at='"2026-12-06T09:30:00.000Z"', marketplace="wiki-tools", name="wiki"):
    """One installedPlugins entry of Copilot's config.json, as JSON text."""
    return '{"name": "%s", "marketplace": "%s", "source_sha": "%s", "installed_at": %s}' % (
        name, marketplace, "0" * 64, at)


def config(*entries):
    return '{"installedPlugins": [%s]}' % ", ".join(entries)


@pytest.mark.parametrize("text,want", [
    pytest.param(config(record()), "2026-12-06", id="session-start/installed-day"),
    pytest.param("// Managed by Copilot\n  // \"x\"\n" + config(record()), "2026-12-06",
                 id="session-start/installed-day-comments"),
    pytest.param(config("3", record('"2026-01-01"', marketplace="other"), record('"2026-01-02"', name="other"),
                        record('"2026-12-06"')), "2026-12-06", id="session-start/installed-day-other-entries"),
    pytest.param(config(record(), record('"2026-01-01"')), "", id="session-start/installed-day-two-entries"),
    pytest.param(config(record(marketplace="other")), "", id="session-start/installed-day-no-entry"),
    pytest.param(config('{"name": "wiki", "marketplace": "wiki-tools"}'), "", id="session-start/installed-day-absent"),
    pytest.param(config(record("1796549400000")), "", id="session-start/installed-day-number"),
    pytest.param(config(record('"yesterday"')), "", id="session-start/installed-day-not-a-date"),
    pytest.param('{"installedPlugins": {"wiki": 1}}', "", id="session-start/installed-day-not-a-list"),
    pytest.param("[]", "", id="session-start/installed-day-not-an-object"),
    pytest.param("{", "", id="session-start/installed-day-broken-json"),
    pytest.param("[" * 200000, "", id="session-start/installed-day-too-deep"),
])
def test_installed_day(text, want):
    """Only one entry with an ISO date gives a day; any surprise gives none."""
    assert session_start.installed_day(text, "wiki-tools", "wiki") == want


@pytest.mark.parametrize("data,want", [
    pytest.param(config(record()).encode(), "unknown, installed 2026-12-06 by Copilot's record",
                 id="session-start/version-copilot"),
    pytest.param(b"\xef\xbb\xbf" + config(record()).encode(), "unknown, installed 2026-12-06 by Copilot's record",
                 id="session-start/version-copilot-bom"),
    pytest.param(b"{}", "unknown", id="session-start/version-copilot-no-record"),
    pytest.param(b"\xff\xfe{", "unknown", id="session-start/version-copilot-not-utf8"),
    pytest.param(None, "unknown", id="session-start/version-copilot-no-config"),
])
def test_version_copilot(data, want, tmp_path):
    """Copilot's own copy: the config.json of the home the copy is in."""
    copy = tmp_path / "home" / "installed-plugins" / "wiki-tools" / "wiki"
    copy.mkdir(parents=True)
    if data is not None:
        write(tmp_path / "home" / "config.json", data)
    assert session_start.header(posix(copy)).split("\n")[0] == "Wiki guard: active (%s)" % want


@pytest.mark.checks("session-start/version-commit-known")
def test_version_commit_known(tmp_path):
    """A known commit is shown alone, whatever Copilot recorded."""
    copy = tmp_path / "installed-plugins" / "wiki-tools" / "0123456789ab"
    copy.mkdir(parents=True)
    write(tmp_path / "config.json", config(record(name="0123456789ab")))
    assert session_start.version(posix(copy)) == "0123456789ab"


@pytest.mark.checks("session-start/commit-no-git-dir")
def test_commit_no_git_dir(tmp_path, monkeypatch):
    """plugins/wiki without .git above: git never runs (V14, as the guard's
    clone check)."""
    (tmp_path / "plugins" / "wiki").mkdir(parents=True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("git ran"))
    assert session_start.commit(posix(tmp_path / "plugins" / "wiki")) == "unknown"


@pytest.mark.parametrize("how", [pytest.param("no-git", id="session-start/commit-git-missing"),
                                 pytest.param("timeout", id="session-start/commit-git-timeout"),
                                 pytest.param("no-head", id="session-start/commit-git-no-head")])
def test_commit_git_fails(how, tmp_path, monkeypatch):
    """git missing, hanging past its timeout, or a clone with no commit:
    unknown, never an error."""
    (tmp_path / "plugins" / "wiki").mkdir(parents=True)
    git(tmp_path, "init", "-q")
    if how != "no-head":
        def boom(cmd, **k):
            assert k["timeout"] == 10
            if how == "timeout":
                raise subprocess.TimeoutExpired(cmd, k["timeout"])
            raise FileNotFoundError("git")
        monkeypatch.setattr(subprocess, "run", boom)
    assert session_start.commit(posix(tmp_path / "plugins" / "wiki")) == "unknown"


@pytest.mark.checks("session-start/commit-not-enclosing-repo")
def test_commit_not_enclosing_repo(tmp_path):
    """The clone's .git an empty folder inside another repository: never
    that repository's HEAD."""
    outer = tmp_path / "outer"
    write(outer / "f", "x\n")
    git(outer, "init", "-q")
    git(outer, "add", "-A")
    git(outer, "commit", "-q", "-m", "x")
    (outer / "inner" / ".git").mkdir(parents=True)
    (outer / "inner" / "plugins" / "wiki").mkdir(parents=True)
    assert session_start.commit(posix(outer / "inner" / "plugins" / "wiki")) == "unknown"


# --- the real schema ---------------------------------------------------------

@pytest.mark.checks("schema/conventions", "schema/layout", "schema/no-plugin-root-variable")
def test_schema():
    """The real schema: {wiki}/{plugin}, never ${CLAUDE_PLUGIN_ROOT} or a
    .sh launcher; the nobody-to-answer rule; the install line."""
    conv, layout = context(hook("wiki-conventions")), context(hook("wiki-layout"))
    assert "Ask for context, don't guess" in conv and "Data model" in layout
    for text in (conv, layout):
        assert "${CLAUDE_PLUGIN_ROOT}" not in text and ".sh" not in text
    assert "a question answered \"the user is not available\"" in conv
    assert "write nothing that needed the answer, stop and report" in conv
    assert "`{wiki} install-source-file instances/<key>.md '<draft>'`" in layout
    assert "`{plugin}/sources/`" in layout


@pytest.mark.checks("session-start/parts-are-schema-files")
def test_parts_are_schema_files():
    """Every schema file is a part, and nothing else."""
    assert sorted(session_start.SCHEMA_PARTS) == sorted(p.stem for p in (PLUGIN / "schema").glob("*.md"))


# Each under the 10,000-character cap on hook context with room to spare,
# even with a 120-character Windows root (V16).
@pytest.mark.parametrize("part", [pytest.param(p, id="schema/%s-under-9000-bytes" % p) for p in PARTS])
def test_schema_size(part, monkeypatch):
    monkeypatch.setattr(session_start, "PLUGIN", LONG_ROOT)
    monkeypatch.setattr(os, "name", "nt")
    text = session_start.schema(part)
    if part == "wiki-conventions":
        assert text.count(LONG_ROOT) == 2
    assert len(text.encode("utf-8")) <= 9000, len(text.encode("utf-8"))


# --- status ------------------------------------------------------------------

def _fake_status(monkeypatch, out=b"status out\n", rc=0):
    seen = []

    def fake(argv):
        seen.append(argv)
        sys.stdout.buffer.write(out)
        return rc
    monkeypatch.setattr(sync_status, "main", fake)
    return seen


@pytest.mark.checks("session-start/status")
def test_status(monkeypatch):
    """status is sync_status.main([]): its output as the context, its exit
    code."""
    seen = _fake_status(monkeypatch, "status \u00e6\r\n".encode(), rc=0)
    r = hook("status")
    assert (r.rc, r.err, seen) == (0, b"", [[]])
    assert context(r) == "status \u00e6\n"


@pytest.mark.checks("session-start/status-empty")
def test_status_empty(monkeypatch):
    """Nothing to say (outside a wiki): no output at all."""
    _fake_status(monkeypatch, b"")
    r = hook("status")
    assert (r.rc, r.out, r.err) == (0, b"", b"")


@pytest.mark.parametrize("fixture,shown", [
    pytest.param("claude-session-start-startup.json", True, id="session-start/status-claude-startup"),
    pytest.param("claude-session-start-resume.json", False, id="session-start/status-claude-resume"),
    pytest.param("claude-session-start-compact.json", False, id="session-start/status-claude-compact"),
    pytest.param("copilot-session-start-startup.json", True, id="session-start/status-copilot-new"),
    pytest.param("copilot-session-start-resume.json", False, id="session-start/status-copilot-resume"),
])
def test_status_source(fixture, shown, monkeypatch):
    """The hook's input decides: printed for a new session, not for a
    resumed or compacted one."""
    seen = _fake_status(monkeypatch)
    r = hook("status", input=(CLIENTS / fixture).read_bytes())
    assert (r.rc, r.err) == (0, b"")
    assert (r.out != b"", len(seen)) == (shown, int(shown))


@pytest.mark.parametrize("data", [
    pytest.param(b"", id="session-start/status-no-input"),
    pytest.param(b"{not json", id="session-start/status-bad-json"),
    pytest.param(b"\xff\xfe", id="session-start/status-bad-utf8"),
    pytest.param(b"[1]", id="session-start/status-not-object"),
    pytest.param(b'{"hook_event_name": "SessionStart"}', id="session-start/status-no-source"),
    pytest.param(b'{"source": "clear"}', id="session-start/status-clear"),
    pytest.param(b'{"source": 7}', id="session-start/status-source-not-text"),
])
def test_status_shown(data, monkeypatch):
    """No or unreadable input, or another source: printed."""
    _fake_status(monkeypatch)
    assert context(hook("status", input=data)) == "status out\n"


@pytest.mark.checks("session-start/status-tty")
def test_status_tty(monkeypatch):
    """A terminal on stdin is never read: printed."""
    class Tty:
        @property
        def buffer(self):
            pytest.fail("stdin read")

        def isatty(self):
            return True

    def run():
        sys.stdin = Tty()
        return session_start.main(["status"])
    _fake_status(monkeypatch)
    r = call_main(lambda argv: run(), [])
    assert r.rc == 0 and context(r) == "status out\n"


@pytest.mark.checks("session-start/status-no-stdin")
def test_status_no_stdin(monkeypatch):
    def run():
        sys.stdin = None
        return session_start.main(["status"])
    _fake_status(monkeypatch)
    assert context(call_main(lambda argv: run(), [])) == "status out\n"


@pytest.mark.checks("session-start/status-stdout-restored")
def test_status_stdout_restored(monkeypatch):
    """status's capture puts stdout back, also when sync_status raises."""
    def boom(argv):
        raise RuntimeError("x")
    monkeypatch.setattr(sync_status, "main", boom)
    outer, mine = sys.stdout, io.TextIOWrapper(io.BytesIO())
    sys.stdout = mine
    try:
        with pytest.raises(RuntimeError):
            session_start.status()
        restored = sys.stdout
    finally:
        sys.stdout = outer
    assert restored is mine


@pytest.mark.checks("session-start/status-wiki")
def test_status_wiki(tmp_path):
    """status in a wiki: sync-status's output as the context."""
    git(tmp_path, "init", "-q", "w")
    write(tmp_path / "w" / "raw" / "sync-log.md", "# Sync log\n\nlast_checked_notes: never\n")
    want = call_main(wiki.main, ["sync-status"], cwd=tmp_path / "w")
    r = hook("status", cwd=tmp_path / "w")
    assert r.rc == 0 and r.err == want.err
    assert "- notes: never checked" in context(r)
    assert context(r) == want.out.decode()


# --- status: the cloud stop line (docs/adr.md, 25) -----------------------------

CLOUD = {"CLAUDE_CODE_REMOTE": "true"}
STOP_START = "Cloud sessions are off for this wiki ("
STOP_END = ("). Do no wiki work in this session: stop and tell the user. Cloud sessions are turned on in a "
            "local session (the plugin's cloud/SETUP.md, \"Turn cloud sessions on\"); a new cloud session "
            "then picks it up.\n")


def _cloud_wiki(tmp_path):
    git(tmp_path, "init", "-q", "w")
    write(tmp_path / "w" / "raw" / "sync-log.md", "# Sync log\n\nlast_checked_notes: never\n")
    return tmp_path / "w"


@pytest.mark.checks("session-start/status-cloud-off")
def test_status_cloud_off(tmp_path):
    """A cloud session in a wiki without the setting: the stop line with its
    reason replaces the sync status; valid ASCII JSON, exit 0."""
    w = _cloud_wiki(tmp_path)
    r = hook("status", cwd=w, env=CLOUD)
    assert (r.rc, r.err) == (0, b"")
    assert context(r) == STOP_START + "no committed .claude/settings.wiki.json" + STOP_END


@pytest.mark.checks("session-start/status-cloud-off-false")
def test_status_cloud_off_false(tmp_path):
    w = _cloud_wiki(tmp_path)
    cloud_on(w, enabled=False)
    text = context(hook("status", cwd=w, env=CLOUD))
    assert text == STOP_START + "`cloud.enabled` isn't true in the committed .claude/settings.wiki.json" + STOP_END


@pytest.mark.checks("session-start/status-cloud-on")
def test_status_cloud_on(tmp_path):
    """Cloud on: today's output, the sync status."""
    w = _cloud_wiki(tmp_path)
    cloud_on(w)
    text = context(hook("status", cwd=w, env=CLOUD))
    assert "- notes: never checked" in text and "Cloud sessions are off" not in text


@pytest.mark.checks("session-start/status-cloud-local")
def test_status_cloud_off_local(tmp_path, monkeypatch):
    """A local session in an off wiki: today's output, the sync status."""
    _fake_status(monkeypatch)
    w = _cloud_wiki(tmp_path)
    assert context(hook("status", cwd=w, env={"CLAUDE_CODE_REMOTE": None})) == "status out\n"


@pytest.mark.checks("session-start/status-cloud-not-wiki")
def test_status_cloud_not_wiki(tmp_path, monkeypatch):
    """A repository with a CLAUDE.md but no raw/sync-log.md (a code repo),
    and a folder outside any repository: today's output (sync_status's
    own, faked here)."""
    _fake_status(monkeypatch)
    git(tmp_path, "init", "-q", "code")
    write(tmp_path / "code" / "CLAUDE.md", "# Code\n")
    write(tmp_path / "plain" / "raw" / "sync-log.md", "# Sync log\n")
    for d in ("code", "plain"):
        r = hook("status", cwd=tmp_path / d, env=CLOUD)
        assert (r.rc, r.err) == (0, b"") and context(r) == "status out\n", d


@pytest.mark.checks("session-start/status-cloud-subfolder")
def test_status_cloud_subfolder(tmp_path, monkeypatch):
    """The project folder is a subfolder of the repository: the setting is
    read at the git top folder (on there: today's output; off: the line)."""
    _fake_status(monkeypatch)
    w = _cloud_wiki(tmp_path)
    sub = w / "sub"
    write(sub / "raw" / "sync-log.md", "# Sync log\n\nlast_checked_notes: never\n")
    env = dict(CLOUD, CLAUDE_PROJECT_DIR=str(sub))
    assert context(hook("status", cwd=tmp_path, env=env)).startswith(STOP_START)
    cloud_on(w)
    assert context(hook("status", cwd=tmp_path, env=env)) == "status out\n"


@pytest.mark.checks("session-start/status-cloud-unreadable")
def test_status_cloud_unreadable(tmp_path, monkeypatch):
    """The setting can't be read (an exception): the line with the reason,
    exit 0, never a failure."""
    w = _cloud_wiki(tmp_path)

    def boom(root):
        raise OSError("x")
    monkeypatch.setattr(wiki_settings, "cloud", boom)
    r = hook("status", cwd=w, env=CLOUD)
    assert r.rc == 0
    assert context(r) == STOP_START + "the setting could not be read: OSError" + STOP_END


@pytest.mark.checks("session-start/status-cloud-before-marker")
def test_status_cloud_before_marker(tmp_path, monkeypatch):
    """A failure before the wiki is confirmed (project_root raising, git
    unusable so there is no top folder) is not a wiki: today's output, no
    stop line."""
    from wikiplugin.shared import sourcelib
    _fake_status(monkeypatch)
    w = _cloud_wiki(tmp_path)

    def boom(*a):
        raise OSError("x")
    with monkeypatch.context() as m:
        m.setattr(sync_status, "project_root", boom)
        r = hook("status", cwd=w, env=CLOUD)
        # The instance check reads the project folder too, and says so.
        assert r.rc == 0 and context(r).startswith("status out\nSource instance check: internal error: OSError")
    monkeypatch.setattr(sourcelib, "toplevel", lambda root: "")
    r = hook("status", cwd=w, env=CLOUD)
    assert r.rc == 0 and context(r) == "status out\n"


@pytest.mark.checks("session-start/status-cloud-git-missing")
def test_status_cloud_git_missing(tmp_path, monkeypatch):
    """No usable git for the setting: off, the stop line, exit 0."""
    w = _cloud_wiki(tmp_path)
    monkeypatch.setattr(wiki_settings, "head_blob", lambda root: None)
    assert context(hook("status", cwd=w, env=CLOUD)).startswith(STOP_START)


@pytest.mark.checks("session-start/status-cloud-resume")
@pytest.mark.parametrize("fixture", ["claude-session-start-resume.json", "claude-session-start-compact.json"])
def test_status_cloud_resume(fixture, tmp_path):
    """Resume and compact print nothing, as today."""
    w = _cloud_wiki(tmp_path)
    r = hook("status", cwd=w, env=CLOUD, input=(CLIENTS / fixture).read_bytes())
    assert (r.rc, r.out, r.err) == (0, b"", b"")


def _wiki_with(tmp_path, instances):
    git(tmp_path, "init", "-q", "w")
    for k, text in instances.items():
        write(tmp_path / "w" / (".claude/sources/instances/%s.md" % k), text)
    return tmp_path / "w"


GOOD = "---\nkey: %s\ntype: gmail\nlabels: X\n" + GMAIL_READER + "---\n"


@pytest.mark.checks("session-start/status-invalid-instances")
def test_status_invalid_instances(tmp_path, monkeypatch):
    """A new session's status names the instances that don't validate, in
    one line, after sync-status's output."""
    _fake_status(monkeypatch)
    # Two mcp: items with one Copilot name: an error only reader_checks finds.
    bad = (GOOD % "bad").replace("reader:\n", "reader:\n  - search threads: mcp:ex-a/b-c\n"
                                 "  - search threads: mcp:ex/a-b-c\n")
    w = _wiki_with(tmp_path, {"bad": bad, "good": GOOD % "good", "worse": "no frontmatter\n"})
    r = hook("status", cwd=w)
    assert r.rc == 0
    assert context(r) == ("status out\nSource instances that don't validate: bad, worse. "
                          "See why with {wiki} sources show <key>.\n")


@pytest.mark.checks("session-start/status-instances-valid")
def test_status_instances_valid(tmp_path, monkeypatch):
    """No line when every instance validates, nor in a wiki without any."""
    _fake_status(monkeypatch)
    w = _wiki_with(tmp_path, {"good": GOOD % "good"})
    assert context(hook("status", cwd=w)) == "status out\n"
    _fake_status(monkeypatch, b"")
    assert hook("status", cwd=w).out == b""
    (w / ".claude/sources/instances/good.md").unlink()
    assert hook("status", cwd=w).out == b""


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

