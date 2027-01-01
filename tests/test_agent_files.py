"""The files coding agents read (docs/adr.md, 9): rules and skills are
written once for Claude Code and Copilot CLI. CLAUDE.md only imports
AGENTS.md, which imports CONTRIBUTING.md; no instruction, skill or config files only
one agent reads; skills in .claude/skills/ have the frontmatter both need,
and a manual-only skill carries the guard line Copilot needs; the plugins'
skills have a name and a description, no Claude-only patterns (`!` lines, `${CLAUDE_PLUGIN_ROOT}`, script allow rules) and the guard line when manual-only."""

import json
import re
import subprocess

import pytest

from conftest import TESTS

REPO = TESTS.parent
SKILLS = sorted((REPO / ".claude" / "skills").glob("*/SKILL.md"))
ONE_AGENT_ONLY = [".github/copilot-instructions.md", ".github/instructions", ".github/skills",
                  ".github/agents", ".github/mcp.json", ".github/copilot/settings.json",
                  ".agents", "GEMINI.md", ".claude/CLAUDE.md"]


def frontmatter(path):
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "---", path
    end = lines.index("---", 1)
    fm = {}
    for line in lines[1:end]:
        k, sep, v = line.partition(":")
        if sep and not k.startswith(" "):
            fm[k.strip()] = v.strip()
    return fm, "\n".join(lines[end + 1:])


@pytest.mark.checks("agents/claude-imports-agents")
def test_claude_md_is_the_import():
    assert (REPO / "CLAUDE.md").read_bytes() == b"@AGENTS.md\n"


@pytest.mark.checks("agents/agents-imports-contributing")
def test_agents_md_imports_contributing():
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "@CONTRIBUTING.md" in agents.split("\n")
    size = len(agents.encode()) + (REPO / "CONTRIBUTING.md").stat().st_size
    assert size < 8192, "AGENTS.md with CONTRIBUTING.md is %d bytes; keep the rules short" % size


@pytest.mark.checks("agents/policy-once")
def test_policy_lives_in_contributing():
    contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    for phrase in ("core.hooksPath", "noreply", "--no-verify"):
        assert phrase in contributing and phrase not in agents, phrase


@pytest.mark.checks("agents/no-one-agent-files")
def test_no_one_agent_files():
    assert [p for p in ONE_AGENT_ONLY if (REPO / p).exists()] == []


@pytest.mark.checks("agents/no-symlinks")
def test_no_symlinks():
    out = subprocess.run(["git", "ls-files", "-s"], cwd=REPO, capture_output=True, check=True).stdout
    assert [ln for ln in out.decode().split("\n") if ln.startswith("120000 ")] == []


@pytest.mark.checks("agents/skills")
def test_skills():
    assert SKILLS
    for path in SKILLS:
        fm, body = frontmatter(path)
        name = path.parent.name
        assert fm.get("name") == name, path
        assert fm.get("description"), path
        if fm.get("disable-model-invocation") == "true":
            assert "Run only when the user typed `/%s`" % name in body, \
                "%s: manual-only, but no guard line (AGENTS.md, Agents)" % path


@pytest.mark.checks("agents/frontmatter-plain-scalars")
def test_frontmatter_plain_scalars():
    """Copilot CLI parses skill and agent frontmatter as strict YAML (Claude
    Code is lenient): an unquoted value with ': ', ' #' or a trailing ':'
    fails to load there (#142). Quote such a value."""
    paths = SKILLS + sorted(REPO.glob("plugins/*/skills/*/SKILL.md")) + sorted(REPO.glob("plugins/*/agents/*.md"))
    assert len(paths) > len(SKILLS)
    bad = []
    for path in paths:
        lines = path.read_text(encoding="utf-8").split("\n")
        assert lines[0] == "---", path
        for line in lines[1:lines.index("---", 1)]:
            key, sep, value = line.partition(":")
            value = value.strip()
            if not sep or key.startswith((" ", "-")) or not value or value[0] in "'\"[{|>":
                continue
            if ": " in value or " #" in value or value.endswith(":"):
                bad.append("%s: %s" % (path.relative_to(REPO), key))
    assert bad == []


