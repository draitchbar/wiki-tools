"""PreToolUse guard (every tool, matcher "*"): keep the sources read-only,
keep Claude away from the guard machinery, and block git push. Exit 0 is a
decision: allow (no output; hookjson's JSON allow for a wiki.py call in the
call form, below), or a refusal or question (hookjson's JSON deny or ask on
stdout). Any other exit is a failure, which the hook's launcher turns into
exit 2, a block. Replaced guard.sh and block-push.sh (speed plan, step 2b).

Structure: hookjson.parse turns the hook input into a HookCall (what kind
of call: shell, write, read, harmless (a Monitor WebSocket watch), mcp or
unknown; its command, paths and contents). CHECKS lists the checks in
order, one small function each, no_push first; each gets the call and a
Context (the plugin folder, the wiki root and what the source files say,
each loaded once, when first needed) and returns a reason to refuse or
None. The first reason wins; a call no check refuses is allowed. Harmless
and mcp tools pass (but no GitHub MCP tool, which can push); an unknown
tool passes to the client's own policy unless known_tool refuses it (one
without a dash takes decide's short cut: no source file is read).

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
  denies       reader_deny and forbidden_tools (source denies, below).
  limited      the contracts' limited_tools: MCP tools and the values
               their inputs must have (docs/adr.md, 33).
A source file that can't be used (no frontmatter, unknown type, a
filesystem instance without roots, a reader binding that doesn't parse, a
reader_deny item of a form this copy can't read, a name that isn't a
kebab-case key, a folder that can't be listed) blocks
every shell and write call (fail closed), except read-only diagnostics:
git status/log/diff/show and wiki.py sources list/show/contract. The
message names the first such file.

MCP tools pass, except as the reader bindings say: a tool bound only with
a limit (`<field>=<value>`, a dispatcher's operation name) runs only with
one of its bindings' values in that input field, which no settings rule
can express (docs/adr.md, 3 and 11); an mcp:<server>/<tool> item binds
its mcp__<server>__<tool> as a literal does. While a source file can't be
used, an MCP tool named in any reader list is refused too, since its
limits are unknown. A reader item of a form newer than this copy (an
unknown <word>: or @<word>) is valid but unread: the MCP tools it names
(local and cloud names) are refused unless another item binds them.
A contract's limited_tools item limits a tool for each instance of its
type: the call must give every input of one entry its value, whatever a
reader binding says of the tool. An item that doesn't parse, or whose
parameter an instance lacks, is a source file that can't be used; while
one can't, every contract's limited tools are refused.

Copilot CLI names an MCP tool <server>-<tool> (kind unknown; the code is
in guard_copilot.py). A name that equals the Copilot name of a bound mcp:
item (@copilot too) in any
instance is that item's mcp__<server>__<tool> (Sources.copilot), judged
as Claude's call (decide); a name two items render alike, once per
canonical name the reader items give it (a literal's too, limited or
not, and a newer-form item's), any refusal refusing; the name's own
denies (below) hold first. An unopened name of a newer-form item's tool
gets the unread refusal. Exact names only: a literal item opens none,
nor does a name whose possible server holds "github"; every other
dashed name stays unknown and refused, except the read tools of the
plugin's sources/copilot-reads.md (copilot_read; a row's connector
prefix too, as its server's), each judged as Claude's
mcp__<server>__<tool>; a row that doesn't parse opens nothing.
A refusal names the tool as Copilot called it too.

Source denies (source_denies), in both clients, besides the deny rules
wiki.py sources settings gives Claude: the shell items and MCP tools of
the contracts' forbidden_tools (contracts with an instance in this wiki,
the set sources settings makes rules for) and of every instance's
reader_deny, mcp:<server>/<tool> items (@copilot too) included, and the
wiki's own .claude/settings.json and settings.local.json permissions.deny
lines (Sources.add_settings). An MCP tool is refused under each of its names: Claude's
local mcp__<server>__<tool>, its cloud name (the plugin's
sources/connectors.md pairs; a table that can't be read makes the wiki
broken), and Copilot CLI's <server>-<tool> (which the guard otherwise
refuses as unknown); a rule naming a server alone covers its every tool.
A Bash(...) or PowerShell(...) item is one pattern (deny_pattern): a
prefix (its text up to the first *, a trailing space or colon dropped)
if its only * is at its end; with a * inside, its literal parts, found
anywhere in the command's text, in order, with word boundaries and any
text for a * (_deny_regex), unlike Claude's settings rules, which are
anchored on the whole command (bash */x.sh signin* is never the prefix
bash). A pattern is checked against every shell call whatever its tool
(Claude's Bash and PowerShell, Copilot's shell carrying either text):
found in the command's text (normalised, runs of whitespace as one
space, .exe/.cmd/.ps1 dropped at a word's end), and in it again with
quotes and escapes dropped (gh au''th, 'gh' auth), at a boundary on each
side (left: the start, whitespace, a shell character, a quote or "/";
right: the end, whitespace, a shell character or a quote; none for an
item ending in a * glued to a word, as in Claude: rm*), so "through api"
is not "gh api"; options with their values may stand between its
words (gh -R o/r auth, notes-cli --verbose delete). The arguments of a
plain call of an allowed script or of a valid wiki.py call are data, not
matched (unless PowerShell would run something in them); an empty prefix
(Bash(*)) refuses every shell call, those too. forbidden_tools patterns
are matched the same way in non-Markdown write content
(guard_words_write). Known false positive: a command naming a denied
pattern as text, e.g. in a commit message or an echo. Known gaps: a
denied command built at run time (a variable, iex ('a' + 'b'),
Start-Process -ArgumentList, an alias); other spellings of a pattern's
command (docs/dev/guard-internals.md, Known gaps).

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
- the source denies above.
- a nested claude or copilot session: "claude", "claude-code" or
  "copilot" (.exe, .cmd, .ps1) as a command word, never as text; also
  with quotes and escapes dropped (c\\opilot).
- git's configuration (git_config), where "git" is a command word (also
  after if, while, sudo, eval, iex, Invoke-Expression, cmd /c, ...): its
  words read as bash and as PowerShell would split them (quotes, escapes,
  redirections; shell_words), and again with quotes and escapes dropped.
  Refused: -c and --config-env among git's own options (a value there can
  run a program: core.pager, core.sshCommand, alias.*; known false
  positive: a harmless one, git -c core.quotepath=off log); a word there
  that can't be read (a variable, a glob, a command substitution); git
  config other than a read in plain words: --get, --get-all,
  --get-regexp, --get-urlmatch, --list, -l, get or list, or a key alone
  (git config user.name), with only scope options beside it (--global,
  --system, --local, --worktree, --file/-f <f>, --blob <b>,
  --show-origin, --show-scope, -z, --null, --name-only, --includes,
  --type=<t>); git clone -c/--config; GIT_CONFIG_COUNT, _PARAMETERS,
  _GLOBAL, _SYSTEM, _KEY_<n>, _VALUE_<n> set in the command. Not covered:
  those set in the environment before the session, a git run through a
  variable ($g = 'git'; & $g ...) or find -exec.
- then a protected path (the plugin folder, also as its realpath,
  .claude/sources, settings, plugins, skills and agents, .git/hooks,
  .git/config, .mcp.json; skills only the wiki's own, not the user's
  ~/.claude/skills; the plugins folder CLAUDE_CODE_PLUGIN_CACHE_DIR or
  CLAUDE_CONFIG_DIR moves, when the plugin is installed in it, see
  Context._plugins_root; Copilot CLI's .github/copilot, hooks, skills,
  agents and mcp.json, and its plugins, settings, hooks and MCP
  configuration under ~/.copilot and $COPILOT_HOME), a guard word or a
  filesystem root. Exception (Bash and Monitor, since the scripts run
  in Git Bash): a plain call of a script a local type's contract lists
  (a wiki's .claude/sources/types/<type>/*.sh), with no ; & | < > ` $
  and no "..". The plugin's own scripts and wrappers run only in the call
  form below: a plain call of one of its former .sh scripts
  (scripts/<command>.sh, anywhere; old_script) or of a standard type's
  wrapper as */sources/<type>/*.sh is refused, in every shell tool,
  naming the call form (lookalike_script).
- save (wiki.py save, below): with no arguments but --check, --update and
  --unattended it is allowed like any command. Any other argument is the
  permission case (--allow <paths>, saving paths that need the user's
  permission): only from the Bash tool, only as --allow followed by plain
  paths, and then, if every other check lets it through, not an allow:
  the guard answers "ask" (hookjson.ask), so the user gets Claude Code's
  permission prompt. Any command naming save.sh is refused.
- wiki.py, the plugin's entry point, in the call form (wiki_form; the
  grammar at parse_call_form), from any shell tool:
    <py> -I -S -X utf8 <root>/scripts/wiki.py <command> [<arg>...]
  <py> is `py -3` or `python3`; <root> this plugin's folder (as given or
  its realpath; a drive path on Windows, an absolute one elsewhere), in
  '...' or bare; <command> one of MODEL_CALLABLE (run: a wrapper the
  type's contract lists; an agent_only type's only main_ops in the main
  session); every argument a plain word, an option, -- or '<text>' that
  bash, Git Bash and PowerShell 7 all pass unchanged; the call run in
  the wiki (its working folder's git top level is the wiki root). Such a
  call, when no check refuses it, gets the JSON allow: no client prompts
  for it. It is exempt from the protected path, guard word, root and gh
  checks as a plain script call is (also from PowerShell and Monitor).
  Any other command with a token ending in /scripts/wiki.py is refused:
  guard-canary always (its message shows the guard runs), hook,
  install-source-file, copilot-allows and unknown commands by name, a lookalike wiki.py, a grammar failure with the
  reason. save: save_form, save_ask (quoted paths allowed, no space in
  a path).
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

# The Python floor (wiki.py's FLOOR), checked before anything a newer
# Python may need: exit 2, a block with this message, when this file runs
# as a script. Up to here this file must parse on an old Python (no match,
# no except*).
if sys.version_info < (3, 11):
    sys.stderr.write("wiki guard: Python 3.11 or later is needed, %s is %d.%d. Install it (Windows: "
                     "from python.org), then start Claude again; refusing (fail closed).\n"
                     % (sys.executable, sys.version_info[0], sys.version_info[1]))
    sys.exit(2)

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json  # noqa: I001  # no style-only change here (docs/adr.md, 16)
import re

import contract as C  # noqa: N812  # no style-only change here (docs/adr.md, 16)
import hookjson
from guard_copilot import (_UNREAD, copilot_names, copilot_read, copilot_reads, copilot_unread, instance_servers,
                           read_servers, unopened)
from hookjson import as_given, lower, norm

# Annotation-only names: typing is never imported at run time (AGENTS.md).
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from typing import NoReturn

    from hookjson import HookCall

    # A check: the reason to refuse the call, or None.
    Check = Callable[[HookCall, "Context"], str | None]

# Whitespace in commands: ASCII only, so `bash<U+2003><wrapper>.sh`
# is not a plain script call.
WS = "[ \t\n\v\f\r]"
NOCHAIN = "[^;&|<>`$]"

# git push: "git stash push" is let through only when written exactly so.
_STASH_PUSH = re.compile(r"\bgit(\.exe)?\s+stash\s+push\b", re.ASCII)
_PUSH = re.compile(r"\bgit\b.*\bpush\b", re.ASCII | re.DOTALL)

_PLAIN = re.compile(NOCHAIN + "*")
_CHAIN_CHAR = re.compile("[;&|<>`$]")
_SCRIPT_QUOTED = re.compile(WS + "*bash" + WS + '+"([^"]+)"(' + WS + ".*)?", re.DOTALL)
_SCRIPT_BARE = re.compile(WS + "*bash" + WS + '+([^ \t\n\v\f\r"]+)(' + WS + ".*)?", re.DOTALL)
_DIAG_GIT = re.compile(WS + "*git" + WS + "+(status|log|diff|show)(" + WS + NOCHAIN + "*)?")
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
# repository its .github/copilot, hooks, skills, agents, extensions and mcp.json; under
# ~/.copilot (matched anywhere, as .claude/plugins is: a superset of "under
# home") and under $COPILOT_HOME (Context._copilot_home) its plugins,
# plugin data, settings, hooks, MCP setup, saved approvals and what every
# session loads (instructions, agents, skills, extensions); also via $X, ${X}, $env:X.
_COPILOT_ENTRIES = (r"(?:installed-plugins|plugin-data|config\.json|settings\.json|hooks|mcp-config\.json|mcp"
                    r"|permissions-config\.json|copilot-instructions\.md|instructions|agents|skills|extensions)")
_SEGMENTS = re.compile(
    r"(?:\.claude/plugins|\.github/(?:copilot|hooks|skills|agents|extensions|mcp\.json)|\.copilot/" + _COPILOT_ENTRIES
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
# A command word (_CLAUDE_CMD, _GIT_CMD): at the start of the command or of
# a segment (after ; & | ( ) { $( #> or a backtick; hookjson turns newlines
# into ;), or after an assignment ($x=, $x = ..., $x += ..., @{k = ...},
# PowerShell); after any number of VAR=value assignments (quoted values
# too), redirections (2>/dev/null, <<<x), wrappers and keywords (env, exec,
# if, while, sudo, bash, eval, iex, Invoke-Expression, cmd /c,
# Start-Process, npx, ., return, trap, setsid, coproc, watch, timeout <n>,
# ...), their options (-u <name> too) and numbers. Text normalised
# (lowercase) or matched ignoring case.
_CMD_LEAD = (r"(?:\A|[;&|(`{)]|#>|\$\{?[a-z0-9_:]+\}?" + WS + "*=(?!=)|(?<![=!<>])=(?!=)(?=" + WS
             + "))" + WS + "*")
_CMD_WRAPPERS = (
    r"""(?:(?:[a-z_][a-z0-9_]*=(?:'[^']*'|"[^"]*"|[^ \t\n\v\f\r;&|'"])*"""
    r"|env|exec|command|builtin|nohup|time|nice|stdbuf"
    r"|xargs|timeout|then|do|else|if|elif|while|until|!|eval|sudo|bash|sh|zsh|pwsh|powershell"
    r"|iex|invoke-expression|cmd|cmd\.exe|start-process|npx|/[a-z]|\.|return|trap|setsid|coproc|watch"
    r"|[0-9*]*(?:<<<|>>|>|<)&?" + WS + r"*[^ \t\n\v\f\r;&|<>]+"
    r"|-u" + WS + r"+[^ \t\n\v\f\r;&|(){}`]+"
    r"|-[^ \t\n\v\f\r;&|(){}`]*|[0-9][0-9.]*[smhd]?)" + WS + "+)*")
# A nested claude or copilot session: "claude", "claude-code" or "copilot"
# (or a path ending in /claude, with .exe, .cmd or .ps1, bare, in quotes or
# after an opening quote: bash -c "copilot ...") as a command word. Never as
# text: ~/.claude/x, claude-notes.md, .copilot/notes, a commit message. A
# group holds the name.
_NESTED = r"(claude(?:-code)?|copilot)(?:\.exe|\.cmd|\.ps1)?"
_CLAUDE_CMD = re.compile(
    _CMD_LEAD + _CMD_WRAPPERS
    + r'''(?:"(?:[^"]*/)?''' + _NESTED + r'''"|'(?:[^']*/)?''' + _NESTED + "'"
    r"""|["']?(?:[^ \t\n\v\f\r;&|()`"']*/)?""" + _NESTED + ")"
    r"""(?=[ \t\n\v\f\r;&|)`'"<>,]|\Z)""", re.ASCII)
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
# git as a command word (_CMD_LEAD, _CMD_WRAPPERS), in the command with its
# case kept, as git's options are case-sensitive (-C is not -c); group 1 the
# quote opened before a bare git (bash -c "git ..."), which ends its
# arguments. git_words reads them from the match's end.
_GIT_CMD = re.compile(
    _CMD_LEAD + _CMD_WRAPPERS
    + r"""(?:"(?:[^"]*/)?git(?:\.exe|\.cmd)?"|'(?:[^']*/)?git(?:\.exe|\.cmd)?'"""
    r"""|(["']?)(?:[^ \t\n\v\f\r;&|(){}`"']*/)?git(?:\.exe|\.cmd)?)"""
    r"(?=[ \t\n\v\f\r;&|)`'\"$<>,]|\Z)", re.ASCII | re.IGNORECASE)
# git's own options that take the next word as their value.
_GIT_VALUE_OPTS = frozenset(("-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix",
                             "--attr-source"))
# git's configuration through the environment, set in the command: an
# assignment (inline, export, env, $env:) of GIT_CONFIG_COUNT, _PARAMETERS,
# _GLOBAL, _SYSTEM, _KEY_<n> or _VALUE_<n> (normalised text). Not covered:
# an environment set before the session.
_GIT_CONFIG_ENV = re.compile(r"(?<![a-z0-9_])git_config_(?:count|parameters|global|system|key_[0-9]+"
                             r"|value_[0-9]+)" + WS + "*=", re.ASCII)
# A word as a shell reads it (_shell_words): known, its text known but not
# fixed (a variable in double quotes: one word), or not even its number of
# words (an unquoted variable, a glob, a command substitution, a brace).
W_PLAIN, W_DYN, W_SPLIT = 0, 1, 2
# git config: its options that only choose where or how to read, those that
# take the next word as their value, the reads, and the subcommands that
# write (refused also where git would read them as a key).
_GIT_CONFIG_SCOPE = frozenset(("--global", "--system", "--local", "--worktree", "--show-origin",
                               "--show-scope", "-z", "--null", "--name-only", "--includes"))
_GIT_CONFIG_SCOPE_VALUE = frozenset(("--file", "-f", "--blob"))
_GIT_CONFIG_READ_FLAGS = frozenset(("--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l"))
_GIT_CONFIG_WRITE_WORDS = frozenset(("set", "unset", "rename-section", "remove-section", "edit"))
_GIT_CONFIG_KEY = re.compile(r"[A-Za-z0-9./-]+", re.ASCII)
# What a second reading of a command drops: quotes and each shell's escape
# (git_config, source denies), so g''it and gh au''th are seen.
_UNESCAPE = {ord(c): None for c in "\"'\\`"}
# A program's Windows extension before the end of a word (source denies:
# gh.exe auth is gh auth).
_EXE = re.compile(r"\.(?:exe|cmd|ps1)(?=[ ;&|<>(){}`$'\"]|\Z)")
# Source denies (Sources.shell_hit): runs of ASCII whitespace as one space,
# and the characters that end a prefix's match on each side; between a
# prefix's words, options with an optional value (gh -R o/r auth). A
# pattern's * (_DENY_STAR) is any text, line breaks included.
_WS_RUN = re.compile(WS + "+")
_DENY_LEFT = " ;&|<>(){}`$'\"=!/"
_DENY_RIGHT = " ;&|<>(){}`$'\""
_DENY_GAP = r" (?:-[^ ]* (?:[^- ][^ ]* )?){0,6}"
_DENY_STAR = "(?s:.*?)"
_DENY_AT_LEFT = "(?:\\A|(?<=[" + re.escape(_DENY_LEFT) + "]))"
_DENY_AT_RIGHT = "(?=[" + re.escape(_DENY_RIGHT) + "]|\\Z)"
_WORD_START = re.compile(r"\w")
# The second reading's bash spellings: $ before a quote ($'auth'), and
# ${IFS}, $IFS, { , } as word breaks.
_DOLLAR_QUOTE = re.compile(r"\$(?=['\"])")
_BASH_SPACE = re.compile(r"\$\{ifs\}|\$ifs(?![a-z0-9_])", re.ASCII | re.IGNORECASE)
_UNESCAPE_BRACES = {**_UNESCAPE, **{ord(c): " " for c in "{,}"}}


def _deny_view(t: str) -> str:
    """t normalised for the deny prefixes: .exe, .cmd and .ps1 dropped at
    a word's end, runs of whitespace as one space (each only if there is
    one: a long command is read once)."""
    t = norm(t)
    if ".exe" in t or ".cmd" in t or ".ps1" in t:
        t = _EXE.sub("", t)
    if "  " in t or "\v" in t or "\f" in t:
        t = _WS_RUN.sub(" ", t)
    return t
_DENY_PATTERNS: dict[tuple[str, ...], re.Pattern[str]] = {}


def deny_pattern(rule: str) -> tuple[str, ...]:
    """A Bash(...) or PowerShell(...) deny item as its literal parts, each
    normalised (norm, runs of whitespace as one space). With no * but at
    its end, one part: the prefix, a trailing space or : dropped
    (notes-cli move:* is notes-cli move; Bash(*) the empty prefix, every
    command), so such a rule matches as it always did. Otherwise the
    parts between its *s, in order, empty ones dropped but a first one,
    which stands for a leading * (*x.sh signin* is ("", "x.sh signin"));
    spaces inside the rule are kept, as they are part of it (bash */x.sh
    is bash then a space), but before a trailing * a space or : is
    dropped as in a prefix (x.sh signin:* ends in signin). So
    bash */x.sh signin* is never the prefix bash. A final * glued to a
    word (rm*, *api.example.com*: not after whitespace or :) adds an empty
    last part: no right boundary, as in Claude (rmdir, api.example.com/x)."""
    inner = rule[rule.index("(") + 1:-1]
    last = inner.rstrip("*")[-1:]  # whitespace (as _WS_RUN) or : before a final * is dropped below
    glued = ("",) if inner.endswith("*") and last and not re.fullmatch(WS + "|:", last) else ()
    pieces = _WS_RUN.sub(" ", norm(inner)).split("*")
    rest = [p for p in pieces[1:] if p]
    if rest and not pieces[-1]:
        rest[-1] = rest[-1].rstrip(" :")
    rest = [p for p in rest if p]
    if not rest:
        return (pieces[0].rstrip(" :"),) + glued  # noqa: RUF005  # no style-only change here (docs/adr.md, 16)
    return (pieces[0].lstrip(" "),) + tuple(rest) + glued  # noqa: RUF005  # no style-only change here (docs/adr.md, 16)


def deny_shown(parts: tuple[str, ...]) -> str:
    """A deny pattern as the messages show it: its parts joined by *."""
    return "*".join(parts)


def _deny_regex(parts: tuple[str, ...]) -> re.Pattern[str]:
    """A deny pattern's regex (Sources.shell_hit). A prefix: at a boundary
    on each side, up to six options between its words. A pattern with
    inner *s: each part in order with any text (_DENY_STAR) between them,
    options between a part's words as in a prefix; a boundary on the left
    of the first part, and of a later part that starts with a word
    character (*onenote.sh: not myonenote.sh); a boundary on the right of
    the last part, as a prefix has, but for an empty last part (a glued
    final *, deny_pattern)."""
    rx = ""
    for i, part in enumerate(parts):
        if not part:
            continue
        if rx:
            rx += _DENY_STAR
        if not i or _WORD_START.match(part):
            rx += _DENY_AT_LEFT
        rx += _DENY_GAP.join(re.escape(w) for w in part.split(" "))
    return re.compile(rx + ("" if len(parts) > 1 and not parts[-1] else _DENY_AT_RIGHT))
# sources/connectors.md: a claude.ai connector's local server name and its cloud ones.
_CONN_SERVER = r"[A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*"
# A settings deny line that is an MCP rule (Sources.add_settings): mcp__<server>,
# mcp__<server>__<tool>, mcp__<server>__*; a server up to the first __, as add_tool_names splits it.
_SETTINGS_MCP = re.compile(r"mcp__([A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*)(?:__(\*|[A-Za-z0-9_-]+)?)?\Z", re.ASCII)
_SURROGATE = re.compile("[\ud800-\udfff]")
_CONN_PAIR = re.compile(r"local=(%s) cloud=(%s(?:,%s)*)" % (_CONN_SERVER, _CONN_SERVER, _CONN_SERVER), re.ASCII)

# wiki.py's commands a tool call may run, and run (a contract's wrapper).
# install-source-file and copilot-allows (the user's), hook (the hooks') and guard-canary
# (always refused) are not among them. Each but run, expand-saved, ontology and
# query was once a .sh script of the plugin's (scripts/<command>.sh, old_script).
MODEL_CALLABLE = frozenset({"ocr", "sync-status", "lint", "wiki-check", "sources", "decode-download",
                            "expand-saved", "file-snapshot", "save", "run", "ontology", "query"})
WIKI_PY = "/scripts/wiki.py"
# A token ending in /scripts/wiki.py (normalised: \scripts\wiki.py too):
# the command is judged as a wiki.py call (wiki_form).
_WIKI_PY_TOKEN = re.compile(r"/scripts/wiki\.py(?=[ \t\n\v\f\r;&|<>()`'\"]|\Z)", re.ASCII)
# The call form's parts (parse_call_form).
_CF_ROOT_BARE = re.compile(r"[A-Za-z0-9_.:+%/-]+", re.ASCII)
_CF_COMMAND = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
_CF_WORD = re.compile(r"[A-Za-z0-9_.:+%/-]+", re.ASCII)
_CF_OPTION = re.compile(r"-[A-Za-z]|--(?:[a-z0-9-]+(?:=([A-Za-z0-9_.:+%-]+))?)?", re.ASCII)
_CF_DRIVE = re.compile(r"[A-Za-z]:/", re.ASCII)
_CF_DOTDOT = re.compile(r"(?:\A|[/=:,@ ])\.\.(?=\Z|[/=:,@ ])")
_CF_PY = ((("py", False), ("-3", False)), (("python3", False),))
_CF_FLAGS = [("-I", False), ("-S", False), ("-X", False), ("utf8", False)]
# Inside '...': ASCII letters, digits, space and these; any other
# character only as a letter, mark or digit (Unicode L, M, N) that isn't
# invisible (Hangul fillers, variation selectors and the like).
_CF_TEXT_ASCII = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _.,:+@%=/-*?[]#^\\{}")
_CF_INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0"
                           "\U000e0100-\U000e01ef]")
