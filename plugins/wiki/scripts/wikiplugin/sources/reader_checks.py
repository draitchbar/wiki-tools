"""reader_checks.py: validation of the reader forms validation.py doesn't check
(docs/adr.md, 11).

For sources.py, install_source.py, wiki_check.py, file_snapshot.py and
session/start.py.
Imports go one way: it imports readers, shared/'s modules and contract, and
none of them (nor the guard) imports it. No command line.

- A contract's `probe:`, `cursor_groups:` and `snapshot:` (`contract_errors`,
  `validate_contract`).
- An instance's contract's probe and groups, mcp: items (and denied MCP
  tools) whose Copilot names collide and a tool bound with and without
  @copilot, across the wiki, and its `copilot_names` marker
  (`instance_errors`, `wiki_errors`, `marker_errors`, `validate_instance`).
- At install: new items naming a GitHub server (`install_errors`) and items
  that need a newer wiki plugin (`newer_items`).
"""

from __future__ import annotations

import os

from wikiplugin.guard import contract
from wikiplugin.shared import connectors, sourcelib, validation
from wikiplugin.sources import readers

GITHUB = ("%s item '%s' names a GitHub server; GitHub tools are refused by the guard and "
          "can't be bound")


def _probe_errors(c: str, ops: dict[str, str], tools: bool) -> list[str]:
    """The probe's errors. It ends in a required operation when the contract has one; a contract with
    none may end it in any operation, and lists every parameter's first operation to keep each
    instance probed."""
    probe = readers.probe_ops(c)
    if contract.list_(c, "probe"):
        return ["probe is one line: 'probe: <operation>, <operation>...'"]
    if probe and not tools:
        return ["only access: tools lists 'probe'"]
    res: list[str] = []
    for i, o in enumerate(probe):
        if o not in ops:
            res.append("probe '%s' isn't an operation of the contract" % o)
        elif o in probe[:i]:
            res.append("probe lists '%s' twice" % o)
    last = probe[-1] if probe else ""
    if last in ops and ops[last] != "required" and "required" in ops.values():
        res.append("probe must end in a required operation (its last, '%s', is %s)" % (last, ops[last]))
    return res


def _snapshot_errors(c: str) -> list[str]:
    """`snapshot:`, where file-snapshot keeps the saved state: cache (the
    default) or repo."""
    if contract.field(c, "snapshot") in ("", "cache", "repo"):
        return []
    return ["snapshot must be cache or repo (default cache)"]


def contract_errors(c: str) -> list[str]:
    """What is wrong with contract c's `probe:`, `cursor_groups:` and
    `snapshot:`."""
    tools = contract.field(c, "access") == "tools"
    ops = dict(filter(None, map(contract.operation, contract.list_(c, "operations"))))
    res = _probe_errors(c, ops, tools) + _snapshot_errors(c)
    items = contract.list_(c, "cursor_groups")
    if items and not tools:
        return [*res, "only access: tools lists 'cursor_groups'"]
    state = sourcelib.names(contract.list_(c, "state"))
    names: set[str] = set()
    owner: dict[str, str] = {}
    for it in items:
        m = readers.GROUP.match(it.strip())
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
    """validation.validate_contract, plus contract_errors: one error per line
    on stderr; True if valid."""
    ok = validation.validate_contract(c)
    if not contract.has_fm(c):
        return ok
    errs = contract_errors(c)
    for m in errs:
        sourcelib.err("%s: %s" % (c, m))
    return ok and not errs


def _mcp_items(f: str) -> list[tuple[str, str, bool]]:
    """(canonical rule, the tool as written, bound) of each mcp: item of
    f's `reader` list (bound), of its literal MCP items and the MCP tools
    of its newer-form items (the guard checks them under a Copilot name an
    mcp: item opens), and of each mcp: or literal MCP tool of its
    `reader_deny` (the guard denies it under its Copilot name too)."""
    res: list[tuple[str, str, bool]] = []
    for it in map(connectors.unquoted, contract.list_(f, "reader")):
        e = contract.reader_entry(it)
        if not isinstance(e, str) and e[1] == contract.MCP:
            res.append((e[2], it.partition(": ")[2].split()[0], True))
        elif not isinstance(e, str) and e[1] == contract.NEWER:
            res.extend((t, t if t in e[2] else _item(t), False) for t in contract.mcp_names(e[2]))
        elif not isinstance(e, str) and e[2].startswith("mcp__"):
            res.append((e[2], e[2], False))
    for it in map(connectors.unquoted, contract.list_(f, "reader_deny")):
        d = contract.deny_entry(it)
        if not isinstance(d, str) and (d[0] == contract.MCP or contract.copilot_name(d[1])):
            res.append((d[1], it.split()[0], False))
    return res