@pytest.mark.checks("agents/plugin-agent-shell")
def test_plugin_agents_name_both_shells():
    """A plugin agent that names `Bash` (Claude Code's shell) also names
    `execute`, Copilot CLI's alias for its shell tools: `Bash` there means
    only the `bash` tool, which Windows lacks (its shell is `powershell`),
    #277. Claude Code ignores `execute`, a name it has no tool for; never
    `powershell`, which would give Claude's agents its PowerShell tool."""
    paths = sorted(REPO.glob("plugins/*/agents/*.md"))
    assert paths
    tools = {path.name: [t.strip() for t in frontmatter(path)[0].get("tools", "").split(",")] for path in paths}
    assert {name: t for name, t in tools.items() if "Bash" in t and "execute" not in t} == {}
    assert {name: t for name, t in tools.items() if {"powershell", "PowerShell", "shell"} & set(t)} == {}
    assert "Bash" in tools["source-researcher.md"] and "Bash" in tools["critic.md"]


PLUGIN_MD = sorted(REPO.glob("plugins/*/skills/**/*.md")) + sorted(REPO.glob("plugins/*/agents/*.md"))
# The core scripts a skill or contract may no longer name by path: the call
# form (`{wiki} <command>`) replaced them all (the plan's C3). Wrappers under
# sources/<type>/ and the sourced libraries are not core helpers.
CORE_SH = ("schema.sh", "cloud-update.sh", "sync-status.sh", "sources.sh", "lint.sh", "wiki-check.sh", "save.sh",
           "ocr.sh", "decode-download.sh", "file-snapshot.sh", "install-source-file.sh", "py-launch.sh")


def allowed_tools(path):
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "---", path
    head = lines[1:lines.index("---", 1)]
    if "allowed-tools:" not in head:
        return []
    items = []
    for line in head[head.index("allowed-tools:") + 1:]:
        if not line.startswith("  - "):
            break
        items.append(line[4:])
    return items


