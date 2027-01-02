"""wiki_check_model.py: wiki-check's rules, as pure functions from a wiki's
files, git's lists and other modules' answers to findings. A finding's wording
stays with its rule. wiki_check.py reads the wiki, wiki_check_view.py has the
report's form.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, NamedTuple

from wikiplugin.shared.pagefacts import text_lines

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Mapping, Sequence

    from wikiplugin.lint.model import LogEdit

# A WARN is printed like a failure; the exit code stays as it is.
Level = Literal["PASS", "FAIL", "INFO", "WARN"]

FOLDERS = ("raw", "wiki", "outputs", "templates")
FILES = ("raw/sync-log.md", "wiki/index.md", "wiki/log.md", "CLAUDE.md", ".gitignore")
ONTOLOGY = "ontology.md"
# The settings template's marketplace entry: where a client that hasn't
# added the marketplace finds the plugin (a test checks the template).
MARKETPLACE = {"wiki-tools": {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}}
# The hooks' Python floor (wiki.py's FLOOR).
FLOOR = (3, 11)

_SCHEMA_IMPORT = re.compile(r"@.*/schema/wiki-(conventions|layout)\.md")
_LIB_SOURCE = re.compile(r"(^|&&|;|\|\|)[ \t]*(\.|source)[ \t][^;&|]*lib-source\.sh")
_TEMPLATE_RULE = re.compile(r'"(mcp__[A-Za-z_]+|Bash\([^"]*\)|Read\([^"]*\))"')
_PYTHON = re.compile(r"(\d+)\.(\d+)\.(\d+) (.+)")
_SPACE = re.compile(r"[ \t\n\v\f\r]")
_AWK_FS = re.compile(r"[ \t\n]+")
_ENABLED = '"wiki@wiki-tools":true'
# The guard section of /wiki:init's CLAUDE.md template.
_GUARD_HEADING = "## Wiki guard"
_GUARD_MARKER = "Wiki guard: active"
# Where a wiki's Markdown lives (schema/wiki-layout.md), and the root files
# that aren't pages.
_LAYOUT_DIRS = ("raw", "wiki", "outputs", "templates", "work")
_ROOT_MD = ("CLAUDE.md", "README.md", "open-questions.md", ONTOLOGY)
_LEVELS: Mapping[str, Level] = MappingProxyType({"OK": "PASS", "FAIL": "FAIL"})


class Finding(NamedTuple):
    level: Level
    text: str
    fix: str = ""  # a FAIL's


@dataclass(frozen=True)
class Tracked:
    """What git says of the wiki's files."""
    files: tuple[str, ...]
    dirty: frozenset[str]  # with uncommitted changes


@dataclass(frozen=True)
class Source:
    """A valid instance in .claude/sources/instances/, as this machine and session see it."""
    key: str
    type: str
    platforms: Sequence[str]
    no_root: str  # why none of its roots can be read here, "" if one can or it needs none
    no_reader: str  # why this session has no reader for it, "" if it has
    newer: Sequence[str]  # reader items this plugin doesn't know
    for_copilot: bool  # bound for Copilot, or in no need of it
    legacy: Sequence[str]  # `reader_allow` items that need no rule any more


def failures(findings: Iterable[Finding]) -> int:
    return sum(f.level == "FAIL" for f in findings)


def reported(lines: Iterable[tuple[str, str, str]]) -> list[Finding]:
    """The findings of another module's report(): (OK, INFO or FAIL, text, fix)."""
    return [Finding(_LEVELS.get(level, "INFO"), text, fix) for level, text, fix in lines]


def _code(names: Iterable[str]) -> str:
    return " ".join(f"`{n}`" for n in names)


def _rules(rules: Iterable[str]) -> str:
    return "".join(f' "{r}"' for r in rules)


# --- git's lists -------------------------------------------------------------

def changed_files(status: str) -> frozenset[str]:
    """The paths in `git status --porcelain -z`: `XY path`, or `XY new NUL old`
    for a rename (the old path changed too) or a copy (it didn't)."""
    changed: set[str] = set()
    entries = iter(status.split("\0"))
    for e in entries:
        changed.add(e[3:])
        if "R" in e[:2]:
            changed.add(next(entries, ""))
        elif "C" in e[:2]:
            next(entries, "")
    return frozenset(changed)


