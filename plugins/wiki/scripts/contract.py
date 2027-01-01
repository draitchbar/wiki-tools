"""contract.py: read source-type contracts and source instances.

What the guard and the commands read (speed plan, step 2b): has_fm,
field, list_, values, contract, instances, expand, is_abs, has_dots. They
began as the Python side of the bash source library's functions, with
the same rules, results and messages; that library went in step K, and
what its readers printed for the edge cases is kept in tests/fixtures/contract/.

The frontmatter of SOURCE.md and instance files is flat `key: value` lines
and `- item` lists, between a first line `---` and the next `---`. Files
are read as UTF-8 with surrogateescape, so any byte survives a round trip,
and one CR is stripped from each line end, as the bash library's awk did.
Whitespace around values and before list items is any Unicode whitespace:
the hooks run in the user's locale, where sed (and gawk in Git Bash) match
e.g. U+2003 with [[:space:]], so a root written "/home/u/Scans<U+2003>" is
still /home/u/Scans. Python's set is a little larger than glibc's (it has
U+00A0), which only makes the guard stricter. The `---` fences take ASCII
whitespace only, as mawk does.

sections splits a contract into `top` (the frontmatter and the body before
the first `## ` heading) and its `## <name>` sections, headings inside
fenced code not counted, for `sources contract --section` (issue #228);
the guard never calls it.

Imported by the Python hooks. Also a small command line for the tests:

  contract.py [--plugin DIR] field FILE KEY
  contract.py [--plugin DIR] list FILE KEY
  contract.py [--plugin DIR] values FILE KEY
  contract.py [--plugin DIR] has-fm FILE          exit 0 or 1
  contract.py [--plugin DIR] contract ROOT TYPE   path, or message and exit 1
  contract.py [--plugin DIR] instances ROOT
  contract.py [--plugin DIR] expand|is-abs|has-dots PATH
  contract.py [--plugin DIR] parity FILE KEY...   has-fm and values per key

Output matches what the bash functions printed, byte for byte. --plugin
names the plugin folder (default: this script's).
"""

from __future__ import annotations  # noqa: I001  # the guard's modules get no style-only change (docs/adr.md, 16)

import os
import re
import sys


PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")

NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*", re.ASCII)
_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_KEY_LINE = re.compile(r"[A-Za-z_]+:", re.ASCII)
_ITEM = re.compile(r"\s+-\s*")
_FIELD_KEY = re.compile(r"[a-z_]+", re.ASCII)
_DRIVE = re.compile(r"[A-Za-z]:[/\\]")
_SECTION = re.compile(r"## +(\S.*?)\s*")
_CODE_FENCE = re.compile(r" {0,3}(```|~~~)")  # as readers._FENCE


class ContractError(Exception):
    """A type that can't be resolved; str(e) is the message (as the bash library's was)."""


_cache: dict[str, list[str]] = {}


def read_lines(path: str) -> list[str]:
    """The file's lines, one CR stripped from each; [] if unreadable."""
    got = _cache.get(path)
    if got is None:
        try:
            with open(path, "rb") as f:
                text = f.read().decode("utf-8", errors="surrogateescape")
        except OSError:
            text = ""
        got = text.split("\n")
        if got[-1] == "":
            got.pop()
        got = [ln[:-1] if ln.endswith("\r") else ln for ln in got]  # noqa: FURB188  # no style-only change here (docs/adr.md, 16)
        _cache[path] = got
    return got


def fm(path: str) -> list[str]:
    """The frontmatter lines (src_fm): [] without an opening `---`; to EOF
    without a closing one."""
    lines = read_lines(path)
    if not lines or not _FENCE.fullmatch(lines[0]):
        return []
    out: list[str] = []
    for ln in lines[1:]:
        if _FENCE.fullmatch(ln):
            break
        out.append(ln)
    return out


def has_fm(path: str) -> bool:
    """True if the file opens and closes a frontmatter block (src_has_fm)."""
    lines = read_lines(path)
    if not lines or not _FENCE.fullmatch(lines[0]):
        return False
    return any(_FENCE.fullmatch(ln) for ln in lines[1:])


def sections(path: str) -> list[tuple[str, list[str]]]:
    """The file's parts as (name, lines): first ("top", the frontmatter with
    its fences and the body before the first section heading), then one per
    `## <name>` heading outside fenced code, from it to the next. Joined
    with newlines, the parts' lines are the file's lines again."""
    lines = read_lines(path)
    start = len(fm(path)) + 2 if has_fm(path) else 0
    parts: list[tuple[str, list[str]]] = [("top", lines[:start])]
    fence = False
    for ln in lines[start:]:
        m = None if fence else _SECTION.fullmatch(ln)
        if _CODE_FENCE.match(ln):
            fence = not fence
        if m:
            parts.append((m.group(1), [ln]))
        else:
            parts[-1][1].append(ln)
    return parts


