"""hookjson.py: read PreToolUse hook input, Claude Code's or Copilot CLI's,
and write the guard's replies: deny(reason), ask(reason) and allow(reason),
the PreToolUse "deny", "ask" and "allow" replies, JSON on stdout with exit
0. A call the guard lets through without a reply is exit 0, no output;
the JSON allow is only for a wiki.py call in the call form (guard.py).

parse(raw) takes the hook JSON as bytes and returns a HookCall, or None when
the input can't be used: not valid JSON, not an object, no tool_name, a
tool_input that isn't an object (except Copilot's patch, below), a cwd or
agent_id that isn't a string, or, for a tool the guard checks (shell, write,
read), a field it reads that isn't a string (JSON null counts as absent: an
optional field may be null), or a field given in both spellings. Callers
block on None (fail closed). The input of any other tool is not read, so it
may hold lists, objects or numbers.

One parser for both clients, which spell some fields differently (Claude's
first): file_path or path, content or file_text, new_string or new_str
(MultiEdit's edits[] entries too); old_string or old_str is not read.
Grep's and Glob's path is Claude's; Copilot's paths is a string or a list
of strings (any other type, or a non-string entry: None), each entry
checked. Both spellings of one field non-empty is refused (None): file_path
and path, path and paths, content and file_text, new_string and new_str.

Copilot's patch: an Edit whose tool_input is a string, the patch text
before Copilot applies it. Blank lines may stand before "*** Begin Patch"
and after "*** End Patch"; between them only file sections:
  *** Add File: <path>     then lines "+<text>" (a blank line is an
                           empty one);
  *** Delete File: <path>  no lines;
  *** Update File: <path>  optionally "*** Move to: <path>" as the next
                           line, then hunk lines: "@@" or "@@ <context>",
                           " <context>", "-<old>", "+<new>", blank, and
                           "*** End of File".
Every target (Move's too) is a write path, in patch order; the "+" lines,
without the "+", are its contents, joined as one Write's content. A
target is taken exactly as written after the header's ": ". Anything else
is unparseable, None: a missing marker, another "*** " line, an empty
target or one starting or ending with whitespace or a control character,
a line before the first section, text outside the markers, no section, or
a line break other than LF and CRLF (a lone CR, U+2028, U+2029, U+0085,
vertical tab, form feed).

Every tool is classified (kind()):
  shell     Bash, PowerShell, Monitor (its command; a Monitor WebSocket
            watch, with ws and no command, runs none and is "harmless");
  write     Write, Edit (Copilot's patch too), MultiEdit, NotebookEdit;
  read      Read, Grep, Glob;
  harmless  the built-in tools in HARMLESS, Claude's and Copilot's, which
            neither run commands nor write or read files;
  mcp       any mcp__* tool (settings rules govern them; the guard checks
            only the reader bindings' limits, docs/adr.md, 11);
  unknown   anything else, which the guard refuses, but for a Copilot
            MCP name <server>-<tool> a reader binding names (guard.decide).

A HookCall says what the call does, whatever the tool:
  tool      the tool name as Claude Code sends it;
  kind      as above;
  shell     "bash" (Bash, Monitor) or "powershell" for a shell call, else "";
  command   the shell command ("" if none);
  paths     the paths the call names, empty ones left out: a write call's
            file_path (or path) and notebook_path, or every target of a
            patch; a read call's file_path (or path), then every entry of
            paths;
  contents  what a write call writes: content (or file_text), new_source,
            then every new_string (or new_str); a patch's added lines;
  pattern   Grep's/Glob's pattern and glob, joined by a space;
  subagent  the hook input's agent_id ("" in the main session);
  cwd       the hook input's cwd;
  readings  other readings of the command, for the checks that match
            text (_readings): the lines joined where they continue, and
            Unicode whitespace, quotes and dashes as PowerShell reads them;
            () for most commands. Never a plain call's: a command with a
            line break holds a ;, so it is no plain call anyway;
  tab       True when the command held a tab before cleaning (below): the
            guard sees a space there, which a shell would not, so the
            wiki.py call form refuses it;
  inputs    an mcp or unknown call's top-level tool_input fields that
            are strings (others left out), unchanged (an unknown one may be
            a Copilot MCP name the guard knows: guard.decide); {} for every
            other kind.

- \\uXXXX escapes are decoded, and every MultiEdit new_string is read;
- newlines and carriage returns in a value become ";" so a multi-line
  command looks chained; a tab becomes a space; a command that continues
  a line (bash's backslash-newline, PowerShell's backtick-newline) gets
  each shell's joined reading in readings (_readings); so does one with
  Unicode whitespace, typographic quotes or dashes;
- "description" is never read, so prose can't trigger the guard.

norm() lowercases ASCII letters only, so the guard's matching doesn't depend
on the locale.
"""

