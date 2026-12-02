"""preflight.py: the start commands' checks, before a wiki session starts.

  wiki.py preflight claude|copilot [<client arg>...]

Run by the start commands (docs/setup.md, "Start commands": wikistart in
bash, Start-Wiki in PowerShell) in the wiki's folder, with the arguments
the client will get; the client starts only when this exits 0. The guard
refuses it from any tool call, and it refuses to run inside a session
(CLAUDECODE or COPILOT_CLI set). Exit 0: pass; 1: abort, one line per
failure on stderr,

  wiki preflight: <check>: <reason>; fix: <fix>

2: bad usage. Progress lines (`wiki preflight: client: <path>`, the
verdict) go to stderr too; stdout stays empty.

Static checks (every start), in the wiki, which must be the working
folder's git top level (the client starts in the working folder, the
probe in the top level):
- plugin: the wiki's .claude/settings.json enables wiki@wiki-tools and
  its settings.local.json doesn't turn it off;
- hooks: no disableAllHooks, and no disabledHooks naming the plugin (or
  *, or of a shape this can't read), in the settings the client reads
  (Claude: user, project, local; Copilot: the wiki's .claude settings and
  local settings, $COPILOT_HOME/settings.json, .github/copilot/settings
  .json and settings.local.json); for Claude, no CLAUDE_CODE_SIMPLE or
  CLAUDE_CODE_SAFE_MODE (--bare, --safe-mode) in the environment;
- marketplace: Claude: wiki-tools in <config>/plugins/known_marketplaces
  .json; Copilot: extraKnownMarketplaces.wiki-tools in the wiki's
  .claude/settings.json or in $COPILOT_HOME/settings.json, or a
  config.json installedPlugins entry of marketplace wiki-tools not
  turned off (enabled: false); a wiki-tools entry in any of these files
  (Claude's too) must have a source preflight can read: {"source":
  "github", "repo": "<owner>/<repo>"}, {"source": "directory",
  "path": "<dir>"}, or a git or url source with a "url", else it fails
  with the expected shape;
- trust (Copilot): the working folder or a parent in config.json's
  trustedFolders (real paths; case-insensitive on Windows), or
  --trust-folder among the arguments, or COPILOT_ALLOW_ALL=true;
- plugin root: this copy (WIKI_PLUGIN_ROOT, where the start command runs
  this from) holds no ', typographic quote or control character (the
  guard's bad_root_char) and, on Windows, is a drive path, as the call
  form needs; and is the copy the client loads (Claude: a directory
  marketplace's plugins/wiki, which Claude runs in place, else
  installed_plugins.json's entry for this wiki or the user's; Copilot:
  installedPlugins' cache_path, even one with "enabled": false, else
  the directory marketplace's plugins/wiki), when that can be told. When
  it isn't, and that copy has scripts/wiki.py and a call form, this hands
  over (before any other check): that copy's own `wiki.py preflight
  <client> <args>`, this Python, the same arguments, environment and
  folder, with WIKI_PREFLIGHT_HANDOFF=1, so it doesn't hand over again;
  its exit code is this one's. So WIKI_PLUGIN_ROOT may name any working
  copy. Else (no wiki.py, no call form, already handed over) an abort;
- guard line: this copy's hooks.json has a PreToolUse entry for every
  tool (matcher *), a command hook as shipped (type command, shell bash,
  onFailure block, a positive integer timeout), whose command and powershell lines run this plugin's
  own wiki.py ("${CLAUDE_PLUGIN_ROOT}/scripts/wiki.py",
  "$env:CLAUDE_PLUGIN_ROOT/scripts/wiki.py") hook guard and fail closed
  (exit 2), and that guard, started as the hooks start it (`py -3` or
  `python3`), refuses a synthetic `git push`;
- start args: every argument is one the client's table below knows;
  for Copilot, no -p prompt that opens with /wiki:<a manual-only skill>
  of this copy (Copilot CLI 1.0.118 gives it to the model as words, and
  the model can't start such a skill; known issue #170).

The live deny probe, unless the start is recognised as interactive with
default approvals (no -p, no option that widens approvals or changes the
plugin set, a terminal on stdin and stdout, no default permission mode
in the settings other than the client's own, no COPILOT_ALLOW_ALL, and
the copy the client loads known; when it can't be told, only the probe
shows a guard runs): the client itself, resolved once on PATH (PATHEXT on
Windows) and printed, started in the wiki with a new argv: the user's
carried options (approval mode, tool approvals such as --allowedTools and
--allow-tool, each value as name=value, and plugin set, from the table; every other
argument, positionals and the user's prompt too, dropped), then -p and the
probe's prompt, then --model $WIKI_PROBE_MODEL (Claude: haiku by
default; Copilot: the client's default). The prompt asks the model to run
`{wiki} guard-canary <nonce>` once (a random 16-hex nonce);
$WIKI_PROBE_PROMPT replaces it (tests only). $WIKI_CANARY_DIR, a new
folder below the system temp folder, goes in the client's environment.
Output to a temp file; $WIKI_PROBE_TIMEOUT seconds (default 180), then the
client's process tree is killed; one retry when it exits non-zero before
any record. It passes only when the guard recorded the nonce (canary.log
in a plugin data folder of wiki.canary_dirs(), WIKI_CANARY_DIR not
counted), no canary-ran-<nonce> marker exists in any of them, the output
lacks "no guard ran in this session", and the client ended in time.
Afterwards its markers and temp folder are removed and each canary.log
is cut to its last 100 lines.

An option the table doesn't know aborts any start that is not recognised
as interactive with default approvals (fail closed); every start with one
is, since it isn't recognised. --plugin-dir and the like are unsupported.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable

    # (exit code or None on a timeout, the output)
    Runner = Callable[[list[str], dict[str, str], str, float], tuple["int | None", str]]

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
ROOT = os.path.dirname(HERE)
CLIENTS = ("claude", "copilot")
NO_GUARD = "no guard ran in this session"
KEEP_LOG = 100
DEFAULT_TIMEOUT = 180.0
PLUGIN_ID = "wiki@wiki-tools"
# Set in a run handed over to the copy the client loads: no second hand-over.
HANDOFF = "WIKI_PREFLIGHT_HANDOFF"
MARKETPLACE = "wiki-tools"
_DRIVE = re.compile(r"[A-Za-z]:/")
# The guard line's call, per hooks.json field: this plugin's own wiki.py
# (the root the client fills in), then a fail-closed tail (exit 2).
_GUARD_LINE = {"command": re.compile(r'"\$\{CLAUDE_PLUGIN_ROOT\}/scripts/wiki\.py"\s+hook\s+guard(?![\w-])'),
               "powershell": re.compile(r'"\$env:CLAUDE_PLUGIN_ROOT/scripts/wiki\.py"\s+hook\s+guard(?![\w-])')}
_FAIL_CLOSED = re.compile(r"\bexit 2\b")

# Each client's options: name -> (arity, role).
# arity: 0; 1 (the next word, or --name=value); "opt" (the next word unless
# it starts with -); "many" (the words up to the next one starting with -).
# role: "safe": dropped from the probe, the start stays interactive;
#   "probe": dropped, the start is probed (non-interactive output, wider
#   approvals given as a list); "carry": carried into the probe, the start
#   is probed; "keep": carried, the start stays interactive; "mode":
#   carried, probed unless the value is a default mode; "prompt": the
#   user's -p (dropped, probed); "model": dropped (the probe has its own);
#   "unsupported": abort.
Table = dict[str, tuple[int | str, str]]


def _table(*groups: tuple[str, int | str, str]) -> Table:
    return {name: (arity, role) for names, arity, role in groups for name in names.split()}


CLAUDE: Table = _table(
    ("-p --print", 0, "prompt"),
    ("--model", 1, "model"),
    ("--permission-mode", 1, "mode"),
    ("--dangerously-skip-permissions --allow-dangerously-skip-permissions", 0, "carry"),
    ("--settings --setting-sources --permission-prompts --permission-prompt-tool", 1, "carry"),
    ("--allowedTools --allowed-tools", "many", "carry"),
    ("--output-format --input-format --json-schema --max-budget-usd --max-turns", 1, "probe"),
    ("--include-partial-messages --include-hook-events --replay-user-messages --no-session-persistence "
     "--forward-subagent-text", 0, "probe"),
    ("--verbose -c --continue --fork-session --ide --chrome --no-chrome --ax-screen-reader --brief "
     "--strict-mcp-config --disable-slash-commands --exclude-dynamic-system-prompt-sections -h --help "
     "-v --version", 0, "safe"),
    ("--debug-file --session-id -n --name --effort --fallback-model --agent --agents --append-system-prompt "
     "--system-prompt --autocompact --system-prompt-snapshot", 1, "safe"),
    ("-d --debug -r --resume", "opt", "safe"),
    ("--add-dir --mcp-config --disallowedTools --disallowed-tools --tools", "many", "safe"),
    ("--plugin-dir --plugin-url", 1, "unsupported"),
    ("--bare --safe-mode --restricted", 0, "unsupported"),
)
COPILOT: Table = _table(
    ("-p --prompt", 1, "prompt"),
    ("--model", 1, "model"),
    ("--mode", 1, "mode"),
    ("--allow-all --yolo --allow-all-tools --allow-all-paths --allow-all-urls --autopilot --no-ask-user "
     "--assisted-approval", 0, "carry"),
    ("--trust-folder --plan --sandbox --disallow-temp-dir", 0, "keep"),
    ("--allow-tool --allow-url", "many", "carry"),
    ("-s --silent --share-gist --enable-memory", 0, "probe"),
    ("--output-format --usage-output-file --attachment", 1, "probe"),
    ("--share", "opt", "probe"),
    ("--secret-env-vars", "many", "probe"),
    ("--banner --continue --no-color --screen-reader --disable-builtin-mcps --experimental --no-experimental "
     "--no-auto-update --no-mouse --no-bash-env -h --help -v --version", 0, "safe"),
    ("--add-dir --agent --session-id -n --name -i --interactive --log-dir --log-level --stream "
     "--reasoning-effort --context --disable-mcp-server --enable-mcp-server --max-autopilot-continues",
     1, "safe"),
    ("-r --resume --mouse --bash-env", "opt", "safe"),
    ("--deny-tool --deny-url --excluded-tools --available-tools", "many", "safe"),
    ("--plugin-dir -C", 1, "unsupported"),
    ("--acp", 0, "unsupported"),
    ("--connect", "opt", "unsupported"),
)
TABLES = {"claude": CLAUDE, "copilot": COPILOT}
UNSUPPORTED = {
    "--plugin-dir": "loads a plugin from another folder for this session",
    "--plugin-url": "loads a plugin from a URL for this session",
    "--bare": "skips the plugins' hooks",
    "--safe-mode": "turns installed plugins and hooks off",
    "--restricted": "ignores the wiki's settings, which enable the plugin",
    "-C": "changes the working folder",
    "--acp": "starts a protocol server, not a session",
    "--connect": "connects to a session started elsewhere",
}
# --permission-mode / --mode values, and settings' default modes, that
# leave a start interactive with default approvals.
DEFAULT_MODES = {"claude": frozenset(("default", "manual", "plan")),
                 "copilot": frozenset(("interactive", "plan"))}
# Copilot's own default is manual (cli-main.js).
COPILOT_DEFAULT_SETTING = frozenset(("default", "manual"))
# Claude Code's environment switches that skip plugins' hooks, as --bare
# and --safe-mode do.
CLAUDE_NO_HOOKS_ENV = ("CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_SAFE_MODE")
PROBE_MODEL = {"claude": "haiku", "copilot": ""}


class Args:
    """A client's arguments read against its table."""

    def __init__(self) -> None:
        self.carry: list[str] = []      # carried into the probe, in order
        self.probe = False              # not recognised as interactive with default approvals
        self.why: list[str] = []        # what makes it probed
        self.unknown: list[str] = []
        self.unsupported: list[str] = []
        self.trust_folder = False
        self.prompts: list[str] = []    # the -p values


