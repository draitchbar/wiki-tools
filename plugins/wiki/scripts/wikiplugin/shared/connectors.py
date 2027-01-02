"""connectors.py: connector names per surface (docs/adr.md, 17), and Copilot's
ad hoc read tools.

The pair table, sources/connectors.md, maps a claude.ai connector's local
server name (mcp__claude_ai_Gmail) to its cloud ones (mcp__Gmail); this is
its one reader outside the guard. Names match exactly, and only from local
to cloud. `wiki_pairs` reads it only when a binding has an mcp__ rule.
"""

from __future__ import annotations

import re

from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable


class ConnectorsError(Exception):
    """The pair table (sources/connectors.md) is missing or broken."""


class BindingMixError(Exception):
    """The wiki's bindings name one connector under its local name in one
    instance and its cloud name in another; key is the latter instance."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


CONNECTORS = "sources/connectors.md"
_SERVER = r"[A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*"
_PAIR = re.compile(rf"local=({_SERVER}) cloud=({_SERVER}(?:,{_SERVER})*)", re.ASCII)
_SERVERS_KEY = re.compile(r"servers:")
Pairs = dict[str, tuple[str, ...]]  # {local server: its cloud servers, in the table's order}
_pairs: dict[str, Pairs] = {}  # plugin -> its table

TABLE_ERR = "can't check its connector names: "  # an instance error from a broken table


def connector_pairs(plugin: str | None) -> Pairs:
    """The pair table as {local server: (cloud server, ...)}, in its order;
    cached per plugin. Raises ConnectorsError for a missing or broken table."""
    plugin = contract.PLUGIN if plugin is None else plugin
    got = _pairs.get(plugin)
    if got is not None:
        return got
    path = f"{plugin}/{CONNECTORS}"
    if not contract.has_fm(path):
        raise ConnectorsError(f"{path}: missing or has no frontmatter")
    if not any(_SERVERS_KEY.match(ln) for ln in contract.fm(path)):
        raise ConnectorsError(f"{path}: no 'servers' list")
    items = contract.list_(path, "servers")
    if not items:
        raise ConnectorsError(f"{path}: the 'servers' list is empty")
    res: Pairs = {}
    seen: set[str] = set()
    for it in items:
        m = _PAIR.fullmatch(it)
        if not m:
            raise ConnectorsError(f"{path}: servers item '{it}' must be "
                                  "'local=<server> cloud=<server>[,<server>...]'")
        clouds = tuple(m.group(2).split(","))
        for s in (m.group(1), *clouds):
            if s in seen:
                raise ConnectorsError(f"{path}: server '{s}' is listed twice")
            seen.add(s)
        res[m.group(1)] = clouds
    _pairs[plugin] = res
    return res


# Copilot's ad hoc read tools (docs/dev/guard-internals.md): sources/copilot-reads.md,
# one row per server, read by the guard (guard.copilot_reads) the same way.

COPILOT_READS = "the plugin's sources/copilot-reads.md"
ReadRows = dict[str, tuple[tuple[str, ...], str]]  # {server: (tools, connector prefix or "")}


def copilot_reads(plugin: str | None) -> tuple[ReadRows, list[str]]:
    """The table's rows that open tools, in its order, and a problem per
    row that opens none (it doesn't parse, or names a server again) or
    for a file without a 'servers' list: fail closed per row, as the
    guard reads it."""
    plugin = contract.PLUGIN if plugin is None else plugin
    path = plugin + "/sources/copilot-reads.md"
    items = contract.list_(path, "servers") if contract.has_fm(path) else []
    if not items:
        problem = (f"{COPILOT_READS} has no 'servers' list, "
                   "so no Copilot read tool passes unbound")
        return {}, [problem]
    rows: ReadRows = {}
    bad: list[str] = []
    for it in items:
        m = contract.READS_ROW.fullmatch(it)
        if not m:
            bad.append(f"{COPILOT_READS}: servers item '{it}' must be "
                       "'server=<key> tools=<tool>[,<tool>...]' with an optional "
                       "' connector=<prefix><hex>-'; its tools don't pass")
        elif m.group(1) in rows:
            bad.append(f"{COPILOT_READS}: server '{m.group(1)}' is listed again in '{it}'; "
                       "that row's tools don't pass")
        else:
            rows[m.group(1)] = (tuple(m.group(2).split(",")), m.group(3) or "")
    return rows, bad


def server_of(rule: str) -> str | None:
    """An MCP rule's server: the text after mcp__ up to the next __ (or the
    whole rest, for a server rule); None for any other rule."""
    if not rule.startswith("mcp__"):
        return None
    return rule[5:].split("__", 1)[0]


def cloud_names(rule: str, pairs: Pairs) -> list[str]:
    """The rule under each cloud name of its server, in order, when that is
    exactly a local server of the table; else [] (never cloud to local)."""
    s = server_of(rule)
    if s is None or s not in pairs:
        return []
    return ["mcp__" + c + rule[5 + len(s):] for c in pairs[s]]


def is_cloud(rule: str, pairs: Pairs) -> bool:
    """The rule's server is exactly a cloud server of the table."""
    s = server_of(rule)
    return s is not None and any(s in cs for cs in pairs.values())


def unquoted(s: str) -> str:
    return s[1:-1] if quoted(s) else s


def binding_rules(f: str, unquote: bool = False) -> list[str]:
    """The rules an instance's binding names: each parsed `reader` item's
    tool or rule, then each `reader_deny` rule; quoted items taken without
    their quotes only with unquote (validation), as the settings and the
    guard skip them."""
    q = unquoted if unquote else (lambda s: s)
    res = [p[1] for p in (contract.reader_item(q(it)) for it in contract.list_(f, "reader")) if p]
    res.extend(r for r in map(contract.deny_rule, map(q, contract.list_(f, "reader_deny"))) if r)
    return res


def has_mcp(f: str) -> bool:
    return any(r.startswith("mcp__") for r in binding_rules(f, unquote=True))


def both_forms(rules: Iterable[str], pairs: Pairs) -> list[tuple[str, str]]:
    """The (local, cloud) server names of one connector both in rules."""
    servers = {server_of(r) for r in rules}
    return [(lo, cl) for lo, cs in pairs.items() for cl in cs if lo in servers and cl in servers]


def tools_instances(root: str, plugin: str | None) -> list[tuple[str, str]]:
    """(key, instance file) of every instance whose type resolves to an
    access: tools contract, valid or not (the guard's set), in key order."""
    return [(k, f) for k, f, c in sourcelib.contracts_of(root, plugin, sourcelib.words(contract.instances(root)))
            if contract.field(c, "access") == "tools"]


def wiki_pairs(root: str, plugin: str | None) -> Pairs:
    """The pair table if some access: tools instance binds an mcp__ rule,
    else {} (the table isn't read)."""
    if any(has_mcp(f) for _, f in tools_instances(root, plugin)):
        return connector_pairs(plugin)
    return {}


def quoted(s: str) -> bool:
    """A list item wrapped in one pair of matching quotes, as a YAML
    writer would quote `get item: mcp__...`."""
    return len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'"
