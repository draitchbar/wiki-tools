"""session_start.py: the SessionStart context hooks, one part per hook.

  wiki.py hook session-start wiki-conventions|wiki-layout|status

Each part prints one JSON object on stdout, the same text under both
clients' keys: {"additionalContext": X, "hookSpecificOutput":
{"hookEventName": "SessionStart", "additionalContext": X}} (Copilot CLI
reads the first, Claude Code the second). The JSON is ASCII (\\u escapes),
so no console code page can garble it; X has no CR. Empty text prints
nothing.

wiki-conventions, wiki-layout: one file of the shared wiki schema,
schema/<part>.md of this plugin, verbatim (`{wiki}` and `{plugin}` in it
stay as written), after a heading line and a blank line. wiki-conventions
opens with the context header:

  Wiki guard: active (<commit>)
  Plugin root: '<root>'   (written {plugin} in skills)
  Run the wiki's scripts as: <py> -I -S -X utf8 '<root>/scripts/wiki.py' <command> <args>   (written {wiki} in skills)
  Arguments: ...

<py> is `py -3` on Windows, `python3` elsewhere; <root> this plugin's
folder as this file was started from it (forward slashes; on Windows an
8.3 spelling kept), always quoted '...'. A root holding a ' can't be
quoted, and the guard takes only a drive path on Windows (not
//server/share or //?/C:/): the {wiki} line then says no call is
possible. <commit>: `git --git-dir=<clone>/.git rev-parse --short=12
HEAD` when the plugin is a clone's plugins/wiki and the clone has .git
(as the guard's protected clone; that .git only, never a repository
further up); else the plugin folder's name when it is 7-40 hex digits (an
install folder); else `unknown`, for Copilot CLI's own copy
(<home>/installed-plugins/<marketplace>/<plugin>) followed by the
`installed_at` day of its entry in Copilot's <home>/config.json:
`unknown, installed <YYYY-MM-DD> by Copilot's record`. That file's shape is
only partly known, so anything unexpected in it leaves plain `unknown`.
Never fails.

The hooks run on every start, resume, /clear and compaction, so a wiki
needs no CLAUDE.md import and no fixed clone path. Claude Code caps each
hook's context at 10,000 characters; the tests keep each part's text
under 9,000 bytes with a 120-character root.

status: in a cloud session (CLAUDE_CODE_REMOTE=true) in a wiki (the
project folder holds raw/sync-log.md, sync-status's marker) whose committed
.claude/settings.wiki.json doesn't turn cloud sessions on: only the stop
line (cloud_stop), in place of the rest; a folder outside any repository, a
repository that isn't a wiki, and a local session get what follows.
Otherwise, in a local session in a wiki, first clone_state.state_line: one
line when the clone is behind its upstream, ahead of it or both, after a
fetch of that one branch stopped after a few seconds (docs/adr.md, 31), so
that sync-status's `unsaved:` line sees the fresh ref. Then
sync_status.main([]), how long ago each source was checked, as
the text; then, when instances of the wiki don't validate (the check
`sources list` marks them with), one line naming their keys and
`{wiki} sources show <key>`. Only for a new session: the hook's input (stdin, JSON, read
when stdin is not a terminal) with `source` resume or compact prints
nothing; any other source, none, or no readable input prints it (Copilot
runs startup hooks on resume too; Claude's matcher already limits it).

Read-only but for that fetch, which moves one remote-tracking ref.

Tests set PLUGIN (the root in the header) and SCHEMA (the folder read).
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime

from filelib import with_file

# The plugin folder, forward slashes.
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
SCHEMA = PLUGIN + "/schema"
SCHEMA_PARTS = ("wiki-conventions", "wiki-layout")
USAGE = "wiki: usage: wiki.py hook session-start %s|status\n" % "|".join(SCHEMA_PARTS)
ARGUMENTS = ("Arguments: plain words or '<text>' (letters, digits, space, _ . , : + @ % = / - * ? [ ] #), "
             "paths relative to the wiki (never starting with / or ~); anything else goes in a file "
             "passed as '@<path>'.")
_HEX = re.compile(r"[0-9a-fA-F]{7,40}")
_CLONE_TAIL = "/plugins/wiki"
_COPILOT_COPY = re.compile(r"(.+)/installed-plugins/([^/]+)/([^/]+)")
_COMMENT_LINE = re.compile(r"^[ \t]*//.*$", re.MULTILINE)
# The guard takes a call form's root on Windows only as a drive path.
_DRIVE = re.compile(r"[A-Za-z]:/")
# Quote marks PowerShell reads as quotes besides ' (the call form's own
# list: U+2018-U+201F, U+00AB, U+00BB); a root holding one can't be quoted.
TYPO_QUOTES = frozenset("‘’‚‛“”„‟«»")  # noqa: RUF001  # the marks themselves


def unquotable(root: str) -> bool:
    """True when no call can name root in '...': it holds a ', a typographic
    quote mark or a control character (Unicode Cc)."""
    return any(c == "'" or c in TYPO_QUOTES or unicodedata.category(c) == "Cc" for c in root)


def commit(plugin: str) -> str:
    """The plugin's commit for the marker line; never fails."""
    try:
        rp = os.path.realpath(plugin).replace("\\", "/")
        if rp.endswith(_CLONE_TAIL) and os.path.exists(rp[: -len(_CLONE_TAIL)] + "/.git"):
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            # --git-dir: that .git only (a dir or a worktree's file), never
            # a repository further up.
            git_dir = rp[: -len(_CLONE_TAIL)] + "/.git"
            r = subprocess.run(["git", "--git-dir=" + git_dir, "rev-parse", "--short=12", "HEAD"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=10, env=env,
                               check=False)
            sha = r.stdout.decode("ascii", "replace").strip()
            if r.returncode == 0 and _HEX.fullmatch(sha):
                return sha
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    name = plugin.rstrip("/").rsplit("/", 1)[-1]
    return name if _HEX.fullmatch(name) else "unknown"


def installed_day(config: str, marketplace: str, name: str) -> str:
    """The day (YYYY-MM-DD) Copilot's config.json text records for the
    plugin's install; "" unless exactly one entry names it, with an ISO
    date."""
    try:
        data = json.loads(_COMMENT_LINE.sub("", config))
        entries = data.get("installedPlugins") if isinstance(data, dict) else None
        found = [e.get("installed_at") for e in (entries if isinstance(entries, list) else [])
                 if isinstance(e, dict) and (e.get("marketplace"), e.get("name")) == (marketplace, name)]
        if len(found) != 1 or not isinstance(found[0], str):
            return ""
        return datetime.fromisoformat(found[0]).date().isoformat()
    except (ValueError, RecursionError):
        return ""


def version(plugin: str) -> str:
    """What the marker line shows: the commit, or `unknown` with the
    install day where Copilot's record gives one; never fails."""
    known = commit(plugin)
    if known != "unknown":
        return known
    try:
        copy = _COPILOT_COPY.fullmatch(os.path.realpath(plugin).replace("\\", "/"))
        if not copy:
            return known
        day = with_file(copy[1] + "/config.json",
                        lambda data: installed_day(data.decode("utf-8-sig"), copy[2], copy[3]))
    except (OSError, ValueError):
        return known
    return "%s, installed %s by Copilot's record" % (known, day) if day else known


def header(plugin: str) -> str:
    """The context header that opens wiki-conventions."""
    py = "py -3" if os.name == "nt" else "python3"
    lines = ["Wiki guard: active (%s)" % version(plugin)]
    if unquotable(plugin):
        shown = "".join(c if unicodedata.category(c) != "Cc" else "?" for c in plugin)
        lines += ["Plugin root: %s   (written {plugin} in skills)" % shown,
                  "Run the wiki's scripts as: no call is possible, the plugin root %s (written {wiki} "
                  "in skills). Do no wiki work; tell the user to install the plugin in a folder without one."
                  % "holds a quote mark (' or a typographic one) or a control character"]
    elif os.name == "nt" and not _DRIVE.match(plugin):
        lines += ["Plugin root: '%s'   (written {plugin} in skills)" % plugin,
                  ("Run the wiki's scripts as: no call is possible from a network or \\\\?\\ path (written "
                   "{wiki} in skills). Do no wiki work; tell the user to install the plugin on a local drive.")]
    else:
        lines += ["Plugin root: '%s'   (written {plugin} in skills)" % plugin,
                  "Run the wiki's scripts as: %s -I -S -X utf8 '%s/scripts/wiki.py' <command> <args>   "
                  "(written {wiki} in skills)" % (py, plugin),
                  ARGUMENTS]
    return "\n".join(lines) + "\n\n"


def schema(part: str) -> str:
    """The text of part: schema/<part>.md after its heading, the header
    first for wiki-conventions."""
    body = with_file(SCHEMA + "/%s.md" % part, lambda data: data.decode("utf-8", "replace"))
    head = "# Shared wiki schema: %s (loaded by the wiki plugin)\n\n" % part
    return (header(PLUGIN) if part == "wiki-conventions" else "") + head + body


def emit(text: str) -> None:
    """text as the hook's one JSON object (both keys); nothing if empty."""
    text = text.replace("\r", "")
    if not text:
        return
    obj = {"additionalContext": text,
           "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    sys.stdout.flush()
    sys.stdout.buffer.write(json.dumps(obj).encode("ascii") + b"\n")
    sys.stdout.buffer.flush()


def new_session() -> bool:
    """False when the hook's input names a resumed or compacted session."""
    stdin = sys.stdin
    if stdin is None:
        return True
    isatty = getattr(stdin, "isatty", None)
    try:
        if isatty is not None and isatty():
            return True
        data = json.loads(stdin.buffer.read() or b"null")
    except (AttributeError, OSError, ValueError):
        return True
    return not (isinstance(data, dict) and data.get("source") in ("resume", "compact"))


def status() -> tuple[int, str]:
    """sync_status.main([])'s exit code and output."""
    import sync_status
    buf = io.BytesIO()
    saved, sys.stdout = sys.stdout, io.TextIOWrapper(buf, encoding="utf-8", newline="\n", write_through=True)
    try:
        rc = sync_status.main([])
        sys.stdout.flush()
        data = buf.getvalue()
    finally:
        sys.stdout.detach()
        sys.stdout = saved
    return rc, data.decode("utf-8", "replace")


def invalid() -> str:
    """One line naming the wiki's instances that don't validate (the check
    `sources list` marks them with), or ""; never fails."""
    import contract
    import reader_checks
    import sourcelib
    import sync_status
    try:
        root = sync_status.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or "", os.getcwd())
        keys = sourcelib.words(contract.instances(root)) if root else []
        bad = [k for k in keys if not sourcelib.quietly(reader_checks.validate_instance, root, k, contract.PLUGIN)[0]]
    except Exception as e:  # noqa: BLE001  # a hook: say it, but never fail the session start
        return "Source instance check: internal error: %s: %s\n" % (type(e).__name__, e)
    if not bad:
        return ""
    return ("Source instances that don't validate: %s. See why with {wiki} sources show <key>.\n"
            % ", ".join(bad))


def behind() -> str:
    """clone_state's line for the wiki, "" in a cloud session (no git call
    there: its clone is fresh); never raises."""
    import sync_status
    import wiki_settings
    if wiki_settings.in_cloud():
        return ""
    try:
        import clone_state
        root = sync_status.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or "", os.getcwd())
        return clone_state.state_line(root) if root else ""
    except Exception:  # noqa: BLE001  # a hook: no line, never a failed session start
        return ""


