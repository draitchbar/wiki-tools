"""PreToolUse guard (every tool, matcher "*"): keep the sources read-only,
keep Claude away from the guard machinery, and block git push. Exit 0 is a
decision: allow (no output; hookjson's JSON allow for a wiki.py call in the
call form, below), or a refusal or question (hookjson's JSON deny or ask on
stdout). Any other exit is a failure, which the hook's launcher turns into
exit 2, a block. Replaced guard.sh and block-push.sh (speed plan, step 2b).

Structure: hookjson.parse turns the hook input into a HookCall (what kind
of call: shell, write, read, harmless, mcp or unknown; its command, paths
and contents). CHECKS lists the checks in order, one small function each,
no_push first; each gets the call and a Context (the plugin folder, the
wiki root and what the source files say, each loaded once, when first
needed) and returns a reason to refuse or None. The first reason wins; a
call no check refuses is allowed. Harmless and mcp tools pass (but no
GitHub MCP tool, which can push); an unknown tool is refused (fail closed).

What the guard knows about sources comes from the contracts at hook time:
every standard type (plugins/wiki/sources/*/SOURCE.md), every local type of
this wiki (.claude/sources/types/*/SOURCE.md) and every instance
(.claude/sources/instances/*.md). From them it collects:
  guard words  blocked in shell commands and in non-Markdown files;
  scripts      wrapper scripts allowed as a plain `bash <path> <args>` call;
  roots        of filesystem instances: blocked in shell commands,
               read-only for the write tools.
  readers      the reader bindings of access: tools instances (their
               reader lists, docs/adr.md, 11).
A source file that can't be used (no frontmatter, unknown type, a
filesystem instance without roots, a reader binding that doesn't parse, a
name that isn't a kebab-case key, a folder that can't be listed) blocks
every shell and write call (fail closed), except read-only diagnostics:
git status/log/diff/show and sources.sh list/show/contract. The message
names the first such file.

MCP tools pass, except as the reader bindings say: a tool bound only with
a limit (`<field>=<value>`, a dispatcher's operation name) runs only with
one of its bindings' values in that input field, which no settings rule
can express (docs/adr.md, 3 and 11). While a source file can't be used, an
MCP tool named in any reader list is refused too, since its limits are
unknown. Denying a reader's write tools (reader_deny) is left to the deny
rules sources.sh settings gives, as for forbidden_tools.

Shell tools (Bash, PowerShell, Monitor's command):
- git push, checked first so no exception below can let one through. The
  user pushes. `git stash push` passes, but only written exactly so: "git"
  (or "git.exe") directly followed by "stash push"; `git -C stash push`
  could be a real push. Known false positive: a command naming both "git"
  and the word "push", e.g. in a commit message. Rephrase it.
  When saving is on for the wiki (its .claude/settings.wiki.json in the
  working tree has "save": {"enabled": true}), the message names
  /wiki:save; only the wording changes.
- gh api, pr, repo, release, workflow, secret, variable or gist, right after git
  push: they write to GitHub past git. "gh" counts only as a command word
  (options such as -R owner/repo may stand before the subcommand), never as
  text; a plain call of an allowed script (a wrapper around gh) passes.
- a nested claude session: "claude" as a command word, never as text.
- then a protected path (the plugin folder, also as its realpath,
  .claude/sources, settings, plugins, skills and agents, .git/hooks,
  .git/config, .mcp.json; skills only the wiki's own, not the user's
  ~/.claude/skills; the plugins folder CLAUDE_CODE_PLUGIN_CACHE_DIR or
  CLAUDE_CONFIG_DIR moves, when the plugin is installed in it, see
  Context._plugins_root; Copilot CLI's .github/copilot, hooks, skills,
  agents and mcp.json, and its plugins, settings, hooks and MCP
  configuration under ~/.copilot and $COPILOT_HOME), a guard word or a
  filesystem root. Exceptions (Bash and Monitor, since the
  scripts run in Git Bash): a plain call of one of the plugin's core
  scripts, or of a script a contract lists, with no ; & | < > ` $ and no
  "..". Wrappers outside the plugin don't count: the wikis' settings allow
  them by wildcard.
- save.sh: only as a plain call of the plugin's copy. With no arguments
  but --check, --update and --unattended it passes like any core script.
  Any other argument is the permission case (save.sh --allow <paths>,
  saving paths that need the user's permission): only from the Bash tool,
  only as --allow followed by plain paths, and then, if every other check
  lets it through, not a plain pass: the guard answers "ask"
  (hookjson.ask), so the user gets Claude Code's permission prompt. Any
  other command naming save.sh is refused.
- wiki.py, the plugin's entry point, in the call form (wiki_form; the
  grammar at parse_call_form), from any shell tool:
    <py> -I -S -X utf8 <root>/scripts/wiki.py <command> [<arg>...]
  <py> is `py -3` or `python3`; <root> this plugin's folder (as given or
  its realpath; a drive path on Windows, an absolute one elsewhere), in
  '...' or bare; <command> one of MODEL_CALLABLE (run: a wrapper the
  type's contract lists; an agent_only type's only main_ops in the main
  session); every argument a plain word, an option or '<text>' that
  bash, Git Bash and PowerShell 7 all pass unchanged; the call run in
  the wiki (its working folder's git top level is the wiki root). Such a
  call, when no check refuses it, gets the JSON allow: no client prompts
  for it. It is exempt from the protected path, guard word, root and gh
  checks as a plain script call is (also from PowerShell and Monitor).
  Any other command with a token ending in /scripts/wiki.py is refused:
  guard-canary always (its message shows the guard runs), hook,
  install-source-file, preflight and unknown commands by name, a
  lookalike wiki.py, a grammar failure with the reason. save in the call
  form is save.sh's (save_form, save_ask, quoted paths allowed, no
  space in a path).
Write tools (Write, Edit, MultiEdit, NotebookEdit; Copilot's patch is an
Edit): for every path the call names, a patch's every target: no protected
path, nothing in the plugin folder, nothing inside a filesystem root (the
path resolved first: "..", and through realpath symlinks and 8.3 names,
both forms checked); no guard word in non-Markdown content (a helper
script around a CLI).
agent_only types (e.g. codebase): their roots are for subagents only. In
the main session (hook input without agent_id) Read, Grep and Glob on them
are blocked (the path resolved as for writes), and their wrappers run
only the contract's main_ops, named as plain words. A main-session shell
command naming such a root gets the agent_only message.

Messages only (the command is refused either way): a Bash command that
would be an allowed script call but for ; & | < > $ or a backtick is told
which character, and where to look for passing it (the type's SOURCE.md);
one that chains an allowed script call to another command is told to run
the script as a call of its own. A command naming a protected path or a
guard word is told what to do instead: there is no exception for commands
that only read (`cat`, `git log`), since the guard matches text and can't
tell them apart safely (docs/guard.md, known false positives).

Whitespace in commands is ASCII only, and lowercasing is ASCII only, so the
Kelvin sign is not a k.

Windows: Python sees native paths (C:/...) where Git Bash sees /c/...; every
path is matched in both spellings, and a /c/... path is turned into c:/...
before the filesystem is touched.

This is a guardrail, not a security boundary: an obfuscated command can
still get through.
"""

from __future__ import annotations

import os
import sys

# The Python floor (py-launch.sh's _pl_floor), checked before anything a
# newer Python may need: exit 2, so py-launch.sh passes this message on
# instead of a bare "guard.py failed". Up to here this file must parse on
# an old Python (no match, no except*).
if sys.version_info < (3, 11):
    sys.stderr.write("wiki guard: Python 3.11 or later is needed, %s is %d.%d. Install it (Windows: "
                     "from python.org), then start Claude again; refusing (fail closed).\n"
                     % (sys.executable, sys.version_info[0], sys.version_info[1]))
    sys.exit(2)

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json  # noqa: E402
import re  # noqa: E402

import contract as C  # noqa: E402
import hookjson  # noqa: E402
from hookjson import lower, norm  # noqa: E402

# Annotation-only names: typing is never imported at run time (AGENTS.md).
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from typing import NoReturn

    from hookjson import HookCall

    # A check: the reason to refuse the call, or None.
    Check = Callable[[HookCall, "Context"], str | None]

# Whitespace in commands: ASCII only, so `bash<U+2003><plugin>/scripts/lint.sh`
# is not a plain script call.
WS = "[ \t\n\v\f\r]"
NOCHAIN = "[^;&|<>`$]"

# git push: "git stash push" is let through only when written exactly so.
_STASH_PUSH = re.compile(r"\bgit(\.exe)?\s+stash\s+push\b", re.ASCII)
_PUSH = re.compile(r"\bgit\b.*\bpush\b", re.ASCII | re.DOTALL)

_PLAIN = re.compile(NOCHAIN + "*")
_WS_SPLIT = re.compile(WS + "+")
_CHAIN_CHAR = re.compile("[;&|<>`$]")
_SCRIPT_QUOTED = re.compile(WS + "*bash" + WS + '+"([^"]+)"(' + WS + ".*)?", re.DOTALL)
_SCRIPT_BARE = re.compile(WS + "*bash" + WS + '+([^ \t\n\v\f\r"]+)(' + WS + ".*)?", re.DOTALL)
_DIAG_GIT = re.compile(WS + "*git" + WS + "+(status|log|diff|show)(" + WS + NOCHAIN + "*)?")
_DIAG_SOURCES = re.compile(r'sources\.sh"?' + WS + "+(list|show|contract)(" + WS + NOCHAIN + r"*)?\Z")
_OP_PREFIX = re.compile(WS + "*bash" + WS + "+")
_OP_QUOTED = re.compile(r'"[^"]+"')
_OP_BARE = re.compile("[^ \t\n\v\f\r]+")
_SCRIPT_NAME = re.compile(r"[a-z0-9_-]+\.sh", re.ASCII)
# A wrapper wiki.py run starts (wiki.py's _WRAPPER).
_WRAPPER = re.compile(r"[a-z0-9_-]+\.(?:sh|py)", re.ASCII)
# Contract lines may hold any Unicode whitespace (see contract.py).
_AGENT_ONLY = re.compile(r"agent_only:\s*yes\s*")
_OP = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
# Protected path segments: the name followed by "/", a quote, whitespace, a
# shell character or the end, not by another name character, so
# ~/.claude/plugins is protected and .claude/plugins-notes is not.
_NAME_END = "(?![a-z0-9_.-])"
# Copilot CLI's files that run code later or hold its settings: in any
# repository its .github/copilot, hooks, skills, agents and mcp.json; under
# ~/.copilot (matched anywhere, as .claude/plugins is: a superset of "under
# home") and under $COPILOT_HOME (Context._copilot_home) its plugins,
# plugin data, settings, hooks and MCP configuration; also written through
# the variable, $X, ${X} or $env:X, bare or in double quotes.
_COPILOT_ENTRIES = r"(?:installed-plugins|plugin-data|config\.json|settings\.json|hooks|mcp-config\.json)"
_SEGMENTS = re.compile(
    r"(?:\.claude/plugins|\.github/(?:copilot|hooks|skills|agents|mcp\.json)|\.copilot/" + _COPILOT_ENTRIES
    + r'|(?:\$copilot_home|\$\{copilot_home\}|\$env:copilot_home|\$\{env:copilot_home\})"?/'
    + _COPILOT_ENTRIES + ")" + _NAME_END, re.ASCII)