CANARY = ("guard canary: the guard ran and refused this call, as it always does; the wiki guard "
          "is active in this session.")
# In a plugin root: typographic quotes and guillemets, which a shell or a
# model may turn into ASCII quotes.
_ROOT_QUOTES = frozenset("\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f\u00ab\u00bb")
_NOT_CALLABLE = {
    "hook": "the hooks run it, never a tool call",
    "install-source-file": "the user installs source files, in a terminal outside the session",
    "copilot-allows": "the user writes Copilot's saved approvals, in a terminal outside the session",
}

# save: the arguments that save only free paths; any other argument is
# the permission case. save.sh named in a command (normalised text), not
# as part of a longer name (autosave.sh): refused.
SAVE_FLAGS = frozenset(("--check", "--update", "--unattended"))
_SAVE_WORD = re.compile(r"(?<![a-z0-9_.-])save\.sh", re.ASCII)
# A path the permission prompt shows, as save gets it: no character a
# shell expands or a reader could misread (control, invisible and bidi
# characters, Unicode spaces).
_SAVE_PATH_BAD = "*?[]{}()~#\\=\"'!^"
_SAVE_PATH_INVISIBLE = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u00a0\u061c\u1680\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f"
    r"\u3000\ufeff]")
SAVE_MAX_PATHS = 50
SAVE_MAX_CHARS = 2000


