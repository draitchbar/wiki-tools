"""The HEAVY list in conftest.py names real modules, and heavy_first orders by it."""
from __future__ import annotations

from conftest import HEAVY, heavy_first, module_files


def test_heavy_names_are_test_modules():
    assert len(set(HEAVY)) == len(HEAVY)
    assert not set(HEAVY) - set(module_files())


def test_heavy_first_orders_heavy_scopes_first():
    """HEAVY's modules in its order, then the others as they came."""
    first, second, last = (d + n + ".py" for d, n in (("scripts/save/", HEAVY[0]), ("", HEAVY[1]), ("", HEAVY[-1])))
    scopes = ["scripts/test_zzz.py", last, "test_aaa.py", second, first]
    assert heavy_first(scopes) == [first, second, last, "scripts/test_zzz.py", "test_aaa.py"]
