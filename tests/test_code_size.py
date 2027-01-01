"""Module size (docs/adr.md, 22): every tracked .py under plugins/ and
scripts/ is at most LIMIT lines. A module over it that predates the limit
has a ceiling in CEILINGS; it fails when over its ceiling, more than SLACK
lines under it (the ceiling follows the file down), or back at or under
LIMIT while still listed. A pull request raises a ceiling only when it says
why. Lines are counted as `wc -l` does: the number of newlines."""

import subprocess

import pytest

from conftest import TESTS

REPO = TESTS.parent
LIMIT = 600
SLACK = 20
CEILINGS = {
    # One file by design (docs/adr.md, 22): the ceiling shows growth.
    "plugins/wiki/scripts/wikiplugin/guard/guard.py": 2886,
    "plugins/wiki/scripts/wikiplugin/shared/sourcelib.py": 1436,
    "plugins/wiki/scripts/wikiplugin/save/save.py": 1094,
    "plugins/wiki/scripts/wikiplugin/sources/sources.py": 788,
}


def modules():
    out = subprocess.run(["git", "ls-files", "-z", "--", "plugins/*.py", "scripts/*.py"],
                         cwd=REPO, capture_output=True, check=True).stdout
    return sorted(n for n in out.decode("utf-8").split("\0") if n)


def lines(name):
    return (REPO / name).read_bytes().count(b"\n")


def problems(sizes, ceilings, limit=lambda name: LIMIT, slack=SLACK, what="lines", fix="split it by responsibility"):
    """What breaks the limits, given {module: size} and {module: ceiling}."""
    bad = []
    for name, n in sorted(sizes.items()):
        top, most = ceilings.get(name), limit(name)
        if top is None:
            if n > most:
                bad.append("%s: %d %s, over %d (%s)" % (name, n, what, most, fix))
        elif n <= most:
            bad.append("%s: %d %s, at or under %d: remove its ceiling" % (name, n, what, most))
        elif n > top:
            bad.append("%s: %d %s, over its ceiling %d (%s)" % (name, n, what, top, fix))
        elif n < top - slack:
            bad.append("%s: %d %s, more than %d under its ceiling %d: lower it" % (name, n, what, slack, top))
    bad.extend("%s: has a ceiling but no file" % name for name in sorted(set(ceilings) - set(sizes)))
    return bad


@pytest.mark.checks("code-size/modules-within-limits")
def test_modules_within_limits():
    # A scan that stopped matching fails too: each ceiling then has no file.
    bad = problems({name: lines(name) for name in modules()}, CEILINGS)
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("sizes, ceilings, flagged", [
    ({"a.py": 600}, {}, False),
    ({"a.py": 601}, {}, True),
    ({"a.py": 700}, {"a.py": 700}, False),
    ({"a.py": 680}, {"a.py": 700}, False),
    ({"a.py": 701}, {"a.py": 700}, True),
    ({"a.py": 679}, {"a.py": 700}, True),
    ({"a.py": 600}, {"a.py": 610}, True),
    ({}, {"a.py": 700}, True),
], ids=["code-size/at-limit", "code-size/over-limit", "code-size/at-ceiling",
        "code-size/within-slack", "code-size/over-ceiling", "code-size/under-slack",
        "code-size/back-under-limit", "code-size/ceiling-without-file"])
def test_problems(sizes, ceilings, flagged):
    assert bool(problems(sizes, ceilings)) == flagged
