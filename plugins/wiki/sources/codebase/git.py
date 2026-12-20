"""git.py: read-only access to a codebase source (a git clone) for the wiki.

  {wiki} run codebase git.py <key> status
  {wiki} run codebase git.py <key> resolve  <rev>
  {wiki} run codebase git.py <key> fetch
  {wiki} run codebase git.py <key> grep     <rev> '<regex>' ['<pathspec>' ...]
  {wiki} run codebase git.py <key> igrep    <rev> '<regex>' ['<pathspec>' ...]
  (grep and igrep also take -e '<regex>' -e '<regex>' ... for <regex>: a
  line matches if any does; at most 20. Up to 10 pathspecs; no other
  flags: igrep is the case-insensitive grep)
  {wiki} run codebase git.py <key> show     <rev> '<path>' [Lx-Ly]
  {wiki} run codebase git.py <key> ls       <rev> ['<path>']
  {wiki} run codebase git.py <key> log      <rev> ['<path>' [Lx-Ly]]
  {wiki} run codebase git.py <key> blame    <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> branches ['<text>']
  {wiki} run codebase git.py <key> contains <rev>
  {wiki} run codebase git.py <key> drift    <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> verify   <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> verify-all <file> [--all]
  {wiki} run codebase git.py <key> drift-all  <file> [--all]

Run only by `wiki.py run`, as `<py> -I -S -X utf8 git.py ...`; it imports
wrapperlib from the folder `wiki.py run` names in WIKI_PLUGIN_SCRIPTS, and
gitcite.py (verify, drift and their -all forms) from its own folder. A
bare `--` argument is ignored anywhere, but right after a -e: there it is
that -e's regex, as any argument is.

verify-all and drift-all run verify or drift on every citation
`<path>#L<x>-L<y> @<sha>` in <file>: @<path below the cache folder> (a run's
answer.md) or a path relative to the wiki (a page). At most 300 citations.
They print only results other than ok/unchanged (all with --all) and a
tally; drift-all also prints when the ref was last fetched.

A grep <regex> of the form @<file> names a pattern file below the
instance's cache folder ~/.cache/wiki-sources/<wiki>/<key>/ (e.g.
@runs/<run>/p1.txt): one ERE per line, a line matches if any pattern does.
It carries regexes the call form refuses (( ) | $ ! " '). For a regex that
starts with @, pass it with -e (-e '@Override').

fetch never prompts for credentials. With gh_user set and an https GitHub
remote, it authenticates with the first of those gh accounts that has a
token (passed through the environment, never on a command line). One fetch
runs at a time: while it runs, <cache>/fetch-running holds its PID and
start time; at the end it records its completion in <cache>/last-fetch, or
a failure in <cache>/fetch-failed. status reports all three, a marker whose
process is gone (or older than FETCH_MAX_AGE) as stale, and a fetch by
anything else (FETCH_HEAD newer than last-fetch) as outside git.py.

<rev> is a commit SHA (7 to 40 hex) or a ref name (origin/main, a tag),
or "ref" for the instance's ref. Paths are relative to the repository's top
folder and must lie in the instance's root (which may be a sub-folder).
Every line that points at code is printed as a citation part:
`<path>#L<n> @<sha12>`.

Rules:
- <key> is a codebase instance of this wiki. Its `roots:` are alternatives,
  the same clone on several machines: the first that is a folder here,
  inside a git work tree, is used (pick_root); for an operation at a SHA,
  a later one that has the SHA wins over one that hasn't (verify-all and
  drift-all: for each citation's SHA). Nothing from the
  caller reaches git except checked values; git runs without pager,
  external diff or textconv, one process per call, no shell.
- The only write is `fetch` (remote-tracking refs and objects in .git).
  No checkout, reset, worktree, clone or anything else that changes the
  clone or its files.
- Listings are capped.

Errors: `codebase: <message>` on stderr, exit 1. Run it from inside a wiki
(any directory of its git repo).
"""

from __future__ import annotations

import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("codebase: run it as {wiki} run codebase git.py ...")
sys.path.insert(0, d)
import wrapperlib  # noqa: E402

# -I leaves this folder off sys.path: its sibling modules (docs/adr.md, 4).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitcite  # noqa: E402
import gitrepo  # noqa: E402

import re  # noqa: E402
import signal  # noqa: E402
import time  # noqa: E402
from collections.abc import Callable  # noqa: E402

from gitrepo import LOGIN, Repo, err, git_env, github_repo, lines, pick_account, tool  # noqa: E402
from wrapperlib import Refused, out  # noqa: E402

