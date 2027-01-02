"""wiki_check_model.py: wiki-check's rules on plain values. Through the
command, with the files and git calls it reads: test_wiki_check.py."""

import json

import pytest
from wikiplugin.guard import contract
from wikiplugin.lint.model import LogEdit
from wikiplugin.save import save
from wikiplugin.setup import wiki_check_model
from wikiplugin.setup.wiki_check_model import Finding, Source, Tracked


def levels(findings):
    return [f.level for f in findings]


def not_passed(findings):
    return [f for f in findings if f.level != "PASS"]


@pytest.mark.checks("wiki-check-model/failures")
def test_failures():
    assert wiki_check_model.failures([Finding(level, "x") for level in ("PASS", "FAIL", "WARN", "INFO", "FAIL")]) == 2


@pytest.mark.checks("wiki-check-model/reported-levels")
def test_reported():
    lines = [("OK", "a", ""), ("INFO", "b", ""), ("FAIL", "c", "d")]
    assert wiki_check_model.reported(lines) == [("PASS", "a", ""), ("INFO", "b", ""), ("FAIL", "c", "d")]


@pytest.mark.parametrize("status, want", [
    pytest.param(" M a b\0A  c\0", {"a b", "c"}, id="wiki-check-model/status-plain"),
    pytest.param("R  new\0old\0 M x\0", {"new", "old", "x"}, id="wiki-check-model/status-renamed"),
    pytest.param(" R new\0old\0", {"new", "old"}, id="wiki-check-model/status-renamed-worktree"),
    pytest.param("C  copy\0source\0 M x\0", {"copy", "x"}, id="wiki-check-model/status-copied"),
])
def test_changed_files(status, want):
    assert wiki_check_model.changed_files(status) - {""} == want


@pytest.mark.checks("wiki-check-model/committed")
def test_committed():
    tracked = Tracked(("a", "b"), frozenset("bc"))
    assert [wiki_check_model.committed(p, tracked, "; note") for p in "abc"] == [
        ("PASS", "`a` is committed", ""),
        ("FAIL", "`b` has uncommitted changes", "review them, then `git add -- b && git commit` (you, not Claude); note"),
        ("FAIL", "`c` isn't committed", "`git add -- c && git commit` (you, not Claude); note")]


@pytest.mark.checks("wiki-check-model/layout")
def test_layout():
    there = {*wiki_check_model.FOLDERS, *wiki_check_model.FILES}
    assert not_passed(wiki_check_model.layout(there, 1)) == []
    assert not_passed(wiki_check_model.layout(there - {"raw", "wiki/log.md"}, 0)) == [
        ("FAIL", "folder `raw/` is missing", "re-run /wiki:init, or create it"),
        ("FAIL", "`wiki/log.md` is missing",
         "re-run /wiki:init, or create it as described in the wiki plugin's schema/wiki-layout.md"),
        ("FAIL", "no page templates in `templates/`", "add templates/<type>.md for each page type named in CLAUDE.md")]


GUARD = "## Wiki guard\r\n\r\nWithout `Wiki guard: active`, stop.\r\n"


@pytest.mark.parametrize("text, want", [
    pytest.param(GUARD, ["PASS"], id="wiki-check-model/claude-md-clean"),
    pytest.param(GUARD + "see @x/schema/wiki-layout.md\n@x/schema/wiki-other.md", ["PASS"],
                 id="wiki-check-model/import-near-miss"),
    pytest.param(GUARD.replace("active", "on"), ["PASS", "INFO"], id="wiki-check/guard-section-no-marker"),
    pytest.param("#" + GUARD, ["PASS", "INFO"], id="wiki-check-model/guard-section-other-heading"),
    pytest.param(GUARD + "@x/schema/wiki-conventions.md", ["FAIL"], id="wiki-check-model/import"),
])
def test_claude_md(text, want):
    assert levels(wiki_check_model.claude_md(text)) == want


NO_RAW = ("FAIL", "raw/sync-log.md has no `last_checked_raw` line (raw/ is always a source)",
          "add `last_checked_raw: <date of the newest raw row in the history, or never>`")
NO_LINES = ("FAIL", "raw/sync-log.md has no `last_checked_<source>:` lines", "add one line per source, value `never`")


def _count(n):
    return ("PASS", "raw/sync-log.md has %d source line(s)" % n, "")