def _changed(path: str, note: str = "") -> Finding:
    return Finding("FAIL", f"`{path}` has uncommitted changes",
                   f"review them, then `git add -- {path} && git commit` (you, not Claude){note}")


def committed(path: str, tracked: Tracked, note: str = "") -> Finding:
    """note: what else a fix says."""
    if path not in tracked.files:
        return Finding("FAIL", f"`{path}` isn't committed", f"`git add -- {path} && git commit` (you, not Claude){note}")
    return _changed(path, note) if path in tracked.dirty else Finding("PASS", f"`{path}` is committed")


# --- 1 to 4: the layout and its files ----------------------------------------

def layout(there: Collection[str], templates: int) -> list[Finding]:
    """there: those of FOLDERS that are folders, and of FILES and ONTOLOGY
    that are files; templates: how many page templates."""
    where = "of the data model (ontology.md)" if ONTOLOGY in there else "named in CLAUDE.md"
    return [
        *(Finding("PASS", f"folder `{d}/` exists") if d in there else
          Finding("FAIL", f"folder `{d}/` is missing", "re-run /wiki:init, or create it") for d in FOLDERS),
        *(Finding("PASS", f"`{f}` exists") if f in there else
          Finding("FAIL", f"`{f}` is missing", "re-run /wiki:init, or create it as described in the wiki plugin's "
                  "schema/wiki-layout.md") for f in FILES),
        Finding("PASS", f"{templates} page template(s) in `templates/`") if templates else
        Finding("FAIL", "no page templates in `templates/`", f"add templates/<type>.md for each page type {where}")]


def claude_md(text: str) -> list[Finding]:
    """The plugin loads the schema at session start, so CLAUDE.md must not
    import it by path; and it needs /wiki:init's guard section."""
    lines = text_lines(text)
    old = [ln.replace("\r", "") for ln in lines if _SCHEMA_IMPORT.match(ln)]
    has_guard = _GUARD_HEADING in [ln.rstrip("\r") for ln in lines] and any(_GUARD_MARKER in ln for ln in lines)
    return [
        Finding("FAIL", f"CLAUDE.md still imports the schema by path: {' '.join(old)}",
                "remove these lines; the wiki plugin loads the schema at session start") if old else
        Finding("PASS", "CLAUDE.md has no schema imports (the plugin loads the schema)"),
        *([] if has_guard else [Finding(
            "INFO", f"CLAUDE.md lacks the `{_GUARD_HEADING}` section (the first one in /wiki:init's CLAUDE.md "
            "template): without it a session the wiki plugin didn't load doesn't stop, and none checks the guard "
            "with `{wiki} guard-canary`; add it as that template words it, right after the title")])]


def _last_checked(text: str) -> list[tuple[str, str]]:
    """(name, value without spaces) of the sync log's `last_checked_<source>:` lines that end in a newline."""
    rows = [ln.removesuffix("\r").partition(":") for ln in text.split("\n")[:-1]]
    return [(name, _SPACE.sub("", value)) for name, colon, value in rows if colon and name.startswith("last_checked_")]


def sync_log(text: str, instances: Iterable[str], is_date: Callable[[str], bool]) -> list[Finding]:
    """Each source has its line in raw/sync-log.md, and each line a date (is_date: a YYYY-MM-DD day) or `never`."""
    checked, lines = _last_checked(text), text_lines(text)

    def has_line(source: str) -> bool:
        return any(ln.startswith(f"last_checked_{source}:") for ln in lines)

    return [
        *(Finding("FAIL", f"`{name}: {value}` in raw/sync-log.md is neither a YYYY-MM-DD date nor `never`",
                  "correct the value") for name, value in checked if value != "never" and not is_date(value)),
        *([] if has_line("raw") else [Finding(
            "FAIL", "raw/sync-log.md has no `last_checked_raw` line (raw/ is always a source)",
            "add `last_checked_raw: <date of the newest raw row in the history, or never>`")]),
        *(Finding("FAIL", f"source `{k}` has no `last_checked_{k}` line in raw/sync-log.md",
                  f"add `last_checked_{k}: never`") for k in instances if not has_line(k)),
        Finding("PASS", f"raw/sync-log.md has {len(checked)} source line(s)") if checked else
        Finding("FAIL", "raw/sync-log.md has no `last_checked_<source>:` lines",
                "add one line per source, value `never`")]