# A plugin in a plugins folder (Context._plugins_root), the path after the
# folder: [cache/]<marketplace>/<plugin>/<version>, each a plain name. And
# the folders never taken for one: a filesystem or drive root (normalised;
# "C:/" is "c:" by then, which isn't absolute).
_NAME_SEG = r"(?!\.\.?(?:/|\Z))[^/]+"
_CACHE_LAYOUT = re.compile("(?:cache/)?" + "/".join([_NAME_SEG] * 3))
_FS_ROOT = re.compile(r"/|/[a-z]", re.ASCII)
# Home as a variable, normalised ($HOME, $env:USERPROFILE, Git Bash's $USERPROFILE).
_HOME_VARS = ("$home", "${home}", "$env:userprofile", "${env:userprofile}", "$userprofile", "${userprofile}")
# The wiki's own skills run code later and are protected; the user's
# (~/.claude/skills) are not: their scripts are readers some sources use
# (onenote's), which a session must be able to run. An occurrence is the
# user's when a home spelling directly precedes it, at the start of the
# text or after whitespace, a quote or a shell character, and the path
# after it holds no "..".
_SKILLS = ".claude/skills"
_SKILLS_BEFORE = " \t\n\v\f\r\"'=(;&|<>`"
_PATH_END = re.compile(r"[ \t\n\v\f\r\"';&|<>()`]")
# A nested claude session: "claude" (or a path ending in /claude, or
# claude.exe, bare or in quotes) as a command word: at the start of the
# command or of a segment (after ; & | ( $( or a backtick; hookjson turns
# newlines into ;), after any number of VAR=value assignments, wrappers
# (env, exec, command, nohup, timeout <n>, ...), their options and numbers.
# Never as text: ~/.claude/x, claude-notes.md, a commit message.
_CLAUDE_CMD = re.compile(
    r"(?:\A|[;&|(`])" + WS + "*"
    r"(?:(?:[a-z_][a-z0-9_]*=[^ \t\n\v\f\r;&|]*|env|exec|command|builtin|nohup|time|nice|stdbuf"
    r"|xargs|timeout|then|do|else|!|-[^ \t\n\v\f\r;&|]*|[0-9][0-9.]*[smhd]?)" + WS + "+)*"
    r"""(?:"(?:[^"]*/)?claude(?:\.exe)?"|'(?:[^']*/)?claude(?:\.exe)?'"""
    r"""|(?:[^ \t\n\v\f\r;&|()`"']*/)?claude(?:\.exe)?)"""
    r"""(?=[ \t\n\v\f\r;&|)`]|\Z)""", re.ASCII)
# gh writing to GitHub past git (`gh api -X PUT .../contents/...` changes
# the default branch with no push): "gh" (a path ending in /gh, or gh.exe,
# bare or in quotes) as a command word, found as _CLAUDE_CMD finds claude,
# also after { or a variable assignment ($x = gh ..., PowerShell), after
# eval sudo bash sh zsh pwsh powershell and an opening quote (`bash -c "gh
# api ..."`); then any options (`-R owner/repo`, each with an optional
# value: gh finds its subcommand past them) and one of these subcommands,
# bare or quoted. Never as text: echo gh api, a commit message.
_GH_SUBCOMMANDS = ("api", "pr", "repo", "release", "workflow", "secret", "variable", "gist")
_GH_CMD = re.compile(
    r"(?:\A|[;&|(`{]|\$\{?[a-z0-9_:]+\}?" + WS + "*=(?!=))" + WS + "*"
    r"(?:(?:[a-z_][a-z0-9_]*=[^ \t\n\v\f\r;&|]*|env|exec|command|builtin|nohup|time|nice|stdbuf"
    r"|xargs|timeout|then|do|else|!|eval|sudo|bash|sh|zsh|pwsh|powershell"
    r"|-[^ \t\n\v\f\r;&|(){}`]*|[0-9][0-9.]*[smhd]?)" + WS + "+)*"
    r"""(?:"(?:[^"]*/)?gh(?:\.exe)?"|'(?:[^']*/)?gh(?:\.exe)?'"""
    r"""|["']?(?:[^ \t\n\v\f\r;&|(){}`"']*/)?gh(?:\.exe)?)"""
    r"(?:" + WS + r"""+["']?-[^ \t\n\v\f\r;&|(){}`]*"""
    r"(?:" + WS + r"""+[^- \t\n\v\f\r;&|(){}`][^ \t\n\v\f\r;&|(){}`]*)?)*"""
    + WS + r"""+["']?(?:""" + "|".join(_GH_SUBCOMMANDS) + r""")["']?(?=[ \t\n\v\f\r;&|)`]|\Z)""",
    re.ASCII)

CORE_SCRIPTS = ("scripts/ocr.sh", "scripts/sync-status.sh", "scripts/lint.sh",
                "scripts/wiki-check.sh", "scripts/sources.sh", "scripts/decode-download.sh",
                "scripts/file-snapshot.sh", "scripts/save.sh")
LOOKALIKE_ENDS = tuple("/" + s for s in CORE_SCRIPTS)

# wiki.py's commands a tool call may run: the core scripts by name, and run
# (a contract's wrapper). install-source-file (the user's), preflight (the
# start command's), hook (the hooks') and guard-canary (always refused) are
# not among them.
MODEL_CALLABLE = frozenset(s[8:-3] for s in CORE_SCRIPTS) | {"run"}
WIKI_PY = "/scripts/wiki.py"
# A token ending in /scripts/wiki.py (normalised: \scripts\wiki.py too):
# the command is judged as a wiki.py call (wiki_form).
_WIKI_PY_TOKEN = re.compile(r"/scripts/wiki\.py(?=[ \t\n\v\f\r;&|<>()`'\"]|\Z)", re.ASCII)
# The call form's parts (parse_call_form).
_CF_ROOT_BARE = re.compile(r"[A-Za-z0-9_.:+%/-]+", re.ASCII)
_CF_COMMAND = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
_CF_WORD = re.compile(r"[A-Za-z0-9_.:+%-]+", re.ASCII)
_CF_OPTION = re.compile(r"-[A-Za-z]|--[a-z0-9-]+(?:=([A-Za-z0-9_.:+%-]+))?", re.ASCII)
_CF_DRIVE = re.compile(r"[A-Za-z]:/", re.ASCII)
_CF_DOTDOT = re.compile(r"(?:\A|[/=:,@ ])\.\.(?=\Z|[/=:,@ ])")
_CF_PY = ((("py", False), ("-3", False)), (("python3", False),))
_CF_FLAGS = [("-I", False), ("-S", False), ("-X", False), ("utf8", False)]
# Inside '...': ASCII letters, digits, space and these; any other
# character only as a letter, mark or digit (Unicode L, M, N) that isn't
# invisible (Hangul fillers, variation selectors and the like).
_CF_TEXT_ASCII = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _.,:+@%=/-*?[]#")
_CF_INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0"
                           "\U000e0100-\U000e01ef]")
CANARY = ("guard canary: the guard ran and refused this call, as it always does; the wiki guard "
          "is active in this session.")
_NOT_CALLABLE = {
    "hook": "the hooks run it, never a tool call",
    "install-source-file": "the user installs source files, in a terminal outside the session",
    "preflight": "the start command runs it, before the session",
}

# save.sh: the arguments that save only free paths; any other argument is
# the permission case. save.sh named in a command (normalised text), not
# as part of a longer name (autosave.sh).
SAVE_FLAGS = frozenset(("--check", "--update", "--unattended"))
_SAVE_WORD = re.compile(r"(?<![a-z0-9_.-])save\.sh", re.ASCII)
# A path the permission prompt shows, as save.sh gets it: no character a
# shell expands or a reader could misread (control, invisible and bidi
# characters, Unicode spaces).
_SAVE_PATH_BAD = "*?[]{}()~#\\=\"'!"
_SAVE_PATH_INVISIBLE = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u00a0\u061c\u1680\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f"
    r"\u3000\ufeff]")
SAVE_MAX_PATHS = 50
SAVE_MAX_CHARS = 2000


def block(msg: str) -> NoReturn:
    """Refuse the call: the JSON deny on stdout, exit 0, nothing on stderr."""
    sys.stdout.buffer.write(hookjson.deny("wiki guard: " + msg))
    sys.stdout.flush()
    sys.exit(0)


def drive_form(p: str) -> str | None:
    """/c/x -> c:/x (sed 's#^/\\([a-z]\\)/#\\1:/#'), else None."""
    if len(p) >= 3 and p[0] == "/" and "a" <= p[1] <= "z" and p[2] == "/":
        return p[1] + ":/" + p[3:]
    return None


def slash_form(p: str) -> str | None:
    """c:/x -> /c/x, else None."""
    if len(p) >= 3 and "a" <= p[0] <= "z" and p[1:3] == ":/":
        return "/" + p[0] + "/" + p[3:]
    return None


def native(p: str) -> str:
    """A path the filesystem can open: Git Bash's /c/x is c:/x on Windows."""
    if os.name == "nt":
        m = re.match(r"/([A-Za-z])/", p)
        if m:
            return m.group(1) + ":/" + p[3:]
    return p


def forms3(p: str) -> list[str]:
    """p (normalised) and its drive and slash forms, those that exist."""
    return [f for f in (p, drive_form(p), slash_form(p)) if f]


def real_path(raw: str) -> str:
    """os.path.realpath of raw, a path as given (not lowercased: on Linux a
    lowercased path misses a case-sensitive symlink), non-strict, so a
    tail that doesn't exist passes through; slashes for backslashes, no
    trailing slash, no Windows \\?\\ prefix. Symlinks and, on Windows,
    8.3 short names come out resolved (and /home/u/x gains the current
    drive, as Windows opens it). "" if it fails (a NUL, an OS error), and
    for a path that isn't absolute on this system (C:/x on Linux, a
    relative path): realpath would resolve it against the guard's own
    working directory, which says nothing about the call (callers join a
    call's relative path to its cwd first)."""
    if not raw:
        return ""
    n = native(raw)
    if not (os.path.isabs(n) or (os.name == "nt" and n[:1] in "/\\")):
        return ""
    try:
        r = os.path.realpath(n)
    except (OSError, ValueError):
        return ""
    r = r.replace("\\", "/")
    if r.startswith("//?/unc/") or r.startswith("//?/UNC/"):
        r = "//" + r[len("//?/unc/"):]
    elif r.startswith("//?/"):
        r = r[len("//?/"):]
    if len(r) > 1 and r.endswith("/"):
        r = r[:-1]
    return r


