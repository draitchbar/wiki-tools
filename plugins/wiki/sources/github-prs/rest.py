"""rest.py: the one way the github-prs wrapper reaches GitHub: GET calls to
its REST interface through `gh api`, and one constant GraphQL query for the
threads' flags. A sibling module of the type's folder, imported by prs.py,
never run.

Read-only rests on this module (docs/adr.md, 2): `ask` sends a GET of one of
FORMS, its values checked and percent-encoded, since gh would fill in
`{owner}` itself; query values go as `-f` fields, so that no `&` reaches a gh
that is a batch file. `flags` sends the one query, a constant, its body on
stdin; a record never depends on its answer. Refusals are wrapperlib's.

In a cloud session GitHub is reached through the session's proxy: it refuses
GraphQL, so no query is sent, and answers for attached repositories only
(NotAttached).
"""

from __future__ import annotations

import base64
import json
import os
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import NamedTuple
from urllib.parse import quote

import wrapperlib
from record import Flags, Node, NoText, Reply, Version
from wrapperlib import Refused

TIMEOUT = 90  # seconds a call may take: under a client's 2-minute tool limit
FLAGS_TIMEOUT = 20
PER_PAGE = 100
SAID_MAX = 1_000  # reviews, line comments and general comments, of each
TEXTS_MAX = 400  # file texts a pull request
AT_ONCE = 4
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

ARGUMENTS = ("api", "--method", "GET", "--hostname", "github.com", "--include")
JSON = "application/vnd.github+json"
OBJECT = "application/vnd.github.object+json"  # a folder as an object too

USER = "user"  # the session's account, asked in a cloud session only
REPOSITORY = "repos/{repo}"
ROOT_FOLDER = "repos/{repo}/contents"
PULLS = "repos/{repo}/pulls"
PULL = "repos/{repo}/pulls/{number}"
REVIEWS = "repos/{repo}/pulls/{number}/reviews"
LINE_COMMENTS = "repos/{repo}/pulls/{number}/comments"
CHANGED_FILES = "repos/{repo}/pulls/{number}/files"
COMMENTS = "repos/{repo}/issues/{number}/comments"
FILE = "repos/{repo}/contents/{path}"
FORMS = (USER, REPOSITORY, ROOT_FOLDER, PULLS, PULL, REVIEWS, LINE_COMMENTS, CHANGED_FILES, COMMENTS, FILE)

FLAGS_ARGUMENTS = ("api", "graphql", "--hostname", "github.com", "--input", "-")
FLAGS = """\
query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){
 reviewThreads(first:100){nodes{isResolved isOutdated comments(first:1){nodes{fullDatabaseId}}}}}}}
"""

_HELP_WANTS = {("api",): ("--header", "--hostname", "--include", "--input", "--method", "--raw-field"),
               ("auth", "token"): ("--hostname", "--user")}
_VALUES = {"repo": re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"),
           "number": re.compile(r"[0-9]{1,7}"),
           "path": re.compile(r"[^\ud800-\udfff]+")}
_COMMIT = re.compile(r"[0-9a-f]{40}")
_STATUS = re.compile(rb"HTTP/[0-9.]+ ([0-9]{3})\b")
_NEXT_PAGE = re.compile(rb'^link:.*rel="next"', re.IGNORECASE | re.MULTILINE)
_NOT_ATTACHED = re.compile(rb"not enabled for this session", re.IGNORECASE)  # the cloud proxy's words
_UNKNOWN_FORM = "GitHub's reply has a form this wrapper doesn't know."
_SHOWN_MAX = 300  # characters of gh's message


# --- the replies' form -----------------------------------------------------------

@dataclass(frozen=True)
class Maybe:
    """A value GitHub may answer as null, or leave out."""
    of: object
    left_out: bool = False


def _fits(value: object, form: object) -> bool:
    """Whether value has the form: a type, Maybe, a list of one form, or an
    object's fields, each there unless it may be left out."""
    if isinstance(form, Maybe):
        return value is None or _fits(value, form.of)
    if isinstance(form, dict):
        return isinstance(value, dict) and all(
            _fits(value[name], of) if name in value else isinstance(of, Maybe) and of.left_out
            for name, of in form.items())
    if isinstance(form, list):
        return isinstance(value, list) and all(_fits(v, form[0]) for v in value)
    return type(value) is form


_SAID = {"body": Maybe(str), "user": Maybe({"login": str, "id": int, "type": Maybe(str)})}
_REPOSITORY_FORM = {"private": bool, "default_branch": str,
                    "permissions": Maybe({"push": bool}, left_out=True)}
_PULL_FORM = {**_SAID, "number": int, "title": str, "merged_at": Maybe(str), "base": {"ref": str},
              "head": {"ref": str, "sha": str}}