def bad_root_char(root: str) -> bool:
    """root holds ', a typographic quote or guillemet, or a control
    character (Unicode category Cc)."""
    import unicodedata
    return any(c == "'" or c in _ROOT_QUOTES or unicodedata.category(c) == "Cc" for c in root)


def form_hint(c: str, t: str) -> str:
    """Where the form for an argument a call can't carry is, from type t's contract c (neutral)."""
    if any("pattern file" in ln.lower() for ln in C.read_lines(c)):
        return (" For an argument that needs one (e.g. a regex): one -e per alternative for a | or a group, the "
                "source's case-insensitive flag for (?i) or its path filter for a regex on the path (no leading /) "
                "if it has them, else (an end anchor $, anything else) a pattern file, as %s's SOURCE.md says." % t)
    return " For an argument that needs one, see %s's SOURCE.md." % t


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
    if r.startswith("//?/unc/") or r.startswith("//?/UNC/"):  # noqa: PIE810  # no style-only change here (docs/adr.md, 16)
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


def _unquoted(s: str) -> str:
    """A list item without one pair of matching quotes around it (as
    validation reads it; the settings skip a quoted item, the guard denies
    it: fail closed)."""
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s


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


# The wiki.py call form (docs/dev/guard-internals.md, the call form's grammar),
# an allow-list under which bash, Git Bash and PowerShell 7 give wiki.py
# the same argv:
#   <py> -I -S -X utf8 <root>/scripts/wiki.py <command> [<arg>...]
#   <py>      py -3 | python3
#   <root>    '...' (anything but ') or bare [A-Za-z0-9_.:+%/-]; not
#             starting with ~ or $ (whose folder it is: Context.own_wiki_py)
#   <command> [a-z][a-z0-9-]*
#   <arg>     <word> [A-Za-z0-9_.:+%/-]+ (a / in it: a bare path, taken
#             when '<word>' is) | <option> -[A-Za-z], -- or --[a-z0-9-]+
#             (=<word without />)? | '<text>': not empty, only
#             _CF_TEXT_ASCII and visible Unicode letters, marks, digits
#   every word, option value and text: not starting with - (but an
#   option), @, ~ or /; no =/, =~ or :/ (but a leading drive X:/); no ..
#   segment; when it holds a /: starting with a letter, digit or ".", no
#   : but a leading drive's, every = followed by a letter, digit or "."
#   (Git Bash drops a leading run of _ + % # , = @ and rewrites the path
#   behind it: '#/x' arrives as #X:/; also k=_/etc and path lists such as
#   a/b:.md); when it holds a \ and no /: no : but a leading drive's
#   (X:\) or one written [:] (Git Bash reads a \ as a /: '\w:.x' arrives
#   as \w;.x). One exception: '@<path>', a file argument (the value is
#   its first line), with a relative path that meets the rules.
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
    """What keeps v (a word, an option's value, a text or a file
    argument's path; a the argument as written) out of the call form, or ""."""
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
        # (as in #/x, +-L/usr), after "=" (k=_/etc) or around ":" (a/b:.md).
        why = _cf_slash_problem(v)
        if why:
            return "'%s' holds a '/' and %s (Git Bash rewrites that as a path)" % (a, why)
    elif "\\" in v and ":" in (v[2:] if re.match(r"[A-Za-z]:\\", v) else v).replace("[:]", ""):
        return ("'%s' holds a '\\' and a ':' other than a leading drive's or one written '[:]' "
                "(Git Bash rewrites that as a path list)" % a)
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


def _cf_arg_problem(a: str, quoted: bool) -> str:  # noqa: C901, PLR0911  # docs/adr.md, 22
    """What keeps the argument a (quoted: written as '<a>') out of the
    call form, or ""."""
    if quoted:
        if not a:
            return "an empty argument ''"
        for c in a:
            if not _cf_text_char(c):
                return "'%s' holds %s, which '<text>' may not" % (
                    a, "U+%04X" % ord(c) if c < "!" or c > "~" else "'%s'" % c)
        if a.endswith("\\"):
            return "'%s' ends with '\\', which '<text>' may not (older PowerShell joins what follows)" % a
        if a.startswith("@"):
            p = a[1:]
            if not p or _CF_DRIVE.match(p):
                return "the file argument '%s' needs a relative path" % a
            return _cf_value_problem(a, p)
        return _cf_value_problem(a, a)
    if a.startswith("-"):
        m = _CF_OPTION.fullmatch(a)
        if not m:
            return "'%s' is not an option (-x, --, --name or --name=<word>)" % a
        return _cf_value_problem(a, m.group(1)) if m.group(1) else ""
    if not _CF_WORD.fullmatch(a):
        return "'%s' is not a plain word (letters, digits, _ . : + %% - /, no leading /); text goes in '...'" % a
    return _cf_value_problem(a, a)


def _cf_semicolon(raw: str) -> int:
    """The index of the first ; outside '...' in raw, len(raw) if none."""
    quoted = False
    for i, c in enumerate(raw):
        if c == "'":
            quoted = not quoted
        elif c == ";" and not quoted:
            return i
    return len(raw)


