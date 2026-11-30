"""The files coding agents read (docs/adr.md, 9): rules and skills are
written once for Claude Code and Copilot CLI. CLAUDE.md only imports
AGENTS.md, which imports CONTRIBUTING.md; no instruction, skill or config files only
one agent reads; skills in .claude/skills/ have the frontmatter both need,
and a manual-only skill carries the guard line Copilot needs; the wiki
plugin's skills have a name and a description, no Claude-only patterns (`!` lines, `${CLAUDE_PLUGIN_ROOT}`, script allow rules) and the guard line when manual-only."""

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


PLUGIN_MD = sorted(REPO.glob("plugins/*/skills/**/*.md")) + sorted(REPO.glob("plugins/*/agents/*.md"))
# Old-form core scripts that a standard source contract still names (until
# phase 3 switches those contracts to the call form), and ocr.sh: the one
# allowed-tools shape a plugin skill may keep, because the guard is silent
# on the old form and only the skill's allow spares Claude a prompt.
KEPT_SCRIPTS = ("decode-download.sh", "file-snapshot.sh", "ocr.sh")
KEPT_FORM = "Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/%s *)"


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


@pytest.mark.checks("agents/plugin-skills")
def test_plugin_skills():
    """The wiki plugin's skills have the frontmatter both agents need (a
    name equal to the folder, a description) and, when manual-only, a body
    that starts with the guard line naming `/wiki:<name>` (AGENTS.md,
    Agents)."""
    paths = sorted(REPO.glob("plugins/*/skills/*/SKILL.md"))
    assert {p.parts[-4] for p in paths} == {"wiki"}
    manual = []
    for path in paths:
        fm, body = frontmatter(path)
        name = path.parent.name
        assert fm.get("name") == name, path
        assert fm.get("description"), path
        if fm.get("disable-model-invocation") == "true":
            manual.append(name)
            line = ("Run only when the user typed `/wiki:%s`; if you loaded this skill yourself, "
                    "stop and ask whether to start it." % name)
            assert body.lstrip("\n").startswith(line), "%s: manual-only, but the body doesn't start with the guard line" % path
    assert manual == ["add-source", "audit", "clarify", "commit-themes", "ingest", "init", "lint"]


@pytest.mark.checks("agents/plugin-skills-neutral")
def test_plugin_skills_are_client_neutral():
    """No skill, sub-file or agent of a plugin uses a Claude-only pattern: a
    `!` command line, `${CLAUDE_PLUGIN_ROOT}` in the text (skills write
    `{plugin}` and `{wiki}`, which the session context defines), or an
    allowed-tools item naming a plugin script or source wrapper, except the
    old-form core scripts kept for the contracts that still name them."""
    assert PLUGIN_MD
    kept = [KEPT_FORM % s for s in KEPT_SCRIPTS]
    bad = []
    for path in PLUGIN_MD:
        head, body = split_md(path)
        rel = str(path.relative_to(REPO))
        bad += ["%s: `!` line: %s" % (rel, ln) for ln in body.split("\n") if ln.startswith("!`")]
        if "${CLAUDE_PLUGIN_ROOT}" in head + body:
            bad.append("%s: ${CLAUDE_PLUGIN_ROOT}" % rel)
        if path.name == "SKILL.md":
            bad += ["%s: allowed-tools: %s" % (rel, i) for i in allowed_tools(path)
                    if re.search(r"scripts/|sources/|\.sh", i) and i not in kept]
    assert bad == []


def _contract_scripts():
    """The core scripts (old form) each standard contract's body names."""
    found = {}
    for path in sorted(REPO.glob("plugins/wiki/sources/*/SOURCE.md")):
        _, body = split_md(path)
        names = set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/scripts/([a-z-]+\.sh)", body))
        if names:
            found[path.parent.name] = names
    return found


@pytest.mark.checks("agents/contract-calls-approved")
def test_contract_old_form_calls_are_preapproved():
    """A standard contract that still names an old-form core script (which
    runs without a prompt only through a skill's allowed-tools: the guard is
    silent on that form) is covered by every skill that fetches with a
    contract: ingest and clarify, and audit too for the download decoder.
    Calls in the call form (`{wiki} ...`) need nothing here. Nothing is kept
    without a reason: each kept script is named by a contract, or is ocr.sh."""
    scripts = _contract_scripts()
    assert scripts, "the standard contracts name old-form scripts until phase 3"
    skills = REPO / "plugins" / "wiki" / "skills"
    for source, names in scripts.items():
        assert names <= set(KEPT_SCRIPTS), (source, names)
        for name in names:
            readers = ["ingest", "clarify"] + (["audit"] if name == "decode-download.sh" else [])
            for skill in readers:
                assert KEPT_FORM % name in allowed_tools(skills / skill / "SKILL.md"), (source, name, skill)
    named = set().union(*scripts.values()) | {"ocr.sh"}
    for path in skills.glob("*/SKILL.md"):
        for item in allowed_tools(path):
            if "scripts/" in item:
                assert item[len("Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/"):].split(" ")[0] in named, (path, item)
