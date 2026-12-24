"""The HEAVY list in conftest.py names real modules, and heavy_first orders by it."""
from __future__ import annotations

from pathlib import Path

from conftest import HEAVY, heavy_first

TESTS = Path(__file__).resolve().parent


def test_heavy_names_are_test_modules():
    assert len(set(HEAVY)) == len(HEAVY)
    missing = [n for n in HEAVY if not (TESTS / (n + ".py")).is_file()]
    assert not missing, missing


def test_heavy_first_orders_heavy_scopes_first():
    """HEAVY's modules in its order, then the others as they came."""
    first, second, last = ("tests/%s.py" % n for n in (HEAVY[0], HEAVY[1], HEAVY[-1]))
    scopes = ["tests/test_zzz.py", last, "tests/test_aaa.py", second, first]
    assert heavy_first(scopes) == [first, second, last, "tests/test_zzz.py", "tests/test_aaa.py"]
