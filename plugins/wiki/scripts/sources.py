"""sources.py: read-only view of a wiki's sources for the wiki skills.

The body of sources.sh, which is its launcher (docs/adr.md, 4). Same operations, arguments, output
byte for byte, messages (`sources: ...`) and exit codes as the bash version
(checked by a dual run and real use on both machines, then deleted; the
dual run's edge cases are kept in tests/fixtures/sources/edge.out):

  sources.py [--plugin DIR] list
  sources.py [--plugin DIR] show <key>
  sources.py [--plugin DIR] due
  sources.py [--plugin DIR] catalog
  sources.py [--plugin DIR] contract <type>
  sources.py [--plugin DIR] settings [<type>... [--key <key>]]
  sources.py [--plugin DIR] check-settings
  sources.py [--plugin DIR] reader-check <key> [--reader <name>]

--plugin is the plugin folder as bash spells it (the launcher passes it):
messages and filled-in contracts use that spelling, files are opened
through its native form (sourcelib.native). Run it from inside a wiki.
`show` also says whether this session is local or cloud
(CLAUDE_CODE_REMOTE) and lists a reader binding's tools with their cloud
names (sources/connectors.md; docs/adr.md, 17); in a cloud session, an
instance whose cloud-name rules the wiki's settings lack gets a Check
needed line (`due` skips it), so it can't run with its writes undenied.
An instance bound without the reader plugin its contract requires
(`reader_plugin: required`) gets a Check needed line too (`due` skips
it). An instance that names its reader plugin (`reader_plugin`) has it
checked at every use, by one function shared by `reader-check`, `show` and
`due` (_reader_fit): the plugin is found by name beside this plugin's own
folder (contract.PLUGIN: a clone's <top>/plugins/<name>, or a plugin
cache's <marketplace>/<name>/<version>), its manifest (READER.md,
.claude-plugin/plugin.json) must fit the instance and its contract
(`reader_interface`), and in a cloud session with CLAUDE_CODE_PLUGIN_DIRS
set its folder must be loaded. `show` refuses after its usual output, `due`
skips the instance. Writes nothing. Exit 1: a refusal
or a problem (as the bash version); exit 3: an internal error.

Known differences from bash, accepted in the plan: names and types are
split into words on space, tab and newline but never glob-expanded; type,
key and catalog order is C order; a key is matched literally in
raw/sync-log.md (sed took it as a regex).
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sys

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract  # noqa: E402
import sourcelib  # noqa: E402
import sync_status  # noqa: E402
from sourcelib import err, git, out  # noqa: E402

# Names for the annotations only (never evaluated): nothing to import at run time.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

USAGE = ("usage: sources.sh <list|show <key>|due|catalog|contract <type>|"
         "settings [<type>... [--key <key>]]|check-settings|reader-check <key> [--reader <name>]>")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_MANUAL = re.compile(r"last_checked_([A-Za-z0-9_-]*):", re.ASCII)


class Die(Exception):
    """sources.sh's die: message on stderr, exit 1."""


def raw(b: bytes) -> None:
    """Bytes to stdout as they are (file contents)."""
    sys.stdout.buffer.write(b)


def name_ok(s: str) -> bool:
    """`printf '%s' "$s" | grep -Eq "$SRC_NAME_RE"`: any line matches."""
    return any(contract.NAME_RE.fullmatch(ln) for ln in s.split("\n"))


def basename(p: str) -> str:
    return p.rstrip("/").rsplit("/", 1)[-1]


def platform() -> str:
    """src_platform."""
    p = sys.platform
    if p.startswith("linux"):
        return "linux"
    if p in ("win32", "cygwin", "msys"):
        return "windows"
    if p == "darwin":
        return "macos"
    import platform as pf
    return pf.system().lower()


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


class Wiki:
    def __init__(self, plugin: str) -> None:
        self.plugin = plugin                # native
        self.plugin_shown = sourcelib.show(plugin)
        top = sourcelib.toplevel(None)
        if not top:
            raise Die("not inside a git repo; run from a wiki.")
        self.root = top
        self.plat = platform()
        self.log = self.root + "/raw/sync-log.md"
        self.idir = contract.instance_dir(self.root)

    def state_of(self, k: str) -> str:
        """The last_checked value in raw/sync-log.md."""
        if not os.path.isfile(self.log):
            return "no sync-log"
        pre = re.compile(r"last_checked_" + re.escape(k) + r":\s*")
        for ln in read_bytes(self.log).decode("utf-8", errors="surrogateescape").split("\n"):
            m = pre.match(ln)
            if m:
                v = ln[m.end():].replace("\r", "")
                return v or "no last_checked_%s line" % k
        return "no last_checked_%s line" % k

    def contract(self, t: str) -> str:
        return contract.contract(self.root, t, self.plugin)

    def platform_ok(self, c: str) -> bool:
        return self.plat in contract.list_(c, "platforms")

    def print_contract(self, c: str) -> None:
        """The contract with ${CLAUDE_PLUGIN_ROOT} filled in, CRs dropped."""
        b = read_bytes(c).replace(b"\r", b"")
        raw(b.replace(b"${CLAUDE_PLUGIN_ROOT}",
                      self.plugin_shown.encode("utf-8", errors="surrogateescape")))

    def manual_keys(self) -> list[str]:
        """src_manual_keys."""
        if not os.path.isfile(self.log):
            return []
        keys: set[str] = set()
        for ln in read_bytes(self.log).decode("utf-8", errors="surrogateescape").split("\n"):
            m = _MANUAL.match(ln)
            if m:
                keys.add(m.group(1))
        return [k for k in sorted(keys, key=contract._bytes_key)
                if k != "raw" and not os.path.isfile("%s/%s.md" % (self.idir, k))]

    def catalog(self) -> list[tuple[str, str, str]]:
        """src_catalog: (type, standard|local, title)."""
        res: list[tuple[str, str, str]] = []
        for base, kind in ((self.plugin + "/sources", "standard"),
                           (self.root + "/.claude/sources/types", "local")):
            try:
                names = os.listdir(base)
            except OSError:
                continue
            for t in sorted((n for n in names if not n.startswith(".")), key=contract._bytes_key):
                f = "%s/%s/SOURCE.md" % (base, t)
                if os.path.isfile(f):
                    res.append((t, kind, contract.field(f, "title")))
        return res


