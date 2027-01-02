"""How long, in seconds, a test's setup, call or teardown (a phase) and the
whole run may take. A phase: twice the slowest seen, rounded up to 5 s, one
default (PHASE) and a limit for each slower module (MODULES). The run: 1.5
times the slowest seen on that platform, rounded up to 5 s.

conftest.py only reports what is over: these never fail a run. A pull
request raises a limit only when it says why."""

PHASE = 20
MODULES = {
    "test_github_prs_record_change": 50,
    "test_codebase": 50,
    "test_codebase_fetch": 40,
    "test_call_form": 30,
    "test_codebase_grep": 30,
    "test_codebase_cite": 30,
    "test_hooks_e2e": 30,
    "test_sources": 25,
    "test_clone_state": 25,
}
RUN_LINUX = 150
RUN_WINDOWS = 325


def limit(module):
    """What a phase in the module (a test file's name without .py) may take."""
    return MODULES.get(module, PHASE)


def over(slowest):
    """A line for each module over its limit; slowest: module -> (seconds,
    test, phase) of its slowest phase."""
    return ["%s %s (%s) took %.1f s, over the limit of %s s" % (m, test, phase, s, limit(m))
            for m, (s, test, phase) in sorted(slowest.items()) if s > limit(m)]


def run_limit(windows):
    return RUN_WINDOWS if windows else RUN_LINUX


def run_over(seconds, windows):
    """The line for a run over its platform's limit, or no line."""
    most = run_limit(windows)
    return ["the run took %.1f s, over the limit of %s s" % (seconds, most)] if seconds > most else []
