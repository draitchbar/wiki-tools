"""wiki_settings.py: the wiki's `cloud` setting, read from HEAD.

The one reader of the `cloud` section of the wiki's committed
.claude/settings.wiki.json (one JSON object, one section per feature;
`save` is the other), for every script that gates on it; the guard never
reads it. Cloud sessions (CLAUDE_CODE_REMOTE=true) do wiki work only when
HEAD's file is UTF-8 JSON, an object, whose `cloud` is an object with
"enabled": true; off in every other case (fail closed: off, never a crash).
Malformed (`cloud` not an object, `cloud.enabled` not a boolean, the file
over 64 KiB as the guard caps its read): off, and a FAIL in wiki-check.

Also the home of what save.py, sync_status.py and this module share:
CONFIG, clean_env() and the git runner git_bytes() (head_blob reads HEAD's
settings file with it), and of the cloud-name wording (CLOUD_NOTE, SETTINGS_CLOUD);
and wiki-check's lines on the wiki's settings denies as the guard reads
them (settings_denies). Imports no plugin module. No printing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import NamedTuple

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping

CONFIG = ".claude/settings.wiki.json"
MAX_BYTES = 65536
TURN_ON = "the plugin's cloud/SETUP.md, \"Turn cloud sessions on\""
CLOUD_OFF = "cloud sessions are off for this wiki (%s); turn them on in a local session: " + TURN_ON
# The cloud-name wording of `sources settings`, check-settings, wiki-check
# and install-source-file (docs/adr.md, 17), printed for cloud-name lines:
# with cloud on, or off for a limited tool's denies or a binding written
# in a cloud name (docs/adr.md, 25); SETTINGS_CLOUD only with cloud on.
CLOUD_NOTE = ("Cloud names (the plugin's sources/connectors.md) go in this wiki's .claude/settings.json "
              "even when the local names are in ~/.claude/settings.json: a cloud session reads no other "
              "settings file.")
SETTINGS_CLOUD = ("Each rule for a claude.ai connector listed in the plugin's sources/connectors.md comes "
                  "under its local name and each of its Claude Code cloud names (mcp__Gmail__… for "
                  "mcp__claude_ai_Gmail__…); a tool bound with a limit is denied under its cloud names, "
                  "where the limit can't hold.")
_KEEP_GIT = ("GIT_SSL_CAINFO", "GIT_SSL_CAPATH")
_DROP_ENV = ("MSYS2_ARG_CONV_EXCL",)
_COMMITTED = "the committed " + CONFIG
# The wiki's settings files whose permissions.deny the guard enforces, and
# the rules it enforces: guard.Sources.add_settings's, by contract.py's
# SHELL_RULE and guard.py's _SETTINGS_MCP (tests/scripts/guard/test_guard_denies.py checks they agree).
SETTINGS = (".claude/settings.json", ".claude/settings.local.json")
_SHELL_HOLDS = re.compile(r"(?:Bash|PowerShell)\(\S.*\)\Z", re.DOTALL)
_MCP_HOLDS = re.compile(r"mcp__[A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*(?:__(?:\*|[A-Za-z0-9_-]+)?)?\Z", re.ASCII)
_SURROGATE = re.compile("[\ud800-\udfff]")
_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "templates", "project-settings.json")


class Cloud(NamedTuple):
    on: bool
    why: str  # "" when on; else the reason
    errors: list[str]  # malformed values, for wiki-check's FAIL
    unknown: list[str]  # unknown keys, as `cloud.<key>`


_cloud: dict[str, Cloud] = {}


def clean_env() -> dict[str, str]:
    """The environment for git and gh: no inherited GIT_* but the TLS ones
    (the cloud proxy's CA bundle), no prompts. Proxy and GH_* variables
    stay (the cloud proxy needs them). MSYS2_ARG_CONV_EXCL goes too: on
    Windows a caller may set it to * for this Python's own arguments, and
    left in place it would also stop Git Bash's sh, which git runs for a
    local remote's `git-upload-pack '/C:/x'`, from turning /C:/x into
    C:/x, and the upload-pack would find no repository there."""
    env = {k: v for k, v in os.environ.items()
           if (not k.upper().startswith("GIT_") or k.upper() in _KEEP_GIT)
           and k.upper() not in _DROP_ENV}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return env


def _off(why: str, errors: list[str] | None = None) -> Cloud:
    return Cloud(on=False, why=why, errors=errors or [], unknown=[])


def cloud_of(blob: bytes | None) -> Cloud:  # noqa: PLR0911  # docs/adr.md, 22: one return per why-text
    """The setting from the file's bytes at HEAD (None: no file at HEAD)."""
    if blob is None:
        return _off("no committed " + CONFIG)
    if len(blob) > MAX_BYTES:
        return _off("%s is invalid: over 64 KiB" % _COMMITTED, ["over 64 KiB"])
    try:
        data = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return _off("%s is not UTF-8 JSON" % _COMMITTED)
    if not isinstance(data, dict):
        return _off("%s is not a JSON object" % _COMMITTED)
    if "cloud" not in data:
        return _off("no `cloud` section in the committed " + CONFIG)
    sec = data["cloud"]
    if not isinstance(sec, dict):
        return _off("%s is invalid: `cloud` must be a JSON object" % _COMMITTED, ["`cloud` must be a JSON object"])
    unknown = sorted("cloud." + k for k in sec if k != "enabled")
    on = sec.get("enabled", False)
    if not isinstance(on, bool):
        err = "`cloud.enabled` must be true or false"
        return Cloud(on=False, why="%s is invalid: %s" % (_COMMITTED, err), errors=[err], unknown=unknown)
    return Cloud(on, "" if on else "`cloud.enabled` isn't true in the committed " + CONFIG, [], unknown)


def git_bytes(root: str, *args: str, input: bytes | None = None) -> bytes | None:
    """stdout of `git -C root ARGS` in clean_env() (an inherited GIT_DIR
    can't point elsewhere), timeout 10, stderr dropped, stdin input or
    DEVNULL; None when git fails or can't be started."""
    try:
        r = subprocess.run(["git", "-C", root, *args], input=input,
                           stdin=None if input is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=clean_env(), timeout=10,
                           check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def head_blob(root: str) -> bytes | None:
    """HEAD's settings file under root (HEAD:./, relative to root), or None for any failure (no repo, no
    commit, no file, no git). cat-file runs no hook and no filter."""
    return git_bytes(root, "cat-file", "blob", "HEAD:./" + CONFIG)


def cloud(root: str) -> Cloud:
    """The setting of the wiki at root (the wiki's top folder, where the
    settings file sits: HEAD's file at root/CONFIG, as report's working-tree
    copy), from HEAD; read once per process."""
    if root not in _cloud:
        _cloud[root] = cloud_of(head_blob(root))
    return _cloud[root]


def in_cloud(env: Mapping[str, str] | None = None) -> bool:
    """A Claude Code cloud session: CLAUDE_CODE_REMOTE is "true", any case."""
    return (os.environ if env is None else env).get("CLAUDE_CODE_REMOTE", "").lower() == "true"


def off_here(root: str, env: Mapping[str, str] | None = None) -> str | None:
    """In a cloud session with cloud sessions off for the wiki: CLOUD_OFF
    with the reason; else None (no git call outside a cloud session)."""
    if not in_cloud(env):
        return None
    c = cloud(root)
    return None if c.on else CLOUD_OFF % c.why


def _worktree(root: str) -> bytes | None:
    try:
        with open(os.path.join(root, CONFIG), "rb") as f:
            return f.read(MAX_BYTES + 1)
    except OSError:
        return None


def _denies(path: str) -> tuple[list[str], str]:
    """(the usable deny lines of the settings file at path, "" or why the
    guard can't use the file), as guard.Sources.add_settings reads it."""
    try:
        with open(path, "rb") as fh:  # parse_constant: NaN and Infinity raise in int
            data: object = json.loads(fh.read().decode("utf-8"), parse_constant=int)
    except (OSError, ValueError, RecursionError):
        return [], "it isn't UTF-8 JSON"
    perms = data.get("permissions", {}) if isinstance(data, dict) else None
    deny = perms.get("deny", []) if isinstance(perms, dict) else None
    good = [r for r in deny if isinstance(r, str) and not _SURROGATE.search(r)] if isinstance(deny, list) else []
    if not isinstance(deny, list) or len(good) != len(deny):
        return good, "it isn't a JSON object whose `permissions.deny` is a list of UTF-8 strings"
    return good, ""


def settings_denies(root: str) -> tuple[list[str], list[tuple[str, str]], bool]:
    """(the deny lines of the wiki's working-tree settings files that the
    guard doesn't enforce, [(file, why)] for each file it can't use, which
    makes the wiki broken, whether a shell deny the guard enforces is not
    the settings template's own)."""
    free: list[str] = []
    bad: list[tuple[str, str]] = []
    wide = False
    template = set(_denies(_TEMPLATE)[0])
    for f in SETTINGS:
        path = os.path.join(root, f)
        if not os.path.isfile(path):
            continue
        good, why = _denies(path)
        bad += [(f, why)] if why else []
        free += [r for r in good if not (_SHELL_HOLDS.match(r) or _MCP_HOLDS.match(r)) and r not in free]
        wide = wide or any(_SHELL_HOLDS.match(r) and r not in template for r in good)
    return free, bad, wide


def report(root: str, env: Mapping[str, str] | None = None) -> list[tuple[str, str, str]]:
    """wiki-check's lines, (level OK/INFO/FAIL, text, fix or ""), from
    HEAD's file (its JSON and object errors are save_config's to report,
    so they give only the off line here); then the wiki's settings denies
    (settings_denies)."""
    c = cloud(root)
    f = "`%s`" % CONFIG
    if c.errors:
        lines = [("FAIL", "%s is invalid: %s" % (f, c.errors[0]),
                  "correct it (you, not Claude); until then cloud sessions are off")]
    elif c.on:
        lines = [("OK", "cloud sessions are on (the committed %s)" % f, "")]
    else:
        lines = [("INFO", "cloud sessions are off (%s); turn them on only for a wiki that runs at claude.ai/code "
                  "or in a routine (the plugin's cloud/SETUP.md); `{wiki} sources check-settings` lists "
                  "cloud-name rules no longer needed" % c.why, "")]
    if c.unknown:
        lines.append(("INFO", "%s has unknown key(s) %s; cloud sessions ignore them"
                      % (f, " ".join("`%s`" % k for k in c.unknown)), ""))
    here = _worktree(root)  # None: deleted or unreadable, the save config's to report
    if here is not None and cloud_of(here).on != c.on:
        lines.append(("INFO", "the working-tree %s turns cloud sessions %s, the committed one doesn't: commit it "
                      "(you, not Claude); only the committed file counts" % (f, "off" if c.on else "on"), ""))
    if in_cloud(env) and not c.on:
        lines.append(("INFO", "no source runs in this session: cloud sessions are off for this wiki", ""))
    free, bad, wide = settings_denies(root)
    lines += [("FAIL", "`%s` can't be used by the wiki guard: %s; until it is fixed, the guard refuses every "
               "shell command and Write/Edit but a few read-only diagnostics, and Copilot MCP tools no binding opens" % b,
               "correct it in an editor (you, not Claude)") for b in bad]
    if free:
        lines.append(("INFO", "deny rules in the wiki's settings that only Claude Code holds (the wiki guard "
                      "enforces Bash(...), PowerShell(...) and mcp__ rules in both clients; Copilot CLI reads no "
                      "settings deny):%s" % "".join(' "%s"' % r for r in free), ""))
    if wide:
        lines.append(("INFO", ("the wiki guard matches the settings' Bash(...) and PowerShell(...) deny rules anywhere "
                       "in a command: `Bash(rm *)` also refuses `git rm`; rephrase a command a rule wasn't written for"),
                      ""))
    return lines
