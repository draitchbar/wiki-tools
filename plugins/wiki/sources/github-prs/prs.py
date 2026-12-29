"""prs.py: one repository's merged pull requests and their reviews, read-only,
for a github-prs source.

  {wiki} run github-prs prs.py <key> check
  {wiki} run github-prs prs.py <key> list backfill [--max-pages=<n>]
  {wiki} run github-prs prs.py <key> list '<cursor>' [--max-pages=<n>]
  {wiki} run github-prs prs.py <key> fetch <number>
  {wiki} run github-prs prs.py <key> resolve <number>

Run only by `wiki.py run`, as `<py> -I -S -X utf8 prs.py ...`; it imports
wrapperlib from the folder `wiki.py run` names in WIKI_PLUGIN_SCRIPTS, and its
sibling modules from its own folder. A bare `--` argument is ignored anywhere.

- The team filter and the hold-out (`merged_before`) hold in `list` and again
  in `fetch`; `resolve` checks the hold-out only. A refusal names the rule,
  never the pull request's title or an account the instance file doesn't name.
- ghql.py is the only way to GitHub: five fixed queries.
- What is printed is made by record.py and record_view.py: roles, no logins.
- `fetch` prints or writes nothing until all of it is read. A record over
  RECORD_MAX goes to the source's cache folder; its path and an outline are
  printed. An older record of that number is removed first.

Errors: `github-prs: <message>` on stderr, exit 1.
"""

from __future__ import annotations

import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("github-prs: run it as {wiki} run github-prs prs.py ...")
sys.path.insert(0, d)
import wrapperlib  # noqa: E402

# -I leaves this folder off sys.path: its sibling modules (docs/adr.md, 4).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contextlib  # noqa: E402
import re  # noqa: E402
from collections.abc import Iterable  # noqa: E402
from datetime import datetime  # noqa: E402
from typing import NamedTuple  # noqa: E402

import ghql  # noqa: E402
import record  # noqa: E402
import record_view  # noqa: E402
from ghql import Gh, Merged, Node  # noqa: E402
from wrapperlib import Refused, note, out  # noqa: E402

TYPE = "github-prs"
MAX_PAGES = 30
BACKFILL = 30
PARAMETERS = ("repo", "gh_user", "team", "merged_before", "backfill", "base")
USAGE = ("usage: prs.py <key> check | list backfill [--max-pages=<n>] | list '<cursor>' [--max-pages=<n>] | "
         "fetch <number> | resolve <number>")

