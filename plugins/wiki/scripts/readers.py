"""readers.py: reader bindings past their format (docs/adr.md, 11, 17, 20).

contract.py parses a binding's items (the guard needs only that) and
sourcelib.py checks today's forms and renders the Claude rules; this
module holds the rest, for sources.py, install_source.py, wiki_check.py
and file_snapshot.py. Imports go one way: it imports contract and
sourcelib, and neither they nor the guard import it. No command line.

- The session surface: claude-local, claude-cloud or copilot, from
  COPILOT_CLI (present and non-empty) and CLAUDE_CODE_REMOTE=true, read
  here only, never by the guard (`session`).
- What a session can use of each `reader` item (`item_state`) and of an
  instance (`view`): an instance whose required operation has no usable
  item, or whose cursor group holding one is out, has no reader in this
  session. The surface table only; the live tool list is the probe's.
- Validation sourcelib doesn't do: a contract's `probe:` and
  `cursor_groups:` (`contract_errors`, `validate_contract`); an instance's
  `reader_plugin` and `reader_script` keys, mcp: items whose Copilot names
  collide, a tool bound with and without @copilot (`instance_errors`,
  `validate_instance`); at install, GitHub servers (`install_errors`) and
  items that need a newer wiki plugin (`newer_items`).
- What `sources show` prints of a binding (`show_lines`).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import sourcelib

# Names for the annotations only (never evaluated): nothing to import at run time.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Container, Mapping

    Entry = tuple[str, str, str, str, str, str]

CLAUDE_LOCAL, CLAUDE_CLOUD, COPILOT = "claude-local", "claude-cloud", "copilot"
AVAILABLE = "available"
CONFIGURED = "configured, unverified"
NOT_USABLE = "not usable"
NEWER = "needs a newer wiki plugin"
USABLE = (AVAILABLE, CONFIGURED)
NO_READER = "no reader in this session"
LOCAL_READER = "its reader is a local command; not in a cloud session"
GITHUB = ("%s item '%s' names a GitHub server; GitHub tools are refused by the guard and "
          "can't be bound")

_GROUP = re.compile(r"([a-z][a-z0-9-]*): (.+) \(([a-z_]+)\)\Z", re.ASCII)
_PLUGIN_ID = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)@[A-Za-z0-9][A-Za-z0-9._-]*\Z", re.ASCII)
_SCRIPT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*(?:/[A-Za-z0-9_-][A-Za-z0-9._-]*)*\.(?:py|sh)\Z", re.ASCII)
_HEAD = re.compile(r"(#{1,3}) +(.*?)\s*\Z")
_FENCE = re.compile(r" {0,3}(```|~~~)")


class Session:
    """A session surface: its name, whether it runs on Windows, and how it
    finds a command on PATH."""

    __slots__ = ("name", "which", "windows")

    def __init__(self, name: str, windows: bool, which: Callable[[str], str | None]) -> None:
        self.name = name
        self.windows = windows
        self.which = which


def _which(cmd: str) -> str | None:
    return shutil.which(cmd)


def session(env: Mapping[str, str] | None = None, windows: bool | None = None,
            which: Callable[[str], str | None] | None = None) -> Session:
    """This session's surface (env: os.environ): copilot when COPILOT_CLI is
    set and non-empty, else claude-cloud when CLAUDE_CODE_REMOTE is true,
    else claude-local."""
    e = os.environ if env is None else env
    if e.get("COPILOT_CLI", ""):
        name = COPILOT
    elif e.get("CLAUDE_CODE_REMOTE", "").lower() == "true":
        name = CLAUDE_CLOUD
    else:
        name = CLAUDE_LOCAL
    return Session(name, sys.platform == "win32" if windows is None else windows, which or _which)


def _shell(entry: Entry) -> bool:
    return entry[1] == contract.RULE and not entry[2].startswith("mcp__")


def item_state(entry: Entry, sess: Session, pairs: dict[str, str],  # noqa: PLR0911  # docs/adr.md, 22
               free: Container[str]) -> tuple[str, str]:
    """What sess can do with a parsed `reader` item (contract.reader_entry):
    (state, note). pairs and free (sourcelib.connector_pairs, free_cloud)
    matter only in claude-cloud."""
    _, kind, tool, fld, _, mark = entry
    if kind == contract.NEWER:
        return NEWER, ""
    if kind == contract.PLUGIN_CMD:
        return (NOT_USABLE, "a plugin reader doesn't run in a cloud session") if sess.name == CLAUDE_CLOUD \
            else (NEWER, "")
    if _shell(entry):
        if sess.name == CLAUDE_CLOUD:
            return NOT_USABLE, "a local command; a cloud session has none"
        if sess.name == COPILOT and sess.windows and tool.startswith("Bash(bash "):
            return NOT_USABLE, "a bash script; Copilot on Windows runs PowerShell"
        word = tool[tool.index("(") + 1:-1].split()[0]
        return (AVAILABLE, "") if sess.which(word) else (CONFIGURED, "%s not found on PATH" % word)
    if sess.name == COPILOT:
        return (NOT_USABLE, "a Claude tool name") if kind == contract.RULE else (NEWER, "")
    if mark:
        return NOT_USABLE, "@copilot: a server only Copilot has"
    cn = sourcelib.cloud_name(tool, pairs) if sess.name == CLAUDE_CLOUD else None
    if cn is None:
        return CONFIGURED, ""
    if fld and cn not in free:
        return NOT_USABLE, "%s is denied: the limit holds only under the bound name" % cn
    return CONFIGURED, "as %s" % cn


class Item(NamedTuple):
    item: str
    entry: Entry
    state: str
    note: str


class GroupOut(NamedTuple):
    name: str
    op: str  # the bound operation with no usable item
    field: str
    ops: list[str]


class View(NamedTuple):
    items: list[Item]
    out: str | None  # why the instance has no reader in this session, or None
    groups_out: list[GroupOut]
    newer: list[str]  # the items that need a newer wiki plugin here


def cursor_groups(c: str) -> list[tuple[str, list[str], str]]:
    """A contract's well-formed `cursor_groups` items as (name, operations,
    state field)."""
    res: list[tuple[str, list[str], str]] = []
    for it in contract.list_(c, "cursor_groups"):
        m = _GROUP.match(it.strip())
        if m:
            res.append((m.group(1), [o.strip() for o in m.group(2).split(",")], m.group(3)))
    return res


def _cloud(root: str, plugin: str | None) -> tuple[dict[str, str], set[str]]:
    try:
        pairs = sourcelib.wiki_pairs(root, plugin)
    except sourcelib.ConnectorsError:
        return {}, set()
    return pairs, sourcelib.free_cloud(root, plugin, pairs) if pairs else set()


def view(root: str, plugin: str | None, f: str, c: str, sess: Session) -> View:
    """Instance file f (contract c) in session sess. Never raises on an
    invalid instance: items that don't parse are left out, and one with no
    parsed item (or not access: tools) has out None, as `unbound` decides."""
    if contract.field(c, "access") != "tools":
        return View([], None, [], [])
    parsed = [(it, contract.reader_entry(it)) for it in contract.list_(f, "reader")]
    entries = [(it, e) for it, e in parsed if not isinstance(e, str)]
    if not entries:
        return View([], None, [], [])
    pairs, free = _cloud(root, plugin) if sess.name == CLAUDE_CLOUD else ({}, set())
    items = [Item(it, e, *item_state(e, sess, pairs, free)) for it, e in entries]
    bound = {v.entry[0] for v in items}
    usable = {v.entry[0] for v in items if v.state in USABLE}
    groups = []
    for g, ops, fld in cursor_groups(c):
        miss = [o for o in ops if o in bound and o not in usable]
        if miss:
            groups.append(GroupOut(g, miss[0], fld, ops))
    return View(items, _why(c, sess, items, usable, groups), groups, [v.item for v in items if v.state == NEWER])


def _why(c: str, sess: Session, items: list[Item], usable: set[str], groups: list[GroupOut]) -> str | None:
    if sess.name == CLAUDE_CLOUD and all(_shell(v.entry) for v in items):
        return LOCAL_READER
    if not usable:
        return "%s (%s): none of its reader items can be used here" % (NO_READER, sess.name)
    for o, lvl in filter(None, map(contract.operation, contract.list_(c, "operations"))):
        if lvl != "required":
            continue
        if o not in usable:
            return "%s (%s): '%s' (required) has no reader item usable here" % (NO_READER, sess.name, o)
        for g in groups:
            if o in g.ops:
                return ("%s (%s): the cursor group '%s' is out ('%s' has no usable reader item) and holds "
                        "'%s' (required)" % (NO_READER, sess.name, g.name, g.op, o))
    return None


# Validation.

def _probe(c: str) -> list[str]:
    v = contract.field(c, "probe")
    return [o.strip() for o in v.split(",")] if v else []


def contract_errors(c: str) -> list[str]:  # noqa: C901, PLR0912  # docs/adr.md, 22
    """What is wrong with contract c's `probe:` and `cursor_groups:`."""
    tools = contract.field(c, "access") == "tools"
    ops = dict(filter(None, map(contract.operation, contract.list_(c, "operations"))))
    res: list[str] = []
    probe = _probe(c)
    if probe and not tools:
        res.append("only access: tools lists 'probe'")
    elif probe:
        for i, o in enumerate(probe):
            if o not in ops:
                res.append("probe '%s' isn't an operation of the contract" % o)
            elif o in probe[:i]:
                res.append("probe lists '%s' twice" % o)
        last = probe[-1]
        if last in ops and ops[last] != "required":
            res.append("probe must end in a required operation (its last, '%s', is %s)" % (last, ops[last]))
    items = contract.list_(c, "cursor_groups")
    if items and not tools:
        return [*res, "only access: tools lists 'cursor_groups'"]
    state = sourcelib.names(contract.list_(c, "state"))
    names: set[str] = set()
    owner: dict[str, str] = {}
    for it in items:
        m = _GROUP.match(it.strip())
        if not m:
            res.append("cursor_groups item '%s' must be '<name>: <operation>, <operation>... (<state field>)'"
                       % it)
            continue
        g, fld = m.group(1), m.group(3)
        if g in names:
            res.append("cursor group '%s' is listed twice" % g)
        names.add(g)
        for o in (x.strip() for x in m.group(2).split(",")):
            if o not in ops:
                res.append("cursor group '%s' names '%s', which isn't an operation of the contract" % (g, o))
            elif o in owner:
                res.append("operation '%s' is in cursor groups '%s' and '%s'; it may be in one only"
                           % (o, owner[o], g))
            owner.setdefault(o, g)
        if fld == "last_checked":
            res.append("cursor group '%s' moves last_checked, which every run writes; give it its own "
                       "state field" % g)
        elif fld not in state:
            res.append("cursor group '%s' moves '%s', which isn't in 'state'" % (g, fld))
    return res


