"""guard_copilot.py: the guard's code for Copilot CLI's MCP names, a
guard-side module of guard.py (docs/adr.md, 22), imported by it as it
imports hookjson.

Copilot names an MCP tool <server>-<tool>, which hookjson classifies as
unknown. copilot_names gives the canonical names of such a call when it
is exactly the Copilot name of a bound mcp: item, copilot_unread refuses
the Copilot name of a newer-form item's tool, and copilot_read matches
the read tools of the plugin's sources/copilot-reads.md (copilot_reads);
unopened refuses any other such name (guard.known_tool).
The checks themselves run in both clients (no client switch): guard.decide
runs these first for an unknown call.

Each function takes the call and guard's Context as arguments; this
module imports only contract at run time (guard's and hookjson's names only
for annotations), so there is no circular import, and typing only under
TYPE_CHECKING, as in every guard-side module (AGENTS.md).
"""

from __future__ import annotations

import re

import contract as C

# Annotation-only names: typing is never imported at run time (AGENTS.md).
TYPE_CHECKING = False
if TYPE_CHECKING:
    from guard import Context
    from hookjson import HookCall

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
    (sourcelib.copilot_reads reads it the same way for wiki-check)."""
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


def unopened(call: HookCall, ctx: Context) -> str | None:
    """An unknown tool named as a Copilot MCP tool, <server>-<tool> (a
    dash), that decide didn't open: no bound mcp: item and no
    copilot-reads.md row names it. Refused, in a wiki or not (known_tool).
    No built-in of either client has a dash so far."""
    if "-" not in call.tool:
        return None
    return ("tool '%s' is not known to the wiki guard; refusing (fail closed). A Copilot MCP tool runs in "
            "wiki sessions only when a source's reader binding or the plugin's sources/copilot-reads.md "
            "names it." % call.tool)