def gitignore(text: str, instances: Collection[str]) -> list[Finding]:
    have = {ln.removesuffix("\r") for ln in text_lines(text)}
    wanted = [".obsidian/", ".claude/*", "!.claude/settings.json", *(["!.claude/sources/"] if instances else []),
              "!.claude/skills/"]
    return [Finding("PASS", f"`.gitignore` has `{line}`") if line in have else
            Finding("FAIL", f"`.gitignore` lacks `{line}`", f"add the line `{line}`") for line in wanted]


# --- 5: .claude/settings.json and .gitattributes -----------------------------

def enables_plugin(settings: str) -> bool:
    return _ENABLED in _SPACE.sub("", settings)


def no_settings() -> Finding:
    return Finding("FAIL", "`.claude/settings.json` is missing", "paste the settings shown by /wiki:init, then commit it")


def plugin_enabled(settings: str) -> Finding:
    if enables_plugin(settings):
        return Finding("PASS", "plugin `wiki@wiki-tools` is enabled")
    return Finding("FAIL", "plugin `wiki@wiki-tools` is not enabled",
                   "run `claude plugin install wiki@wiki-tools --scope project` in the wiki (Claude Code), or set "
                   "`\"enabledPlugins\": {\"wiki@wiki-tools\": true}` in `.claude/settings.json` by hand (Copilot CLI "
                   "reads the same line), then commit it")


def marketplace(settings: str) -> list[Finding]:
    """Without the template's marketplace entry, a machine without the
    marketplace can't find the plugin from the wiki."""
    try:
        data = json.loads(settings)
    except ValueError:
        return []  # invalid_settings says so
    known = data.get("extraKnownMarketplaces") if isinstance(data, dict) else None
    if isinstance(known, dict) and "wiki-tools" in known:
        return []
    return [Finding(
        "INFO", "`.claude/settings.json` has no `extraKnownMarketplaces.wiki-tools`, so a machine that hasn't "
        "added the marketplace can't find the plugin from the wiki, in Claude Code or Copilot CLI; add "
        f"`\"extraKnownMarketplaces\": {json.dumps(MARKETPLACE)}` at its top level, as the settings template has it, "
        "and commit it (you, not Claude)")]


def template_rules(settings: str, template: str) -> Finding:
    missing = [m.group() for ln in text_lines(template) for m in _TEMPLATE_RULE.finditer(ln) if m.group() not in settings]
    if not missing:
        return Finding("PASS", "all permission rules from the template are present")
    return Finding("FAIL", f"permission rules missing from .claude/settings.json: {' '.join(missing)}",
                   "paste the settings shown by /wiki:init")


def no_template(path: str) -> Finding:
    return Finding("INFO", f"settings template not found at {path}; permissions not compared")


def invalid_settings(why: str) -> Finding:
    return Finding("FAIL", f"`.claude/settings.json` is not valid JSON: {why}",
                   "fix it by hand (`{wiki} sources check-settings` shows where)")


def source_rules(missing: Collection[str], blocked: Collection[tuple[str, str]],
                 recommended: Iterable[tuple[str, bool]], cloud_note: str) -> list[Finding]:
    """The permission rules the sources' types need. blocked: (rule, the
    deny rule that covers it); recommended: (what a missing recommended rule
    costs, whether the instance binds the operation it serves: only then a
    WARN); cloud_note: where a missing cloud name goes, "" when none is."""
    note = f"; {cloud_note}" if cloud_note else ""
    denied = "".join(f' "{rule}" (deny "{by}")' for rule, by in blocked)
    return [
        Finding("FAIL", f"source permission rules missing from .claude/settings.json:{_rules(missing)}",
                "add them as `{wiki} sources settings` prints (allow: read and bookkeeping tools, deny: forbidden "
                f"tools){note}") if missing else
        Finding("PASS", "all permission rules of the sources' types are present"),
        *([Finding("FAIL", f"source permission rules blocked by a deny rule in .claude/settings.json:{denied}",
                   "remove or narrow those deny rules (deny wins over allow)")] if blocked else []),
        *(Finding("WARN" if bound else "INFO", text) for text, bound in recommended)]