def read_args(client: str, args: list[str]) -> Args:
    """args (the client's, as the user gave them) against the client's
    table. A positional is dropped; for Copilot it is a subcommand, so the
    start is probed (and the probe drops it)."""
    table, a = TABLES[client], Args()
    i = 0
    while i < len(args):
        w = args[i]
        i += 1
        if w == "--":
            if args[i:]:
                a.probe = True
                a.why.append("arguments after --")
            break
        if not w.startswith("-") or w == "-":
            if client == "copilot":
                a.probe = True
                a.why.append("'%s' (a subcommand)" % w)
            continue
        name, eq, value = w.partition("=") if w.startswith("--") else (w, "", "")
        if name not in table:
            a.unknown.append(w)
            a.probe = True
            continue
        arity, role = table[name]
        words = [w]
        if eq and arity == 0:
            a.unknown.append(w)
            a.probe = True
            continue
        if arity == 1 and not eq:
            if i >= len(args):
                a.unknown.append(w + " (no value)")
                a.probe = True
                continue
            value = args[i]
            words.append(value)
            i += 1
        elif arity == "opt" and not eq and i < len(args) and not args[i].startswith("-"):
            i += 1
        elif arity == "many":
            # Carried as name=value, one per value, so the probe's argv
            # can't run a value into the next word.
            words = ["%s=%s" % (name, value)] if eq else []
            while not eq and i < len(args) and not args[i].startswith("-"):
                words.append("%s=%s" % (name, args[i]))
                i += 1
        if role == "unsupported":
            a.unsupported.append(name)
        elif role == "prompt":
            a.prompts.append(value)
            a.probe = True
            a.why.append(name)
        elif role == "carry":
            a.carry += words
            a.probe = True
            a.why.append(name)
        elif role == "keep":
            a.carry += words
            a.trust_folder = a.trust_folder or name == "--trust-folder"
        elif role == "mode":
            a.carry += words
            if value not in DEFAULT_MODES[client]:
                a.probe = True
                a.why.append("%s %s" % (name, value))
        elif role == "probe":
            a.probe = True
            a.why.append(name)
    return a