def parse_call_form(raw: str) -> tuple[list[str], None] | tuple[None, str]:
    """(argv, None) for a command in the wiki.py call form, argv as
    wiki.py's sys.argv: the script path (the root's token, unquoted), the
    command, the arguments, quotes removed; (None, reason) for anything
    else. Grammar only: whose wiki.py it is, and what the command may do,
    is Context.wiki_check's. With a ; outside '...' (a line break, or a
    reading hookjson appends) the call is refused, for the reason that
    what comes before the ; has, if any (that is what the call says)."""
    end = _cf_semicolon(raw)
    if end < len(raw):
        why = _parse_call_form(raw[:end])[1]
        if why is not None:
            return None, why
    return _parse_call_form(raw)


def _parse_call_form(raw: str) -> tuple[list[str], None] | tuple[None, str]:  # noqa: PLR0911  # docs/adr.md, 22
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

    __slots__ = ("call", "plugin", "plugin_forms", "protected_paths", "home_prefixes", "_homes",  # noqa: RUF023  # no style-only change here (docs/adr.md, 16)
                 "_given_homes", "_above",
                 "_resolved", "_guard_forms", "_plugins_root_re", "_copilot_home", "_roots",
                 "_wiki_root", "_sources", "_scripts", "_cwd_top", "_wiki_check", "_reads")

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
    # sources/copilot-reads.md's rows (copilot_reads), once.
    _reads: list[tuple[str, frozenset[str], str]] | None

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
        home = norm(C.raw_home())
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
        self._reads = None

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
            home = C.raw_home()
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
            self._cwd_top = git_top(self.call.cwd)
        return self._cwd_top

    def copilot_reads(self) -> list[tuple[str, frozenset[str], str]]:
        """The plugin's sources/copilot-reads.md rows (copilot_reads)."""
        if self._reads is None:
            self._reads = copilot_reads(self.plugin)
        return self._reads

    def read_tools(self) -> set[str]:
        """Claude's names of every tool of copilot_reads (reader_inputs)."""
        return {"mcp__%s__%s" % (server, t) for server, tools, _ in self.copilot_reads() for t in tools}

    def read_servers(self) -> set[str] | None:
        """copilot-reads.md's servers for unopened (read_servers); None if it can't be read."""
        return read_servers(self.plugin, self.copilot_reads())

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
            if any(_AGENT_ONLY.fullmatch(ln) for ln in C.read_lines(f)):
                t = f[: -len("/SOURCE.md")].rsplit("/", 1)[-1]
                if C.NAME_RE.fullmatch(t):
                    types.append(t)
        if not types:
            return []
        type_re = re.compile(r"type:\s*(" + "|".join(types) + r")\s*")
        roots: list[str] = []
        raws: list[str] = []
        for f in glob_files(C.instance_dir(self.wiki_root)):
            if any(type_re.fullmatch(ln) for ln in C.read_lines(f)):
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
        if s.startswith("./"):  # noqa: FURB188  # no style-only change here (docs/adr.md, 16)
            s = s[2:]
        if C.has_dots(s):
            return None
        return s

    def allowed_script(self, cmd: str) -> tuple[str, str] | None:
        """(contract, script name) of a plain call of a script a contract
        lists, or None. Remembered per command."""
        if cmd not in self._scripts:
            self._scripts[cmd] = self._allowed_script(cmd)
        return self._scripts[cmd]

    def _allowed_script(self, cmd: str) -> tuple[str, str] | None:  # noqa: C901, PLR0911  # docs/adr.md, 22
        if ps_active(cmd):
            return None
        s = self.script_path(cmd)
        if s is None:
            return None
        # Never under the plugin: a standard type's wrapper runs only in the call form (lookalike_script).
        if not self.wiki_root or any(f and s.startswith(f + "/") for f in self.plugin_forms):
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
        if rel.count("/") != 4:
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
        backslashes matter there). Never ~ or a variable, never a root
        holding a quote character of another form or a control character
        (bad_root_char), which no shell passes as the context prints it."""
        if path[:1] in ("~", "$") or not norm(path).endswith(WIKI_PY):
            return False
        root = path[: -len(WIKI_PY)]
        if bad_root_char(root):
            return False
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
        install-source-file, copilot-allows, any other not in MODEL_CALLABLE);
        a wiki.py that isn't this plugin's; the grammar; a call run outside
        the wiki; run's type and wrapper."""
        if self._wiki_check is None:
            self._wiki_check = self._check_wiki_call()
        return self._wiki_check

    def _check_wiki_call(self) -> tuple[list[str] | None, str | None]:  # noqa: C901, PLR0911  # docs/adr.md, 22
        call = self.call
        if call.kind != "shell":
            return None, None
        cmd = norm(call.command)
        m = _WIKI_PY_TOKEN.search(cmd)
        if not m:
            if any(_WIKI_PY_TOKEN.search(norm(r)) for r in call.readings):
                # A wiki.py only another reading shows (a line continued,
                # a typographic quote or Unicode space): never the form.
                return None, ("the wiki.py call is not in the call form: it is continued over lines "
                              "or holds a typographic quote or a Unicode space. Write it on one line "
                              "with ASCII quotes and spaces.")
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
                          "or '<text>'; anything else goes in a file passed as '@<path>'.%s" % (
                              why, self.text_form(cmd[m.end():], why or "")))
        # The wiki's git top level: CLAUDE_PROJECT_DIR may be a folder in it.
        if not self.wiki_root or not same_folder(self.cwd_top(), git_top(self.wiki_root) or self.wiki_root):
            return None, ("the wiki.py call runs in '%s', which is not in this wiki ('%s'). Run it "
                          "from the wiki's folder." % (call.cwd, self.wiki_root))
        if command == "run":
            why = self.run_problem(argv[2:])
            if why:
                return None, why
        return argv, None

    def text_form(self, rest: str, why: str) -> str:
        """form_hint for a run call (rest: the command after wiki.py,
        normalised) whose argument the grammar refused for a character or its value rules."""
        m = re.match(r"['\"]?[ \t]+run[ \t]+([a-z0-9-]+)", rest)
        if not m or not re.search(r"which '<text>' may not|' (starts with|holds) (a )?'", why):
            return ""
        try:
            return form_hint(C.contract(self.wiki_root, m.group(1), self.plugin), m.group(1))
        except C.ContractError:
            return ""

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
        return argv is not None and len(argv) > 2 and argv[1] == "sources" and argv[2] in (
            "list", "show", "contract")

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
        t = c[: -len("/SOURCE.md")].rsplit("/", 1)[-1]
        how = form_hint(c, t)
        return ("the call of %s contains %s. A script call must be plain: no ; & | < > $ or "
                "backtick, one call per Bash call.%s" % (name, ch, how))

    def chained_part_message(self, cmd: str, ch: str) -> str | None:
        """For a command one part of which, between ; & | < > $ or
        backticks, is an allowed script call (`git commit ... && bash
        .claude/sources/types/<type>/<wrapper>.sh ...`): a message saying the
        script needs a call of its own, else None. ch is the command's
        first such character. Only words the message, as chained_message."""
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
    bindings (limits: {tool: {entry: [keys]}}, an entry the pairs
    (field, value, False) a call must all have, one pair each here, free:
    tools bound without a limit, named: every MCP tool a reader list names,
    even in an item that doesn't parse, and every contract's limited
    tools, unread: those of newer-form items,
    with their cloud names, bound: the tools of free and limits, each with
    its cloud names, copilot: {Copilot name: [canonical names]} of
    every MCP tool a parsed reader item names, unread too, copilot_open:
    the Copilot names of bound mcp: items, none whose possible server
    holds "github"; servers: the known servers (every mcp: item's, the
    denied ones), unbound_for_copilot: the access: tools instances not bound for
    Copilot, instance_servers; copilot_bound: none is), limited: as limits,
    from the limited_tools of each instance's contract (add_limited; never
    in free or bound), the source denies
    (deny_patterns: {pattern: what denies it} from every shell item of
    reader_deny and forbidden_tools, a pattern its literal parts
    (deny_pattern), forbidden_patterns: those of forbidden_tools;
    deny_tools: {tool name: what denies it}, every MCP tool in every name; deny_servers: {name prefix: what denies it} for a
    rule naming a server alone; the wiki's settings denies too, after
    the instances: add_settings), and broken, the message for the first
    file that can't be used ("" if none)."""

    __slots__ = ("broken", "guard_words", "roots", "agent_roots", "raw_roots", "limits", "limited", "free", "named", "unread",  # noqa: RUF023  # no style-only change here (docs/adr.md, 16)
                 "bound", "copilot", "copilot_open", "servers", "unbound_for_copilot", "deny_patterns", "forbidden_patterns", "deny_tools", "deny_servers")

    broken: str
    guard_words: list[str]
    roots: list[str]
    agent_roots: list[str]
    raw_roots: list[tuple[str, bool]]
    limits: dict[str, dict[tuple[tuple[str, str, bool], ...], list[str]]]
    limited: dict[str, dict[tuple[tuple[str, str, bool], ...], list[str]]]
    free: set[str]
    named: set[str]
    unread: set[str]
    bound: set[str]
    copilot: dict[str, list[str]]
    copilot_open: set[str]
    servers: set[str]
    unbound_for_copilot: list[str]
    deny_patterns: dict[tuple[str, ...], str]
    forbidden_patterns: dict[tuple[str, ...], str]
    deny_tools: dict[str, str]
    deny_servers: dict[str, str]

    def __init__(self, ctx: Context) -> None:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
        self.broken = ""
        self.guard_words = []
        self.roots = []
        self.agent_roots = []
        self.raw_roots = []
        self.limits = {}
        self.limited = {}
        self.free = set()
        self.named = set()
        self.unread = set()
        self.bound = set()
        self.copilot = {}
        self.copilot_open = set()
        self.servers = set()
        self.unbound_for_copilot = []
        self.deny_patterns = {}
        self.forbidden_patterns = {}
        self.deny_tools = {}
        self.deny_servers = {}
        mcp: dict[str, str] = {}  # MCP rules denied, as written: what denies each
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
                # Its limited tools can't be read: every MCP tool it names (reader_tools refuses named).
                self.named.update(n for ln in C.read_lines(c) for n in C.mcp_names(ln))
                continue
            self.guard_words += [lower(w) for w in C.list_(c, "guard_words")]
            self.named.update(n for it in C.limited_items(c) for n in C.mcp_names(it))
        if not wiki_root:
            return
        d = C.instance_dir(wiki_root)
        seen: set[str] = set()
        for k in C.instances(wiki_root):
            f = d + "/" + k + ".md"
            # reader_deny before anything that can skip the file: a broken
            # instance's denies still hold (fail closed).
            for r in map(_unquoted, C.list_(f, "reader_deny")):
                self.add_deny(r, "'%s' in the reader_deny of instance %s" % (r, k), mcp)
                if C.is_form(r) and isinstance(C.deny_entry(r), str):
                    self.set_broken(f, "reader_deny item '%s' is a form this copy of the wiki plugin can't read" % r)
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
            if c not in seen:
                seen.add(c)
                for r in C.list_(c, "forbidden_tools"):
                    self.add_deny(r, "'%s' in the forbidden_tools of type %s" % (r, t), mcp, forbidden=True)
            self.add_limited(c, f, k)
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
        # After the instances, so a source deny keeps its own message.
        for f in (".claude/settings.json", ".claude/settings.local.json"):
            self.add_settings(wiki_root, f, mcp)
        if not (mcp or self.unread or self.free or self.limits):
            return
        pairs = self.add_tool_names(plugin, mcp)
        # The bound tools, each with its cloud names (reader_inputs).
        for name in [*self.free, *self.limits]:
            server, _, tool = name[len("mcp__"):].partition("__")
            self.bound.update([name, *("mcp__%s__%s" % (c, tool) for c in pairs.get(server, ()))])

    def add_deny(self, rule: str, why: str, mcp: dict[str, str], forbidden: bool = False) -> None:
        """A reader_deny or forbidden_tools item: a Bash(...) or
        PowerShell(...) item as a pattern (deny_pattern; deny_patterns,
        and for forbidden_tools forbidden_patterns too); every MCP tool name in it
        into mcp, for add_tool_names. Any other item (Read(...), Edit(...))
        is the settings' alone."""
        for name in C.mcp_names(rule):
            mcp.setdefault(name, why)
        if not C.SHELL_RULE.match(rule):
            return
        p = deny_pattern(rule)
        self.deny_patterns.setdefault(p, why)
        if forbidden:
            self.forbidden_patterns.setdefault(p, why)

    def add_limited(self, c: str, f: str, k: str) -> None:
        """The limited_tools of contract c for its instance k (file f), into
        limited: per item one entry, its parameters f's. An item that
        doesn't parse breaks c, a parameter that is missing or doesn't
        split breaks f (fail closed: reader_tools refuses named)."""
        for it in C.limited_items(c):
            e = C.limited_entry(it)
            pairs = e if isinstance(e, str) else C.limited_pairs(e[1], f)
            if isinstance(e, str) or isinstance(pairs, str):
                self.set_broken(c if isinstance(e, str) else f, str(pairs))
            else:
                self.limited.setdefault(e[0], {}).setdefault(tuple(pairs), []).append(k)

    def add_settings(self, root: str, f: str, mcp: dict[str, str]) -> None:
        """The permissions.deny lines of the wiki's settings file root/f, if
        it is a regular file (not a FIFO, which open would wait on), as source
        denies; not allow or ask. A rule that fullmatches an MCP rule
        (_SETTINGS_MCP) into mcp, for add_tool_names; a Bash(...) or
        PowerShell(...) rule a pattern (deny_pattern, as a source deny);
        any other rule is Claude's alone. A file that isn't UTF-8 JSON (a BOM,
        NaN, an empty file too), or whose permissions.deny isn't a list of
        UTF-8 strings, makes the wiki broken; its valid lines still hold."""
        path = root + "/" + f
        if not os.path.isfile(path):
            return
        try:
            with open(path, "rb") as fh:  # parse_constant: NaN and Infinity raise in int
                data: object = json.loads(fh.read().decode("utf-8"), parse_constant=int)
        except (OSError, ValueError, RecursionError):
            self.set_broken(path, "it isn't UTF-8 JSON", settings=True)
            return
        perms = data.get("permissions", {}) if isinstance(data, dict) else None
        deny = perms.get("deny", []) if isinstance(perms, dict) else None
        good = [r for r in deny if isinstance(r, str) and not _SURROGATE.search(r)] if isinstance(deny, list) else []
        for r in good:
            why = "the wiki's settings (%s: %s)" % (f, r)
            m = _SETTINGS_MCP.fullmatch(r)
            if m:
                mcp.setdefault("mcp__" + m.group(1) + ("__" + m.group(2) if m.group(2) not in (None, "*") else ""), why)
            elif C.SHELL_RULE.match(r):
                self.deny_patterns.setdefault(deny_pattern(r), why)
        if not isinstance(deny, list) or len(good) != len(deny):
            self.set_broken(path, "it isn't a JSON object whose permissions.deny is a list of UTF-8 strings",
                            settings=True)

    def add_tool_names(self, plugin: str, mcp: dict[str, str]) -> dict[str, tuple[str, ...]]:
        """The denied MCP rules under every name a tool can have: Claude's
        local mcp__<server>__<tool>, each cloud name of a server the plugin's
        sources/connectors.md pairs (a table that can't be read makes the
        wiki broken; the other names still hold), and Copilot's
        <server>-<tool> of the local server. A rule with no tool part
        (mcp__<server>, or mcp__<server>__ from mcp__<server>__*) names every
        tool of the server: a prefix in deny_servers. Also every cloud name of
        the unread tools no binding frees, into unread (no limits there).
        The pairs, for the bound tools' cloud names: with no MCP rule and no
        unread tool, the table is read for those alone, and one that can't
        be read breaks nothing (the local names are bound all the same)."""
        pairs = self.connector_pairs(plugin, quiet=not (mcp or self.unread))
        for name in list(self.unread):
            server, _, tool = name[len("mcp__"):].partition("__")
            if server in pairs and tool and name not in self.free:
                self.unread.update("mcp__%s__%s" % (c, tool) for c in pairs[server])
        for name, why in mcp.items():
            server, _, tool = name[len("mcp__"):].partition("__")
            if not server:
                continue
            servers = [server, *pairs.get(server, ())]
            self.servers.add(server)
            if tool:
                for s in servers:
                    self.deny_tools.setdefault("mcp__%s__%s" % (s, tool), why)
                self.deny_tools.setdefault("%s-%s" % (server, tool), why)
            else:
                for s in servers:
                    self.deny_servers.setdefault("mcp__%s__" % s, why)
                self.deny_servers.setdefault(server + "-", why)
        return pairs

    def connector_pairs(self, plugin: str, quiet: bool = False) -> dict[str, tuple[str, ...]]:
        """sources/connectors.md's pairs, {local server: (cloud server,
        ...)}; {} and broken (unless quiet) when the table can't be read
        (sourcelib.connector_pairs reads it the same way for the settings)."""
        path = plugin + "/sources/connectors.md"
        items = C.list_(path, "servers") if C.has_fm(path) else []
        if not items:
            if not quiet:
                self.set_broken(path, "no 'servers' list of connector names")
            return {}
        pairs: dict[str, tuple[str, ...]] = {}
        for it in items:
            m = _CONN_PAIR.fullmatch(it)
            if not m:
                if not quiet:
                    self.set_broken(path, "servers item '%s' is not 'local=<server> cloud=<server>[,<server>...]'" % it)
                return {}
            pairs[m.group(1)] = tuple(m.group(2).split(","))
        return pairs

    @staticmethod
    def shell_hit(raw: str, patterns: dict[tuple[str, ...], str]) -> tuple[str, str] | None:
        """(the pattern as shown, what denies it) for the first of patterns
        (deny_pattern) found in raw
        (a command or content as written), or None. Read twice: normalised,
        and normalised with quotes and escapes dropped (_UNESCAPE: gh
        au''th, 'notes-cli' delete), bash's $ before a quote dropped
        ($'auth') and ${IFS}, $IFS, { , } read as spaces
        (notes-cli${IFS}delete, {notes-cli,delete}); each with runs of
        whitespace as one space and .exe, .cmd or .ps1 dropped at a word's
        end. A prefix is found at a boundary on each side, with up to six
        options (and their values) between its words (gh -R o/r auth); an
        empty prefix in any text. A pattern with inner *s is found when
        its parts are, in order, with any text between them (_deny_regex).
        A pattern whose parts' first words a reading doesn't hold is not
        searched for there."""
        second = _BASH_SPACE.sub(" ", _DOLLAR_QUOTE.sub("", raw)) if "$" in raw else raw
        views = {_deny_view(t) for t in (raw, second.translate(_UNESCAPE_BRACES))}
        for p, why in patterns.items():
            if p == ("",):
                return "", why
            firsts = [part.split(" ", 1)[0] for part in p if part]
            views_p = [v for v in views if all(f in v for f in firsts)]
            if not views_p:
                continue
            pat = _DENY_PATTERNS.get(p)
            if pat is None:
                pat = _DENY_PATTERNS[p] = _deny_regex(p)
            if any(pat.search(v) for v in views_p):
                return deny_shown(p), why
        return None

    def tool_hit(self, tool: str) -> str | None:
        """What denies the MCP tool named tool (any of its names), or None."""
        why = self.deny_tools.get(tool)
        if why is not None:
            return why
        return next((w for s, w in self.deny_servers.items() if tool.startswith(s)), None)

    def add_reader(self, f: str, k: str) -> None:
        """An access: tools instance's reader list (reader_deny: add_deny,
        for source_denies): an MCP tool, literal or mcp: (@copilot too),
        into limits or free under its local name, an mcp: one's Copilot
        name into copilot; the MCP tools of an item of a newer form into
        unread; shell items are the settings' alone."""
        items = C.list_(f, "reader")
        bound, servers = instance_servers(f)
        self.servers |= servers
        self.unbound_for_copilot += [] if bound else [k]
        for s in items:
            self.named.update(C.mcp_names(s))
        for s in items:
            p = C.reader_entry(s)
            if isinstance(p, str):
                self.set_broken(f, "reader item '%s' doesn't parse" % s)
                continue
            _, kind, tool, fld, val, _ = p
            tools = C.mcp_names(tool) if kind == C.NEWER else [tool] if tool.startswith("mcp__") else []
            for t in tools:
                names = self.copilot.setdefault(C.copilot_name(t) or "", [])
                names += [] if t in names else [t]
            if kind == C.NEWER:
                self.unread.update(tools)
                continue
            if not tools:
                continue
            cp = C.copilot_name(tool)
            # Every split of cp into server and tool has the server in
            # its text before the last "-".
            if kind == C.MCP and cp and "github" not in lower(cp.rpartition("-")[0]):
                self.copilot_open.add(cp)
            if fld:
                self.limits.setdefault(tool, {}).setdefault(((fld, val, False),), []).append(k)
            else:
                self.free.add(tool)

    @property
    def copilot_bound(self) -> bool:
        return not self.unbound_for_copilot

    def set_broken(self, f: str, reason: str, settings: bool = False) -> None:
        if self.broken:
            return
        self.broken = (
            "%s file '%s' can't be used: %s. Until it is fixed, shell commands and Write/Edit "
            "are refused (fail closed), except git status/log/diff/show and {wiki} sources "
            "list/show/contract; Read still works on the file. The user fixes it with "
            "%s, outside the session." % ("settings" if settings else "source", f, reason, "an editor" if settings
                                          else "{wiki} install-source-file in a terminal, or an editor"))


