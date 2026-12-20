"""Checks on the plugin's files (formerly the plugin-schema section of
run-tests.sh). ocr's tests are in test_ocr.py."""

import re

import pytest

from conftest import PLUGIN, hooks_entries, posix

# --- the plugin's files (the schema hook's output: test_session_start.py) ---

@pytest.mark.checks("plugin/no-conflict-markers")
def test_no_conflict_markers():
    """The schema and skills reach every wiki session as they are."""
    rx = re.compile(rb"^(<<<<<<< |=======$|>>>>>>> )", re.M)
    bad = [posix(p) for p in PLUGIN.rglob("*") if p.is_file() and "__pycache__" not in p.parts
           and rx.search(p.read_bytes())]
    assert bad == []


@pytest.mark.parametrize("name", [pytest.param(p.stem, id="schema/hook-" + p.stem)
                                  for p in sorted((PLUGIN / "schema").glob("*.md"))])
def test_hook_loads_schema(name):
    """A SessionStart hook loads each schema file, in both of its lines."""
    hooks = [h for event, _, h in hooks_entries() if event == "SessionStart"
             and h["command"].endswith(" hook session-start " + name)]
    assert len(hooks) == 1 and hooks[0]["powershell"].endswith(" hook session-start " + name)