def _bound(f: str) -> list[tuple[str, str]]:
    """(MCP rule, marker) of each MCP tool f's reader binds (literal or mcp:)."""
    es = [contract.reader_entry(it) for it in map(connectors.unquoted, contract.list_(f, "reader"))]
    return [(e[2], e[5]) for e in es if not isinstance(e, str) and e[2].startswith("mcp__")]


def _item(rule: str) -> str:
    server, _, tool = rule[len("mcp__"):].partition("__")
    return "mcp:%s/%s" % (server, tool)


def wiki_errors(root: str, plugin: str | None, k: str) -> list[str]:
    """Instance k's share of the wiki-wide errors: two MCP tools with one
    Copilot name but different canonical names, at least one a bound mcp:
    item (with @copilot or not; the other bound or denied, mcp: or a
    literal, in any tools instance; two denies are refused under that name
    alike), each as written, k's named first; one MCP tool bound both with
    and without @copilot."""
    insts = connectors.tools_instances(root, plugin)
    mine = dict(insts).get(k)
    if mine is None:
        return []
    names: dict[str, set[str]] = {}
    shown: dict[str, str] = {}
    bound: set[str] = set()
    for _, f in insts:
        for rule, as_written, b in _mcp_items(f):
            names.setdefault(contract.copilot_name(rule) or "", set()).add(rule)
            shown.setdefault(rule, as_written)
            if b:
                bound.add(rule)
    own = _mcp_items(mine)
    shown.update((r, w) for r, w, _ in reversed(own))
    res: list[str] = []
    for cn, rules in sorted(names.items()):
        hit = [(a, b) for a in sorted(rules & {r for r, _, _ in own}) for b in sorted(rules - {a})
               if a in bound or b in bound]
        if hit:
            res.append("%s and %s both have the Copilot name %s; rename one server and bind it again"
                       % (shown[hit[0][0]], shown[hit[0][1]], cn))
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
    """What this module finds wrong with instance k, as `<file>: <message>`
    lines: its contract's probe and cursor groups, the wiki-wide Copilot
    name collision and @copilot mix, the copilot_names marker. [] when the file or its contract
    can't be read (validation.py says why)."""
    f = "%s/%s.md" % (contract.instance_dir(root), k)
    if not os.path.isfile(f) or not contract.has_fm(f):
        return []
    try:
        c = contract.contract(root, contract.field(f, "type"), plugin)
    except contract.ContractError:
        return []
    tools = contract.field(c, "access") == "tools"
    res = ["%s: %s" % (c, m) for m in contract_errors(c)] if contract.has_fm(c) else []
    if tools:
        res.extend("%s: %s" % (f, m) for m in wiki_errors(root, plugin, k))
    res.extend("%s: %s" % (f, m) for m in marker_errors(f))
    return res


def marker_errors(f: str) -> list[str]:
    """Instance f's `copilot_names: <server>[,<server>...]` marker (O1,
    docs/adr.md, 11): each listed server must be one an mcp: item of its
    reader names, so a marker can't vouch for a server added later."""
    v = contract.field(f, "copilot_names")
    es = [contract.reader_entry(it) for it in map(connectors.unquoted, contract.list_(f, "reader"))]
    named = {e[2][len("mcp__"):].partition("__")[0] for e in es if not isinstance(e, str) and e[1] == contract.MCP}
    return ["copilot_names lists '%s', which no mcp: item of reader names; list only the servers whose plain "
            "mcp: items were bound or checked in Copilot, comma-separated" % s
            for s in (v.split(",") if v else []) if s not in named]


def validate_instance(root: str, k: str, plugin: str | None) -> bool:
    """validation.validate_instance plus instance_errors, one per line on
    stderr; True if valid (a drop-in for it)."""
    ok = validation.validate_instance(root, k, plugin)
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
            servers = (connectors.server_of(r) or "" for r in contract.mcp_names(it))
            if it not in have and any("github" in s.lower() for s in servers):
                res.append(GITHUB % (key, it))
    return res


def newer_items(f: str) -> list[str]:
    """f's `reader` items of a form this copy of the plugin doesn't know
    (an unknown `<word>:` form or `@<word>` marker): valid, never used."""
    es = [(it, contract.reader_entry(connectors.unquoted(it))) for it in contract.list_(f, "reader")]
    return [it for it, e in es if not isinstance(e, str) and e[1] == contract.NEWER]
