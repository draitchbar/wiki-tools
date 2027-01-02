"""permissions.py: the permission rules a wiki's sources need, and what its
settings lack, block or no longer need.

`settings_check` is the one coverage check for sources check-settings,
wiki-check and install-source-file (`covers`: when a rule counts as met). A
reader binding's rules may be met in the user's settings too, but not under
their cloud names: a cloud session reads only the wiki's own settings.
"""

from __future__ import annotations

import os
import re
from typing import NamedTuple

from wikiplugin.guard import contract
from wikiplugin.shared import connectors, sourcelib, validation, wiki_settings
from wikiplugin.sources import settings_json

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Container, Iterable


def _free_of(f: str, pairs: connectors.Pairs) -> set[str]:
    """The cloud names instance f binds without a limit: each cloud name of
    a mapped local tool, or a tool written in a cloud name."""
    res: set[str] = set()
    for it in contract.list_(f, "reader"):
        p = contract.reader_item(it)
        if not p or p[2]:
            continue
        cns = connectors.cloud_names(p[1], pairs)
        if cns:
            res.update(cns)
        elif connectors.is_cloud(p[1], pairs):
            res.add(p[1])
    return res


def free_cloud(root: str, plugin: str | None, pairs: connectors.Pairs) -> set[str]:
    """The cloud names some instance of the wiki binds free. A tool free anywhere is unlimited, as the guard
    treats it, so its cloud name is allowed even where another instance binds it with a limit."""
    res: set[str] = set()
    for _, f in connectors.tools_instances(root, plugin):
        res |= _free_of(f, pairs)
    return res


def wiki_binding_error(root: str, plugin: str | None, pairs: connectors.Pairs) -> tuple[str, str] | None:
    """(message, key) when the wiki's bindings name a paired connector under its local name and a cloud name:
    in two instances, or in one (which validation refuses too, but its rules would still be printed); key is
    the instance with the cloud name. None otherwise."""
    insts = [(k, {connectors.server_of(r) for r in connectors.binding_rules(f)})
             for k, f in connectors.tools_instances(root, plugin)]
    for lo, cl in ((lo, cl) for lo, cs in pairs.items() for cl in cs):
        loc = [k for k, s in insts if lo in s]
        for k2 in (k for k, s in insts if cl in s):
            k1 = next((k for k in loc if k != k2), k2 if k2 in loc else None)
            if k1 is None:
                continue
            who = f"instance {k2} names" if k1 == k2 else f"instances {k1}, {k2} name"
            message = (f"{who} one connector under both its local name (mcp__{lo}__…) "
                       f"and its cloud name (mcp__{cl}__…); bind every instance with the local "
                       "names: {wiki} sources settings adds the cloud names "
                       "(the plugin's sources/connectors.md)")
            return message, k2
    return None


def cloud_setup(root: str, plugin: str | None, cloud: bool | None = None) -> tuple[connectors.Pairs, set[str], bool]:
    """(pairs, free_cloud, on) for the wiki's settings rules (reader_rules): on, cloud sessions (cloud; None:
    the wiki's setting); ({}, set(), False) when no binding has an mcp__ rule (the setting unread). Raises
    BindingMixError (wiki_binding_error), on or off."""
    pairs = connectors.wiki_pairs(root, plugin)
    if not pairs:
        return pairs, set(), False
    mix = wiki_binding_error(root, plugin, pairs)
    if mix:
        raise connectors.BindingMixError(*mix)
    on = wiki_settings.cloud(root).on if cloud is None else cloud
    return pairs, free_cloud(root, plugin, pairs), on


def reader_rules(f: str, pairs: connectors.Pairs | None = None, free: Container[str] | None = None,
                 on: bool = True) -> list[str]:
    """An instance's binding as needed_rules lines: allow each bound rule (an MCP tool once, whatever its
    limits), deny each reader_deny rule. With the pair table, each line whose rule has cloud names is followed
    by a line per cloud name: denied for a reader_deny rule, and for a tool bound with a limit unless its
    cloud name is in free (the cloud names bound without a limit; default: this instance's own), since a limit
    holds only under the bound name (docs/adr.md, 17). With cloud sessions off (not on), only the latter
    denies: the guard denies reader_deny rules under every cloud name itself, but has no such deny for a
    limited tool (docs/adr.md, 25)."""
    if pairs and free is None:
        free = _free_of(f, pairs)
    res: list[str] = []
    for it in contract.list_(f, "reader"):
        p = contract.reader_item(it)
        if not p:
            continue
        res.append(f"allow\t{p[1]}\t{p[1]}")
        for cn in connectors.cloud_names(p[1], pairs) if pairs else []:
            lst = "allow" if not p[2] or (free is not None and cn in free) else "deny"
            if on or lst == "deny":
                res.append(f"{lst}\t{cn}\t{cn}")
    for r in filter(None, map(contract.deny_rule, contract.list_(f, "reader_deny"))):
        res.append(f"deny\t{r}\t{r}")
        res.extend(f"deny\t{cn}\t{cn}" for cn in (connectors.cloud_names(r, pairs) if pairs and on else []))
    return res