from __future__ import annotations

import json

# Built-in tools that don't run commands, write files or read files: the
# guard lets them pass. A tool on none of the lists here is refused.
HARMLESS = frozenset((
    "Agent", "Artifact", "AskUserQuestion", "CronCreate", "CronDelete", "CronList",
    "EndConversation", "EnterPlanMode", "EnterWorktree", "ExitPlanMode", "ExitWorktree",
    "ListAgents", "ListMcpResourcesTool", "PushNotification", "ReadMcpResourceTool", "ReadNotifications",
    "RemoteTrigger", "ReportFindings", "ScheduleWakeup", "SendFeedback", "SendMessage",
    "SendUserFile", "ShareOnboardingGuide", "Skill", "SubagentHandback", "TaskCreate", "TaskGet",
    "TaskList", "TaskStop", "TaskUpdate", "TaskOutput", "TodoWrite", "ToolSearch",
    "WaitForMcpServers", "WebFetch", "WebSearch", "Workflow",
    # The same tools' names in older Claude Code versions: Agent, TaskOutput, TaskStop.
    "Task", "BashOutput", "KillShell",
    # Copilot CLI's names (its Agent is Claude's), each added once a recorded
    # payload showed it (tests/fixtures/clients/).
    "skill", "stop_bash", "task_complete", "tool_search_tool",
    # Copilot's memory tool, from a live denial: it writes only to Copilot Memory,
    # any scope (the owner's call), never to the wiki, its sources or git.
    "store_memory",
    # Copilot's session tools, from a live denial. send_session_message sends text
    # to another session, which the guard doesn't cover there: the owner's call.
    "list_sessions", "send_session_message",
    # Copilot's agent tools: write_agent (text to a running agent, itself under
    # the guard) from a live denial; read_agent and list_agents, the owner's call.
    "write_agent", "read_agent", "list_agents",
    # Copilot's background-shell tools (#304): read_powershell and list_powershell
    # from a live denial, read_bash, list_bash and stop_powershell their siblings.
    # They read, list or stop the session's own shells; write_bash and
    # write_powershell (input to a running shell, a command) stay refused.
    "read_powershell", "list_powershell", "stop_powershell", "read_bash", "list_bash",
))

_KINDS = {"Bash": "shell", "PowerShell": "shell", "Monitor": "shell",
          "Write": "write", "Edit": "write", "MultiEdit": "write", "NotebookEdit": "write",
          "Read": "read", "Grep": "read", "Glob": "read"}
_SHELLS = {"Bash": "bash", "PowerShell": "powershell", "Monitor": "bash"}
_CHECKED = ("shell", "write", "read")

# Fields of tool_input the guard reads, for the kinds it checks.
_INPUT_KEYS = ("command", "file_path", "notebook_path", "path", "pattern", "glob", "content",
               "file_text", "new_string", "new_str", "new_source")
# One field in Claude's and Copilot's spelling: both non-empty is refused.
_SPELLINGS = (("file_path", "path"), ("content", "file_text"), ("new_string", "new_str"))

# Copilot's patch: the file section headers (Add, Update, Delete).
_PATCH_HEADS = (("*** Add File: ", "A"), ("*** Update File: ", "U"), ("*** Delete File: ", "D"))
_MOVE = "*** Move to: "


def kind(tool: str) -> str:
    """shell, write, read, harmless, mcp or unknown."""
    if tool in _KINDS:
        return _KINDS[tool]
    if tool in HARMLESS:
        return "harmless"
    if tool.startswith("mcp__"):
        return "mcp"
    return "unknown"


class HookCall:
    # A plain class, not a dataclass: dataclasses would add import time to
    # every tool call.
    __slots__ = ("kind", "shell", "command", "paths", "contents", "pattern", "subagent", "cwd", "tool",
                 "inputs", "tab", "readings")
    # Declared for mypy only: no values, so __slots__ still works.
    tool: str
    kind: str
    shell: str
    command: str
    paths: tuple[str, ...]
    contents: tuple[str, ...]
    pattern: str
    subagent: str
    cwd: str
    inputs: dict[str, str]
    tab: bool
    readings: tuple[str, ...]


def _clean(s: str) -> str:
    return s.replace("\r", ";").replace("\n", ";").replace("\t", " ")


# PowerShell reads these as quotes and dashes (hookjson's reading for them:
# _readings).
_UNI_QUOTES = {0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201B: "'", 0x201C: '"', 0x201D: '"', 0x201E: '"',
               0x2013: "-", 0x2014: "-", 0x2015: "-"}