@pytest.mark.parametrize("text, want", [
    pytest.param("last_checked_raw: DAY\r\nlast_checked_a:never\nlast_checked_note\n", [_count(2)],
                 id="wiki-check-model/sync-log-clean"),
    pytest.param("last_checked_a: never\n", [NO_RAW, _count(1)], id="wiki-check/no-raw-line"),
    pytest.param("last_checked_raw: never\nlast_checked_ab: never\n",
                 [("FAIL", "source `a` has no `last_checked_a` line in raw/sync-log.md", "add `last_checked_a: never`"),
                  _count(2)], id="wiki-check-model/sync-log-name-in-full"),
    pytest.param("last_checked_raw: never\nlast_checked_a: soon, x\n",
                 [("FAIL", "`last_checked_a: soon,x` in raw/sync-log.md is neither a YYYY-MM-DD date nor `never`",
                   "correct the value"), _count(2)], id="wiki-check-model/sync-log-bad-value"),
    pytest.param("last_checked_a: never\nlast_checked_raw: never", [_count(2)], id="wiki-check-model/sync-log-no-newline"),
    pytest.param("last_checked_raw: never\nlast_checked_a: soon",
                 [("FAIL", "`last_checked_a: soon` in raw/sync-log.md is neither a YYYY-MM-DD date nor `never`",
                   "correct the value"), _count(2)], id="wiki-check-model/sync-log-bad-value-no-newline"),
    pytest.param("last_checked_raw: never\nlast_checked_a: never\nlast_checked_a.b: soon\n",
                 [("FAIL", ("`last_checked_a.b:` in raw/sync-log.md names no source: a key has only letters, "
                            "digits, `_` and `-`"), "correct the key, or remove the line"), _count(2)],
                 id="wiki-check-model/sync-log-key-with-dot"),
    pytest.param(" last_checked_raw: never\n",
                 [NO_RAW, ("FAIL", "source `a` has no `last_checked_a` line in raw/sync-log.md", "add `last_checked_a: never`"),
                  NO_LINES], id="wiki-check-model/sync-log-indented"),
])
def test_sync_log(text, want):
    assert wiki_check_model.sync_log(text, ["a"], {"DAY"}.__contains__) == want


IGNORE = ".obsidian/\r\n.claude/*\n!.claude/settings.json\n!.claude/skills/"


@pytest.mark.parametrize("text, instances, want", [
    pytest.param(IGNORE, [], [], id="wiki-check-model/gitignore-no-sources"),
    pytest.param(IGNORE, ["a"], ["!.claude/sources/"], id="wiki-check-model/gitignore-sources"),
    pytest.param(IGNORE.replace("!.claude/skills/", "!.claude/skills"), [], ["!.claude/skills/"],
                 id="wiki-check/gitignore-skills"),
])
def test_gitignore(text, instances, want):
    assert not_passed(wiki_check_model.gitignore(text, instances)) == [
        ("FAIL", "`.gitignore` lacks `%s`" % line, "add the line `%s`" % line) for line in want]


@pytest.mark.checks("wiki-check-model/plugin-enabled", "wiki-check/not-enabled-both-clients")
def test_plugin_enabled():
    assert wiki_check_model.plugin_enabled('{"enabledPlugins": {"wiki@wiki-tools" :\r\n\ttrue}}') == (
        "PASS", "plugin `wiki@wiki-tools` is enabled", "")
    assert wiki_check_model.plugin_enabled('{"enabledPlugins": {"wiki@wiki-tools": false}}') == (
        "FAIL", "plugin `wiki@wiki-tools` is not enabled",
        ("run `claude plugin install wiki@wiki-tools --scope project` in the wiki (Claude Code), or set "
        "`\"enabledPlugins\": {\"wiki@wiki-tools\": true}` in `.claude/settings.json` by hand (Copilot CLI reads the same "
        "line), then commit it"))


@pytest.mark.parametrize("settings, want", [
    pytest.param('{"extraKnownMarketplaces": {"wiki-tools": {}}}', [], id="wiki-check-model/marketplace"),
    pytest.param('{"extraKnownMarketplaces": {"other": {}}}', ["INFO"], id="wiki-check-model/marketplace-other"),
    pytest.param('{"extraKnownMarketplaces": ["wiki-tools"]}', ["INFO"], id="wiki-check-model/marketplace-a-list"),
    pytest.param("{", [], id="wiki-check-model/marketplace-not-json"),
])
def test_marketplace(settings, want):
    assert levels(wiki_check_model.marketplace(settings)) == want