def git_top(d: str) -> str:
    """The git top level of folder d, "" if none (or d isn't a folder)."""
    if not d or not os.path.isdir(native(d)):
        return ""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", native(d), "rev-parse", "--show-toplevel"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, check=False)
    except OSError:
        return ""
    return r.stdout.decode("utf-8", errors="surrogateescape").rstrip("\n") if r.returncode == 0 else ""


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

def texts(call: HookCall) -> tuple[str, ...]:
    """The command and its other readings (hookjson: lines joined where
    they continue, Unicode spaces, quotes and dashes as PowerShell reads
    them), as written: what the text checks match. Exemptions (a plain
    script call, a wiki.py call, a diagnostic) are judged on the command
    alone; a command with a line break holds a ; and is none of them."""
    return (call.command,) + call.readings  # noqa: RUF005  # no style-only change here (docs/adr.md, 16)


def args_are_data(call: HookCall, ctx: Context) -> bool:
    """True for a valid wiki.py call, or a plain call of an allowed script
    from the Bash or Monitor tool (bash_script; no ( or ) PowerShell would
    run, ps_active): their arguments are data (a search pattern, a file
    name), so the checks that look for a command in the text (no_gh_write,
    source_denies, nested_claude, git_config) skip them."""
    return ctx.wiki_call() is not None or ctx.bash_script(norm(call.command)) is not None