def no_pair_table(why: str) -> Finding:
    return Finding("FAIL", f"source permission rules can't be checked: {why}",
                   "update or reinstall the wiki plugin (its sources/connectors.md)")


def mixed_binding(why: str, key: str) -> Finding:
    return Finding("FAIL", why, f"bind the instance again locally with /wiki:bind-reader {key}")


def stale_rules(stale: Collection[str]) -> list[Finding]:
    """Allow rules that no source uses any more, such as a launcher rule a call-form wrapper doesn't need."""
    return [Finding(
        "INFO", "allow rules in .claude/settings.json no longer needed (no source uses them; a script run as "
        f"`{{wiki}} ...` needs no rule):{_rules(stale)}; remove any that nothing else needs")] if stale else []


def _has_attribute(attributes: str, line: str) -> bool:
    return line in (" ".join(ln.split()) for ln in text_lines(attributes))


def gitattributes_lf(attributes: str) -> list[Finding]:
    if _has_attribute(attributes, "* text=auto eol=lf"):
        return []
    return [Finding("INFO", "`.gitattributes` lacks `* text=auto eol=lf`; without it Windows commits warn "
                    "\"LF will be replaced by CRLF\". Add the line")]


# --- 5b to 5d: the save config, other modules' reports -----------------------

def lacks_exception(gitignore: str, path: str) -> bool:
    return f"!{path}" not in [ln.rstrip("\r") for ln in text_lines(gitignore)]


def config_ignored(path: str) -> Finding:
    return Finding("INFO", f"`.gitignore` lacks `!{path}`, so it can't be committed; add the line before turning saving "
                   "or cloud sessions on")


def no_config(path: str) -> Finding:
    return Finding("INFO", f"saving to the wiki's remote is off (no `{path}`)")


def save_config(path: str, text: str, attributes: str, name: str,  # noqa: PLR0913  # docs/adr.md, 22
                flat_keys: Callable[[object], list[str]],
                validate: Callable[[object], tuple[list[str], list[str]]]) -> list[Finding]:
    """The section called name (`save`) of the settings file at path. flat_keys and
    validate are save.py's, so both read it the same way; attributes: .gitattributes."""
    correct = "correct it (you, not Claude)"
    try:
        config = json.loads(text)
    except ValueError as e:
        return [Finding("FAIL", f"`{path}` is not valid JSON: {e}", correct)]
    if config is None:
        return []
    if not isinstance(config, dict):
        return [Finding("FAIL", f"`{path}` is invalid: not a JSON object", correct)]
    if name not in config:
        flat = flat_keys(config)
        return [
            Finding("INFO", f"saving to the wiki's remote is off (no `save` section in `{path}`)"),
            *([Finding("FAIL", f"`{path}` has {_code(flat)} at its top level, where saving ignores them",
                       "move them into a `save` object (you, not Claude): "
                       "`{\"save\": {\"enabled\": true, \"url\": ..., \"base\": ...}}`")] if flat else [])]
    section = config[name]
    errors, unknown = validate(section)
    return [
        *([Finding("FAIL", f"`{path}` is invalid: {'; '.join(errors)}", correct)] if errors else []),
        *([Finding("INFO", f"`{path}` has unknown key(s) {_code(unknown)}; saving ignores them")] if unknown else []),
        *([] if errors else _saving(path, section, attributes))]


def _saving(path: str, section: Mapping[str, object], attributes: str) -> list[Finding]:
    """Whether a valid `save` section turns saving on."""
    if section["enabled"] is not True:
        return [Finding("INFO", f"saving to the wiki's remote is off (`save.enabled` is false in `{path}`)")]
    return [
        Finding("PASS", f"saving is on: `{section['base']}` at {section['url']}"),
        *([] if _has_attribute(attributes, "wiki/log.md merge=union") else [Finding(
            "INFO", "`.gitattributes` lacks `wiki/log.md merge=union`; without it every merge with the remote conflicts "
            "in `wiki/log.md`. Add the line (saving it needs your permission once)")])]


# --- 6: the sources ----------------------------------------------------------

def no_sources() -> Finding:
    return Finding("INFO", "no sources besides `raw/` (no files in `.claude/sources/instances/`)")


