"""Checks on the plugin's files (formerly the plugin-schema section of
run-tests.sh). ocr's tests are in test_ocr.py."""

import re

import pytest

from conftest import PLUGIN, posix

# --- the plugin's files (the schema's hooks and output: test_hooks_json.py,
# test_session_start.py) ---

@pytest.mark.checks("plugin/no-conflict-markers")
def test_no_conflict_markers():
    """The schema and skills reach a session as they are, in every plugin."""
    rx = re.compile(rb"^(<<<<<<< |=======$|>>>>>>> )", re.M)
    bad = [posix(p) for p in PLUGIN.parent.rglob("*") if p.is_file() and "__pycache__" not in p.parts
           and rx.search(p.read_bytes())]
    assert bad == []