@pytest.mark.checks("wiki-check-model/template-rules")
def test_template_rules():
    """The template's shell, Read and MCP rules, each quoted on one line."""
    template = '"Bash(a b)", "Read(./x)", "mcp__a_b", "Edit(./x)", "Bash(c\nd)"\n"env"'
    assert wiki_check_model.template_rules('"mcp__a_b"', template) == (
        "FAIL", 'permission rules missing from .claude/settings.json: "Bash(a b)" "Read(./x)"',
        "paste the settings shown by /wiki:init")
    assert wiki_check_model.template_rules(template, template).level == "PASS"


@pytest.mark.checks("wiki-check-model/source-rules")
def test_source_rules():
    present = ("PASS", "all permission rules of the sources' types are present", "")
    assert wiki_check_model.source_rules([], [], [], "") == [present]
    assert wiki_check_model.source_rules([], [("r", "d")], [("bound", True), ("not bound", False)], "") == [
        present, ("FAIL", 'source permission rules blocked by a deny rule in .claude/settings.json: "r" (deny "d")',
                  "remove or narrow those deny rules (deny wins over allow)"),
        ("WARN", "bound", ""), ("INFO", "not bound", "")]
    fix = "add them as `{wiki} sources settings` prints (allow: read and bookkeeping tools, deny: forbidden tools)"
    for note, tail in (("", ""), ("Cloud.", "; Cloud.")):
        assert wiki_check_model.source_rules(["a", "b"], [], [], note) == [
            ("FAIL", 'source permission rules missing from .claude/settings.json: "a" "b"', fix + tail)]


@pytest.mark.checks("wiki-check-model/gitattributes-lf")
def test_gitattributes_lf():
    """Any whitespace between the parts of the line, and nothing after it."""
    assert wiki_check_model.gitattributes_lf("*\ttext=auto   eol=lf\r\n") == []
    assert levels(wiki_check_model.gitattributes_lf("* text=auto eol=lf # all\n")) == ["INFO"]


CONFIG = {"enabled": True, "url": "ssh://git@example.com/w.git", "base": "main"}


def save_config(config, attributes="wiki/log.md  merge=union\n", name=contract.SAVE_SECTION):
    return wiki_check_model.save_config("F", config, attributes, name, save.flat_keys, save.validate)


@pytest.mark.parametrize("config, want", [
    pytest.param({"save": CONFIG, "later": 1}, [("PASS", "saving is on: `main` at ssh://git@example.com/w.git", "")],
                 id="wiki-check-model/save-on"),
    pytest.param([{"save": CONFIG}], [("FAIL", "`F` is invalid: not a JSON object", "correct it (you, not Claude)")],
                 id="wiki-check/save-not-object"),
    pytest.param({"save": True}, [("FAIL", "`F` is invalid: `save` must be a JSON object", "correct it (you, not Claude)")],
                 id="wiki-check/save-section-not-object"),
    pytest.param({"save": {**CONFIG, "enabled": False, "push": 1}},
                 [("INFO", "`F` has unknown key(s) `save.push`; saving ignores them", ""),
                  ("INFO", "saving to the wiki's remote is off (`save.enabled` is false in `F`)", "")],
                 id="wiki-check/save-unknown-key"),
    pytest.param({"save": {**CONFIG, "enabled": False}},
                 [("INFO", "saving to the wiki's remote is off (`save.enabled` is false in `F`)", "")],
                 id="wiki-check/save-disabled"),
    pytest.param({"later": {"x": 1}}, [("INFO", "saving to the wiki's remote is off (no `save` section in `F`)", "")],
                 id="wiki-check/save-no-section"),
])
def test_save_config(config, want):
    assert save_config(json.dumps(config)) == want


@pytest.mark.checks("wiki-check-model/save-no-union", "wiki-check-model/save-not-json",
                    "wiki-check/save-gitattributes-line")
def test_save_config_other():
    assert save_config(json.dumps({"save": CONFIG}), attributes="wiki/log.md merge=ours\n")[1:] == [
        ("INFO", ("`.gitattributes` lacks `wiki/log.md merge=union`; without it every merge with the remote conflicts in "
                  "`wiki/log.md`. Add the line (saving it needs your permission once)"), "")]
    found, = save_config("{enabled}")
    assert found.level == "FAIL" and found.text.startswith("`F` is not valid JSON: Expecting property name"), found


@pytest.mark.checks("wiki-check-model/save-section-name")
def test_save_config_reads_the_named_section():
    text = json.dumps({"other": CONFIG})
    assert levels(save_config(text, name="other")) == ["PASS"]
    assert save_config(text)[0].text == "saving to the wiki's remote is off (no `save` section in `F`)"