_LISTED_FORM = {**_PULL_FORM, "updated_at": str}
_WHOLE_PULL_FORM = {**_PULL_FORM, "changed_files": int}
_REVIEW_FORM = {**_SAID, "id": int, "state": str}
_LINE_COMMENT_FORM = {
    **_SAID, "id": int, "path": str, "side": Maybe(str), "original_commit_id": Maybe(str),
    "pull_request_review_id": Maybe(int), "in_reply_to_id": Maybe(int, left_out=True),
    "original_line": Maybe(int, left_out=True), "original_start_line": Maybe(int, left_out=True),
    "subject_type": Maybe(str, left_out=True)}
_SAID_FORMS: dict[str, tuple[str, Node]] = {
    REVIEWS: ("reviews", _REVIEW_FORM), LINE_COMMENTS: ("comments on lines", _LINE_COMMENT_FORM),
    COMMENTS: ("general comments", _SAID)}
_FILE_FORM = {"encoding": str, "content": str}
_FLAGS_FORM = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [{
    "isResolved": bool, "isOutdated": bool, "comments": {"nodes": [{"fullDatabaseId": str}]}}]}}}}}


def _formed(found: object, form: Node) -> Node:
    """What the rest of the wrapper may rely on, so that it needn't guard
    against a reply that isn't what was asked for."""
    if not isinstance(found, dict) or not _fits(found, form):
        raise Refused(_UNKNOWN_FORM)
    return found


def _all_formed(found: object, form: Node) -> list[Node]:
    if not isinstance(found, list):
        raise Refused(_UNKNOWN_FORM)
    return [_formed(node, form) for node in found]


class NotAttached(Refused):
    """The cloud session has no access to the repository until it attaches it."""


class Gh(NamedTuple):
    exe: str
    env: dict[str, str]
    cloud: bool = False  # in a cloud session, behind its proxy


class Repository(NamedTuple):
    private: bool
    default_branch: str
    can_push: bool


class Listed(NamedTuple):
    """A pull request as the list answers it, merged or not."""
    number: int
    merged_at: str  # "": not merged
    updated_at: str
    base: str
    node: Node


class Page(NamedTuple):
    pulls: list[Listed]
    more: bool


class Answer(NamedTuple):
    status: int  # 0: gh got no answer
    body: object
    more: bool  # a list's next page may hold something
    refusal: str  # gh's message, "" for an answer that can be used


# --- gh ------------------------------------------------------------------------

def find() -> str:
    exe = wrapperlib.tool("gh")
    if not exe:
        raise Refused("'gh' not found on PATH.")
    return exe


def check_syntax(exe: str) -> None:
    """Whether this gh still takes what `ask`, `flags` and wrapperlib's gh_token give it."""
    for command, wants in _HELP_WANTS.items():
        _, out, err = wrapperlib.run([exe, *command, "--help"], wrapperlib.gh_env(), timeout=TIMEOUT)
        shown = (out + err).decode("utf-8", "replace")
        if missing := [want for want in wants if want not in shown]:
            raise Refused(f"gh syntax changed (gh {' '.join(command)}: missing '{missing[0]}'). Re-record the help "
                          "output and review rest.py before using it.")