_NUMBER = re.compile(r"[0-9]{1,7}")
_MAX_PAGES = re.compile(r"--max-pages=([1-9][0-9]{0,3})")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_BACKFILL = re.compile(r"[1-9][0-9]?|100")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_KEY = re.compile(r"[A-Za-z_]+:")
_ITEM = re.compile(r"\s+-")
_NO_BRANCH = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|^[-/'\"]|^refs/|\.\.|//|@\{|[/.]$|\.lock$")


# --- the call -------------------------------------------------------------------

class Call(NamedTuple):
    key: str
    op: str
    what: str = ""  # list's `backfill` or cursor, fetch's and resolve's number
    max_pages: int = MAX_PAGES


def _is_time(text: str, form: str) -> bool:
    try:
        datetime.strptime(text, form)
    except ValueError:
        return False
    return True


def _list_call(key: str, args: list[str]) -> Call:
    if len(args) not in (1, 2):
        raise Refused(USAGE)
    what, *option = args
    if what != "backfill" and not (ghql.TIME.fullmatch(what) and _is_time(what, "%Y-%m-%dT%H:%M:%SZ")):
        raise Refused("list takes `backfill` or a cursor, a merge time as list prints it (2026-05-04T09:12:33Z).")
    if not option:
        return Call(key, "list", what)
    pages = _MAX_PAGES.fullmatch(option[0])
    if not pages:
        raise Refused("list's only option is --max-pages=<n>, a number from 1 to 9999.")
    return Call(key, "list", what, int(pages[1]))


def parse(argv: list[str]) -> Call:
    if len(argv) < 2:
        raise Refused(USAGE)
    key, op, *args = argv
    if op == "check" and not args:
        return Call(key, op)
    if op == "list":
        return _list_call(key, args)
    if op in ("fetch", "resolve") and len(args) == 1:
        if not _NUMBER.fullmatch(args[0]):
            raise Refused(f"{op} takes a pull request's number, without #.")
        return Call(key, op, args[0])
    raise Refused(USAGE)


# --- the instance ------------------------------------------------------------------

class Source(NamedTuple):
    inst: wrapperlib.Instance
    repo: str
    users: list[str]
    team: list[str]
    cutoff: str | None  # YYYY-MM-DD; None without a hold-out
    backfill: int
    base: str  # "": the repository's default branch


def _refuse_ambiguous(inst: wrapperlib.Instance) -> None:
    """Of two `merged_before:` lines, or a value and a list below it, one
    would win without a word."""
    lines = inst.frontmatter()
    key_lines = [i for i, line in enumerate(lines) if _KEY.match(line)]
    for name in PARAMETERS:
        at = [i for i in key_lines if lines[i].startswith(f"{name}:")]
        if len(at) > 1:
            raise Refused(f"{name} stands more than once in {inst.file}.")
        below = lines[at[0] + 1:next((i for i in key_lines if i > at[0]), len(lines))] if at else []
        if inst.field(name) and any(map(_ITEM.match, below)):
            raise Refused(f"{name} has both a value and a list in {inst.file}.")


def _one(inst: wrapperlib.Instance, name: str, default: str = "") -> str:
    values = inst.values(name) or [default]
    if len(values) > 1:
        raise Refused(f"{name} takes one value.")
    return values[0]


def _is_login(text: str) -> bool:
    return bool(wrapperlib.LOGIN.fullmatch(text))


def _cutoff(text: str) -> str | None:
    if text == "none":
        return None
    if not (_DATE.fullmatch(text) and _is_time(text, "%Y-%m-%d")):
        raise Refused(f"merged_before '{text}' is not a date (YYYY-MM-DD) or none.")
    return text


def source_of(inst: wrapperlib.Instance) -> Source:
    _refuse_ambiguous(inst)
    repo, backfill, base = _one(inst, "repo"), _one(inst, "backfill", str(BACKFILL)), _one(inst, "base")
    users, team = inst.values("gh_user"), inst.values("team")
    if not _REPO.fullmatch(repo):
        raise Refused(f"repo '{repo}' is not owner/name.")
    for user in users:
        if not _is_login(user):
            raise Refused(f"gh_user '{user}' is not a GitHub login.")
    for member in team:
        if not _is_login(re.sub(r"\[bot\]$", "", member, flags=re.IGNORECASE)):
            raise Refused(f"team item '{member}' is not a GitHub login.")
    if not _BACKFILL.fullmatch(backfill):
        raise Refused(f"backfill '{backfill}' is not a number from 1 to 100.")
    if base and _NO_BRANCH.search(base):
        raise Refused(f"base '{base}' is not a branch name.")
    return Source(inst, repo, users, team, _cutoff(_one(inst, "merged_before")), int(backfill), base)


def _signed_in(source: Source) -> Gh:
    return ghql.sign_in(ghql.find(), source.users)[1]


def _base(source: Source, gh: Gh) -> str:
    base = source.base or ghql.repository(gh, source.repo).default_branch
    if not base:
        raise Refused(f"{source.repo} has no default branch; give the instance a base.")
    return base


def _held_out(source: Source, merged_at: str) -> bool:
    return source.cutoff is not None and merged_at >= source.cutoff


# --- check -------------------------------------------------------------------------

def _in_cloud() -> bool:
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"


def _reached(source: Source) -> tuple[str, ghql.Repository]:
    """The account used, and the repository as it sees it."""
    try:
        exe = ghql.find()
        ghql.check_syntax(exe)
        user, gh = ghql.sign_in(exe, source.users)
        return user, ghql.repository(gh, source.repo)
    except Refused as e:
        if not _in_cloud():
            raise
        raise Refused("not available in this session: GitHub's GraphQL interface, which this source reads "
                      f"through, can't be used in a cloud session ({e})") from None


def op_check(source: Source) -> int:
    user, repo = _reached(source)
    base = source.base or repo.default_branch
    out(f"account: {user}")
    out(f"repository: {source.repo} ({'private' if repo.private else 'public'}), "
        f"default branch {repo.default_branch or '-'}; GraphQL answers")
    out(f"base: {base or '-'}")
    out(f"team: {len(source.team)} login{'' if len(source.team) == 1 else 's'}")
    out("hold-out: none" if source.cutoff is None else
        f"hold-out: nothing merged, written or edited on or after {source.cutoff} (UTC)")
    if repo.can_push:
        out("warning: this account can push to the repository; read-only rests on this wrapper, which sends only "
            "its five fixed queries.")
    return 0


# --- list --------------------------------------------------------------------------

def _eligible(source: Source, pulls: Iterable[Merged]) -> list[Merged]:
    """The team's, not held out, oldest merge first."""
    return sorted((p for p in pulls if record.on_team(p.author, source.team) and not _held_out(source, p.merged_at)),
                  key=lambda p: (p.merged_at, p.number))


def _chosen(source: Source, pulls: Iterable[Merged], what: str) -> list[Merged]:
    eligible = _eligible(source, pulls)
    if what == "backfill":
        return eligible[-source.backfill:]
    return [p for p in eligible if p.merged_at >= what]


def _reaches_back(source: Source, pulls: list[Merged], what: str) -> bool:
    """Whether no pull request past these can be chosen: none was merged
    later than its last update, and updates only get older."""
    chosen = _chosen(source, pulls, what)
    if what == "backfill" and len(chosen) < source.backfill:
        return False
    since = chosen[0].merged_at if what == "backfill" else what
    return any(p.updated_at < since for p in pulls)


def _walked(source: Source, gh: Gh, call: Call) -> list[Merged]:
    """Page by page until the list is whole; page 1 again at the end, for what
    an update moved there meanwhile."""
    base = _base(source, gh)
    found: dict[int, Merged] = {}
    after = ""
    for _ in range(call.max_pages):
        page = ghql.merged_page(gh, source.repo, base, after)
        found |= {p.number: p for p in page.pulls}
        after = page.after
        if not after or _reaches_back(source, list(found.values()), call.what):
            break
    else:
        raise Refused(f"the list isn't whole after {call.max_pages} pages ({call.max_pages * 100} pull requests); "
                      "nothing is listed. Run it again with a higher --max-pages=<n>.")
    newest = max((p.updated_at for p in found.values()), default="")
    again = ghql.merged_page(gh, source.repo, base, "")
    # A tie counts as read: one more change in the newest one's very second, a
    # whole page back, is less likely than a bulk edit of that second, which
    # would otherwise be refused for good.
    if again.after and all(p.updated_at > newest for p in again.pulls):
        raise Refused("over 100 pull requests were updated while the list was read, so it may lack some; run it again.")
    return list((found | {p.number: p for p in again.pulls}).values())


def _list_line(source: Source, pull: Merged) -> str:
    node = {"number": pull.number, "title": pull.title, "mergedAt": pull.merged_at, "author": pull.author}
    facts = record.build(node, {}, source.repo, source.team, None)
    return f"#{pull.number} {pull.merged_at} {record_view.title(facts)}"


def op_list(source: Source, call: Call) -> int:
    lines = [_list_line(source, p) for p in _chosen(source, _walked(source, _signed_in(source), call), call.what)]
    for line in lines:
        out(line)
    if not lines:
        note("no pull request to list.")
    return 0


# --- fetch and resolve ----------------------------------------------------------------

def _merged_pull(source: Source, gh: Gh, number: int) -> Node:
    """The pull request, merged and not held out."""
    pull = ghql.pull(gh, source.repo, number)
    if pull is None:
        raise Refused(f"#{number} is not a pull request of {source.repo}.")
    merged_at = pull["mergedAt"]
    if not merged_at:
        raise Refused(f"#{number} is not merged.")
    if not ghql.TIME.fullmatch(merged_at):
        raise Refused(f"GitHub gives #{number} a merge time in a form this wrapper doesn't know.")
    if _held_out(source, merged_at):
        raise Refused(f"#{number} is held out: it was merged on or after merged_before ({source.cutoff}).")
    return pull


def _facts(source: Source, gh: Gh, number: int) -> record.Record:
    pull = _merged_pull(source, gh, number)
    if not record.on_team(pull["author"], source.team):
        raise Refused(f"#{number} is not by a login on the team list.")
    base = _base(source, gh)
    if pull["baseRefName"] != base:
        raise Refused(f"#{number} was merged into another branch than base ({base}).")
    blobs = ghql.blobs(gh, source.repo, record.blob_exprs(pull, source.cutoff))
    return record.build(pull, blobs, source.repo, source.team, source.cutoff)


def _without_old_record(source: Source, number: int) -> str:
    """Where a long record goes, nothing there now: neither a link nor a
    record the team list or the hold-out may since have ruled out."""
    path = wrapperlib.cache_path(source.inst, f"pr-{number}.txt")
    try:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)  # a link itself, never its target
    except OSError as e:
        raise Refused(f"cannot remove the old {path}: {e.strerror}") from None
    return path