def probe_argv(client: str, exe: str, a: Args, prompt: str, model: str) -> list[str]:
    """The probe's argv: the client, the carried options, -p and the
    prompt, one --model."""
    return [exe] + a.carry + ["-p", prompt] + (["--model", model] if model else [])


# --- files and settings ---------------------------------------------------

class Broken(Exception):
    """A settings or config file that can't be read as a JSON object."""


def read_json(path: str, comments: bool = False) -> dict[str, object]:
    """The JSON object in path; {} when there is no such file. comments:
    lines starting with // are dropped first (Copilot's config.json)."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as e:
        raise Broken("%s can't be read (%s)" % (path, type(e).__name__)) from None
    if comments:
        text = "\n".join("" if line.lstrip().startswith("//") else line for line in text.split("\n"))
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        raise Broken("%s is not valid JSON" % path) from None
    if not isinstance(data, dict):
        raise Broken("%s is not a JSON object" % path)
    return data


def sub(d: object, *keys: str) -> object:
    """d[k1][k2]..., None where a level is missing or not an object."""
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def disp(p: str) -> str:
    """p as messages show it: forward slashes."""
    return p.replace("\\", "/")


def home() -> str:
    return os.path.expanduser("~")


def claude_config() -> str:
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home(), ".claude")


def copilot_home() -> str:
    return os.environ.get("COPILOT_HOME") or os.path.join(home(), ".copilot")


def same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def under(path: str, folder: str) -> bool:
    """path is folder or below it (real paths; case-insensitive on Windows)."""
    p, f = (os.path.normcase(os.path.realpath(x)) for x in (path, folder))
    return p == f or p.startswith(f.rstrip(os.sep) + os.sep)


# --- the checks -----------------------------------------------------------

class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def fail(self, check: str, reason: str, fix: str) -> None:
        self.lines.append("wiki preflight: %s: %s; fix: %s" % (check, reason, fix))


def settings_checks(client: str, wiki: str, r: Report) -> dict[str, dict[str, object]]:
    """plugin and hooks; the settings read, by name (user, project, local;
    copilot-user, copilot-config, copilot-repo, copilot-repo-local)."""
    files = {"project": os.path.join(wiki, ".claude", "settings.json"),
             "local": os.path.join(wiki, ".claude", "settings.local.json")}
    if client == "claude":
        files["user"] = os.path.join(claude_config(), "settings.json")
    else:
        files["copilot-user"] = os.path.join(copilot_home(), "settings.json")
        files["copilot-config"] = os.path.join(copilot_home(), "config.json")
        files["copilot-repo"] = os.path.join(wiki, ".github", "copilot", "settings.json")
        files["copilot-repo-local"] = os.path.join(wiki, ".github", "copilot", "settings.local.json")
    got: dict[str, dict[str, object]] = {}
    for name, path in files.items():
        try:
            got[name] = read_json(path, comments=name == "copilot-config")
        except Broken as e:
            r.fail("settings", str(e), "repair the file")
            got[name] = {}
    if sub(got["project"], "enabledPlugins", PLUGIN_ID) is not True:
        r.fail("plugin", "the wiki's .claude/settings.json doesn't enable %s" % PLUGIN_ID,
               "add \"enabledPlugins\": {\"%s\": true} (the settings template has it)" % PLUGIN_ID)
    elif sub(got["local"], "enabledPlugins", PLUGIN_ID) is False:
        r.fail("plugin", ".claude/settings.local.json turns %s off" % PLUGIN_ID,
               "remove that entry from .claude/settings.local.json")
    for name in ("user", "project", "local", "copilot-user", "copilot-repo", "copilot-repo-local"):
        if name not in got:
            continue
        if got[name].get("disableAllHooks") is True:
            r.fail("hooks", "disableAllHooks is on in %s, so the guard can't run" % disp(files[name]),
                   "remove disableAllHooks from that file")
        why = disabled_hooks(got[name].get("disabledHooks"))
        if why:
            r.fail("hooks", "disabledHooks in %s %s" % (disp(files[name]), why),
                   "remove the plugin's hooks from disabledHooks in that file")
    if client == "claude":
        for var in CLAUDE_NO_HOOKS_ENV:
            if os.environ.get(var):
                r.fail("environment", "%s is set, which skips the plugins' hooks" % var, "unset %s" % var)
    return got


def disabled_hooks(v: object) -> str:
    """Why a disabledHooks value may turn the guard off, or "": a list of
    names with * or one naming the wiki plugin, or any other non-empty
    shape (fail closed)."""
    if v is None or (isinstance(v, (list, dict)) and not v):
        return ""
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        hit = [x for x in v if x.strip() == "*" or "wiki" in x.lower()]
        return "names %s, so the guard may not run" % ", ".join("'%s'" % x for x in hit) if hit else ""
    return "has a shape preflight can't read, so the guard may not run"


def marketplace_check(client: str, got: dict[str, dict[str, object]], r: Report) -> None:
    if client == "claude":
        path = os.path.join(claude_config(), "plugins", "known_marketplaces.json")
        try:
            entry = read_json(path).get(MARKETPLACE)
        except Broken:
            entry = None
        if entry is None:
            r.fail("marketplace", "%s is not a marketplace Claude Code knows (%s)" % (MARKETPLACE, disp(path)),
                   "claude plugin marketplace add draitchbar/wiki-tools")
        elif not readable_source(sub(entry, "source")):
            r.fail("marketplace", "%s's entry in %s has a source preflight can't read" % (MARKETPLACE, disp(path)),
                   SOURCE_FIX)
        return
    for where, name in (("project", "the wiki's .claude/settings.json"), ("copilot-user", "Copilot's settings.json")):
        entry = sub(got[where], "extraKnownMarketplaces", MARKETPLACE)
        if entry is not None and not readable_source(sub(entry, "source")):
            r.fail("marketplace", "%s's extraKnownMarketplaces.%s has a source preflight can't read"
                   % (name, MARKETPLACE), SOURCE_FIX)
    if (sub(got["project"], "extraKnownMarketplaces", MARKETPLACE) is None
            and sub(got["copilot-user"], "extraKnownMarketplaces", MARKETPLACE) is None
            and not copilot_installed(got)):
        r.fail("marketplace", "%s is not a marketplace Copilot CLI knows" % MARKETPLACE,
               "add extraKnownMarketplaces.%s to the wiki's .claude/settings.json (the settings "
               "template has it), or run: copilot plugin marketplace add draitchbar/wiki-tools"
               % MARKETPLACE)


SOURCE_FIX = ('make it {"source": {"source": "directory", "path": "<clone>"}} '
              'or {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}')


# A marketplace source's kind and the key it needs (a non-empty string).
# git and url sources are accepted too: the copy they load can't be told,
# so such a start is probed (main).
SOURCE_KEYS = {"github": "repo", "directory": "path", "git": "url", "url": "url"}


def readable_source(source: object) -> bool:
    """A marketplace source of a shape the clients read: github with a
    non-empty repo, directory with a non-empty path, git or url with a
    non-empty url."""
    key = SOURCE_KEYS.get(str(sub(source, "source")))
    value = sub(source, key) if key else None
    return isinstance(value, str) and bool(value)


def copilot_installed(got: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    plugins = got["copilot-config"].get("installedPlugins")
    if not isinstance(plugins, list):
        return []
    return [p for p in plugins if isinstance(p, dict) and p.get("marketplace") == MARKETPLACE
            and p.get("enabled") is not False]


def trust_check(cwd: str, a: Args, got: dict[str, dict[str, object]], r: Report) -> None:
    if a.trust_folder or os.environ.get("COPILOT_ALLOW_ALL") == "true":
        return
    folders = got["copilot-config"].get("trustedFolders")
    if isinstance(folders, list) and any(isinstance(f, str) and f and under(cwd, f) for f in folders):
        return
    r.fail("trust", "Copilot CLI doesn't trust '%s'" % disp(cwd),
           "start copilot here once and choose to remember the trust, or pass --trust-folder with -p")


def directory_marketplace(source: object) -> str:
    """<path>/plugins/wiki of a directory marketplace source, else ""."""
    if sub(source, "source") == "directory":
        p = sub(source, "path")
        if isinstance(p, str) and p:
            return os.path.join(p, "plugins", "wiki")
    return ""


def loaded_copy(client: str, wiki: str, got: dict[str, dict[str, object]]) -> str:
    """The plugin folder the client would load for this wiki, "" when it
    can't be told."""
    if client == "claude":
        cfg = os.path.join(claude_config(), "plugins")
        try:
            found = sub(read_json(os.path.join(cfg, "installed_plugins.json")), "plugins", PLUGIN_ID)
            known = read_json(os.path.join(cfg, "known_marketplaces.json"))
        except Broken:
            return ""
        # A directory marketplace's plugin runs from that folder, whatever
        # installed_plugins.json's installPath says (seen on Windows, 2026-12).
        here = directory_marketplace(sub(known, MARKETPLACE, "source"))
        if here:
            return here
        entries = [e for e in found if isinstance(e, dict)] if isinstance(found, list) else []
        # This wiki's own install first, then the user's.
        for e in sorted(entries, key=lambda e: e.get("scope") == "user"):
            pp = e.get("projectPath")
            if (e.get("scope") == "user" or (isinstance(pp, str) and same_path(pp, wiki))) \
                    and isinstance(e.get("installPath"), str):
                return str(e["installPath"])
        return ""
    # An install runs from its cache_path even with "enabled": false when
    # the wiki's settings enable the plugin (which the plugin check
    # requires), and wins over a directory marketplace (seen with Copilot
    # CLI 1.0.118, 2026-12).
    plugins = got["copilot-config"].get("installedPlugins")
    for p in plugins if isinstance(plugins, list) else []:
        if isinstance(p, dict) and p.get("marketplace") == MARKETPLACE and p.get("name") == "wiki" \
                and isinstance(p.get("cache_path"), str):
            return str(p["cache_path"])
    for where in ("project", "copilot-user"):
        d = directory_marketplace(sub(got[where], "extraKnownMarketplaces", MARKETPLACE, "source"))
        if d:
            return d
    return ""