# The operations.

def op_list(w: Wiki, args: list[str]) -> int:
    if len(args) != 0:
        raise Die("usage: sources.sh list")
    out("Sources of %s (platform: %s):" % (basename(w.root), w.plat))
    out("- raw: built in (raw/), last checked: %s" % w.state_of("raw"))
    for k in sourcelib.words(contract.instances(w.root)):
        t = contract.field("%s/%s.md" % (w.idir, k), "type")
        try:
            c = w.contract(t)
        except contract.ContractError:
            out("- %s: type %s: UNKNOWN TYPE" % (k, t or "?"))
            continue
        kind = "standard" if c.startswith(w.plugin + "/") else "local"
        valid, _ = sourcelib.quietly(sourcelib.validate_instance, w.root, k, w.plugin)
        ok = "valid" if valid else "INVALID (run: sources.sh show %s)" % k
        p = "yes" if w.platform_ok(c) else "no (only %s)" % ",".join(contract.list_(c, "platforms"))
        m = ""
        if contract.field(c, "mode") == "research":
            m = ', research (/wiki:research %s "<question>"; not ingested)' % k
        out("- %s: type %s (%s)%s, %s, available here: %s, last checked: %s"
            % (k, t, kind, m, ok, p, w.state_of(k)))
    for k in sourcelib.words(w.manual_keys()):
        out("- %s: manual key (no source file; enters via raw/ or user statements; "
            "/wiki:ingest cannot read it), last checked: %s" % (k, w.state_of(k)))
    return 0


def unbound(c: str, f: str) -> bool:
    """A tool-neutral type (access: tools, contract c) is read only through
    the instance's reader binding; True when instance file f has none."""
    return contract.field(c, "access") == "tools" and not contract.list_(f, "reader")


def without_plugin(c: str, f: str) -> bool:
    """A type whose contract c requires a reader plugin (`reader_plugin:
    required`): True when instance file f is bound (a `reader` list) but
    names none. Not invalid: show prints a Check needed line and due
    skips it."""
    return (contract.field(c, "reader_plugin") == "required" and bool(contract.list_(f, "reader"))
            and not sourcelib.reader_plugin(f))


def check_needed(w: Wiki, k: str, f: str) -> str | None:
    """The instance file changed since the last ingest (a new root or
    label): its parameters haven't met reality yet. The message, or None."""
    last = w.state_of(k)
    if not _DATE.fullmatch(last):
        return None
    rel = f[len(w.root) + 1:] if f.startswith(w.root + "/") else f
    _, st = git(w.root, "status", "--porcelain", "--", rel)
    if st.rstrip("\n"):
        return "Check needed: the instance file has uncommitted changes since the last ingest (%s)." % last
    # Exact commit times: the instance file vs the last ingest commit, the
    # later of the last commit that added a history row of this key (every
    # ingest adds one; a second ingest on one day leaves the last_checked
    # line as it is) and the last that changed its last_checked line (a log
    # with other rows); by date if neither was ever committed. The patterns
    # read the same as basic and as extended regex ([|], no {n}), and a key
    # ([a-z0-9-]) needs no escaping; the cell borders keep other keys out.
    _, changed = git(w.root, "log", "-1", "--format=%ct %cs", "--", rel)
    changed = changed.rstrip("\n")
    if not changed:
        return None
    ct, _, cs = changed.partition(" ")
    day = "-".join("[0-9]" * n for n in (4, 2, 2))
    stamped: list[str] = []
    for pat in ("^[|] *%s *[|] *%s *[|]" % (day, k), "^last_checked_%s:" % k):
        _, o = git(w.root, "log", "-1", "--format=%ct", "-G" + pat, "--", "raw/sync-log.md")
        if o.rstrip("\n"):
            stamped.append(o.rstrip("\n"))
    if stamped:
        try:
            need = not int(ct) <= max(int(t) for t in stamped)
        except ValueError:
            need = True
    else:
        need = not cs < last
    if need:
        return "Check needed: the instance file changed (%s) since the last ingest (%s)." % (cs, last)
    return None


