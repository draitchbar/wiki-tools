"""gh.py: read-only GitHub context (PRs, issues) for a codebase source.

  {wiki} run codebase gh.py <key> pr-of        <sha>
  {wiki} run codebase gh.py <key> pr           <number>
  {wiki} run codebase gh.py <key> pr-diff      <number>
  {wiki} run codebase gh.py <key> pr-search    '<query>'
  {wiki} run codebase gh.py <key> issue        <number>
  {wiki} run codebase gh.py <key> issue-search '<query>'

Run only by `wiki.py run`, as `<py> -I -S -X utf8 gh.py ...`; it imports
wrapperlib from the folder `wiki.py run` names in WIKI_PLUGIN_SCRIPTS, and
gitrepo.py from its own folder. A bare `--` argument is ignored anywhere.

Rules:
- <key> is a codebase instance with gh_user; the repository is the
  GitHub remote of its clone (the first usable `roots:` item, gitrepo).
- Only these GET operations reach gh, found on PATH and run by its path.
  The account is picked per call: the first of the gh_user alternatives
  that gh has a github.com token for (`gh auth token`), passed as GH_TOKEN;
  the active account is never switched.
- gh prints JSON (--json, or the API's reply) and this wrapper formats it,
  so no jq program goes on a command line (a gh that is a batch file,
  .cmd or .bat, would hand it to cmd.exe); a query with a character
  cmd.exe would interpret is refused for such a gh.
- No version pin: any gh works as long as its help output still shows the
  syntax this wrapper relies on (check_syntax). Recorded from gh 2.103.2
  (2026-10-23) on 2026-10-31.
- gh never prompts here (GH_PROMPT_DISABLED); output is capped.

Errors: `codebase-gh: <message>` on stderr, exit 1; gh's own failure: its
message and exit code. Run it from inside a wiki (any directory of its git
repo).
"""

from __future__ import annotations

import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("codebase-gh: run it as {wiki} run codebase gh.py ...")
sys.path.insert(0, d)
import wrapperlib  # noqa: E402

# -I leaves this folder off sys.path: its sibling modules (docs/adr.md, 4).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json  # noqa: E402
import re  # noqa: E402

import gitrepo  # noqa: E402
from gitrepo import LOGIN, err, github_repo, run, text, tool  # noqa: E402
from wrapperlib import Refused, out  # noqa: E402

OPS = ("pr-of", "pr", "pr-diff", "pr-search", "issue", "issue-search")
CAP = 400
DIFF_CAP = 1500
_SHA = re.compile(r"[0-9a-f]{7,40}", re.ASCII)
_NUMBER = re.compile(r"[0-9]{1,7}", re.ASCII)
_CMD_META = re.compile(r'[&|<>^%!"()\r\n]')
# Per operation: the help command and what its output must still show.
SYNTAX = {
    "auth": (("auth", "token"), ("gh auth token [flags]", "-h, --hostname string", "-u, --user string")),
    "pr-of": (("api",), ("gh api <endpoint> [flags]", "-X, --method string")),
    "pr": (("pr", "view"), ("gh pr view [<number> | <url> | <branch>] [flags]", "--json")),
    "pr-diff": (("pr", "diff"), ("gh pr diff [<number> | <url> | <branch>] [flags]", "--color")),
    "pr-search": (("pr", "list"), ("gh pr list [flags]", "--search", "--state")),
    "issue": (("issue", "view"), ("gh issue view {<number> | <url>} [flags]", "--json")),
    "issue-search": (("issue", "list"), ("gh issue list [flags]", "--search", "--state")),
}


def check_arg(op: str, arg: str) -> None:
    """Operation allowlist and argument shape, before anything touches gh."""
    if op not in OPS:
        raise Refused("operation '%s' is not allowed; read-only ops are: %s" % (op, " ".join(OPS)))
    if "\n" in arg:
        raise Refused("the argument may not contain a newline.")
    if op == "pr-of" and not _SHA.fullmatch(arg):
        raise Refused("pr-of takes a commit SHA (7 to 40 hex).")
    if op in ("pr", "pr-diff", "issue") and not _NUMBER.fullmatch(arg):
        raise Refused("%s takes a number." % op)
    if op.endswith("-search") and not 1 <= len(arg) <= 200:
        raise Refused("the query must be 1 to 200 characters.")


