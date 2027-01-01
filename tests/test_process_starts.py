"""The ceilings on process starts (process_starts.py) and conftest.py's count of them."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

import pytest

from conftest import TESTS
from process_starts import CEILINGS, LIMIT, far_under, over


def test_ceilings_name_modules_over_the_limit():
    assert not [m for m in CEILINGS if not (TESTS / (m + ".py")).is_file()]
    assert not [m for m, n in CEILINGS.items() if n <= LIMIT]


def test_over():
    m, n = next(iter(CEILINGS.items()))
    assert over({m: n, "test_new": LIMIT}) == []
    assert over({m: n + 1, "test_new": LIMIT + 1}) == [
        "test_new starts %d processes, over its ceiling of %d" % (LIMIT + 1, LIMIT),
        "%s starts %d processes, over its ceiling of %d" % (m, n + 1, n)]


def test_far_under():
    m, n = next(iter(CEILINGS.items()))
    assert far_under({m: n, "test_new": 0}) == []
    assert far_under({m: n // 2}) == ["%s starts %d processes, ceiling %d" % (m, n // 2, n)]


def test_run_fails_over_the_ceiling(tmp_path):
    """A run whose tests pass fails for one start too many. The starts are
    counted in an xdist worker, over a fixture and two tests, and not what
    starts before collection."""
    pytest.importorskip("xdist")
    (tmp_path / "low_limit.py").write_text(
        "import os, subprocess, sys\nimport process_starts\nprocess_starts.LIMIT = int(os.environ['LOW_LIMIT'])\n\n"
        "def pytest_sessionstart():\n    subprocess.run([sys.executable, '-I', '-S', '-c', ''], check=True)\n",
        encoding="utf-8")
    (tmp_path / "test_few.py").write_text(
        "import subprocess, sys\nimport pytest\n\n"
        "def start():\n    subprocess.run([sys.executable, '-I', '-S', '-c', ''], check=True)\n\n"
        "@pytest.fixture(scope='module')\ndef one():\n    start()\n\n"
        "def test_a(one):\n    start()\n\ndef test_b():\n    start()\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), str(TESTS)])

    def run(limit, *args):
        # Not pytest's shared temp folder: another run's cleanup there can add a warning to the summary.
        # pytest empties the folder it is given, and collects nothing under a dot name.
        basetemp = tempfile.mkdtemp(prefix=".run-", dir=tmp_path)
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-p", "conftest", "-p", "low_limit", "-n", "1",
                            "--basetemp", basetemp, *args, str(tmp_path)], cwd=tmp_path,
                           env=dict(env, LOW_LIMIT=str(limit)), capture_output=True, text=True, encoding="utf-8")
        m = re.search(r"FAILED test_few starts (\d+) processes, over its ceiling of %d " % limit, r.stdout)
        assert " passed in " in r.stdout and " failed" not in r.stdout, r.stdout + r.stderr
        assert (r.returncode == 1) == (m is not None), r.stdout
        return int(m[1]) if m else None
    both, first = run(0), run(0, "-k", "test_a")
    assert (both, first) == (3, 2)
    assert run(both) is None
