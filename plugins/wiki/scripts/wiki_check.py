"""wiki_check.py: read-only setup check for a raw/wiki-layout wiki.

`wiki.py wiki-check` (docs/adr.md, 4). Same checks, report and exit
codes as the bash wiki-check.sh it replaced, byte for byte (checked by recording every call
of the test suite on both), except:

- lint runs in-process (lint.report), not as a second script;
- lint's errors for past commits that rewrote wiki/log.md don't count as a
  failure, only as an INFO line with the date the last ages out;
- the source permission rules are checked by sourcelib.settings_check
  directly, so a failure there is an internal error (exit 3), not "all
  present";
- the Python check names the interpreter running this check, and the
  one the hooks start (`py -3` on Windows, `python3` elsewhere), failing
  when that is missing or older than 3.11;
- two checks the bash version never had: Markdown files outside the
  layout (INFO), and, outside a git repo, a pointer to /wiki:init when
  the folder's settings enable the plugin;
- the save config, the `save` section of .claude/settings.wiki.json
  (save.py's own validation), and the .gitignore and .gitattributes
  lines saving needs; its `cloud` section (wiki_settings.report);
- for Copilot CLI (phase 1c): INFO when CLAUDE.md
  lacks the `## Wiki guard` section of /wiki:init's template, when the
  settings lack `extraKnownMarketplaces.wiki-tools` (Claude Code's),
  and for allow rules no source uses any more (stale_rules: an old
  launcher rule for a wrapper now run in the call form); last, the plugin
  root with its commit, or a FAIL when the root has no call form (a ' in it, or on
  Windows not a drive path: the session context's header says the
  same);
- a contract's recommended rule missing (recommended_missing): WARN, printed
  like a FAIL but leaving the exit code alone, when the instance binds the
  operation it serves, else INFO; a legacy helper `reader_allow` item: INFO;
- a row of the plugin's sources/copilot-reads.md that opens nothing: WARN;
- an access: tools source not bound for Copilot (guard_copilot.instance_servers,
  O1): INFO; Copilot's saved approvals lacking the wiki's allows, or not
  readable (copilot_allows.report; nothing without a Copilot folder): INFO.

  wiki_check.py --plugin DIR

--plugin names the plugin folder (the tests'; the call form never passes
it, so it is wiki.py's own): messages use that spelling, files are opened through its native form. Run
it from inside a wiki. Prints a Markdown pass/fail list with a fix for
each failure and writes nothing. Makes no calls to any source; sources are
checked at their first ingest. Exit 0 when every check passes, 1 when any
check fails or outside a git repo, 3 on an internal error.

Environment (for tests): WIKI_CHECK_TEMPLATE overrides the settings
template path; CLAUDE_CONFIG_DIR (as in Claude Code) moves ~/.claude.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import copilot_allows
import guard_copilot
import lint
import reader_checks
import readers
import save
import session_start
import sourcelib
import sources
import wiki_settings
from sourcelib import Die, git, read_text

# Names for the annotations only (never evaluated): nothing to import at run time.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TypeVarTuple

    Ts = TypeVarTuple("Ts")

_SCHEMA_IMPORT = re.compile(r"@.*/schema/wiki-(conventions|layout)\.md")
_LIB_SOURCE = re.compile(r"(^|&&|;|\|\|)[ \t]*(\.|source)[ \t][^;&|]*lib-source\.sh")  # gone in step K
_TEMPLATE_RULE = re.compile(r'"(mcp__[A-Za-z_]+|Bash\([^"]*\)|Read\([^"]*\))"')
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_SPACE = re.compile(r"[ \t\n\v\f\r]")
_AWK_FS = re.compile(r"[ \t\n]+")
_ENABLED = '"wiki@wiki-tools":true'
# The settings template's marketplace entry: where a client that hasn't
# added the marketplace finds the plugin (a test checks the template).
MARKETPLACE = {"wiki-tools": {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}}
# The guard section of /wiki:init's CLAUDE.md template.
_GUARD_HEADING = "## Wiki guard"
_GUARD_MARKER = "Wiki guard: active"
# Where a wiki's Markdown lives (schema/wiki-layout.md), and the root files
# that aren't pages.
_LAYOUT_DIRS = ("raw", "wiki", "outputs", "templates", "work")
_ROOT_MD = ("CLAUDE.md", "README.md", "open-questions.md", "ontology.md")
# The hooks' Python floor (wiki.py's FLOOR), and the probe that prints
# "<version> <path>" as UTF-8 on any Python 3.
FLOOR = (3, 11)
_PY_PROBE = ("import sys; v = sys.version_info; sys.stdout.buffer.write(('%d.%d.%d %s' % "
             "(v[0], v[1], v[2], sys.executable.replace(chr(92), '/'))).encode('utf-8'))")


def _read_lines(path: str) -> list[str]:
    """`while IFS= read -r line`: newline-terminated lines only."""
    return read_text(path).split("\n")[:-1]


def _grep_lines(path: str) -> list[str]:
    """The lines grep sees: the last one even without a newline."""
    return lint._lines(read_text(path))


def _ok_date(v: str) -> bool:
    if not _DATE.fullmatch(v):
        return False
    try:
        datetime.date(int(v[:4]), int(v[5:7]), int(v[8:]))
    except ValueError:
        return False
    return True


def _plugin_enabled(settings: str) -> bool:
    """True if the settings file at this path enables the wiki plugin
    (False if it can't be read)."""
    return _ENABLED in _SPACE.sub("", read_text(settings))


class Check:
    plugin_shown: str
    plugin: str
    here: str
    root: str
    fails: int
    out: list[str]

    def __init__(self, plugin_shown: str) -> None:
        self.plugin_shown = plugin_shown
        # A //server/share or //?/ root is already native on Windows (no
        # Git Bash form): the root check below fails it.
        self.plugin = plugin_shown if os.name == "nt" and plugin_shown.startswith("//") \
            else sourcelib.native(plugin_shown)
        self.here = plugin_shown + "/scripts"           # as bash spells it
        top = sourcelib.toplevel(".")
        if not top:
            if _plugin_enabled(".claude/settings.json"):
                raise Die("not inside a git repo, but `.claude/settings.json` here enables the "
                          "wiki plugin: this wiki isn't initialised yet. Run (or finish) "
                          "`/wiki:init`.")
            raise Die("not inside a git repo; run from a wiki.")
        self.root = top
        # One `ls-files` and one `status` a run, looked up per file (not a git call each).
        self.files = git(top, "ls-files", "-z")[1].split("\0")[:-1]
        ents = iter(git(top, "status", "--porcelain", "-z", "-uno")[1].split("\0"))
        self.dirty: set[str] = set()
        for e in ents:  # `XY path`; `XY new NUL old` for a rename (old changed too) or a copy
            self.dirty.add(e[3:])
            if "R" in e[:2]:
                self.dirty.add(next(ents, ""))
            elif "C" in e[:2]:
                next(ents, "")
        self.fails = 0
        self.out = []

    def ok(self, m: str) -> None:
        self.out.append("- PASS %s" % m)

    def fail(self, m: str, fix: str) -> None:
        self.out.append("- FAIL %s. Fix: %s" % (m, fix))
        self.fails += 1

    def info(self, m: str) -> None:
        self.out.append("- INFO %s" % m)

    def warn(self, m: str) -> None:
        """Printed like a failure; the exit code stays as it is."""
        self.out.append("- WARN %s" % m)

    def hooks_python(self) -> None:
        """The Python the hooks start (hooks.json): `py -3` on Windows,
        `python3` elsewhere, found on PATH as the hook's shell finds it.
        Missing or older than the floor: every guarded call is refused and
        the SessionStart hooks fail."""
        win = os.name == "nt"
        label = "py -3" if win else "python3"
        exe = shutil.which("py" if win else "python3")
        out = b""
        if exe:
            try:
                r = subprocess.run([exe] + (["-3"] if win else []) + ["-I", "-S", "-c", _PY_PROBE],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, timeout=30)
                out = r.stdout if r.returncode == 0 else b""
            except (OSError, subprocess.SubprocessError):
                pass
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+) (.+)", out.decode("utf-8", "replace").strip())
        fix = ("install Python %d.%d or later from python.org, with its py launcher (a Python "
               "without the launcher, from conda, scoop or uv, needs the launcher installed too)"
               % FLOOR if win else
               "install Python %d.%d or later as `python3` on PATH" % FLOOR)
        fix += "; until then the guard refuses every call and the SessionStart hooks fail"
        if not m:
            self.fail("the hooks find no Python as `%s`" % label, fix)
            return
        ver = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if ver[:2] < FLOOR:
            self.fail("the hooks find Python %d.%d.%d as `%s` (%s), older than %d.%d"
                      % (ver + (label, m.group(4)) + FLOOR), fix)
        else:
            # Its path last: tests normalise "find Python <version> <path>".
            self.ok("the hooks find Python %d.%d.%d %s" % (ver + (m.group(4),)))

    def source_rules(self, root: str, miss_l: list[tuple[str, str]], blocked_l: list[tuple[str, str]],
                     rec_l: list[tuple[str, str, str, bool]]) -> None:
        """The source permission rules' result (settings_check): a missing
        recommended rule WARN when its operation is bound, else INFO."""
        miss = "".join(' "%s"' % r for _, r in miss_l)
        blocked = "".join(' "%s" (deny "%s")' % m for m in blocked_l)
        if not miss:
            self.ok("all permission rules of the sources' types are present")
        else:
            pairs = sourcelib.wiki_pairs(root, self.plugin)
            tail = ("; " + wiki_settings.CLOUD_NOTE
                    if any(sourcelib.is_cloud(r, pairs) for _, r in miss_l) else "")
            self.fail("source permission rules missing from .claude/settings.json:%s" % miss,
                      "add them as `{wiki} sources settings` prints (allow: read and bookkeeping tools, "
                      "deny: forbidden tools)" + tail)
        if blocked:
            self.fail("source permission rules blocked by a deny rule in .claude/settings.json:%s"
                      % blocked, "remove or narrow those deny rules (deny wins over allow)")
        for k, t, r, bound in rec_l:
            (self.warn if bound else self.info)(sourcelib.recommended_text(k, t, r))

    def marketplace(self, text: str) -> None:
        """INFO when the settings lack the template's marketplace entry:
        Claude Code on a machine without the marketplace can't find the
        plugin from the wiki (Copilot CLI ignores the entry, live L8)."""
        try:
            data = json.loads(text)
        except ValueError:
            return  # reported as invalid JSON
        mk = data.get("extraKnownMarketplaces") if isinstance(data, dict) else None
        if isinstance(mk, dict) and "wiki-tools" in mk:
            return
        self.info("`.claude/settings.json` has no `extraKnownMarketplaces.wiki-tools`, so Claude Code on a "
                  "machine that hasn't added the marketplace can't find the plugin from the wiki (Copilot CLI "
                  "ignores the entry); add `\"extraKnownMarketplaces\": %s` at its top level, as the settings "
                  "template has it, and commit it (you, not Claude)" % json.dumps(MARKETPLACE))

    def stale(self, root: str, text: str) -> None:
        """INFO for allow rules that no source uses any more (stale_rules),
        such as a launcher rule a call-form wrapper no longer needs."""
        have, e = sourcelib.settings_rules(text)
        if e is not None:
            return
        try:
            need = sourcelib.needed_rules(root, self.plugin, cloud=True)
        except (sourcelib.ConnectorsError, sourcelib.BindingMixError):
            return  # reported by the source rules' check
        old = sourcelib.stale_rules(need, have)
        if old:
            self.info("allow rules in .claude/settings.json no longer needed (no source uses them; a "
                      "script run as `{wiki} ...` needs no rule):%s; remove any that nothing else needs"
                      % "".join(' "%s"' % r for r in old))

    def plugin_root(self) -> None:
        """The plugin root the session context names, with its commit; a
        FAIL when no call can name the root (save.call_root, as the context's header decides)."""
        root, why = save.call_root(self.plugin_shown)
        if why:
            self.fail("the plugin root %s %s, so no session can run the wiki's scripts (the session "
                      "context says no call is possible)" % (self.plugin_shown, why),
                      "install the plugin's marketplace in a folder without a ' (on Windows, on a local "
                      "drive), then re-run wiki-check")
            return
        self.info("plugin root `%s`, commit `%s`" % (root, session_start.commit(self.plugin)))

    def errs(self, fn: Callable[[*Ts], bool], *args: *Ts) -> tuple[bool, str]:
        """`errs=$(fn ... 2>&1)` with "$root/" removed, lines joined by ;."""
        ok, lines = sourcelib.quietly(fn, *args)
        text = "\n".join(lines).rstrip("\n").replace(self.root + "/", "")
        return ok, ";".join(text.split("\n")) if text else ""

    def gitattributes_lf(self, root: str) -> None:
        """INFO when .gitattributes lacks `* text=auto eol=lf` (/wiki:init writes it;
        an older wiki lacks it, and its Windows commits warn about CRLF)."""
        ga = root + "/.gitattributes"
        have = {" ".join(ln.split()) for ln in _grep_lines(ga)} if os.path.isfile(ga) else set()
        if "* text=auto eol=lf" not in have:
            self.info("`.gitattributes` lacks `* text=auto eol=lf`; without it Windows commits warn "
                      "\"LF will be replaced by CRLF\". Add the line")

    def save_config(self, root: str) -> None:  # noqa: C901, PLR0912  # docs/adr.md, 22
        """The save config (save.py checks it the same way) and the lines
        saving needs in .gitignore and .gitattributes."""
        f = wiki_settings.CONFIG
        gi = root + "/.gitignore"
        lacks = os.path.isfile(gi) and "!" + f not in {ln.rstrip("\r") for ln in _grep_lines(gi)}
        if lacks and git(root, "check-ignore", "-q", "--no-index", "--", f)[0] == 0:
            self.info("`.gitignore` lacks `!%s`, so it can't be committed; add the line before turning "
                      "saving or cloud sessions on" % f)
        if not os.path.isfile(root + "/" + f):
            self.info("saving to the wiki's remote is off (no `%s`)" % f)
            return
        try:
            cfg = json.loads(read_text(root + "/" + f))
        except ValueError as e:
            self.fail("`%s` is not valid JSON: %s" % (f, e), "correct it (you, not Claude)")
            cfg = None
        if cfg is not None and not isinstance(cfg, dict):
            self.fail("`%s` is invalid: not a JSON object" % f, "correct it (you, not Claude)")
        elif cfg is not None and save.SECTION not in cfg:
            self.info("saving to the wiki's remote is off (no `save` section in `%s`)" % f)
            flat = save.flat_keys(cfg)
            if flat:
                self.fail("`%s` has %s at its top level, where saving ignores them"
                          % (f, " ".join("`%s`" % k for k in flat)),
                          "move them into a `save` object (you, not Claude): "
                          "`{\"save\": {\"enabled\": true, \"url\": ..., \"base\": ...}}`")
        elif cfg is not None:
            sec = cfg[save.SECTION]
            errs, unknown = save.validate(sec)
            if errs:
                self.fail("`%s` is invalid: %s" % (f, "; ".join(errs)), "correct it (you, not Claude)")
            if unknown:
                self.info("`%s` has unknown key(s) %s; saving ignores them"
                          % (f, " ".join("`%s`" % k for k in unknown)))
            if not errs and isinstance(sec, dict):
                if sec.get("enabled") is True:
                    self.ok("saving is on: `%s` at %s" % (sec["base"], sec["url"]))
                    ga = root + "/.gitattributes"
                    have = {" ".join(ln.split()) for ln in _grep_lines(ga)} if os.path.isfile(ga) else set()
                    if "wiki/log.md merge=union" not in have:
                        self.info("`.gitattributes` lacks `wiki/log.md merge=union`; without it every merge "
                                  "with the remote conflicts in `wiki/log.md`. Add the line (saving it "
                                  "needs your permission once)")
                else:
                    self.info("saving to the wiki's remote is off (`save.enabled` is false in `%s`)" % f)
        if f in self.files and f in self.dirty:
            self.fail("`%s` has uncommitted changes" % f, "review them, then `git add -- %s && git commit` "
                      "(you, not Claude); saving reads only the committed config" % f)
        elif f in self.files:
            self.ok("`%s` is committed" % f)
        else:
            self.fail("`%s` isn't committed" % f, "`git add -- %s && git commit` (you, not Claude); "
                      "saving reads only the committed config" % f)

    def run(self) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
        root = self.root
        instances = contract.instances(root)

        # 1. Layout.
        for d in ("raw", "wiki", "outputs", "templates"):
            if os.path.isdir("%s/%s" % (root, d)):
                self.ok("folder `%s/` exists" % d)
            else:
                self.fail("folder `%s/` is missing" % d, "re-run /wiki:init, or create it")
        for f in ("raw/sync-log.md", "wiki/index.md", "wiki/log.md", "CLAUDE.md", ".gitignore"):
            if os.path.isfile("%s/%s" % (root, f)):
                self.ok("`%s` exists" % f)
            else:
                self.fail("`%s` is missing" % f, "re-run /wiki:init, or create it as described "
                          "in the wiki plugin's schema/wiki-layout.md")
        n: int | None  # also lint's error count below, None if it didn't run
        try:
            n = sum(1 for e in os.listdir(root + "/templates") if e.endswith(".md"))
        except OSError:
            n = 0
        if n > 0:
            self.ok("%d page template(s) in `templates/`" % n)
        else:
            where = "of the data model (ontology.md)" if os.path.isfile(root + "/ontology.md") else "named in CLAUDE.md"
            self.fail("no page templates in `templates/`", "add templates/<type>.md for each page type " + where)

        # 2. The plugin loads the shared schema at session start; CLAUDE.md
        # must not import it by path any more.
        cm = root + "/CLAUDE.md"
        if os.path.isfile(cm):
            old = [ln.replace("\r", "") for ln in _grep_lines(cm) if _SCHEMA_IMPORT.match(ln)]
            if not old:
                self.ok("CLAUDE.md has no schema imports (the plugin loads the schema)")
            else:
                self.fail("CLAUDE.md still imports the schema by path: %s" % " ".join(old),
                          "remove these lines; the wiki plugin loads the schema at session start")
            lines = [ln.rstrip("\r") for ln in _grep_lines(cm)]
            if _GUARD_HEADING not in lines or not any(_GUARD_MARKER in ln for ln in lines):
                self.info("CLAUDE.md lacks the `%s` section (the first one in /wiki:init's CLAUDE.md "
                          "template): without it a session the wiki plugin didn't load doesn't stop, and "
                          "none checks the guard with `{wiki} guard-canary`; add it as that template "
                          "words it, right after the title" % _GUARD_HEADING)

        # 3. Sync log: every last_checked line is a date or "never".
        log = root + "/raw/sync-log.md"
        if os.path.isfile(log):
            keys = 0
            for line in _read_lines(log):
                if line.endswith("\r"):
                    line = line[:-1]
                if not line.startswith("last_checked_") or ":" not in line:
                    continue
                keys += 1
                key, _, val = line.partition(":")
                val = _SPACE.sub("", val)
                if val != "never" and not _ok_date(val):
                    self.fail("`%s: %s` in raw/sync-log.md is neither a YYYY-MM-DD date nor "
                              "`never`" % (key, val), "correct the value")
            lines = _grep_lines(log)
            if not any(ln.startswith("last_checked_raw:") for ln in lines):
                self.fail("raw/sync-log.md has no `last_checked_raw` line (raw/ is always a "
                          "source)", "add `last_checked_raw: <date of the newest raw row in the "
                          "history, or never>`")
            for k in instances:
                if not any(ln.startswith("last_checked_%s:" % k) for ln in lines):
                    self.fail("source `%s` has no `last_checked_%s` line in raw/sync-log.md"
                              % (k, k), "add `last_checked_%s: never`" % k)
            if keys > 0:
                self.ok("raw/sync-log.md has %d source line(s)" % keys)
            else:
                self.fail("raw/sync-log.md has no `last_checked_<source>:` lines",
                          "add one line per source, value `never`")

        # 4. .gitignore.
        gi = root + "/.gitignore"
        if os.path.isfile(gi):
            have = {ln[:-1] if ln.endswith("\r") else ln for ln in _grep_lines(gi)}
            pats = [".obsidian/", ".claude/*", "!.claude/settings.json"]
            if instances:
                pats.append("!.claude/sources/")
            pats.append("!.claude/skills/")
            for pat in pats:
                if pat in have:
                    self.ok("`.gitignore` has `%s`" % pat)
                else:
                    self.fail("`.gitignore` lacks `%s`" % pat, "add the line `%s`" % pat)

        # 5. Project settings: plugin enabled, permissions from the template,
        # committed.
        st = root + "/.claude/settings.json"
        if not os.path.isfile(st):
            self.fail("`.claude/settings.json` is missing",
                      "paste the settings shown by /wiki:init, then commit it")
        else:
            text = read_text(st)
            if _ENABLED in _SPACE.sub("", text):
                self.ok("plugin `wiki@wiki-tools` is enabled")
            else:
                self.fail("plugin `wiki@wiki-tools` is not enabled", "run `claude plugin install "
                          "wiki@wiki-tools --scope project` in the wiki (Claude Code), or set "
                          "`\"enabledPlugins\": {\"wiki@wiki-tools\": true}` in `.claude/settings.json` "
                          "by hand (Copilot CLI reads the same line), then commit it")
            self.marketplace(text)
            tshown = os.environ.get("WIKI_CHECK_TEMPLATE") or \
                self.here + "/../templates/project-settings.json"
            tpath = sourcelib.native(tshown)
            if os.path.isfile(tpath):
                missing = "".join(" " + m.group(0) for ln in _grep_lines(tpath)
                                  for m in _TEMPLATE_RULE.finditer(ln)
                                  if m.group(0) not in text)
                if not missing:
                    self.ok("all permission rules from the template are present")
                else:
                    self.fail("permission rules missing from .claude/settings.json:%s" % missing,
                              "paste the settings shown by /wiki:init")
            else:
                self.info("settings template not found at %s; permissions not compared" % tshown)
            _, e = sourcelib.settings_rules(text)
            if e is not None:
                self.fail("`.claude/settings.json` is not valid JSON: %s" % e,
                          "fix it by hand (`{wiki} sources check-settings` shows where)")
            if instances:
                # A broader Read/Edit rule (e.g. the contract's own form)
                # covers a per-instance cache rule too.
                try:
                    miss_l, blocked_l, rec_l = sourcelib.settings_check(root, self.plugin, st)
                except sourcelib.ConnectorsError as e:
                    self.fail("source permission rules can't be checked: %s" % e,
                              "update or reinstall the wiki plugin (its sources/connectors.md)")
                except sourcelib.BindingMixError as e:
                    self.fail(str(e), "bind the instance again locally with /wiki:bind-reader %s" % e.key)
                else:
                    self.source_rules(root, miss_l, blocked_l, rec_l)
            self.stale(root, text)
            f = ".claude/settings.json"
            if f in self.files and f in self.dirty:
                self.fail("`%s` has uncommitted changes" % f, "review them, then `git add -- "
                          "%s && git commit` (you, not Claude)" % f)
            elif f in self.files:
                self.ok("`%s` is committed" % f)
            else:
                self.fail("`%s` isn't committed" % f, "`git add -- %s && git commit` "
                          "(you, not Claude)" % f)

        self.gitattributes_lf(root)

        # 5b. Saving to the wiki's remote (save): opt-in, so only a
        # config that is there can fail.
        self.save_config(root)

        # 5c. Cloud sessions: the `cloud` section of HEAD's settings file;
        # 5d. the wiki's allows in Copilot's saved approvals (INFO at most).
        for lvl, text, fix in wiki_settings.report(root) + copilot_allows.report(root, self.plugin, self.plugin_shown):
            if lvl == "FAIL":
                self.fail(text, fix)
            else:
                (self.ok if lvl == "OK" else self.info)(text)

        # 6. Sources in .claude/sources/: every instance valid, available,
        # committed.
        if not instances:
            self.info("no sources besides `raw/` (no files in `.claude/sources/instances/`)")
        plat = sources.platform()
        off = wiki_settings.off_here(root)  # no source runs here: said by 5c, so no advice per source
        for k in instances:
            f = ".claude/sources/instances/%s.md" % k
            t = contract.field("%s/%s" % (root, f), "type")
            ok, errs = self.errs(reader_checks.validate_instance, root, k, self.plugin)
            if ok:
                self.ok("source `%s` (type %s) is valid" % (k, t))
                c = contract.contract(root, t, self.plugin)
                plats = contract.list_(c, "platforms")
                if plat not in plats:
                    self.info("source `%s` (type %s) isn't available on %s; it supports %s"
                              % (k, t, plat, " ".join(plats)))
                elif (not off and contract.field(c, "access") == "filesystem"  # as sources.Wiki.no_reader
                      and (roots := contract.values("%s/%s" % (root, f), "roots"))
                      and not any(map(sources.here, roots))):
                    self.info("source `%s` (type %s) isn't available here: %s; to use it here, add this machine's "
                              "path to its roots: (drafted, installed with {wiki} install-source-file, committed), "
                              "see {wiki} sources contract %s" % (k, t, sources.NO_ROOT, t))
                why = readers.view(root, self.plugin, "%s/%s" % (root, f), c, readers.session()).out
                if why:
                    self.info("source `%s` (type %s) isn't available in this session: %s" % (k, t, why))
                newer = "".join(' "%s"' % it for it in reader_checks.newer_items("%s/%s" % (root, f)))
                if newer:
                    self.info("source `%s`: reader items this copy of the wiki plugin can't use yet (needs a "
                              "newer wiki plugin):%s; update the plugin, or correct a typo" % (k, newer))
                if contract.field(c, "access") == "tools" and not guard_copilot.instance_servers(root + "/" + f)[0]:
                    self.info("source `%s` isn't bound for Copilot: if the wiki is used there, bind it in Copilot "
                              "(`/wiki:bind-reader %s`) to open other servers' tools there" % (k, k))
                legacy = "".join(' "%s"' % r for r in sourcelib.legacy_allow("%s/%s" % (root, f)))
                if legacy:
                    self.info("source `%s`: `reader_allow` items no longer needed (a helper run as `{wiki} "
                              "...` needs no rule):%s; /wiki:bind-reader %s drops them" % (k, legacy, k))
            else:
                fix = "correct `%s` (you, not Claude)" % f
                if sourcelib.TABLE_ERR in errs:  # the plugin's pair table, not the file
                    fix = "update or reinstall the wiki plugin (its sources/connectors.md); for any other " \
                          "error listed, " + fix
                self.fail("source `%s` doesn't validate: %s" % (k, errs), fix)
            if f in self.files and f in self.dirty:
                self.fail("`%s` has uncommitted changes" % f, "review them, then `git add -- "
                          "%s && git commit` (you, not Claude)" % f)
            elif f in self.files:
                self.ok("`%s` is committed" % f)
            else:
                self.fail("`%s` isn't committed" % f, "`git add -- %s && git commit` "
                          "(you, not Claude)" % f)
        td = root + "/.claude/sources/types"
        try:
            types = sorted((e for e in os.listdir(td) if not e.startswith(".")),
                           key=contract._bytes_key)
        except OSError:
            types = []
        for t in types:
            c = "%s/%s/SOURCE.md" % (td, t)
            if not os.path.isfile(c):
                continue
            ok, errs = self.errs(reader_checks.validate_contract, c)
            if ok:
                self.ok("local source type `%s` is valid" % t)
            else:
                self.fail("local source type `%s` doesn't validate: %s" % (t, errs),
                          "correct `.claude/sources/types/%s/` (you, not Claude)" % t)
            for s in ["SOURCE.md"] + sourcelib.words(contract.list_(c, "scripts")):
                tf = ".claude/sources/types/%s/%s" % (t, s)
                if tf not in self.files:
                    self.fail("`%s` isn't committed" % tf, "`git add -- .claude/sources/types/%s "
                              "&& git commit` (you, not Claude)" % t)
                elif tf in self.dirty:
                    self.fail("`%s` has uncommitted changes" % tf, "review them, then `git add -- "
                              "%s && git commit` (you, not Claude)" % tf)
                if s.endswith(".sh") and any(re.fullmatch(  # the shape of sourcelib._SOURCE_SCRIPT
                        r"Bash\(bash (\S*/)?sources/types/%s/%s( \*)?\)" % (re.escape(t), re.escape(s)), r)
                        for r in contract.list_(c, "read_tools")):
                    self.info("local source type `%s`: `%s` also runs as `{wiki} run %s %s <arguments>`, from any "
                              "shell and with no permission rule; its contract can name that form and drop the "
                              "Bash rule" % (t, s, t, s))
                if s.endswith(".sh") and any(_LIB_SOURCE.search(ln) for ln in contract._lines(root + "/" + tf)):
                    self.fail("`%s` sources lib-source.sh, which the plugin no longer has" % tf,
                              "port it to Python on wrapperlib (`/new-source-type` in a wiki-tools session)")

        # 6b. Copilot's ad hoc read tools: a row that opens nothing is the plugin's to fix.
        for problem in sourcelib.copilot_reads(self.plugin)[1]:
            self.warn(problem + "; update or reinstall the wiki plugin")

        # 7. Structural lint (errors only; warnings are normal on a young wiki).
        if os.path.isdir(root + "/wiki"):
            # Read below only when n is not None, so after log_history returned;
            # bound on every path all the same.
            hist: list[lint.LogEdit] = []
            why = ""
            try:
                hist = lint.log_history(root)
                _, n = lint.report(root, self.plugin, hist)
                n -= len(hist)
            except (Die, sourcelib.GitBashPath) as e:  # a lint refusal (lint.Die is the shared Die)
                n, why = None, str(e)
            except Exception as e:  # named, so a bug in lint isn't hidden
                n, why = None, "internal error: %s: %s" % (type(e).__name__, e)
            if n == 0:
                self.ok("lint finds no structural errors")
            elif n is None:
                self.fail("lint didn't run (%s)" % " ".join(why.split()),
                          "run `{wiki} lint` and read its error")
            else:
                self.fail("lint finds %d structural error(s)" % n, "run /wiki:lint")
            if n is not None and hist:
                self.info("lint flags %d past commit(s) that rewrote `wiki/log.md`; not a setup "
                          "failure, restoring the lines won't clear it, the last ages out on %s"
                          % (len(hist), max(c.ages_out for c in hist)))

        # 8. Setup files committed.
        _, dirty = git(root, "status", "--porcelain", "--", "CLAUDE.md", "ontology.md", ".gitignore",
                       "raw/sync-log.md", "wiki/index.md", "wiki/log.md", "templates")
        if not dirty.strip("\n"):
            self.ok("setup files are committed")
        else:
            names: list[str] = []
            for ln in dirty.rstrip("\n").split("\n"):
                fs = [x for x in _AWK_FS.split(ln) if x]
                names.append(fs[1] if len(fs) > 1 else "")
            self.fail("uncommitted setup files: %s" % " ".join(names), "review and commit them")

        # 9. Markdown outside the layout: neither a source nor a page, so
        # lint, the index and ingest never see it. The wiki works with it.
        # Dot folders (.claude/sources/instances/ and the like) and dot files
        # aren't pages.
        stray = [f for f in self.files
                 if f.lower().endswith(".md") and f not in _ROOT_MD
                 and f.split("/", 1)[0] not in _LAYOUT_DIRS
                 and not any(p.startswith(".") for p in f.split("/"))]
        if stray:
            self.info("%d Markdown file(s) outside the wiki layout: %s. Move each to `work/` "
                      "(drafts) or `raw/` (source material), or delete it"
                      % (len(stray), " ".join("`%s`" % f for f in stray)))

        # 10. Python for the scripts (this check runs in it) and for the
        # hooks, which start their own (hooks_python).
        v = sys.version_info
        self.ok("the source scripts find Python %d.%d.%d %s"
                % (v[0], v[1], v[2], sys.executable.replace("\\", "/")))
        self.hooks_python()

        # 11. The plugin root: printed as the call
        # form names it (C:/..., never as bash spells it), so past
        # sourcelib.out's show().
        shown = len(self.out)
        self.plugin_root()

        sourcelib.out("## Wiki check: %s\n\nFailures: %d.\n\n%s"
                      % (root.rstrip("/").rsplit("/", 1)[-1], self.fails, "\n".join(self.out[:shown])))
        sys.stdout.buffer.write("".join(ln + "\n" for ln in self.out[shown:]).encode("utf-8", "surrogateescape"))
        return 0 if self.fails == 0 else 1


def _main(argv: list[str]) -> int:
    plugin = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
    if argv[:1] == ["--plugin"] and len(argv) > 1:
        plugin, argv = argv[1], argv[2:]
    return Check(plugin).run()


def main(argv: list[str]) -> int:
    return sourcelib.run_main("wiki-check", _main, argv)  # an internal error is never a pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
