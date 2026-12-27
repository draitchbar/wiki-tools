"""git.py: read-only access to a codebase source (a git clone) for the wiki.

  {wiki} run codebase git.py <key> status
  {wiki} run codebase git.py <key> resolve  <rev>
  {wiki} run codebase git.py <key> fetch
  {wiki} run codebase git.py <key> grep     <rev> '<regex>' ['<pathspec>' ...]
  {wiki} run codebase git.py <key> igrep    <rev> '<regex>' ['<pathspec>' ...]
  {wiki} run codebase git.py <key> files    <rev> '<regex>' ['<pathspec>' ...]
  (all three also take -e '<regex>' -e '<regex>' ... for <regex>: a match
  if any does; at most 20. Up to 10 pathspecs, `.` for the whole root.
  grep and igrep take the flags -i (as igrep) -l -n (a no-op) -w -F,
  -A/-B/-C <n> (context, n up to 10), -x '<path>' (an exclusion, up to
  10) and --bulk; files takes -i. A flag may stand anywhere after the
  operation; any other is refused. A regex that starts with - starts
  with a bracket instead ('[-]x'): outside -e it would be a flag, and the
  call form's quoted text can't start with -. files searches path names,
  with Python's regexes, and takes no pattern file; see gitgrep.py)
  {wiki} run codebase git.py <key> show     <rev> '<path>' [Lx-Ly]
  (the range also as two numbers, `show <rev> '<path>' 160 200`, or on the
  path as a citation has it, `show <rev> '<path>#L160-L200'`; no flags. A last word C<n> prints the
  lines whole, not cut at 300 characters, the first from its character n;
  at most 20,000 characters a call, then the range that goes on)
  {wiki} run codebase git.py <key> ls       <rev> ['<path>']
  {wiki} run codebase git.py <key> log      <rev> ['<path>' [Lx-Ly]]
  (with -n <k>, anywhere after the operation, the newest k commits only,
  k from 1 to 50; without it 50. No other flag)
  {wiki} run codebase git.py <key> blame    <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> branches ['<text>']
  {wiki} run codebase git.py <key> contains <rev> ['<text>']
  (the remote branches that hold <rev>, at most 50; a cut list says how
  many it left out. <text>: only the names that hold it, as for branches)
  {wiki} run codebase git.py <key> drift    <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> verify   <rev> '<path>' Lx-Ly
  {wiki} run codebase git.py <key> verify-all <file> [--all]
  {wiki} run codebase git.py <key> drift-all  <file> [--all]

Run only by `wiki.py run`, as `<py> -I -S -X utf8 git.py ...`; it imports
wrapperlib from the folder `wiki.py run` names in WIKI_PLUGIN_SCRIPTS, and
gitcite.py (verify, drift and their -all forms) and gitgrep.py (grep,
igrep, files, the bulk list) from its own folder. A bare `--` argument is
ignored anywhere, but right after a flag that takes a value (grep's -e,
-x, -A, -B and -C, files' -e, log's -n): there it is that flag's value, as
any argument is.

A grep leaves bulk out unless it has --bulk: the files over 1 MiB and the
files of the same extension beside them (gitgrep.py), and says so in a
line after its header. The list is made once per SHA and kept in the
instance's cache folder as bulk-<sha12>.txt.

verify-all and drift-all run verify or drift on every citation
`<path>#L<x>-L<y> @<sha>` in <file>: @<path below the cache folder> (a run's
answer.md) or a path relative to the wiki (a page). At most 300 citations.
A citation with another codebase instance's key right in front is skipped
and counted in the tally, per key. They print only results other than
ok/unchanged (all with --all) and a tally; drift-all also prints when the ref was last fetched.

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
anything else (FETCH_HEAD newer than both last-fetch and fetch-failed: a
failed fetch touches FETCH_HEAD too) as outside git.py. A failed fetch that
used a gh account quotes git's own first fatal: or error: line, in its
message and in fetch-failed; status also names the gh account that would
be used (the name, never the token).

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
- The only write to the clone is `fetch` (remote-tracking refs and objects
  in .git).
  No checkout, reset, worktree, clone or anything else that changes the
  clone or its files.
- Listings are capped.

Errors: `codebase: <message>` on stderr, exit 1. Run it from inside a wiki
(any directory of its git repo).
"""