def split_md(path):
    """Frontmatter lines without the allowed-tools items, and the body."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return "", text
    head, _, body = text[4:].partition("\n---\n")
    return "\n".join(ln for ln in head.split("\n") if not ln.startswith("  - ")), body


@pytest.mark.checks("agents/marketplace-lists-plugins")
def test_marketplace_lists_every_plugin():
    """Each folder in plugins/ is a plugin, listed under its own name with
    the description its manifest has."""
    def shown(entry):
        return entry["name"], entry["description"]

    listed = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"]
    manifests = {p.parts[-3]: json.loads(p.read_text(encoding="utf-8"))
                 for p in REPO.glob("plugins/*/.claude-plugin/plugin.json")}
    assert set(manifests) == {"wiki", "wiki-context-mcp"}
    assert {e["source"]: shown(e) for e in listed} == {"./plugins/" + f: shown(m) for f, m in manifests.items()}
    assert all(m["name"] == f for f, m in manifests.items())


# Each plugin's manual-only skills; its skills' guard line names it.
MANUAL_ONLY = {"wiki": ["add-source", "audit", "clarify", "commit-themes", "ingest", "init", "lint"],
               "wiki-context-mcp": []}


@pytest.mark.checks("agents/plugin-skills")
def test_plugin_skills():
    """Each plugin's skills have the frontmatter both agents need (a name
    equal to the folder, a description) and, when manual-only, a body that
    starts with the guard line naming `/<plugin>:<name>` (AGENTS.md,
    Agents)."""
    manual = {}
    for path in sorted(REPO.glob("plugins/*/skills/*/SKILL.md")):
        fm, body = frontmatter(path)
        plugin, name = path.parts[-4], path.parent.name
        manual.setdefault(plugin, [])
        assert fm.get("name") == name, path
        assert fm.get("description"), path
        if fm.get("disable-model-invocation") == "true":
            manual[plugin].append(name)
            line = ("Run only when the user typed `/%s:%s`; if you loaded this skill yourself, "
                    "stop and ask whether to start it." % (plugin, name))
            assert body.lstrip("\n").startswith(line), "%s: manual-only, but the body doesn't start with the guard line" % path
    assert manual == MANUAL_ONLY


@pytest.mark.checks("agents/plugin-skills-neutral")
def test_plugin_skills_are_client_neutral():
    """No skill, sub-file or agent of a plugin uses a Claude-only pattern: a
    `!` command line, `${CLAUDE_PLUGIN_ROOT}` in the text (skills write
    `{plugin}` and `{wiki}`, which the session context defines), or an
    allowed-tools item naming a plugin script or source wrapper."""
    assert PLUGIN_MD
    bad = []
    for path in PLUGIN_MD:
        head, body = split_md(path)
        rel = str(path.relative_to(REPO))
        bad += ["%s: `!` line: %s" % (rel, ln) for ln in body.split("\n") if ln.startswith("!`")]
        if "${CLAUDE_PLUGIN_ROOT}" in head + body:
            bad.append("%s: ${CLAUDE_PLUGIN_ROOT}" % rel)
        if path.name == "SKILL.md":
            bad += ["%s: allowed-tools: %s" % (rel, i) for i in allowed_tools(path)
                    if re.search(r"scripts/|sources/|\.sh", i)]
    assert bad == []


def _named_core_scripts():
    """Where a skill, a sub-file, an agent, a standard contract, the schema or
    a template names a core `.sh` script, as a word anywhere (`ocr.sh`, not
    only `scripts/ocr.sh`): a list of "file: name". Allowed: `save.sh` in
    skills/save/SKILL.md, which explains the guard's text rule."""
    plugin = REPO / "plugins" / "wiki"
    names = set(CORE_SH) | {p.name for p in (plugin / "scripts").glob("*.sh")
                            if p.name != "run-wrapper.sh"}
    word = re.compile(r"(?<![\w.-])(%s)(?![\w-])" % "|".join(re.escape(n) for n in sorted(names)))
    paths = sorted(plugin.glob("skills/**/*.md")) + sorted(plugin.glob("agents/*.md")) +         sorted(plugin.glob("sources/*/SOURCE.md")) + sorted(plugin.glob("schema/*.md")) +         sorted(plugin.glob("templates/**/*.md"))
    return ["%s: %s" % (path.relative_to(REPO), name)
            for path in paths
            for name in sorted(set(word.findall(path.read_text(encoding="utf-8"))))
            if (path.relative_to(plugin).as_posix(), name) != ("skills/save/SKILL.md", "save.sh")]


@pytest.mark.checks("agents/no-core-sh-named")
def test_no_skill_or_contract_names_a_core_sh_script():
    """Every skill, contract and schema file reaches a core script through
    the call form (`{wiki} <command>`), which the guard allows without a
    skill's allowed-tools: none names a core `.sh` script (the guard-text mention of `save.sh` in the save skill aside), and no
    skill's allowed-tools item names a script (test_plugin_skills_are_client_neutral)."""
    assert _named_core_scripts() == []


@pytest.mark.checks("agents/review-texts")
def test_review_steps_look_for_what_the_prompts_write():
    """claude-review.yml's steps find a comment by the start of a line; each
    such text is one the prompts tell the agent to write, or the refactoring
    review would silently never run, or run on every push (docs/adr.md, 29)."""
    workflow = (REPO / ".github" / "workflows" / "claude-review.yml").read_text(encoding="utf-8")
    prompts = "".join(re.findall(r"^ +prompt: \|\n(.*?)^ +claude_args:", workflow, re.M | re.S))
    steps = "".join(re.findall(r"^        run: \|\n(.*?)(?=^ {0,8}\S|\Z)", workflow, re.M | re.S))
    texts = set(re.findall(r'\b(?:line|startswith)\("([^"]+)"\)', steps))
    assert texts == {"<!-- refactor-review -->", "⏸️ Guide withheld", "🔁 Guide unchanged", "## Reviewer guide", "### "}
    assert {t for t in texts if t not in prompts} == set()


RUBRIC_IDS = ["B1", "B2", "B3", "B4", "T1", "T2", "T3", "S1", "S2", "S3", "S4", "S5", "D1", "D2", "D3", "D4",
              "H1", "H2", "H3", "H4", "H5", "G1"]