def section_names(path: str) -> list[str]:
    """The distinct part names of sections(path), in order, `top` first."""
    return list(dict.fromkeys(n for n, _ in sections(path)))


def field(path: str, key: str, default: str = "") -> str:
    """A scalar value (src_field); `default` when the key is absent.
    Raises ValueError for a key that isn't [a-z_]+, where bash returns 1."""
    v = _field(path, key)
    return default if v is None else v


def _field(path: str, key: str) -> str | None:
    """field(), None when the key is absent."""
    if not _FIELD_KEY.fullmatch(key):
        raise ValueError("bad key %r" % key)
    pre = key + ":"
    for ln in fm(path):
        if ln.startswith(pre):
            return ln[len(pre):].strip()
    return None


def list_(path: str, key: str) -> list[str]:
    """The `- item` lines under KEY (src_list), empty items dropped."""
    out: list[str] = []
    cur: str | None = None
    for ln in fm(path):
        m = _KEY_LINE.match(ln)
        if m:
            cur = m.group(0)[:-1]
            continue
        if cur == key:
            m = _ITEM.match(ln)
            if m:
                s = ln[m.end():].rstrip()
                if s:
                    out.append(s)
    return out


def values(path: str, key: str) -> list[str]:
    """A scalar value as a one-item list, or else the list items (src_values)."""
    v = field(path, key) if _FIELD_KEY.fullmatch(key) else ""
    return [v] if v else list_(path, key)


def instance_dir(root: str) -> str:
    return root + "/.claude/sources/instances"


def bytes_key(s: str) -> bytes:
    return s.encode("utf-8", errors="surrogateescape")


def instances(root: str) -> list[str]:
    """The instance keys of a wiki, sorted as LC_ALL=C sort (src_instances)."""
    d = instance_dir(root)
    try:
        entries = os.listdir(d)
    except OSError:
        return []
    keys = [e[:-3] for e in entries
            if e.endswith(".md") and not e.startswith(".") and os.path.isfile(d + "/" + e)]
    return sorted(keys, key=bytes_key)


def contract(root: str, t: str, plugin: str | None = None) -> str:
    """Path of the type's SOURCE.md (src_contract). A local type may not
    shadow a standard one. Raises ContractError with bash's message."""
    plugin = PLUGIN if plugin is None else plugin
    if not NAME_RE.fullmatch(t):
        raise ContractError("invalid source type name '%s'" % t)
    std = "%s/sources/%s/SOURCE.md" % (plugin, t)
    loc = "%s/.claude/sources/types/%s/SOURCE.md" % (root, t)
    s, lc = os.path.isfile(std), os.path.isfile(loc)
    if s and lc:
        raise ContractError(
            "local type '%s' (%s) shadows the standard type of the same name. If the standard "
            "type replaces it, in a terminal outside Claude: 1) delete the folder "
            ".claude/sources/types/%s/; 2) right after, install each instance of type %s "
            "rewritten to the standard contract's parameters and state ({wiki} sources "
            "contract %s shows it); 3) add any new state lines to raw/sync-log.md. Otherwise rename the "
            "local type" % (t, loc, t, t, t))
    if s:
        return std
    if lc:
        return loc
    raise ContractError("unknown source type '%s' (looked in %s and %s)" % (t, std, loc))


def raw_home() -> str:
    h = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    return h.replace("\\", "/")


def expand(p: str) -> str:
    """"~/x" -> "$HOME/x"; backslashes -> slashes; repeated slashes folded;
    no trailing "/" (src_expand). HOME, else USERPROFILE, with slashes."""
    p = p.replace("\\", "/")
    if p.startswith("~/"):
        p = raw_home() + "/" + p[2:]
    p = re.sub("/+", "/", p)
    if len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def is_abs(p: str) -> bool:
    """"/x", "~/x" or "C:/x" (src_is_abs)."""
    return p.startswith("/") or p.startswith("~/") or bool(_DRIVE.match(p))  # noqa: PIE810  # no style-only change here (docs/adr.md, 16)


def has_dots(p: str) -> bool:
    """True if a path segment is "." or ".." (src_has_dots)."""
    s = "/" + p.replace("\\", "/") + "/"
    return "/./" in s or "/../" in s