def validate_contract(c: str) -> bool:
    """sourcelib.validate_contract, plus contract_errors: one error per line
    on stderr; True if valid."""
    ok = sourcelib.validate_contract(c)
    if not contract.has_fm(c):
        return ok
    errs = contract_errors(c)
    for m in errs:
        sourcelib.err("%s: %s" % (c, m))
    return ok and not errs


def _plugin_errors(f: str, tools: bool, cmds: list[str]) -> list[str]:
    rp, rs = contract.field(f, "reader_plugin"), contract.field(f, "reader_script")
    if not tools:
        return ["only an access: tools instance has 'reader_plugin' and 'reader_script'"] if rp or rs else []
    res: list[str] = []
    m = _PLUGIN_ID.match(rp)
    if rp and not m:
        res.append("reader_plugin '%s' must be '<plugin>@<marketplace>', each part letters, digits, '.', "
                   "'_' and '-', starting with a letter or digit" % rp)
    elif m and m.group(1).lower() == "wiki":
        res.append("reader_plugin '%s' names the wiki plugin itself; a reader is another plugin" % rp)
    if rs and not _SCRIPT.match(rs):
        res.append("reader_script '%s' must be a relative path of plain names joined by '/' (none starting "
                   "with '.'), ending .py or .sh" % rs)
    if cmds and not (rp and rs):
        res.append("reader binds %s; plugin:<command> items need both 'reader_plugin' and 'reader_script'"
                   % ", ".join(cmds))
    if (rp or rs) and not cmds:
        res.append("reader_plugin and reader_script go with plugin:<command> items in 'reader'; it has none")
    return res