def check_syntax(gh: str, op: str) -> None:
    for name in ("auth", op):
        cmd, wants = SYNTAX[name]
        _rc, o, e = run([gh, *cmd, "--help"], gitrepo.gh_env())
        help_ = text(o + e)
        for want in wants:
            if want not in help_:
                raise Refused("gh syntax changed (missing '%s'). Re-record the help output and review "
                              "gh.py before using it." % want)


def s(v: object) -> str:
    """A value as jq's string interpolation shows it."""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def get(v: object, *keys: str) -> object:
    """jq's .a.b: null through anything that isn't an object."""
    for k in keys:
        v = v.get(k) if isinstance(v, dict) else None
    return v


def first(v: object, n: int) -> object:
    """jq's .[0:n] of a string (null stays null)."""
    return v[:n] if isinstance(v, str) else v


def items(v: object) -> list[object]:
    return v if isinstance(v, list) else []


def either(v: object, alt: str) -> object:
    """jq's `v // alt`."""
    return alt if v is None or v is False else v


def fmt_pr(p: object) -> str:
    files = "\n".join(s(get(f, "path")) for f in items(get(p, "files")))
    reviews = "\n".join("- %s %s: %s" % (s(get(r, "author", "login")), s(get(r, "state")),
                                          s(first(get(r, "body"), 500))) for r in items(get(p, "reviews")))
    return ("#%s %s\n%s; merged %s; by %s; %s\n\n%s\n\nFiles:\n%s\n\nReviews:\n%s\n\nComments:\n%s" % (
        s(get(p, "number")), s(get(p, "title")), s(get(p, "state")), s(either(get(p, "mergedAt"), "no")),
        s(get(p, "author", "login")), s(get(p, "url")), s(first(get(p, "body"), 4000)), files, reviews,
        comments(p)))


def comments(p: object) -> str:
    return "\n".join("- %s: %s" % (s(get(c, "author", "login")), s(first(get(c, "body"), 500)))
                     for c in items(get(p, "comments")))


def fmt_issue(i: object) -> str:
    return "#%s %s\n%s; by %s; %s\n\n%s\n\nComments:\n%s" % (
        s(get(i, "number")), s(get(i, "title")), s(get(i, "state")), s(get(i, "author", "login")),
        s(get(i, "url")), s(first(get(i, "body"), 4000)), comments(i))


def fmt_list(v: object, merged: str) -> list[str]:
    """`#<n> <title> (<state>; [merged <when>; ]<url>)` per item."""
    return ["#%s %s (%s; %s%s)" % (s(get(x, "number")), s(get(x, "title")), s(get(x, "state")),
                                   "merged %s; " % s(either(get(x, merged), "no")) if merged else "",
                                   s(get(x, "html_url" if merged == "merged_at" else "url"))) for x in items(v)]


def gh_call(op: str, arg: str, repo: str, sha: str) -> list[str]:
    """gh's arguments for op."""
    if op == "pr-of":
        return ["api", "-X", "GET", "repos/%s/commits/%s/pulls" % (repo, sha)]
    if op == "pr":
        return ["pr", "view", arg, "-R", repo, "--json",
                "number,title,author,state,mergedAt,url,body,files,reviews,comments"]
    if op == "pr-diff":
        return ["pr", "diff", arg, "-R", repo, "--color", "never"]
    if op == "pr-search":
        return ["pr", "list", "-R", repo, "--state", "all", "--search", arg, "--limit", "30", "--json",
                "number,title,state,mergedAt,url"]
    if op == "issue":
        return ["issue", "view", arg, "-R", repo, "--json", "number,title,state,author,url,body,comments"]
    return ["issue", "list", "-R", repo, "--state", "all", "--search", arg, "--limit", "30", "--json",
            "number,title,state,url"]


