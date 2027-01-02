"""Shared pytest setup for the wiki plugin's tests (docs/adr.md, 6).

Two layers:
- in-process: a command's Python module is called through wiki.py's
  dispatcher (its main(argv), the CLI contract the call form runs), with
  stdout and stderr captured in write order (`cli`, `guard_run`);
- end to end: the call form (`<python> -I -S -X utf8 <plugin>/scripts/
  wiki.py <command>`), the hook lines and the scripts that are still bash,
  run by a real process (bash: Git Bash on Windows) (`run`, `bash_argv`).
Every case runs in-process, in both modes; a few chosen cases per command
cross the boundary through the call form, in both modes: a test marked
`boundary(id, reason)` runs a second time with `cli` going through the
call form; cases that are steps of a sequence or data files say so in a
module's BOUNDARY list (`cli(..., launcher=True)`). Save and sources
still send their chosen cases through the call form only with `--e2e`
(`launcher="e2e"`). The process matrices (the hook lines under every
shell present, the call form's sweeps, a real fetch timeout) run in full
only with `--e2e`: a test or parameter marked `e2e_only(reason)` is
deselected without it, and the plain run keeps one chosen case of each
(docs/dev/development.md, "Tests").

Paths: every test works in pytest's tmp_path, written with forward slashes,
on both platforms; `norm` maps the spellings a path can come back in
(native, forward slashes, Git Bash's /c/...) to @TMP@ and @PLUGIN@.

Each test carries a check name of the form <area>/<case>, as its
parametrize id or in a `checks` marker, and a boundary run the id of its
`boundary` marker; `--check-names` prints them.

The same setup with fewer processes, which are slow on Windows (#123):
- sourcelib.toplevel and guard.git_top are answered in Python for the
  plain layouts (`work_tree`), else by git; a test that is about git's
  answer, or counts git calls, takes the `real_git` fixture;
- `git(d, "init", "-q")` and `cloud_on` on a new repository copy a .git
  that git made once per worker;
- git's background maintenance is off in `git()` and those repositories.
"""

import functools
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
PLUGIN = (TESTS.parent / "plugins" / "wiki").resolve()
SCRIPTS = PLUGIN / "scripts"
FEWEST_SCRIPTS = 50  # a scan of the plugin's modules (no __init__.py) that finds fewer has stopped looking
IS_WIN = os.name == "nt"
# The Python floor, as wiki.py's FLOOR and dev-env.sh's _de_floor (a test
# checks they agree).
FLOOR = "3.11"

sys.path.insert(0, str(SCRIPTS))

from wikiplugin.guard import contract, guard  # noqa: E402
from wikiplugin.shared import connectors, sourcelib, wiki_settings  # noqa: E402
from wikiplugin.sources import validation_main  # noqa: E402

import process_starts  # noqa: E402
import time_limits  # noqa: E402


def posix(p):
    """A path with forward slashes, as tests hand it to scripts."""
    return str(p).replace("\\", "/")


def script_modules():
    """{path below scripts/: file} of the plugin's Python modules, in folders too."""
    found = {posix(f.relative_to(SCRIPTS)): f for f in sorted(SCRIPTS.rglob("*.py")) if f.name != "__init__.py"}
    assert len(found) >= FEWEST_SCRIPTS, f"only {len(found)} modules below {SCRIPTS}"
    return found


def module_files(files=None):
    """{name without .py: file} of the test modules, in the folders too (or of
    `files`); two with one name fail, here and in pytest."""
    files = sorted(TESTS.rglob("test_*.py")) if files is None else files
    found = {f.stem: f for f in files}
    assert len(found) == len(files), sorted({posix(f) for f in files} - {posix(f) for f in found.values()})
    return found