OPS = ("status resolve fetch grep igrep show ls log blame branches contains drift verify "
       "drift-all verify-all").split()
NARGS = {"status": (0, 0), "fetch": (0, 0), "resolve": (1, 1), "contains": (1, 1),
         "show": (2, 3), "ls": (1, 2), "log": (1, 3), "branches": (0, 1), "blame": (3, 3),
         "drift": (3, 3), "verify": (3, 3), "verify-all": (1, 2), "drift-all": (1, 2)}
GREP_CAP = 200
SHOW_DEFAULT = 400
SHOW_MAX = 600
LIST_CAP = 500
LOG_CAP = 50
USAGE = "usage: git.py <key> <%s> [args]; see the comment at the top of git.py" % "|".join(OPS)

_SHA = re.compile(r"[0-9a-f]{7,40}", re.ASCII)
_PATFILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*", re.ASCII)
_FILTER = re.compile(r"[A-Za-z0-9._/-]{1,100}", re.ASCII)


# --- the operations ----------------------------------------------------------

def op_status(r: Repo, args: list[str]) -> int:
    remote = r.remote()
    head = r.out1("rev-parse", "--verify", "--quiet", "HEAD") or "none"
    branch = r.out1("symbolic-ref", "--quiet", "--short", "HEAD") or "(detached)"
    dirty = sum(1 for ln in lines(r.g("status", "--porcelain", "--", r.here)[1]) if ln)
    url = r.out1("remote", "get-url", remote) or "none"
    repo = github_repo(url)
    out("instance: " + r.key)
    out("root: %s (folder %s of %s)" % (r.root, r.here, r.top))
    for s in r.skipped:
        out("root skipped: " + s)
    out("remote: %s %s%s" % (remote, url, " (GitHub %s)" % repo if repo else ""))
    out("checkout: %s @ %s, %s" % (branch, head[:12], "%d uncommitted changes in the root" % dirty
                                   if dirty else "clean"))
    rsha = r.out1("rev-parse", "--verify", "--quiet", r.iref + "^{commit}")
    if rsha:
        out("ref: %s @ %s (%s)" % (r.iref, rsha[:12], r.date(rsha)))
        if head != "none":
            ab = (r.out1("rev-list", "--left-right", "--count", "HEAD..." + rsha) or "? ?").split()
            out("checkout vs ref: %s ahead, %s behind" % (ab[0], ab[-1]))
    else:
        out("ref: %s not found (fetch first?)" % r.iref)
    if r.out1("rev-parse", "--is-shallow-repository") == "true":
        sf = r.git_path("shallow")
        shas = []
        if os.path.isfile(sf):
            with open(sf, "rb") as f:
                shas = lines(f.read())
        since = sorted(d for d in (r.out1("log", "-1", "--format=%cs", s) for s in shas) if d)
        out("shallow: yes, history from %s (older log and blame unavailable)" % (since[0] if since else "?"))
    else:
        out("shallow: no")
    r.fetch_note()
    return 0


