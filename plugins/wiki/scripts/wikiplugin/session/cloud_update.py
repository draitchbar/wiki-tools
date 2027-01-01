"""cloud_update.py: in a Claude Code cloud session, fast-forward the
wiki-tools clone the plugin runs from (cloud/SETUP.md, "Keeping the plugin
current"; docs/adr.md, 19). The first SessionStart hook, at startup and
resume: a cloud environment keeps its setup script's clone in a snapshot
for about a week.

  wiki.py hook cloud-update

Acts only when CLAUDE_CODE_REMOTE is true and the plugin root (this
folder's parent) is plugins/wiki of a git clone on main (for now the only
branch followed; anything else, detached included, is left alone). It
fetches main from origin and fast-forwards.
Output (stdout, into the session context), one line or nothing:
  wiki plugin updated <old> -> <new>
  wiki plugin: update check failed; this session runs <old>
Never blocks a session: exit 0 on every path, extra arguments included;
the fetch is stopped after 15 s (git's low-speed limit, and a timeout that
terminates it, then kills it if it lingers). Git runs
cleaned, as save.py's: every GIT_* variable dropped but GIT_SSL_CAINFO and
GIT_SSL_CAPATH (the cloud proxy's CA), no prompt, no replace objects, the
plugin's empty git-hooks-off as hooks, TLS checked.

Test seam (tests only): WIKI_CLOUD_UPDATE_TEST_TIMEOUT=<n>, one or two
ASCII digits with 0 < n < 15, shortens the fetch's limit to n seconds, so the process
test of the timeout needn't wait 15 s. Any other value is ignored: the
variable can only shorten the limit, never raise or remove it.

Standalone (neither sourcelib nor contract): everything it needs is
imported before the merge, which may replace this file and wiki.py.
"""

from __future__ import annotations

import os
import subprocess
import sys

# The plugin folder this file runs from.
PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FETCH_TIMEOUT = 15
TEST_TIMEOUT = "WIKI_CLOUD_UPDATE_TEST_TIMEOUT"
FAILED = "wiki plugin: update check failed; this session runs "
COPIED = ("wiki plugin: this environment copies the plugin, so it can't update; see the setup "
          "script in cloud/SETUP.md")
_KEEP = ("GIT_SSL_CAINFO", "GIT_SSL_CAPATH")


def _fetch_timeout() -> int:
    """FETCH_TIMEOUT, or the shorter limit the test seam sets."""
    v = os.environ.get(TEST_TIMEOUT, "")
    # The length first: int() of a very long digit string raises.
    if len(v) <= 2 and v.isascii() and v.isdigit() and 0 < int(v) < FETCH_TIMEOUT:
        return int(v)
    return FETCH_TIMEOUT


def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in _KEEP}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    return env


def update(root: str) -> str | None:  # noqa: C901, PLR0911  # docs/adr.md, 22
    """Fast-forward the clone whose plugins/wiki is root: the line to
    print, or None."""
    root = os.path.abspath(root)
    if os.path.isfile(os.path.join(root, ".wiki-tools-ref")):
        return COPIED
    top = os.path.normpath(os.path.join(root, "..", ".."))
    if not (os.path.exists(os.path.join(top, ".git"))
            and os.path.isfile(os.path.join(top, "plugins", "wiki", ".claude-plugin", "plugin.json"))):
        return None
    env = _git_env()
    limit = _fetch_timeout()
    hooks = root.replace("\\", "/") + "/git-hooks-off"
    g = ["git", "-C", top, "-c", "core.hooksPath=" + hooks, "-c", "http.sslVerify=true"]

    def git(*args: str) -> tuple[int, str]:
        try:
            r = subprocess.run(g + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=env, check=False)
        except OSError:
            return 1, ""
        return r.returncode, r.stdout.decode("utf-8", "replace").strip()

    def fetch(*args: str) -> int:
        """git with no output, stopped after limit (FETCH_TIMEOUT): terminated
        first (SIGTERM, so git can remove its locks), killed if it lingers.
        No pipe: a process git started could hold it open."""
        try:
            p = subprocess.Popen(g + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=env)
        except OSError:
            return 1
        try:
            return p.wait(limit)
        except subprocess.TimeoutExpired:
            p.terminate()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            return 1

    rc, old = git("rev-parse", "-q", "--verify", "HEAD^{commit}")
    if rc != 0:
        return FAILED + "an unreadable clone"
    if git("-C", root, "rev-parse", "--show-prefix") != (0, "plugins/wiki/"):
        return None
    rc, branch = git("symbolic-ref", "-q", "--short", "HEAD")
    if rc != 0 or branch != "main":
        return None
    # The fetch, stopped after 15 s whatever hangs (DNS, the proxy, a stall).
    rc = fetch("-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=10", "fetch", "-q",
               "--no-tags", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch))
    if rc == 0:
        rc, _ = git("merge", "-q", "--ff-only", "refs/remotes/origin/" + branch)
    if rc == 0:
        rc, new = git("rev-parse", "-q", "--verify", "HEAD^{commit}")
    if rc != 0:
        return FAILED + old[:7]
    if new != old:
        return "wiki plugin updated %s -> %s" % (old[:7], new[:7])
    return None


def main(argv: list[str]) -> int:  # noqa: ARG001  # every command's main takes argv
    """The hook: exit 0 on every path."""
    try:
        if os.environ.get("CLAUDE_CODE_REMOTE") != "true":
            return 0
        line = update(PLUGIN)
        if line:
            sys.stdout.flush()
            sys.stdout.buffer.write(line.encode() + b"\n")
            sys.stdout.buffer.flush()
    except Exception:  # noqa: BLE001, S110  # a hook that fails open (docs/adr.md, 19)
        pass
    return 0
