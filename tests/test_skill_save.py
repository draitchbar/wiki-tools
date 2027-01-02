"""The skills that run the save command (docs/adr.md, 18): /wiki:save and
the unattended ingest. The forms they may run are fixed in their text (the
call form, `{wiki} save ...`; no allowed-tools entry names a script), and
the conflict rules live in one place, the save skill. Also what an
unattended ingest does when it may not read a file of the plugin."""

import json
import re

import pytest

from conftest import PLUGIN_P, TESTS, guard_verdict, posix
from test_guard import gbash, gw_read  # noqa: F401

PLUGIN = TESTS.parent / "plugins" / "wiki"
SKILLS = PLUGIN / "skills"
SAVE = "{wiki} save"
SAVE_CALL = re.compile(r"`(\{wiki\} save(?: [^`]*)?)`")


def _frontmatter(path):
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    assert m, "frontmatter"
    return m.group(1)


def _tools(path):
    return re.findall(r"^  - (.*)$", _frontmatter(path).split("allowed-tools:", 1)[1], re.M)


def _save_tools(path):
    """The save command forms a skill's text names in the call form, each
    once, in order. The anchor for the exact forms: --allow is never one."""
    forms = []
    for f in SAVE_CALL.findall(path.read_text(encoding="utf-8")):
        if f not in forms and " --allow" not in f:
            forms.append(f)
    return forms


@pytest.mark.checks("save-skill/frontmatter")
def test_save_skill_frontmatter():
    path = SKILLS / "save" / "SKILL.md"
    fm = _frontmatter(path)
    assert re.search(r"^name: save$", fm, re.M)
    assert "disable-model-invocation" not in fm, "model-invocable: an ingest offers it"
    # Exact forms only: --allow is never a form of the skill's own (the
    # guard asks when a refusal prints it), and the unattended forms belong
    # to ingest. No allowed-tools entry names a script.
    assert _save_tools(path) == [SAVE, SAVE + " --check"]
    assert not [t for t in _tools(path) if "save" in t]
    assert "Bash(git push" not in fm
    # Conflicts step 3 aborts a merge: the same exact form as ingest's.
    assert "Bash(git merge --abort)" in _tools(path)
    assert "Bash(git merge --abort)" in _tools(SKILLS / "ingest" / "SKILL.md")


@pytest.mark.checks("save-skill/ingest-forms")
def test_ingest_save_forms():
    path = SKILLS / "ingest" / "SKILL.md"
    assert _save_tools(path) == [SAVE + " --update --unattended", SAVE + " --unattended"]
    assert not [t for t in _tools(path) if "save" in t]
    text = path.read_text(encoding="utf-8")
    assert "--allow" not in text, "an unattended run can't answer a prompt"


@pytest.mark.checks("save-skill/no-other-skill")
def test_only_save_and_ingest_run_save():
    users = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md")
                   if _save_tools(p))
    assert users == ["ingest", "save"]
    # The old name appears only in the save skill's hard rule on what the guard matches.
    for p in SKILLS.rglob("*.md"):
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if "save.sh" in ln]
        if p.parent.name == "save" and p.name == "SKILL.md":
            assert all(ln.startswith("- The guard matches command text") or ln.startswith("description:") for ln in lines), (p, lines)
        else:
            assert lines == [], p


@pytest.mark.checks("save-skill/conflict-rules-once")
def test_conflict_rules_in_one_place():
    save = (SKILLS / "save" / "SKILL.md").read_text(encoding="utf-8")
    rules = save[save.index("## Conflicts"):]
    for f in ("`raw/sync-log.md`", "`open-questions.md`", "`wiki/index.md`", "`ontology.md`", "Anything else"):
        assert "| %s" % f in rules or "| Pages under `wiki/`, %s" % f in rules, f
    assert "| merge |" in rules and "git commit --no-edit" in rules
    assert "same date: keep the remote's state lines" in rules
    model = next(ln for ln in rules.splitlines() if ln.startswith("| `ontology.md`"))
    assert "always in an unattended run: `git merge --abort`" in model
    assert "Never migrate before the merge commit" in model
    ingest = (SKILLS / "ingest" / "SKILL.md").read_text(encoding="utf-8")
    assert "skills/save/SKILL.md" in ingest and "**Conflicts**" in ingest
    assert "| `raw/sync-log.md` |" not in ingest, "the rule table lives in the save skill only"
    assert "| `raw/state/*.tsv` |" not in ingest
    assert "| `raw/state/*.tsv` | Keep both sides' rows. Where both sides have a row for the same URI" in rules


@pytest.mark.checks("save-skill/ingest-state-paths")
def test_ingest_state_paths():
    ingest = (SKILLS / "ingest" / "SKILL.md").read_text(encoding="utf-8")
    raw = next(ln for ln in ingest.splitlines() if ln.startswith("**raw**:"))
    assert "leaving out `raw/state/` and `raw/sync-log.md`" in raw
    unattended = ingest[ingest.index("## Unattended"):]
    assert "git status --porcelain -- wiki raw/sync-log.md raw/state open-questions.md" in unattended


@pytest.mark.checks("unattended/plugin-file-refused")
def test_unattended_stops_without_a_plugin_file():
    ingest = (SKILLS / "ingest" / "SKILL.md").read_text(encoding="utf-8")
    unattended = ingest.split("\n## Unattended\n")[1].split("\n## ")[0]
    rule = next(ln for ln in unattended.splitlines() if "**A plugin file is refused:**" in ln)
    assert "the source fails before any reader call" in rule
    assert "names the file and the missing rule" in rule
    assert "Only for `reading-files.md` do plain text files go on" in rule
    assert "(a PDF, scan, Office file or image) makes the source fail" in rule