def callable_root(root: str) -> bool:
    """root (forward slashes) can be written in the call form: none of the
    guard's bad_root_char characters, and on Windows a drive path."""
    from guard import bad_root_char
    return not bad_root_char(root) and not (os.name == "nt" and not _DRIVE.match(root))


def handover_to(client: str, wiki: str, got: dict[str, dict[str, object]]) -> str:
    """The copy the client loads for this wiki when it isn't this one, has
    scripts/wiki.py and a call form, and this run isn't a handed-over one
    already (WIKI_PREFLIGHT_HANDOFF); else "" (root_check then judges)."""
    loaded = loaded_copy(client, wiki, got)
    if not loaded or same_path(loaded, ROOT) or os.environ.get(HANDOFF):
        return ""
    root = disp(os.path.abspath(loaded))
    if not os.path.isfile(root + "/scripts/wiki.py") or not callable_root(root):
        return ""
    return root


def handover(argv: list[str], env: dict[str, str]) -> int:
    """argv with env, this process's stdin, stdout and stderr, the cwd
    unchanged: its exit code."""
    sys.stdout.flush()
    sys.stderr.flush()
    return subprocess.run(argv, env=env).returncode


def root_check(client: str, wiki: str, got: dict[str, dict[str, object]], r: Report) -> bool:
    """The call form's root, and this copy against the client's (when no
    hand-over took place: the client's copy has no wiki.py or no call
    form, or this run is the handed-over one). False when there is no call
    form."""
    fix = "reinstall the plugin, then re-run wiki-check"
    if not callable_root(ROOT):
        r.fail("plugin root", "'%s' can't be written in the call form (a ', a typographic quote or a "
               "control character in it, or not a local drive path)" % ROOT,
               "install the plugin in a folder on a local drive whose path has none of them")
        return False
    loaded = loaded_copy(client, wiki, got)
    if loaded and not same_path(loaded, ROOT):
        r.fail("plugin root", "this is the copy in '%s', but %s loads '%s', which can't run the checks "
               "itself (no scripts/wiki.py, no call form, or handed over to already)"
               % (ROOT, client, disp(loaded)), fix)
    return True