def copy_scripts(names, scripts):
    """The named files below scripts/ copied to the folder `scripts`, with the
    __init__.py of every folder on the way."""
    for name in names:
        at = Path(name)
        for f in (at, *(d / "__init__.py" for d in at.parents if d != Path("."))):
            (scripts / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(SCRIPTS / f, scripts / f)


def msys(p):
    """Git Bash's spelling of a Windows path (C:/x -> /c/x); unchanged elsewhere."""
    p = posix(p)
    m = re.match(r"([A-Za-z]):/", p)
    return "/%s/%s" % (m.group(1).lower(), p[3:]) if m else p


PLUGIN_P = posix(PLUGIN)          # as Python spells it
PLUGIN_BASH = msys(PLUGIN_P)      # as bash's `pwd` prints it
SCRIPTS_P = posix(SCRIPTS)

# A gmail instance's reader binding to the claude.ai Gmail connector
# (docs/adr.md, 10), as frontmatter lines: gmail is access: tools, so its
# settings rules come from these lists, not from the contract.
GMAIL_T = "mcp__claude_ai_Gmail__"
GMAIL_DENY = ("send_message", "reply", "forward", "create_draft", "update_draft", "delete_draft",
              "trash_message", "trash_thread", "untrash_message", "untrash_thread",
              "mark_message_spam", "mark_thread_spam", "unmark_message_spam", "unmark_thread_spam",
              "create_label", "delete_label", "update_label", "label_message", "label_thread",
              "unlabel_message", "unlabel_thread", "update_message_labels",
              "apply_sensitive_message_label", "apply_sensitive_thread_label", "list_drafts", "get_draft")
GMAIL_OPS = {"search threads": "search_threads", "read thread": "get_thread", "list labels": "list_labels",
             "thread dates": "get_thread", "read message": "get_message", "download attachment": "download_gmail_attachment"}
GMAIL_READER = ("reader:\n" + "".join("  - %s: %s%s\n" % (o, GMAIL_T, t) for o, t in GMAIL_OPS.items())
                + "reader_deny:\n" + "".join("  - %s%s\n" % (GMAIL_T, t) for t in GMAIL_DENY))


# --- git's top level, without git ------------------------------------------
# About a third of a run's processes were `git rev-parse --show-toplevel`
# from sourcelib.toplevel and guard.git_top (#123). In-process they are
# answered here, for the plain layouts only; anything else goes to the real
# function. test_shared_helpers.py compares the two on every layout. Set at
# import, not by a fixture: module-scoped fixtures call the scripts too.

real_toplevel, real_git_top = sourcelib.toplevel, guard.git_top

# Variables that change what git finds.
_GIT_FINDS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
_HEAD = re.compile(rb"ref:\s*refs/|([0-9a-f]{40}|[0-9a-f]{64})\s*$")
# A config git reads without surprise: sections and plain values (no quotes
# or escapes in a value), and none of the settings that move or remove the
# work tree, or that this can't judge.
_CONFIG_LINE = re.compile(rb'\s*(\[[\w.-]+( "[^"\\]*")?\]|[A-Za-z][A-Za-z0-9-]*\s*(=[^"\\]*)?|[#;].*)?\s*')
_CONFIG_ODD = re.compile(rb"(?i)worktree|extensions|include|\bbare\b(?!\s*=\s*false\s*$)"
                         rb"|repositoryformatversion(?!\s*=\s*0\s*$)")


@functools.lru_cache(maxsize=None)
def _git_on(path):
    """The git a process started with this PATH runs, or None."""
    exe = "git.exe" if IS_WIN else "git"
    return next((f for f in (os.path.join(d, exe) for d in path.split(os.pathsep) if d) if os.path.isfile(f)), None)


_GIT = _git_on(os.environ.get("PATH", ""))


def _read(*parts):
    with open(os.path.join(*parts), "rb") as f:
        return f.read()


def _plain_repository(gd, common):
    """True if gd (its shared part: common) is a full git folder that git
    accepts, with a plain config."""
    if os.path.islink(os.path.join(gd, "HEAD")) or not _HEAD.match(_read(gd, "HEAD")):
        return False
    if not all(os.path.isdir(os.path.join(common, d)) for d in ("objects", "refs")):
        return False
    return all(_CONFIG_LINE.fullmatch(ln) and not _CONFIG_ODD.search(ln)
               for ln in _read(common, "config").split(b"\n"))


def work_tree(root):
    """What `git -C root rev-parse --show-toplevel` prints (None or "": the
    current folder), "" if no work tree holds root; None for a layout this
    leaves to git: anything but a full .git folder or a linked worktree's
    .git file on the way up (a bare repository, a part of a .git folder,
    core.bare, core.worktree, a submodule, a junk .git file, a HEAD that is
    no ref, inside .git), another git on PATH, GIT_DIR and the like. Not
    covered, where git refuses and this answers: safe.directory (a
    repository of another owner), a value in the repository's config that
    git rejects (core.filemode = maybe), a broken user or system config; and
    on Windows a junction or a `subst` drive."""
    if _GIT is None or _git_on(os.environ.get("PATH", "")) != _GIT or any(v in os.environ for v in _GIT_FINDS):
        return None
    ceilings = os.environ.get("GIT_CEILING_DIRECTORIES", "")
    ceilings = ceilings.split(os.pathsep) if ceilings else []
    if not all(os.path.isabs(c) for c in ceilings):
        return None
    try:
        d = os.path.realpath(root or ".")
        if not os.path.isdir(d):
            return ""
        if ".git" in posix(d).lower().split("/") or posix(d).startswith("//"):
            return None
        stops = {os.path.normcase(os.path.realpath(c)) for c in ceilings}
        dev = os.stat(d).st_dev
        while True:
            g = os.path.join(d, ".git")
            if os.path.isdir(g):
                has = os.listdir(g)
                if has:  # git passes over an empty one
                    return posix(d) if "commondir" not in has and _plain_repository(g, g) else None
            elif os.path.lexists(g):
                m = re.fullmatch(rb"gitdir: ([^\r\n]+)[\r\n]*", _read(g))
                gd = os.path.join(d, os.fsdecode(m.group(1))) if m else ""
                if not m or os.path.exists(os.path.join(gd, "config.worktree")):
                    return None
                # commondir: a linked worktree has one, a submodule doesn't (git then).
                common = os.path.join(gd, os.fsdecode(_read(gd, "commondir").rstrip(b"\r\n")))
                return posix(d) if _plain_repository(gd, common) else None
            if os.path.lexists(os.path.join(d, "HEAD")):
                return None  # perhaps a bare repository
            up = os.path.dirname(d)
            if up == d or os.path.normcase(up) in stops:
                return ""
            if os.stat(up).st_dev != dev:
                return None  # git stops at a mount
            d = up
    except (OSError, ValueError):
        return None


def fast_toplevel(root):
    """sourcelib.toplevel, by work_tree where it can tell."""
    top = work_tree(root)
    return real_toplevel(root) if top is None else top


def fast_git_top(d):
    """guard.git_top, by work_tree where it can tell; its own first lines
    (native: Git Bash's /c/x) kept."""
    if not d or not os.path.isdir(guard.native(d)):
        return ""
    top = work_tree(guard.native(d))
    return real_git_top(d) if top is None else top


sourcelib.toplevel, guard.git_top = fast_toplevel, fast_git_top


@pytest.fixture
def real_git(monkeypatch):
    """The real sourcelib.toplevel and guard.git_top: for a test about them,
    or one that counts git calls."""
    monkeypatch.setattr(sourcelib, "toplevel", real_toplevel)
    monkeypatch.setattr(guard, "git_top", real_git_top)


# --- options and markers -------------------------------------------------

def pytest_addoption(parser):
    parser.addoption("--e2e", action="store_true",
                     help="also cross the process boundary: save's and sources' chosen cases through the call form, and the e2e_only process matrix (docs/dev/development.md, \"Tests\")")
    parser.addoption("--record", action="store_true",
                     help="rewrite recorded outputs (tests/fixtures/*/*.out) instead of comparing")
    parser.addoption("--check-names", action="store_true",
                     help="print the check names (<area>/<case>) the collected tests carry, one per line")


def pytest_configure(config):
    config.addinivalue_line("markers", "checks(*names): the check names (<area>/<case>) this test carries, for --check-names")
    config.addinivalue_line("markers", "boundary(id, reason): also run this test with `cli` through the call form, "
                            "in both modes, as check `id`; reason: the boundary risk it covers")
    config.addinivalue_line("markers", "e2e_only(reason): a process case beyond the plain run's chosen ones "
                            "(another shell, a sweep, a real timeout): deselected without --e2e")


# The full process matrix is CI's e2e job's (docs/adr.md, 6): without --e2e
# the cases marked e2e_only are deselected. pytest's own count doesn't reach
# the summary under xdist (the workers collect), so each worker reports its
# count and the controller prints it (pytest_terminal_summary).
_E2E_DROPPED = [0]


def pytest_collection_modifyitems(config, items):
    if config.getoption("--e2e"):
        return
    keep, drop = [], []
    for item in items:
        (drop if item.get_closest_marker("e2e_only") else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
    _E2E_DROPPED[0] = len(drop)
    if hasattr(config, "workeroutput"):
        config.workeroutput["e2e_dropped"] = len(drop)


def pytest_testnodedown(node, error):
    """xdist, controller: a worker's e2e_only count (every worker collects
    every module, so the largest is the run's)."""
    out = getattr(node, "workeroutput", None) or {}
    _E2E_DROPPED[0] = max(_E2E_DROPPED[0], out.get("e2e_dropped", 0))


@pytest.fixture(scope="session")
def e2e(request):
    """True with --e2e: a test that loops over the process matrix itself
    takes all of it, else its plain run's chosen case."""
    return request.config.getoption("--e2e")


# A test marked boundary(id, reason) runs twice: in-process, and with cli
# (and a module's own runner, through boundary_run()) going through the
# launcher. Same test, same assertions. Only on a test that isn't
# parametrized, so each run keeps one check name.
def pytest_generate_tests(metafunc):
    m = metafunc.definition.get_closest_marker("boundary")
    if m:
        if metafunc.definition.get_closest_marker("parametrize"):
            raise pytest.UsageError("%s: boundary on a parametrized test" % metafunc.definition.nodeid)
        metafunc.parametrize("_boundary_run", [False, True], ids=["in-process", "launcher"], indirect=True)


_BOUNDARY_RUN = False


@pytest.fixture(autouse=True)
def _boundary_run(request):
    global _BOUNDARY_RUN
    _BOUNDARY_RUN = getattr(request, "param", False)
    yield
    _BOUNDARY_RUN = False


def boundary_run():
    """True while a boundary marker's launcher run is on."""
    return _BOUNDARY_RUN


def check_names(item):
    cs = getattr(item, "callspec", None)
    through = cs.params.get("_boundary_run") if cs is not None else None
    if through:
        return [item.get_closest_marker("boundary").args[0]]
    m = item.get_closest_marker("checks")
    if m:
        return list(m.args)
    if through is not None:
        return [item.originalname]
    if cs is not None:
        return [cs.id]
    return [item.name]


# Each module's time, setup to teardown, summed over its tests: with xdist's
# --dist loadfile a module runs on one worker, so the slowest module bounds
# the run (docs/dev/development.md, "Tests"). Shown with --durations, which CI sets (#115).
_MODULE_TIME: dict = {}

# Each module's process starts, the same way: what the suite costs on Windows
# (#123). Counted in every process that runs tests, sent with each report.
# What a started process starts itself (git's own children) is not counted.
# A module over its ceiling in process_starts.py fails the run.
_MODULE_STARTS: dict = {}
_STARTS = [0, 0]  # so far; at the last report
_popen_init = subprocess.Popen.__init__

# Each module's slowest phase, (seconds, test, phase), and when the run
# started: over a limit in time_limits.py is reported, never a failure.
_MODULE_SLOWEST: dict = {}
_RUN_START = [0.0]


def pytest_sessionstart():
    _RUN_START[0] = time.monotonic()


@functools.wraps(_popen_init)
def _counted_init(self, *args, **kwargs):
    _STARTS[0] += 1
    _popen_init(self, *args, **kwargs)


subprocess.Popen.__init__ = _counted_init


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport():
    report = yield
    report.starts = _STARTS[0] - _STARTS[1]
    _STARTS[1] = _STARTS[0]
    return report


@pytest.hookimpl(tryfirst=True)
def pytest_collection():
    """What started before is no module's: xdist's worker asks for the
    platform, which on Windows starts `ver` whenever WMI doesn't answer."""
    _STARTS[1] = _STARTS[0]


def pytest_runtest_logreport(report):
    m = report.nodeid.split("::")[0]
    _MODULE_TIME[m] = _MODULE_TIME.get(m, 0.0) + report.duration
    _MODULE_STARTS[m] = _MODULE_STARTS.get(m, 0) + getattr(report, "starts", 0)
    if report.duration >= _MODULE_SLOWEST.get(m, (0.0,))[0]:
        _MODULE_SLOWEST[m] = report.duration, report.nodeid.split("::", 1)[-1], report.when


def _starts():
    return {Path(m).stem: n for m, n in _MODULE_STARTS.items()}


def pytest_sessionfinish(session):
    if not hasattr(session.config, "workeroutput") and session.exitstatus == 0 and process_starts.over(_starts()):
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter, config):
    if not hasattr(config, "workeroutput"):
        for line in process_starts.over(_starts()):
            terminalreporter.write_line("FAILED %s (tests/process_starts.py)" % line, red=True)
        slowest = {Path(m).stem: v for m, v in _MODULE_SLOWEST.items()}
        for line in time_limits.over(slowest) + time_limits.run_over(time.monotonic() - _RUN_START[0], IS_WIN):
            terminalreporter.write_line("SLOW, only reported: %s (tests/time_limits.py)" % line, yellow=True)
    if _E2E_DROPPED[0] and not hasattr(config, "workeroutput"):
        terminalreporter.write_line("%d e2e_only cases deselected; run with --e2e for the full process "
                                    "matrix" % _E2E_DROPPED[0])
    if config.getoption("durations") is None or not _MODULE_TIME:
        return
    terminalreporter.write_sep("=", "time, process starts and slowest phase per module")
    # The longest modules, and any whose slowest phase is over half the default
    # limit: those set time_limits.py's numbers.
    longest = sorted(_MODULE_TIME, key=lambda m: -_MODULE_TIME[m])
    for i, m in enumerate(longest):
        slowest_phase = _MODULE_SLOWEST[m][0]
        if i < 15 or slowest_phase > time_limits.PHASE / 2:
            terminalreporter.write_line("%8.2fs %5d %7.2fs %s" % (_MODULE_TIME[m], _MODULE_STARTS[m], slowest_phase, m))
    terminalreporter.write_line("%d process starts in all modules" % sum(_MODULE_STARTS.values()))
    # Only where every hook shell runs, so no module starts less than it can.
    for line in process_starts.far_under(_starts()) if IS_WIN and config.getoption("--e2e") else ():
        terminalreporter.write_line("the ceiling can go down: %s" % line)


# The slowest modules, longest first: the top of CI's "time per module" table
# (#115, #123). With --dist loadfile xdist hands out whole modules in order of
# test count, which is not their time, so a long module with few tests picked
# up last bounds the run; these start first. A stale list only costs time.
HEAVY = [
    "test_save", "test_codebase", "test_wiki_check", "test_guard", "test_save_paths",
    "test_hooks_e2e", "test_save_merge", "test_save_github", "test_guard_denies",
    "test_codebase_fetch", "test_call_form", "test_shared_helpers", "test_codebase_grep",
    "test_pii_check", "test_cloud_update", "test_sync_status_unsaved", "test_dev_env",
]


def heavy_first(scopes):
    """The scopes (test file paths) with the HEAVY modules first, in HEAVY order."""
    rank = {name: i for i, name in enumerate(HEAVY)}
    return sorted(scopes, key=lambda s: rank.get(Path(s).stem, len(HEAVY)))


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_make_scheduler(config, log):
    """Start the HEAVY modules first under `-n N --dist loadfile`; else xdist's default."""
    try:
        if config.getvalue("dist") != "loadfile":
            return None
        from xdist.scheduler import LoadFileScheduling

        class HeavyFirst(LoadFileScheduling):
            def _assign_work_unit(self, node):
                queue = self.workqueue
                for scope in reversed(heavy_first(queue)):
                    queue.move_to_end(scope, last=False)
                super()._assign_work_unit(node)

        if not callable(getattr(LoadFileScheduling, "_assign_work_unit", None)):
            return None
        return HeavyFirst(config, log)
    except Exception:  # xdist's internals changed: keep its own order
        return None


def pytest_collection_finish(session):
    if session.config.getoption("--check-names"):
        for item in session.items:
            for n in check_names(item):
                print("name " + n)


# --- processes ------------------------------------------------------------

class Result:
    def __init__(self, rc, out=b"", err=b"", merged=None):
        self.rc, self.out, self.err = rc, out, err
        self.merged = out + err if merged is None else merged

    def __repr__(self):
        return "Result(rc=%r, out=%r, err=%r)" % (self.rc, self.out, self.err)


def _find_bash():
    if not IS_WIN:
        b = shutil.which("bash")
        if not b:
            pytest.exit("no bash on PATH", 3)
        return b
    for b in (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"), os.environ.get("WIKI_TEST_BASH")):
        if b and os.path.isfile(b):
            return b
    # Git Bash beside git: <git>/mingw64/libexec/git-core -> <git>/bin/bash.exe
    # (bin/, which sets up PATH; never WSL's System32\bash.exe).
    try:
        ex = subprocess.run(["git", "--exec-path"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, check=True).stdout.decode().strip()
        b = Path(ex).parents[2] / "bin" / "bash.exe"
        if b.is_file():
            return str(b)
    except (OSError, subprocess.CalledProcessError, IndexError):
        pass
    pytest.exit("Git Bash not found: set CLAUDE_CODE_GIT_BASH_PATH or WIKI_TEST_BASH", 3)


BASH = _find_bash()

# Variables a developer's or a Claude session's environment may carry that
# would change what the scripts do.
_DROP = ("CLAUDECODE", "CLAUDE_PLUGIN_DATA", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR",
         "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_CACHE_DIR", "WIKI_LINT_TODAY", "WIKI_CHECK_TEMPLATE",
         "WIKI_INSTALL_ANSWER", "WIKI_HOOK_TIMING", "MSYS2_ARG_CONV_EXCL", "MSYS2_ENV_CONV_EXCL", "GIT_DIR",
         "GIT_WORK_TREE", "WIKI_TOOLS_DEV_VENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON_DOWNLOADS",
         "CLAUDE_CODE_REMOTE", "WIKI_SAVE_TEST_FILE_URLS", "WIKI_CLOUD_UPDATE_TEST_TIMEOUT",
         "FAKE_GH_MODE", "FAKE_GH_LOG", "COPILOT_HOME", "COPILOT_CLI", "COPILOT_PLUGIN_DATA",
         "WIKI_CONTEXT_LOG", "WIKI_CONTEXT_DEBUG")


@pytest.fixture(scope="session")
def base_env():
    env = {k: v for k, v in os.environ.items() if k not in _DROP}
    # The test repos have no .gitattributes; keep a user's core.autocrlf
    # (Windows) from converting their files.
    env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf",
               GIT_CONFIG_VALUE_0="false")
    return env


def _env(base, extra):
    env = dict(base)
    for k, v in (extra or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return env


# Git Bash started from a native program parses its own command line
# (found on Windows 2026-11-14 by test_py_run's argv round trip): unquoted
# wildcards are globbed, @file is read as a response file, and \" outside
# quotes throws the quoting out of step. So on Windows the arguments of an
# MSYS program (bash, sh, dash) go through a NUL-separated file that this
# fixed driver reads; it then starts the program from bash, as the old
# runner always did, where arguments pass unchanged. (Windows check: all of
# test_py_run's awkward arguments arrive, 2026-11-14.)
_DRIVER = 'mapfile -d "" -t a < "$1"; rm -f "$1"; exec "${a[@]}"\n'
_MSYS = ("bash.exe", "sh.exe", "dash.exe")


@pytest.fixture(scope="session")
def run(base_env, tmp_path_factory):
    """run(argv, cwd=None, env=None, input=b"", merged=False) -> Result.
    argv[0] "bash" means the test bash. merged=True: one stream, in order."""
    d = tmp_path_factory.mktemp("argv")
    driver = d / "driver.sh"
    driver.write_bytes(_DRIVER.encode())
    n = [0]

    def _wrap(argv):
        if not IS_WIN or Path(argv[0]).name.lower() not in _MSYS:
            return argv
        n[0] += 1
        f = d / ("a%d" % n[0])
        # <git>/bin/bash.exe (and sh.exe) are Git's native launchers, which
        # parse the command line again; the driver starts the MSYS program
        # itself, <git>/usr/bin/<name>, which inherits the launcher's PATH.
        p = Path(argv[0])
        if p.parent == Path(BASH).parent:
            u = p.parent.parent / "usr" / "bin" / p.name
            if u.is_file():
                p = u
        argv = [posix(p)] + argv[1:]
        f.write_bytes(b"".join(a.encode("utf-8", errors="surrogateescape") + b"\0" for a in argv))
        return [BASH, posix(driver), posix(f)]

    def _run(argv, cwd=None, env=None, input=b"", merged=False):
        argv = _wrap([BASH if argv[0] == "bash" else str(argv[0])] + [str(a) for a in argv[1:]])
        e = _env(base_env, env)
        if merged:
            r = subprocess.run(argv, cwd=cwd, env=e, input=input,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            return Result(r.returncode, merged=r.stdout)
        r = subprocess.run(argv, cwd=cwd, env=e, input=input,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return Result(r.returncode, r.stdout, r.stderr)
    return _run


@pytest.fixture(scope="session")
def nopy(tmp_path_factory):
    """An env for a launcher run where no Python is found: no interpreter
    cache, and python, python3 and py first on PATH, each failing."""
    t = tmp_path_factory.mktemp("nopy")
    for c in ("python", "python3", "py"):
        write(t / "bin" / c, "#!/bin/sh\nexit 1\n").chmod(0o755)
    return {"CLAUDE_PLUGIN_DATA": posix(t / "data"), "CLAUDE_CONFIG_DIR": posix(t / "cfg"),
            "PATH": str(t / "bin") + os.pathsep + os.environ.get("PATH", "")}


# The worker's own temp folder (pytest's base temp), for the plain functions
# below. None while tests are collected: git() then runs git for an init too,
# and _cygpath asks cygpath.
_BASE = None


@pytest.fixture(scope="session", autouse=True)
def _base_temp(tmp_path_factory):
    global _BASE
    _BASE = tmp_path_factory.getbasetemp()
    yield
    _BASE = None


# A repository's config that keeps git from starting `git maintenance run
# --auto` or `git gc --auto` after a commit, fetch, merge or pull, or on a
# local remote after a push: processes that do nothing in a repository this
# small. In the config, since the scripts drop GIT_CONFIG_* from git's
# environment (wiki_settings.clean_env).
NO_MAINTENANCE = "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n[receive]\n\tautogc = false\n"


def git(cwd, *args, date=None, check=True):
    """git with a test identity (and, with date, that commit date) and no
    background maintenance; output dropped; failure raises unless
    check=False. `init -q [name]` where no .git is yet copies one that git
    made once per worker (_empty_git: without the template's sample hooks
    and info/, with NO_MAINTENANCE); any other init runs git."""
    if _BASE and args[:2] == ("init", "-q") and len(args) <= 3 and not any(a.startswith("-") for a in args[2:]):
        d = os.path.join(os.fsdecode(cwd), *args[2:])
        if os.path.isdir(cwd) and not os.path.lexists(os.path.join(d, ".git")):
            shutil.copytree(_empty_git(), os.path.join(d, ".git"))
            return 0
    env = dict(os.environ, GIT_COMMITTER_DATE=date, GIT_AUTHOR_DATE=date) if date else None
    return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main",
                           "-c", "maintenance.auto=false", "-c", "gc.auto=0"] + list(args),
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, check=check, env=env).returncode


def _empty_git():
    """The .git of an empty repository, made once per worker; only copied."""
    d = _BASE / "git-templates" / "empty"
    if not d.exists():
        d.mkdir(parents=True)
        git(d, "init", "-q", "--template=")
        with open(d / ".git/config", "ab") as f:
            f.write(NO_MAINTENANCE.encode())
    return d / ".git"


def _but_config(gd):
    """Every folder (None) and file (its bytes) in the .git folder gd but
    its config, by relative path."""
    return {p.relative_to(gd).as_posix(): None if p.is_dir() else p.read_bytes()
            for p in gd.rglob("*") if p != gd / "config"}


# What decides the commit cloud_on makes in a new repository.
_CLOUD_KEY = (wiki_settings.CONFIG, ".gitignore", ".gitattributes", ".claude/.gitignore", ".claude/.gitattributes",
              ".git/config")
_CLOUD = {}  # their bytes -> a repository with that commit


def _cloud_commit(w, enabled):
    """cloud_on's git part: the line in .gitignore if needed, the commit."""
    gi = w / ".gitignore"
    # check-ignore only where a file could ignore it.
    ignores = any((w / f).exists() for f in (".gitignore", ".claude/.gitignore", ".git/info/exclude"))
    if ignores and git(w, "check-ignore", "-q", "--", wiki_settings.CONFIG, check=False) == 0:
        old = gi.read_text(encoding="utf-8") if gi.exists() else ""
        write(gi, old + ("" if not old or old.endswith("\n") else "\n") + "!" + wiki_settings.CONFIG + "\n")
    paths = [wiki_settings.CONFIG] + ([".gitignore"] if gi.exists() else [])
    git(w, "add", "-f", "--", *paths)
    git(w, "commit", "-q", "--allow-empty", "-m", "cloud sessions %s" % ("on" if enabled else "off"), "--", *paths)


def cloud_on(w, enabled=True):
    """Turn cloud sessions on (enabled=True) for the test wiki at w (a git
    work tree): `{"cloud": {"enabled": enabled}}` in its
    .claude/settings.wiki.json, merged into the file's other top-level keys
    (a `save` section stays); `!.claude/settings.wiki.json` appended to
    .gitignore only when git would ignore the file; both committed by a
    commit limited to those two paths (other staged changes stay staged;
    the wiki's first commit when it has none); the wiki_settings cache
    cleared. A test about cloud names calls it so its wiki keeps them
    (docs/adr.md, 25); in-process callers of off_here or
    in_cloud still pass env= or monkeypatch CLAUDE_CODE_REMOTE. Returns
    the settings file's path.

    Where w's .git is still as git() made it (its config aside), the commit
    is copied from one made once per worker for the same files (_CLOUD_KEY)
    in a repository of its own, never from a test's."""
    w = Path(w)
    f = w / wiki_settings.CONFIG
    data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    data["cloud"] = {"enabled": enabled}
    write(f, json.dumps(data) + "\n")
    if _BASE and (w / ".git").is_dir() and _but_config(w / ".git") == _but_config(_empty_git()):
        key = tuple((w / n).read_bytes() if (w / n).is_file() else None for n in _CLOUD_KEY)
        if key not in _CLOUD:
            t = _BASE / "git-templates" / ("cloud%d" % len(_CLOUD))
            t.mkdir()
            git(t, "init", "-q")
            for n, b in zip(_CLOUD_KEY, key, strict=True):
                if b is not None:
                    write(t / n, b)
            _cloud_commit(t, enabled)
            _CLOUD[key] = t
        # Over the empty .git, whose files the copy all has: nothing to
        # delete (git's object files are read-only, which Windows won't delete).
        shutil.copytree(_CLOUD[key] / ".git", w / ".git", dirs_exist_ok=True)
        if (_CLOUD[key] / ".gitignore").exists():
            write(w / ".gitignore", (_CLOUD[key] / ".gitignore").read_bytes())
    else:
        _cloud_commit(w, enabled)
    wiki_settings._cloud.clear()
    return f


class Story:
    """Checks of a section that replays a sequence of steps on one wiki, in
    order, as the bash runner did: each step records its checks by name;
    the tests then assert them one by one (`story_params`)."""

    def __init__(self):
        self.results = {}

    def check(self, name, ok, detail=""):
        assert name not in self.results, "duplicate check name " + name
        self.results[name] = (bool(ok), detail)

    def found(self, name, text, out):
        self.check(name, text in out, "%r missing in:\n%s" % (text, out))

    def eq(self, name, want, got):
        self.check(name, want == got, "expected %r, got %r" % (want, got))


def story_assert(story, name):
    ok, detail = story.results[name]
    assert ok, detail


def inner_pytest(folder, plugin, *args, env=None):
    """A pytest run of its own over the tests in `folder`, with this conftest,
    the module `plugin` in `folder` and one xdist worker: the finished process."""
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    inherited["PYTHONPATH"] = os.pathsep.join([str(folder), str(TESTS)])
    # Not pytest's shared temp folder: another run's cleanup there can add a warning to the summary.
    # pytest empties the folder it is given, and collects nothing under a dot name.
    basetemp = tempfile.mkdtemp(prefix=".run-", dir=folder)
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-p", "conftest", "-p", plugin, "-n", "1",
                           "--basetemp", basetemp, *args, str(folder)], cwd=folder,
                          env=dict(inherited, **(env or {})), capture_output=True, text=True, encoding="utf-8")


# --- in-process -----------------------------------------------------------

class _Stream:
    """sys.stdout/sys.stderr stand-in: bytes to its own buffer and to the
    shared merged one, in write order; text written as UTF-8."""

    def __init__(self, own, merged):
        self.own, self.merged, self.buffer = own, merged, self

    def write(self, s):
        b = s.encode("utf-8", errors="surrogateescape") if isinstance(s, str) else bytes(s)
        self.own.write(b)
        self.merged.write(b)
        return len(s)

    def flush(self):
        pass


class _Stdin:
    def __init__(self, data):
        self.buffer = io.BytesIO(data)

    def read(self):
        return self.buffer.read().decode("utf-8", errors="surrogateescape")


def reset_modules():
    """Module state that would leak between in-process calls."""
    contract._cache.clear()
    sourcelib._shown.clear()
    connectors._pairs.clear()
    sourcelib._sink = None
    wiki_settings._cloud.clear()


def call_main(fn, argv, cwd=None, env=None, input=b""):
    """fn(argv) (or fn() when argv is None) with env, cwd and stdin set and
    stdout/stderr captured: Result. SystemExit is the exit code."""
    out, err, merged = io.BytesIO(), io.BytesIO(), io.BytesIO()
    saved_env, saved_cwd = dict(os.environ), os.getcwd()
    saved = sys.stdin, sys.stdout, sys.stderr
    reset_modules()
    try:
        for k in _DROP:
            os.environ.pop(k, None)
        os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf",
                          GIT_CONFIG_VALUE_0="false")
        for k, v in (env or {}).items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if cwd is not None:
            os.chdir(cwd)
        sys.stdin = _Stdin(input)
        sys.stdout, sys.stderr = _Stream(out, merged), _Stream(err, merged)
        try:
            rc = fn(argv) if argv is not None else fn()
        except SystemExit as e:
            rc = e.code
        rc = 0 if rc is None else rc
    finally:
        sys.stdin, sys.stdout, sys.stderr = saved
        os.chdir(saved_cwd)
        os.environ.clear()
        os.environ.update(saved_env)
        reset_modules()
    return Result(rc, out.getvalue(), err.getvalue(), merged.getvalue())