HERE = Source("k", "t", ("linux", "windows"), no_root="", no_reader="", newer=(), for_copilot=True, legacy=())
VALID = ("PASS", "source `k` (type t) is valid", "")


@pytest.mark.checks("wiki-check-model/source")
def test_source():
    assert wiki_check_model.source(HERE, "linux") == [VALID]
    away = Source("k", "t", ("linux", "windows"), "NO ROOT", "NO READER", ("a", "b"), for_copilot=False, legacy=("c",))
    root = ("INFO", ("source `k` (type t) isn't available here: NO ROOT; to use it here, add this machine's path to its "
            "roots: (drafted, installed with {wiki} install-source-file, committed), see {wiki} sources contract t"), "")
    rest = [
        ("INFO", "source `k` (type t) isn't available in this session: NO READER", ""),
        ("INFO", ("source `k`: reader items this copy of the wiki plugin can't use yet (needs a newer wiki plugin): "
         '"a" "b"; update the plugin, or correct a typo'), ""),
        ("INFO", ("source `k` isn't bound for Copilot: if the wiki is used there, bind it in Copilot "
         "(`/wiki:bind-reader k`) to open other servers' tools there"), ""),
        ("INFO", ("source `k`: `reader_allow` items no longer needed (a helper run as `{wiki} ...` needs no rule): "
         '"c"; /wiki:bind-reader k drops them'), "")]
    assert wiki_check_model.source(away, "linux") == [VALID, root, *rest]
    # On another platform a root wouldn't help.
    platform = ("INFO", "source `k` (type t) isn't available on macos; it supports linux windows", "")
    assert wiki_check_model.source(away, "macos") == [VALID, platform, *rest]


@pytest.mark.checks("wiki-check-model/invalid-source")
def test_invalid_source():
    fix = "correct `f.md` (you, not Claude)"
    assert wiki_check_model.invalid_source("k", "f.md", "e1;e2", pair_table=False) == (
        "FAIL", "source `k` doesn't validate: e1;e2", fix)
    assert wiki_check_model.invalid_source("k", "f.md", "e", pair_table=True).fix == (
        "update or reinstall the wiki plugin (its sources/connectors.md); for any other error listed, " + fix)


T = ".claude/sources/types/t/"


def type_file(name="f.sh", files=(T + "f.sh",), dirty=(), rules=(), text=""):
    return wiki_check_model.type_file("t", name, Tracked(tuple(files), frozenset(dirty)), rules, text.split("\n"))


@pytest.mark.checks("wiki-check-model/type-file-committed")
def test_type_file_committed():
    """The fix for a new file adds the type's whole folder."""
    assert type_file() == []
    assert type_file(files=()) == [
        ("FAIL", "`%sf.sh` isn't committed" % T, "`git add -- .claude/sources/types/t && git commit` (you, not Claude)")]
    assert type_file(dirty=[T + "f.sh"]) == [
        ("FAIL", "`%sf.sh` has uncommitted changes" % T,
         "review them, then `git add -- %sf.sh && git commit` (you, not Claude)" % T)]


@pytest.mark.parametrize("name, rule, hint", [
    pytest.param("f.sh", "Bash(bash .claude/sources/types/t/f.sh *)", True, id="wiki-check-model/run-hint"),
    pytest.param("f.sh", "Bash(bash sources/types/t/f.sh)", True, id="wiki-check-model/run-hint-no-arguments"),
    # Another script's rule with the same folder and file name, or the path as an argument: not this wrapper's.
    pytest.param("f.sh", "Bash(bash ~/.claude/skills/t/f.sh *)", False, id="wiki-check/run-hint-other-folder"),
    pytest.param("f.sh", "Bash(bash ~/tools/run.sh .claude/sources/types/t/f.sh *)", False,
                 id="wiki-check/run-hint-as-argument"),
    pytest.param("f.sh", "Bash(bash .claude/sources/types/t/fxsh *)", False, id="wiki-check-model/run-hint-dot"),
    pytest.param("f.py", "Bash(bash .claude/sources/types/t/f.py *)", False, id="wiki-check-model/run-hint-python"),
])
def test_type_file_run_hint(name, rule, hint):
    assert type_file(name, files=[T + name], rules=["Bash(x *)", rule]) == [
        ("INFO", ("local source type `t`: `f.sh` also runs as `{wiki} run t f.sh <arguments>`, from any shell and with "
         "no permission rule; its contract can name that form and drop the Bash rule"), "")][:hint]