def remote() -> bool:
    """A Claude Code cloud session (docs/adr.md, 17)."""
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"


CLOUD_MISSING = "cloud rules missing from .claude/settings.json"


def cloud_blocked(w: Wiki, c: str, f: str) -> str | None:
    """In a cloud session, a bound access: tools instance whose cloud-name
    rules the wiki's own settings lack runs with its write tools undenied
    there: the Check needed line that stops it, or None. Fails closed: a
    wiki whose bindings mix the names is blocked too."""
    if not remote() or contract.field(c, "access") != "tools" or not contract.list_(f, "reader"):
        return None
    try:
        miss = sourcelib.cloud_missing(w.root, w.plugin, f)
    except sourcelib.BindingMixError as e:
        return "Check needed: %s (%s)." % (CLOUD_MISSING, e)
    if not miss:
        return None
    return ("Check needed: %s:%s; run sources.sh settings in a local session, paste the lines and commit "
            ".claude/settings.json; this source can't run in a cloud session until then."
            % (CLOUD_MISSING, "".join(' "%s"' % r for _, r in miss)))


def reader_names(w: Wiki, f: str) -> None:
    """Each `reader` item with its tool's cloud name (docs/adr.md, 17): how
    Check picks the name to use."""
    out("Reader tools and their cloud names (the plugin's sources/connectors.md):")
    has_mcp = any(r.startswith("mcp__") for r in sourcelib.binding_rules(f))
    pairs = sourcelib.connector_pairs(w.plugin) if has_mcp else {}
    free = sourcelib.free_cloud(w.root, w.plugin, pairs) if pairs else set()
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
        out("- %s; cloud: %s" % (it, where))


def valid_instance(w: Wiki, k: str) -> str:
    """Instance k's file, refused (Die) unless the key, the file and its
    validation are good."""
    if not name_ok(k):
        raise Die("invalid key '%s'" % k)
    f = "%s/%s.md" % (w.idir, k)
    if not os.path.isfile(f):
        raise Die("no source '%s' in this wiki (no %s). Known: raw %s. Add one with /wiki:add-source."
                  % (k, f, " ".join(contract.instances(w.root))))
    valid, errs = sourcelib.quietly(sourcelib.validate_instance, w.root, k, w.plugin)
    if not valid:
        raise Die("source '%s' doesn't validate:\n%s" % (k, "\n".join(errs)))
    return f


def available(w: Wiki, k: str, t: str) -> str:
    """The contract of instance k's type t, refused (Die) unless the type
    is available on this platform."""
    c = w.contract(t)
    if not w.platform_ok(c):
        raise Die("source '%s' (type %s) isn't available on %s; it supports: %s."
                  % (k, t, w.plat, " ".join(contract.list_(c, "platforms"))))
    return c


def op_show(w: Wiki, args: list[str]) -> int:
    """One instance: its checks, its instance file and its contract. An
    instance that names its reader plugin has it checked (_reader_fit); a
    misfit is refused as `reader plugin: <message>` (exit 1) after the
    usual output, so a caller still sees the session surface."""
    if len(args) != 1:
        raise Die("usage: sources.sh show <key>")
    k = args[0]
    if k == "raw":
        out("raw is built in: new or changed files in raw/ that the raw/sync-log.md history "
            "does not list. Last checked: %s" % w.state_of("raw"))
        return 0
    f = valid_instance(w, k)
    t = contract.field(f, "type")
    c = available(w, k, t)
    out("Source %s: valid, available on %s, last checked: %s" % (k, w.plat, w.state_of(k)))
    msg = check_needed(w, k, f)
    if msg:
        out(msg)
    if contract.field(c, "access") == "tools":
        out("Reader surface (this session: %s): call each reader tool under its %s name."
            % (("cloud", "cloud") if remote() else ("local", "bound")))
    blocked = cloud_blocked(w, c, f)
    if blocked:
        out(blocked)
    if without_plugin(c, f):
        # Bound before the type's notes moved to a reader plugin, or without
        # them: Check needed until the instance names one (due skips it too).
        how = "rebind in a local session" if remote() else "rebind with /wiki:bind-reader %s" % k
        out("Check needed: %s takes a reader plugin (reader_plugin: required) and this instance is bound "
            "without one: add 'reader_plugin' or %s." % (t, how))
    if unbound(c, f):
        # Without a reader binding, Check (its step 1) must stop the ingest,
        # whatever the instance file's history. A `## Reader` section alone
        # is a binding in prose, from before the `reader` list (docs/adr.md, 11).
        # Binding is done locally (docs/adr.md, 17).
        if sourcelib.has_body_section(f, "Reader"):
            how = ("bind it again in a local session" if remote()
                   else "run /wiki:bind-reader %s again" % k)
            out("Check needed: %s names no tools (access: tools) and this instance's reader binding "
                "is in prose only (a '## Reader' section, no 'reader' list); %s to make it "
                "machine-readable." % (t, how))
        else:
            how = "bind it in a local session" if remote() else "/wiki:bind-reader %s drafts it" % k
            out("Check needed: %s names no tools (access: tools) and this instance has no reader "
                "binding yet; %s." % (t, how))
    elif contract.field(c, "access") == "tools":
        reader_names(w, f)
    named = sourcelib.reader_plugin(f)
    misfit = None
    if named:
        try:
            root = _reader_fit(t, contract.field(c, "reader_interface"), named, False)
            out("reader plugin: %s ok (%s)" % (named, root))
        except Die as e:
            misfit = str(e)
        out("Reader notes: load %s:%s with the Skill tool before Check and List new." % (named, t))
    out("")
    out("===== Instance file %s =====" % (f[len(w.root) + 1:] if f.startswith(w.root + "/") else f))
    raw(read_bytes(f).replace(b"\r", b""))
    out("")
    out("===== Contract %s =====" % c)
    w.print_contract(c)
    if misfit:
        raise Die("reader plugin: %s" % misfit)
    return 0


