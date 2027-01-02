"""wiki_check.py: read-only setup check for a raw/wiki-layout wiki.

`wiki.py wiki-check` (docs/adr.md, 4). The controller: it reads the wiki, git,
the environment and the other modules' answers. The rules and their wording
are wiki_check_model.py's, the report's form wiki_check_view.py's.

  wiki.py wiki-check [--plugin DIR]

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

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

from wikiplugin.guard import contract
from wikiplugin.guard import copilot as guard_copilot
from wikiplugin.lint import lint
from wikiplugin.save import save
from wikiplugin.session import start as session_start
from wikiplugin.setup import cloud_hook_model, copilot_allows, wiki_check_model, wiki_check_view
from wikiplugin.setup.wiki_check_model import Finding, Tracked
from wikiplugin.shared import connectors, sourcelib, validation, wiki_settings
from wikiplugin.shared.sourcelib import Die, git, read_text
from wikiplugin.sources import permissions, reader_checks, readers, settings_json, sources

SETTINGS = ".claude/settings.json"
SETUP_FILES = ("CLAUDE.md", "ontology.md", ".gitignore", "raw/sync-log.md", "wiki/index.md", "wiki/log.md", "templates")
# Prints "<version> <path>" as UTF-8 on any Python 3.
_PY_PROBE = ("import sys; v = sys.version_info; sys.stdout.buffer.write(('%d.%d.%d %s' % "
             "(v[0], v[1], v[2], sys.executable.replace(chr(92), '/'))).encode('utf-8'))")


@dataclass(frozen=True)
class Setup:
    """The wiki checked, and the plugin that checks it."""
    root: str
    shown: str  # the plugin folder as given
    plugin: str  # its native form
    tracked: Tracked


def setup_of(shown: str) -> Setup:
    """The wiki around the current folder; Die outside a git repo."""
    # A //server/share or //?/ root is already native on Windows (no
    # Git Bash form): plugin_root fails it.
    plugin = shown if os.name == "nt" and shown.startswith("//") else sourcelib.native(shown)
    root = sourcelib.toplevel(".")
    if not root:
        if wiki_check_model.enables_plugin(read_text(SETTINGS)):
            raise Die("not inside a git repo, but `.claude/settings.json` here enables the wiki plugin: this wiki "
                      "isn't initialised yet. Run (or finish) `/wiki:init`.")
        raise Die("not inside a git repo; run from a wiki.")
    # One `ls-files` and one `status` a run, looked up per file (not a git call each).
    files = tuple(git(root, "ls-files", "-z")[1].split("\0")[:-1])
    return Setup(root, shown, plugin, Tracked(files, wiki_check_model.changed_files(
        git(root, "status", "--porcelain", "-z", "-uno")[1])))


def _file_text(path: str) -> str | None:
    """The file's text, None if there is no such file."""
    return read_text(path) if os.path.isfile(path) else None


def layout(root: str) -> list[Finding]:
    """1. Layout."""
    folders = {d for d in wiki_check_model.FOLDERS if os.path.isdir(f"{root}/{d}")}
    files = {f for f in (*wiki_check_model.FILES, wiki_check_model.ONTOLOGY) if os.path.isfile(f"{root}/{f}")}
    try:
        templates = sum(name.endswith(".md") for name in os.listdir(root + "/templates"))
    except OSError:
        templates = 0
    return wiki_check_model.layout(folders | files, templates)


def claude_md(root: str) -> list[Finding]:
    """2. CLAUDE.md."""
    text = _file_text(root + "/CLAUDE.md")
    return [] if text is None else wiki_check_model.claude_md(text)


def _is_date(value: str) -> bool:
    try:
        lint.parse_day(value)
    except ValueError:
        return False
    return True


def sync_log(root: str, instances: list[str]) -> list[Finding]:
    """3. Sync log."""
    text = _file_text(root + "/raw/sync-log.md")
    return [] if text is None else wiki_check_model.sync_log(text, instances, _is_date)


def gitignore(root: str, instances: list[str]) -> list[Finding]:
    """4. .gitignore."""
    text = _file_text(root + "/.gitignore")
    return [] if text is None else wiki_check_model.gitignore(text, instances)


def settings(s: Setup, instances: list[str]) -> list[Finding]:
    """5. Project settings: plugin enabled, permissions, committed."""
    text = _file_text(f"{s.root}/{SETTINGS}")
    if text is None:
        return [wiki_check_model.no_settings()]
    found = [wiki_check_model.plugin_enabled(text), *wiki_check_model.marketplace(text), _template_rules(s, text)]
    rules, error = settings_json.settings_rules(text)
    return [
        *found,
        *([] if error is None else [wiki_check_model.invalid_settings(error)]),
        *(_source_rules(s) if instances else []),
        *(_stale_rules(s, rules) if error is None else []),
        wiki_check_model.committed(SETTINGS, s.tracked)]


