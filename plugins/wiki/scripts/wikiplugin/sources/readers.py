"""readers.py: reader bindings past their format (docs/adr.md, 11, 17, 20).

contract.py parses a binding's items (the guard needs only that) and
validation.py checks today's forms, permissions.py renders the Claude rules;
this module holds the session's side, for sources.py and wiki_check.py, and
reader_checks.py the new forms' validation. Imports go one way: it imports
those two, contract and shared/, and neither they nor the guard import it.
No command line of its own: `sources select` prints through `select_main`.

- The session surface: claude-local, claude-cloud or copilot, from
  COPILOT_CLI (present and non-empty) and CLAUDE_CODE_REMOTE=true, read
  here only, never by the guard (`session`).
- What a session can use of each `reader` item (`item_state`) and of an
  instance (`view`): an instance whose required operation has no usable
  item, or whose cursor group holding one is out, has no reader in this
  session. The surface table only.
- Which items a session calls (`select`, `sources select`): per operation
  the first item, in binding order, whose tool is in the names the session
  found in its live tool list (a shell item: usable here), then required
  operations and cursor groups as `view`, and the probe call.
- A contract's probe (`probe_ops`) and cursor groups (`cursor_groups`).
- What `sources show` prints of a binding (`show_lines`): with cloud
  sessions off for the wiki (wiki_settings), no cloud names.
- The cloud names in `sources` (docs/adr.md, 17): the stop for an instance
  whose cloud-name rules the wiki's settings lack (`cloud_blocked`, `cloud_missing`), the
  note of `settings` (`settings_note`) and check-settings' cloud part
  (`cloud_lines`, `cloud_check`).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from typing import NamedTuple

from wikiplugin.guard import contract
from wikiplugin.shared import connectors, sourcelib, wiki_settings
from wikiplugin.sources import permissions, settings_json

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

GROUP = re.compile(r"([a-z][a-z0-9-]*): (.+) \(([a-z_]+)\)\Z", re.ASCII)
_BASH = re.compile(r"Bash\(bash[ \t:)]")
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


def _in_copilot(kind: str, tool: str) -> tuple[str, str]:
    """An MCP item in a copilot session: the guard knows an mcp: item's
    exact Copilot name, never a literal's nor one whose possible server
    holds "github" (any split: the text before its last "-"; guard.py)."""
    if kind == contract.RULE:
        return NOT_USABLE, "a Claude tool name"
    if "github" in (contract.copilot_name(tool) or "").rpartition("-")[0].lower():
        return NOT_USABLE, "a GitHub server; the guard refuses it"
    return CONFIGURED, ""


def item_state(entry: Entry, sess: Session, pairs: connectors.Pairs,  # noqa: PLR0911  # docs/adr.md, 22
               free: Container[str]) -> tuple[str, str]:
    """What sess can do with a parsed `reader` item (contract.reader_entry):
    (state, note). pairs and free (connectors.connector_pairs, free_cloud)
    matter only in claude-cloud."""
    _, kind, tool, fld, _, mark = entry
    if kind == contract.NEWER:
        return NEWER, ""
    if _shell(entry):
        if sess.name == CLAUDE_CLOUD:
            return NOT_USABLE, "a local command; a cloud session has none"
        if sess.name == COPILOT and sess.windows and _BASH.match(tool):
            return NOT_USABLE, "a bash script; Copilot on Windows runs PowerShell"
        word = tool[tool.index("(") + 1:-1].split()[0]
        return (AVAILABLE, "") if sess.which(word) else (CONFIGURED, "%s not found on PATH" % word)
    if sess.name == COPILOT:
        return _in_copilot(kind, tool)
    if mark:
        return NOT_USABLE, "@copilot: a server only Copilot has"
    cns = connectors.cloud_names(tool, pairs) if sess.name == CLAUDE_CLOUD else []
    if not cns:
        return CONFIGURED, ""
    if fld and not all(cn in free for cn in cns):
        return NOT_USABLE, "%s is denied: the limit holds only under the bound name" % ", ".join(cns)
    return CONFIGURED, "as %s" % ", ".join(cns)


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
        m = GROUP.match(it.strip())
        if m:
            res.append((m.group(1), [o.strip() for o in m.group(2).split(",")], m.group(3)))
    return res


def _cloud(root: str, plugin: str | None) -> tuple[connectors.Pairs, set[str]]:
    try:
        pairs = connectors.wiki_pairs(root, plugin)
    except connectors.ConnectorsError:
        return {}, set()
    return pairs, permissions.free_cloud(root, plugin, pairs) if pairs else set()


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
    return View(items, _why(c, sess, items, usable, groups), groups,
                [v.item for v in items if v.state == NEWER])


def _why(c: str, sess: Session, items: list[Item], usable: set[str],
         groups: list[GroupOut]) -> str | None:
    """Why the instance has no reader in sess, or None. A required
    operation it doesn't bind is a validation error, not a reason here; a
    cursor group that is out uses none of its operations."""
    if sess.name == CLAUDE_CLOUD and all(_shell(v.entry) for v in items):
        return LOCAL_READER
    if not usable - {o for g in groups for o in g.ops}:
        held = [g for g in groups if usable & set(g.ops)]
        if not held:
            why = "none of its reader items can be used here"
        elif len(held) > 1:
            why = "the cursor groups %s are out and hold every usable operation" % ", ".join(
                "'%s'" % g.name for g in held)
        else:
            why = ("the cursor group '%s' is out ('%s' has no usable reader item) and holds every usable "
                   "operation" % (held[0].name, held[0].op))
        return "%s (%s): %s" % (NO_READER, sess.name, why)
    for o, lvl in filter(None, map(contract.operation, contract.list_(c, "operations"))):
        if lvl != "required" or o not in {v.entry[0] for v in items}:
            continue
        if o not in usable:
            return "%s (%s): '%s' (required) has no reader item usable here" % (NO_READER, sess.name, o)
        for g in groups:
            if o in g.ops:
                return ("%s (%s): the cursor group '%s' is out ('%s' has no usable reader item) and holds "
                        "'%s' (required)" % (NO_READER, sess.name, g.name, g.op, o))
    return None


def probe_ops(c: str) -> list[str]:
    """A contract's `probe:` operations, in order ([] without one)."""
    v = contract.field(c, "probe")
    return [o.strip() for o in v.split(",")] if v else []