def unescaped(cmd: str) -> list[str]:
    """cmd, and cmd with quotes and escapes dropped (_UNESCAPE) when that
    differs: the second reading of no_push, nested_claude and
    git_config."""
    u = cmd.translate(_UNESCAPE)
    return [cmd, u] if u != cmd else [cmd]


def no_push(call: HookCall, ctx: Context) -> str | None:
    """git push in a shell command, or any tool of a GitHub MCP server
    (push_files, merge_pull_request and the like push past git). First, so
    no exception can let one through. Also read with quotes and escapes
    dropped (git pu''sh)."""
    if call.kind == "mcp":
        server = call.tool[len("mcp__"):].split("__", 1)[0]
        return github_tool(call.tool, ctx) if "github" in lower(server) else None
    if call.kind != "shell":
        return None
    if any("push" in t and _PUSH.search(_STASH_PUSH.sub("git stash", t))
           for r in texts(call) for t in map(norm, unescaped(r))):
        return "git push is not allowed in wiki sessions. Commit locally; the user pushes.%s" % save_hint(ctx)
    return None


def github_tool(tool: str, ctx: Context) -> str:
    """The refusal of a GitHub tool (no_push, known_tool)."""
    return ("%s is a GitHub tool, and GitHub tools are not allowed in wiki sessions "
            "(they can push). Commit locally; the user pushes.%s" % (tool, save_hint(ctx)))


def save_hint(ctx: Context) -> str:
    """" Or run /wiki:save." when saving is on for the wiki: its
    .claude/settings.wiki.json in the working tree is a regular file (not a
    FIFO, which open would wait on) that parses as a JSON object whose
    "save" object has "enabled": true. Wording only (the push is refused
    either way), so the working-tree copy is enough (save reads HEAD's);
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
    call (wiki.py run <type> gh.py ...) passes."""
    if call.kind != "shell":
        return None
    if not any(_GH_CMD.search(norm(t)) for t in texts(call)) or args_are_data(call, ctx):
        return None
    return ("gh api, pr, repo, release, workflow, secret, variable and gist are not allowed "
            "in wiki sessions: they can write to GitHub past git. Commit locally; the user "
            "pushes. A source reads GitHub only through its wrapper (see its SOURCE.md).")


def search_hint(p: str) -> str:
    """A search pattern for the denied prefix p that doesn't hold it: its
    spaces as dots (gh.api), or for one word its last letter a dot
    (proton-driv.)."""
    p = p.rstrip("*")  # a glued * (rm*)
    return p.replace(" ", ".") if " " in p else p[:-1] + "."


def source_denies(call: HookCall, ctx: Context) -> str | None:
    """A source's write or forbidden tool (Sources: reader_deny and
    forbidden_tools; the wiki's settings denies): a shell command holding a denied prefix, whatever
    the shell tool (Sources.shell_hit); an MCP tool under any of its
    names, Copilot's <server>-<tool> (kind unknown) included, so it gets
    this message rather than known_tool's. The arguments of a plain call
    of an allowed script or of a valid wiki.py call are data (a search
    pattern), not a command: only an empty prefix (Bash(*)) refuses such
    a call, as no_gh_write lets it pass (args_are_data: not a chained
    call, nor one with a ( or ) PowerShell would run)."""
    if call.kind not in ("shell", "mcp", "unknown") or not ctx.wiki_root:
        return None
    s = ctx.sources
    if call.kind == "shell":
        patterns = s.deny_patterns
        if args_are_data(call, ctx):
            patterns = {p: w for p, w in patterns.items() if p == ("",)}
        got = next((g for g in (s.shell_hit(t, patterns) for t in texts(call)) if g), None)
        if got is None:
            return None
        return ("command matches '%s', denied by %s. The guard matches the command's text "
                "whatever the shell, so a commit message naming it is refused too: leave it out "
                "(to search for it, write the pattern without it, e.g. '%s'). Sources are read "
                "only as their SOURCE.md says (a wrapper script, MCP tools or a reader); other "
                "commands the user runs in a terminal." % (got[0], got[1], search_hint(got[0])))
    why = s.tool_hit(call.tool)
    if why is None:
        return None
    return ("%s is denied by %s, under each of its names. Sources are read only as their "
            "SOURCE.md says; a source's write tools are never called." % (call.tool, why))


def shell_has_command(call: HookCall, ctx: Context) -> str | None:  # noqa: ARG001  # decide calls every check with (call, ctx)
    """A shell call without a command (fail closed)."""
    if call.kind == "shell" and not call.command:
        return "%s call without a command; refusing (fail closed)." % call.tool
    return None


def write_has_path(call: HookCall, ctx: Context) -> str | None:  # noqa: ARG001  # decide calls every check with (call, ctx)
    """A write call without file_path (fail closed)."""
    if call.kind == "write" and not call.paths:
        field = "notebook_path" if call.tool == "NotebookEdit" else "file_path"
        return "%s call without %s; refusing (fail closed)." % (call.tool, field)
    return None


def known_tool(call: HookCall, ctx: Context) -> str | None:
    """A built-in on hookjson.DENIED (any case) or another case of a checked
    tool's name (hookjson.other_spelling); an unopened tool whose name holds
    github; in a wiki, an unopened Copilot MCP name <server>-<tool> of a
    known server, or any while the wiki is broken or not bound for Copilot
    (unopened; decide opens the bound ones and copilot-reads.md's). Refused.
    Any other tool the guard doesn't classify passes to the client's own
    permission policy, which may not ask (docs/adr.md, 3; O1)."""
    why = hookjson.DENIED.get(lower(call.tool))
    if why:
        return "%s is not allowed in wiki sessions: %s." % (call.tool, why)
    if call.kind != "unknown":
        return None
    if hookjson.other_spelling(call.tool):
        return ("%s is not allowed in wiki sessions: it is another spelling of a tool the guard checks under "
                "its own name; refused so a client change can't skip the checks." % call.tool)
    if "github" in lower(call.tool):
        return github_tool(call.tool, ctx)
    return unopened(call, ctx)


def nested_claude(call: HookCall, ctx: Context) -> str | None:
    """A shell command that starts a nested claude or copilot session: it
    would run without this guard's settings, or change the plugins. Read
    as written and with quotes and escapes dropped (c\\opilot), in every
    reading (texts); not in the arguments of a plain script call or a
    wiki.py call (args_are_data)."""
    if call.kind != "shell" or args_are_data(call, ctx):
        return None
    for text in (norm(u) for r in texts(call) for u in unescaped(r)):
        m = _CLAUDE_CMD.search(text) if "claude" in text or "copilot" in text else None
        if m is None:
            continue
        if (m.group(1) or m.group(2) or m.group(3)) == "copilot":
            return ("starting a nested Copilot CLI session (copilot) is not allowed in wiki sessions. "
                    "The user runs copilot in a terminal.")
        return ("starting a nested Claude session (claude) is not allowed in wiki sessions. "
                "The user runs claude in a terminal.")
    return None


def _read_word(s: str, i: int, ps: bool, stop: str) -> tuple[str, int, int]:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    """One word of s from i as bash (ps False) or PowerShell reads it:
    (its text, W_PLAIN, W_DYN or W_SPLIT, the index after it). Quotes
    removed ('...', "...", PowerShell's '' and "" inside them), escapes
    applied (bash's backslash, PowerShell's backtick). A variable inside
    double quotes is W_DYN; an unquoted variable, glob, brace, ( or
    command substitution, PowerShell's @ , and --%, and a quote left open
    are W_SPLIT. It ends at whitespace, ; | & ) < > (PowerShell: }), or
    stop, the quote a bash -c "..." opened."""
    out: list[str] = []
    flag = W_PLAIN
    n = len(s)
    esc = "`" if ps else "\\"
    while i < n:
        c = s[i]
        if c in " \t\v\f;|&)<>" or c == stop or (ps and c == "}"):
            break
        if c == "'":
            while True:
                k = s.find("'", i + 1)
                if k < 0:
                    return "".join(out), W_SPLIT, n
                out.append(s[i + 1:k])
                i = k + 1
                if not (ps and s.startswith("'", i)):
                    break
                out.append("'")
            continue
        if c == '"':
            j = i + 1
            while True:
                if j >= n:
                    return "".join(out), W_SPLIT, n
                ch = s[j]
                if ch == '"':
                    if ps and s.startswith('"', j + 1):
                        out.append('"')
                        j += 2
                        continue
                    break
                if ch == esc and j + 1 < n and (ps or s[j + 1] in '"\\$`'):
                    out.append(s[j + 1])
                    j += 2
                    continue
                if ch == "$" or (not ps and ch == "`"):
                    flag = max(flag, W_DYN)
                out.append(ch)
                j += 1
            i = j + 1
            continue
        if c == esc:
            out.append(s[i + 1:i + 2])
            i += 2
            continue
        if not ps and c == "`":
            k = s.find("`", i + 1)
            return "".join(out), W_SPLIT, n if k < 0 else k + 1
        if c in "$*?[{}(" or (ps and (c == "," or (c == "@" and not out))):
            flag = W_SPLIT
        out.append(c)
        i += 1
    w = "".join(out)
    return w, (W_SPLIT if ps and w == "--%" else flag), i


def shell_words(s: str, i: int, ps: bool, stop: str = "") -> list[tuple[str, int]]:
    """_shell_words' words."""
    return _shell_words(s, i, ps, stop)[0]