def op_resolve(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    out("%s %s (%s, %s)" % (args[0], sha, sha[:12], r.date(sha)))
    return 0


def _credentials(r: Repo, remote: str) -> tuple[str, list[str], dict[str, str]]:
    """(how fetch authenticates, git's -c options, its environment). Never
    prompts (a prompt hangs a Claude Bash call)."""
    env = git_env({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "",
                   "SSH_ASKPASS": ""})
    url = r.out1("config", "--get", "remote.%s.url" % remote) or ""  # as configured, before insteadOf
    gh = tool("gh") if url.startswith("https://github.com/") else None
    users = [u for u in r.inst.values("gh_user") if LOGIN.fullmatch(u)]
    picked = pick_account(gh, users) if gh and users else None
    if not picked:
        return "the user's git credentials", [], env
    env["CODEBASE_GH_TOKEN"] = picked[1]
    # An empty helper first drops the configured ones (e.g. a broken
    # Credential Manager); the token stays in the environment. git runs a
    # `!` helper with its own sh.
    return "gh account " + picked[0], ["-c", "credential.helper=", "-c", (
        'credential.helper=!f() { test "$1" = get && printf "username=x-access-token\\npassword=%s\\n" '
        '"$CODEBASE_GH_TOKEN"; }; f')], env


def _marker(r: Repo) -> tuple[str, str]:
    """One fetch at a time: (cache folder, start time) once a marker with
    this process's PID is created, only if absent. A stale one is replaced."""
    try:
        cache = r.cache()
    except Refused:
        raise Refused("can't create the cache folder %s." % r.cshow) from None
    st, pid, when = r.fetch_state()
    if st == 0:
        raise Refused("a fetch is already running (started %s, pid %s). Wait for it: run status until "
                      "'last fetch: completed' shows a new time." % (when, pid))
    if st == 2:
        gone(cache + "/fetch-running")
    t0 = time.strftime("%Y-%m-%d %H:%M")
    try:
        with open(cache + "/fetch-running", "x", encoding="utf-8") as f:
            f.write("%d %d %s\n" % (os.getpid(), int(time.time()), t0))
    except OSError:
        raise Refused("another fetch started just now; wait for it: run status until 'last fetch: "
                      "completed' shows a new time.") from None
    return cache, t0


def gone(f: str) -> None:
    try:
        os.remove(f)
    except OSError:
        pass


def op_fetch(r: Repo, args: list[str]) -> int:
    remote = r.remote()
    via, extra, env = _credentials(r, remote)
    cache, t0 = _marker(r)
    try:  # the marker is removed on every way out (a signal: sys.exit, under __main__)
        rc, _, e = r.g(*extra, "fetch", "--prune", "--no-tags", "--no-recurse-submodules", "--quiet",
                       remote, env=env)
        err(e)
        sha = r.out1("rev-parse", "--verify", "--quiet", r.iref + "^{commit}") if rc == 0 else None
        if not sha:
            msg = ("fetch from '%s' failed (using %s; started %s). git never prompts here: with an https "
                   "GitHub remote, set gh_user in the instance, or fix the git credentials." % (remote, via, t0)
                   if rc else "fetched, but '%s' is not found." % r.iref)
            with open(cache + "/fetch-failed", "w", encoding="utf-8") as f:
                f.write("%s: %s\n" % (t0, msg))
            raise Refused(msg)
        with open(cache + "/last-fetch", "w", encoding="utf-8") as f:
            f.write("%s, %s @ %s\n" % (time.strftime("%Y-%m-%d %H:%M"), r.iref, sha[:12]))
        gone(cache + "/fetch-failed")
        out("fetched %s (using %s, started %s); %s @ %s (%s)" % (remote, via, t0, r.iref, sha[:12],
                                                                 r.date(sha)))
        return 0
    finally:
        gone(cache + "/fetch-running")


def _patterns(r: Repo, args: list[str]) -> tuple[list[str], str, list[str]]:
    """(patterns, how they are shown, pathspecs) of a grep."""
    pats: list[str] = []
    shown = ""
    if args[0] == "-e":  # -e A -e B ... [<pathspec>]: or-ed
        while args and args[0] == "-e":
            if len(args) < 2:
                raise Refused("-e needs a regex after it.")
            pats.append(args[1])
            args = args[2:]
    elif args[0].startswith("@"):
        pats, shown = _patfile(r, args[0])
        args = args[1:]
    else:
        pats, args = [args[0]], args[1:]
    if len(pats) > 20:
        raise Refused("at most 20 -e patterns.")
    if any(not p or len(p) > 500 for p in pats):
        raise Refused("the regex must be 1 to 500 characters.")
    return pats, shown, args


def _patfile(r: Repo, arg: str) -> tuple[list[str], str]:
    pf = arg[1:]
    if not _PATFILE.fullmatch(pf):
        raise Refused("'%s': a pattern file is @<path below %s/> (letters, digits, . _ - /); for a regex "
                      "starting with @, use -e." % (arg, r.cshow))
    if wrapperlib.has_dots(pf):
        raise Refused("'.' and '..' are not allowed in a pattern file path.")
    f = r.cached(pf)
    if not os.path.isfile(f):
        raise Refused("pattern file '%s/%s' not found (a leading @ names a pattern file; for a regex "
                      "starting with @, use -e)." % (r.cshow, pf))
    pats: list[str] = []
    with open(f, "rb") as fh:
        for ln in lines(fh.read()):
            ln = ln[:-1] if ln.endswith("\r") else ln
            if not ln:
                continue
            if len(ln) > 500:
                raise Refused("pattern file line %d is longer than 500 characters." % (len(pats) + 1))
            if len(pats) >= 20:
                raise Refused("a pattern file holds at most 20 patterns.")
            pats.append(ln)
    if not pats:
        raise Refused("pattern file '%s/%s' has no patterns." % (r.cshow, pf))
    return pats, "%d patterns from %s: " % (len(pats), pf)


def op_grep(r: Repo, args: list[str], op: str) -> int:
    sha = r.rev(args[0])
    pats, shown, rest = _patterns(r, args[1:])
    # Pathspecs: up to 10, searched together; none means the root.
    if len(rest) > 10:
        raise Refused("at most 10 pathspecs.")
    specs = []
    for a in rest:
        if a.startswith("-"):
            raise Refused("'%s': '%s' takes no flags but -e, and -e goes before the pathspecs." % (a, op))
        specs.append(r.path_ok(a, glob=True))
    specs = specs or [r.here]
    flags = ["-n", "-I", "--no-color", "-E"] + (["-i"] if op == "igrep" else [])
    shown += "|".join(p.replace("\r", "") for p in pats if p.replace("\r", ""))
    out("@%s grep %s in %s" % (sha[:12], shown, " ".join(specs)))
    found, more = r.head(GREP_CAP, "grep", *flags, *[w for p in pats for w in ("-e", p)], sha, "--", *specs,
                         ok=(0, 1))  # 1: no match; above it git's error (a regex it can't compile)
    for ln in found:
        rest_ = ln.split(":", 1)[-1]  # drop "<sha>:"
        p, _, rest_ = rest_.partition(":")
        n, _, t = rest_.partition(":")
        out("%s#L%s: %s" % (p, n, gitrepo.cut(t)))
    if not found:
        out("no matches")
    elif more:  # git is stopped there, so the rest is not counted
        out("(more matches not shown; narrow the regex or the path)")
    return 0


def op_show(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    p = r.path_ok(args[1])
    if not r.is_blob(sha, p):
        raise Refused("'%s' is not a file at %s (a folder? use ls)." % (p, sha[:12]))
    x, y = gitrepo.rng(args[2]) if len(args) == 3 else (1, SHOW_DEFAULT)
    if y - x + 1 > SHOW_MAX:
        raise Refused("at most %d lines per call." % SHOW_MAX)
    rc, o, e = r.g("cat-file", "blob", "%s:%s" % (sha, p))
    err(e)
    body = lines(o)
    total = len(body)
    y = min(y, total)
    if x > total:
        raise Refused("'%s' has only %d lines." % (p, total))
    out("%s#L%d-L%d @%s (%d lines in the file)" % (p, x, y, sha[:12], total))
    for i in range(x, y + 1):
        out("%6d  %s" % (i, gitrepo.cut(body[i - 1])))
    if y < total:
        out("(more: show %s %s L%d-L%d)" % (args[0], p, y + 1, min(y + SHOW_DEFAULT, total)))
    return 0


def op_ls(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    p = r.path_ok(args[1]) if len(args) == 2 else r.here
    out("@%s ls %s" % (sha[:12], p))
    t = "tree" if p == "." else r.out1("cat-file", "-t", "%s:%s" % (sha, p))
    if t is None:
        raise Refused("'%s' does not exist at %s." % (p, sha[:12]))
    spec = ("" if p == "." else p + "/") if t == "tree" else p
    rc, o, e = r.g("ls-tree", "-l", sha, "--", *([spec] if spec else []))
    err(e)
    entries = lines(o)
    for ln in entries[:LIST_CAP]:
        meta, _, name = ln.partition("\t")
        m = meta.split()
        out("%s %s %s" % ("d" if m[1] == "tree" else "f", m[3], name))
    if len(entries) > LIST_CAP:
        out("(%d more entries not shown)" % (len(entries) - LIST_CAP))
    return 0


def op_log(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    fmt = "--format=%h %cs %an: %s"
    if len(args) == 3:
        p = r.path_ok(args[1])
        x, y = gitrepo.rng(args[2])
        if not r.is_blob(sha, p):
            raise Refused("'%s' is not a file at %s." % (p, sha[:12]))
        out("@%s log of %s#L%d-L%d" % (sha[:12], p, x, y))
        o = r.g("log", "--no-color", "-s", "-n", str(LOG_CAP), fmt, "-L", "%d,%d:%s" % (x, y, p), sha)[1]
        for ln in lines(o):
            if ln:
                out(ln)
    else:
        p = r.path_ok(args[1]) if len(args) == 2 else r.here
        out("@%s log of %s" % (sha[:12], p))
        rc, o, e = r.g("log", "--no-color", "-n", str(LOG_CAP), fmt, sha, "--", p)
        sys.stdout.buffer.write(o)
        err(e)
    if r.out1("rev-parse", "--is-shallow-repository") == "true":
        out("(shallow clone: history stops at the shallow boundary)")
    return 0


def op_blame(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    p = r.path_ok(args[1])
    x, y = gitrepo.rng(args[2])
    if y - x + 1 > SHOW_MAX:
        raise Refused("at most %d lines per call." % SHOW_MAX)
    if not r.is_blob(sha, p):
        raise Refused("'%s' is not a file at %s." % (p, sha[:12]))
    out("@%s blame %s#L%d-L%d" % (sha[:12], p, x, y))
    rc, o, e = r.g("blame", "--no-progress", "--date=short", "-L", "%d,%d" % (x, y), sha, "--", p)
    for ln in o.split(b"\n")[:-1] if o.endswith(b"\n") else o.split(b"\n") if o else []:
        sys.stdout.buffer.write(ln[:gitrepo.LINE_CAP] + b"\n")  # cut -c: bytes
    err(e)
    return 0


def _remote_branches(r: Repo, *args: str) -> list[str]:
    """Remote branches without refs/remotes/ (git branch -r --format)."""
    rc, o, e = r.g("branch", "-r", "--no-color", *args)
    err(e)
    return [ln[len("refs/remotes/"):] if ln.startswith("refs/remotes/") else ln for ln in lines(o)]


def op_branches(r: Repo, args: list[str]) -> int:
    f = args[0] if args else ""
    if args and not _FILTER.fullmatch(f):
        raise Refused("the filter is a plain text (letters, digits, . _ / -).")
    # refs/remotes/<remote>/HEAD is an alias, not a branch.
    got = _remote_branches(r, "--format=%(refname) %(objectname:short=12) %(committerdate:short)")
    keep = [ln for ln in got if not re.match(r"[^ ]*/HEAD ", ln) and f in ln]
    for ln in keep[:LIST_CAP]:
        out(ln)
    return 0


def op_contains(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    b = [ln for ln in _remote_branches(r, "--contains", sha, "--format=%(refname)") if not ln.endswith("/HEAD")]
    for ln in b[:50]:
        out(ln)
    if not b:
        out("unpushed: %s is on no remote branch" % sha[:12])
    return 0


def _ops() -> dict[str, Callable[[Repo, list[str]], int]]:
    return {"status": op_status, "resolve": op_resolve, "fetch": op_fetch,
            "grep": lambda r, a: op_grep(r, a, "grep"), "igrep": lambda r, a: op_grep(r, a, "igrep"),
            "show": op_show, "ls": op_ls, "log": op_log, "blame": op_blame, "branches": op_branches,
            "contains": op_contains,
            "verify": lambda r, a: gitcite.one(r, "verify", a), "drift": lambda r, a: gitcite.one(r, "drift", a),
            "verify-all": lambda r, a: gitcite.all_(r, "verify", a),
            "drift-all": lambda r, a: gitcite.all_(r, "drift", a)}


def _counts(op: str, args: list[str]) -> None:
    """Operation allowlist and argument counts, before anything touches git."""
    n = len(args)
    if op in ("grep", "igrep"):
        if any(a in ("-i", "--ignore-case") for a in args):
            raise Refused("'%s' takes no -i; use igrep for a case-insensitive search." % op)
        lo, hi = (3, 99) if args[1:2] == ["-e"] else (2, 12)
    elif op in NARGS:
        lo, hi = NARGS[op]
    else:
        raise Refused("operation '%s' is not allowed; read-only ops are: %s" % (op, " ".join(OPS)))
    if not lo <= n <= hi:
        raise Refused("'%s' takes %d to %d arguments, got %d. %s" % (op, lo, hi, n, USAGE))
    if op.endswith("-all") and n == 2 and args[1] != "--all":
        raise Refused("'%s' takes <file> [--all], got '%s'." % (op, args[1]))
    if any("\n" in a for a in args):
        raise Refused("arguments may not contain a newline.")


def _no_bare(argv: list[str]) -> list[str]:
    """argv without its free-standing `--` arguments. An option's value is
    taken first: the argument after a -e is its regex, a `--` or a -e too."""
    kept: list[str] = []
    value = False
    for a in argv:
        if value or a != "--":
            kept.append(a)
        value = not value and a == "-e"
    return kept


def _main(argv: list[str]) -> int:
    argv = _no_bare(argv)
    if len(argv) < 2:
        raise Refused(USAGE)
    key, op, args = argv[0], argv[1], argv[2:]
    _counts(op, args)
    inst = wrapperlib.instance(key, "codebase")
    pinned = op not in ("status", "fetch", "branches") and not op.endswith("-all") and _SHA.fullmatch(args[0])
    r = Repo(inst, args[0] if pinned else None)
    return _ops()[op](r, args)


def main(argv: list[str]) -> int:
    return wrapperlib.main("codebase", _main, argv)


def _stop(signum: int, frame: object) -> None:
    sys.exit(1)  # fetch's marker is removed on the way out


if __name__ == "__main__":
    for s in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), _stop)
    sys.exit(main(sys.argv[1:]))