# sources select.

def session_names(entry: Entry, sess: Session, pairs: connectors.Pairs) -> list[str]:
    """The names a usable MCP item's tool can have in sess's tool list,
    first the one to prefer: the bound name in claude-local; each cloud
    name (if paired, in the table's order) then the bound one in
    claude-cloud; an mcp: item's
    <server>-<tool> in copilot. None for a literal in copilot or an
    @copilot item outside it."""
    _, kind, tool, _, _, mark = entry
    if sess.name == COPILOT:
        return [contract.copilot_name(tool) or ""] if kind == contract.MCP else []
    if mark:
        return []
    return [*(connectors.cloud_names(tool, pairs) if sess.name == CLAUDE_CLOUD else []), tool]


def _called(entry: Entry, sess: Session, pairs: connectors.Pairs, present: Container[str]) -> str | None:
    """A usable MCP item as sess calls it: the first of its names that is
    present, with its limit; or None."""
    if entry[1] not in (contract.RULE, contract.MCP):
        return None
    name = next((n for n in session_names(entry, sess, pairs) if n in present), None)
    return name and name + (" %s=%s" % (entry[3], entry[4]) if entry[3] else "")


def _chosen(items: list[Item], sess: Session, pairs: connectors.Pairs, present: Container[str]) -> dict[str, str]:
    """Per operation, the first usable item in binding order that is
    present, as called. A shell item found on PATH is present; one not
    found is taken only when no item of its operation is present."""
    chosen: dict[str, str] = {}
    fallback: dict[str, str] = {}
    for i in items:
        op = i.entry[0]
        if op in chosen or i.state not in USABLE:
            continue
        if _shell(i.entry):
            if i.state == AVAILABLE:
                chosen[op] = i.entry[2]
            else:
                fallback.setdefault(op, i.entry[2])
            continue
        name = _called(i.entry, sess, pairs, present)
        if name:
            chosen[op] = name
    return {**fallback, **chosen}


