"""validation.py: whether a source contract or an instance is valid, its reader
binding included, and lookups in an instance's file.

`contract_errors` and `instance_errors` return every error, in a fixed order;
no errors means valid. The helpers return messages, without the file's name.
sources/reader_checks.py adds the checks of the newer reader forms.
"""

from __future__ import annotations

import os
import re

from wikiplugin.guard import contract
from wikiplugin.shared import connectors, questions, sourcelib

PLACEHOLDER_RE = re.compile(
    r"(^|[^a-z0-9])(tbd|todo|fixme|xxx)([^a-z0-9]|$)|<[^>]*>|^\s*(\?|\.\.\.|…)\s*$",
    re.IGNORECASE)
_CACHE_RULE = re.compile(r"(Read|Edit)\(~/\.cache/wiki-sources/[^)]*\)")
_SCRIPT = re.compile(r"[A-Za-z0-9_-]+\.(sh|py)", re.ASCII)
_OP = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
SECTIONS = ("Check", "List new", "Fetch", "Mark ingested", "Cite", "Resolve citation", "Caveats")


def contract_errors(f: str) -> list[str]:
    """What is wrong with the contract f, a line `<file>: <message>` each."""
    if not contract.has_fm(f):
        return [f"{f}: no frontmatter block"]
    return [f"{f}: {m}" for m in (
        *_identity_errors(f), *_access_errors(f), *_platform_errors(f), *_mode_errors(f), *_limited_errors(f),
        *_research_errors(f), *_state_errors(f), *_script_errors(f), *_section_errors(f))]


def _identity_errors(f: str) -> list[str]:
    type_, folder = contract.field(f, "type"), f.removesuffix("/SOURCE.md").rsplit("/", 1)[-1]
    return [
        *(f"missing '{k}'" for k in ("type", "title", "access", "cite_prefix") if not contract.field(f, k)),
        *([f"type '{type_}' doesn't match its folder '{folder}'"] if type_ != folder else [])]


def _access_errors(f: str) -> list[str]:
    """Its access, and the tools and operations that access may list."""
    access = contract.field(f, "access")
    if access == "tools":
        ops = contract.list_(f, "operations")
        names = {p[0] for p in map(contract.operation, ops) if p}
        return [*_named_tools_errors(f), *_operation_errors(ops), *_recommended_errors(f, names)]
    return [
        *(["access must be mcp, script, filesystem or tools"]
          if access not in ("mcp", "script", "filesystem", "") else []),
        *(f"only access: tools lists '{k}'" for k in ("operations", "recommended_tools") if contract.list_(f, k))]


def _named_tools_errors(f: str) -> list[str]:
    """The tools an access: tools contract names, which it may not."""
    return [
        *(f"access: tools names no tools, so '{k}' must be empty"
          for k in ("bookkeeping_tools", "scripts") if contract.list_(f, k)),
        *(["access: tools names no tools, so 'read_tools' may hold only Read/Edit rules on ~/.cache/wiki-sources/"]
          if not all(map(_CACHE_RULE.fullmatch, contract.list_(f, "read_tools"))) else [])]


def _operation_errors(ops: list[str]) -> list[str]:
    if not ops:
        return ["access: tools needs 'operations': the operations an instance's reader binds"]
    res: list[str] = []
    seen: set[str] = set()
    for o in ops:
        p = contract.operation(o)
        if p is None:
            res.append(f"operations item '{o}' must be '<name> (required|recommended|optional)'")
        elif p[0] in seen:
            res.append(f"operation '{p[0]}' is listed twice")
        else:
            seen.add(p[0])
    return res


def _recommended_errors(f: str, ops: set[str]) -> list[str]:
    res: list[str] = []
    for it in contract.list_(f, "recommended_tools"):
        p = contract.recommended_item(it)
        if p is None or not cache_allow_ok(p[0]):
            res.append(f"recommended_tools item '{it}' must be '<rule> (<operation>)', the rule "
                       "Edit(~/.cache/wiki-sources/**) or Edit(~/.cache/wiki-sources/*/*/<path>)")
        elif p[1] not in ops:
            res.append(f"recommended_tools item '{it}' serves '{p[1]}', which isn't an operation of the contract")
    return res


def _platform_errors(f: str) -> list[str]:
    platforms = contract.list_(f, "platforms")
    return [
        *(["no platforms listed"] if not platforms else []),
        *(f"unknown platform '{x}'" for x in sourcelib.words(platforms) if x not in ("linux", "windows", "macos"))]