def _joined(lines: list[str], ch: str, rep: str, strict: bool) -> str:
    """lines joined where a line ends in the continuation character ch
    (bash's backslash, PowerShell's backtick), which gives way to rep;
    every other line break a ;. strict: only an odd run of ch (an even
    one escapes itself) on a line without # (in a comment it continues
    nothing) continues the line."""
    parts: list[str] = []
    cur = last = lines[0]
    for nxt in lines[1:]:
        run = len(last) - len(last.rstrip(ch))
        if (run % 2 == 1 and "#" not in last) if strict else run > 0:
            cur = cur[:-1] + rep + nxt
        else:
            parts.append(cur)
            cur = nxt
        last = nxt
    parts.append(cur)
    return _clean(";".join(parts))


def _readings(raw: str, cleaned: str) -> tuple[str, ...]:
    """The other readings of the command cleaned (every line break a ;),
    each that differs from it, for the guard's text checks. For a command
    with a line break: bash's and PowerShell's joined
    readings (backslash-newline dropped, backtick-newline a space), each
    once joining every continuation and once only the real ones (_joined
    strict: `# x \\<newline>git \\<newline>-c` is a comment, then git -c).
    For a command with Unicode whitespace (U+0085, U+2028, NBSP, ...),
    typographic quotes or dashes: the reading with them as a space, ',
    " and -, as PowerShell reads them."""
    out: list[str] = []
    if "\n" in raw or "\r" in raw:
        lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        out += [_joined(lines, ch, rep, strict) for ch, rep in (("\\", ""), ("`", " "))
                for strict in (False, True)]
    if any(ord(c) > 127 and (c.isspace() or ord(c) in _UNI_QUOTES) for c in raw):
        out.append(_clean("".join(" " if ord(c) > 127 and c.isspace() else _UNI_QUOTES.get(ord(c), c)
                                  for c in raw)))
    return tuple(r for r in dict.fromkeys(out) if r != cleaned)


def _opt(v: object) -> object:
    """An absent or null field is ""."""
    return "" if v is None else v


def _blank(line: str) -> bool:
    return not line.strip(" \t")


def _edge_ok(c: str) -> bool:
    """A target's first or last character: no whitespace (Unicode's, NBSP
    included) and no control character, which a path resolver might drop."""
    n = ord(c)
    return not c.isspace() and n >= 32 and not 127 <= n < 160


def _patch_target(line: str, head: str) -> str:
    """The target after the header, exactly as given; "" (refused) when it
    is empty or starts or ends with whitespace or a control character."""
    t = line[len(head):]
    return _clean(t) if t and _edge_ok(t[0]) and _edge_ok(t[-1]) else ""


# Line breaks to some splitters but not to split("\n"): a patch holding one
# is refused, so no reader sees a line the guard didn't.
_ODD_BREAKS = ("\u2028", "\u2029", "\x85", "\x0b", "\x0c")


def _patch(text: str) -> tuple[tuple[str, ...], tuple[str, ...]] | None:  # noqa: C901, PLR0911, PLR0912  # docs/adr.md, 22
    """(targets, contents) of Copilot's patch text, or None if it doesn't
    parse (the grammar is in the module docstring)."""
    if any(b in text for b in _ODD_BREAKS) or "\r" in text.replace("\r\n", ""):
        return None
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in text.split("\n")]
    i, j = 0, len(lines)
    while i < j and _blank(lines[i]):
        i += 1
    while j > i and _blank(lines[j - 1]):
        j -= 1
    if j - i < 2 or lines[i] != "*** Begin Patch" or lines[j - 1] != "*** End Patch":
        return None
    targets: list[str] = []
    added: list[str] = []
    section = ""
    move_ok = False
    for ln in lines[i + 1:j - 1]:
        if ln.startswith("*** "):
            for head, sec in _PATCH_HEADS:
                if ln.startswith(head):
                    section, move_ok = sec, sec == "U"
                    targets.append(_patch_target(ln, head))
                    break
            else:
                if move_ok and ln.startswith(_MOVE):
                    targets.append(_patch_target(ln, _MOVE))
                elif section != "U" or ln != "*** End of File":
                    return None
                move_ok = False
            if not targets[-1]:
                return None
            continue
        move_ok = False
        if ln.startswith("+") and section in ("A", "U"):
            added.append(_clean(ln[1:]))
        elif _blank(ln):
            if section == "A":
                added.append("")
        elif section != "U" or not ln.startswith((" ", "-", "@@")):
            return None
    if not targets:
        return None
    return tuple(targets), (";".join(added),)