@pytest.mark.parametrize("text, found", [
    pytest.param('#!/usr/bin/env bash\n  source "$HOME/x/lib-source.sh"\n', ["FAIL"],
                 id="wiki-check/local-sh-sources-lib-source-source"),
    pytest.param('#!/usr/bin/env bash\ncd "${0%/*}" && . ../lib-source.sh\n', ["FAIL"],
                 id="wiki-check/local-sh-sources-lib-source-after-and"),
    pytest.param("#!/usr/bin/env bash\nset -u; source lib-source.sh\n", ["FAIL"],
                 id="wiki-check/local-sh-sources-lib-source-after-semicolon"),
    pytest.param("# . lib-source.sh\necho . lib-source.sh\n. x; lib-source.sh", [], id="wiki-check-model/names-lib-source"),
])
def test_type_file_lib_source(text, found):
    assert levels(type_file(text=text)) == found


@pytest.mark.checks("wiki-check-model/lint-result")
def test_lint_result():
    """The commits lint counts as errors are no failure; the last one's date is the one that counts."""
    past = [LogEdit("h", "w", 1, day) for day in ("2026-10-02", "2026-11-03", "2026-10-30")]
    note = ("INFO", ("lint flags 3 past commit(s) that rewrote `wiki/log.md`; not a setup failure, restoring the lines "
            "won't clear it, the last ages out on 2026-11-03"), "")
    assert wiki_check_model.lint_result(3, past) == [("PASS", "lint finds no structural errors", ""), note]
    assert wiki_check_model.lint_result(5, past) == [("FAIL", "lint finds 2 structural error(s)", "run /wiki:lint"), note]
    assert wiki_check_model.lint_result(0, []) == [("PASS", "lint finds no structural errors", "")]


@pytest.mark.checks("wiki-check-model/setup-files")
def test_setup_files():
    assert wiki_check_model.setup_files("\n") == ("PASS", "setup files are committed", "")
    assert wiki_check_model.setup_files(" M CLAUDE.md\n?? templates/a.md\nD  wiki/log.md\n") == (
        "FAIL", "uncommitted setup files: CLAUDE.md templates/a.md wiki/log.md", "review and commit them")


@pytest.mark.checks("wiki-check/stray-markdown")
def test_stray_markdown():
    """Not the layout's folders, work/, dot folders and dot files, nor the root's own files."""
    in_place = ["CLAUDE.md", "README.md", "open-questions.md", "ontology.md", "work/deck.md", "raw/note.md", "wiki/a.md",
                "templates/x.md", "outputs/r.md", ".hidden.md", "notes/.drafts/x.md", "notes/a.txt"]
    assert wiki_check_model.stray_markdown(in_place) == []
    assert wiki_check_model.stray_markdown([*in_place, "draft.md", "notes/CLAUDE.md", "notes/mail.MD"]) == [
        ("INFO", ("3 Markdown file(s) outside the wiki layout: `draft.md` `notes/CLAUDE.md` `notes/mail.MD`. Move each to "
         "`work/` (drafts) or `raw/` (source material), or delete it"), "")]


@pytest.mark.parametrize("printed, level", [
    pytest.param("3.10.9 /p", "FAIL", id="wiki-check-model/python-below-floor"),
    pytest.param("3.11.0 /a b\r\n", "PASS", id="wiki-check-model/python-at-floor"),
    pytest.param("4.0.0 /p", "PASS", id="wiki-check-model/python-next-major"),
    pytest.param("Python was not found", "FAIL", id="wiki-check-model/python-other-output"),
])
def test_hooks_python(printed, level):
    assert wiki_check_model.hooks_python(printed, windows=False).level == level


@pytest.mark.checks("wiki-check-model/python-windows")
def test_hooks_python_windows():
    found = wiki_check_model.hooks_python("3.9.0 C:/p", windows=True)
    assert found == (
        "FAIL", "the hooks find Python 3.9.0 as `py -3` (C:/p), older than 3.11",
        ("install Python 3.11 or later from python.org, with its py launcher (a Python without the launcher, from conda, "
        "scoop or uv, needs the launcher installed too); until then the guard refuses every call and the SessionStart "
        "hooks fail"))
    assert wiki_check_model.hooks_python("", windows=True) == ("FAIL", "the hooks find no Python as `py -3`", found.fix)