class Selection(NamedTuple):
    picked: list[tuple[str, str]]  # (operation, item as called), in the contract's operations order
    groups_out: list[GroupOut]
    probe: tuple[str, str] | None  # the first probe operation picked, with its item
    out: str | None  # why the instance has no reader in this session, or None


def select(root: str, plugin: str | None, f: str, c: str, sess: Session,  # noqa: PLR0913  # docs/adr.md, 22
           present: Container[str]) -> Selection:
    """What sess calls of bound instance f (contract c), given the tool
    names present in its tool list: per operation the first usable item, in
    binding order, that is present; a cursor group with a bound operation
    not picked is out with all its operations."""
    v = view(root, plugin, f, c, sess)
    head = "%s (%s): " % (NO_READER, sess.name)
    if v.out:
        return Selection([], v.groups_out, None, head + v.out if v.out == LOCAL_READER else v.out)
    pairs = _cloud(root, plugin)[0] if sess.name == CLAUDE_CLOUD else {}
    chosen = _chosen(v.items, sess, pairs, present)
    bound = {i.entry[0] for i in v.items}
    groups = []
    for g, ops, fld in cursor_groups(c):
        miss = [o for o in ops if o in bound and o not in chosen]
        if miss:
            groups.append(GroupOut(g, miss[0], fld, ops))
    dropped = {o for g in groups for o in g.ops}
    levels = list(filter(None, map(contract.operation, contract.list_(c, "operations"))))
    picked = [(o, chosen[o]) for o, _ in levels if o in chosen and o not in dropped]
    if not chosen:
        return Selection([], groups, None, head + "none of its reader items is in this session's tool list")
    for o, lvl in levels:
        if lvl != "required" or o not in bound:
            continue
        if o not in chosen:
            return Selection([], groups, None, head + "'%s' (required) has no item in this session's tool list" % o)
        held = next((h for h in groups if o in h.ops), None)
        if held:
            return Selection([], groups, None, head + "the cursor group '%s' is out ('%s' has no item in this "
                             "session's tool list) and holds '%s' (required)" % (held.name, held.op, o))
    if not picked:
        return Selection([], groups, None, head + "every operation in this session's tool list is in a cursor "
                         "group that is out")
    probe = next(((o, it) for p in probe_ops(c) for o, it in picked if o == p), None)
    return Selection(picked, groups, probe, None)


def select_lines(sel: Selection) -> list[str]:
    """What `sources select` prints: each operation picked and its item,
    the cursor groups out, and the probe call; with no reader, the groups
    out and the reason."""
    outs = ["out: %s (%s)" % (g.name, g.op) for g in sel.groups_out]
    if sel.out:
        return [*outs, sel.out]
    probe = "Probe: %s: %s" % sel.probe if sel.probe else "Probe: none"
    return ["%s: %s" % p for p in sel.picked] + outs + [probe]


def select_main(sel: Selection) -> int:
    """`sources select`'s output of sel on stdout; 0, or 4 when the
    instance has no reader in this session."""
    for ln in select_lines(sel):
        sourcelib.out(ln)
    return 4 if sel.out else 0


# sources show.