_PS_ACTIVE_RE = re.compile("[(){}\u0085\u2028\u2029]")
_PS_SINGLE = "'\u2018\u2019\u201a\u201b"
_PS_DOUBLE = '"\u201c\u201d\u201e'


# What PowerShell runs or evaluates in an argument, outside quotes: a
# subexpression ( ), a script block or hashtable { } (@{k = <statement>}
# runs the statement; @( ) and @{ } begin with these), and the line
# breaks it may take U+0085, U+2028 and U+2029 for.
_PS_ACTIVE = "(){}\u0085\u2028\u2029"


def ps_active(cmd: str) -> bool:
    """True if cmd, read with PowerShell's quoting, has ( ) { } or a
    Unicode line break outside quotes: PowerShell runs what is in them,
    even as an argument of a command it then can't find (Copilot's shell
    tool may carry PowerShell text). Quotes: '...' and "..." with their
    typographic forms (U+2018-U+201B single, U+201C-U+201E double), any of
    a kind ending a string any other opened (so "x \u201d @{...} \u201c"
    has its hashtable outside), the backtick escape. A plain script call
    never has one (allowed_script). A bare @ (a splat, an e-mail address)
    runs nothing; @( and @{ are caught by their bracket."""
    if not any(c in cmd for c in _PS_ACTIVE):
        return False
    q = ""
    i, n = 0, len(cmd)
    while i < n:
        c = cmd[i]
        if q:
            if c == "`" and q is _PS_DOUBLE:
                i += 1
            elif c in q:
                q = ""
        elif c == "`":
            i += 1
        elif c in _PS_SINGLE:
            q = _PS_SINGLE
        elif c in _PS_DOUBLE:
            q = _PS_DOUBLE
        elif c in _PS_ACTIVE:
            return True
        i += 1
    return False


def _shell_words(s: str, i: int, ps: bool, stop: str = "") -> tuple[list[tuple[str, int]], int]:
    """_iter_words' words, and the index where the segment ends (len(s)
    at the end)."""
    end = [len(s)]
    return list(_iter_words(s, i, ps, stop, end)), end[0]


def _iter_words(s: str, i: int, ps: bool, stop: str = "",  # noqa: C901  # docs/adr.md, 22
                end: list[int] | None = None) -> Iterator[tuple[str, int]]:
    """The words of the command segment of s that starts at i, as bash (ps
    False) or PowerShell reads them (_read_word: each with its W_ flag),
    up to ; | & ) (PowerShell: }), a comment or stop, one at a time (a
    caller may stop early). Redirections and their targets are left out
    (2>/dev/null, >out x is x); a process substitution <(...) is a
    W_SPLIT word. Empty words ('', "") are kept. end, if given, gets the
    index where the segment ends."""
    n = len(s)
    while True:
        while i < n and s[i] in " \t\v\f":
            i += 1
        if (i >= n or s[i] in ";|)#" or s[i] == stop or (ps and s[i] == "}")
                or (s[i] == "&" and not s.startswith("&>", i))):
            break
        if s[i] in "<>&":
            j = i
            while j < n and s[j] in "<>&":
                j += 1
            if s.startswith("(", j):
                yield "", W_SPLIT
                break
            if s[j - 1] == "&" and j < n and (s[j].isdigit() or s[j] == "-"):
                i = j + 1
                continue
            while j < n and s[j] in " \t\v\f":
                j += 1
            i = _read_word(s, j, ps, stop)[2]
            continue
        w, flag, j = _read_word(s, i, ps, stop)
        if j < n and s[j] in "<>" and w and (w == "*" or (flag == W_PLAIN and w.isdigit())):
            i = j  # a redirection's file descriptor (2>, *>)
            continue
        yield w, flag
        i = j
    if end is not None:
        end[0] = i


_GIT_UNREADABLE = ("git's options or subcommand can't be read here (a variable, a glob, a command "
                   "substitution or a quote left open): write git and its options plainly.")


def git_problem(words: Iterable[tuple[str, int]]) -> str | None:  # noqa: PLR0911  # docs/adr.md, 22
    """For git's words (shell_words or _iter_words, after "git"): the
    reason to refuse them, or None. -c or --config-env among git's own
    options; a word there that can't be read (W_SPLIT, or W_DYN but as an
    option's value); git config other than a read with plain words
    (git_config_read); git clone with -c, --config or a word that can't be
    read. Reads past the subcommand only for config and clone."""
    it = iter(words)
    sub = ""
    for w, flag in it:
        if flag != W_PLAIN:
            return _GIT_UNREADABLE
        if not w.startswith("-"):
            sub = lower(w)
            break
        if w.startswith("-c") or w.startswith("--config-env"):  # noqa: PIE810  # no style-only change here (docs/adr.md, 16)
            return ("git -c and git --config-env are not allowed in wiki sessions: a setting given "
                    "on git's command line can run a program (core.pager, core.sshCommand, "
                    "alias.*). Run git without it, even a harmless one such as core.quotepath=off; "
                    "the user runs such a command in a terminal.")
        if w in _GIT_VALUE_OPTS and next(it, ("", W_PLAIN))[1] == W_SPLIT:
            return _GIT_UNREADABLE
    if sub not in ("config", "clone"):
        return None
    rest = list(it)
    plain = all(f == W_PLAIN for _, f in rest)
    if sub == "config" and not (plain and git_config_read([w for w, _ in rest])):
        return ("git config may only read in wiki sessions (--get, --get-all, --get-regexp, "
                "--get-urlmatch, --list, get, list, or a key alone: git config user.name), its "
                "words written plainly: a setting can run a program in every later git call. The "
                "user changes git's settings in a terminal.")
    if sub == "clone" and not (plain and not any(
            w == "--config" or w.startswith(("-c", "--config=")) for w, _ in rest)):
        return ("git clone with -c or --config (or a word that can't be read) is not allowed in "
                "wiki sessions: the setting goes into the new clone and can run a program there.")
    return None


def git_config_read(args: list[str]) -> bool:
    """True if git config's words args only read: one read (--get,
    --get-all, --get-regexp, --get-urlmatch, --list, -l, or get or list
    first among the plain words) with plain words after it that are no
    write subcommand, or a key alone (git config user.name, a / allowed:
    branch.feature/x.remote); scope options (_GIT_CONFIG_SCOPE,
    --file/-f/--blob <value>, --file=, --blob=, --type=) anywhere. Any
    other option is refused (--default, --bool, --type <t>, --get-color,
    --no-includes, get --all ...)."""
    flags: list[str] = []
    words: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in _GIT_CONFIG_SCOPE or a.startswith(("--file=", "--blob=", "--type=")):
            continue
        if a in _GIT_CONFIG_SCOPE_VALUE:
            i += 1
            continue
        if a.startswith("-"):
            flags.append(a)
        else:
            words.append(a)
    if any(w in _GIT_CONFIG_WRITE_WORDS for w in words):
        return False
    if flags:
        return len(flags) == 1 and flags[0] in _GIT_CONFIG_READ_FLAGS
    if words and words[0] in ("get", "list"):
        return True
    return len(words) == 1 and bool(_GIT_CONFIG_KEY.fullmatch(words[0]))


def git_config(call: HookCall, ctx: Context) -> str | None:
    """git's configuration from a shell command, where "git" is a command
    word (_GIT_CMD): git_problem for its words as bash reads them and as
    PowerShell does, in the command as written and with quotes and
    escapes dropped (g''it, git -"c"; its words then taken as plain);
    refused if any reading is. And an assignment
    of GIT_CONFIG_COUNT and the like (_GIT_CONFIG_ENV). Under Copilot's
    --allow-all nothing else stops them; Claude would have prompted. In
    every reading (texts); not in the arguments of a plain script call or
    a wiki.py call (args_are_data)."""
    if call.kind != "shell" or args_are_data(call, ctx):
        return None
    for r in texts(call):
        why = _git_config_text(r)
        if why:
            return why
    return None


def _git_config_text(cmd: str) -> str | None:
    """git_config for one reading of the command."""
    for k, text in enumerate(unescaped(cmd)):
        if "git" not in lower(text):
            continue
        for m in _GIT_CMD.finditer(text.replace("\\", "/")):
            for ps in (False, True):
                words: Iterable[tuple[str, int]] = _iter_words(text, m.end(), ps, m.group(1) or "")
                if k:
                    # Without its quotes a quoted variable is not split.
                    words = ((w, W_PLAIN) for w, _ in words)
                why = git_problem(words)
                if why:
                    return why
    if "git_config_" in norm(cmd) and _GIT_CONFIG_ENV.search(norm(cmd)):
        return ("GIT_CONFIG_COUNT, GIT_CONFIG_PARAMETERS, GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM and "
                "GIT_CONFIG_KEY_<n>/VALUE_<n> set in a command are not allowed in wiki sessions: "
                "they configure git as -c does. Run git without them.")
    return None


def wiki_form(call: HookCall, ctx: Context) -> str | None:  # noqa: PLR0911  # docs/adr.md, 22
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


_LIMITED = ("limited_tools in the contract of %s). Give each of these inputs that value; the guard refuses any "
            "other call of it.")
_BOUND = "reader binding of %s). Call it only for the operations the source's binding names."


def reader_tools(call: HookCall, ctx: Context) -> str | None:
    """An MCP call to a tool the reader bindings name only with limits,
    with none of their values; or to a tool a contract limits
    (Sources.limited), matching none of its entries, bound free or not.
    An entry matches when every pair's input is a string with its value:
    exactly, or for a parameter's value without regard to ASCII case."""
    if call.kind != "mcp" or not ctx.wiki_root:
        return None
    s, tool = ctx.sources, call.tool
    if s.broken and tool in s.named:
        return s.broken
    if tool in s.unread and tool not in s.free and tool not in s.limits:
        return _UNREAD % tool
    for lim, why in ((s.limited.get(tool), _LIMITED), (None if tool in s.free else s.limits.get(tool), _BOUND)):
        if not lim or any(all(fld in call.inputs and (lower(call.inputs[fld]) == lower(val) if fold
                                                       else call.inputs[fld] == val)
                              for fld, val, fold in entry) for entry in lim):
            continue
        allowed = sorted({" ".join("%s=%s" % p[:2] for p in entry) for entry in lim}, key=C.bytes_key)
        keys = sorted({k for ks in lim.values() for k in ks}, key=C.bytes_key)
        return "%s may be called here only with %s (the %s" % (tool, " or ".join(allowed), why % ", ".join(keys))
    return None