def shown(op: str, o: bytes) -> list[str]:
    """gh's output as this wrapper prints it."""
    if op == "pr-diff":
        diff = text(o).split("\n")[:-1] if o.endswith(b"\n") else text(o).split("\n") if o else []
        more = ["(%d more diff lines not shown)" % (len(diff) - DIFF_CAP)] if len(diff) > DIFF_CAP else []
        return diff[:DIFF_CAP] + more
    try:
        v = json.loads(o.decode("utf-8"))
    except ValueError:
        raise Refused("gh's reply is not JSON.") from None
    if op == "pr-of":
        return "\n".join(fmt_list(v, "merged_at")).split("\n")[:50] if items(v) else []
    if op in ("pr", "issue"):
        return (fmt_pr(v) if op == "pr" else fmt_issue(v)).split("\n")[:CAP]
    return fmt_list(v, "mergedAt" if op == "pr-search" else "")


def _repo(key: str, op: str, arg: str) -> tuple[list[str], str, str]:
    """(gh accounts, owner/repo, the commit for pr-of) of the instance; the
    checks keep the old bash wrapper's order."""
    inst = wrapperlib.instance(key, "codebase")
    users = inst.values("gh_user")
    if not users:
        raise Refused("instance '%s' has no gh_user, so PR and issue context is off. Add gh_user to %s to "
                      "turn it on." % (key, inst.file))
    for u in users:
        if not LOGIN.fullmatch(u):
            raise Refused("gh_user '%s' is not a GitHub login." % u)
    git, genv = gitrepo.git_tool(), gitrepo.git_env()
    top = gitrepo.pick_root(inst, git, genv, arg if op == "pr-of" else None).top
    rc, o, _ = run([git, "-C", top, "remote", "get-url", "origin"], genv)
    if rc != 0:
        raise Refused("the root of '%s' has no 'origin' remote." % key)
    url = text(o).rstrip("\n")
    repo = github_repo(url)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo, re.ASCII):
        raise Refused("origin (%s) is not a GitHub repository." % url)
    if op != "pr-of":
        return users, repo, ""
    rc, o, _ = run([git, "-C", top, "rev-parse", "--verify", "--quiet", arg + "^{commit}"], genv)
    if rc != 0:
        raise Refused("'%s' is not a commit in this clone." % arg)
    return users, repo, text(o).strip()


def _token(gh: str, users: list[str]) -> str:
    picked = gitrepo.pick_account(gh, users)
    if picked:
        return picked[1]
    if len(users) == 1:
        raise Refused("gh has no token for account '%s' (gh auth status lists the accounts; the user logs "
                      "in with gh auth login)." % users[0])
    raise Refused("gh has no token for any of the accounts %s, so PR and issue context is off (gh auth "
                  "status lists the accounts; the user logs in with gh auth login)."
                  % ", ".join("'%s'" % u for u in users))


def _main(argv: list[str]) -> int:
    argv = [a for a in argv if a != "--"]
    if len(argv) != 3:
        raise Refused("usage: gh.py <key> <%s> <arg>" % "|".join(OPS))
    key, op, arg = argv
    check_arg(op, arg)
    users, repo, sha = _repo(key, op, arg)
    # gh present and still speaking the syntax this wrapper was written for.
    gh = tool("gh")
    if not gh:
        raise Refused("'gh' not found on PATH.")
    if gh.lower().endswith((".cmd", ".bat")) and _CMD_META.search(arg):
        raise Refused("gh is a batch file (%s); the query has a character cmd.exe would interpret "
                      "(& | < > ^ %% ! \" ( )); leave it out." % gh)
    check_syntax(gh, op)
    env = gitrepo.gh_env(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", GH_PAGER="cat", NO_COLOR="1",
                         GH_TOKEN=_token(gh, users))
    # Run. Nothing from the caller reaches gh except the checked values.
    rc, o, e = run([gh, *gh_call(op, arg, repo, sha)], env)
    if rc != 0:
        err(e)
        return rc
    for ln in shown(op, o):
        out(ln)
    err(e)
    return 0


def main(argv: list[str]) -> int:
    return wrapperlib.main("codebase-gh", _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