def _env(token: str) -> dict[str, str]:
    return wrapperlib.gh_env(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1", GH_TOKEN=token)


def sign_in(exe: str, users: list[str]) -> tuple[str, Gh]:
    """The first of the accounts gh has a token for, and gh as that account."""
    picked = wrapperlib.pick_account(exe, users)
    if picked:
        user, token = picked
        return user, Gh(exe, _env(token))
    hint = "(gh auth status lists the accounts; the user logs in with gh auth login)."
    if len(users) == 1:
        raise Refused(f"gh has no token for account '{users[0]}' {hint}")
    raise Refused(f"gh has no token for any of the accounts {', '.join(map(repr, users))} {hint}")


def _session_login(gh: Gh, repo: str) -> str:
    """The account's login. GitHub may refuse even that until the repository
    is attached, which is then what to say."""
    answer = ask(gh, USER)
    if answer.refusal:
        try:
            ask(gh, REPOSITORY, repo=repo)
        except NotAttached:
            raise
        except Refused:
            pass
        raise Refused(answer.refusal)
    login: str = _formed(answer.body, {"login": str})["login"]
    return login


def cloud_sign_in(exe: str, users: list[str], repo: str) -> tuple[str, Gh]:
    """The cloud session's own account, which must be one of the accounts, and
    gh with the token the session's environment holds."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise Refused("this cloud session has no GitHub sign-in: neither GH_TOKEN nor GITHUB_TOKEN is set.")
    gh = Gh(exe, _env(token), cloud=True)
    login = _session_login(gh, repo)
    if login.casefold() not in map(str.casefold, users):
        raise Refused(f"this cloud session uses the GitHub account {login!a}, which is not in gh_user: "
                      "add it there, or connect Claude to an account that is.")
    return login, gh


# --- one call --------------------------------------------------------------------

def _parsed(out: bytes) -> object:
    """None for what is no JSON."""
    try:
        return json.loads(out)
    except ValueError:
        return None


def _why(code: int, err: bytes) -> str:
    """gh's last line."""
    said = [line for line in err.decode("utf-8", "replace").splitlines() if line.strip()]
    if not said:
        return f"gh ended with exit code {code}."
    return "".join(c if c.isprintable() else " " for c in said[-1].strip())[:_SHOWN_MAX]


def _answer(code: int, out: bytes, err: bytes) -> Answer:
    """`--include` puts the status line and the headers before the body."""
    head, _, body = out.partition(b"\r\n\r\n")
    status, found = _STATUS.match(head), _parsed(body)
    refusal = _why(code, err) if code else "" if status and found is not None else _UNKNOWN_FORM
    # A full page is asked past even where no header names a next one.
    more = bool(_NEXT_PAGE.search(head)) or (isinstance(found, list) and len(found) >= PER_PAGE)
    return Answer(int(status[1]) if status else 0, found, more, refusal)


def _path(form: str, values: dict[str, str]) -> str:
    """The form with its values, none of which can lead to another form."""
    for name, value in values.items():
        if not _VALUES[name].fullmatch(value) or {"", ".", ".."} & set(value.split("/")):
            raise Refused(f"'{ascii(value)[1:-1]}' is no {name} this wrapper asks GitHub for.")
    return form.format(**{name: quote(value, safe="/") for name, value in values.items()})


def ask(gh: Gh, form: str, *fields: str, accept: str = JSON, **values: str) -> Answer:
    """GitHub's answer to a GET of one of FORMS, a refusal included, but for
    a repository that isn't attached."""
    argv = [gh.exe, *ARGUMENTS, "--header", f"Accept:{accept}", _path(form, values)]
    asked = [part for field in fields for part in ("--raw-field", field)]
    code, out, err = wrapperlib.run([*argv, *asked], gh.env, timeout=TIMEOUT)
    answer = _answer(code, out, err)
    if gh.cloud and "repo" in values and answer.status == 403 and _NOT_ATTACHED.search(out + err):
        raise NotAttached(f"not attached: {values['repo']}")
    return answer


def _get(gh: Gh, form: str, *fields: str, **values: str) -> Answer:
    answer = ask(gh, form, *fields, **values)
    if answer.refusal:
        raise Refused(answer.refusal)
    return answer


def _page_fields(page: int) -> tuple[str, str]:
    return f"per_page={PER_PAGE}", f"page={page}"


# --- the repository and its list -----------------------------------------------------

def repository(gh: Gh, repo: str) -> Repository:
    found = _formed(_get(gh, REPOSITORY, repo=repo).body, _REPOSITORY_FORM)
    return Repository(found["private"], found["default_branch"], (found.get("permissions") or {}).get("push", False))


def read_root_folder(gh: Gh, repo: str) -> None:
    """Refuses where the account can't read the repository's files."""
    _get(gh, ROOT_FOLDER, repo=repo)


def _listed(node: Node) -> Listed:
    """The node, checked for what the walk rests on: a pull request is
    updated no earlier than it is merged."""
    found = Listed(node["number"], node["merged_at"] or "", node["updated_at"], node["base"]["ref"], node)
    if not TIME.fullmatch(found.updated_at) or (found.merged_at and not TIME.fullmatch(found.merged_at)):
        raise Refused(f"GitHub gives #{found.number} a merge or update time in a form this wrapper doesn't know.")
    if found.updated_at < found.merged_at:
        raise Refused(f"GitHub says #{found.number} was updated before it was merged, so the list can't be trusted.")
    return found


def pulls_page(gh: Gh, repo: str, page: int) -> Page:
    """One page of all pull requests, newest update first. Of all, since one
    that leaves a filtered list while it is read moves the rest up a place,
    and one at a page's edge would be skipped."""
    answer = _get(gh, PULLS, "state=all", "sort=updated", "direction=desc", *_page_fields(page), repo=repo)
    return Page([_listed(n) for n in _all_formed(answer.body, _LISTED_FORM)], answer.more)


# --- one pull request -------------------------------------------------------------------

def pull(gh: Gh, repo: str, number: int) -> Node | None:
    """None when the number is no pull request; lost access, which GitHub
    answers alike, refuses."""
    answer = ask(gh, PULL, repo=repo, number=str(number))
    if answer.status == 404:
        repository(gh, repo)
        return None
    if answer.refusal:
        raise Refused(answer.refusal)
    return _formed(answer.body, _WHOLE_PULL_FORM)


def _all_said(gh: Gh, form: str, repo: str, number: int) -> list[Node]:
    """Every page of one of _SAID_FORMS, up to SAID_MAX; more is refused."""
    what, node_form = _SAID_FORMS[form]
    found: list[Node] = []
    for page in range(1, SAID_MAX // PER_PAGE + 2):
        answer = _get(gh, form, *_page_fields(page), repo=repo, number=str(number))
        found += _all_formed(answer.body, node_form)
        if len(found) > SAID_MAX:
            raise Refused(f"#{number} has over {SAID_MAX} {what}, more than this wrapper reads.")
        if not answer.more:
            return found
    raise Refused(f"GitHub's pages of #{number}'s {what} don't end.")


def discussion(gh: Gh, repo: str, pull: Node) -> Reply:
    """The pull request with its reviews and comments, without the account's
    own drafts."""
    number = pull["number"]
    reviews = _all_said(gh, REVIEWS, repo, number)
    line_comments = _all_said(gh, LINE_COMMENTS, repo, number)
    drafts = {r["id"] for r in reviews if r["state"] == "PENDING"}
    return Reply(pull, [r for r in reviews if r["id"] not in drafts],
                 [c for c in line_comments if c["pull_request_review_id"] not in drafts],
                 _all_said(gh, COMMENTS, repo, number))


def changed_files(gh: Gh, repo: str, number: int) -> list[str]:
    """The first PER_PAGE names; the pull request's `changed_files` counts them all."""
    found = _get(gh, CHANGED_FILES, *_page_fields(1), repo=repo, number=str(number)).body
    return [f["filename"] for f in _all_formed(found, {"filename": str})]


def flags(gh: Gh, repo: str, number: int) -> dict[int, Flags]:
    """The first 100 threads' flags by the id of the thread's first comment;
    none without a usable answer, whatever the reason, nor in a cloud session."""
    if gh.cloud:
        return {}
    owner, name = repo.split("/")
    body = json.dumps({"query": FLAGS, "variables": {"o": owner, "r": name, "n": number}}).encode("ascii")
    try:
        code, out, _ = wrapperlib.run([gh.exe, *FLAGS_ARGUMENTS], gh.env, body, timeout=FLAGS_TIMEOUT)
    except Refused:
        return {}
    reply = _parsed(out)
    if code or not isinstance(reply, dict) or not _fits(reply, _FLAGS_FORM):
        return {}
    threads = reply["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    return {int(first["fullDatabaseId"]): Flags(t["isResolved"], t["isOutdated"])
            for t in threads for first in t["comments"]["nodes"] if first["fullDatabaseId"].isdecimal()}


# --- files at a commit ---------------------------------------------------------------------

def _is_too_large(answer: Answer) -> bool:
    """GitHub's 403 for a file over 100 MB; one over 1 MB comes without its text."""
    body = answer.body
    return (answer.status == 403 and isinstance(body, dict) and _fits(body, {"errors": [{"code": str}]})
            and any(e["code"] == "too_large" for e in body["errors"]))


def _decoded(encoding: str, content: str) -> str | NoText:
    if encoding != "base64":
        return NoText.UNREADABLE
    try:
        text = base64.b64decode(content).decode("utf-8")
    except ValueError:
        return NoText.UNREADABLE
    return NoText.UNREADABLE if "\0" in text else text


def _text(gh: Gh, repo: str, version: Version) -> str | NoText:
    answer = ask(gh, FILE, f"ref={version.commit}", accept=OBJECT, repo=repo, path=version.path)
    if answer.status == 404:
        return NoText.GONE
    if _is_too_large(answer):
        return NoText.UNREADABLE
    if answer.refusal:
        raise Refused(answer.refusal)
    found = _formed(answer.body, {"type": str})
    if found["type"] != "file":  # a folder, a submodule
        return NoText.GONE
    _formed(found, _FILE_FORM)
    return _decoded(found["encoding"], found["content"])


def texts(gh: Gh, repo: str, versions: Sequence[Version]) -> dict[Version, str | NoText]:
    """Each file's text at its commit, or why there is none."""
    if any(not _COMMIT.fullmatch(v.commit) for v in versions):
        raise Refused(_UNKNOWN_FORM)
    asked = versions[:TEXTS_MAX]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = dict(zip(asked, pool.map(partial(_text, gh, repo), asked), strict=True))
    if NoText.GONE in found.values():
        read_root_folder(gh, repo)  # GitHub answers lost access as it does a file that is gone
    return dict.fromkeys(versions, NoText.TOO_MANY) | found