# Reader bindings (docs/adr.md, 11). A tool-neutral contract (access: tools)
# lists its operations as `<name> (required|recommended|optional)`; an
# instance binds them in `reader:` items `<operation>: <tool>`, several items
# for one operation being alternatives in binding order. The tool is an MCP
# tool name or `mcp:<server>/<tool>` (canonical rule mcp__<server>__<tool>),
# optionally with one `<field>=<value>` limit on its input (a dispatcher's
# operation name) and then, on an mcp: item, the marker ` @copilot` (Copilot
# only: no Claude rule); or a Bash(...) or PowerShell(...) permission rule.
# Another `<word>:` form or `@<word>` marker needs a newer wiki plugin:
# valid, never used. `reader_deny:` lists MCP tools, mcp: items
# (@copilot or not) and shell rules, without limits, for the reader's write
# tools; there a form it doesn't know is an error.

_OPERATION = re.compile(r"([a-z][a-z0-9 ]*[a-z0-9]) \((required|recommended|optional)\)\Z", re.ASCII)
_READER_OP = re.compile(r"[a-z][a-z0-9 ]*[a-z0-9]\Z", re.ASCII)
_MCP_TOOL = re.compile(r"mcp__[A-Za-z0-9_-]+\Z", re.ASCII)
_LIMIT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=([A-Za-z0-9_.:/-]+)\Z", re.ASCII)
SHELL_RULE = re.compile(r"(Bash|PowerShell)\(\S.*\)\Z", re.S)  # noqa: FURB167  # no style-only change here (docs/adr.md, 16)
MCP_NAME = re.compile(r"mcp__[A-Za-z0-9_-]+", re.ASCII)
# A row of sources/copilot-reads.md (guard.copilot_reads, sourcelib.copilot_reads):
# server, tools, an optional connector prefix before <hex>-.
READS_ROW = re.compile(r"server=([a-z0-9]+(?:[_-][a-z0-9]+)*) tools=([a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*)"
                       r"(?: connector=((?:[a-z0-9]+-)+)<hex>-)?", re.ASCII)


def operation(item: str) -> tuple[str, str] | None:
    """A contract `operations` item as (name, level), or None."""
    m = _OPERATION.fullmatch(item.strip())
    return (m.group(1), m.group(2)) if m else None


def rule_ok(r: str) -> bool:
    """A reader rule without a limit: an MCP tool name or a Bash(...) or
    PowerShell(...) rule."""
    return bool(_MCP_TOOL.match(r) or SHELL_RULE.match(r))


# A tool-neutral contract's `recommended_tools:` items, `<rule> (<operation>)`:
# a rule that spares a prompt for the operation it serves, never one that
# protects; an instance's binding takes it up as a `reader_allow` item.
_RECOMMENDED = re.compile(r"(\S+\)) \(([a-z][a-z0-9 ]*[a-z0-9])\)\Z", re.ASCII)


def recommended_item(item: str) -> tuple[str, str] | None:
    """A `recommended_tools` item as (rule, operation), or None."""
    m = _RECOMMENDED.fullmatch(item.strip())
    return (m.group(1), m.group(2)) if m else None


RULE, MCP, NEWER = "rule", "mcp", "newer"
MARKERS = ("copilot",)
# mcp:<server>/<tool>: no '__' in the server nor '_' at its end, so the
# canonical rule splits back at its first '__' (as the guard splits it).
_MCP_ITEM = re.compile(r"mcp:((?:[A-Za-z0-9-]|_(?![_/]))+)/([A-Za-z0-9_-]+)\Z", re.ASCII)
_MCP_ANY = re.compile(r"mcp:([A-Za-z0-9_-]+)/([A-Za-z0-9_-]+)", re.ASCII)
_FORM = re.compile(r"[a-z][a-z0-9-]*:", re.ASCII)
_MARK = re.compile(r"\s+@([A-Za-z0-9_-]+)\Z", re.ASCII)
_BAD_ITEM = ("reader item '%s' must be '<operation>: <tool or rule>' (an MCP tool or mcp:<server>/<tool>, "
             "optionally with one <field>=<value> limit, or a Bash(...) or PowerShell(...) rule)")
_BAD_MCP = ("reader item '%s': mcp:<server>/<tool> takes letters, digits, '_' and '-', no '__' in the server "
            "and no '_' at its end")
_BAD_MARK = "reader item '%s': @copilot marks an mcp:<server>/<tool> item only"
_BAD_DENY = ("reader_deny item '%s' must be an MCP tool, mcp:<server>/<tool> (optionally @copilot) or a "
             "Bash(...) or PowerShell(...) rule")


def mcp_rule(server: str, tool: str) -> str:
    """The canonical rule of mcp:<server>/<tool>."""
    return "mcp__%s__%s" % (server, tool)