RECORD = re.compile(
    r"<!-- review-record v=1 head=[0-9a-f]{7,40} rubric=[0-9a-f]{7,40} yes=(?P<yes>none|[A-Z]\d(?:,[A-Z]\d)*)"
    r"(?P<impact> blast=(?:none|contributors|one-source|all-wikis|guard|irreversible) risk=(?:low|medium|high))?"
    r" findings=(?P<findings>none|[^ ,]+(?:,[^ ,]+)*) -->")
FINDING = re.compile(r"(?P<number>[FL]\d+):(?P<id>[A-Z]\d):(?:open|fixed|filed|declined|withdrawn):[A-Za-z0-9._/@+-]+")


@pytest.mark.checks("agents/rubric-ids", "agents/rubric-record-examples")
def test_rubric_ids_and_record_examples():
    """The review rubric asks each question once, and its example record lines,
    one for CI and one for a local run, have the form a judge must copy."""
    rubric = (REPO / "docs" / "dev" / "review-rubric.md").read_text(encoding="utf-8")
    assert re.findall(r"^\| ([A-Z]\d+) \|", rubric, re.M) == RUBRIC_IDS

    lines = re.findall(r"^<!-- review-record .*$", rubric, re.M)
    ci, local = (RECORD.fullmatch(line) for line in lines)
    assert ci and local, lines
    assert ci["impact"] and not local["impact"]
    for record, prefix in ((ci, "F"), (local, "L")):
        findings = [FINDING.fullmatch(f) for f in record["findings"].split(",")]
        assert all(findings), record[0]
        numbers = [f["number"] for f in findings if f]
        assert all(n.startswith(prefix) for n in numbers) and len(set(numbers)) == len(numbers)
        yes = record["yes"].split(",")
        assert len(set(yes)) == len(yes)
        assert {f["id"] for f in findings if f} <= set(yes) <= set(RUBRIC_IDS)


# A model family or a model's id, as a word: the skills pick a tier, not a
# model (docs/dev/agent-pr-flow.md, "Models"). `GEMINI.md`, the file, isn't one.
MODEL_NAME = re.compile(r"\b(fable|opus|sonnet|haiku|gpt-?\d[\w.-]*|o\d-\w+|gemini(?!\.md)[\w.-]*)\b", re.IGNORECASE)


@pytest.mark.checks("agents/no-model-names")
def test_no_model_names():
    """The agent skills, their shared flow, the ADRs and the wiki plugin's
    text name no model: a named model stalls a run where the session doesn't
    offer it, and ties the files to one family. They name a tier; the
    coordinator maps it to a model the session offers. Records of what ran
    (live results, plans) are out of scope."""
    paths = SKILLS + sorted((REPO / ".claude" / "skills").glob("*/**/*.md")) + \
        [REPO / "docs" / "dev" / "agent-pr-flow.md", REPO / "docs" / "adr.md"] + \
        sorted((REPO / "docs" / "adr").glob("**/*.md")) + \
        sorted(REPO.glob("plugins/*/**/*.md"))
    assert {p.parent.name for p in paths} >= {"general", "wiki"}
    bad = ["%s:%d: %s" % (path.relative_to(REPO).as_posix(), n, m.group(0))
           for path in sorted(set(paths))
           for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1)
           for m in MODEL_NAME.finditer(line)]
    assert bad == []


@pytest.mark.checks("agents/skill-arguments-line")
def test_skills_say_where_the_arguments_are():
    """Copilot CLI shows a typed argument to the model only where the skill
    writes `$ARGUMENTS`, so a skill that takes one has a body line saying
    that this is it; in a heading it reads as part of the title."""
    plugin = sorted(REPO.glob("plugins/*/skills/*/SKILL.md"))
    checked, bad = 0, []
    for path in SKILLS + plugin:
        fm, body = frontmatter(path)
        if "argument-hint" not in fm:
            continue
        checked += 1
        name = ("%s:%s" % (path.parts[-4], path.parent.name)) if path in plugin else path.parent.name
        line = "Arguments: `$ARGUMENTS` (the text after `/%s`; empty when none was given)" % name
        if line not in body.split("\n"):
            bad.append(str(path.relative_to(REPO)))
    assert checked > 0
    assert bad == []