def cloud_stop() -> str:
    """The stop line when this is a cloud session in a wiki with cloud
    sessions off, else "". The wiki is the project folder with
    raw/sync-log.md; the setting is read at its git top folder. Anything
    that fails before the wiki is confirmed, git unusable in the folder
    included (no top folder), counts as not a wiki: today's output. Only
    reading the setting, inside a confirmed wiki, fails closed: the line
    with the reason. Never raises."""
    import sourcelib
    import sync_status
    import wiki_settings
    if not wiki_settings.in_cloud():
        return ""
    try:
        root = sync_status.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or "", os.getcwd())
        top = sourcelib.toplevel(root) if root and os.path.isfile(root + "/raw/sync-log.md") else ""
    except Exception:  # noqa: BLE001  # a hook: not a confirmed wiki, so no stop line
        return ""
    if not top:
        return ""
    try:
        c = wiki_settings.cloud(top)
        if c.on:
            return ""
        why = c.why
    except Exception as e:  # noqa: BLE001  # a hook: a soft stop, never a failure
        why = "the setting could not be read: %s" % type(e).__name__
    return ("Cloud sessions are off for this wiki (%s). Do no wiki work in this session: stop and tell the "
            "user. Cloud sessions are turned on in a local session (%s); a new cloud session then picks it up.\n"
            % (why, wiki_settings.TURN_ON))


def main(argv: list[str]) -> int:
    if argv == ["status"]:
        if not new_session():
            return 0
        stop = cloud_stop()
        if stop:
            emit(stop)
            return 0
        first = behind()
        rc, text = status()
        emit(first + text + invalid())
        return rc
    if len(argv) != 1 or argv[0] not in SCHEMA_PARTS:
        sys.stderr.write(USAGE)
        return 2
    emit(schema(argv[0]))
    return 0
