"""validation.py: whether a source contract or an instance is valid, its reader
binding included, and lookups in an instance's file.

`validate_contract` and `validate_instance` write one error per line on
stderr (`sourcelib.quietly` collects them) and return True if valid;
`reader_errors` returns its errors. sources/reader_checks.py adds the checks
of the newer reader forms.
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


def validate_contract(f: str) -> bool:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    """src_validate_contract: one error per line on stderr; True if valid."""
    bad = False

    def ce(m: str) -> None:
        nonlocal bad
        sourcelib.err(f"{f}: {m}")
        bad = True

    if not contract.has_fm(f):
        sourcelib.err(f"{f}: no frontmatter block")
        return False
    def fld(k: str) -> str:
        return contract.field(f, k)

    def lst(k: str) -> list[str]:
        return contract.list_(f, k)

    for k in ("type", "title", "access", "cite_prefix"):
        if not fld(k):
            ce(f"missing '{k}'")
    t = fld("type")
    d = f.removesuffix("/SOURCE.md")
    base = d.rsplit("/", 1)[-1]
    if t != base:
        ce(f"type '{t}' doesn't match its folder '{base}'")
    access = fld("access")
    if access not in ("mcp", "script", "filesystem", "tools", ""):
        ce("access must be mcp, script, filesystem or tools")
    rec = lst("recommended_tools")
    if access == "tools":
        for k in ("bookkeeping_tools", "scripts"):
            if lst(k):
                ce(f"access: tools names no tools, so '{k}' must be empty")
        if any(not _CACHE_RULE.fullmatch(r) for r in lst("read_tools")):
            ce("access: tools names no tools, so 'read_tools' may hold only Read/Edit rules on ~/.cache/wiki-sources/")
        ops = lst("operations")
        if not ops:
            ce("access: tools needs 'operations': the operations an instance's reader binds")
        seen: set[str] = set()
        for o in ops:
            p = contract.operation(o)
            if p is None:
                ce(f"operations item '{o}' must be '<name> (required|recommended|optional)'")
            elif p[0] in seen:
                ce(f"operation '{p[0]}' is listed twice")
            else:
                seen.add(p[0])
        for it in rec:
            q = contract.recommended_item(it)
            if q is None or not cache_allow_ok(q[0]):
                ce(f"recommended_tools item '{it}' must be '<rule> (<operation>)', the rule "
                   "Edit(~/.cache/wiki-sources/**) or Edit(~/.cache/wiki-sources/*/*/<path>)")
            elif q[1] not in seen:
                ce(f"recommended_tools item '{it}' serves '{q[1]}', "
                   "which isn't an operation of the contract")
    elif lst("operations"):
        ce("only access: tools lists 'operations'")
    if rec and access != "tools":
        ce("only access: tools lists 'recommended_tools'")
    plats = lst("platforms")
    if not plats:
        ce("no platforms listed")
    for x in sourcelib.words(plats):
        if x not in ("linux", "windows", "macos"):
            ce(f"unknown platform '{x}'")
    mode = fld("mode")
    if mode not in ("ingest", "research", ""):
        ce("mode must be ingest or research")
    ao = fld("agent_only")
    if ao == "yes":
        if access != "filesystem":
            ce("agent_only: yes needs access: filesystem (its roots are what the main session may not read)")
    elif ao not in ("no", ""):
        ce("agent_only must be yes or no")
    for x in sourcelib.words(lst("main_ops")):
        if not _OP.fullmatch(x):
            ce(f"main_ops item '{x}' must be a plain operation name")
    limited = [contract.limited_entry(x) for x in contract.limited_items(f)]
    for x in [lt for lt in limited if isinstance(lt, str)]:
        ce(x)
    for x in sorted({q[2] for lt in limited if not isinstance(lt, str) for q in lt[1]} - {""} - set(sourcelib.names(lst("parameters")))):
        ce(f"limited_tools names '{{{x}}}', which isn't a parameter of the contract")
    if mode == "research" and not sourcelib.grep_file(f, re.compile(r"## Research\s*")):
        ce("mode: research needs a '## Research' section")
    if "last_checked" not in sourcelib.names(lst("state")):
        ce("state must include last_checked")
    for s in sourcelib.words(lst("scripts")):
        if not _SCRIPT.fullmatch(s):
            ce(f"script name '{s}' must be a plain <name>.sh or <name>.py")
            continue
        if not os.path.isfile(d + "/" + s):
            ce(f"script '{s}' is listed but missing")
    for s in SECTIONS:
        if not sourcelib.grep_file(f, re.compile("## " + re.escape(s) + r"\s*")):
            ce(f"missing section '## {s}' (write \"not supported\" under it if it doesn't apply)")
    return not bad


def validate_instance(root: str, k: str, plugin: str | None) -> bool:  # noqa: C901, PLR0912  # docs/adr.md, 22
    """src_validate_instance: an instance file and its contract."""
    bad = False
    f = f"{contract.instance_dir(root)}/{k}.md"

    def ie(m: str) -> None:
        nonlocal bad
        sourcelib.err(f"{f}: {m}")
        bad = True

    if not os.path.isfile(f):
        sourcelib.err(f"no instance file {f}")
        return False
    if not contract.has_fm(f):
        sourcelib.err(f"{f}: no frontmatter block")
        return False
    if not any(contract.NAME_RE.fullmatch(ln) for ln in k.split("\n")):
        ie("key must be kebab-case")
    if k == "raw":
        ie("'raw' is built in and can't be an instance")
    if k == "all":
        ie("'all' is reserved (/wiki:ingest all) and can't be an instance")
    key = contract.field(f, "key")
    if key != k:
        ie(f"key '{key}' doesn't match the file name")
    t = contract.field(f, "type")
    if not t:
        ie("missing 'type'")
        return False
    try:
        c = contract.contract(root, t, plugin)
    except contract.ContractError as e:
        sourcelib.err(str(e))
        return False
    if not validate_contract(c):
        bad = True
    params = contract.list_(c, "parameters")
    for p in sourcelib.words(sourcelib.names([x for x in params if "(required)" in x])):
        if not contract.values(f, p):
            ie(f"required parameter '{p}' is empty")
    for p in sourcelib.words(sourcelib.names(params)):
        hit = [v for v in contract.values(f, p) if PLACEHOLDER_RE.search(v)]
        if hit:
            ie(f"parameter '{p}' holds a placeholder ('{hit[0]}'); put in the real value")
    pairs = None
    if contract.field(c, "access") == "tools" and connectors.has_mcp(f):
        try:
            pairs = connectors.connector_pairs(plugin)
        except connectors.ConnectorsError as e:
            ie(connectors.TABLE_ERR + str(e))
    for m in reader_errors(f, c, pairs):
        ie(m)
    for lt in map(contract.limited_entry, contract.limited_items(c)):
        got = lt if isinstance(lt, str) else contract.limited_pairs(lt[1], f)
        if not isinstance(lt, str) and isinstance(got, str):
            ie(got)
    for r in contract.values(f, "roots"):
        if not contract.is_abs(r):
            ie(f"root '{r}' isn't an absolute path")
        if contract.has_dots(r):
            ie(f"root '{r}' contains '.' or '..'")
    return not bad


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


def reader_errors(f: str, c: str, pairs: connectors.Pairs | None = None) -> list[str]:  # noqa: C901, PLR0912  # docs/adr.md, 22
    """What is wrong with an instance's reader binding (`reader`,
    `reader_deny`, `reader_allow`; docs/adr.md, 11), given its contract c. With the pair
    table (connector_pairs), also a connector named under both its local
    and its cloud name (docs/adr.md, 17)."""
    items, deny = contract.list_(f, "reader"), contract.list_(f, "reader_deny")
    allow = contract.list_(f, "reader_allow")
    if contract.field(c, "access") != "tools":
        return ([("only an access: tools instance has a reader binding ('reader', 'reader_deny', "
                  "'reader_allow')")] if items or deny or allow else [])
    res: list[str] = []
    ops = dict(p for p in map(contract.operation, contract.list_(c, "operations")) if p)
    bound: set[tuple[str, str]] = set()  # (operation, tool): alternatives are different tools
    limited: set[str] = set()
    free: set[str] = set()
    for it in items:
        if connectors.quoted(it):
            res.append(_quotes_error("reader", it))
        p = contract.reader_entry(connectors.unquoted(it))
        if isinstance(p, str):
            res.append(p)
            continue
        op, kind, rule, fld, _, _ = p
        if op not in ops:
            res.append(f"reader binds '{op}', which isn't an operation of the contract "
                       f"({', '.join(ops)})")
        elif (op, rule) in bound:
            res.append(f"reader binds '{op}' to {rule} twice; alternatives are different tools")
        bound.add((op, rule))
        if kind in (contract.RULE, contract.MCP):
            (limited if fld else free).add(rule)
    res.extend(f"reader binds {t} both with and without a limit; the limit would have no effect"
               for t in sorted(limited & free, key=contract.bytes_key))
    if items:
        res.extend(f"reader doesn't bind '{o}', a required operation"
                   for o, lvl in ops.items() if lvl == "required" and o not in {b for b, _ in bound})
    rules = limited | free
    for item in deny:
        if connectors.quoted(item):
            res.append(_quotes_error("reader_deny", item))
        r = connectors.unquoted(item)
        e = contract.deny_entry(r)
        if isinstance(e, str):
            res.append(e)
        elif e[1] in rules:
            res.append(f"reader_deny denies {r}, which reader binds")
    res.extend(_allow_errors(f, c, allow, set(map(connectors.unquoted, deny))))
    if pairs:
        res.extend("reader and reader_deny name one connector under both "
                   f"its local name (mcp__{lo}__…) and its cloud name (mcp__{cl}__…); "
                   "bind the local names only: {wiki} sources settings adds the cloud names "
                   "(the plugin's sources/connectors.md)"
                   for lo, cl in connectors.both_forms(connectors.binding_rules(f, unquote=True), pairs))
    return res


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