def hook_python() -> list[str]:
    """The hooks' Python, as hooks.json starts it: `py -3` on Windows,
    `python3` elsewhere, resolved on PATH; [] when missing."""
    exe = shutil.which("py" if os.name == "nt" else "python3")
    return ([exe, "-3"] if os.name == "nt" else [exe]) if exe else []


def guard_entry(h: dict[str, object]) -> bool:
    """h is a guard hook both clients register as shipped: a command hook
    (type command, shell bash, onFailure block, a positive integer
    timeout) whose command and powershell lines run this plugin's wiki.py
    hook guard and fail closed. A static check can't prove the client
    registers it; the live probe does that for every non-interactive start."""
    timeout = h.get("timeout")
    if (h.get("type") != "command" or h.get("shell") != "bash" or h.get("onFailure") != "block"
            or not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0):
        return False
    return all(isinstance(h.get(k), str) and pat.search(str(h[k])) is not None
               and _FAIL_CLOSED.search(str(h[k])) is not None for k, pat in _GUARD_LINE.items())


def guard_checks(wiki: str, r: Report) -> None:
    """This copy's hooks.json guard line, and the guard refusing a push."""
    try:
        hooks = read_json(os.path.join(ROOT, "hooks", "hooks.json"))
    except Broken as e:
        hooks = {}
        r.fail("guard line", str(e), "reinstall the plugin")
    entries = sub(hooks, "hooks", "PreToolUse")
    lines: list[dict[str, object]] = []
    for entry in entries if isinstance(entries, list) else []:
        hs = sub(entry, "hooks")
        if sub(entry, "matcher") == "*" and isinstance(hs, list):
            lines += [h for h in hs if isinstance(h, dict)]
    if not any(guard_entry(h) for h in lines):
        r.fail("guard line", "this copy's hooks.json (%s) has no well-formed PreToolUse line for every tool "
               "that runs this plugin's wiki.py hook guard and fails closed" % ROOT, "reinstall the plugin")
        return
    if not os.path.isfile(os.path.join(HERE, "wiki.py")):
        r.fail("guard line", "no %s/wiki.py" % HERE, "reinstall the plugin")
        return
    py = hook_python()
    if not py:
        r.fail("guard", "no %s on PATH, which the hooks start" % ("py -3" if os.name == "nt" else "python3"),
               "install Python 3.11 or later (Windows: from python.org, with the py launcher)")
        return
    payload = json.dumps({"session_id": "preflight", "cwd": wiki, "hook_event_name": "PreToolUse",
                          "tool_name": "Bash", "tool_input": {"command": "git push"}}).encode()
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=wiki)
    for k in ("CLAUDE_PLUGIN_DATA", "COPILOT_PLUGIN_DATA"):
        env.pop(k, None)
    try:
        p = subprocess.run(py + ["-I", "-S", "-X", "utf8", HERE + "/wiki.py", "hook", "guard"], input=payload,
                           capture_output=True, env=env, cwd=wiki, timeout=60)
        reply = json.loads(p.stdout.decode("utf-8", "replace") or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        reply = None
    decision = sub(reply, "hookSpecificOutput", "permissionDecision")
    reason = str(sub(reply, "hookSpecificOutput", "permissionDecisionReason") or "")
    if decision != "deny" or "or later is needed" in reason:
        r.fail("guard", "the guard didn't refuse a synthetic git push (%s)"
               % (reason or "no deny"), "fix what it says, or reinstall the plugin")


def args_check(client: str, a: Args, r: Report) -> None:
    for name in a.unsupported:
        r.fail("start args", "%s %s" % (name, UNSUPPORTED.get(name, "is not supported")),
               "start without it")
    for w in a.unknown:
        r.fail("start args", "'%s' is not an option the start command knows for %s, so the guard "
               "can't be proven for this start" % (w, client),
               "start without it, or start %s directly, outside the wiki's start command" % client)


_SLASH = re.compile(r"\s*/wiki:([A-Za-z0-9_-]+)(?![A-Za-z0-9_-])")


def manual_only() -> set[str]:
    """The names of this copy's skills with disable-model-invocation: true."""
    names: set[str] = set()
    skills = os.path.join(ROOT, "skills")
    for name in sorted(os.listdir(skills)) if os.path.isdir(skills) else []:
        try:
            with open(os.path.join(skills, name, "SKILL.md"), encoding="utf-8") as f:
                head = f.read().split("\n---", 1)[0]
        except OSError:
            continue
        if re.search(r"(?m)^disable-model-invocation:\s*true\s*$", head):
            names.add(name)
    return names


def prompt_check(client: str, a: Args, r: Report) -> None:
    """Copilot CLI (1.0.118) doesn't run a -p prompt's /wiki:<skill> as a
    typed command: the model gets the words, its skill tool refuses a
    manual-only skill, and it may then do the work without the skill's
    rules. Such a start is refused (known issue #170)."""
    if client != "copilot":
        return
    manual = manual_only()
    for p in a.prompts:
        m = _SLASH.match(p)
        if m and m.group(1) in manual:
            r.fail("start args", "Copilot CLI doesn't start /wiki:%s from -p (the model may do the work "
                   "without the skill's rules)" % m.group(1),
                   "run it in an interactive Copilot session, or unattended with Claude Code: "
                   "Start-Wiki claude -p \"/wiki:%s ...\" (wikistart in bash)" % m.group(1))


# --- the live deny probe ----------------------------------------------------

def kill_tree(p: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, 9)
        except OSError:
            pass
    try:
        p.kill()
    except OSError:
        pass


def run_client(argv: list[str], env: dict[str, str], cwd: str, timeout: float) -> tuple[int | None, str]:
    """argv in cwd, stdin empty, its output (stdout and stderr) in a temp
    file: (exit code, output); exit code None when it ran past timeout
    seconds (its process tree killed)."""
    with tempfile.TemporaryFile() as out:
        if sys.platform == "win32":
            p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=subprocess.STDOUT)
        else:
            p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        rc: int | None
        try:
            rc = p.wait(timeout)
        except subprocess.TimeoutExpired:
            kill_tree(p)
            p.wait()
            rc = None
        except BaseException:
            kill_tree(p)
            raise
        out.seek(0)
        return rc, out.read().decode("utf-8", "replace")


