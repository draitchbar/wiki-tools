"""Few comments (docs/adr.md, 28), in every tracked .py under plugins/ and
scripts/: comment lines and docstrings are at most a fifth of a module (or
FLOOR lines), with no section banner and no change history. A module from
before a limit has a ceiling, which follows it down as in test_code_size.py.

Not seen: a comment after code on its line, other wordings of history, and
whether a comment excuses a shortcut (the Claude review looks at that)."""

import ast
import io
import re
import tokenize

import pytest

from test_code_size import REPO, lines, modules, problems

SHARE = 5  # one line in this many
FLOOR = 20
SLACK = 5
PROSE = {
    "plugins/wiki-context-mcp/server/wiki_context.py": 47,
    "plugins/wiki/scripts/clone_state.py": 36,
    "plugins/wiki/scripts/cloud_update.py": 40,
    "plugins/wiki/scripts/contract.py": 103,
    "plugins/wiki/scripts/copilot_allows.py": 102,
    "plugins/wiki/scripts/decode_download.py": 78,
    "plugins/wiki/scripts/expand_saved.py": 58,
    "plugins/wiki/scripts/file_snapshot.py": 81,
    "plugins/wiki/scripts/guard.py": 849,
    "plugins/wiki/scripts/guard_copilot.py": 68,
    "plugins/wiki/scripts/hookjson.py": 149,
    "plugins/wiki/scripts/install_source.py": 92,
    "plugins/wiki/scripts/lint.py": 60,
    "plugins/wiki/scripts/merge_rules.py": 118,
    "plugins/wiki/scripts/ocr.py": 56,
    "plugins/wiki/scripts/reader_checks.py": 53,
    "plugins/wiki/scripts/readers.py": 118,
    "plugins/wiki/scripts/save.py": 225,
    "plugins/wiki/scripts/session_start.py": 94,
    "plugins/wiki/scripts/sync_status.py": 113,
    "plugins/wiki/scripts/wiki.py": 92,
    "plugins/wiki/scripts/wiki_settings.py": 53,
    "plugins/wiki/scripts/wrapperlib.py": 156,
    "plugins/wiki/sources/codebase/git.py": 127,
    "plugins/wiki/sources/codebase/gitcite.py": 69,
    "plugins/wiki/sources/github-prs/record_people.py": 34,
    "plugins/wiki/sources/local-folder/read.py": 47,
}
BANNERS = {
    "plugins/wiki-context-mcp/server/wc_names.py": 3,
    "plugins/wiki-context-mcp/server/wc_pages.py": 4,
    "plugins/wiki-context-mcp/server/wc_queries.py": 6,
    "plugins/wiki-context-mcp/server/wc_render.py": 4,
    "plugins/wiki-context-mcp/server/wc_serve.py": 4,
    "plugins/wiki-context-mcp/server/wc_setup.py": 2,
    "plugins/wiki/scripts/lint_model.py": 5,
    "plugins/wiki/scripts/merge_rules.py": 4,
    "plugins/wiki/scripts/ontology.py": 4,
    "plugins/wiki/scripts/ontology_check.py": 7,
    "plugins/wiki/scripts/ontology_graph_model.py": 2,
    "plugins/wiki/scripts/ontology_migrate.py": 3,
    "plugins/wiki/scripts/ontology_migrate_model.py": 9,
    "plugins/wiki/scripts/query.py": 5,
    "plugins/wiki/scripts/save.py": 5,
    "plugins/wiki/scripts/wiki_check_model.py": 7,
    "plugins/wiki/sources/codebase/git.py": 1,
    "plugins/wiki/sources/codebase/gitgrep.py": 4,
    "plugins/wiki/sources/github-prs/ghql.py": 4,
    "plugins/wiki/sources/github-prs/prs.py": 5,
    "plugins/wiki/sources/github-prs/record.py": 6,
    "scripts/pii_check.py": 3,
}
HISTORY = {
    "plugins/wiki/scripts/contract.py": 3,
    "plugins/wiki/scripts/decode_download.py": 1,
    "plugins/wiki/scripts/install_source.py": 1,
    "plugins/wiki/scripts/sourcelib.py": 2,
    "plugins/wiki/scripts/sources.py": 3,
    "plugins/wiki/scripts/sync_status.py": 4,
    "plugins/wiki/scripts/wrapperlib.py": 1,
    "plugins/wiki/sources/codebase/gh.py": 1,
    "plugins/wiki/sources/codebase/gitrepo.py": 1,
}
BANNER = re.compile(r"#\s*([-=*#~])\1{2}")
PAST = re.compile(r"\b(?:old bash|from bash|(?:as|not) in bash|bash (?:version|library|bridge|functions|count)|"
                  r"accepted in the plan|previously|formerly|originally|used to be)\b", re.IGNORECASE)