from __future__ import annotations

import contextlib
import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("codebase: run it as {wiki} run codebase git.py ...")
sys.path.insert(0, d)
import wrapperlib  # noqa: E402

# -I leaves this folder off sys.path: its sibling modules (docs/adr.md, 4).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import re  # noqa: E402
import signal  # noqa: E402
import time  # noqa: E402
from collections.abc import Callable  # noqa: E402

import gitcite  # noqa: E402
import gitgrep  # noqa: E402
import gitrepo  # noqa: E402
from gitrepo import LOGIN, Repo, err, git_env, github_repo, lines, pick_account, tool  # noqa: E402
from wrapperlib import Refused, out  # noqa: E402

OPS = ["status", "resolve", "fetch", "grep", "igrep", "files", "show", "ls", "log", "blame", "branches",
       "contains", "drift", "verify", "drift-all", "verify-all"]
NARGS = {"status": (0, 0), "fetch": (0, 0), "resolve": (1, 1), "contains": (1, 2),
         "show": (2, 5), "ls": (1, 2), "log": (1, 3), "branches": (0, 1), "blame": (3, 3),
         "drift": (3, 3), "verify": (3, 3), "verify-all": (1, 2), "drift-all": (1, 2)}
# The normalising pass (_flags): per operation, its flags (each with what
# its value is, "" for none), how a refusal names them, and what it adds.
_DASH = " (a regex that starts with - starts with a bracket instead: '[-]x')"
FLAGS = {"grep": (*gitgrep.GREP, _DASH), "igrep": (*gitgrep.GREP, _DASH), "files": (*gitgrep.FILES, _DASH),
         "log": ({"-n": "a number of commits"}, "-n <k> (the newest k commits, k from 1 to 50) and no other flag",
                 ""),
         "show": ({}, ("no flags: the range goes after the path as Lx-Ly or as two numbers, or on it as "
                       "'<path>#Lx-Ly'"), "")}
_VALUED = ("-e", "-x", "-A", "-B", "-C")
SHOW_DEFAULT = 400
SHOW_MAX = 600
LIST_CAP = 500
LOG_CAP = 50
CONTAINS_CAP = 50
USAGE = "usage: git.py <key> <%s> [args]; see the comment at the top of git.py" % "|".join(OPS)

_SHA = re.compile(r"[0-9a-f]{7,40}", re.ASCII)
_FILTER = re.compile(r"[A-Za-z0-9._/-]{1,100}", re.ASCII)
_NUM = re.compile(r"[0-9]{1,7}", re.ASCII)
_FROM = re.compile(r"C([0-9]{1,7})", re.ASCII)
_CITED = re.compile(r"(.+)#(L[0-9]{1,7}(?:-L?[0-9]{1,7})?)", re.ASCII | re.DOTALL)


# --- the operations ----------------------------------------------------------

def op_status(r: Repo, args: list[str]) -> int:  # noqa: ARG001  # _ops calls every op with (r, args)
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
    if r.inst.values("gh_user"):
        out(gitrepo.account_note(r.inst.values("gh_user")))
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
    with contextlib.suppress(OSError):
        os.remove(f)


def op_fetch(r: Repo, args: list[str]) -> int:  # noqa: ARG001  # _ops calls every op with (r, args)
    remote = r.remote()
    via, extra, env = _credentials(r, remote)
    cache, t0 = _marker(r)
    try:  # the marker is removed on every way out (a signal: sys.exit, under __main__)
        rc, _, e = r.g(*extra, "fetch", "--prune", "--no-tags", "--no-recurse-submodules", "--quiet",
                       remote, env=env)
        err(e)
        sha = r.out1("rev-parse", "--verify", "--quiet", r.iref + "^{commit}") if rc == 0 else None
        if not sha:
            msg = "fetched, but '%s' is not found." % r.iref
            if rc and via.startswith("gh account "):  # not about which credentials: git's own reason
                msg = "fetch from '%s' failed (using %s; started %s): %s. See git's message above." % (
                    remote, via, t0, (gitrepo.said(e) or "git exit code %d" % rc)[:200].rstrip("."))
            elif rc:
                msg = ("fetch from '%s' failed (using %s; started %s). git never prompts here: with an https "
                       "GitHub remote, set gh_user in the instance, or fix the git credentials." % (remote, via, t0))
            # git's line may hold bytes that are no UTF-8 (a path): written as they came.
            with open(cache + "/fetch-failed", "w", encoding="utf-8", errors="surrogateescape") as f:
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