def _mode_errors(f: str) -> list[str]:
    """Its mode, and who may read it: agent_only and main_ops."""
    agent_only = contract.field(f, "agent_only")
    return [
        *(["mode must be ingest or research"]
          if contract.field(f, "mode") not in ("ingest", "research", "") else []),
        *(["agent_only: yes needs access: filesystem (its roots are what the main session may not read)"]
          if agent_only == "yes" and contract.field(f, "access") != "filesystem" else []),
        *(["agent_only must be yes or no"] if agent_only not in ("yes", "no", "") else []),
        *(f"main_ops item '{x}' must be a plain operation name"
          for x in sourcelib.words(contract.list_(f, "main_ops")) if not _OP.fullmatch(x))]


def _limited_errors(f: str) -> list[str]:
    entries = [contract.limited_entry(x) for x in contract.limited_items(f)]
    used = {pair[2] for e in entries if not isinstance(e, str) for pair in e[1]} - {""}
    return [
        *(e for e in entries if isinstance(e, str)),
        *(f"limited_tools names '{{{x}}}', which isn't a parameter of the contract"
          for x in sorted(used - set(sourcelib.names(contract.list_(f, "parameters")))))]


def _research_errors(f: str) -> list[str]:
    if contract.field(f, "mode") != "research" or _has_heading(f, "Research"):
        return []
    return ["mode: research needs a '## Research' section"]


def _state_errors(f: str) -> list[str]:
    if "last_checked" in sourcelib.names(contract.list_(f, "state")):
        return []
    return ["state must include last_checked"]


def _script_errors(f: str) -> list[str]:
    folder = f.removesuffix("/SOURCE.md")
    return [f"script '{s}' is listed but missing" if _SCRIPT.fullmatch(s)
            else f"script name '{s}' must be a plain <name>.sh or <name>.py"
            for s in sourcelib.words(contract.list_(f, "scripts"))
            if not (_SCRIPT.fullmatch(s) and os.path.isfile(f"{folder}/{s}"))]


def _section_errors(f: str) -> list[str]:
    return [f"missing section '## {s}' (write \"not supported\" under it if it doesn't apply)"
            for s in SECTIONS if not _has_heading(f, s)]


def _has_heading(f: str, name: str) -> bool:
    """A `## <name>` line anywhere in f, fenced or not (has_body_section is the strict one)."""
    return sourcelib.grep_file(f, re.compile("## " + re.escape(name) + r"\s*"))


def instance_errors(root: str, k: str, plugin: str | None) -> list[str]:
    """What is wrong with instance k of the wiki at root and with its
    contract, a line each. Without a file, a type or a contract the rest
    can't be checked."""
    f = f"{contract.instance_dir(root)}/{k}.md"
    if not os.path.isfile(f):
        return [f"no instance file {f}"]
    if not contract.has_fm(f):
        return [f"{f}: no frontmatter block"]
    key_errors = [f"{f}: {m}" for m in _key_errors(f, k)]
    t = contract.field(f, "type")
    if not t:
        return [*key_errors, f"{f}: missing 'type'"]
    try:
        c = contract.contract(root, t, plugin)
    except contract.ContractError as e:
        return [*key_errors, str(e)]
    return [*key_errors, *contract_errors(c), *(f"{f}: {m}" for m in (
        *_parameter_errors(f, c), *_binding_errors(f, c, plugin), *_root_errors(f)))]


def relative(lines: list[str], root: str) -> list[str]:
    """Error lines with the files below root named relative to it."""
    return [ln.replace(root + "/", "") for ln in lines]


def _key_errors(f: str, k: str) -> list[str]:
    key = contract.field(f, "key")
    return [
        *(["key must be kebab-case"] if not any(map(contract.NAME_RE.fullmatch, k.split("\n"))) else []),
        *(["'raw' is built in and can't be an instance"] if k == "raw" else []),
        *(["'all' is reserved (/wiki:ingest all) and can't be an instance"] if k == "all" else []),
        *([f"key '{key}' doesn't match the file name"] if key != k else [])]


def _parameter_errors(f: str, c: str) -> list[str]:
    params = contract.list_(c, "parameters")
    required = sourcelib.words(sourcelib.names(x for x in params if "(required)" in x))
    held = ((p, next(filter(PLACEHOLDER_RE.search, contract.values(f, p)), None))
            for p in sourcelib.words(sourcelib.names(params)))
    return [
        *(f"required parameter '{p}' is empty" for p in required if not contract.values(f, p)),
        *(f"parameter '{p}' holds a placeholder ('{v}'); put in the real value" for p, v in held if v is not None)]