def _template_rules(s: Setup, text: str) -> Finding:
    shown = os.environ.get("WIKI_CHECK_TEMPLATE") or s.shown + "/scripts/../templates/project-settings.json"
    template = _file_text(sourcelib.native(shown))
    return wiki_check_model.no_template(shown) if template is None else wiki_check_model.template_rules(text, template)


def _source_rules(s: Setup) -> list[Finding]:
    # A broader Read/Edit rule (e.g. the contract's own form) covers a
    # per-instance cache rule too. Any other error is an internal one (exit 3),
    # never a pass.
    try:
        missing, blocked, recommended = permissions.settings_check(s.root, s.plugin, f"{s.root}/{SETTINGS}")
    except connectors.ConnectorsError as e:
        return [wiki_check_model.no_pair_table(str(e))]
    except connectors.BindingMixError as e:
        return [wiki_check_model.mixed_binding(str(e), e.key)]
    rules = [r for _, r in missing]
    pairs = connectors.wiki_pairs(s.root, s.plugin) if rules else {}
    return wiki_check_model.source_rules(
        rules, blocked, [(permissions.recommended_text(k, t, r), bound) for k, t, r, bound in recommended],
        wiki_settings.CLOUD_NOTE if any(connectors.is_cloud(r, pairs) for r in rules) else "")


def _stale_rules(s: Setup, rules: list[str]) -> list[Finding]:
    try:
        needed = permissions.needed_rules(s.root, s.plugin, cloud=True)
    except (connectors.ConnectorsError, connectors.BindingMixError):
        return []  # reported by _source_rules
    return wiki_check_model.stale_rules(permissions.stale_rules(needed, rules))


def save_config(root: str, tracked: Tracked, attributes: str) -> list[Finding]:
    """5b. Saving to the wiki's remote: opt-in, so only a config that is there can fail."""
    config = wiki_settings.CONFIG
    ignore, text = _file_text(root + "/.gitignore"), _file_text(f"{root}/{config}")
    ignored = (ignore is not None and wiki_check_model.lacks_exception(ignore, config)
               and git(root, "check-ignore", "-q", "--no-index", "--", config)[0] == 0)
    return [
        *([wiki_check_model.config_ignored(config)] if ignored else []),
        *([wiki_check_model.no_config(config)] if text is None else [
            *wiki_check_model.save_config(config, text, attributes, contract.SAVE_SECTION, save.flat_keys, save.validate),
            wiki_check_model.committed(config, tracked, "; saving reads only the committed config")])]


def cloud_hook(s: Setup) -> list[Finding]:
    """5c. The hook for a cloud session without the plugin, in a wiki with cloud sessions on."""
    text = _file_text(f"{s.root}/{SETTINGS}")
    if text is None or not wiki_settings.cloud(s.root).on:
        return []
    name = "/templates/cloud-hook.json"
    return cloud_hook_model.cloud_hook(text, read_text(s.plugin + name), s.shown + name)


def _joined(root: str, lines: list[str]) -> str | None:
    """Validation's errors on one line; None for none."""
    return ";".join(validation.relative(lines, root)) or None


def instance_sources(s: Setup, instances: list[str]) -> list[Finding]:
    """6. Sources in .claude/sources/instances/: valid, available, committed."""
    if not instances:
        return [wiki_check_model.no_sources()]
    platform = sources.platform()
    off = wiki_settings.off_here(s.root) is not None  # no source runs here: said by 5c, so no advice per source
    return [f for k in instances for f in _instance(s, k, platform, off=off)]


def _instance(s: Setup, key: str, platform: str, *, off: bool) -> list[Finding]:
    path = f".claude/sources/instances/{key}.md"
    errors = _joined(s.root, reader_checks.all_instance_errors(s.root, key, s.plugin))
    return [
        *(wiki_check_model.source(_source(s, key, f"{s.root}/{path}", off=off), platform) if errors is None else [
            wiki_check_model.invalid_source(key, path, errors, pair_table=connectors.TABLE_ERR in errors)]),
        wiki_check_model.committed(path, s.tracked)]


def _source(s: Setup, key: str, file: str, *, off: bool) -> wiki_check_model.Source:
    kind = contract.field(file, "type")
    c = contract.contract(s.root, kind, s.plugin)
    access = contract.field(c, "access")
    roots = contract.values(file, "roots") if access == "filesystem" and not off else []  # as sources.Wiki.no_reader
    return wiki_check_model.Source(
        key, kind, contract.list_(c, "platforms"),
        no_root=sources.NO_ROOT if roots and not any(map(sources.here, roots)) else "",
        no_reader=readers.view(s.root, s.plugin, file, c, readers.session()).out or "",
        newer=reader_checks.newer_items(file),
        for_copilot=access != "tools" or guard_copilot.instance_servers(file, c)[0],
        legacy=validation.legacy_allow(file))