def _names_block(plugin: str | None, root: str, f: str, cloud: bool) -> list[str]:
    """Each `reader` item with a Claude rule and, with cloud sessions on
    (cloud), that rule's cloud names (docs/adr.md, 17): how Check picks the
    name to use. Off, only a limited tool's cloud names, which settings
    still deny (docs/adr.md, 25)."""
    has_mcp = any(r.startswith("mcp__") for r in connectors.binding_rules(f))
    pairs = connectors.connector_pairs(plugin) if has_mcp else {}
    free = permissions.free_cloud(root, plugin, pairs) if pairs else set()
    res = ["Reader tools and their cloud names (the plugin's sources/connectors.md):" if cloud else
           "Reader tools (cloud sessions are off for this wiki, so their cloud names aren't listed, "
           "except the denies a limited tool still needs):"]
    for it in contract.list_(f, "reader"):
        p = contract.reader_item(it)
        if p is None:
            continue
        cns = connectors.cloud_names(p[1], pairs)
        limited = p[1].startswith("mcp__") and not connectors.is_cloud(p[1], pairs) and bool(cns) \
            and bool(p[2]) and not all(cn in free for cn in cns)
        if limited:
            where = "denied (%s; the limit holds only under the bound name)" % ", ".join(cns)
        elif not cloud:
            res.append("- " + _shown(it, p[1]))
            continue
        elif not p[1].startswith("mcp__") or connectors.is_cloud(p[1], pairs):
            where = "the same"
        elif p[1].startswith("mcp__plugin_"):
            where = "the same, if the cloud environment loads the plugin"
        elif not cns:
            where = "unknown (no pair in the plugin's sources/connectors.md)"
        else:
            where = ", ".join(cns)
        res.append("- %s; cloud: %s" % (_shown(it, p[1]), where))
    return res


def _shown(it: str, rule: str) -> str:
    """A `reader` item as show lists it: an mcp: item with its Claude rule."""
    e = contract.reader_entry(it)
    return "%s (%s)" % (it, rule) if not isinstance(e, str) and e[1] == contract.MCP else it


def _family(e: Entry) -> str | None:
    if e[1] == contract.MCP:
        return "mcp:" + (connectors.server_of(e[2]) or "")
    if e[1] == contract.RULE and e[2].startswith("mcp__"):
        return "mcp__" + (connectors.server_of(e[2]) or "")
    return None


def reader_notes(f: str, family: str) -> list[str]:
    """The lines of the `### <family>` subsection of f's `## Reader`
    section (headings inside fenced code don't count), without blank lines
    at either end."""
    lines = contract.read_lines(f)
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
    res = _names_block(plugin, root, f, wiki_settings.cloud(root).on)
    v = view(root, plugin, f, c, sess)
    probe = probe_ops(c)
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


# The cloud names in sources (docs/adr.md, 17).

CLOUD_MISSING = "cloud rules missing from .claude/settings.json"


def cloud_blocked(root: str, plugin: str | None, c: str, f: str) -> str | None:
    """In a cloud session, a bound access: tools instance f (contract c)
    whose cloud-name rules the wiki's own settings lack runs with its write
    tools undenied there: the Check needed line that stops it, or None.
    Fails closed: a wiki whose bindings mix the names is blocked too."""
    if not wiki_settings.in_cloud() or contract.field(c, "access") != "tools" or not contract.list_(f, "reader"):
        return None
    try:
        miss = cloud_missing(root, plugin, f)
    except connectors.BindingMixError as e:
        return "Check needed: %s (%s)." % (CLOUD_MISSING, e)
    if not miss:
        return None
    return ("Check needed: %s:%s; run {wiki} sources settings in a local session, paste the lines and commit "
            ".claude/settings.json; this source can't run in a cloud session until then."
            % (CLOUD_MISSING, "".join(' "%s"' % r for _, r in miss)))


def cloud_missing(root: str, plugin: str | None, f: str) -> list[tuple[str, str]]:
    """The cloud-name lines of instance f's binding (reader_rules, as the
    wiki's settings give them; none with cloud sessions off) that the
    wiki's own .claude/settings.json lacks: [(list, rule)]. A missing or
    invalid settings file lacks them all (fail closed). Raises
    BindingMixError (cloud_setup)."""
    pairs, free, on = permissions.cloud_setup(root, plugin)
    if not pairs or not on:
        return []
    lines = [ln for ln in permissions.reader_rules(f, pairs, free) if connectors.is_cloud(permissions.fields(ln)[1], pairs)]
    have, e = settings_json.settings_rules(sourcelib.read_text(root + "/.claude/settings.json"))
    res: list[tuple[str, str]] = []
    for m in permissions.missing_rules(lines, have if e is None else []):
        if m not in res:
            res.append(m)
    return res