def _unavailable(s: Source, platform: str) -> list[Finding]:
    """On another platform the setup step for a root wouldn't help, so only that is said."""
    if platform not in s.platforms:
        return [Finding("INFO", f"source `{s.key}` (type {s.type}) isn't available on {platform}; it supports "
                        f"{' '.join(s.platforms)}")]
    if s.no_root:
        return [Finding("INFO", f"source `{s.key}` (type {s.type}) isn't available here: {s.no_root}; to use it here, "
                        "add this machine's path to its roots: (drafted, installed with {wiki} install-source-file, "
                        f"committed), see {{wiki}} sources contract {s.type}")]
    return []


def source(s: Source, platform: str) -> list[Finding]:
    return [
        Finding("PASS", f"source `{s.key}` (type {s.type}) is valid"),
        *_unavailable(s, platform),
        *([Finding("INFO", f"source `{s.key}` (type {s.type}) isn't available in this session: {s.no_reader}")]
          if s.no_reader else []),
        *([Finding("INFO", f"source `{s.key}`: reader items this copy of the wiki plugin can't use yet (needs a newer "
                   f"wiki plugin):{_rules(s.newer)}; update the plugin, or correct a typo")] if s.newer else []),
        *([] if s.for_copilot else [Finding(
            "INFO", f"source `{s.key}` isn't bound for Copilot: if the wiki is used there, bind it in Copilot "
            f"(`/wiki:bind-reader {s.key}`) to open other servers' tools there")]),
        *([Finding("INFO", f"source `{s.key}`: `reader_allow` items no longer needed (a helper run as `{{wiki}} ...` "
                   f"needs no rule):{_rules(s.legacy)}; /wiki:bind-reader {s.key} drops them")] if s.legacy else [])]


def invalid_source(key: str, path: str, errors: str, *, pair_table: bool) -> Finding:
    """pair_table: an error is the plugin's connector table's, not the file's."""
    fix = f"correct `{path}` (you, not Claude)"
    return Finding("FAIL", f"source `{key}` doesn't validate: {errors}",
                   "update or reinstall the wiki plugin (its sources/connectors.md); for any other error listed, "
                   f"{fix}" if pair_table else fix)


def local_type(name: str, errors: str | None) -> Finding:
    """errors: None for a valid one."""
    if errors is None:
        return Finding("PASS", f"local source type `{name}` is valid")
    return Finding("FAIL", f"local source type `{name}` doesn't validate: {errors}",
                   f"correct `.claude/sources/types/{name}/` (you, not Claude)")


def _runs_by_rule(kind: str, script: str, read_tools: Iterable[str]) -> bool:
    """A read_tools rule runs the script with bash (the shape of permissions._SOURCE_SCRIPT)."""
    rule = re.compile(rf"Bash\(bash (\S*/)?sources/types/{re.escape(kind)}/{re.escape(script)}( \*)?\)")
    return any(map(rule.fullmatch, read_tools))


def type_file(kind: str, name: str, tracked: Tracked, read_tools: Iterable[str], lines: Iterable[str]) -> list[Finding]:
    """One file of the local source type kind: committed and, for a .sh
    wrapper (lines: its text, for another file none), run in the call form and free of lib-source.sh."""
    path = f".claude/sources/types/{kind}/{name}"
    unsaved = [Finding("FAIL", f"`{path}` isn't committed",
                       f"`git add -- .claude/sources/types/{kind} && git commit` (you, not Claude)")
               ] if path not in tracked.files else [_changed(path)] if path in tracked.dirty else []
    if not name.endswith(".sh"):
        return unsaved
    return [
        *unsaved,
        *([Finding("INFO", f"local source type `{kind}`: `{name}` also runs as `{{wiki}} run {kind} {name} <arguments>`, "
                   "from any shell and with no permission rule; its contract can name that form and drop the Bash rule")]
          if _runs_by_rule(kind, name, read_tools) else []),
        *([Finding("FAIL", f"`{path}` sources lib-source.sh, which the plugin no longer has",
                   "port it to Python on wrapperlib (`/new-source-type` in a wiki-tools session)")]
          if any(map(_LIB_SOURCE.search, lines)) else [])]


