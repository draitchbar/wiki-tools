"""The core is source- and reader-neutral (docs/adr.md, 2): its code holds
no standard type's name, no claude.ai connector's server name and no
reader server's (Copilot's ad hoc read tools live in the data file
sources/copilot-reads.md). Skills
and the schema are prose, where an "e.g." example is fine; the review
checks those. The allowlist names each known deviation and why."""

import re

import pytest

from conftest import TESTS

REPO = TESTS.parent
PLUGIN = REPO / "plugins" / "wiki"
# The standard types, and a folder of code that is no type (yet): wiki-context's server.
TYPES = sorted(p.name for p in (PLUGIN / "sources").iterdir()
               if (p / "SOURCE.md").is_file() or p.is_dir() and any(p.glob("*.py")))
SERVERS = ["claude_ai_", "Atlassian", "Microsoft_365", "workiq", "google_", "browser-use"]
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
    # in SETTINGS_CLOUD (moved from sourcelib.py), the same pair as the
    # example of a local and a cloud name
    "wiki_settings.py": {"claude_ai_"},
}


def spellings(name):
    """A type's name, and as a Python name (wiki-context: wiki_context)."""
    return {name, name.replace("-", "_")}


def names_in(text):
    found = {t for t in TYPES if any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(s), text, re.I)
                                     for s in spellings(t))}
    return found | {s for s in SERVERS if s.lower() in text.lower()}


def test_core_list_is_not_empty():
    assert TYPES and len(CORE) > 10


@pytest.mark.checks("source-neutral/folder-without-source-md")
def test_code_folder_is_checked():
    """A sources/ folder with code but no SOURCE.md is checked too."""
    assert "wiki-context" in TYPES
    assert names_in("import wiki_context") == names_in("the wiki-context server") == {"wiki-context"}
    assert names_in("wiki_contexts, wiki-context-x") == set()


@pytest.mark.parametrize("path", CORE, ids=lambda p: p.name)
def test_core_names_no_source(path):
    extra = names_in(path.read_text(encoding="utf-8")) - ALLOWED.get(path.name, set())
    assert not extra, "%s names %s: source details belong in SOURCE.md (docs/adr.md, 2)" % (
        path.relative_to(REPO), ", ".join(sorted(extra)))


@pytest.mark.parametrize("name", sorted(ALLOWED), ids=lambda n: "source-neutral/allowlist-" + n)
def test_allowlist_is_current(name):
    path = PLUGIN / "scripts" / name
    assert ALLOWED[name] <= names_in(path.read_text(encoding="utf-8")), (
        "%s no longer names all of %s; shrink the allowlist" % (name, sorted(ALLOWED[name])))