# Each command: its module, and the arguments in-process (the plugin as bash
# spells it, as the .sh shims passed it before; the call form has none).
def _launcher_args(name, args):
    if name in ("wiki-check", "sources", "validation_main", "save"):
        return ["--plugin", PLUGIN_BASH] + list(args)
    return list(args)


@pytest.fixture(scope="session")
def cli(request, run, hook_python, tmp_path_factory):
    """cli(name, *args, cwd=..., env=None, input=b"", launcher=False) -> Result:
    the command `name` (lint, wiki-check, ...) in-process through wiki.main
    (validation_main: its own main), in both modes; launcher=True in the call form
    (`<python> -I -S -X utf8 <plugin>/scripts/wiki.py <name> <args>`, the
    tests' Python; validation_main, which has no command of its own in
    wiki.py, in-process always: it is a test seam), in both modes,
    as in a boundary marker's run; launcher="e2e" so only with --e2e (save's
    and sources' chosen cases). wiki-check probes the hooks' Python on PATH
    (check 10): it gets hook_python's PATH unless env sets PATH, so its
    report doesn't depend on the machine's `py -3` / `python3`; and a
    COPILOT_HOME with no folder unless env sets one, so its report doesn't
    read the machine's Copilot folder (copilot_allows.report)."""
    e2e = request.config.getoption("--e2e")
    no_copilot = posix(tmp_path_factory.mktemp("no-copilot") / "none")

    def _cli(name, *args, cwd, env=None, input=b"", both=False, launcher=False):
        """both: separate streams and the real merged order (the call
        runs a second time for it, when both streams have output; with one
        empty the merged order is the other stream)."""
        if name == "wiki-check" and "PATH" not in (env or {}):
            env = dict(env or {}, **hook_python.env())
        if name == "wiki-check" and "COPILOT_HOME" not in (env or {}):
            env = dict(env or {}, COPILOT_HOME=no_copilot)
        if name != "validation_main" and (
                launcher is True or (launcher is False and _BOUNDARY_RUN) or (launcher == "e2e" and e2e)):
            argv = [sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", name] + list(args)
            r = run(argv, cwd=cwd, env=env, input=input)
            if both and r.out and r.err:
                r.merged = run(argv, cwd=cwd, env=env, input=input, merged=True).merged
            return r
        if name == "validation_main":
            return call_main(validation_main.main, _launcher_args(name, args), cwd=cwd, env=env, input=input)
        # The command, through wiki.py's dispatcher as the call form runs it.
        import wiki
        return call_main(wiki.main, [name] + _launcher_args(name, args), cwd=cwd, env=env, input=input)
    return _cli


# --- hooks.json -------------------------------------------------------------

def hooks_entries():
    """Every hook of hooks.json: (event, matcher or None, the hook object)."""
    groups = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
    return [(event, g.get("matcher"), h) for event, gs in groups.items() for g in gs for h in g["hooks"]]


def _guard_hook():
    hooks = [h for event, _, h in hooks_entries() if event == "PreToolUse"]
    assert len(hooks) == 1, hooks
    return hooks[0]


def hooks_guard_command():
    """The guard hook's `command` line (bash or sh: Claude everywhere,
    Copilot on Linux), for its launcher tests (guard_run(launcher=True))."""
    return _guard_hook()["command"]


def hooks_powershell_command():
    """The guard hook's `powershell` line (Copilot on Windows)."""
    return _guard_hook()["powershell"]


# hooks.json's guard line before phase 1b, which a cloud snapshot may still
# run (docs/adr.md, 19): it reaches the py-launch.sh tombstone, which
# refuses every call (test_hooks_skew.py).
OLD_HOOK_LINES = {
    "guard": 'if [ -n "$BASH_VERSION" ]; then . "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" guard; '
             'else exec bash "${CLAUDE_PLUGIN_ROOT}/scripts/py-launch.sh" guard; fi',
}


# --- the hooks' Python, on PATH ------------------------------------------------
# The hook lines start `py -3` (Windows) or `python3` (elsewhere) from PATH.
# For the hook tests a shim folder first on PATH makes that the Python
# running the tests: `python3` and `py` (sh scripts: Linux, Git Bash) and
# `py.cmd` (pwsh, powershell.exe), each dropping `-3`. Passed through env=
# to the hook runs only, never session-wide (the grammar e2e builds its own
# PATH without it). Mode "old": the same Python with sys.version_info set
# to 3.9 before wiki.py runs, as an old interpreter would answer.

_OLDPY = ("import runpy, sys\n"
          "sys.argv = sys.argv[1:]\n"
          "sys.version_info = (3, 9, 0, 'final', 0)\n"
          "runpy.run_path(sys.argv[0], run_name='__main__')\n")


def _write_py_shim(d, old):
    d.mkdir(parents=True, exist_ok=True)
    exe = posix(sys.executable)
    if old:
        write(d / "oldpy.py", _OLDPY)
        # The hook's own flags, then oldpy.py before wiki.py's path.
        sh_run = '"%s" -I -S -X utf8 "%s" "$@"' % (exe, posix(d / "oldpy.py"))
        cmd_run = '"%s" -I -S -X utf8 "%s" %%5 %%6 %%7 %%8 %%9' % (exe.replace("/", "\\"),
                                                                   str(d / "oldpy.py"))
        sh_drop = '[ "$1" = -3 ] && shift\nshift 4\n'
    else:
        sh_run = '"%s" "$@"' % exe
        cmd_run = '"%s" %%1 %%2 %%3 %%4 %%5 %%6 %%7 %%8 %%9' % exe.replace("/", "\\")
        sh_drop = '[ "$1" = -3 ] && shift\n'
    for name in ("python3", "py"):
        write(d / name, "#!/bin/sh\n%sexec %s\n" % (sh_drop, sh_run)).chmod(0o755)
    write(d / "py.cmd", '@echo off\r\nif "%%~1"=="-3" shift\r\n%s\r\nexit /b %%ERRORLEVEL%%\r\n' % cmd_run)
    return d


class PyShim:
    """hook_python.env(mode="ok"): {"PATH": <shim folder>, then PATH}."""

    def __init__(self, root):
        self.dirs = {"ok": _write_py_shim(root / "ok", False), "old": _write_py_shim(root / "old", True)}

    def env(self, mode="ok"):
        return {"PATH": str(self.dirs[mode]) + os.pathsep + os.environ.get("PATH", "")}


@pytest.fixture(scope="session")
def hook_python(tmp_path_factory):
    return PyShim(tmp_path_factory.mktemp("hookpy"))


def home_env(home):
    """HOME for a Python started by Git Bash: Git Bash rewrites HOME=/home/u
    into its own install folder, so on Windows the home goes in as
    USERPROFILE (contract.raw_home's fallback), protected from conversion."""
    if IS_WIN:
        return {"HOME": None, "USERPROFILE": home, "MSYS2_ENV_CONV_EXCL": "USERPROFILE"}
    return {"HOME": home}


@pytest.fixture(scope="session")
def guard_run(run, hook_python):
    """guard_run(input_bytes, project_dir, home, launcher=False) -> Result:
    guard.py's decision in-process, in both modes; with launcher=True
    through the hooks.json command (wiki.py hook guard, the test's Python
    through hook_python), in both modes too. The boundary is tested by a few
    chosen cases, not every fixture (docs/adr.md, 6)."""
    def _g(data, project, home="/home/u", launcher=False):
        project = posix(project)
        if isinstance(data, str):
            data = data.encode("utf-8")
        if launcher:
            env = dict(home_env(home), CLAUDE_PLUGIN_ROOT=PLUGIN_BASH, CLAUDE_PROJECT_DIR=project,
                       **hook_python.env())
            # On Windows Git Bash sets an unset HOME from the account's real
            # profile, which Python would prefer to USERPROFILE: unset it
            # inside bash (found on Windows 2026-11-14).
            cmd = ("unset HOME; " if IS_WIN else "") + hooks_guard_command()
            return run(["bash", "-c", cmd], env=env, input=data)
        return call_main(guard.main, None, env={"HOME": home, "USERPROFILE": None,
                                                 "CLAUDE_PROJECT_DIR": project}, input=data)
    return _g


def guard_verdict(r):
    """(decision, reason) of a guard Result, strict: ("allow", None) for exit
    0 with no output; ("deny", reason), ("ask", reason) or ("allow", reason)
    for exit 0, nothing on stderr, and on stdout exactly the PreToolUse
    reply (hookjson.deny, hookjson.ask, hookjson.allow: a wiki.py call in
    the call form); anything else ("exit <rc>", None), so a deny with stray
    stderr, or any failure (a hook line's exit 2), is neither. A plain
    pass is ("allow", None): reason None tells it from the JSON allow."""
    if r.rc == 0 and r.err == b"":
        if r.out == b"":
            return "allow", None
        try:
            reply = json.loads(r.out)
        except ValueError:
            reply = None
        if isinstance(reply, dict) and list(reply) == ["hookSpecificOutput"]:
            spec = reply["hookSpecificOutput"]
            if (isinstance(spec, dict)
                    and sorted(spec) == ["hookEventName", "permissionDecision", "permissionDecisionReason"]
                    and spec["hookEventName"] == "PreToolUse" and spec["permissionDecision"] in ("deny", "ask", "allow")
                    and isinstance(spec["permissionDecisionReason"], str)):
                return spec["permissionDecision"], spec["permissionDecisionReason"]
    return "exit %d" % r.rc, None


# --- output ---------------------------------------------------------------

_CYGPATH = {}


def _cygpath(p):
    """Git Bash's own spelling of a native path (forward slashes): cygpath's
    answer, asked once for the worker's temp folder, with the rest of a path
    below it appended."""
    base = posix(_BASE) if _BASE else ""
    if base and p.startswith(base + "/"):
        b = _cygpath_ask(base)
        return b and b + p[len(base):]
    return _cygpath_ask(p)


def _cygpath_ask(p):
    """cygpath's answer, mounts included: pytest's temp folder sits under
    the user temp folder, which Git Bash mounts on /tmp (found on Windows
    2026-11-14). Cached per path."""
    if p not in _CYGPATH:
        exe = Path(BASH).parent.parent / "usr" / "bin" / "cygpath.exe"
        try:
            r = subprocess.run([str(exe), "-u", p], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            _CYGPATH[p] = r.stdout.decode("utf-8").strip() if r.returncode == 0 else ""
        except OSError:
            _CYGPATH[p] = ""
    return _CYGPATH[p]


def spellings(p):
    """The forms one path can come back in."""
    p = posix(p)
    forms = {p, p.replace("/", "\\"), msys(p)}
    if IS_WIN:
        try:
            forms.add(posix(os.path.realpath(p)))
        except OSError:
            pass
        forms.add(_cygpath(p))
    forms.discard("")
    return sorted(forms, key=len, reverse=True)


def norm(data, tmp=None, extra=()):
    """Output as text with the test folder as @TMP@, the plugin as @PLUGIN@
    (in any spelling) and a carriage return as \\r."""
    s = data.decode("utf-8", errors="surrogateescape") if isinstance(data, bytes) else data
    pairs = [(f, "@TMP@") for f in (spellings(tmp) if tmp else [])]
    pairs += [(f, "@PLUGIN@") for f in spellings(PLUGIN_P)]
    pairs += list(extra)
    for f, to in sorted(pairs, key=lambda x: len(x[0]), reverse=True):
        s = s.replace(f, to)
    return s.replace("\r", "\\r")


def recorded(request, path, text):
    """Compare text with a recorded fixture, or rewrite it with --record."""
    path = Path(path)
    if request.config.getoption("--record"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8", errors="surrogateescape"))
        return
    want = path.read_bytes().decode("utf-8", errors="surrogateescape")
    assert text == want


def write(path, data):
    """Write bytes (str as UTF-8), making parent folders; no newline mapping."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8", errors="surrogateescape") if isinstance(data, str) else data)
    return path


def copytree(src, dst):
    shutil.copytree(str(src), str(dst), symlinks=True)
    return Path(dst)


# --- 8.3 names (Windows) ----------------------------------------------------

def short_name(p):
    """The 8.3 spelling of the existing folder p (Windows; forward slashes),
    "" when its volume made none."""
    import ctypes
    long_ = os.path.realpath(p)
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(long_, buf, 1024)
    short = buf.value if 0 < n < 1024 else ""
    return "" if os.path.normcase(short) == os.path.normcase(long_) else posix(short)


def _makes_short_names(d):
    probe = Path(d) / "a folder with a long name"
    probe.mkdir()
    return bool(short_name(probe))


def _remove(d):
    """shutil.rmtree, also of read-only files (git's objects), which Windows
    won't delete; what still can't be deleted stays."""
    def writable(func, path, _):
        try:
            os.chmod(path, stat.S_IRWXU)
            func(path)
        except OSError:
            pass
    # onerror is deprecated from 3.12 on, onexc new in it.
    shutil.rmtree(d, **{"onexc" if sys.version_info >= (3, 12) else "onerror": writable})


@pytest.fixture(scope="session")
def short_names_tmp(tmp_path_factory):
    """short_names_tmp(name) -> a new folder on a volume that makes 8.3
    names: in pytest's temp folder, or else in the system's (pytest's may be
    on a drive without them). Neither: skip, but fail in CI, which must not
    lose these tests unseen. Off Windows always pytest's."""
    yield from _short_names(tmp_path_factory.mktemp)


def _short_names(mktemp):
    """short_names_tmp's body, over pytest's mktemp."""
    if not IS_WIN or _makes_short_names(mktemp("short-names")):
        yield mktemp
        return
    # The long spelling: the system's temp folder may be named by an 8.3 one.
    d = os.path.realpath(tempfile.mkdtemp(prefix="wiki-tests-"))
    found = _makes_short_names(d)

    def new(name):
        if not found:
            (pytest.fail if os.environ.get("CI") else pytest.skip)("no volume here makes 8.3 names")
        return Path(os.path.realpath(tempfile.mkdtemp(prefix=name + "-", dir=d)))
    yield new
    _remove(d)