def parse(raw: bytes) -> HookCall | None:  # noqa: C901, PLR0911, PLR0912, PLR0915  # docs/adr.md, 22
    try:
        data: object = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    tool = data.get("tool_name")
    if not isinstance(tool, str) or not tool:
        return None
    ti: object = data.get("tool_input")
    if ti is None:
        ti = {}
    patch = None
    if tool == "Edit" and isinstance(ti, str):
        patch = _patch(ti)
        if patch is None:
            return None
        ti = {}
    if not isinstance(ti, dict):
        return None
    top: dict[str, str] = {}
    for k in ("cwd", "agent_id"):
        v = _opt(data.get(k))
        if not isinstance(v, str):
            return None
        top[k] = _clean(v)

    h = HookCall()
    h.tool = tool
    h.kind = kind(tool)
    h.shell = _SHELLS.get(tool, "")
    h.command = ""
    h.paths = ()
    h.contents = ()
    h.pattern = " "
    h.subagent = top["agent_id"]
    h.cwd = top["cwd"]
    h.inputs = {}
    h.tab = False
    h.readings = ()
    if h.kind in ("mcp", "unknown"):
        h.inputs = {k: v for k, v in ti.items() if isinstance(k, str) and isinstance(v, str)}
    if h.kind not in _CHECKED:
        return h
    if patch is not None:
        h.paths, h.contents = patch
        return h

    vals: dict[str, str] = {}
    for k in _INPUT_KEYS:
        v = _opt(ti.get(k))
        if not isinstance(v, str):
            return None
        vals[k] = _clean(v)
    if any(vals[a] and vals[b] for a, b in _SPELLINGS):
        return None
    new_strings = [vals["new_string"] or vals["new_str"]]
    edits: object = ti.get("edits")
    if edits is None:
        edits = []
    if not isinstance(edits, list):
        return None
    for e in edits:
        if not isinstance(e, dict):
            return None
        new, alt = _opt(e.get("new_string")), _opt(e.get("new_str"))
        if not isinstance(new, str) or not isinstance(alt, str) or (new and alt):
            return None
        new_strings.append(_clean(new or alt))
    paths: list[str] = []
    if h.kind == "read":
        pv: object = _opt(ti.get("paths"))
        if isinstance(pv, str):
            pv = [pv]
        if not isinstance(pv, list):
            return None
        for v in pv:
            if not isinstance(v, str):
                return None
            if v:
                paths.append(_clean(v))
        if vals["path"] and paths:
            return None

    raw_cmd = str(ti.get("command") or "")
    h.command = vals["command"]
    h.readings = _readings(raw_cmd, h.command)
    h.tab = "	" in raw_cmd
    if tool == "Monitor" and not h.command and ti.get("ws") is not None:
        # A WebSocket watch runs no command.
        h.kind, h.shell = "harmless", ""
        return h
    path = vals["file_path"] or vals["path"]
    content = vals["content"] or vals["file_text"]
    if h.kind == "write":
        h.paths = tuple(v for v in (path, vals["notebook_path"]) if v)
        h.contents = (content, vals["new_source"]) + tuple(new_strings)
    else:
        h.paths = tuple(v for v in [path, *paths] if v)
        h.contents = (content,) + tuple(new_strings)
    h.pattern = vals["pattern"] + " " + vals["glob"]
    return h


def _reply(decision: str, reason: str) -> bytes:
    """A PreToolUse decision reply, printed on stdout, exit 0 (Claude Code
    reads JSON only then). ASCII: json.dumps escapes everything else, a lone
    surrogate included, so the encode can't fail and any encoding passes the
    reply unchanged."""
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": decision,
        "permissionDecisionReason": reason}}).encode("ascii")


def ask(reason: str) -> bytes:
    """The reply that sends the call to the user's permission prompt, reason
    shown there."""
    return _reply("ask", reason)


def deny(reason: str) -> bytes:
    """The reply that refuses the call, reason shown to the model."""
    return _reply("deny", reason)


def allow(reason: str) -> bytes:
    """The reply that lets the call run without the client's permission
    prompt (the guard gives it only to a wiki.py call in the call form)."""
    return _reply("allow", reason)


_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def lower(s: str) -> str:
    """ASCII letters lowercased."""
    return s.translate(_ASCII_LOWER)


def norm(s: str) -> str:
    """Lowercase (ASCII), backslashes to slashes, for path matching."""
    return lower(s.replace("\\", "/"))


def as_given(raw: str, hit: str) -> str:
    """hit, a piece of norm(raw), as raw first spells it: the guard matches
    without case, its messages name a path in the call's own case (slashes
    for backslashes, as norm). hit itself if raw doesn't hold it."""
    s = raw.replace("\\", "/")
    i = lower(s).find(hit)
    return s[i:i + len(hit)] if i >= 0 else hit