def _mcp_items(f: str) -> list[tuple[str, str]]:
    """(canonical rule, marker) of each mcp: item of f's `reader` and
    `reader_deny` lists."""
    res: list[tuple[str, str]] = []
    for it in map(sourcelib._unquoted, contract.list_(f, "reader")):
        e = contract.reader_entry(it)
        if not isinstance(e, str) and e[1] == contract.MCP:
            res.append((e[2], e[5]))
    for it in map(sourcelib._unquoted, contract.list_(f, "reader_deny")):
        d = contract.deny_entry(it)
        if not isinstance(d, str) and d[0] == contract.MCP:
            res.append((d[1], d[2]))
    return res


def _bound(f: str) -> list[tuple[str, str]]:
    """(MCP rule, marker) of each MCP tool f's reader binds (literal or mcp:)."""
    es = [contract.reader_entry(it) for it in map(sourcelib._unquoted, contract.list_(f, "reader"))]
    return [(e[2], e[5]) for e in es if not isinstance(e, str) and e[2].startswith("mcp__")]


def _item(rule: str) -> str:
    server, _, tool = rule[len("mcp__"):].partition("__")
    return "mcp:%s/%s" % (server, tool)


def wiki_errors(root: str, plugin: str | None, k: str) -> list[str]:
    """Instance k's share of the wiki-wide errors: two mcp: items (in any
    tools instances, bound or denied, @copilot or not) with one Copilot
    name but different canonical names; one MCP tool bound both with and
    without @copilot."""
    insts = sourcelib.tools_instances(root, plugin)
    mine = dict(insts).get(k)
    if mine is None:
        return []
    names: dict[str, set[str]] = {}
    for _, f in insts:
        for rule, _ in _mcp_items(f):
            names.setdefault(contract.copilot_name(rule) or "", set()).add(rule)
    own = {r for r, _ in _mcp_items(mine)}
    res: list[str] = []
    for cn, rules in sorted(names.items()):
        if len(rules) > 1 and rules & own:
            a, b = sorted(rules)[:2]
            res.append("%s and %s both have the Copilot name %s; rename one server and bind it again"
                       % (_item(a), _item(b), cn))
    marked: dict[str, str] = {}
    plain: dict[str, str] = {}
    for key, f in insts:
        for rule, mark in _bound(f):
            (marked if mark else plain).setdefault(rule, key)
    held = {r for r, _ in _bound(mine)}
    res.extend("%s is bound with @copilot in %s and without it in %s: Claude has this server, so drop the "
               "marker" % (_item(rule), marked[rule], plain[rule]) for rule in sorted(set(marked) & set(plain) & held))
    return res


