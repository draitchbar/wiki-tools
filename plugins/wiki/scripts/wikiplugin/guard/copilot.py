"""guard/copilot.py: the guard's code for Copilot CLI's MCP names, a
guard-side module of guard.py (docs/adr.md, 22), imported by it as it
imports hookjson, and by wiki_check.py (instance_servers, for its INFO
line on sources not bound for Copilot): the one import of it outside the
guard.

Copilot names an MCP tool <server>-<tool>, which hookjson classifies as
unknown. copilot_names gives the canonical names of such a call when it
is exactly the Copilot name of a bound mcp: item, copilot_unread refuses
the Copilot name of a newer-form item's tool, and copilot_read matches
the read tools of the plugin's sources/copilot-reads.md (copilot_reads);
unopened refuses any other such name of a known server, or every one while
the wiki isn't bound for Copilot (instance_servers) or is broken
(guard.known_tool, O1).
The checks themselves run in both clients (no client switch): guard.decide
runs these first for an unknown call.

instance_servers reads one instance file through contract alone. Each
check takes the call and guard's Context as arguments. At run time this
module imports only contract and hookjson's lower (guard's names only for
annotations), so there is no circular import; typing only under
TYPE_CHECKING, as in every guard-side module (AGENTS.md).
"""

from __future__ import annotations

import re

from wikiplugin.guard import contract as C  # noqa: N812  # no style-only change here (docs/adr.md, 16)
from wikiplugin.guard.hookjson import lower

# Annotation-only names: typing is never imported at run time (AGENTS.md).
TYPE_CHECKING = False
if TYPE_CHECKING:
    from wikiplugin.guard.guard import Context
    from wikiplugin.guard.hookjson import HookCall

_UNREAD = ("%s is named in a reader binding of a form this copy of the wiki plugin can't read; it isn't called "
           "until the plugin is updated")


def copilot_names(call: HookCall, ctx: Context) -> list[str]:
    """The canonical names of an unknown tool whose name is exactly the
    Copilot name of a bound mcp: item (Sources.copilot_open): every tool
    the reader items name under it (Sources.copilot); [] otherwise."""
    if call.kind != "unknown" or not ctx.wiki_root or call.tool not in ctx.sources.copilot_open:
        return []
    return ctx.sources.copilot[call.tool]


def copilot_unread(call: HookCall, ctx: Context) -> str | None:
    """An unknown tool named as the Copilot name of a newer-form item's
    tool, a name no bound mcp: item opens: refused as reader_tools refuses
    that tool in Claude (unread, and bound nowhere)."""
    if call.kind != "unknown" or not ctx.wiki_root or call.tool in ctx.sources.copilot_open:
        return None
    s = ctx.sources
    tool = next((t for t in s.copilot.get(call.tool, []) if t in s.unread and t not in s.free and t not in s.limits),
                None)
    return None if tool is None else "%s (Copilot's name: %s)" % (_UNREAD % tool, call.tool)


# sources/copilot-reads.md: Copilot MCP read tools the guard lets through
# unbound, as Claude's guard lets an unbound MCP tool through, one row per
# server; a connector=<prefix><hex>- passes its tools under that prefix too.
_HEX = re.compile(r"[0-9a-f]+", re.ASCII)


def copilot_reads(plugin: str) -> list[tuple[str, frozenset[str], str]]:
    """The rows of plugin's sources/copilot-reads.md as (server, tools,
    connector prefix or ""), fail closed per row: one that doesn't parse
    or names a server again opens nothing; no list, no rows
    (connectors.copilot_reads reads it the same way for wiki-check)."""
    path = plugin + "/sources/copilot-reads.md"
    rows: list[tuple[str, frozenset[str], str]] = []
    seen: set[str] = set()
    for it in C.list_(path, "servers") if C.has_fm(path) else []:
        m = C.READS_ROW.fullmatch(it)
        if m and m.group(1) not in seen:
            rows.append((m.group(1), frozenset(m.group(2).split(",")), m.group(3) or ""))
        if m:
            seen.add(m.group(1))
    return rows


def copilot_read(call: HookCall, ctx: Context) -> list[str]:
    """[Claude's mcp__<server>__<tool>] of an unknown tool that is a
    Copilot read tool of copilot_reads (<server>-<tool>, or a row's
    connector name), so decide checks it as Claude's call; [] otherwise."""
    if call.kind != "unknown":
        return []
    names: list[str] = []
    for server, tools, conn in ctx.copilot_reads():
        tool = call.tool[len(server) + 1:] if call.tool.startswith(server + "-") else ""
        if conn and call.tool.startswith(conn):
            hexid, _, rest = call.tool[len(conn):].partition("-")
            tool = rest if _HEX.fullmatch(hexid) else tool
        names += ["mcp__%s__%s" % (server, tool)] if tool in tools else []
    return names