def copilot_name(rule: str) -> str | None:
    """An MCP tool's Copilot name <server>-<tool>, split at the first '__'
    after mcp__; None if the rule names no server and tool."""
    server, _, tool = rule[len("mcp__"):].partition("__") if rule.startswith("mcp__") else ("", "", "")
    return "%s-%s" % (server, tool) if server and tool else None


def mcp_names(text: str) -> list[str]:
    """The MCP tools text names: its mcp__ names, then its
    mcp:<server>/<tool> items as canonical rules."""
    return MCP_NAME.findall(text) + [mcp_rule(*m) for m in _MCP_ANY.findall(text)]


def _limited(op: str, kind: str, tool: str, limit: str, mark: str) -> tuple[str, str, str, str, str, str] | None:
    if not limit:
        return (op, kind, tool, "", "", mark)
    m = _LIMIT.match(limit.strip())
    return (op, kind, tool, m.group(1), m.group(2), mark) if m else None


def reader_entry(item: str) -> tuple[str, str, str, str, str, str] | str:  # noqa: PLR0911  # docs/adr.md, 22
    """A `reader` item as (operation, kind, tool, limit field, limit value,
    marker): the tool canonical for an mcp: item, the whole rest for a
    NEWER one; or what is wrong with the item."""
    op, sep, rest = item.partition(": ")
    rest = rest.strip()
    if not sep or not _READER_OP.match(op):
        return _BAD_ITEM % item
    if SHELL_RULE.match(rest):
        return (op, RULE, rest, "", "", "")
    m = _MARK.search(rest)
    body, mark = (rest[:m.start()], m.group(1)) if m else (rest, "")
    form = _FORM.match(body)
    word = form.group(0)[:-1] if form else ""
    if (mark and mark not in MARKERS) or word not in ("", "mcp"):
        return (op, NEWER, rest, "", "", "")
    if mark and word != "mcp":
        return _BAD_MARK % item
    tool, _, limit = body.partition(" ")
    if word == "mcp":
        t = _MCP_ITEM.match(tool)
        if not t:
            return _BAD_MCP % item
        return _limited(op, MCP, mcp_rule(t.group(1), t.group(2)), limit, mark) or _BAD_ITEM % item
    return (_limited(op, RULE, tool, limit, "") if _MCP_TOOL.match(tool) else None) or _BAD_ITEM % item


def reader_item(item: str) -> tuple[str, str, str, str] | None:
    """A `reader` item's Claude rule as (operation, rule, limit field, limit
    value), the limit ("", "") when there is none; None if the item doesn't
    parse or gives no Claude rule (@copilot or a newer form)."""
    e = reader_entry(item)
    if isinstance(e, str) or e[1] not in (RULE, MCP) or e[5]:
        return None
    return (e[0], e[2], e[3], e[4])


def deny_entry(rule: str) -> tuple[str, str, str] | str:
    """A `reader_deny` item as (kind, canonical rule, marker), or what is
    wrong with it."""
    if rule_ok(rule):
        return (RULE, rule, "")
    m = _MARK.search(rule)
    body, mark = (rule[:m.start()], m.group(1)) if m else (rule, "")
    t = _MCP_ITEM.match(body)
    if t and (not mark or mark in MARKERS):
        return (MCP, mcp_rule(t.group(1), t.group(2)), mark)
    return _BAD_DENY % rule


def deny_rule(rule: str) -> str | None:
    """A `reader_deny` item's Claude rule; None for an @copilot item or one
    that doesn't parse."""
    e = deny_entry(rule)
    return None if isinstance(e, str) or e[2] else e[1]


def is_form(rule: str) -> bool:
    """True if rule starts with a `<word>:` form or ends with an `@<word>`
    marker (a form newer than a plain rule)."""
    return bool(_FORM.match(rule) or _MARK.search(rule))


# `limited_tools:` in a contract of any access type (docs/adr.md, 33): an MCP
# tool and the values its inputs must have when the session calls it,
# `mcp__<server>__<tool> <input>=<value> [<input>=<value>...]`. A value is a
# literal or `{<parameter>}`, the instance's; `<input>/<input>={<parameter>}`
# splits the parameter at its one "/" over the two inputs. Each instance of
# the type gives the entry its own values; the guard refuses any other call.

_LIMITED_PAIR = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(?:/([A-Za-z_][A-Za-z0-9_]*))?="
                           r"(?:\{([a-z_]+)\}|([A-Za-z0-9_.:-]+))\Z", re.ASCII)