def instance_errors(root: str, k: str, plugin: str | None) -> list[str]:
    """What readers.py finds wrong with instance k, as `<file>: <message>`
    lines: its plugin reader keys, its contract's probe and cursor groups,
    the wiki-wide Copilot name collision and @copilot mix. [] when the
    file or its contract can't be read (sourcelib says why)."""
    f = "%s/%s.md" % (contract.instance_dir(root), k)
    if not os.path.isfile(f) or not contract.has_fm(f):
        return []
    try:
        c = contract.contract(root, contract.field(f, "type"), plugin)
    except contract.ContractError:
        return []
    es = [contract.reader_entry(it) for it in map(sourcelib._unquoted, contract.list_(f, "reader"))]
    cmds = [e[2] for e in es if not isinstance(e, str) and e[1] == contract.PLUGIN_CMD]
    tools = contract.field(c, "access") == "tools"
    res = ["%s: %s" % (c, m) for m in contract_errors(c)] if contract.has_fm(c) else []
    res.extend("%s: %s" % (f, m) for m in _plugin_errors(f, tools, cmds))
    if tools:
        res.extend("%s: %s" % (f, m) for m in wiki_errors(root, plugin, k))
    return res


def validate_instance(root: str, k: str, plugin: str | None) -> bool:
    """sourcelib.validate_instance plus instance_errors, one per line on
    stderr; True if valid (a drop-in for it)."""
    ok = sourcelib.validate_instance(root, k, plugin)
    errs = instance_errors(root, k, plugin)
    for m in errs:
        sourcelib.err(m)
    return ok and not errs


def install_errors(new_f: str, cur_f: str | None) -> list[str]:
    """Why install-source-file refuses new_f over cur_f (None: a new file):
    a `reader` or `reader_deny` item, not in cur_f's list as written, that
    names a server containing 'github' (any case). An existing one stays."""
    res: list[str] = []
    for key in ("reader", "reader_deny"):
        have = set(contract.list_(cur_f, key)) if cur_f else set()
        for it in contract.list_(new_f, key):
            servers = (sourcelib.server_of(r) or "" for r in contract.mcp_names(it))
            if it not in have and any("github" in s.lower() for s in servers):
                res.append(GITHUB % (key, it))
    return res


def newer_items(f: str) -> list[str]:
    """f's `reader` items of a form this copy of the plugin doesn't know
    (an unknown `<word>:` form or `@<word>` marker): valid, never used."""
    es = [(it, contract.reader_entry(sourcelib._unquoted(it))) for it in contract.list_(f, "reader")]
    return [it for it, e in es if not isinstance(e, str) and e[1] == contract.NEWER]