def _save(path: str, text: str) -> None:
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except OSError as e:
        raise Refused(f"cannot write {path}: {e.strerror}") from None


def op_fetch(source: Source, number: int) -> int:
    path = _without_old_record(source, number)
    facts = _facts(source, _signed_in(source), number)
    text = record_view.render(facts)
    if len(text) > record_view.RECORD_MAX:
        _save(path, text)
        text = f"full record: {path}\n{record_view.brief(facts)}"
    out(text.removesuffix("\n"))
    return 0


def op_resolve(source: Source, number: int) -> int:
    """The citation as it stands in a page's `sources:`, a quoted YAML text."""
    pull = _merged_pull(source, _signed_in(source), number)
    no_texts = dict.fromkeys(record.blob_exprs(pull, source.cutoff))
    facts = record.build(pull, no_texts, source.repo, source.team, source.cutoff)
    title = record_view.title(facts).replace("\\", "\\\\").replace('"', '\\"')
    out(f'"GitHub PR {source.inst.key}: #{number} {title} (merged {facts.merged})"')
    return 0


def _main(argv: list[str]) -> int:
    call = parse([a for a in argv if a != "--"])
    source = source_of(wrapperlib.instance(call.key, TYPE))
    if call.op == "check":
        return op_check(source)
    if call.op == "list":
        return op_list(source, call)
    return (op_fetch if call.op == "fetch" else op_resolve)(source, int(call.what))


def main(argv: list[str]) -> int:
    return wrapperlib.main(TYPE, _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