def _show_args(args: list[str]) -> tuple[str, str, int]:
    """show's arguments after <rev>: (path, range or "", the character C<n>
    starts at, 0 without it)."""
    given, span = args[0], args[1:]
    start = _FROM.fullmatch(span[-1]) if span else None
    if start:
        span = span[:-1]
        if int(start.group(1)) < 1:
            raise Refused("'%s': characters are counted from C1." % start.group())
    cited = _CITED.fullmatch(given) if not span else None
    if cited:  # '<path>#Lx-Ly', as a citation has it
        given, span = cited.group(1), [cited.group(2)]
    if len(span) > 2:
        raise Refused("'show' takes one range (Lx-Ly or two line numbers), then C<n> or nothing.")
    if len(span) == 2:
        if not all(_NUM.fullmatch(a) for a in span):
            raise Refused("'%s %s': 'show' takes the range as Lx-Ly or as two line numbers (show <rev> '<path>' "
                          "160 200)." % (span[0], span[1]))
        span = ["-".join(span)]
    return given, span[0] if span else "", int(start.group(1)) if start else 0


def op_show(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    given, span, c = _show_args(args[1:])
    p = r.path_ok(given)
    if not r.is_blob(sha, p):
        raise Refused("'%s' is not a file at %s (a folder? use ls)." % (p, sha[:12]))
    x, y = gitrepo.rng(span) if span else (1, SHOW_DEFAULT)
    if y - x + 1 > SHOW_MAX:
        raise Refused("at most %d lines per call." % SHOW_MAX)
    _rc, o, e = r.g("cat-file", "blob", "%s:%s" % (sha, p))
    err(e)
    body = lines(o)
    total = len(body)
    y = min(y, total)
    if x > total:
        raise Refused("'%s' has only %d lines." % (p, total))
    if c > max(1, len(body[x - 1])):
        raise Refused("L%d of '%s' has only %d characters." % (x, p, len(body[x - 1])))
    rows, rest = (gitrepo.whole(body, x, y, c) if c
                  else ([(i, gitrepo.cut(body[i - 1])) for i in range(x, y + 1)], ""))
    out("%s#L%d-L%d @%s (%d lines in the file)%s" % (p, x, y, sha[:12], total,
                                                     ", from character %d" % c if c > 1 else ""))
    for i, ln in rows:
        out("%6d  %s" % (i, ln))
    if rest:
        out("(more, at most %d characters per call: show %s %s %s)" % (gitrepo.WHOLE_CAP, args[0], p, rest))
    elif y < total:
        out("(more: show %s %s L%d-L%d%s)" % (args[0], p, y + 1, min(y + SHOW_DEFAULT, total), " C1" if c else ""))
    return 0


def op_ls(r: Repo, args: list[str]) -> int:
    sha = r.rev(args[0])
    p = r.path_ok(args[1]) if len(args) == 2 else r.here
    out("@%s ls %s" % (sha[:12], p))
    t = "tree" if p == "." else r.out1("cat-file", "-t", "%s:%s" % (sha, p))
    if t is None:
        raise Refused("'%s' does not exist at %s." % (p, sha[:12]))
    spec = ("" if p == "." else p + "/") if t == "tree" else p
    _rc, o, e = r.g("ls-tree", "-l", sha, "--", *([spec] if spec else []))
    err(e)
    entries = lines(o)
    for ln in entries[:LIST_CAP]:
        meta, _, name = ln.partition("\t")
        m = meta.split()
        out("%s %s %s" % ("d" if m[1] == "tree" else "f", m[3], name))
    if len(entries) > LIST_CAP:
        out("(%d more entries not shown)" % (len(entries) - LIST_CAP))
    return 0


def _log_n(opts: list[gitgrep.Opt]) -> str:
    """log's -n <k>: how many commits, LOG_CAP without it; the last one counts."""
    k = str(LOG_CAP)
    for _, v, _ in opts:
        if not re.fullmatch(r"[0-9]{1,3}", v, re.ASCII) or not 1 <= int(v) <= LOG_CAP:
            raise Refused("'%s': log -n takes a number of commits from 1 to %d (at most %d commits per call; "
                          "narrow the path or the range for older ones)." % (v, LOG_CAP, LOG_CAP))
        k = str(int(v))
    return k


def op_log(r: Repo, args: list[str], opts: list[gitgrep.Opt]) -> int:
    sha = r.rev(args[0])
    fmt = "--format=%h %cs %an: %s"  # %h at --abbrev=12, as the other operations print a SHA
    k = _log_n(opts)
    if len(args) == 3:
        p = r.path_ok(args[1])
        x, y = gitrepo.rng(args[2])
        if not r.is_blob(sha, p):
            raise Refused("'%s' is not a file at %s." % (p, sha[:12]))
        out("@%s log of %s#L%d-L%d" % (sha[:12], p, x, y))
        o = r.g("log", "--no-color", "--abbrev=12", "-s", "-n", k, fmt, "-L", "%d,%d:%s" % (x, y, p), sha)[1]
        for ln in lines(o):
            if ln:
                out(ln)
    else:
        p = r.path_ok(args[1]) if len(args) == 2 else r.here
        out("@%s log of %s" % (sha[:12], p))
        _rc, o, e = r.g("log", "--no-color", "--abbrev=12", "-n", k, fmt, sha, "--", p)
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
    _rc, o, e = r.g("blame", "--no-progress", "--date=short", "-L", "%d,%d" % (x, y), sha, "--", p)
    for ln in o.split(b"\n")[:-1] if o.endswith(b"\n") else o.split(b"\n") if o else []:
        sys.stdout.buffer.write(ln[:gitrepo.LINE_CAP] + b"\n")  # cut -c: bytes
    err(e)
    return 0


def _remote_branches(r: Repo, *args: str) -> list[str]:
    """Remote branches without refs/remotes/ (git branch -r --format)."""
    _rc, o, e = r.g("branch", "-r", "--no-color", *args)
    err(e)
    return [ln.removeprefix("refs/remotes/") for ln in lines(o)]


def _filter(args: list[str]) -> str:
    """The optional branch-name filter, "" without one."""
    if args and not _FILTER.fullmatch(args[0]):
        raise Refused("the filter is a plain text (letters, digits, . _ / -).")
    return args[0] if args else ""


def op_branches(r: Repo, args: list[str]) -> int:
    f = _filter(args)
    # refs/remotes/<remote>/HEAD is an alias, not a branch.
    got = _remote_branches(r, "--format=%(refname) %(objectname:short=12) %(committerdate:short)")
    keep = [ln for ln in got if not re.match(r"[^ ]*/HEAD ", ln) and f in ln]
    for ln in keep[:LIST_CAP]:
        out(ln)
    return 0


def op_contains(r: Repo, args: list[str]) -> int:
    f = _filter(args[1:])
    sha = r.rev(args[0])
    b = [ln for ln in _remote_branches(r, "--contains", sha, "--format=%(refname)") if not ln.endswith("/HEAD")]
    keep = [ln for ln in b if f in ln]
    for ln in keep[:CONTAINS_CAP]:
        out(ln)
    if len(keep) > CONTAINS_CAP:
        out("(%d more; give a filter)" % (len(keep) - CONTAINS_CAP))
    if not b:
        out("unpushed: %s is on no remote branch" % sha[:12])
    return 0


def _ops(opts: list[gitgrep.Opt]) -> dict[str, Callable[[Repo, list[str]], int]]:
    return {"status": op_status, "resolve": op_resolve, "fetch": op_fetch,
            "grep": lambda r, a: gitgrep.op_grep(r, a, opts, "grep"),
            "igrep": lambda r, a: gitgrep.op_grep(r, a, opts, "igrep"),
            "files": lambda r, a: gitgrep.op_files(r, a, opts),
            "show": op_show, "ls": op_ls, "log": lambda r, a: op_log(r, a, opts), "blame": op_blame, "branches": op_branches,
            "contains": op_contains,
            "verify": lambda r, a: gitcite.one(r, "verify", a), "drift": lambda r, a: gitcite.one(r, "drift", a),
            "verify-all": lambda r, a: gitcite.all_(r, "verify", a),
            "drift-all": lambda r, a: gitcite.all_(r, "drift", a)}


def _counts(op: str, args: list[str], given: list[str]) -> None:
    """Operation allowlist and argument counts, before anything touches
    git. args: the arguments without the operation's flags; given: all."""
    n = len(args)
    if op not in OPS:
        raise Refused("operation '%s' is not allowed; read-only ops are: %s" % (op, " ".join(OPS)))
    if op not in NARGS:  # grep, igrep, files: gitgrep.py counts what follows <rev>
        if not n:
            raise Refused("'%s' takes a <rev> first, got none. %s" % (op, USAGE))
    elif not NARGS[op][0] <= n <= NARGS[op][1]:
        raise Refused("'%s' takes %d to %d arguments, got %d. %s" % (op, *NARGS[op], n, USAGE))
    if op.endswith("-all") and n == 2 and args[1] != "--all":
        raise Refused("'%s' takes <file> [--all], got '%s'." % (op, args[1]))
    if any("\n" in a for a in given):
        raise Refused("arguments may not contain a newline.")


def _no_bare(argv: list[str]) -> list[str]:
    """argv without its free-standing `--` arguments. A flag's value is
    taken first: the argument after a -e is its regex, a `--` or a -e too
    (and so after the operation's other flags that take a value: grep's
    -x, -A, -B and -C, log's -n)."""
    kept: list[str] = []
    value = False
    for a in argv:
        if value or a != "--":
            kept.append(a)
        op = kept[1] if len(kept) > 1 else ""
        valued = [f for f, what in FLAGS[op][0].items() if what] if op in FLAGS else _VALUED
        value = not value and a in valued
    return kept


def _flags(op: str, args: list[str]) -> tuple[list[str], list[gitgrep.Opt]]:
    """The normalising pass: (args without the operation's flags, the flags
    as (flag, its value or "", how many other arguments stood before it)).
    A flag may stand anywhere after the operation, before <rev> too, so
    args[0] is <rev> again for the count and for the choice of the clone.
    A flag's value is taken as it is, a -e or a -x too."""
    if op not in FLAGS:
        return args, []
    table, named, more = FLAGS[op]
    rest: list[str] = []
    opts: list[gitgrep.Opt] = []
    words = iter(args)
    for a in words:
        if a in table:
            v = next(words, None) if table[a] else ""
            if v is None:
                raise Refused("%s needs %s after it." % (a, table[a]))
            opts.append((a, v, len(rest)))
        elif a.startswith("-"):
            raise Refused("'%s': %s takes %s%s; for anything else see the contract." % (a, op, named, more))
        else:
            rest.append(a)
    return rest, opts


def _main(argv: list[str]) -> int:
    argv = _no_bare(argv)
    if len(argv) < 2:
        raise Refused(USAGE)
    key, op = argv[0], argv[1]
    args, opts = _flags(op, argv[2:])
    _counts(op, args, argv[2:])
    inst = wrapperlib.instance(key, "codebase")
    pinned = op not in ("status", "fetch", "branches") and not op.endswith("-all") and _SHA.fullmatch(args[0])
    r = Repo(inst, args[0] if pinned else None)
    if op not in ("status", "fetch", "branches", "resolve") and not op.endswith("-all"):
        r.op = op  # args[0] is <rev>: a refused one says where it goes (Repo.no_rev)
    return _ops(opts)[op](r, args)


def main(argv: list[str]) -> int:
    return wrapperlib.main("codebase", _main, argv)


def _stop(_signum: int, _frame: object) -> None:
    sys.exit(1)  # fetch's marker is removed on the way out


if __name__ == "__main__":
    for s in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), _stop)
    sys.exit(main(sys.argv[1:]))