def reader_inputs(call: HookCall, ctx: Context) -> str | None:
    """An MCP call to a bound reader tool (Sources.bound) or a tool of
    sources/copilot-reads.md (Context.read_tools) with a top-level string
    input naming a protected path or a filesystem instance's root, as the
    shell checks find them; nested values aren't read."""
    if call.kind != "mcp" or not ctx.wiki_root or (call.tool not in ctx.sources.bound
                                                   and call.tool not in ctx.read_tools()):
        return None
    for fld, v in call.inputs.items():
        t = norm(v)
        # Realpath forms hold a "/" (a bare $variable is no path in JSON): a
        # value with none is matched without them; a query resolves no path.
        if "/" in t:
            hit = ctx.protected_hit(t) or contains_any(t, ctx.roots()[0])
        else:
            hit = contains_any(t, ctx.protected_paths) or contains_any(t, ctx.sources.roots)
        if hit:
            return ("%s's input '%s' names '%s'. A reader tool's text inputs may not name protected paths or "
                    "source folders; an output folder, if the tool takes one, goes under the cache "
                    "(~/.cache/wiki-sources/...)."
                    % (call.tool, fld, as_given(v, hit)))
    return None


def old_script(s: str | None) -> str:
    """The wiki.py command a script path names when it ends in
    /scripts/<command>.sh, one of the plugin's former .sh scripts (any
    folder: the wikis' settings may still allow them by wildcard), else
    ""."""
    if s is None or not s.endswith(".sh"):
        return ""
    head, _, name = s[:-3].rpartition("/")
    name = name if (head == "scripts" or head.endswith("/scripts")) else ""
    return name if name in MODEL_CALLABLE - {"run", "expand-saved", "ontology", "query"} else ""


def lookalike_script(call: HookCall, ctx: Context) -> str | None:
    """A plain call of one of the plugin's former .sh scripts (old_script)
    or of a */sources/<type>/<x>.sh, anywhere, of a standard type (any
    shell tool): refused, naming the call form. Another */sources/*/*.sh
    outside the wiki's local types (Bash): the wikis' settings allow
    wrappers by wildcard, so a lookalike must not run."""
    cmd = norm(call.command) if call.kind == "shell" else ""
    if not cmd or ctx.shell_exempt(cmd):
        return None
    s = ctx.script_path(cmd)
    old = old_script(s)
    if old:
        return ("the plugin's scripts run only in the call form: {wiki} %s <arguments>, {wiki} as "
                "the session context names it; %s.sh is no longer one of them." % (old, old))
    p = ("//" + (s or "")).rsplit("/", 3)[-3:]
    c = "%s/sources/%s/SOURCE.md" % (ctx.plugin, p[1])
    if p[0] == "sources" and _SCRIPT_NAME.fullmatch(p[2]) and os.path.isfile(c):
        w = next((n for n in (p[2], p[2][:-2] + "py") if n in C.list_(c, "scripts")), "<wrapper>")
        return ("the plugin's source wrappers run only in the call form: {wiki} run %s %s <arguments>, "
                "as the type's contract lists them ({wiki} sources contract %s); a plain call of %s "
                "is refused." % (p[1], w, p[1], p[2]))
    s = s if call.shell == "bash" else None  # the rest: Bash and Monitor only
    if s is not None and ps_active(cmd) and ctx.allowed_script(_PS_ACTIVE_RE.sub("", cmd)):
        return ("the call of %s holds ( ) { } or a Unicode line break outside quotes, which "
                "PowerShell runs as a command. Put such an argument in quotes; a script call must "
                "be plain." % s.rsplit("/", 1)[-1])
    if s is not None and source_script(s):
        return ("'%s' is not this plugin's copy or not a script its contract lists. "
                "Run the wiki's scripts from the plugin folder the skills name." % as_given(call.command, s))
    return None


def save_words(ctx: Context) -> list[str] | None:
    """The arguments of a valid wiki.py save call (parsed, quoted ones
    unquoted, not lowercased); None for any other command."""
    argv = ctx.wiki_call()
    return argv[2:] if argv is not None and argv[1] == "save" else None


def save_permission(words: list[str] | None) -> bool:
    """True for save words with any argument but --check, --update and
    --unattended: the permission case, whatever the spelling (--al""low,
    --allo, --{allow,check} too)."""
    return words is not None and any(w not in SAVE_FLAGS for w in words)


def allow_problem(words: list[str]) -> str:  # noqa: PLR0911  # docs/adr.md, 22
    """What keeps save's words from being --allow followed by plain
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
        # A space only in the call form's '...'.
        if _SAVE_PATH_INVISIBLE.search(p) or " " in p:
            return "a path holds a control, invisible or space character"
        bad = contains_any(p, _SAVE_PATH_BAD + _PS_SINGLE + _PS_DOUBLE)
        if bad:
            return "path '%s' contains '%s'" % (p, bad)
        if p.startswith("-"):
            return "path '%s' starts with '-'" % p
        if ".." in p.split("/"):
            return "path '%s' has a '..' segment" % p
    return ""


def save_form(call: HookCall, ctx: Context) -> str | None:  # noqa: PLR0911  # docs/adr.md, 22
    """wiki.py save other than with plain arguments: any command naming
    save.sh (the old form, chained, substituted, through a variable, a
    copy outside the plugin), the permission case from Monitor or
    PowerShell, or permission-case words that aren't --allow followed by
    plain paths. Only the Bash call gets the permission prompt (save_ask);
    any other form could save those paths without it. Known false
    positive: any command naming save.sh, a commit message too. Also any
    command naming save.py's test seams (WIKI_SAVE_TEST_*, which point a
    save at a local test repository): no session sets them, in front of
    the call or as an export of its own."""
    if call.kind != "shell":
        return None
    if any("wiki_save_test_" in norm(t) for t in texts(call)):
        return ("WIKI_SAVE_TEST_* are save's test settings, not for wiki sessions. Run {wiki} save "
                "plainly, with its arguments only.")
    words = save_words(ctx)
    if words is None:
        if not any(_SAVE_WORD.search(norm(t)) for t in texts(call)):
            return None
        return ("save runs only as {wiki} save, one per Bash call, with --check, --update, "
                "--unattended or --allow <paths> (no ; & | < > $ or backtick, no variable). Any "
                "command naming save.sh is refused, a commit message too: leave the name out.")
    if not save_permission(words):
        return None
    if call.tool != "Bash":
        return ("{wiki} save with an argument other than --check, --update or --unattended (--allow "
                "<paths>) runs only from the Bash tool, which asks the user. Run it as a Bash call.")
    problem = allow_problem(words)
    if problem:
        return ("{wiki} save's arguments are --check, --update, --unattended or --allow followed by "
                "plain paths (no quotes, * ? [ ] { } ( ) ~ # \\ = ! ^, no '..', at most %d paths); "
                "here %s. Run the call exactly as save printed it." % (SAVE_MAX_PATHS, problem))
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
    hit = word = ""
    for t in map(norm, texts(call)):
        hit = ctx.protected_hit(t) or contains_any(t, ctx.guard_forms)
        word = "" if hit else contains_any(t, ctx.sources.guard_words)
        if hit or word:
            break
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
            "reader); guard and source files are edited by the user.%s" % (as_given("\n".join(texts(call)), hit or word), how, ps))


def roots_shell(call: HookCall, ctx: Context) -> str | None:
    """A shell command naming a filesystem instance's root."""
    if call.kind != "shell":
        return None
    cmd = norm(call.command)
    if ctx.shell_exempt(cmd):
        return None
    roots, agent_roots = ctx.roots()
    hit = next((h for h in (contains_any(norm(t), roots) for t in texts(call)) if h), "")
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
    """Non-Markdown content naming a guard word, or a forbidden_tools
    prefix at a boundary (Sources.shell_hit; an empty prefix, Bash(*), is
    for shell calls only): a helper script around a source's CLI, which no
    shell check would see when it runs. Checked unless every path the call
    names is Markdown."""
    if call.kind != "write" or all(norm(v).endswith(".md") for v in call.paths):
        return None
    raw = " ".join(call.contents)
    hit = contains_any(norm(raw), ctx.sources.guard_words)
    if not hit:
        got = ctx.sources.shell_hit(raw, {p: w for p, w in ctx.sources.forbidden_patterns.items()
                                          if p != ("",)})
        hit = got[0] if got else ""
    if hit:
        return ("non-Markdown content calling '%s' is not allowed; read the source as "
                "its SOURCE.md says." % hit)
    return None


CHECKS: list[Check] = [
    no_push,
    no_gh_write,
    source_denies,
    shell_has_command,
    write_has_path,
    known_tool,
    nested_claude,
    git_config,
    wiki_form,
    agent_only_read,
    broken_sources,
    agent_only_ops,
    reader_tools,
    reader_inputs,
    lookalike_script,
    save_form,
    protected_shell,
    roots_shell,
    protected_write,
    roots_write,
    guard_words_write,
]


def save_ask(call: HookCall, ctx: Context) -> str | None:
    """For a Bash call of wiki.py save in the permission case
    (save_form has let only --allow followed by plain paths through), which
    every check lets through: the reason for the user's permission prompt,
    naming exactly those paths; else None. Not a check: it never refuses,
    and runs only when no check does."""
    if call.tool != "Bash":
        return None
    words = save_words(ctx)
    if words is None or not save_permission(words) or allow_problem(words):
        return None
    return ("saving will push changes to: %s. These paths can change how Claude, git or the "
            "host behave in this wiki. Check the diff first (git diff <base>..HEAD -- <paths>), "
            "then choose Yes, not \"don't ask again\"." % " ".join(words[1:]))


def decide(call: HookCall, ctx: Context | None = None) -> tuple[Check, str] | tuple[None, None]:
    """(check, reason) for the first check in CHECKS that refuses the call,
    or (None, None). An unknown tool: first its own source denies and
    copilot_unread; then, for a Copilot MCP name the bindings know
    (copilot_names), or a Copilot read tool (copilot_read), the checks once
    per canonical name, the call becoming that kind mcp call (call is
    changed), a reason naming the call too. An unknown tool without a dash
    (Agent, Skill: most calls) can't be a source's: known_tool alone."""
    if ctx is None:
        ctx = Context(call)
    if call.kind == "unknown" and "-" not in call.tool:
        r = known_tool(call, ctx)
        return (known_tool, r) if r else (None, None)
    names = copilot_names(call, ctx) or copilot_read(call, ctx)
    called = call.tool
    for pre in (source_denies, copilot_unread) if call.kind == "unknown" else ():
        reason = pre(call, ctx)
        if reason is not None:
            return pre, reason
    if names:
        call.kind = "mcp"
    for tool in names or [called]:
        call.tool = tool
        for check in CHECKS:
            reason = check(call, ctx)
            if reason is not None:
                return check, reason + (" (Copilot's name: %s)" % called if names else "")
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
    except BaseException as e:  # noqa: BLE001  # fail closed: any failure blocks the call
        try:
            sys.stderr.write("wiki guard: guard.py failed (%s); refusing (fail closed).\n" % type(e).__name__)
        finally:
            os._exit(2)


if __name__ == "__main__":
    run()