# A Windows administrative share of the local machine: //localhost/c$/x is c:/x.
_LOCAL_SHARE = re.compile(r"//(?:localhost|127\.0\.0\.1)/([a-z])\$(?=/|\Z)", re.ASCII | re.IGNORECASE)


def local_path(v: str) -> str:
    """v, backslashes as slashes, without a Windows device prefix:
    //?/C:/x and //./C:/x are C:/x, //?/UNC/host/share is //host/share;
    and a local administrative share, //localhost/c$/x (or 127.0.0.1), is
    c:/x. Text only, no lookup: any other UNC path stays as it is (and
    C.expand then folds its //, so realpath never reaches a remote host)."""
    s = v.replace("\\", "/")
    low = s.lower()
    if low.startswith(("//?/unc/", "//./unc/")):
        s = "//" + s[len("//?/unc/"):]
    elif low.startswith(("//?/", "//./")):
        s = s[len("//?/"):]
    m = _LOCAL_SHARE.match(s)
    if m:
        s = m.group(1) + ":" + (s[m.end():] or "/")
    return s


def win_strip(p: str) -> str:
    """p with each name's trailing dots and spaces dropped, as Win32 opens
    it (plugins./x opens plugins/x); a name of only dots and spaces kept."""
    return "/".join(n.rstrip(" .") or n for n in p.split("/"))


def listable(d: str) -> bool:
    """False if d is a folder that can't be listed; a missing one is fine."""
    try:
        os.listdir(d)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
    return True


def contains_any(text: str, needles: Iterable[str]) -> str:
    for n in needles:
        if n and n in text:
            return n
    return ""


def glob_files(d: str, name: str | None = None) -> list[str]:
    """Regular files <d>/*/<name> (name given) or <d>/*.md, sorted; hidden
    entries skipped, as a shell glob does."""
    try:
        entries = sorted(os.listdir(d), key=lambda s: s.encode("utf-8", errors="surrogateescape"))
    except OSError:
        return []
    out: list[str] = []
    for e in entries:
        if e.startswith("."):
            continue
        if name is None:
            if not e.endswith(".md"):
                continue
            f = d + "/" + e
        else:
            f = d + "/" + e + "/" + name
        if os.path.isfile(f):
            out.append(f)
    return out


def first_line(path: str) -> str:
    try:
        with open(path, "rb") as f:
            line = f.readline()
    except OSError:
        line = b""
    line = line.split(b"\n")[0].replace(b"\r", b"")[:60]
    return 'its first line is "%s"' % line.decode("utf-8", errors="surrogateescape")


# The wiki.py call form (docs/plans/copilot-wiki-support.md, section 2),
# an allow-list under which bash, Git Bash and PowerShell 7 give wiki.py
# the same argv:
#   <py> -I -S -X utf8 <root>/scripts/wiki.py <command> [<arg>...]
#   <py>      py -3 | python3
#   <root>    '...' (anything but ') or bare [A-Za-z0-9_.:+%/-]; not
#             starting with ~ or $ (whose folder it is: Context.own_wiki_py)
#   <command> [a-z][a-z0-9-]*
#   <arg>     <word> [A-Za-z0-9_.:+%-]+ | <option> -[A-Za-z] or
#             --[a-z0-9-]+ (=<word>)? | '<text>': not empty, only
#             _CF_TEXT_ASCII and visible Unicode letters, marks, digits
#   every word, option value and text: not starting with - (but an
#   option), @, ~ or /; no =/, =~ or :/ (but a leading drive X:/); no ..
#   segment; when it holds a /: starting with a letter, digit or ".", no
#   : but a leading drive's, every = followed by a letter, digit or "."
#   (Git Bash drops a leading run of _ + % # , = @ and rewrites the path
#   behind it: '#/x' arrives as #X:/; also k=_/etc and path lists such as
#   a/b:.md). One exception: '@<path>', a pattern file, with a relative
#   path that meets the rules (checked without the @).
# Tokens are separated by ASCII spaces, nothing else; the command as
# hookjson hands it (a newline is ";" by then, refused).

def _cf_tokens(raw: str) -> list[tuple[str, bool]] | str:
    """The command's tokens, (text, quoted), or the reason it can't be
    split: an unclosed quote, a quote inside a word, a quoted token joined
    to other text."""
    out: list[tuple[str, bool]] = []
    i, n = 0, len(raw)
    while True:
        while i < n and raw[i] == " ":
            i += 1
        if i >= n:
            return out
        if raw[i] == "'":
            j = raw.find("'", i + 1)
            if j < 0:
                return "an unclosed quote"
            out.append((raw[i + 1:j], True))
            i = j + 1
            if i < n and raw[i] != " ":
                return "a quoted argument joined to other text"
        else:
            j = raw.find(" ", i)
            j = n if j < 0 else j
            if "'" in raw[i:j]:
                return "a quote inside '%s'" % raw[i:j]
            out.append((raw[i:j], False))
            i = j


def _cf_text_char(c: str) -> bool:
    if c in _CF_TEXT_ASCII:
        return True
    if c < "\x80" or _CF_INVISIBLE.match(c):
        return False
    import unicodedata
    return unicodedata.category(c)[0] in "LMN"


def _cf_value_problem(a: str, v: str) -> str:
    """What keeps v (a word, an option's value, a text or a pattern file's
    path; a the argument as written) out of the call form, or ""."""
    if v[:1] in ("-", "@", "~", "/"):
        return "'%s' starts with '%s'" % (a, v[0])
    s = v[3:] if _CF_DRIVE.match(v) else v
    for bad in ("=/", "=~", ":/"):
        if bad in s:
            return "'%s' holds '%s'" % (a, bad)
    if _CF_DOTDOT.search(v):
        return "'%s' has a '..' segment" % a
    if "/" in v:
        # Git Bash rewrites what looks like a POSIX path or path list in a
        # native program's argument, behind a leading run of punctuation
        # (#/x, +-L/usr), after "=" (k=_/etc) or around ":" (a/b:.md).
        why = _cf_slash_problem(v)
        if why:
            return "'%s' holds a '/' and %s (Git Bash rewrites that as a path)" % (a, why)
    return ""


def _cf_slash_problem(v: str) -> str:
    """For a value holding "/": what makes Git Bash treat it as a path, or
    "". It must start with a letter, digit or "."; hold no ":" but a
    leading drive's; and every "=" must be followed by a letter, digit or
    "."."""
    if not (v[0].isalnum() or v[0] == "."):
        return "starts with '%s'" % v[0]
    if ":" in (v[2:] if _CF_DRIVE.match(v) else v):
        return "a ':' other than a leading drive's"
    for i, c in enumerate(v):
        if c == "=" and not (i + 1 < len(v) and (v[i + 1].isalnum() or v[i + 1] == ".")):
            return "an '=' not followed by a letter, digit or '.'"
    return ""


def _cf_arg_problem(a: str, quoted: bool) -> str:
    """What keeps the argument a (quoted: written as '<a>') out of the
    call form, or ""."""
    if quoted:
        if not a:
            return "an empty argument ''"
        for c in a:
            if not _cf_text_char(c):
                return "'%s' holds %s, which '<text>' may not" % (
                    a, "U+%04X" % ord(c) if c < "!" or c > "~" else "'%s'" % c)
        if a.startswith("@"):
            p = a[1:]
            if not p or _CF_DRIVE.match(p):
                return "the pattern file '%s' needs a relative path" % a
            return _cf_value_problem(a, p)
        return _cf_value_problem(a, a)
    if a.startswith("-"):
        m = _CF_OPTION.fullmatch(a)
        if not m:
            return "'%s' is not an option (-x, --name or --name=<word>)" % a
        return _cf_value_problem(a, m.group(1)) if m.group(1) else ""
    if not _CF_WORD.fullmatch(a):
        return "'%s' is not a plain word (letters, digits, _ . : + %% -); text goes in '...'" % a
    return _cf_value_problem(a, a)


def parse_call_form(raw: str) -> tuple[list[str], None] | tuple[None, str]:
    """(argv, None) for a command in the wiki.py call form, argv as
    wiki.py's sys.argv: the script path (the root's token, unquoted), the
    command, the arguments, quotes removed; (None, reason) for anything
    else. Grammar only: whose wiki.py it is, and what the command may do,
    is Context.wiki_check's."""
    toks = _cf_tokens(raw)
    if isinstance(toks, str):
        return None, toks
    i = next((len(p) for p in _CF_PY if toks[:len(p)] == list(p)), 0)
    if not i:
        return None, "it doesn't start with py -3 or python3"
    if toks[i:i + 4] != _CF_FLAGS:
        return None, "the interpreter's options are not exactly -I -S -X utf8"
    i += 4
    root, quoted = toks[i] if i < len(toks) else ("", False)
    if not norm(root).endswith(WIKI_PY) or root[:1] in ("~", "$") or not (
            quoted or _CF_ROOT_BARE.fullmatch(root)):
        return None, "no <plugin>/scripts/wiki.py after the interpreter's options"
    i += 1
    if i >= len(toks):
        return None, "no command after wiki.py"
    if toks[i][1] or not _CF_COMMAND.fullmatch(toks[i][0]):
        return None, "'%s' after wiki.py is not a command (a plain lowercase word)" % toks[i][0]
    argv = [root, toks[i][0]]
    for a, quoted in toks[i + 1:]:
        problem = _cf_arg_problem(a, quoted)
        if problem:
            return None, problem
        argv.append(a)
    return argv, None


def _loose_root(raw: str, end: int) -> str | None:
    """The token ending at end (the end of /scripts/wiki.py) in raw, its
    quotes removed, for a command the grammar refused: whose wiki.py it
    names. None if a quote before it is missing."""
    if end < len(raw) and raw[end] in "'\"":
        start = raw.rfind(raw[end], 0, end)
        return raw[start + 1:end] if start >= 0 else None
    start = max(raw.rfind(c, 0, end) for c in " \t;&|<>()`'\"") + 1
    return raw[start:end]