def allow_rules(f: str, w: str, k: str) -> list[str]:
    """An instance's `reader_allow` cache rules as needed_rules lines (allow), narrowed to wiki w and key k;
    quoted, invalid (reader_errors reports them) and legacy helper items (legacy_allow) skipped."""
    return narrow_rules(["allow\t" + r for r in contract.list_(f, "reader_allow") if validation.cache_allow_ok(r)], w, k)


def type_rules(c: str) -> list[str]:
    """src_type_rules: "allow\t<rule>" / "deny\t<rule>" lines; a well-formed mcp: deny as its Claude rule."""
    allow = contract.list_(c, "read_tools") + contract.list_(c, "bookkeeping_tools")
    fb = [(r, contract.deny_entry(r)) for r in contract.list_(c, "forbidden_tools")]
    deny = [r if isinstance(e, str) or e[0] != contract.MCP else contract.deny_rule(r) for r, e in fb]
    return ["allow\t" + r for r in allow if r.split()] + ["deny\t" + r for r in deny if r and r.split()]


def narrow_rules(lines: Iterable[str], w: str, k: str) -> list[str]:
    """src_narrow_rules: "<list>\t<rule narrowed to wiki w, key k>\t<rule>"."""
    c = "~/.cache/wiki-sources/"
    res: list[str] = []
    for ln in lines:
        fs = ln.split("\t")
        lst, orig = fs[0], (fs[1] if len(fs) > 1 else "")
        r = orig
        m = re.match(r"(Read|Edit)\(", r)
        if m:
            tool, rest = r[:m.end()], r[m.end():]
            if rest == c + "**)":
                r = tool + c + w + "/" + k + "/**)"
            elif rest.startswith(c + "*/*/"):
                r = tool + c + w + "/" + k + "/" + rest[len(c) + 4:]
        res.append(f"{lst}\t{r}\t{orig}")
    return res


class Needed(NamedTuple):
    rules: list[str]
    reader: set[str]  # the lines from a binding that the user's settings may meet too
    aux: set[str]     # the `reader_allow` lines kept


def needed(root: str, plugin: str | None, cloud: bool | None = None) -> Needed:
    """The rules the wiki's instances need, no repeats: their contracts' rules, then the reader bindings of
    access: tools instances (`reader`, `reader_deny`, then `reader_allow`, narrowed). A binding's lines in a
    connector's cloud name aren't in reader: they count only from the wiki's settings. A `reader_allow` line
    whose narrowed rule is already one of the instance's contract rules, or of its earlier `reader_allow`
    lines, is left out: it stays the contract's rule, met only in the wiki's settings. Cloud names as
    cloud_setup and reader_rules give them (off: only a limited tool's denies); a binding written in a cloud
    name counts as one either way. Raises BindingMixError (wiki_binding_error)."""
    w = root.rstrip("/").rsplit("/", 1)[-1] or "/"
    pairs, free, on = cloud_setup(root, plugin, cloud)
    seen, reader, aux = set[str](), set[str](), set[str]()
    res: list[str] = []
    for k, f, c in sourcelib.contracts_of(root, plugin, sourcelib.words(contract.instances(root))):
        tools = contract.field(c, "access") == "tools"
        own = narrow_rules(type_rules(c), w, k)
        extra: list[str] = []
        if tools:
            taken = {fields(ln)[:2] for ln in own}
            for ln in allow_rules(f, w, k):
                if fields(ln)[:2] not in taken:
                    taken.add(fields(ln)[:2])
                    extra.append(ln)
        bound = reader_rules(f, pairs, free, on) + extra if tools else []
        for ln in own + bound:
            if ln not in seen:
                seen.add(ln)
                res.append(ln)
        reader.update(ln for ln in bound if not connectors.is_cloud(fields(ln)[1], pairs))
        aux.update(extra)
    return Needed(res, reader, aux)


