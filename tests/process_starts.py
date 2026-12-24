"""How many processes each test module may start (docs/adr.md, 6): process
starts, mostly git's, are what the suite costs on Windows (#123), and unlike
the time their number is the same from run to run and nearly so in CI's four
test jobs. conftest.py counts them and fails the run for a module over its
ceiling.

A module may start LIMIT; one that needs more has its ceiling in CEILINGS:
what it starts in the job where that is most, and about 5 % for what varies.
Before you raise one, look for the cheaper test (docs/development.md,
"Tests"): the function that decides, a repository shared or copied, several
cases in one call. A pull request raises a ceiling only when it says why;
lower one when its tests get cheaper (CI's Windows e2e summary names those far under)."""

LIMIT = 60
CEILINGS = {
    "test_save": 620,
    "test_wiki_check": 510,
    "test_codebase": 455,
    "test_save_paths": 430,
    "test_save_github": 290,
    "test_save_merge": 270,
    "test_codebase_fetch": 255,
    "test_shared_helpers": 255,
    "test_codebase_grep": 245,
    "test_sync_status_unsaved": 225,
    "test_codebase_cite": 220,
    "test_pii_check": 145,
    "test_sources_due": 135,
    "test_codebase_bulk": 130,
    "test_connectors": 120,
    "test_sources": 110,
    "test_cloud_update": 95,
    "test_sources_cloud_off": 85,
    "test_lint": 85,
    "test_file_snapshot": 80,
    "test_hooks_e2e": 75,
    "test_sources_cloud_reader": 75,
}


def ceiling(module):
    """What the module (a test file's name without .py) may start."""
    return CEILINGS.get(module, LIMIT)


def over(starts):
    """A line for each module over its ceiling; starts: module -> process starts."""
    return ["%s starts %d processes, over its ceiling of %d" % (m, n, ceiling(m))
            for m, n in sorted(starts.items()) if n > ceiling(m)]


def far_under(starts):
    """The CEILINGS modules in starts that a full run leaves a quarter or more under."""
    return ["%s starts %d processes, ceiling %d" % (m, n, CEILINGS[m])
            for m, n in sorted(starts.items()) if m in CEILINGS and n * 4 <= CEILINGS[m] * 3]