def _due_state(w: Wiki, k: str) -> tuple[str, datetime.date | None]:
    """last_checked of k as sync-status reads it: (value, date or None)."""
    v = w.state_of(k)
    if v in ("no sync-log", "no last_checked_%s line" % k):
        return "never", None
    v = sync_status._SPACE.sub("", v)
    return v, sync_status.day(v)


def _due_skip(w: Wiki, k: str) -> str | None:
    """Why /wiki:ingest all skips instance k, or None. Reasons in a fixed
    order: research, invalid, platform, reader plugin (_reader_fit, as
    show checks it), then the state (in op_due)."""
    f = "%s/%s.md" % (w.idir, k)
    t = contract.field(f, "type")
    try:
        c = w.contract(t)
    except contract.ContractError:
        return "unknown type %s (sources.sh show %s)" % (t or "?", k)
    if contract.field(c, "mode") == "research":
        return 'research (/wiki:research %s "<question>")' % k
    valid, _ = sourcelib.quietly(sourcelib.validate_instance, w.root, k, w.plugin)
    if not valid:
        return "invalid (sources.sh show %s)" % k
    if not w.platform_ok(c):
        return "not available on %s (only %s)" % (w.plat, ",".join(contract.list_(c, "platforms")))
    named = sourcelib.reader_plugin(f)
    if named:
        try:
            _reader_fit(t, contract.field(c, "reader_interface"), named, False)
        except Die as e:
            return "reader plugin: %s (sources.sh show %s)" % (e, k)
    return None


def op_due(w: Wiki, args: list[str]) -> int:
    """What /wiki:ingest all ingests: every source last checked before
    today, oldest first; raw only when sync-status doesn't find it
    unchanged. The rest, with the reason, under Not due or Skipped."""
    if len(args) != 0:
        raise Die("usage: sources.sh due")
    today = datetime.date.today()
    due: list[tuple[datetime.date, str]] = []
    quiet: list[tuple[str, str]] = []
    skipped: list[tuple[str, str]] = []
    for k in ["raw"] + sourcelib.words(contract.instances(w.root)):
        f = "%s/%s.md" % (w.idir, k)
        why = None if k == "raw" else _due_skip(w, k)
        if why:
            skipped.append((k, why))
            continue
        v, d = _due_state(w, k)
        if v == "never":
            skipped.append((k, "never checked (first ingest: /wiki:ingest %s)" % k))
        elif d is None:
            skipped.append((k, "unreadable date '%s'" % v))
        elif d >= today:
            quiet.append((k, "checked today"))
        elif k == "raw" and sync_status.raw_unchanged(w.root, d):
            quiet.append((k, "nothing new in raw/ since %s" % v))
        elif k != "raw" and (check_needed(w, k, f) or unbound(w.contract(contract.field(f, "type")), f)
                             or without_plugin(w.contract(contract.field(f, "type")), f)):
            skipped.append((k, "Check needed (/wiki:ingest %s)" % k))
        elif k != "raw" and cloud_blocked(w, w.contract(contract.field(f, "type")), f):
            skipped.append((k, "Check needed: %s (sources.sh show %s)" % (CLOUD_MISSING, k)))
        else:
            due.append((d, k))
    skipped.extend((k, "manual key (enters via raw/ or user statements)")
                   for k in sourcelib.words(w.manual_keys()))
    due.sort(key=lambda x: x[0])  # stable: raw first, then C order

    def section(title: str, rows: list[tuple[str, str]]) -> None:
        out(title)
        for k, why in rows:
            out("- %s: %s" % (k, why))
        if not rows:
            out("- none")

    section("Due for ingest (today %s), oldest first:" % today.isoformat(),
            [(k, "last checked %s" % d.isoformat()) for d, k in due])
    section("Not due:", quiet)
    section("Skipped (need the user or another skill):", skipped)
    return 0