@pytest.mark.checks("unattended/plugin-read-rule")
def test_setup_gives_the_read_rule():
    """Read rules of the three forms, each ending in the plugin's folder; an
    absolute path needs two slashes."""
    setup = (TESTS.parent / "docs" / "setup.md").read_text(encoding="utf-8")
    after = setup.split("\nclaude -p \"/wiki:ingest all --unattended\" --permission-mode acceptEdits\n")[1].split("\n#### ")[0]
    assert set(re.findall(r"Read\(([^)]+)\)", after)) == {
        "~/.claude/plugins/cache/wiki-tools/wiki/**",
        "//home/<you>/wiki-tools/plugins/wiki/**",
        "//c/Users/<you>/wiki-tools/plugins/wiki/**"}
    assert "`~/.claude/settings.json`, not to the wiki's committed `.claude/settings.json`" in after


@pytest.mark.checks("save-skill/permission")
def test_permission_flow():
    save = (SKILLS / "save" / "SKILL.md").read_text(encoding="utf-8")
    perm = save[save.index("## Permission"):save.index("## Conflicts")]
    assert perm.index("`look:`") < perm.index("`run:` line")
    assert "plain **Yes**" in perm and "don't ask again" in perm
    # The way out where no call can be run: the guard's limits and the
    # word push are named.
    assert "50 paths or 2000 characters" in perm and "the word `push`" in perm
    run = save[save.index("## 1. Run it"):save.index("## Permission")]
    assert "never goes on to the permission call" in run
    assert "fresh `look:` line" in run
    assert "`resolved: <path>: <rule>`" in run
    assert perm.index("\nlook:") < perm.index("\ncommit:") < perm.index("\nrun:")
    assert "merge it, then delete the branch" in run


@pytest.mark.checks("save-skill/resolved")
def test_resolved_in_conflicts():
    save = (SKILLS / "save" / "SKILL.md").read_text(encoding="utf-8")
    rules = save[save.index("## Conflicts"):]
    assert "`resolved: <path>: <rule>`" in rules
    assert "`- <path>: <rule as save printed it>`" in rules


@pytest.mark.checks("save-skill/sync-status-unsaved")
def test_sync_status_names_unsaved():
    text = (SKILLS / "sync-status" / "SKILL.md").read_text(encoding="utf-8")
    assert "`unsaved:" in text and "`/wiki:save`" in text


@pytest.mark.checks("save-skill/init-lines")
def test_init_writes_save_lines():
    init = (SKILLS / "init" / "SKILL.md").read_text(encoding="utf-8")
    assert "!.claude/settings.wiki.json" in init
    assert "wiki/log.md merge=union" in init
    assert "## Turning saving on" in init
    # The config example nests the fields in the file's `save` section.
    on = init[init.index("## Turning saving on"):]
    assert re.search(r'"save": \{\s*"enabled": true,', on), on


def _guard(gw, guard_run, cmd):
    # Forward slashes, as test_guard spells the wiki: a native Windows path
    # put into the JSON text raw would hold invalid \ escapes.
    wiki = posix(gw(True))    # a repository: else the call form doesn't run
    return guard_run(gbash(cmd).replace("/home/u/wikis/mywiki", wiki), wiki)


@pytest.mark.parametrize("skill", [pytest.param(s, id="save-skill/forms-pass-guard-" + s) for s in ("save", "ingest")])
def test_allowed_forms_pass_guard(skill, gw_read, guard_run):  # noqa: F811
    """Each save form a skill may run, as the context's {wiki} line spells
    it with the plugin root filled in, is allowed by the guard (no refusal,
    no "ask")."""
    forms = [f.replace("{wiki}", "python3 -I -S -X utf8 '%s/scripts/wiki.py'" % PLUGIN_P)
             for f in _save_tools(SKILLS / skill / "SKILL.md")]
    assert forms
    for cmd in forms:
        r = _guard(gw_read, guard_run, cmd)
        verdict = guard_verdict(r)
        assert verdict[0] == "allow" and verdict[1] is not None, (cmd, r)    # the call form's JSON allow, not a silent pass


@pytest.mark.checks("save-skill/allow-asks")
def test_allow_call_asks(gw_read, guard_run):  # noqa: F811
    cmd = "python3 -I -S -X utf8 '%s/scripts/wiki.py' save --allow '.claude/settings.wiki.json' '.mcp.json' 'CLAUDE.md'" % PLUGIN_P
    r = _guard(gw_read, guard_run, cmd)
    assert r.rc == 0 and r.err == b""
    assert json.loads(r.out)["hookSpecificOutput"]["permissionDecision"] == "ask", r.out


# The diff forms the save skill's Permission step prescribes pass; the
# file forms they replace are refused (protected path, or "push").
@pytest.mark.parametrize("cmd,want", [pytest.param(c, w, id="save-skill/look-forms-" + n) for n, c, w in (
    ("diff-claude", "git diff 1a2b3c4 5d6e7f8 -- .claude", "allow"),
    ("log-claude", "git log --oneline 1a2b3c4..5d6e7f8 -- .claude", "allow"),
    ("diff-all", "git diff 1a2b3c4 5d6e7f8 -- .", "allow"),
    ("diff-templates", "git diff 1a2b3c4 5d6e7f8 -- templates", "allow"),
    ("file-settings-wiki", "git diff 1a2b3c4 5d6e7f8 -- .claude/settings.wiki.json", "deny"),
    ("file-mcp-json", "git diff 1a2b3c4 5d6e7f8 -- .mcp.json", "deny"),
    ("file-push-plan", "git diff 1a2b3c4 5d6e7f8 -- templates/push-plan.md", "deny"),
)])
def test_look_forms(cmd, want, gw_read, guard_run):  # noqa: F811
    assert guard_verdict(_guard(gw_read, guard_run, cmd))[0] == want