def instance_servers(f: str, c: str) -> tuple[bool, set[str]]:
    """(bound for Copilot, the Copilot-supplied servers) of access: tools
    instance f of contract c (O1, docs/adr.md, 3 and 11). An item is
    Copilot-supplied when it is an mcp: item with @copilot, or a plain one of
    a server f's copilot_names marker lists (the servers whose plain items
    were bound or checked in Copilot). Bound when each operation the reader
    list binds with an MCP tool, or with an item of a newer form (whatever
    its text), has such an item, but for an operation c lists as optional,
    which Copilot's reader may lack (ms-teams' show scope in Work IQ); a
    literal, a plain item of an unlisted server or a newer-form item
    supplies none (fail closed). The servers: of every mcp: item, supplied
    or not, since its Copilot name is opened (they only close). Items that
    don't parse are skipped: they make the wiki broken (Sources.add_reader).
    Neither reader nor reader_deny yet (bind-reader not run): not bound, so
    its server's tools stay closed until a binding names them."""
    listed = set(C.field(f, "copilot_names").split(","))
    optional = {o[0] for o in map(C.operation, C.list_(c, "operations")) if o and o[1] == "optional"}
    ops: dict[str, bool] = {}
    servers: set[str] = set()
    items = C.list_(f, "reader")
    for it in items:
        e = C.reader_entry(it)
        if isinstance(e, str):
            continue
        op, kind, tool, _, _, mark = e
        if kind != C.NEWER and not tool.startswith("mcp__"):
            continue
        server = tool[len("mcp__"):].partition("__")[0]
        given = kind == C.MCP and (mark == "copilot" or server in listed)
        ops[op] = ops.get(op, False) or given
        servers |= {server} if kind == C.MCP else set()
    return bool(items or C.list_(f, "reader_deny")) and all(v for op, v in ops.items() if op not in optional), servers


# A row's server, when the item starts with a well-formed server=<key>,
# even if the rest doesn't parse (read_servers: a broken row still closes).
_ROW_SERVER = re.compile(r"server=([a-z0-9]+(?:[_-][a-z0-9]+)*)(?: |\Z)", re.ASCII | re.IGNORECASE)


def read_servers(plugin: str, rows: list[tuple[str, frozenset[str], str]]) -> set[str] | None:
    """The servers copilot-reads.md names for unopened: each item's
    server=<key> prefix (a row that doesn't parse too) and each parsed
    row's connector prefix less its "-"; None when the file or its list
    can't be read (unopened then refuses every dashed name, fail closed)."""
    path = plugin + "/sources/copilot-reads.md"
    items = C.list_(path, "servers") if C.has_fm(path) else []
    if not items:
        return None
    return {m.group(1) for m in map(_ROW_SERVER.match, items) if m} | {c[:-1] for _, _, c in rows if c}


_UNOPENED = ("tool '%s' is not known to the wiki guard; refusing (fail closed). A Copilot MCP tool runs in "
             "wiki sessions only when a source's reader binding or the plugin's sources/copilot-reads.md "
             "names it")


def unopened(call: HookCall, ctx: Context) -> str | None:
    """An unknown tool named as a Copilot MCP tool, <server>-<tool> (a
    dash), that decide didn't open (no bound mcp: item and no
    copilot-reads.md row names it), in a wiki: every one while a source file
    can't be used; one of a known server (Sources.servers,
    Context.read_servers: a prefix match ignoring case, so server google
    also covers google-x-... and Google-x; every one while copilot-reads.md
    can't be read; every one while the wiki isn't bound for Copilot
    (Sources.copilot_bound). Refused (known_tool), in that order. Any other passes to Copilot's own policy, as an unbound
    mcp__ tool goes to Claude's (O1); outside a wiki every one passes. No
    built-in of either client has a dash so far."""
    if "-" not in call.tool or not ctx.wiki_root:
        return None
    s = ctx.sources
    if s.broken:
        return "tool '%s' is refused (fail closed): %s" % (call.tool, s.broken)
    reads = ctx.read_servers()
    if reads is None:
        return (_UNOPENED + "; the plugin's sources/copilot-reads.md has no readable 'servers' list, so every "
                "such tool is refused (fail closed): update or reinstall the wiki plugin.") % call.tool
    tool = lower(call.tool)
    srv = next((p for p in sorted(s.servers | reads) if tool.startswith(lower(p) + "-")), None)
    if srv is not None:
        return (_UNOPENED + " exactly; a source, that file or the wiki's settings name its server, %s.") % (call.tool, srv)
    if not s.copilot_bound:
        k = s.unbound_for_copilot[0]
        return (_UNOPENED + "; other servers' tools too, until every source is bound for Copilot: %s isn't "
                "(/wiki:bind-reader %s, in Copilot).") % (call.tool, k, k)
    return None