_BAD_LIMITED = ("limited_tools item '%s' must be 'mcp__<server>__<tool> <input>=<value> [<input>=<value>...]' "
                "(a value a literal of letters, digits and '_ . : -', or {<parameter>}; "
                "<input>/<input>={<parameter>} for a parameter split at its one '/'; no input twice)")


def limited_items(path: str) -> list[str]:
    """The `limited_tools` items: a value on the key's own line is an item
    too, then the list's."""
    pre = "limited_tools:"
    return [s for s in (ln[len(pre):].strip() for ln in fm(path) if ln.startswith(pre)) if s] + list_(path, "limited_tools")


def limited_entry(item: str) -> tuple[str, list[tuple[str, str, str, str]]] | str:
    """A `limited_tools` item as (tool, its pairs), a pair (input, second
    input or "", parameter or "", literal or ""); or what is wrong with
    the item."""
    tool, *rest = item.split(" ")
    pairs = [(m.group(1), m.group(2) or "", m.group(3) or "", m.group(4) or "")
             for m in map(_LIMITED_PAIR.fullmatch, rest) if m and not (m.group(2) and m.group(4))]
    inputs = [n for a, b, _, _ in pairs for n in (a, b) if n]
    if (not _MCP_TOOL.match(tool) or not copilot_name(tool) or not rest or len(pairs) != len(rest)
            or len(set(inputs)) != len(inputs)):
        return _BAD_LIMITED % item
    return (tool, pairs)


def limited_pairs(pairs: list[tuple[str, str, str, str]], f: str) -> list[tuple[str, str, bool]] | str:
    """limited_entry's pairs for instance file f as (input, value, True for
    a parameter's value); or what is wrong with f's parameter, which must
    have exactly one value, on its line or as a one-item list (values)."""
    out: list[tuple[str, str, bool]] = []
    for a, b, param, literal in pairs:
        if not param:
            out.append((a, literal, False))
            continue
        vs = values(f, param)
        if len(vs) != 1:
            return "limited_tools needs the parameter '%s' with exactly one value; it has %d" % (param, len(vs))
        inputs = (a, b) if b else (a,)
        parts = vs[0].split("/") if b else vs
        if len(parts) != len(inputs) or not all(parts):
            return "limited_tools needs the parameter '%s' as <%s>/<%s>, with one '/': '%s' isn't" % (param, a, b, vs[0])
        out += [(n, p, True) for n, p in zip(inputs, parts, strict=True)]
    return out


# Command line: --plugin for every command that takes it, the rest for the tests.

def plugin_arg(argv: list[str]) -> tuple[str | None, list[str]]:
    """A command's arguments without a leading `--plugin DIR`: DIR as given,
    None without one (the caller's default is PLUGIN), and the rest."""
    if argv[:1] == ["--plugin"] and len(argv) > 1:
        return argv[1], argv[2:]
    return None, argv


def _out(lines: list[str]) -> None:
    for s in lines:
        sys.stdout.buffer.write(s.encode("utf-8", errors="surrogateescape") + b"\n")


def _cli(argv: list[str]) -> int:  # noqa: C901, PLR0911, PLR0912  # docs/adr.md, 22
    plugin, argv = plugin_arg(argv)
    op, args = (argv[0], argv[1:]) if argv else ("", [])
    if op == "field" and len(args) == 2:
        if not _FIELD_KEY.fullmatch(args[1]):
            return 1
        v = _field(args[0], args[1])
        _out([] if v is None else [v])
    elif op == "list" and len(args) == 2:
        _out(list_(args[0], args[1]))
    elif op == "values" and len(args) == 2:
        _out(values(args[0], args[1]))
    elif op == "has-fm" and len(args) == 1:
        return 0 if has_fm(args[0]) else 1
    elif op == "contract" and len(args) == 2:
        try:
            _out([contract(args[0], args[1], plugin)])
        except ContractError as e:
            sys.stderr.buffer.write(str(e).encode("utf-8", errors="surrogateescape") + b"\n")
            return 1
    elif op == "instances" and len(args) == 1:
        _out(instances(args[0]))
    elif op == "expand" and len(args) == 1:
        sys.stdout.buffer.write(expand(args[0]).encode("utf-8", errors="surrogateescape"))
    elif op == "is-abs" and len(args) == 1:
        return 0 if is_abs(args[0]) else 1
    elif op == "has-dots" and len(args) == 1:
        return 0 if has_dots(args[0]) else 1
    elif op == "parity" and args:
        out: list[str] = ["has_fm %d" % (0 if has_fm(args[0]) else 1)]
        for k in args[1:]:
            out.append("-- " + k)
            out.extend(values(args[0], k))
        _out(out)
    else:
        sys.stderr.write("usage: see the docstring of contract.py\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