def _binding_errors(f: str, c: str, plugin: str | None) -> list[str]:
    """Its reader binding, and the parameters that limit the contract's tools."""
    pairs, unread = None, []
    if contract.field(c, "access") == "tools" and connectors.has_mcp(f):
        try:
            pairs = connectors.connector_pairs(plugin)
        except connectors.ConnectorsError as e:
            unread = [connectors.TABLE_ERR + str(e)]
    limits = [contract.limited_pairs(e[1], f) for e in map(contract.limited_entry, contract.limited_items(c))
              if not isinstance(e, str)]
    return [*unread, *reader_errors(f, c, pairs), *(e for e in limits if isinstance(e, str))]


def _root_errors(f: str) -> list[str]:
    res: list[str] = []
    for r in contract.values(f, "roots"):
        if not contract.is_abs(r):
            res.append(f"root '{r}' isn't an absolute path")
        if contract.has_dots(r):
            res.append(f"root '{r}' contains '.' or '..'")
    return res


# The shapes a reader_allow item may have (docs/adr.md, 11): an Edit rule on
# the source cache, narrowed like the contracts' cache rules (narrow_rules),
# or (legacy: still valid, never rendered, as the call form needs no rule)
# a core helper script.
HELPER_ALLOW = re.compile(r"Bash\(bash \*/scripts/(file-snapshot|decode-download|ocr)\.sh \*\)\Z", re.ASCII)
_CACHE_ALLOW = re.compile(r"Edit\(~/\.cache/wiki-sources/(\*\*|\*/\*/[A-Za-z0-9._*-]+(?:/[A-Za-z0-9._*-]+)*)\)\Z",
                          re.ASCII)


def cache_allow_ok(r: str) -> bool:
    """r is a cache Edit rule a reader_allow item may be: no path segment
    made only of dots and stars with a dot in it (., .., .*)."""
    m = _CACHE_ALLOW.match(r)
    return m is not None and not any("." in s and not s.strip(".*") for s in m.group(1).split("/"))


def allow_ok(r: str) -> bool:
    """A reader_allow item has one of the accepted shapes."""
    return bool(HELPER_ALLOW.match(r)) or cache_allow_ok(r)


def legacy_allow(f: str) -> list[str]:
    """An instance's reader_allow items naming a core helper script."""
    return [r for r in contract.list_(f, "reader_allow") if HELPER_ALLOW.match(r)]


def _quotes_error(fld: str, item: str) -> str:
    return (f"{fld} item {item} is in quotes; write it without them "
            "(the frontmatter isn't YAML: quotes become part of the item)")


def _allow_errors(f: str, c: str, allow: list[str], denied: set[str]) -> list[str]:
    """reader_errors for instance f's reader_allow items, given contract c
    and the reader_deny rules. A cache item is the broad rule or one of the
    contract's recommended rules as written (issue #260)."""
    res: list[str] = []
    rec = [p[0] for p in map(contract.recommended_item, contract.list_(c, "recommended_tools")) if p]
    rules, type_, key = ", ".join(rec), contract.field(f, "type"), contract.field(f, "key")
    hint = (f"; copy the contract's recommended_tools rule as written, stars included ({rules}): "
            f"`{{wiki}} sources settings {type_} --key {key}` narrows it to the wiki and key"
            ) if rec else ""
    seen: set[str] = set()
    for item in allow:
        if connectors.quoted(item):
            res.append(_quotes_error("reader_allow", item))
        r = connectors.unquoted(item)
        if not allow_ok(r):
            res.append(f"reader_allow item '{r}' must be Edit(~/.cache/wiki-sources/**) or "
                       f"Edit(~/.cache/wiki-sources/*/*/<path>){hint}")
        elif rec and cache_allow_ok(r) and r not in [*rec, "Edit(~/.cache/wiki-sources/**)"]:
            res.append(f"reader_allow item '{r}' isn't one of the contract's "
                       f"recommended_tools rules{hint}")
        elif r in seen:
            res.append(f"reader_allow lists {r} twice")
        elif r in denied:
            res.append(f"reader_allow allows {r}, which reader_deny denies")
        seen.add(r)
    return res