def comment_lines(text):
    """{line number: comment} for the lines that hold only a comment."""
    rows = text.split("\n")
    return {t.start[0]: t.string for t in tokenize.generate_tokens(io.StringIO(text).readline)
            if t.type == tokenize.COMMENT and rows[t.start[0] - 1].lstrip().startswith("#")}


def docstring_lines(text):
    """{line number: line} for the lines of every docstring."""
    rows = text.split("\n")
    spans = [n.body[0] for n in ast.walk(ast.parse(text))
             if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
             and ast.get_docstring(n) is not None]
    return {i: rows[i - 1] for d in spans for i in range(d.lineno, d.end_lineno + 1)}


def prose(text):
    return len(comment_lines(text) | docstring_lines(text))


def banners(text):
    return sum(bool(BANNER.match(c)) for c in comment_lines(text).values())


def history(text):
    return sum(bool(PAST.search(s)) for s in (comment_lines(text) | docstring_lines(text)).values())


def counts(measure):
    return {name: measure((REPO / name).read_text(encoding="utf-8")) for name in modules()}


@pytest.mark.checks("comments/prose-within-limits")
def test_prose_within_limits():
    bad = problems(counts(prose), PROSE, limit=lambda name: max(FLOOR, lines(name) // SHARE), slack=SLACK,
                   what="lines of comments and docstrings",
                   fix="use a name, a type or a test instead; docs/adr.md, 28")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("measure, ceilings, what, fix", [
    (banners, BANNERS, "section banners", "remove it, or split the module there"),
    (history, HISTORY, "lines of change history", "say what holds now; history goes in the commit"),
], ids=["comments/no-banners", "comments/no-history"])
def test_none_of(measure, ceilings, what, fix):
    bad = problems(counts(measure), ceilings, limit=lambda name: 0, slack=0, what=what, fix=fix)
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("text, want", [
    ('"""One.\n\nThree."""\n', 3),
    ("# a\nx = 1  # b\n", 1),
    ('def f():\n    """Doc."""\n    # c\n    return "# no"\n', 2),
    ('x = """\n# text\n"""\n', 0),
], ids=["comments/docstring", "comments/after-code", "comments/both", "comments/in-a-string"])
def test_prose(text, want):
    assert prose(text) == want


@pytest.mark.parametrize("text, want", [
    ("# --- the command ---\n", 1),
    ("# =====\n", 1),
    ("# --plugin comes first\n", 0),
], ids=["comments/banner", "comments/banner-bare", "comments/banner-near-miss"])
def test_banners(text, want):
    assert banners(text) == want


@pytest.mark.parametrize("text, want", [
    ("# The strings are as in bash.\n", 1),
    ('"""Known differences from bash, accepted in the plan."""\n', 1),
    ("# bash rewrites a POSIX path here.\n", 0),
    ("# Used to build the argument.\n", 0),
], ids=["comments/history", "comments/history-docstring", "comments/history-near-miss", "comments/history-used-to"])
def test_history(text, want):
    assert history(text) == want
