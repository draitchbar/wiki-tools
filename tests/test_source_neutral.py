"""The core is source- and reader-neutral (docs/adr.md, 2): its code holds
no standard type's name and no claude.ai connector's server name. Skills
and the schema are prose, where an "e.g." example is fine; the review
checks those. The allowlist names each known deviation and why."""

import re

import pytest

from conftest import TESTS

REPO = TESTS.parent
PLUGIN = REPO / "plugins" / "wiki"
TYPES = sorted(p.name for p in (PLUGIN / "sources").iterdir() if (p / "SOURCE.md").is_file())
SERVERS = ["claude_ai_", "Atlassian", "Microsoft_365"]
CORE = sorted([*(PLUGIN / "scripts").glob("*.py"), *(PLUGIN / "scripts").glob("*.sh"),
               *(PLUGIN / "hooks").iterdir(), PLUGIN / "templates" / "project-settings.json"])

# file -> names it may contain, each with its reason.
ALLOWED = {
    # an "e.g." in the agent_only docstring; onenote's reader as the example of
    # a script a session must run
    "guard.py": {"codebase", "onenote"},
    # in its docstring, a connector's names as the example of a pair
    # from sources/connectors.md (docs/adr.md, 2 and 17)
    "sourcelib.py": {"claude_ai_"},
    # local-folder/read.sh, the model for local type scripts, among the
    # users of the bash helpers
    "lib-source.sh": {"local-folder"},
}


def names_in(text):
    found = {t for t in TYPES if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(t), text, re.I)}
    return found | {s for s in SERVERS if s.lower() in text.lower()}


def test_core_list_is_not_empty():
    assert TYPES and len(CORE) > 10


@pytest.mark.parametrize("path", CORE, ids=lambda p: p.name)
def test_core_names_no_source(path):
    extra = names_in(path.read_text(encoding="utf-8")) - ALLOWED.get(path.name, set())
    assert not extra, "%s names %s: source details belong in SOURCE.md (docs/adr.md, 2)" % (
        path.relative_to(REPO), ", ".join(sorted(extra)))


READER_PLUGIN = REPO / "plugins" / "teams-reader"


@pytest.mark.checks("source-neutral/wiki-names-no-reader-plugin")
def test_wiki_names_no_reader_plugin():
    """One-way dependency: a reader plugin may use wiki, but no file under
    plugins/wiki/ (code, skills, contracts, schema) names the reader plugin.
    Only the plan page's file name, teams-reader-plugin.md, is exempt."""
    files = [p for p in PLUGIN.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    assert len(files) > 50
    # The exemption is for citations of docs/plans/teams-reader-plugin.md;
    # T6 turns them into decision 21 and drops it.
    hits = [str(p.relative_to(REPO)) for p in files
            if b"teams-reader" in p.read_bytes().replace(b"teams-reader-plugin.md", b"")]
    assert not hits, "plugins/wiki/ names teams-reader: %s" % ", ".join(hits)


@pytest.mark.checks("source-neutral/reader-plugin-prose-only")
def test_reader_plugin_prose_only():
    """A reader plugin is prose and data: .md and .json files, no hooks or
    scripts."""
    files = [p for p in READER_PLUGIN.rglob("*") if p.is_file()]
    assert files
    assert [str(p.relative_to(REPO)) for p in files if p.suffix not in (".md", ".json")] == []
    assert not (READER_PLUGIN / "hooks").exists() and not (READER_PLUGIN / "scripts").exists()


@pytest.mark.parametrize("name", sorted(ALLOWED), ids=lambda n: "source-neutral/allowlist-" + n)
def test_allowlist_is_current(name):
    path = PLUGIN / "scripts" / name
    assert ALLOWED[name] <= names_in(path.read_text(encoding="utf-8")), (
        "%s no longer names all of %s; shrink the allowlist" % (name, sorted(ALLOWED[name])))