def op_catalog(w: Wiki, args: list[str]) -> int:
    if len(args) != 0:
        raise Die("usage: sources.sh catalog")
    out("Source types (platform: %s):" % w.plat)
    for t, kind, title in w.catalog():
        try:
            c = w.contract(t)
        except contract.ContractError:
            out("- %s (%s): BROKEN (shadows a standard type?)" % (t, kind))
            continue
        p = "" if w.platform_ok(c) else ", not available on %s" % w.plat
        out("- %s (%s, %s%s): %s" % (t, kind, contract.field(c, "access"), p, title))
    return 0


def op_contract(w: Wiki, args: list[str]) -> int:
    if len(args) != 1:
        raise Die("usage: sources.sh contract <type>")
    t = args[0]
    try:
        c = w.contract(t)
    except contract.ContractError as e:
        err(str(e))
        # Shadowed by a local type: still show the standard contract, which
        # is what the instances must be rewritten to.
        std = "%s/sources/%s/SOURCE.md" % (w.plugin, t)
        if not (name_ok(t) and os.path.isfile(std)):
            return 1
        c = std
        out("WARNING: shown is the standard contract; a local type of the same name shadows it (see above).")
        out("")
    valid, errs = sourcelib.quietly(sourcelib.validate_contract, c)
    if not valid:
        out("WARNING: contract does not validate:")
        out("\n".join(errs))
        out("")
    out("===== Contract %s =====" % c)
    w.print_contract(c)
    return 0


def json_list(items: Iterable[str]) -> str:
    """grep -v '^$' | dedupe | escape \\ and " | quote | comma all but last."""
    seen: set[str] = set()
    res: list[str] = []
    for r in items:
        if r == "" or r in seen:
            continue
        seen.add(r)
        res.append('      "%s"' % r.replace("\\", "\\\\").replace('"', '\\"'))
    return ",\n".join(res)


def op_settings(w: Wiki, args: list[str]) -> int:
    types, key = "", ""
    i = 0
    while i < len(args):
        if args[i] == "--key":
            if i + 1 >= len(args):
                raise Die("--key needs an instance key")
            key = args[i + 1]
            i += 2
        else:
            types += " " + args[i]
            i += 1
    if key and not name_ok(key):
        raise Die("invalid instance key '%s'" % key)
    if not types:
        if key:
            raise Die("--key goes with a type: settings <type> --key <key>")
        rules = sourcelib.needed_rules(w.root, w.plugin)
    else:
        rules = []
        for t in sourcelib.words([types]):
            try:
                c = w.contract(t)
            except contract.ContractError as e:
                err(str(e))
                return 1
            tr = sourcelib.type_rules(c)
            if key:
                rules += sourcelib.narrow_rules(tr, basename(w.root), key)
                f = "%s/%s.md" % (w.idir, key)
                if (contract.field(c, "access") == "tools" and os.path.isfile(f)
                        and contract.field(f, "type") == t):
                    # The cloud names as the whole wiki's settings give them.
                    rules += sourcelib.reader_rules(f, *sourcelib.cloud_setup(w.root, w.plugin))
                    rules += sourcelib.allow_rules(f, basename(w.root), key)
            else:
                rules += ["%s\t%s\t%s" % (ln.split("\t")[0], _f(ln, 1), _f(ln, 1)) for ln in tr]

    def pick(lst: str) -> list[str]:
        return [_f(ln, 1) for ln in rules if _f(ln, 0) == lst]

    out('{\n  "permissions": {\n    "allow": [\n%s\n    ],\n    "deny": [\n%s\n    ]\n  }\n}'
        % (json_list(pick("allow")), json_list(pick("deny"))))
    wide = [ln for ln in rules if _f(ln, 1) != _f(ln, 2)]
    if wide:
        out("\nCache rules are narrowed to this wiki and instance (~/.cache/wiki-sources/<wiki>/<key>/); "
            "a broader rule already in settings.json, e.g. %s, covers them too." % _f(wide[0], 2))
    if _cloud_lines(w, rules):
        out("\n%s %s" % (sourcelib.SETTINGS_CLOUD, sourcelib.CLOUD_NOTE))
    # access: tools types name no tools, so they add nothing above; say so.
    if not types:
        seen: set[str] = set()
        ts: list[str] = []
        for k in sourcelib.words(contract.instances(w.root)):
            t = contract.field("%s/%s.md" % (w.idir, k), "type")
            if t not in seen:
                seen.add(t)
                ts.append(t)
        tlist = sourcelib.words(ts)
    else:
        tlist = sourcelib.words([types])
    for t in tlist:
        try:
            c = w.contract(t)
        except contract.ContractError:
            continue
        if contract.field(c, "access") != "tools":
            continue
        # The whole wiki or one instance: only instances not bound yet need
        # the note. A type alone: always, since its rules come per instance.
        if key or not types:
            keys = [key] if key else [k for k in sourcelib.words(contract.instances(w.root))
                                      if contract.field("%s/%s.md" % (w.idir, k), "type") == t]
            nob = [k for k in keys if unbound(c, "%s/%s.md" % (w.idir, k))]
            if not nob:
                continue
            prose = [k for k in nob if sourcelib.has_body_section("%s/%s.md" % (w.idir, k), "Reader")]
            never = [k for k in nob if k not in prose]
            how = ""
            if never:
                how += "; not bound yet: %s (/wiki:bind-reader <key> drafts it)" % ", ".join(never)
            if prose:
                how += ("; bound in prose only (a '## Reader' section, no 'reader' list): %s "
                        "(/wiki:bind-reader <key> again makes it machine-readable)" % ", ".join(prose))
        else:
            how = " (sources.sh settings %s --key <key>)" % t
        out("\n%s (access: tools) names no tools, so it adds no tool rules here (only its cache rules, "
            "if any). An instance's reader binding (its 'reader' list) adds the reader's rules%s. "
            "How read-only is kept is in its Caveats, not in these settings." % (t, how))
    return 0