def _loose_command(cmd: str, end: int) -> str:
    """The word after the wiki.py token ending at end (cmd normalised),
    quotes removed: the command of a call the grammar refused."""
    m = re.match(r"['\"]?[ \t]*['\"]?([a-z0-9-]*)", cmd[end:])
    return m.group(1) if m else ""


class Context:
    """What the checks share for one call: the plugin folder in every
    spelling, the wiki root and what the source files say. Each part is
    loaded once, when a check first needs it; the realpath forms
    (_resolve, roots) only when a write check, a shell check or
    agent_only_read needs them, so harmless, MCP and git push calls touch
    no path."""

    __slots__ = ("call", "plugin", "plugin_forms", "protected_paths", "home_prefixes", "_homes",
                 "_given_homes", "_above",
                 "_resolved", "_guard_forms", "_plugins_root_re", "_copilot_home", "_roots",
                 "_wiki_root", "_sources", "_scripts", "_cwd_top", "_wiki_check")

    call: HookCall
    plugin: str
    # The plugin folder as given (C.PLUGIN) in every spelling: what
    # allowed_script matches, never its realpath forms (a loosening there).
    plugin_forms: list[str]
    protected_paths: list[str]
    home_prefixes: list[str]
    # Home in its spellings (normalised): home, drive and slash forms.
    _homes: list[str]
    # Home as given, in its spellings (_homes gains the realpath forms
    # with above); above: home and the wiki root, given and realpath.
    _given_homes: list[str]
    _above: list[str] | None
    # Filled once by _resolve: plugin_forms plus the plugin's realpath
    # forms; the moved plugins folder (_plugins_root) and COPILOT_HOME's
    # folder in every spelling, each matched up to the end of a name, as
    # .claude/plugins is; None if there is none. _resolve also adds the
    # realpath forms of the plugin and its clone to protected_paths.
    _resolved: bool
    _guard_forms: list[str]
    _plugins_root_re: re.Pattern[str] | None
    _copilot_home: re.Pattern[str] | None
    # The filesystem roots and the agent_only ones among them, with their
    # realpath forms (roots).
    _roots: tuple[list[str], list[str]] | None
    _wiki_root: str | None
    _sources: Sources | None
    # allowed_script's answers, by command.
    _scripts: dict[str, tuple[str, str] | None]
    # The call's working folder's git top level ("" if none), and
    # wiki_check's answer, once each.
    _cwd_top: str | None
    _wiki_check: tuple[list[str] | None, str | None] | None

    def __init__(self, call: HookCall) -> None:
        self.call = call
        self._wiki_root = None
        self.plugin = C.PLUGIN
        p = norm(self.plugin)
        forms = forms3(p)
        # A plugin that runs from plugins/wiki of a git clone (the cloud
        # setup script's, a local checkout): the clone is protected as the
        # plugin is, so a session can't check out another commit or edit
        # .git/ to change its own guard.
        top = p[: -len("/plugins/wiki")]
        clone: list[str] = []
        if p.endswith("/plugins/wiki") and top and os.path.exists(
                native(self.plugin[: len(top)]) + "/.git"):
            clone = forms3(top)
        home = norm(C._home())
        self._homes = forms3(home) if home else []
        self._given_homes = list(self._homes)
        self._above = None
        forms += self.tilde_forms(forms)
        clone += self.tilde_forms(clone)
        self.plugin_forms = forms
        self.home_prefixes = [h + "/" for h in self._homes] + [
            "~/", "$home/", "${home}/", "$env:userprofile/", "${env:userprofile}/"]
        self.protected_paths = []
        for f in forms:
            self.protected_paths += [f + "/scripts", f + "/hooks", f + "/sources"]
        self.protected_paths += ["plugins/wiki/scripts", "plugins/wiki/hooks", "plugins/wiki/sources",
                                 ".claude/sources", ".claude/settings",
                                 # Files that run code later: git hooks and config, MCP
                                 # servers, skills and agents (their frontmatter hooks).
                                 # .claude/skills: the wiki's own only, see wiki_skills.
                                 # Copilot CLI's: _SEGMENTS.
                                 ".git/hooks", ".git/config", ".mcp.json", ".claude/agents"]
        self.protected_paths += clone
        self._resolved = False
        self._guard_forms = forms
        self._plugins_root_re = None
        self._copilot_home = None
        self._roots = None
        self._sources = None
        self._scripts = {}
        self._cwd_top = None
        self._wiki_check = None

    def tilde_forms(self, fs: list[str]) -> list[str]:
        """Each of fs under home written with ~/ instead."""
        return ["~/" + f[len(hf) + 1:] for f in fs for hf in self._homes if f.startswith(hf + "/")]

    def _resolve(self) -> None:
        """Once, for the checks that match paths (protected_hit,
        guard_forms): the plugin's realpath, so an 8.3 CLAUDE_PLUGIN_ROOT
        and the long path, or a symlink and its target, are one folder; the
        clone above that realpath when it has .git; the moved plugins
        folder and COPILOT_HOME's folder. Forms are added, never replaced:
        nothing refused before passes."""
        if self._resolved:
            return
        self._resolved = True
        self.above()  # home's realpath forms into _homes and home_prefixes
        rp = real_path(self.plugin)
        real = [f for f in forms3(norm(rp)) if f not in self.plugin_forms] if rp else []
        real += [f for f in self.tilde_forms(real) if f not in self.plugin_forms]
        self._guard_forms = self.plugin_forms + real
        for f in real:
            self.protected_paths += [f + "/scripts", f + "/hooks", f + "/sources"]
        if norm(rp).endswith("/plugins/wiki") and os.path.exists(rp[: -len("/plugins/wiki")] + "/.git"):
            top = forms3(norm(rp[: -len("/plugins/wiki")]))
            self.protected_paths += [f for f in top + self.tilde_forms(top) if f not in self.protected_paths]
        roots = self._plugins_root(self._guard_forms, self._given_homes)
        self._plugins_root_re = self.name_pattern(roots, "")
        self._copilot_home = self.name_pattern(self._copilot_home_forms(), "/" + _COPILOT_ENTRIES)

    @staticmethod
    def name_pattern(forms: list[str], tail: str) -> re.Pattern[str] | None:
        """Any of forms (longest first), then tail, up to the end of a name;
        None for no forms."""
        if not forms:
            return None
        return re.compile("(?:" + "|".join(re.escape(f) for f in sorted(set(forms), key=len, reverse=True))
                          + ")" + tail + _NAME_END)

    @property
    def guard_forms(self) -> list[str]:
        """The plugin folder in every spelling, its realpath forms too:
        what a write path or a command may not name."""
        self._resolve()
        return self._guard_forms

    def safe_folder(self, x: str) -> bool:
        """False for a folder too wide to match as text: not absolute,
        with dots, a drive or filesystem root, home or a folder above it,
        the wiki root or a folder above it ("above" by name, as in
        _plugins_root), home and the wiki each also as its realpath. For
        realpath forms, which are dropped when unsafe, and COPILOT_HOME."""
        if not x or not C.is_abs(x) or C.has_dots(x) or _FS_ROOT.fullmatch(x):
            return False
        return not any(re.match(re.escape(x) + _NAME_END, a) for a in self.above())

    def above(self) -> list[str]:
        """Home and the wiki root in every spelling, each also as its
        realpath (a junction, symlink or 8.3 name resolved): the folders no
        folder matched as text may be or be above. Once; it also adds
        home's realpath forms to _homes and home_prefixes, so ~/ and the
        user's ~/.claude/skills are known through them too."""
        if self._above is None:
            home = C._home()
            real = [f for f in forms3(norm(real_path(home))) if f not in self._homes] if home else []
            self._homes = self._homes + real
            self.home_prefixes = self.home_prefixes + [h + "/" for h in real]
            wiki = self.wiki_root
            ws = forms3(norm(wiki)) if wiki else []
            ws += [f for f in forms3(norm(real_path(wiki))) if f not in ws] if wiki else []
            self._above = self._homes + ws
        return self._above

    def home_spellings(self, xs: list[str]) -> list[str]:
        """Each of xs under home written with ~ and the home variables
        (_HOME_VARS), each variable bare or in double quotes."""
        out: list[str] = []
        for x in xs:
            for hf in self._homes:
                if x.startswith(hf + "/"):
                    rest = x[len(hf):]
                    out.append("~" + rest)
                    out += [h + rest for n in _HOME_VARS for h in (n, '"' + n + '"')]
        return out

    def _copilot_home_forms(self) -> list[str]:
        """COPILOT_HOME's folder in every spelling, realpath forms too, or
        [] when unset or when it fails safe_folder: relative, with dots, a
        filesystem root, home, the wiki or a folder above either (its
        realpath forms likewise, each dropped alone). The variable's own
        spellings are in _SEGMENTS, set or not; ~/.copilot is protected
        either way."""
        v = os.environ.get("COPILOT_HOME", "")
        r = norm(C.expand(v)) if v else ""
        if not r or not all(self.safe_folder(x) for x in forms3(r)):
            return []
        xs = forms3(r)
        xs += [x for x in forms3(norm(real_path(C.expand(v)))) if x not in xs and self.safe_folder(x)]
        return xs + self.home_spellings(xs)

    def _plugins_root(self, forms: list[str], homes: list[str]) -> list[str]:
        """The plugins folder that CLAUDE_CODE_PLUGIN_CACHE_DIR, or
        CLAUDE_CONFIG_DIR's plugins, names, in every spelling, when this
        plugin is installed in it: outside .claude the .claude/plugins
        segment doesn't reach it, and the plugins beside this one run code
        in every session too. Only when the plugin's path is exactly
        <root>/cache/<marketplace>/<plugin>/<version> or
        <root>/<marketplace>/<plugin>/<version>, and never home or a
        folder above it, the wiki root or a folder above it, or a drive or
        filesystem root: protecting one would refuse nearly every call.
        "Above" goes by name, as the root is matched: /srv/cc is above
        "/srv/cc wikis" (a space ends the name), not above /srv/cc-wikis.
        Its spellings: as written; its realpath (an 8.3 or symlinked
        folder), each realpath form held to the same rules and dropped
        alone; under home with ~/ and the home variables (_HOME_VARS);
        through the variable that named it ($claude_config_dir/plugins,
        $env:claude_code_plugin_cache_dir, braced too); each variable bare
        or in double quotes. All normalised, as the text they are matched
        against is."""
        config = os.environ.get("CLAUDE_CONFIG_DIR", "")
        values = [(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR", ""), "claude_code_plugin_cache_dir", "")]
        if config:
            values.append((config + "/plugins", "claude_config_dir", "/plugins"))
        out: list[str] = []
        for v, var, tail in values:
            r = norm(C.expand(v)) if v else ""
            if not r or not C.is_abs(r) or C.has_dots(r) or _FS_ROOT.fullmatch(r):
                continue
            rs = forms3(r)
            real = [x for x in forms3(norm(real_path(C.expand(v)))) if x not in rs]
            if not any(_CACHE_LAYOUT.fullmatch(f[len(x) + 1:]) for f in forms for x in rs + real
                       if f.startswith(x + "/")):
                continue
            wiki = norm(self.wiki_root)
            above = homes + (forms3(wiki) if wiki else [])
            if any(re.match(re.escape(x) + _NAME_END, a) for a in above for x in rs):
                continue
            rs += [x for x in real if self.safe_folder(x)]
            out += rs + self.home_spellings(rs)
            out += [h + tail for n in ("$" + var, "${" + var + "}", "$env:" + var, "${env:" + var + "}")
                    for h in (n, '"' + n + '"')]
        return out

    @property
    def wiki_root(self) -> str:
        if self._wiki_root is None:
            self._wiki_root = self._find_wiki_root()
        return self._wiki_root

    def _find_wiki_root(self) -> str:
        d = os.environ.get("CLAUDE_PROJECT_DIR", "")
        if d and os.path.isdir(native(d)):
            return native(d)
        return self.cwd_top()

    def cwd_top(self) -> str:
        """The git top level of the call's working folder, "" if none."""
        if self._cwd_top is None:
            self._cwd_top = ""
            cwd = self.call.cwd
            if cwd and os.path.isdir(native(cwd)):
                import subprocess
                try:
                    r = subprocess.run(["git", "-C", native(cwd), "rev-parse", "--show-toplevel"],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, check=False)
                except OSError:
                    return ""
                if r.returncode == 0:
                    self._cwd_top = r.stdout.decode("utf-8", errors="surrogateescape").rstrip("\n")
        return self._cwd_top

    @property
    def sources(self) -> Sources:
        """Every source file, for shell, write and MCP calls (Sources)."""
        if self._sources is None:
            self._sources = Sources(self)
        return self._sources

    @property
    def broken(self) -> str:
        return self.sources.broken

    # Paths.

    @staticmethod
    def root_forms(inst: str) -> list[str]:
        out: list[str] = []
        for r in C.values(inst, "roots"):
            if not r:
                continue
            x = norm(C.expand(r))
            w = norm(r)
            if len(w) > 1 and w.endswith("/"):
                w = w[:-1]
            out += [w, x]
            if w.startswith("~/"):
                out += ["$home/" + w[2:], "$env:userprofile/" + w[2:]]
            for f in (drive_form(x), slash_form(x)):
                if f is not None:
                    out.append(f)
        return out

    def real_root_forms(self, values: Iterable[str]) -> list[str]:
        """The realpath forms of roots as a contract gives them (a symlinked
        or 8.3 root resolved), each that passes safe_folder."""
        out: list[str] = []
        for r in values:
            if r and C.is_abs(norm(C.expand(r))):
                out += [x for x in forms3(norm(real_path(C.expand(r)))) if x not in out and self.safe_folder(x)]
        return out

    def roots(self) -> tuple[list[str], list[str]]:
        """The filesystem roots (Sources.roots) and the agent_only ones
        among them (Sources.agent_roots), each followed by the realpath
        forms of all; computed once, for the shell and write checks."""
        if self._roots is None:
            s = self.sources
            rs, ag = list(s.roots), list(s.agent_roots)
            rs += self.real_root_forms(r for r, _ in s.raw_roots)
            ag += self.real_root_forms(r for r, agent in s.raw_roots if agent)
            self._roots = (rs, ag)
        return self._roots

    def path_forms(self, v: str) -> list[str]:
        """abs_path(v), then the realpath forms of the same path (made
        absolute against the call's cwd, not lowercased): a symlink or an
        8.3 name resolved, so a link into a protected folder or a root is
        caught. Also with each name's trailing dots and spaces dropped
        (win_strip), as Win32 opens it: .github/mcp.json. is
        .github/mcp.json (on every system, so the decision doesn't depend
        on it; on Linux a stricter one). And a Windows device or local
        share spelling (local_path) as the plain path, resolved as it is.
        Added, never in place of abs_path."""
        a = self.abs_path(v)
        if not a:
            return [a]
        lv = local_path(v)
        x = C.expand(lv)
        if not C.is_abs(norm(x)):
            x = C.expand(self.call.cwd + "/" + x)
        out = [a]
        out += [f for f in (self.abs_path(lv),) if f not in out]
        out += [f for f in [win_strip(f) for f in out] if f not in out]
        if os.name == "nt":
            x = win_strip(x)
        return out + [f for f in forms3(norm(real_path(x))) if f not in out]

    def abs_path(self, v: str) -> str:
        p = norm(C.expand(v))
        if not p:
            return ""
        if not C.is_abs(p):
            p = norm(self.call.cwd) + "/" + p
        s: list[str] = []
        for i, f in enumerate(p.split("/")):
            if f == "" and i > 0:
                continue
            if f == ".":
                continue
            if f == "..":
                if len(s) > 1:
                    s.pop()
                continue
            s.append(f)
        return "/".join(s) or "/"

    def agent_only_read_roots(self) -> list[str]:
        """The roots of every instance of an agent_only type, for Read, Grep
        and Glob: found from the contracts' agent_only line, without reading
        every source file."""
        types: list[str] = []
        for f in (glob_files(self.plugin + "/sources", "SOURCE.md")
                  + glob_files(self.wiki_root + "/.claude/sources/types", "SOURCE.md")):
            if any(_AGENT_ONLY.fullmatch(ln) for ln in C._lines(f)):
                t = f[: -len("/SOURCE.md")].rsplit("/", 1)[-1]
                if C.NAME_RE.fullmatch(t):
                    types.append(t)
        if not types:
            return []
        type_re = re.compile(r"type:\s*(" + "|".join(types) + r")\s*")
        roots: list[str] = []
        raws: list[str] = []
        for f in glob_files(C.instance_dir(self.wiki_root)):
            if any(type_re.fullmatch(ln) for ln in C._lines(f)):
                roots += self.root_forms(f)
                raws += C.values(f, "roots")
        # Their realpath forms after all given ones, only when there is a root.
        if any(r.strip(" \t\n\v\f\r") for r in roots):
            roots += self.real_root_forms(raws)
        return roots

    def protected_hit(self, text: str) -> str:
        """The first protected path text (normalised) names, or "": a
        protected path anywhere in it, the moved plugins folder,
        COPILOT_HOME's protected entries, or a protected segment
        (.claude/plugins, Copilot's: _SEGMENTS)."""
        self._resolve()
        hit = contains_any(text, self.protected_paths)
        if hit:
            return hit
        for pat in (self._plugins_root_re, self._copilot_home, _SEGMENTS):
            m = pat.search(text) if pat else None
            if m:
                return m.group()
        return _SKILLS if self.wiki_skills(text) else ""

    def wiki_skills(self, text: str) -> bool:
        """True if text names .claude/skills other than the user's
        ~/.claude/skills (in any home spelling, with no ".." after it)."""
        i = text.find(_SKILLS)
        while i >= 0:
            if not self._user_skills(text, i):
                return True
            i = text.find(_SKILLS, i + 1)
        return False

    def _user_skills(self, text: str, i: int) -> bool:
        rest = text[i + len(_SKILLS):]
        m = _PATH_END.search(rest)
        if ".." in (rest[:m.start()] if m else rest):
            return False
        before = text[:i]
        for h in self.home_prefixes:
            if before.endswith(h):
                j = len(before) - len(h)
                if j == 0 or text[j - 1] in _SKILLS_BEFORE:
                    return True
        return False

    def under_root(self, path: str) -> str:
        for r in self.roots()[0]:
            if r and (path == r or path.startswith(r + "/")):
                return r
        return ""

    # Script calls. cmd is normalised.

    @staticmethod
    def script_path(cmd: str) -> str | None:
        if not _PLAIN.fullmatch(cmd):
            return None
        m = _SCRIPT_QUOTED.fullmatch(cmd) or _SCRIPT_BARE.fullmatch(cmd)
        if not m or not m.group(1):
            return None
        s = m.group(1)
        if s.startswith("./"):
            s = s[2:]
        if C.has_dots(s):
            return None
        return s

    def allowed_script(self, cmd: str) -> tuple[str, str] | None:
        """(contract, script name) of a plain call of an allowed script, or
        None. A core script gives ("", its name). Remembered per command."""
        if cmd not in self._scripts:
            self._scripts[cmd] = self._allowed_script(cmd)
        return self._scripts[cmd]

    def _allowed_script(self, cmd: str) -> tuple[str, str] | None:
        s = self.script_path(cmd)
        if s is None:
            return None
        rel = ""
        for f in self.plugin_forms:
            if f and s.startswith(f + "/"):
                rel = s[len(f) + 1:]
                break
        if rel:
            if rel in CORE_SCRIPTS:
                return ("", rel.rsplit("/", 1)[-1])
            if not (rel.startswith("sources/") and rel.endswith(".sh") and "/" in rel[len("sources/"):]):
                return None
            c = "%s/sources/%s/SOURCE.md" % (self.plugin, rel.split("/")[1])
        else:
            if not self.wiki_root:
                return None
            w = norm(self.wiki_root)
            rel = s
            for pre in (w, drive_form(w), slash_form(w), "."):
                if pre is None:
                    continue
                if s.startswith(pre + "/"):
                    rel = s[len(pre) + 1:]
                    break
            pre = ".claude/sources/types/"
            if not (rel.startswith(pre) and rel.endswith(".sh") and "/" in rel[len(pre):]):
                return None
            c = "%s/.claude/sources/types/%s/SOURCE.md" % (self.wiki_root, rel.split("/")[3])
        name = rel.rsplit("/", 1)[-1]
        if rel.count("/") != (2 if rel.startswith("sources/") else 4):
            return None
        if not _SCRIPT_NAME.fullmatch(name):
            return None
        if not os.path.isfile(c):
            return None
        if name not in [lower(x) for x in C.list_(c, "scripts")]:
            return None
        return (c, name)

    def bash_script(self, cmd: str) -> tuple[str, str] | None:
        """allowed_script(cmd) for a Bash call, None for PowerShell: the
        wiki's scripts run only through the Bash tool (Git Bash)."""
        if self.call.shell != "bash":
            return None
        return self.allowed_script(cmd)

    # wiki.py calls.

    def own_wiki_py(self, path: str) -> bool:
        """True if path, a call form's script token unquoted, is this
        plugin's wiki.py: <root>/scripts/wiki.py, root the plugin folder
        as given (C.PLUGIN) or its realpath. On Windows a drive path (the
        normalised forms; Git Bash's /c/... is not one: PowerShell would
        open \\c\\... on the current drive); elsewhere the whole path
        exactly, <root>/scripts/wiki.py with an absolute root (case and
        backslashes matter there). Never ~ or a variable."""
        if path[:1] in ("~", "$") or not norm(path).endswith(WIKI_PY):
            return False
        root = path[: -len(WIKI_PY)]
        if os.name == "nt":
            r = norm(root)
            return bool(_CF_DRIVE.match(r)) and r in self.guard_forms
        rp = real_path(self.plugin)
        return root.startswith("/") and path in [r + WIKI_PY for r in (self.plugin, rp) if r]

    def wiki_call(self) -> list[str] | None:
        """The call's argv (parse_call_form's) when it is a valid wiki.py
        call: wiki_check found nothing to refuse. None otherwise."""
        argv, why = self.wiki_check()
        return argv if why is None else None

    def wiki_check(self) -> tuple[list[str] | None, str | None]:
        """For a shell command naming a token that ends in
        /scripts/wiki.py: (argv, None) when it is a call this guard
        allows, else (None, the reason to refuse it). (None, None) for any
        other call. Once per call (the command doesn't change). In order:
        guard-canary; a command no tool call may run (hook,
        install-source-file, preflight, any other not in MODEL_CALLABLE);
        a wiki.py that isn't this plugin's; the grammar; a call run outside
        the wiki; run's type and wrapper."""
        if self._wiki_check is None:
            self._wiki_check = self._check_wiki_call()
        return self._wiki_check

    def _check_wiki_call(self) -> tuple[list[str] | None, str | None]:
        call = self.call
        if call.kind != "shell":
            return None, None
        cmd = norm(call.command)
        m = _WIKI_PY_TOKEN.search(cmd)
        if not m:
            return None, None
        argv, why = parse_call_form(call.command)
        if argv is not None and call.tab:
            argv, why = None, "a tab, which a shell keeps inside '...' and the guard sees as a space"
        command = argv[1] if argv is not None else _loose_command(cmd, m.end())
        if command == "guard-canary":
            return None, CANARY
        if command in _NOT_CALLABLE or (argv is not None and command not in MODEL_CALLABLE):
            return None, ("wiki.py %s can't be run from a tool call: %s. A session runs only: %s." % (
                command, _NOT_CALLABLE.get(command, "it is not one of the plugin's commands for a "
                                                    "session"), " ".join(sorted(MODEL_CALLABLE))))
        if argv is not None and any(a == "--plugin" or a.startswith("--plugin=") for a in argv[2:]):
            return None, ("wiki.py %s with --plugin: the plugin folder is the one wiki.py runs from; "
                          "leave --plugin out." % command)
        root = argv[0] if argv is not None else _loose_root(call.command, m.end())
        if root is not None and not self.own_wiki_py(root):
            return None, ("'%s' is not this plugin's wiki.py. Run the wiki's scripts from the plugin "
                          "folder the session names." % root)
        if argv is None:
            return None, ("the wiki.py call is not in the call form: %s. Write it as <py> -I -S -X "
                          "utf8 '<plugin>/scripts/wiki.py' <command> <arguments> (<py>: py -3 or "
                          "python3), one call per tool call, each argument a plain word, an option "
                          "or '<text>'; anything else goes in a file passed as '@<path>'." % why)
        if not self.wiki_root or not same_folder(self.cwd_top(), self.wiki_root):
            return None, ("the wiki.py call runs in '%s', which is not in this wiki ('%s'). Run it "
                          "from the wiki's folder." % (call.cwd, self.wiki_root))
        if command == "run":
            why = self.run_problem(argv[2:])
            if why:
                return None, why
        return argv, None

    def run_problem(self, args: list[str]) -> str:
        """What keeps `wiki.py run <args>` from running a wrapper the
        type's contract lists in scripts: (standard or local type, as
        wiki.py finds it, .sh or .py), or ""."""
        if len(args) < 2:
            return "wiki.py run needs <type> <wrapper> [<arg>...]."
        t, wrapper = args[0], args[1]
        try:
            c = C.contract(self.wiki_root, t, self.plugin)
        except C.ContractError as e:
            return "wiki.py run: %s." % e
        if not _WRAPPER.fullmatch(wrapper) or wrapper not in C.list_(c, "scripts"):
            return ("wiki.py run: '%s' is not a script of type '%s' (its contract's scripts: list)."
                    % (wrapper, t))
        return ""

    def diagnostic_ok(self, cmd: str) -> bool:
        if "--output" in cmd:
            return False
        if _DIAG_GIT.fullmatch(cmd):
            return True
        argv = self.wiki_call()
        if argv is not None:
            return len(argv) > 2 and argv[1] == "sources" and argv[2] in ("list", "show", "contract")
        if self.allowed_script(cmd) is None:
            return False
        if not (self.script_path(cmd) or "").endswith("/scripts/sources.sh"):
            return False
        return bool(_DIAG_SOURCES.search(cmd))

    def shell_exempt(self, cmd: str) -> bool:
        """True for a shell command the checks after agent_only_ops let
        through: a read-only diagnostic while a source file is broken
        (broken_sources let it pass), a plain call of an allowed script,
        or a valid wiki.py call (any shell tool)."""
        return bool(self.broken) or self.bash_script(cmd) is not None or self.wiki_call() is not None

    @staticmethod
    def main_session_op(cmd: str) -> str:
        """The third word of `bash <script> <key> <op> ...`, or "" unless the
        key and the operation are plain words. Like sed -E, the script word
        is the longest match of "..." or a word."""
        m = _OP_PREFIX.match(cmd)
        rest = cmd
        if m:
            i = m.end()
            ends = [x.end() for x in (_OP_QUOTED.match(cmd, i), _OP_BARE.match(cmd, i)) if x]
            if ends:
                rest = cmd[max(ends):]
        return Context.op_of(re.split("[ \t\n]+", rest.strip(" \t\n")))

    @staticmethod
    def op_of(fields: list[str]) -> str:
        """fields[1], the operation of a wrapper's <key> <op> ..., or ""
        unless the key and the operation are plain words, so quotes or a
        backslash (a slash after norm) can't make the guard read a
        different operation than the script gets."""
        if len(fields) < 2 or not C.NAME_RE.fullmatch(fields[0]) or not _OP.fullmatch(fields[1]):
            return ""
        return fields[1]

    def chained_message(self, cmd: str) -> str | None:
        """For a command that would be an allowed script call but for ; & |
        < > $ or a backtick: a message naming the character, else None.
        Only words the message: the command is refused either way."""
        m = _CHAIN_CHAR.search(cmd)
        if not m:
            return None
        plain = _CHAIN_CHAR.sub("", cmd)
        got = self.allowed_script(plain)
        if got is None:
            return self.chained_part_message(cmd, m.group())
        c, name = got
        ch = "a backtick" if m.group() == "`" else "'%s'" % m.group()
        how = ""
        if c:  # a contract's wrapper, not a core script
            t = c[: -len("/SOURCE.md")].rsplit("/", 1)[-1]
            if any("pattern file" in ln.lower() for ln in C._lines(c)):
                how = " For an argument that needs one (e.g. a regex), see %s's SOURCE.md on pattern files." % t
            else:
                how = " For an argument that needs one, see %s's SOURCE.md." % t
        return ("the call of %s contains %s. A script call must be plain: no ; & | < > $ or "
                "backtick, one call per Bash call.%s" % (name, ch, how))

    def chained_part_message(self, cmd: str, ch: str) -> str | None:
        """For a command one part of which, between ; & | < > $ or
        backticks, is an allowed script call (`git commit ... && bash
        <plugin>/scripts/sources.sh due`): a message saying the script needs
        a call of its own, else None. ch is the command's first such
        character. Only words the message, as chained_message."""
        for part in _CHAIN_CHAR.split(cmd):
            got = self.allowed_script(part)
            if got is not None:
                name = got[1]
                return ("the call of %s is chained to another command (%s). A script call must "
                        "be plain: no ; & | < > $ or backtick, one call per Bash call. Run %s "
                        "as a Bash call of its own." % (
                            name, "a backtick" if ch == "`" else "'%s'" % ch, name))
        return None


class Sources:
    """Every source file, read once per call: the contracts' guard words,
    the roots of filesystem instances (and of agent_only ones among them),
    raw_roots the roots as the instances give them, each with True for an
    agent_only one (for their realpath forms, Context.roots), the reader
    bindings (limits: {tool: {(field, value): [keys]}}, free:
    tools bound without a limit, named: every MCP tool a reader list names,
    even in an item that doesn't parse), and broken, the
    message for the first file that can't be used ("" if none)."""

    __slots__ = ("broken", "guard_words", "roots", "agent_roots", "raw_roots", "limits", "free", "named")

    broken: str
    guard_words: list[str]
    roots: list[str]
    agent_roots: list[str]
    raw_roots: list[tuple[str, bool]]
    limits: dict[str, dict[tuple[str, str], list[str]]]
    free: set[str]
    named: set[str]

    def __init__(self, ctx: Context) -> None:
        self.broken = ""
        self.guard_words = []
        self.roots = []
        self.agent_roots = []
        self.raw_roots = []
        self.limits = {}
        self.free = set()
        self.named = set()
        plugin, wiki_root = ctx.plugin, ctx.wiki_root
        # A folder that can't be listed is broken, not empty.
        folders = [plugin + "/sources"]
        if wiki_root:
            folders += [wiki_root + "/.claude/sources/types", C.instance_dir(wiki_root)]
        for d in folders:
            if not listable(d):
                self.set_broken(d, "the folder can't be read")
        contracts = glob_files(plugin + "/sources", "SOURCE.md")
        if wiki_root:
            contracts += glob_files(wiki_root + "/.claude/sources/types", "SOURCE.md")
        for c in contracts:
            if not C.has_fm(c):
                self.set_broken(c, "no frontmatter block (%s)" % first_line(c))
                continue
            self.guard_words += [lower(w) for w in C.list_(c, "guard_words")]
        if not wiki_root:
            return
        d = C.instance_dir(wiki_root)
        for k in C.instances(wiki_root):
            f = d + "/" + k + ".md"
            # Validation requires kebab-case keys anyway.
            if not C.NAME_RE.fullmatch(k):
                self.set_broken(f, "its name isn't a kebab-case instance key")
                continue
            if not C.has_fm(f):
                self.set_broken(f, "no frontmatter block (%s)" % first_line(f))
                continue
            t = C.field(f, "type")
            try:
                c = C.contract(wiki_root, t)
            except C.ContractError as e:
                self.set_broken(f, str(e))
                continue
            access = C.field(c, "access")
            if access == "tools":
                self.add_reader(f, k)
            if access != "filesystem":
                continue
            if not C.values(f, "roots"):
                self.set_broken(f, "a filesystem instance (type %s) with no roots" % t)
                continue
            self.roots += ctx.root_forms(f)
            agent = C.field(c, "agent_only") == "yes"
            if agent:
                self.agent_roots += ctx.root_forms(f)
            self.raw_roots += [(r, agent) for r in C.values(f, "roots")]

    def add_reader(self, f: str, k: str) -> None:
        """An access: tools instance's reader list (reader_deny becomes deny
        rules, not a guard check)."""
        items = C.list_(f, "reader")
        for s in items:
            self.named.update(C.MCP_NAME.findall(s))
        for s in items:
            p = C.reader_item(s)
            if p is None:
                self.set_broken(f, "reader item '%s' doesn't parse" % s)
                continue
            _, tool, fld, val = p
            if not tool.startswith("mcp__"):
                continue
            if fld:
                self.limits.setdefault(tool, {}).setdefault((fld, val), []).append(k)
            else:
                self.free.add(tool)

    def set_broken(self, f: str, reason: str) -> None:
        if self.broken:
            return
        self.broken = (
            "source file '%s' can't be used: %s. Until it is fixed, shell commands and Write/Edit "
            "are refused (fail closed), except git status/log/diff/show and sources.sh "
            "list/show/contract; Read still works on the file. The user fixes it with "
            "install-source-file.sh or an editor, outside Claude." % (f, reason))


def same_folder(a: str, b: str) -> bool:
    """True if a and b are one existing folder (a symlink, junction or 8.3
    name and its target too); False for "" or on any error."""
    try:
        return bool(a and b) and os.path.samefile(native(a), native(b))
    except (OSError, ValueError):
        return False


def source_script(s: str) -> bool:
    """case */sources/*/*.sh (a shell * also matches "/")."""
    i = s.find("/sources/")
    while i >= 0:
        rest = s[i + len("/sources/"):]
        if rest.endswith(".sh") and "/" in rest[:-3]:
            return True
        i = s.find("/sources/", i + 1)
    return False


# The checks. Each takes the call (hookjson.HookCall) and the Context and
# returns the reason to refuse the call, or None. They run in CHECKS order,
# the first reason wins, and a call no check refuses is allowed. A check
# looks at the context only for the kinds of call it covers, so a call loads
# only what its checks need: git push and Read/Grep/Glob never read every
# source file.

def no_push(call: HookCall, ctx: Context) -> str | None:
    """git push in a shell command, or any tool of a GitHub MCP server
    (push_files, merge_pull_request and the like push past git). First, so
    no exception can let one through."""
    if call.kind == "mcp":
        server = call.tool[len("mcp__"):].split("__", 1)[0]
        if "github" in lower(server):
            return ("%s is a GitHub tool, and GitHub tools are not allowed in wiki sessions "
                    "(they can push). Commit locally; the user pushes.%s" % (call.tool, save_hint(ctx)))
        return None
    if call.kind != "shell":
        return None
    if _PUSH.search(_STASH_PUSH.sub("git stash", norm(call.command))):
        return "git push is not allowed in wiki sessions. Commit locally; the user pushes.%s" % save_hint(ctx)
    return None


def save_hint(ctx: Context) -> str:
    """" Or run /wiki:save." when saving is on for the wiki: its
    .claude/settings.wiki.json in the working tree is a regular file (not a
    FIFO, which open would wait on) that parses as a JSON object whose
    "save" object has "enabled": true. Wording only (the push is refused
    either way), so the working-tree copy is enough (save.sh reads HEAD's);
    any error gives ""."""
    root = ctx.wiki_root
    if not root:
        return ""
    f_path = root + "/.claude/settings.wiki.json"
    try:
        if not os.path.isfile(f_path):
            return ""
        with open(f_path, "rb") as f:
            data: object = json.loads(f.read(65536))
    except (OSError, ValueError, RecursionError):
        return ""
    sec = data.get("save") if isinstance(data, dict) else None
    if isinstance(sec, dict) and sec.get("enabled") is True:
        return " Or run /wiki:save."
    return ""


def no_gh_write(call: HookCall, ctx: Context) -> str | None:
    """A shell command running gh with a subcommand that can write to
    GitHub past git (api, pr, repo, release, workflow, secret, variable,
    gist): the same protection as no_push, so right after it. A plain call
    of an allowed script (a source's wrapper around gh) or a valid wiki.py
    call (wiki.py run <type> gh.sh ...) passes."""
    if call.kind != "shell":
        return None
    cmd = norm(call.command)
    if not _GH_CMD.search(cmd) or ctx.bash_script(cmd) is not None or ctx.wiki_call() is not None:
        return None
    return ("gh api, pr, repo, release, workflow, secret, variable and gist are not allowed "
            "in wiki sessions: they can write to GitHub past git. Commit locally; the user "
            "pushes. A source reads GitHub only through its wrapper (see its SOURCE.md).")


def shell_has_command(call: HookCall, ctx: Context) -> str | None:
    """A shell call without a command (fail closed)."""
    if call.kind == "shell" and not call.command:
        return "%s call without a command; refusing (fail closed)." % call.tool
    return None


def write_has_path(call: HookCall, ctx: Context) -> str | None:
    """A write call without file_path (fail closed)."""
    if call.kind == "write" and not call.paths:
        field = "notebook_path" if call.tool == "NotebookEdit" else "file_path"
        return "%s call without %s; refusing (fail closed)." % (call.tool, field)
    return None


def known_tool(call: HookCall, ctx: Context) -> str | None:
    """A tool the guard doesn't classify (fail closed)."""
    if call.kind == "unknown":
        return ("tool '%s' is not known to the wiki guard; refusing (fail closed). If it is "
                "safe, it is added to the guard's list in wiki-tools." % call.tool)
    return None


def nested_claude(call: HookCall, ctx: Context) -> str | None:
    """A shell command that starts a nested claude session: it would run
    without this guard's settings, or change the plugins."""
    if call.kind == "shell" and _CLAUDE_CMD.search(norm(call.command)):
        return ("starting a nested Claude session (claude) is not allowed in wiki sessions. "
                "The user runs claude in a terminal.")
    return None


def wiki_form(call: HookCall, ctx: Context) -> str | None:
    """A shell command naming a token that ends in /scripts/wiki.py and
    isn't a call this guard allows (Context.wiki_check says why: the
    canary, a command no tool call may run, a lookalike, the grammar, the
    working folder, run's type or wrapper); and in the main session, run
    of an agent_only type's wrapper with an operation not in its
    main_ops (as agent_only_ops for the plain bash call)."""
    if call.kind != "shell":
        return None
    argv, why = ctx.wiki_check()
    if why is not None:
        return why
    if argv is None or argv[1] != "run" or call.subagent or ctx.broken:
        return None
    try:
        c = C.contract(ctx.wiki_root, argv[2], ctx.plugin)
    except C.ContractError as e:  # wiki_check found the contract: not reached
        return str(e)
    if C.field(c, "agent_only") != "yes":
        return None
    wop = Context.op_of(argv[4:6])
    ops = C.list_(c, "main_ops")
    if wop in [lower(o) for o in ops]:
        return None
    return ("'%s' of %s reads the source itself; only subagents may (the main "
            "session may call: %s). Dispatch an agent, as /wiki:research does."
            % (wop or "?", argv[3], " ".join(ops)))


def agent_only_read(call: HookCall, ctx: Context) -> str | None:
    """A main-session Read, Grep or Glob on an agent_only root."""
    if call.kind != "read" or call.subagent or not ctx.wiki_root:
        return None
    roots = ctx.agent_only_read_roots()
    if not any(r.strip(" \t\n\v\f\r") for r in roots):
        return None
    for v in call.paths:
        for a in ctx.path_forms(v):
            for r in roots:
                if r and (a == r or a.startswith(r + "/")):
                    return ("'%s' is in '%s', a source only subagents may read (agent_only). "
                            "Dispatch an agent, as /wiki:research does." % (v, r))
    hit = contains_any(norm(call.pattern), roots)
    if hit:
        return ("the pattern names '%s', a source only subagents may read (agent_only). "
                "Dispatch an agent, as /wiki:research does." % hit)
    return None


def broken_sources(call: HookCall, ctx: Context) -> str | None:
    """While a source file can't be used, every shell and write call is
    refused (fail closed), except a read-only diagnostic in a shell."""
    if call.kind not in ("shell", "write") or not ctx.broken:
        return None
    if call.kind == "shell" and ctx.diagnostic_ok(norm(call.command)):
        return None
    return ctx.broken


def agent_only_ops(call: HookCall, ctx: Context) -> str | None:
    """In the main session, an agent_only type's wrappers run only the
    operations its contract lists under main_ops."""
    if call.kind != "shell" or call.subagent or ctx.broken:
        return None
    cmd = norm(call.command)
    got = ctx.bash_script(cmd)
    if got is None:
        return None
    c, name = got
    if C.field(c, "agent_only") != "yes":
        return None
    wop = ctx.main_session_op(cmd)
    ops = C.list_(c, "main_ops")
    if wop in [lower(o) for o in ops]:
        return None
    return ("'%s' of %s reads the source itself; only subagents may (the main "
            "session may call: %s). Dispatch an agent, as /wiki:research does."
            % (wop or "?", name, " ".join(ops)))


def reader_tools(call: HookCall, ctx: Context) -> str | None:
    """An MCP call to a tool the reader bindings name only with limits,
    with none of their values."""
    if call.kind != "mcp" or not ctx.wiki_root:
        return None
    s, tool = ctx.sources, call.tool
    if s.broken and tool in s.named:
        return s.broken
    lim = s.limits.get(tool)
    if not lim or tool in s.free:
        return None
    if any(call.inputs.get(fld) == val for fld, val in lim):
        return None
    allowed = sorted(set(lim), key=lambda p: C._bytes_key(p[0] + "=" + p[1]))
    keys = sorted({k for ks in lim.values() for k in ks}, key=C._bytes_key)
    return ("%s may be called here only with %s (the reader binding of %s). Call it only for the "
            "operations the source's binding names." % (
                tool, " or ".join("%s=%s" % p for p in allowed), ", ".join(keys)))


def lookalike_script(call: HookCall, ctx: Context) -> str | None:
    """A core-script name or */sources/*/*.sh outside the plugin (Bash): the
    wikis' settings allow wrappers by wildcard, so a lookalike must not
    run."""
    if call.shell != "bash":
        return None
    cmd = norm(call.command)
    if ctx.shell_exempt(cmd):
        return None
    s = ctx.script_path(cmd)
    if s is not None and (s.endswith(LOOKALIKE_ENDS) or source_script(s)):
        return ("'%s' is not this plugin's copy or not a script its contract lists. "
                "Run the wiki's scripts from the plugin folder the skills name." % s)
    return None


def save_words(call: HookCall, ctx: Context) -> list[str] | None:
    """The argument words of a plain call of the plugin's save.sh (any
    shell tool), as the command writes them, not lowercased, or of a valid
    wiki.py save call (its parsed arguments, quoted ones unquoted); None
    for any other command. norm keeps every character's position, so the
    words are cut from the command as Claude wrote it."""
    argv = ctx.wiki_call()
    if argv is not None:
        return argv[2:] if argv[1] == "save" else None
    cmd = norm(call.command)
    if ctx.allowed_script(cmd) != ("", "save.sh"):
        return None
    m = _SCRIPT_QUOTED.fullmatch(cmd) or _SCRIPT_BARE.fullmatch(cmd)
    if not m or not m.group(2):
        return []
    return [w for w in _WS_SPLIT.split(call.command[m.start(2):m.end(2)]) if w]


def save_permission(words: list[str] | None) -> bool:
    """True for save.sh words with any argument but --check, --update and
    --unattended: the permission case, whatever the spelling (--al""low,
    --allo, --{allow,check} too)."""
    return words is not None and any(w not in SAVE_FLAGS for w in words)


def allow_problem(words: list[str]) -> str:
    """What keeps save.sh's words from being --allow followed by plain
    paths, which the permission prompt can show as they are; "" if
    nothing."""
    if not words or words[0] != "--allow":
        return "'%s' is not --allow" % (words[0] if words else "")
    paths = words[1:]
    if not paths:
        return "no paths after --allow"
    if len(paths) > SAVE_MAX_PATHS:
        return "more than %d paths" % SAVE_MAX_PATHS
    if len(" ".join(words)) > SAVE_MAX_CHARS:
        return "longer than %d characters" % SAVE_MAX_CHARS
    for p in paths:
        # A space only in the call form's '...' (save.sh's words are split
        # on whitespace).
        if _SAVE_PATH_INVISIBLE.search(p) or " " in p:
            return "a path holds a control, invisible or space character"
        bad = contains_any(p, _SAVE_PATH_BAD)
        if bad:
            return "path '%s' contains '%s'" % (p, bad)
        if p.startswith("-"):
            return "path '%s' starts with '-'" % p
        if ".." in p.split("/"):
            return "path '%s' has a '..' segment" % p
    return ""


def save_form(call: HookCall, ctx: Context) -> str | None:
    """save.sh other than as a plain call of the plugin's copy with plain
    arguments: any other command naming save.sh (chained, substituted,
    through a variable, a copy outside the plugin), the permission case
    from Monitor or PowerShell, or permission-case words that aren't
    --allow followed by plain paths. Only the plain Bash call gets the
    permission prompt (save_ask); any other form could save those paths
    without it. Known false positive: any other command naming save.sh, a
    commit message too. Also any command naming save.py's test seams
    (WIKI_SAVE_TEST_*, which point a save at a local test repository): no
    session sets them, in front of save.sh or as an export of its own."""
    if call.kind != "shell":
        return None
    if "wiki_save_test_" in norm(call.command):
        return ("WIKI_SAVE_TEST_* are save.sh's test settings, not for wiki sessions. Run save.sh "
                "plainly: bash <plugin>/scripts/save.sh with its arguments only.")
    words = save_words(call, ctx)
    if words is None:
        if not _SAVE_WORD.search(norm(call.command)):
            return None
        return ("save.sh runs only as a plain call of the plugin's copy, one per Bash call: "
                "bash <plugin>/scripts/save.sh with --check, --update, --unattended or --allow "
                "<paths> (no ; & | < > $ or backtick, no variable). Any other command naming "
                "save.sh is refused, a commit message too: leave the name out.")
    if not save_permission(words):
        return None
    if call.tool != "Bash":
        return ("save.sh with an argument other than --check, --update or --unattended (--allow "
                "<paths>) runs only from the Bash tool, which asks the user. Run it as a Bash call.")
    problem = allow_problem(words)
    if problem:
        return ("save.sh's arguments are --check, --update, --unattended or --allow followed by "
                "plain paths (no quotes, * ? [ ] { } ( ) ~ # \\ = !, no '..', at most %d paths); "
                "here %s. Run the call exactly as save.sh printed it." % (SAVE_MAX_PATHS, problem))
    return None


def protected_shell(call: HookCall, ctx: Context) -> str | None:
    """A shell command naming a protected path, a protected word or a guard
    word. A Bash command that would be an allowed script call but for a
    chaining character is told which one."""
    if call.kind != "shell":
        return None
    cmd = norm(call.command)
    if ctx.shell_exempt(cmd):
        return None
    hit = ctx.protected_hit(cmd) or contains_any(cmd, ctx.guard_forms)
    word = "" if hit else contains_any(cmd, ctx.sources.guard_words)
    if not (hit or word):
        return None
    if call.shell == "bash":
        msg = ctx.chained_message(cmd)
        if msg:
            return msg
        ps = ""
    else:
        ps = " The wiki's scripts run only through the Bash tool (Git Bash), not PowerShell."
    # What to do instead. Read, Grep and Glob are named only for a path:
    # a guard word is a command's name, not a file.
    if hit:
        how = ("a command that only reads (cat, git log) is refused too: read such files with "
               "Read, Grep or Glob; other commands the user runs in a terminal")
    else:
        how = ("any command containing this word is refused, a commit message too: leave the "
               "word out, or the user runs the command in a terminal")
    return ("command touches protected '%s'. The guard matches the command's text, so %s. "
            "Sources are read only as their SOURCE.md says (a wrapper script, MCP tools or a "
            "reader); guard and source files are edited by the user.%s" % (hit or word, how, ps))


def roots_shell(call: HookCall, ctx: Context) -> str | None:
    """A shell command naming a filesystem instance's root."""
    if call.kind != "shell":
        return None
    cmd = norm(call.command)
    if ctx.shell_exempt(cmd):
        return None
    roots, agent_roots = ctx.roots()
    hit = contains_any(cmd, roots)
    if not hit:
        return None
    if not call.subagent and hit in agent_roots:
        return ("command mentions '%s', a source only subagents may read (agent_only). "
                "Dispatch an agent, as /wiki:research does." % hit)
    return ("command mentions the read-only source folder '%s'. Use the source's wrapper "
            "script (see its SOURCE.md)." % hit)


def protected_write(call: HookCall, ctx: Context) -> str | None:
    """A write call on a protected path or anywhere in the plugin folder, as
    for shell commands: its skills, schema and templates are what every
    wiki session is told."""
    if call.kind != "write":
        return None
    for v in call.paths:
        for path in ctx.path_forms(v):
            hit = ctx.protected_hit(path) or contains_any(path, ctx.guard_forms)
            if hit:
                return "'%s' is protected ('%s'). The user edits it themselves." % (v, hit)
    return None


def roots_write(call: HookCall, ctx: Context) -> str | None:
    """A write call inside a filesystem instance's root. The path is made
    absolute and its ".." resolved first, as for agent_only reads, so
    <wiki>/../Scans/x can't get past. Every path the call names."""
    if call.kind != "write":
        return None
    for v in call.paths:
        for path in ctx.path_forms(v):
            hit = ctx.under_root(path)
            if hit:
                return "'%s' is inside the read-only source folder '%s'." % (v, hit)
    return None


def guard_words_write(call: HookCall, ctx: Context) -> str | None:
    """Non-Markdown content naming a guard word: a helper script around a
    source's CLI, which no shell check would see when it runs. Checked
    unless every path the call names is Markdown."""
    if call.kind != "write" or all(norm(v).endswith(".md") for v in call.paths):
        return None
    hit = contains_any(norm(" ".join(call.contents)), ctx.sources.guard_words)
    if hit:
        return ("non-Markdown content calling '%s' is not allowed; read the source as "
                "its SOURCE.md says." % hit)
    return None


CHECKS: list[Check] = [
    no_push,
    no_gh_write,
    shell_has_command,
    write_has_path,
    known_tool,
    nested_claude,
    wiki_form,
    agent_only_read,
    broken_sources,
    agent_only_ops,
    reader_tools,
    lookalike_script,
    save_form,
    protected_shell,
    roots_shell,
    protected_write,
    roots_write,
    guard_words_write,
]


def save_ask(call: HookCall, ctx: Context) -> str | None:
    """For a plain Bash call of the plugin's save.sh in the permission case
    (save_form has let only --allow followed by plain paths through), which
    every check lets through: the reason for the user's permission prompt,
    naming exactly those paths; else None. Not a check: it never refuses,
    and runs only when no check does."""
    if call.tool != "Bash":
        return None
    words = save_words(call, ctx)
    if words is None or not save_permission(words) or allow_problem(words):
        return None
    return ("saving will push changes to: %s. These paths can change how Claude, git or the "
            "host behave in this wiki. Check the diff first (git diff <base>..HEAD -- <paths>), "
            "then choose Yes, not \"don't ask again\"." % " ".join(words[1:]))


def decide(call: HookCall, ctx: Context | None = None) -> tuple[Check, str] | tuple[None, None]:
    """(check, reason) for the first check in CHECKS that refuses the call,
    or (None, None)."""
    if ctx is None:
        ctx = Context(call)
    for check in CHECKS:
        reason = check(call, ctx)
        if reason is not None:
            return check, reason
    return None, None


def main() -> NoReturn:
    call = hookjson.parse(sys.stdin.buffer.read())
    if call is None:
        block("could not parse hook input; refusing (fail closed).")
    ctx = Context(call)
    reason = decide(call, ctx)[1]
    if reason is not None:
        block(reason)
    question = save_ask(call, ctx)
    argv = ctx.wiki_call()
    if question is not None:
        sys.stdout.buffer.write(hookjson.ask("wiki guard: " + question))
        sys.stdout.flush()
    elif argv is not None:
        # The one allow the guard gives: a valid wiki.py call no check
        # refused; no client prompts for it.
        sys.stdout.buffer.write(hookjson.allow("wiki guard: the wiki plugin's %s, in the call form."
                                               % argv[1]))
        sys.stdout.flush()
    sys.exit(0)


def run() -> NoReturn:
    """main(), fail closed: any failure exits 2 (wiki.py hook guard, and
    this file run as a script)."""
    try:
        main()
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001 - any failure blocks
        try:
            sys.stderr.write("wiki guard: guard.py failed (%s); refusing (fail closed).\n" % type(e).__name__)
        finally:
            os._exit(2)


if __name__ == "__main__":
    run()