def local_types(s: Setup) -> list[Finding]:
    """6. The wiki's own source types, .claude/sources/types/: valid, committed."""
    folder = s.root + "/.claude/sources/types"
    try:
        names = sorted((e for e in os.listdir(folder) if not e.startswith(".")), key=contract.bytes_key)
    except OSError:
        return []
    return [f for t in names if os.path.isfile(f"{folder}/{t}/SOURCE.md") for f in _local_type(s, f"{folder}/{t}", t)]


def _local_type(s: Setup, folder: str, name: str) -> list[Finding]:
    c = folder + "/SOURCE.md"
    valid = wiki_check_model.local_type(name, _joined(s.root, reader_checks.all_contract_errors(c)))
    read_tools = contract.list_(c, "read_tools")

    def bash_lines(file: str) -> list[str]:
        return contract.read_lines(f"{folder}/{file}") if file.endswith(".sh") else []

    return [valid, *(
        f for file in ("SOURCE.md", *sourcelib.words(contract.list_(c, "scripts")))
        for f in wiki_check_model.type_file(name, file, s.tracked, read_tools, bash_lines(file)))]


def lint_result(s: Setup) -> list[Finding]:
    """7. Structural lint (errors only; warnings are normal on a young wiki)."""
    if not os.path.isdir(s.root + "/wiki"):
        return []
    try:
        history = lint.log_history(s.root)
        _, errors = lint.report(s.root, s.plugin, history)
    except (Die, sourcelib.GitBashPath) as e:
        return [wiki_check_model.lint_failed(str(e))]
    except Exception as e:  # noqa: BLE001  # a bug in lint is named as this check's FAIL; the other checks still run
        return [wiki_check_model.lint_failed(f"internal error: {type(e).__name__}: {e}")]
    return wiki_check_model.lint_result(errors, history)


def scripts_python() -> Finding:
    """10. Python for the scripts: the one this check runs in."""
    return wiki_check_model.scripts_python(".".join(map(str, sys.version_info[:3])), sys.executable.replace("\\", "/"))


def hooks_python() -> Finding:
    """10. The Python the hooks start (hooks.json): `py -3` on Windows,
    `python3` elsewhere, found on PATH as the hook's shell finds it."""
    windows = os.name == "nt"
    exe = shutil.which("py" if windows else "python3")
    printed = b""
    if exe:
        try:
            r = subprocess.run([exe, *(["-3"] if windows else []), "-I", "-S", "-c", _PY_PROBE],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               timeout=30, check=False)
            printed = r.stdout if r.returncode == 0 else b""
        except (OSError, subprocess.SubprocessError):
            pass
    return wiki_check_model.hooks_python(printed.decode("utf-8", "replace"), windows=windows)


def plugin_root(s: Setup) -> Finding:
    """11. The plugin root as the session context names it, with its commit;
    a FAIL when no call can name it (save.call_root, as the context's header decides)."""
    root, why = save.call_root(s.shown)
    if why:
        return wiki_check_model.no_call_form(s.shown, why)
    return wiki_check_model.plugin_root(root, session_start.commit(s.plugin))


def checks(s: Setup) -> list[Finding]:
    """Checks 1 to 10, in the report's order."""
    root = s.root
    instances = contract.instances(root)
    attributes = _file_text(root + "/.gitattributes") or ""
    return [
        *layout(root),
        *claude_md(root),
        *sync_log(root, instances),
        *gitignore(root, instances),
        *settings(s, instances),
        *wiki_check_model.gitattributes_lf(attributes),
        *save_config(root, s.tracked, attributes),
        # 5c. Cloud sessions: the `cloud` section of HEAD's settings file;
        # 5d. the wiki's allows in Copilot's saved approvals (INFO at most).
        *wiki_check_model.reported(wiki_settings.report(root) + copilot_allows.report(root, s.plugin, s.shown)),
        *cloud_hook(s),
        *instance_sources(s, instances),
        *local_types(s),
        # 6b. Copilot's ad hoc read tools.
        *wiki_check_model.copilot_reads(connectors.copilot_reads(s.plugin)[1]),
        *lint_result(s),
        # 8. Setup files committed.
        wiki_check_model.setup_files(git(root, "status", "--porcelain", "--", *SETUP_FILES)[1]),
        # 9. Markdown outside the layout.
        *wiki_check_model.stray_markdown(s.tracked.files),
        scripts_python(),
        hooks_python()]


def _main(argv: list[str]) -> int:
    given, argv = contract.plugin_arg(argv)
    s = setup_of(contract.PLUGIN if given is None else given)
    findings, last = checks(s), plugin_root(s)
    failures = wiki_check_model.failures([*findings, last])
    sourcelib.out(wiki_check_view.text(s.root.rstrip("/").rsplit("/", 1)[-1], findings, failures))
    # The root as the call form names it (C:/..., never as bash spells it), so past sourcelib.out's show().
    sys.stdout.buffer.write(f"{wiki_check_view.line(last)}\n".encode("utf-8", "surrogateescape"))
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("wiki-check", _main, argv)  # an internal error is never a pass