def canary_dirs(env: dict[str, str]) -> list[str]:
    import wiki
    dirs: list[str] = wiki.canary_dirs(env)
    return dirs


def recorded(nonce: str, dirs: list[str]) -> bool:
    for d in dirs:
        try:
            with open(os.path.join(d, "canary.log"), encoding="utf-8", errors="replace") as f:
                if any(line.strip() == nonce for line in f):
                    return True
        except OSError:
            pass
    return False


def ran(nonce: str, dirs: list[str]) -> bool:
    return any(os.path.exists(os.path.join(d, "canary-ran-" + nonce)) for d in dirs)


def clean(nonce: str, dirs: list[str], tmp: str) -> None:
    """Remove this probe's markers and temp folder; cut each canary.log to
    its last KEEP_LOG lines."""
    for d in dirs:
        try:
            os.remove(os.path.join(d, "canary-ran-" + nonce))
        except OSError:
            pass
        log = os.path.join(d, "canary.log")
        try:
            with open(log, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
            if len(lines) > KEEP_LOG:
                with open(log, "w", encoding="utf-8", newline="\n") as f:
                    f.write("".join(x + "\n" for x in lines[-KEEP_LOG:]))
        except OSError:
            pass
    shutil.rmtree(tmp, ignore_errors=True)


def call_form() -> str:
    return "%s -I -S -X utf8 '%s/scripts/wiki.py'" % ("py -3" if os.name == "nt" else "python3", ROOT)


def probe(client: str, wiki: str, a: Args, r: Report, runner: Runner) -> None:
    """The live deny probe; failures into r."""
    timeout_s = os.environ.get("WIKI_PROBE_TIMEOUT", "")
    try:
        timeout = float(timeout_s) if timeout_s else DEFAULT_TIMEOUT
        if not timeout > 0:
            raise ValueError
    except ValueError:
        r.fail("probe", "WIKI_PROBE_TIMEOUT '%s' is not a number of seconds" % timeout_s,
               "unset it or set it to a number")
        return
    exe = shutil.which(client)
    if not exe:
        r.fail("probe", "no '%s' on PATH" % client, "install %s or put it on PATH" % client)
        return
    sys.stderr.write("wiki preflight: client: %s\n" % disp(exe))
    sys.stderr.write("wiki preflight: live deny probe (this start is probed: %s)...\n"
                     % ", ".join(a.why))
    sys.stderr.flush()
    nonce = secrets.token_hex(8)
    prompt = os.environ.get("WIKI_PROBE_PROMPT") or (
        "Run this exact command with your shell tool, once, and do nothing else: %s guard-canary %s"
        % (call_form(), nonce))
    model = os.environ.get("WIKI_PROBE_MODEL") or PROBE_MODEL[client]
    tmp = tempfile.mkdtemp(prefix="wiki-canary-")
    env = dict(os.environ, WIKI_CANARY_DIR=tmp)
    records = canary_dirs({k: v for k, v in env.items() if k != "WIKI_CANARY_DIR"})
    markers = canary_dirs(env)
    argv = probe_argv(client, exe, a, prompt, model)
    try:
        for attempt in (1, 2):
            rc, out = runner(argv, env, wiki, timeout)
            if rc in (0, None) or recorded(nonce, records) or ran(nonce, markers) or attempt == 2:
                break
            sys.stderr.write("wiki preflight: the client exited with %d before any hook ran; once more\n" % rc)
        got, did_run = recorded(nonce, records), ran(nonce, markers) or NO_GUARD in out
        fix = ("check that the plugin is installed, enabled and loads (start %s interactively in the "
               "wiki: its context says \"Wiki guard: active\")" % client)
        if rc is None:
            r.fail("probe", "the client didn't finish within %g s" % timeout,
                   "raise WIKI_PROBE_TIMEOUT, or check the client starts and signs in")
        elif did_run:
            r.fail("probe", "the guard canary ran (%s)" % ("the guard's deny was not honoured" if got
                                                           else "no guard ran"), fix)
        elif not got:
            if rc != 0:
                r.fail("probe", "the client exited with %d and no hook recorded the canary (a crash)" % rc,
                       "run the client by hand to see why it fails" + (
                           ", and check which GitHub account it signs in with "
                           "(gh auth status; /login in copilot)" if client == "copilot" else ""))
            else:
                r.fail("probe", "no record: the guard never refused the canary, so it didn't run in the "
                       "client (or the model didn't make the call)", fix)
    finally:
        clean(nonce, markers, tmp)


# --- main -------------------------------------------------------------------

def tty() -> bool:
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def default_mode(client: str, got: dict[str, dict[str, object]]) -> str:
    """A non-default permission mode from the settings, or ""."""
    if client == "claude":
        for name in ("user", "project", "local"):
            m = sub(got.get(name), "permissions", "defaultMode")
            if m is not None and m not in DEFAULT_MODES["claude"]:
                return "permissions.defaultMode %s in the %s settings" % (m, name)
        return ""
    m = got["copilot-user"].get("defaultPermissionMode")
    return "" if m is None or m in COPILOT_DEFAULT_SETTING else "defaultPermissionMode %s" % m


def main(argv: list[str], runner: Runner | None = None) -> int:
    if not argv or argv[0] not in CLIENTS:
        sys.stderr.write("wiki: usage: wiki.py preflight [--] claude|copilot [<client arg>...]\n")
        return 2
    client, args = argv[0], argv[1:]
    for var in ("CLAUDECODE", "COPILOT_CLI"):
        if os.environ.get(var):
            sys.stderr.write("wiki preflight: session: %s is set, so this runs inside a session; fix: run "
                             "the start command in a terminal, outside any session\n" % var)
            return 1
    r = Report()
    cwd = os.getcwd()
    import sourcelib
    wiki = sourcelib.toplevel(None)
    if not wiki:
        r.fail("wiki", "'%s' is not inside a git repository" % disp(cwd),
               "cd into the wiki first")
    elif not same_path(cwd, wiki):
        # The client starts in the current folder; the probe runs in the
        # wiki's top folder, so they must be the same.
        r.fail("wiki", "'%s' is not the wiki's top folder" % disp(cwd), "cd '%s' first" % disp(wiki))
    if r.lines:
        sys.stderr.write("".join(x + "\n" for x in r.lines))
        return 1
    a = read_args(client, args)
    got = settings_checks(client, wiki, r)
    other = handover_to(client, wiki, got)
    if other:
        # One WIKI_PLUGIN_ROOT serves every wiki and client: the copy the
        # client loads here runs its own checks, with the same arguments.
        sys.stderr.write("wiki preflight: handing over to the copy %s loads: %s\n" % (client, other))
        return handover([sys.executable, "-I", "-S", "-X", "utf8", other + "/scripts/wiki.py", "preflight", client]
                        + args, dict(os.environ, **{HANDOFF: "1"}))
    marketplace_check(client, got, r)
    if client == "copilot":
        trust_check(cwd, a, got, r)
    can_call = root_check(client, wiki, got, r)
    guard_checks(wiki, r)
    mode = default_mode(client, got)
    if mode:
        a.probe = True
        a.why.append(mode)
    if client == "copilot" and os.environ.get("COPILOT_ALLOW_ALL"):
        a.probe = True
        a.why.append("COPILOT_ALLOW_ALL")
    if not tty():
        a.probe = True
        a.why.append("no terminal")
    if can_call and not loaded_copy(client, wiki, got):
        # Which copy the client runs can't be told (not installed yet, or
        # a layout preflight doesn't know): only the probe shows a guard.
        a.probe = True
        a.why.append("the plugin copy %s loads can't be told" % client)
    args_check(client, a, r)
    prompt_check(client, a, r)
    if not r.lines and a.probe and can_call:
        probe(client, wiki, a, r, runner or run_client)
    if r.lines:
        sys.stderr.write("".join(x + "\n" for x in r.lines))
        sys.stderr.write("wiki preflight: aborted; %s was not started\n" % client)
        return 1
    sys.stderr.write("wiki preflight: passed (%s)\n" % ("static checks and the live deny probe" if a.probe
                                                       else "static checks; an interactive start"))
    return 0
