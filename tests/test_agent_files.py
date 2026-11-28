"""The files coding agents read (docs/adr.md, 9): rules and skills are
written once for Claude Code and Copilot CLI. CLAUDE.md only imports
AGENTS.md, which imports CONTRIBUTING.md; no instruction, skill or config files only
one agent reads; skills in .claude/skills/ have the frontmatter both need,
and a manual-only skill carries the guard line Copilot needs; plugin
skills have a name and a description, and no frontmatter value Copilot's
strict YAML rejects."""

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


@pytest.mark.checks("agents/plugin-skills")
def test_plugin_skills():
    """Every plugin's skills (wiki and the reader plugins) have the frontmatter
    both agents need: a name equal to the folder and a description. The
    manual-only guard line (AGENTS.md, Agents) is for this repo's own skills;
    the wiki plugin's waits for Copilot wiki support
    (docs/plans/copilot-wiki-support.md)."""
    paths = sorted(REPO.glob("plugins/*/skills/*/SKILL.md"))
    assert {p.parts[-4] for p in paths} >= {"wiki", "teams-reader"}
    for path in paths:
        fm, _ = frontmatter(path)
        assert fm.get("name") == path.parent.name, path
        assert fm.get("description"), path