def _cloud_lines(w: Wiki, rules: list[str]) -> set[str]:
    """The lines of rules (needed_rules form) in a connector's cloud name;
    the pair table is read only when one of them is an MCP rule."""
    if not any(_f(ln, 1).startswith("mcp__") for ln in rules):
        return set()
    pairs = sourcelib.wiki_pairs(w.root, w.plugin)
    return {ln for ln in rules if sourcelib.is_cloud(_f(ln, 1), pairs)}


def _f(ln: str, n: int) -> str:
    """awk -F'\\t' field n+1 ("" when missing)."""
    fs = ln.split("\t")
    return fs[n] if n < len(fs) else ""


def op_check_settings(w: Wiki, args: list[str]) -> int:
    if len(args) != 0:
        raise Die("usage: sources.sh check-settings")
    sf = w.root + "/.claude/settings.json"
    if not os.path.isfile(sf):
        out("settings.json: missing (%s)" % sf)
        return 1
    try:
        text = read_bytes(sf).decode("utf-8", errors="surrogateescape")
    except OSError as e:
        err("sourcelib: internal error: %s: %s" % (type(e).__name__, e))
        out("settings.json: NOT valid JSON: ")
        return 1
    have, jerr = sourcelib.settings_rules(text)
    if jerr is not None:
        out("settings.json: NOT valid JSON: %s" % jerr)
        return 1
    out("settings.json: valid JSON, %d permission rules" % len(have))
    bad = 0
    typos = ["  %s (%s?)" % t for t in sourcelib.settings_key_typos(text)]
    if typos:
        bad = 1
        out("misspelled keys (Claude Code may ignore the whole file, deny rules included):\n"
            + "\n".join(typos))
    else:
        out("misspelled keys: none")
    hs = set(have)
    reader: set[str] = set()
    aux: set[str] = set()
    need = sourcelib.needed_rules(w.root, w.plugin, reader, aux)
    cloud = {(_f(ln, 0), _f(ln, 1)) for ln in _cloud_lines(w, need)}
    user = sourcelib.user_rules() if reader or cloud else []
    if reader:
        out("reader rules (from the instances' reader bindings) count in your user settings too "
            "(~/.claude/settings.json, %d permission rules)%s" % (len(user), (
                ", except their cloud names (the plugin's sources/connectors.md), which count only here"
                if cloud else "")))
    missing, blocked = sourcelib.rules_check(need, reader, have, user)
    us = set(user)

    def why(m: tuple[str, str]) -> str:
        if m not in cloud:
            return ""
        if "%s\t%s" % m in us:
            return " (cloud name; only in ~/.claude/settings.json, which a cloud session doesn't read)"
        return " (cloud name)"
    miss = ["  %s: %s%s" % (m[0], m[1], why(m)) for m in missing]
    if miss:
        bad = 1
        out("missing (rules your sources need):\n" + "\n".join(miss))
    else:
        out("missing: none")
    # Report only: a reader_allow rule met only in the user's settings.
    local: list[str] = []
    for ln in need:
        if (ln in aux and ln not in local and sourcelib.missing_rules([ln], have)
                and not sourcelib.missing_rules([ln], user)):
            local.append(ln)
    if local:
        out("only in your user settings (enough locally; a cloud session or routine reads only this "
            "wiki's .claude/settings.json):\n" + "\n".join("  allow: " + _f(ln, 1) for ln in local))
    counts: dict[str, int] = {}
    for ln in have:
        counts[ln] = counts.get(ln, 0) + 1
    dup = ["  " + ln.replace("\t", ": ", 1)
           for ln in sorted((ln for ln, n in counts.items() if n > 1), key=contract._bytes_key)]
    if dup:
        bad = 1
        out("duplicates:\n" + "\n".join(dup))
    else:
        out("duplicates: none")
    allow = {_f(ln, 1) for ln in have if _f(ln, 0) == "allow"}
    deny = {_f(ln, 1) for ln in have if _f(ln, 0) == "deny"}
    both = ["  " + r for r in sorted(allow & deny, key=lambda s: contract._bytes_key("  " + s))]
    if both:
        bad = 1
        out("in both allow and deny (deny wins):\n" + "\n".join(both))
    else:
        out("conflicts: none")
    blk = ["  allow: %s (deny: %s)" % m for m in blocked]
    if blk:
        bad = 1
        out("blocked by deny (rules your sources need; deny wins):\n" + "\n".join(blk))
    else:
        out("blocked by deny: none")
    # Report only: a leftover allow rule is hygiene, not a broken setup.
    stale = ["  allow: " + r for r in sorted(sourcelib.stale_rules(need, have), key=contract._bytes_key)]
    if stale:
        out("stale (allow rules for source scripts, helper scripts and MCP tools that no source instance uses; "
            "remove any that nothing else needs):\n" + "\n".join(stale))
    else:
        out("stale: none")
    seen: set[str] = set()
    broad: list[str] = []
    for ln in need:
        if _f(ln, 1) == _f(ln, 2):
            continue
        pair = _f(ln, 0) + "\t" + _f(ln, 2)
        if pair in seen:
            continue
        seen.add(pair)
        if pair in hs:
            broad.append("  " + _f(ln, 2))
    if broad:
        out("note: these rules reach every wiki's cache; the per-instance rules (sources.sh settings) "
            "would do:\n" + "\n".join(broad))
    return bad


