"""ghql.py: the one way the github-prs wrapper reaches GitHub: five constant
GraphQL queries through `gh api graphql`. A sibling module of the type's
folder, imported by prs.py, never run.

Read-only rests on this module (docs/adr.md, 2): `call` sends one of the
query texts below, always with the same arguments, the JSON body on stdin.
What varies goes in the body's variables, each checked before it gets here
or, for what GitHub itself returned, here. Refusals are wrapperlib's.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, NamedTuple

import wrapperlib
from wrapperlib import Refused

TIMEOUT = 90  # seconds a call may take: under a client's 2-minute tool limit
ARGUMENTS = ("api", "graphql", "--hostname", "github.com", "--input", "-")
BATCH = 10  # the BLOBS query's expressions
THREAD_PAGES = 5  # of 100 threads each, PULL's included
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

_HELP_WANTS = {("api",): ("--hostname", "--input"), ("auth", "token"): ("--hostname", "--user")}
_PAGE_CURSOR = re.compile(r"[!-~]{1,500}")
_BLOB_EXPR = re.compile(r"[0-9a-f]{40}:.+", re.DOTALL)
_SHOWN_MAX = 300  # characters of gh's message

_THREADS_READ = """{totalCount pageInfo{hasNextPage endCursor}
  nodes{isResolved isOutdated resolutionReason path diffSide resolvedBy{login}
   comments(first:50){totalCount nodes{body publishedAt lastEditedAt originalCommit{oid} originalLine originalStartLine
     pullRequestReview{state} author{login __typename}}}}}
}}}
"""
PULL = """\
query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){
 number title body lastEditedAt mergedAt baseRefName headRefName headRefOid author{login __typename}
 closingIssuesReferences(first:10){totalCount nodes{number}}
 files(first:100){totalCount nodes{path changeType}}
 reviews(last:50){totalCount nodes{state body submittedAt lastEditedAt author{login __typename}}}
 comments(last:50){totalCount nodes{body createdAt lastEditedAt author{login __typename}}}
 reviewThreads(first:100)""" + _THREADS_READ
THREADS = """\
query($o:String!,$r:String!,$n:Int!,$a:String!){repository(owner:$o,name:$r){pullRequest(number:$n){
 reviewThreads(first:100,after:$a)""" + _THREADS_READ
BLOBS = """\
query($o:String!,$r:String!,$e0:String!,$e1:String!,$e2:String!,$e3:String!,$e4:String!,$e5:String!,$e6:String!,$e7:String!,$e8:String!,$e9:String!){
 repository(owner:$o,name:$r){
  b0:object(expression:$e0){...T} b1:object(expression:$e1){...T} b2:object(expression:$e2){...T} b3:object(expression:$e3){...T}
  b4:object(expression:$e4){...T} b5:object(expression:$e5){...T} b6:object(expression:$e6){...T} b7:object(expression:$e7){...T}
  b8:object(expression:$e8){...T} b9:object(expression:$e9){...T}}}
fragment T on Blob{text isTruncated}
"""
LIST = """\
query($o:String!,$r:String!,$b:String,$a:String){repository(owner:$o,name:$r){
 pullRequests(states:MERGED,baseRefName:$b,orderBy:{field:UPDATED_AT,direction:DESC},first:100,after:$a){
  pageInfo{hasNextPage endCursor} nodes{number title mergedAt updatedAt author{login __typename}}}}}
"""
REPO = """\
query($o:String!,$r:String!){repository(owner:$o,name:$r){isPrivate viewerPermission defaultBranchRef{name}}}
"""

Node = dict[str, Any]


# --- the replies' form -----------------------------------------------------------

@dataclass(frozen=True)
class Maybe:
    """A value GitHub may answer as null."""
    of: object


def _fits(value: object, form: object) -> bool:
    """Whether value has the form: a type, Maybe, a list of one form, or an
    object's fields, each of them there, null or not."""
    if isinstance(form, Maybe):
        return value is None or _fits(value, form.of)
    if isinstance(form, dict):
        return isinstance(value, dict) and all(name in value and _fits(value[name], of) for name, of in form.items())
    if isinstance(form, list):
        return isinstance(value, list) and all(_fits(v, form[0]) for v in value)
    return type(value) is form


def _connection(node: Node) -> Node:
    return {"totalCount": int, "nodes": Maybe([Maybe(node)])}


_AUTHOR = Maybe({"login": str, "__typename": Maybe(str)})
_SAID = {"body": Maybe(str), "lastEditedAt": Maybe(str), "author": _AUTHOR}
_LINE_COMMENT = {**_SAID, "publishedAt": Maybe(str), "originalCommit": Maybe({"oid": str}), "originalLine": Maybe(int),
                 "originalStartLine": Maybe(int), "pullRequestReview": Maybe({"state": Maybe(str)})}
_THREAD = {"isResolved": bool, "isOutdated": bool, "resolutionReason": Maybe(str), "path": str, "diffSide": Maybe(str),
           "resolvedBy": Maybe({"login": str}), "comments": _connection(_LINE_COMMENT)}
_PAGE_INFO = {"hasNextPage": bool, "endCursor": Maybe(str)}
_THREADS = {**_connection(_THREAD), "pageInfo": _PAGE_INFO}
_THREADS_FORM = {"pullRequest": {"reviewThreads": _THREADS}}
_PULL_FORM = {"pullRequest": Maybe({
    **_SAID, "number": int, "title": str, "mergedAt": Maybe(str), "baseRefName": str, "headRefName": Maybe(str),
    "headRefOid": str, "closingIssuesReferences": Maybe(_connection({"number": int})),
    "files": Maybe(_connection({"path": str})),
    "reviews": Maybe(_connection({**_SAID, "state": Maybe(str), "submittedAt": Maybe(str)})),
    "comments": Maybe(_connection({**_SAID, "createdAt": Maybe(str)})),
    "reviewThreads": Maybe(_THREADS)})}
_BLOB = Maybe({"text": Maybe(str), "isTruncated": Maybe(bool)})
_LIST_FORM = {"pullRequests": {
    "pageInfo": _PAGE_INFO,
    "nodes": [Maybe({"number": int, "title": str, "mergedAt": Maybe(str), "updatedAt": Maybe(str), "author": _AUTHOR})]}}
_REPO_FORM = {"isPrivate": bool, "viewerPermission": Maybe(str), "defaultBranchRef": Maybe({"name": str})}


def _formed(found: Node, form: Node) -> Node:
    """What the rest of the wrapper may rely on, so that it needn't guard
    against a reply that isn't what the query asks for."""
    if not _fits(found, form):
        raise Refused("GitHub's reply has a form this wrapper doesn't know.")
    return found


class Gh(NamedTuple):
    exe: str
    env: dict[str, str]


class Repository(NamedTuple):
    private: bool
    default_branch: str
    can_push: bool


class Merged(NamedTuple):
    """A merged pull request as LIST answers it."""
    number: int
    title: str
    merged_at: str
    updated_at: str
    author: Node | None


class Page(NamedTuple):
    pulls: list[Merged]
    after: str  # the next page's cursor, "" on the last page


# --- gh ------------------------------------------------------------------------

def find() -> str:
    exe = wrapperlib.tool("gh")
    if not exe:
        raise Refused("'gh' not found on PATH.")
    return exe


def check_syntax(exe: str) -> None:
    """Whether this gh still takes what `call` and wrapperlib's gh_token give it."""
    for command, wants in _HELP_WANTS.items():
        _, out, err = wrapperlib.run([exe, *command, "--help"], wrapperlib.gh_env(), timeout=TIMEOUT)
        shown = (out + err).decode("utf-8", "replace")
        if missing := [want for want in wants if want not in shown]:
            raise Refused(f"gh syntax changed (gh {' '.join(command)}: missing '{missing[0]}'). Re-record the help "
                          "output and review ghql.py before using it.")


def sign_in(exe: str, users: list[str]) -> tuple[str, Gh]:
    """The first of the accounts gh has a token for, and gh as that account."""
    picked = wrapperlib.pick_account(exe, users)
    if picked:
        user, token = picked
        return user, Gh(exe, wrapperlib.gh_env(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1",
                                               GH_TOKEN=token))
    hint = "(gh auth status lists the accounts; the user logs in with gh auth login)."
    if len(users) == 1:
        raise Refused(f"gh has no token for account '{users[0]}' {hint}")
    raise Refused(f"gh has no token for any of the accounts {', '.join(map(repr, users))} {hint}")


# --- one call --------------------------------------------------------------------

def _parsed(out: bytes) -> Node | None:
    try:
        reply = json.loads(out)
    except ValueError:
        return None
    return reply if isinstance(reply, dict) else None


def _lacks_only_the_pull(errors: object) -> bool:
    """GitHub's answer for a number that is no pull request."""
    return isinstance(errors, list) and all(
        isinstance(e, dict) and e.get("type") == "NOT_FOUND" and e.get("path") == ["repository", "pullRequest"]
        for e in errors)


def _why(code: int, err: bytes, reply: Node | None) -> str:
    """gh's last line, else GitHub's first error."""
    said = [line for line in err.decode("utf-8", "replace").splitlines() if line.strip()]
    if not said and reply and isinstance(reply.get("errors"), list):
        said = [str(e["message"]) for e in reply["errors"] if isinstance(e, dict) and e.get("message")][:1]
    if not said:
        return f"gh ended with exit code {code}." if code else "GitHub answered with an error."
    return "".join(c if c.isprintable() else " " for c in said[-1].strip())[:_SHOWN_MAX]


def _repository_in(code: int, out: bytes, err: bytes) -> Node:
    """The `repository` object of a reply, or its refusal."""
    reply = _parsed(out)
    errors = reply.get("errors") if reply else None
    if errors and _lacks_only_the_pull(errors):
        return {"pullRequest": None}
    if code == 0 and reply is None:
        raise Refused("gh's reply is not JSON.")
    if code or errors or reply is None:
        raise Refused(_why(code, err, reply))
    return _object(_object(reply, "data"), "repository")


def _object(parent: Node, name: str) -> Node:
    found = parent.get(name)
    if not isinstance(found, dict):
        raise Refused(f"GitHub's reply has no {name}.")
    return found


def call(gh: Gh, query: str, variables: Node) -> Node:
    """The reply's `repository` object to one of the five queries."""
    body = json.dumps({"query": query, "variables": variables}).encode("ascii")
    return _repository_in(*wrapperlib.run([gh.exe, *ARGUMENTS], gh.env, body, timeout=TIMEOUT))


# --- the reads ---------------------------------------------------------------------

def _named(repo: str) -> Node:
    owner, name = repo.split("/")
    return {"o": owner, "r": name}


def repository(gh: Gh, repo: str) -> Repository:
    found = _formed(call(gh, REPO, _named(repo)), _REPO_FORM)
    branch = found.get("defaultBranchRef") or {}
    return Repository(found["isPrivate"], branch.get("name") or "",
                      found.get("viewerPermission") in ("ADMIN", "MAINTAIN", "WRITE"))


def _next_page(info: Node) -> str:
    """The cursor to ask the next page with, "" on the last page."""
    cursor = (info["endCursor"] or "") if info["hasNextPage"] else ""
    if info["hasNextPage"] and not _PAGE_CURSOR.fullmatch(cursor):
        raise Refused("GitHub's reply has no usable cursor for the next page.")
    return cursor


def _all_threads(gh: Gh, asked: Node, threads: Node) -> Node:
    """The pull request's threads, `threads` being the first page, up to
    THREAD_PAGES pages; `totalCount` still tells of any past that."""
    nodes, after = list(threads["nodes"] or []), _next_page(threads["pageInfo"])
    for _ in range(THREAD_PAGES - 1):
        if not after:
            break
        page = _formed(call(gh, THREADS, {**asked, "a": after}), _THREADS_FORM)["pullRequest"]["reviewThreads"]
        nodes += page["nodes"] or []
        after = _next_page(page["pageInfo"])
    return {**threads, "nodes": nodes}


def pull(gh: Gh, repo: str, number: int) -> Node | None:
    """The `pullRequest` object with its threads from every page, None when
    the number is no pull request."""
    asked = {**_named(repo), "n": number}
    found: Node | None = _formed(call(gh, PULL, asked), _PULL_FORM)["pullRequest"]
    if not found or not found["reviewThreads"]:
        return found
    return {**found, "reviewThreads": _all_threads(gh, asked, found["reviewThreads"])}


def blobs(gh: Gh, repo: str, exprs: list[str]) -> dict[str, Node | None]:
    """Each `<oid>:<path>`'s text, None for one GitHub doesn't have."""
    if any(not _BLOB_EXPR.fullmatch(e) for e in exprs):
        raise Refused("GitHub's reply names a commit or a file in a form this wrapper doesn't know.")
    found: dict[str, Node | None] = {}
    for at in range(0, len(exprs), BATCH):
        batch = exprs[at:at + BATCH]
        padded = batch + [""] * (BATCH - len(batch))
        sent = {**_named(repo), **{f"e{i}": e for i, e in enumerate(padded)}}
        answer = call(gh, BLOBS, sent)
        # A folder or a submodule is no Blob and answers {}.
        _formed(answer, {b: _BLOB if answer.get(b) else Maybe({}) for b in (f"b{i}" for i in range(len(batch)))})
        found |= {e: answer[f"b{i}"] for i, e in enumerate(batch)}
    return found


def _merged(node: Node | None) -> Merged:
    """The node, checked for what the walk rests on: a pull request is
    updated no earlier than it is merged."""
    if not node:
        raise Refused("GitHub's list leaves out a pull request this account can't see.")
    found = Merged(node["number"], node["title"], node["mergedAt"] or "", node["updatedAt"] or "", node["author"])
    if not (TIME.fullmatch(found.merged_at) and TIME.fullmatch(found.updated_at)):
        raise Refused(f"GitHub gives #{found.number} a merge or update time in a form this wrapper doesn't know.")
    if found.updated_at < found.merged_at:
        raise Refused(f"GitHub says #{found.number} was updated before it was merged, so the list can't be trusted.")
    return found


def merged_page(gh: Gh, repo: str, base: str, after: str) -> Page:
    """One page of the pull requests merged into `base`, newest update first."""
    found = _formed(call(gh, LIST, {**_named(repo), "b": base, "a": after or None}), _LIST_FORM)["pullRequests"]
    following = _next_page(found["pageInfo"])
    return Page([_merged(n) for n in found["nodes"]], following)