# sources show.

def _names_block(plugin: str | None, root: str, f: str) -> list[str]:
    """Each `reader` item with a Claude rule and that rule's cloud name
    (docs/adr.md, 17): how Check picks the name to use."""
    res = ["Reader tools and their cloud names (the plugin's sources/connectors.md):"]
    has_mcp = any(r.startswith("mcp__") for r in sourcelib.binding_rules(f))
    pairs = sourcelib.connector_pairs(plugin) if has_mcp else {}
    free = sourcelib.free_cloud(root, plugin, pairs) if pairs else set()
    for it in contract.list_(f, "reader"):
        p = contract.reader_item(it)
        if p is None:
            continue
        cn = sourcelib.cloud_name(p[1], pairs)
        if not p[1].startswith("mcp__") or sourcelib.is_cloud(p[1], pairs):
            where = "the same"
        elif cn is None:
            where = "unknown (no pair in the plugin's sources/connectors.md)"
        elif p[2] and cn not in free:
            where = "denied (%s; the limit holds only under the bound name)" % cn
        else:
            where = cn
        e = contract.reader_entry(it)
        shown = "%s (%s)" % (it, p[1]) if not isinstance(e, str) and e[1] == contract.MCP else it
        res.append("- %s; cloud: %s" % (shown, where))
    return res


def _family(e: Entry) -> str | None:
    if e[1] == contract.MCP:
        return "mcp:" + (sourcelib.server_of(e[2]) or "")
    if e[1] == contract.RULE and e[2].startswith("mcp__"):
        return "mcp__" + (sourcelib.server_of(e[2]) or "")
    return None


def reader_notes(f: str, family: str) -> list[str]:
    """The lines of the `### <family>` subsection of f's `## Reader`
    section (headings inside fenced code don't count), without blank lines
    at either end."""
    lines = contract._lines(f)
    if contract.has_fm(f):
        lines = lines[len(contract.fm(f)) + 2:]
    res: list[str] = []
    sect = sub = fence = False
    for ln in lines:
        m = None if fence else _HEAD.fullmatch(ln)
        if _FENCE.match(ln):
            fence = not fence
        elif m and len(m.group(1)) < 3:
            sect, sub = m.group(1) == "##" and m.group(2) == "Reader", False
            continue
        elif m:
            sub = sect and m.group(2) == family
            continue
        if sub:
            res.append(ln)
    while res and not res[-1].strip():
        res.pop()
    while res and not res[0].strip():
        res.pop(0)
    return res


def show_lines(root: str, plugin: str | None, f: str, c: str, sess: Session) -> list[str]:
    """What `sources show` prints of bound instance f (contract c): each
    item with its tool's cloud name; for a binding with new forms, a
    contract with a probe or cursor groups, or a copilot session, each
    item's state in sess, the cursor groups out and the probe; then the
    reader notes of this session's usable items."""
    res = _names_block(plugin, root, f)
    v = view(root, plugin, f, c, sess)
    probe = _probe(c)
    new = any(i.entry[1] != contract.RULE for i in v.items)
    if new or probe or contract.list_(c, "cursor_groups") or sess.name == COPILOT:
        res.append("Reader items in this session (%s):" % sess.name)
        for i in v.items:
            cp = contract.copilot_name(i.entry[2]) if i.entry[1] == contract.MCP else None
            res.append("- %s: %s%s%s" % (i.item, i.state, " (%s)" % i.note if i.note else "",
                                         "; Copilot: %s" % cp if cp else ""))
        res.extend("Cursor group '%s' isn't used in this session: '%s' has no usable reader item; its state "
                   "field %s stays untouched." % (g.name, g.op, g.field) for g in v.groups_out)
        if probe:
            out = {o for g in v.groups_out for o in g.ops}
            usable = {i.entry[0] for i in v.items if i.state in USABLE} - out
            first = next((o for o in probe if o in usable), "none usable here")
            res.append("Probe: %s (the contract's probe: %s)" % (first, ", ".join(probe)))
    families: list[str] = []
    for i in v.items:
        fam = _family(i.entry) if i.state in USABLE else None
        if fam and fam not in families:
            families.append(fam)
    for fam in families:
        notes = reader_notes(f, fam)
        if notes:
            res.append("Reader notes (### %s):" % fam)
            res.extend(notes)
    return res
