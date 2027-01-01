"""The time limits (time_limits.py) and conftest.py's report of them."""
from __future__ import annotations

import pytest

from conftest import TESTS, inner_pytest
from time_limits import MODULES, PHASE, over, run_limit, run_over


def test_limits_name_modules_over_the_default():
    assert not [m for m in MODULES if not (TESTS / (m + ".py")).is_file()]
    assert not [m for m, s in MODULES.items() if s <= PHASE]


def test_over():
    m, s = next(iter(MODULES.items()))
    assert over({m: (s, "test_a", "call"), "test_new": (PHASE, "test_b", "setup")}) == []
    assert over({m: (s + 0.5, "test_a", "call"), "test_new": (PHASE + 0.5, "test_b[x]", "setup")}) == [
        "%s test_a (call) took %.1f s, over the limit of %d s" % (m, s + 0.5, s),
        "test_new test_b[x] (setup) took %.1f s, over the limit of %d s" % (PHASE + 0.5, PHASE)]


@pytest.mark.parametrize("windows", [False, True], ids=["linux", "windows"])
def test_run_over(windows):
    most = run_limit(windows)
    assert run_over(most, windows) == []
    assert run_over(most + 1, windows) == ["the run took %.1f s, over the limit of %d s" % (most + 1, most)]


def test_windows_may_take_longer():
    assert run_limit(True) > run_limit(False)


def test_run_reports_and_passes(tmp_path):
    """A slow test and a slow run print their lines, once, from the controller
    of an xdist run, which still passes."""
    pytest.importorskip("xdist")
    (tmp_path / "low_limit.py").write_text(
        "import time_limits\ntime_limits.PHASE = time_limits.RUN_LINUX = time_limits.RUN_WINDOWS = 0.1\n",
        encoding="utf-8")
    (tmp_path / "test_slow.py").write_text(
        "import time\n\ndef test_quick():\n    pass\n\ndef test_slow():\n    time.sleep(0.3)\n", encoding="utf-8")
    r = inner_pytest(tmp_path, "low_limit", "--durations=1")
    assert r.returncode == 0 and " 2 passed in " in r.stdout, r.stdout + r.stderr
    assert r.stdout.count("test_slow test_slow (call) took ") == 1, r.stdout
    assert r.stdout.count("the run took ") == 1, r.stdout
    assert "test_quick (" not in r.stdout
    assert "s test_slow.py" in r.stdout, r.stdout