MANIFEST_MAX = 64 * 1024  # bytes of a plugin.json the reader check reads


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """json's object_pairs_hook: a key given twice is an error."""
    d: dict[str, object] = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key %r" % k)
        d[k] = v
    return d


def _no_constant(s: str) -> object:
    """json's parse_constant: NaN and Infinity aren't JSON."""
    raise ValueError("not JSON: %s" % s)


def _manifest_name(path: str) -> str | None:
    """A plugin.json's `name` ("" when it isn't a string); None when the
    file is missing, unreadable, over MANIFEST_MAX bytes, nested too deep,
    or not a strict JSON object (a key twice, NaN or Infinity)."""
    try:
        with open(path, "rb") as fh:
            b = fh.read(MANIFEST_MAX + 1)
        if len(b) > MANIFEST_MAX:
            return None
        data = json.loads(b.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_no_constant)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    name = data.get("name")
    return name if isinstance(name, str) else ""


def _is(path: str, name: str) -> bool:
    """path's last folder is `name`, compared as the file system compares
    names (case-insensitively on Windows)."""
    return os.path.normcase(os.path.basename(path)) == os.path.normcase(name)


def _same(a: str, b: str) -> bool:
    """Two folders by name, as the file system compares them."""
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _in_cache(market: str) -> bool:
    """market's parent holds Claude Code's plugin cache: it is named cache
    (<plugins root>/cache, CLAUDE_CODE_PLUGIN_CACHE_DIR naming that root),
    or CLAUDE_CODE_PLUGIN_CACHE_DIR names it itself (as the guard accepts)."""
    above = os.path.dirname(market)
    env = os.path.expanduser(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR", ""))
    return _is(above, "cache") or (os.path.isabs(env) and _same(env, above))


def _entry_name(path: str) -> str:
    """path's last folder as its parent lists it: the long name for an 8.3
    spelling (ABC123~1) on Windows: a short name is only its own folder's,
    and may name another version in another folder."""
    base = os.path.basename(path)
    try:
        entries = [e for e in os.scandir(os.path.dirname(path)) if e.is_dir()]
    except OSError:
        return base
    for e in entries:
        if os.path.normcase(e.name) == os.path.normcase(base):
            return e.name
    for e in entries:
        try:
            if os.path.samefile(e.path, path):
                return e.name
        except OSError:
            continue
    return base


def _reader_root(name: str) -> str:
    """The folder of reader plugin `name` (a valid plugin name) beside this
    wiki plugin, from the wiki plugin's own folder (contract.PLUGIN, read
    now; never wiki data or Claude Code's own plugin lists). A clone
    (<top>/plugins/wiki): <top>/plugins/<name>. A plugin cache
    (<cache>/<marketplace>/wiki/<version>, _in_cache):
    <marketplace>/<name>/<version>, else its only version folder (a name
    starting with a dot is none). Symlinks are not resolved (realpath would
    turn a mapped drive into a UNC path): a link of another name is no
    layout."""
    plug = contract.PLUGIN.rstrip("/")
    up = os.path.dirname(plug)
    if _is(plug, "wiki") and _is(up, "plugins"):
        root = up + "/" + name
    elif _is(up, "wiki") and _in_cache(os.path.dirname(up)):
        theirs = os.path.dirname(up) + "/" + name
        root = theirs + "/" + _entry_name(plug)
        if not os.path.isdir(root):
            try:
                versions = sorted(e.name for e in os.scandir(theirs) if e.is_dir() and not e.name.startswith("."))
            except OSError:
                versions = []
            if len(versions) > 1:
                raise Die("several versions of %s installed; can't tell which" % name)
            if versions:
                root = theirs + "/" + versions[0]
    else:
        raise Die("this wiki plugin's folder %s is neither in a clone (<top>/plugins/wiki) nor in a plugin "
                  "cache (<cache>/<marketplace>/wiki/<version>): can't find the reader plugin %s beside it"
                  % (plug, name))
    if not os.path.isdir(root):
        raise Die("the reader plugin %s isn't installed beside this wiki plugin" % name)
    return root


def _loaded(root: str) -> bool:
    """In a cloud session (docs/adr.md, 20) with CLAUDE_CODE_PLUGIN_DIRS
    set, the plugin folders Claude Code loaded are that variable's absolute
    entries (os.pathsep-separated: `:` on Linux); root must be one of them.
    True anywhere else: there the Skill tool alone knows what is loaded."""
    dirs = os.environ.get("CLAUDE_CODE_PLUGIN_DIRS", "")
    if not remote() or not dirs:
        return True
    return any(os.path.isabs(e) and _same(e, root) for e in dirs.split(os.pathsep))


def _reader_fit(t: str, want: str, name: str, by_flag: bool) -> str:
    """The root of reader plugin `name` (a valid plugin name) for an
    instance of type t whose contract expects interface `want`, or a
    refusal (Die): not installed beside this wiki plugin, not loaded in
    this cloud session, a manifest that names another plugin, serves
    another type or was written for another interface. by_flag: the name
    came from --reader, not from the instance's reader_plugin. Shared by
    reader-check, show and due."""
    d = _reader_root(name)
    if not _loaded(d):
        raise Die("the reader plugin %s isn't loaded in this session (not in CLAUDE_CODE_PLUGIN_DIRS)" % name)
    md = d + "/READER.md"
    got_name = _manifest_name(d + "/.claude-plugin/plugin.json")
    if got_name is None or not contract.has_fm(md):
        raise Die("no reader plugin at %s: it needs READER.md (with frontmatter) and a "
                  ".claude-plugin/plugin.json that names the plugin" % d)
    if not sourcelib.READER_PLUGIN_RE.fullmatch(got_name):
        raise Die("the plugin name in %s/.claude-plugin/plugin.json must be kebab case" % d)
    if got_name != name:
        if by_flag:
            raise Die("the reader plugin's manifest names `%s`, but --reader names `%s`" % (got_name, name))
        raise Die("the reader plugin at %s is `%s`, but this instance names `%s` (reader_plugin)"
                  % (d, got_name, name))
    keys: dict[str, str] = {}
    for key in ("serves", "interface"):
        vals, errs = sourcelib.exact_key(md, key)
        if errs:
            raise Die("%s/READER.md: %s" % (d, errs[0]))
        keys[key] = vals[0] if vals else ""
    if keys["serves"] != t:
        raise Die("the reader plugin `%s` serves '%s', not %s" % (name, keys["serves"], t))
    got = keys["interface"]
    if not sourcelib.INTERFACE_RE.fullmatch(got) or got != want:
        raise Die("the reader plugin `%s` was written for another version of the wiki plugin (interface %s, "
                  "this wiki plugin expects %s): update both plugins" % (name, got or "none", want))
    return d


def op_reader_check(w: Wiki, args: list[str]) -> int:
    """The reader plugin instance <key> names (`reader_plugin`), or the one
    --reader <name> names (bind-reader's, before it writes the line; when
    the instance names another, a line says so and --reader's is checked),
    checked as show checks it (_reader_fit). `reader ok` and the root it
    used, or a refusal (exit 1)."""
    if len(args) == 1:
        k, flag = args[0], ""
    elif len(args) == 3 and args[1] == "--reader":
        k, flag = args[0], args[2]
        # Checked before anything is built from it.
        if not sourcelib.READER_PLUGIN_RE.fullmatch(flag):
            raise Die("--reader '%s' must be a kebab-case plugin name" % flag)
    else:
        raise Die("usage: sources.sh reader-check <key> [--reader <name>]")
    f = valid_instance(w, k)
    t = contract.field(f, "type")
    want = contract.field(available(w, k, t), "reader_interface")
    if not want:
        raise Die("%s takes no reader plugin (its contract has no reader_interface)" % t)
    named = sourcelib.reader_plugin(f)
    if not (named or flag):
        raise Die("this instance names no reader plugin: add 'reader_plugin' or pass --reader <name>")
    if flag and named and flag != named:
        out("this instance names %s; the binding will name %s" % (named, flag))
    d = _reader_fit(t, want, flag or named, bool(flag) and flag != named)
    out("reader ok")
    out("reader plugin root: %s" % d)
    return 0


OPS: dict[str, Callable[[Wiki, list[str]], int]] = {"list": op_list, "show": op_show, "due": op_due, "catalog": op_catalog, "contract": op_contract,
       "settings": op_settings, "check-settings": op_check_settings, "reader-check": op_reader_check}


def _main(argv: list[str]) -> int:
    plugin = contract.PLUGIN
    if argv[:1] == ["--plugin"] and len(argv) > 1:
        plugin, argv = argv[1], argv[2:]
    plugin = sourcelib.native(plugin)
    op, args = (argv[0], argv[1:]) if argv else ("", [])
    w = Wiki(plugin)
    fn = OPS.get(op)
    if fn is None:
        raise Die(USAGE)
    return fn(w, args)


def main(argv: list[str]) -> int:
    try:
        rc = _main(argv)
    except (Die, sourcelib.BindingMixError) as e:
        err("sources: %s" % e)
        rc = 1
    except sourcelib.GitBashPath as e:
        err("sources: %s" % e)
        rc = 3
    except Exception as e:  # an internal error is never a refusal
        err("sources: internal error: %s: %s" % (type(e).__name__, e))
        rc = 3
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