def reader_errors(f: str, c: str, pairs: connectors.Pairs | None = None) -> list[str]:
    """What is wrong with an instance's reader binding (`reader`,
    `reader_deny`, `reader_allow`; docs/adr.md, 11), given its contract c. With the pair
    table (connector_pairs), also a connector named under both its local
    and its cloud name (docs/adr.md, 17)."""
    items, deny = contract.list_(f, "reader"), contract.list_(f, "reader_deny")
    allow = contract.list_(f, "reader_allow")
    if contract.field(c, "access") != "tools":
        return ([("only an access: tools instance has a reader binding ('reader', 'reader_deny', "
                  "'reader_allow')")] if items or deny or allow else [])
    ops = dict(filter(None, map(contract.operation, contract.list_(c, "operations"))))
    entries = [e for e in map(contract.reader_entry, map(connectors.unquoted, items)) if not isinstance(e, str)]
    rules = {rule for _, kind, rule, *_ in entries if kind in (contract.RULE, contract.MCP)}
    return [
        *_item_errors(items, ops),
        *_limit_errors(entries),
        *(f"reader doesn't bind '{o}', a required operation"
          for o, level in ops.items() if items and level == "required" and o not in {e[0] for e in entries}),
        *_deny_errors(deny, rules),
        *_allow_errors(f, c, allow, set(map(connectors.unquoted, deny))),
        *(_both_names_errors(f, pairs) if pairs else [])]


def _item_errors(items: list[str], ops: dict[str, str]) -> list[str]:
    """Each `reader` item by itself, and one tool bound twice to an operation."""
    res: list[str] = []
    bound: set[tuple[str, str]] = set()
    for it in items:
        if connectors.quoted(it):
            res.append(_quotes_error("reader", it))
        e = contract.reader_entry(connectors.unquoted(it))
        if isinstance(e, str):
            res.append(e)
            continue
        op, _, rule, *_ = e
        if op not in ops:
            res.append(f"reader binds '{op}', which isn't an operation of the contract ({', '.join(ops)})")
        elif (op, rule) in bound:
            res.append(f"reader binds '{op}' to {rule} twice; alternatives are different tools")
        bound.add((op, rule))
    return res


def _limit_errors(entries: list[tuple[str, str, str, str, str, str]]) -> list[str]:
    """The tools the reader_entry tuples bind both with and without a limit."""
    known = [(rule, field) for _, kind, rule, field, *_ in entries if kind in (contract.RULE, contract.MCP)]
    limited, free = {rule for rule, field in known if field}, {rule for rule, field in known if not field}
    return [f"reader binds {t} both with and without a limit; the limit would have no effect"
            for t in sorted(limited & free, key=contract.bytes_key)]


def _deny_errors(deny: list[str], bound: set[str]) -> list[str]:
    res: list[str] = []
    for item in deny:
        if connectors.quoted(item):
            res.append(_quotes_error("reader_deny", item))
        r = connectors.unquoted(item)
        e = contract.deny_entry(r)
        if isinstance(e, str):
            res.append(e)
        elif e[1] in bound:
            res.append(f"reader_deny denies {r}, which reader binds")
    return res


def _both_names_errors(f: str, pairs: connectors.Pairs) -> list[str]:
    return ["reader and reader_deny name one connector under both "
            f"its local name (mcp__{lo}__…) and its cloud name (mcp__{cl}__…); "
            "bind the local names only: {wiki} sources settings adds the cloud names "
            "(the plugin's sources/connectors.md)"
            for lo, cl in connectors.both_forms(connectors.binding_rules(f, unquote=True), pairs)]


def has_body_section(f: str, name: str) -> bool:
    """True if file f has a `## <name>` heading in its body: after the
    frontmatter (when it has one) and outside fenced code blocks."""
    lines = contract.read_lines(f)
    if contract.has_fm(f):
        lines = lines[len(contract.fm(f)) + 2:]
    head = re.compile("## " + re.escape(name) + r"\s*")
    fence = False
    for ln in lines:
        if questions.Q_FENCE.match(ln):
            fence = not fence
        elif not fence and head.fullmatch(ln):
            return True
    return False


def manual_keys(root: str) -> list[str]:
    """src_manual_keys: keys with a last_checked_<key> line in
    raw/sync-log.md but no instance file (other than raw), C order."""
    keys: set[str] = set()
    for ln in sourcelib.read_text(root + "/raw/sync-log.md").split("\n"):
        m = re.match(r"last_checked_([A-Za-z0-9_-]*):", ln, re.ASCII)
        if m:
            keys.add(m.group(1))
    idir = contract.instance_dir(root)
    return [k for k in sorted(keys, key=contract.bytes_key)
            if k != "raw" and not os.path.isfile(f"{idir}/{k}.md")]