def copilot_reads(problems: Iterable[str]) -> list[Finding]:
    """A row of the plugin's table that opens nothing is the plugin's to fix, so no failure of the wiki."""
    return [Finding("WARN", f"{p}; update or reinstall the wiki plugin") for p in problems]


# --- 7 to 9: lint, the setup files, Markdown outside the layout --------------

def lint_result(errors: int, history: Collection[LogEdit]) -> list[Finding]:
    """errors: lint's count, which includes one per commit of history. A
    past commit that rewrote wiki/log.md can't be undone, so it is no failure."""
    now = errors - len(history)
    return [
        Finding("FAIL", f"lint finds {now} structural error(s)", "run /wiki:lint") if now else
        Finding("PASS", "lint finds no structural errors"),
        *([Finding("INFO", f"lint flags {len(history)} past commit(s) that rewrote `wiki/log.md`; not a setup failure, "
                   "restoring the lines won't clear it, the last ages out on "
                   f"{max(c.ages_out for c in history)}")] if history else [])]


def lint_failed(why: str) -> Finding:
    return Finding("FAIL", f"lint didn't run ({' '.join(why.split())})", "run `{wiki} lint` and read its error")


def setup_files(status: str) -> Finding:
    """status: `git status --porcelain` of the setup files."""
    if not status.strip("\n"):
        return Finding("PASS", "setup files are committed")
    entries = [[x for x in _AWK_FS.split(ln) if x] for ln in status.rstrip("\n").split("\n")]
    names = [e[1] if len(e) > 1 else "" for e in entries]
    return Finding("FAIL", f"uncommitted setup files: {' '.join(names)}", "review and commit them")


def _is_stray(path: str) -> bool:
    parts = path.split("/")
    return (path.lower().endswith(".md") and path not in _ROOT_MD and parts[0] not in _LAYOUT_DIRS
            and not any(p.startswith(".") for p in parts))


def stray_markdown(files: Iterable[str]) -> list[Finding]:
    """Markdown outside the layout is neither a source nor a page, so lint,
    the index and ingest never see it; the wiki works with it. Dot folders
    (.claude/sources/instances/ and the like) and dot files aren't pages."""
    stray = [f for f in files if _is_stray(f)]
    return [Finding("INFO", f"{len(stray)} Markdown file(s) outside the wiki layout: {_code(stray)}. Move each to "
                    "`work/` (drafts) or `raw/` (source material), or delete it")] if stray else []


# --- 10 and 11: Python and the plugin root -----------------------------------

def scripts_python(version: str, path: str) -> Finding:
    return Finding("PASS", f"the source scripts find Python {version} {path}")


def hooks_python(printed: str, *, windows: bool) -> Finding:
    """printed: `<version> <path>` by the Python the hooks start, anything
    else when it is missing or fails. Without one of the floor or later every
    guarded call is refused and the SessionStart hooks fail."""
    label = "py -3" if windows else "python3"
    floor = ".".join(map(str, FLOOR))
    install = (f"install Python {floor} or later from python.org, with its py launcher (a Python without the launcher, "
               "from conda, scoop or uv, needs the launcher installed too)" if windows else
               f"install Python {floor} or later as `python3` on PATH")
    fix = f"{install}; until then the guard refuses every call and the SessionStart hooks fail"
    m = _PYTHON.fullmatch(printed.strip())
    if not m:
        return Finding("FAIL", f"the hooks find no Python as `{label}`", fix)
    major, minor, patch = map(int, m.group(1, 2, 3))
    version, path = f"{major}.{minor}.{patch}", m.group(4)
    if (major, minor) < FLOOR:
        return Finding("FAIL", f"the hooks find Python {version} as `{label}` ({path}), older than {floor}", fix)
    # Its path last: tests normalise "find Python <version> <path>".
    return Finding("PASS", f"the hooks find Python {version} {path}")


def plugin_root(root: str, commit: str) -> Finding:
    return Finding("INFO", f"plugin root `{root}`, commit `{commit}`")


def no_call_form(root: str, why: str) -> Finding:
    return Finding("FAIL", f"the plugin root {root} {why}, so no session can run the wiki's scripts (the session context "
                   "says no call is possible)",
                   "install the plugin's marketplace in a folder without a ' (on Windows, on a local drive), then "
                   "re-run wiki-check")
