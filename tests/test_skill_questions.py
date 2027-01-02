"""Which questions reach open-questions.md, and that the skills agree on it:
research raises what the user can't answer now, ingest's **Raise** allows it,
clarify and the schema say so. Text checks only."""

from __future__ import annotations

import pytest

from conftest import TESTS

PLUGIN = TESTS.parent / "plugins" / "wiki"


def _text(path):
    return (PLUGIN / path).read_text(encoding="utf-8")


@pytest.mark.checks("open-questions/research-raises")
def test_research_raises():
    pages = _text("skills/research/SKILL.md").split("\n## 6. Write pages\n")[1].split("\n## 7. Report\n")[0]
    ask, raised = pages.index("**Questions for the user:**"), pages.index("**Open questions.**")
    assert ask < pages.index("1. **Consolidate") < raised
    assert "usually a handful, not every HUMAN item" in pages[ask:raised]
    rule = pages[raised:].split("\n")[0]
    assert "an `unclear` question in `open-questions.md` with its marker on the page" in rule
    assert "`{plugin}/skills/ingest/SKILL.md`" in rule
    assert "A raised question isn't also in the list" in rule
    assert "raise no question" in pages.split("6. **No pages**")[1]


@pytest.mark.checks("open-questions/research-named")
def test_research_named():
    """No text limits the file to unattended ingests."""
    ingest, lint = _text("skills/ingest/SKILL.md"), _text("skills/lint/SKILL.md")
    for limit in ("holds the questions unattended runs deferred", "Questions an unattended ingest left for the user",
                  "deferred by unattended ingests"):
        assert limit not in ingest + lint
    raise_rule = ingest.split("- **Raise** (")[1].split(": a new block")[0]
    assert "a question from `/wiki:research` that the user can't answer now (`unclear`" in raise_rule
    assert "/wiki:research" in _text("skills/clarify/SKILL.md").split("\n## Start\n")[0]
    layout = _text("schema/wiki-layout.md").split("\n## Open questions\n")[1].split("\n## ")[0]
    assert "`/wiki:research` adds what the user can't answer yet" in layout