def needed_rules(root: str, plugin: str | None, cloud: bool | None = None) -> list[str]:
    """src_needed_rules: needed's rules alone."""
    return needed(root, plugin, cloud).rules


def user_rules() -> list[str]:
    """The permission rules in the user's settings (~/.claude/settings.json), as settings_rules lines; [] when
    the file is missing or not valid JSON. Only reader rules may be met there (docs/adr.md, 11)."""
    have, e = settings_json.settings_rules(sourcelib.read_text(sourcelib.native(contract.raw_home() + "/.claude/settings.json")))
    return have if e is None else []


def rules_check(need: list[str], reader: Container[str], have: list[str],
                user: list[str]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(missing, blocked) for the needed rules: a rule from a reader binding
    (in reader) may be met, or denied, by the user's settings too."""
    own = [ln for ln in need if ln not in reader]
    bound = [ln for ln in need if ln in reader]
    both = have + user
    return (missing_rules(own, have) + missing_rules(bound, both),
            blocked_rules(own, have) + blocked_rules(bound, both))


# The allow rules stale_rules may report: a source script, as contracts' read_tools name it (standard
# */sources/<type>/<script>.sh, local .claude/sources/types/<type>/<script>.sh), a source script run in the call
# form (a Bash or PowerShell rule on `.../wiki.py run <type> <script>`, which the guard's allow makes needless),
# a core helper script as a reader_allow item names it (validation.HELPER_ALLOW), and an MCP tool.
_SOURCE_SCRIPT = re.compile(r"Bash\(bash (\S*/)?sources/(types/)?[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.sh( \*)?\)\Z", re.ASCII)
_CALL_FORM_SCRIPT = re.compile(r"(Bash|PowerShell)\([^()]*wiki\.py'? run [a-z0-9][a-z0-9-]* "
                               r"[A-Za-z0-9_-]+\.(sh|py)( \*)?\)\Z", re.ASCII)


def stale_rules(need: Iterable[str], have: Iterable[str]) -> list[str]:
    """The allow rules in have (settings_rules) for a source script (bash or call form), a core helper script
    (validation.HELPER_ALLOW) or an MCP tool that no needed allow rule (needed_rules) is, in either form: left
    over from a source or a reader that is gone. A server rule (mcp__<server>, mcp__<server>__*) counts as
    used by its tools. Every other rule is never stale. In have's order, no repeats."""
    used: set[str] = set()
    for lst, r, orig in map(fields, need):
        if lst == "allow":
            used.update((r, orig))
    res: list[str] = []
    for r in _by_list(have).get("allow", []):
        if r in used or r in res:
            continue
        if r.startswith("mcp__"):
            base = r[:-1] if r.endswith("__*") else r + "__"
            if any(u.startswith(base) for u in used):
                continue
        elif not (_SOURCE_SCRIPT.match(r) or _CALL_FORM_SCRIPT.match(r) or validation.HELPER_ALLOW.match(r)):
            continue
        res.append(r)
    return res


_PATH_RULE = re.compile(r"(Read|Edit)\((.*)\)\Z", re.DOTALL)


def covers(have: str, need: str) -> bool:
    """A settings rule covers a needed one: the same rule, or the same tool (Read or Edit) on a folder
    <prefix>/** that holds need's path, segment by segment with no wildcards in the prefix."""
    if have == need:
        return True
    h, n = _PATH_RULE.match(have), _PATH_RULE.match(need)
    if not h or not n or h.group(1) != n.group(1) or not h.group(2).endswith("/**"):
        return False
    hs, ns = h.group(2)[:-3].split("/"), n.group(2).split("/")
    return len(hs) < len(ns) and hs == ns[:len(hs)]


def fields(ln: str) -> tuple[str, str, str]:
    """A needed_rules line as (list, rule, as in the contract)."""
    fs = [*ln.split("\t"), "", ""]
    return fs[0], fs[1], fs[2]


def _by_list(have: Iterable[str]) -> dict[str, list[str]]:
    """settings_rules lines ("<list>\t<rule>") as {list: [rule]}."""
    by: dict[str, list[str]] = {}
    for ln in have:
        lst, _, r = ln.partition("\t")
        by.setdefault(lst, []).append(r)
    return by


def missing_rules(need: Iterable[str], have: Iterable[str]) -> list[tuple[str, str]]:
    """The needed rules ("<list>\t<rule>\t<as in the contract>", needed_rules) that no rule of the same list
    in have ("<list>\t<rule>", settings_rules) covers: [(list, rule)]."""
    by = _by_list(have)
    res: list[tuple[str, str]] = []
    for lst, r, orig in map(fields, need):
        hs = by.get(lst, [])
        if lst and not (orig in hs or any(covers(h, r) for h in hs)):
            res.append((lst, r))
    return res


def blocked_rules(need: Iterable[str], have: Iterable[str]) -> list[tuple[str, str]]:
    """The needed allow rules (needed_rules) that a deny rule in have (settings_rules) covers: deny wins over
    allow in Claude Code, so they are refused even when allowed. [(rule, deny rule)]."""
    deny = _by_list(have).get("deny", [])
    res: list[tuple[str, str]] = []
    for lst, r, orig in map(fields, need):
        if lst != "allow":
            continue
        for d in deny:
            # covers(d, r) is true for d == r too; the same narrowed rule
            # can come from two contract forms, hence the repeat check.
            if (d == orig or covers(d, r)) and (r, d) not in res:
                res.append((r, d))
    return res


def recommended_rules(c: str, w: str, k: str) -> list[tuple[str, str]]:
    """Contract c's `recommended_tools` as (needed_rules line, operation):
    allow, narrowed to wiki w and key k; items that don't parse skipped."""
    recs = [p for p in map(contract.recommended_item, contract.list_(c, "recommended_tools")) if p]
    return list(zip(narrow_rules(["allow\t" + p[0] for p in recs], w, k), (p[1] for p in recs), strict=True))


def recommended_missing(root: str, plugin: str | None, have: list[str] | None, text: str = "",
                        user: list[str] | None = None) -> list[tuple[str, str, str, bool]]:
    """(key, type, rule as in the contract, bound) for each recommended rule (`recommended_tools`) of an
    instance that no allow rule in have (settings_rules; None for invalid JSON: quoted in text counts) or in
    user (the user's settings, as for binding rules) covers, nor one of its reader_allow items; bound: the
    instance binds the operation it serves."""
    w = root.rstrip("/").rsplit("/", 1)[-1] or "/"
    res: list[tuple[str, str, str, bool]] = []
    for k, f, c in sourcelib.contracts_of(root, plugin, sourcelib.words(contract.instances(root))):
        own = [fields(ln)[1] for ln in allow_rules(f, w, k)]
        ops = {p[0] for p in map(contract.reader_entry, contract.list_(f, "reader")) if isinstance(p, tuple)}
        for ln, op in recommended_rules(c, w, k):
            _, r, orig = fields(ln)
            met = (not missing_rules([ln], have) if have is not None
                   else f'"{r}"' in text or f'"{orig}"' in text)
            if not (met or not missing_rules([ln], user or []) or any(covers(a, r) for a in own)):
                res.append((k, contract.field(f, "type"), orig, op in ops))
    return res


def recommended_text(k: str, t: str, rule: str) -> str:
    """What wiki-check and check-settings say for a recommended_missing item."""
    return (f"`{k}`: without the cache rule a download whose path needs a path file prompts, and "
            "an unattended run is denied it; rebind with "
            f"`/wiki:bind-reader {k}` (its `reader_allow` item: `{rule}`), or add the "
            f"settings line `{{wiki}} sources settings {t} --key {k}` prints")


def settings_check(root: str, plugin: str | None, sf: str) -> tuple[
        list[tuple[str, str]], list[tuple[str, str]], list[tuple[str, str, str, bool]]]:
    """(missing, blocked, recommended) for the wiki and its settings file sf, from one read: missing_rules
    (src_missing_rules; all needed rules when sf doesn't exist; for a settings.json that isn't valid JSON,
    reported elsewhere, a rule counts if it is quoted in it), blocked_rules ([] when sf is missing or invalid)
    and recommended_missing (never a failure)."""
    need, reader, _ = needed(root, plugin)
    user = user_rules()
    if not os.path.isfile(sf):
        return rules_check(need, reader, [], user)[0], [], recommended_missing(root, plugin, [], user=user)
    with open(sf, "rb") as fh:
        text = fh.read().decode("utf-8", errors="surrogateescape")
    have, e = settings_json.settings_rules(text)
    if e is None:
        return (*rules_check(need, reader, have, user), recommended_missing(root, plugin, have, user=user))
    missing: list[tuple[str, str]] = []
    for ln in need:
        lst, r, orig = fields(ln)
        if not lst or f'"{r}"' in text or f'"{orig}"' in text:
            continue
        if ln in reader and f"{lst}\t{r}" in user:
            continue
        missing.append((lst, r))
    return missing, [], recommended_missing(root, plugin, None, text, user)