def cloud_lines(root: str, plugin: str | None, rules: list[str]) -> set[str]:
    """The lines of rules (needed_rules form) in a connector's cloud name;
    the pair table is read only when one of them is an MCP rule."""
    if not any(permissions.fields(ln)[1].startswith("mcp__") for ln in rules):
        return set()
    pairs = connectors.wiki_pairs(root, plugin)
    return {ln for ln in rules if connectors.is_cloud(permissions.fields(ln)[1], pairs)}


def settings_note(root: str, plugin: str | None, rules: list[str]) -> str | None:
    """`sources settings`' note on the cloud names in rules: where they go,
    and with cloud sessions on how they come; None without any. Off, they
    are a limited tool's denies or a binding written in a cloud name, which
    go in the wiki's settings all the same (docs/adr.md, 25)."""
    if not cloud_lines(root, plugin, rules):
        return None
    if wiki_settings.cloud(root).on:
        return "%s %s" % (wiki_settings.SETTINGS_CLOUD, wiki_settings.CLOUD_NOTE)
    return wiki_settings.CLOUD_NOTE


def limited_denies(root: str, plugin: str | None) -> set[str]:
    """With cloud sessions off, the cloud-name denies of the tools the wiki
    binds only with a limit (reader_rules' denies beyond the binding's
    own), still needed (docs/adr.md, 25); with them on, none."""
    pairs, free, on = permissions.cloud_setup(root, plugin)
    res: set[str] = set()
    for _, f in connectors.tools_instances(root, plugin) if pairs and not on else []:
        res |= {permissions.fields(ln)[1] for ln in set(permissions.reader_rules(f, pairs, free, on=False))
                - set(permissions.reader_rules(f))}
    return res


def cloud_why(root: str, plugin: str | None, cloud: set[tuple[str, str]],
              user: set[str]) -> dict[tuple[str, str], str]:
    """check-settings' note on each cloud-name line (list, rule) in cloud,
    should it be missing: met only in the user's settings (user, as
    settings_rules gives them), which a cloud session doesn't read; with
    cloud sessions off, a limited tool's deny (limited_denies) and why it
    is needed all the same; else the cloud name alone."""
    limited = limited_denies(root, plugin) if cloud else set()
    res: dict[tuple[str, str], str] = {}
    for m in cloud:
        if "%s\t%s" % m in user:
            res[m] = " (cloud name; only in ~/.claude/settings.json, which a cloud session doesn't read)"
        elif m[0] == "deny" and m[1] in limited:
            res[m] = (" (cloud name of a tool bound with a limit, which holds only under the bound name; "
                      "needed with cloud sessions off too)")
        else:
            res[m] = " (cloud name)"
    return res


def cloud_check(root: str, plugin: str | None, need: list[str], have: list[str]) -> tuple[list[str], list[str]]:
    """check-settings' cloud part, for the needed rules need (needed_rules,
    as the setting gives them) and the settings' rules have: (the rules
    stale_rules counts as used: need with cloud sessions on, so a cloud-name
    line is never stale; the lines to print). The lines only when the
    bindings name a paired connector: the setting, and with cloud sessions
    off the cloud-name lines the bindings would need only with them on that
    have holds (never a failure; a hand-written one for another connector
    isn't listed; a limited tool's cloud-name deny is needed either way:
    docs/adr.md, 25)."""
    full = permissions.needed_rules(root, plugin, cloud=True)
    pairs = connectors.wiki_pairs(root, plugin)
    if not pairs:
        return full, []
    if wiki_settings.cloud(root).on:
        return full, ["cloud sessions: on for this wiki"]
    res = [("cloud sessions: off for this wiki, so its bindings get no cloud-name rules but the denies of tools "
            "bound only with a limit (.claude/settings.wiki.json, `cloud`)")]
    held = {tuple(ln.split("\t", 2)[:2]) for ln in have}
    gone: list[str] = []
    for ln in full:
        lst, r, _ = permissions.fields(ln)
        m = "  %s: %s" % (lst, r)
        if ln not in need and connectors.is_cloud(r, pairs) and (lst, r) in held and m not in gone:
            gone.append(m)
    if gone:
        res.append("no longer needed (cloud sessions are off for this wiki; remove them, or keep them for when "
                   "you turn cloud sessions on):")
    return full, res + gone
