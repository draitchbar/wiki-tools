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

- The team filter holds in `list` and again in `fetch`, not in `resolve`. A
  refusal names the rule, never the pull request's title or an account the
  instance file doesn't name, but for a cloud session's own.
- rest.py is the only way to GitHub: GET calls to a fixed list of paths, and
  one fixed query for the threads' flags.
- In a cloud session (CLAUDE_CODE_REMOTE=true) the session's own account is
  used, no flags are asked for, and every operation answers `not attached:
  <owner>/<name>` until the session has attached the repository.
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
from dataclasses import replace  # noqa: E402
from datetime import datetime  # noqa: E402
from itertools import pairwise  # noqa: E402
from typing import NamedTuple  # noqa: E402

import record  # noqa: E402
import record_view  # noqa: E402
import rest  # noqa: E402
from record import Node, NoText, Reply  # noqa: E402
from rest import Gh, Listed  # noqa: E402
from wrapperlib import Refused, note, out  # noqa: E402

TYPE = "github-prs"
MAX_PAGES = 30
BACKFILL = 30
PARAMETERS = ("repo", "gh_user", "team", "backfill", "base")
USAGE = ("usage: prs.py <key> check | list backfill [--max-pages=<n>] | list '<cursor>' [--max-pages=<n>] | "
         "fetch <number> | resolve <number>")

_NUMBER = re.compile(r"[0-9]{1,7}")
_MAX_PAGES = re.compile(r"--max-pages=([1-9][0-9]{0,3})")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_BACKFILL = re.compile(r"[1-9][0-9]?|100")
_KEY = re.compile(r"[A-Za-z_]+:")
_ITEM = re.compile(r"\s+-")
_NO_BRANCH = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|^[-/'\"]|^refs/|\.\.|//|@\{|[/.]$|\.lock$")


# --- the call -------------------------------------------------------------------

class Call(NamedTuple):
    key: str
    op: str
    what: str = ""  # list's `backfill` or cursor, fetch's and resolve's number
    max_pages: int = MAX_PAGES


def _is_time(text: str) -> bool:
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _list_call(key: str, args: list[str]) -> Call:
    if len(args) not in (1, 2):
        raise Refused(USAGE)
    what, *option = args
    if what != "backfill" and not (rest.TIME.fullmatch(what) and _is_time(what)):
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
    backfill: int
    base: str  # "": the repository's default branch


def _items_below(inst: wrapperlib.Instance, name: str) -> list[bool]:
    """For each `<name>:` line, whether list items stand below it."""
    lines = inst.frontmatter()
    starts = [i for i, line in enumerate(lines) if _KEY.match(line)]
    return [any(map(_ITEM.match, lines[start + 1:end])) for start, end in pairwise([*starts, len(lines)])
            if lines[start].startswith(f"{name}:")]


def _refuse_hold_out(inst: wrapperlib.Instance) -> None:
    """Whoever set a `merged_before` date learns that it holds nothing back;
    `none` asked for that."""
    found = _items_below(inst, "merged_before")
    if found and (found != [False] or inst.field("merged_before") != "none"):
        raise Refused("merged_before is no longer supported: no pull request or text is held back by date. "
                      f"Delete every merged_before line, and any list below it, from {inst.file}.")


def _refuse_ambiguous(inst: wrapperlib.Instance) -> None:
    """Of two `team:` lines, or a value and a list below it, one would win
    without a word."""
    for name in PARAMETERS:
        found = _items_below(inst, name)
        if len(found) > 1:
            raise Refused(f"{name} stands more than once in {inst.file}.")
        if inst.field(name) and any(found):
            raise Refused(f"{name} has both a value and a list in {inst.file}.")


def _one(inst: wrapperlib.Instance, name: str, default: str = "") -> str:
    values = inst.values(name) or [default]
    if len(values) > 1:
        raise Refused(f"{name} takes one value.")
    return values[0]


def _is_login(text: str) -> bool:
    return bool(wrapperlib.LOGIN.fullmatch(text))


def source_of(inst: wrapperlib.Instance) -> Source:
    _refuse_hold_out(inst)
    _refuse_ambiguous(inst)
    repo, backfill, base = _one(inst, "repo"), _one(inst, "backfill", str(BACKFILL)), _one(inst, "base")
    users, team = inst.values("gh_user"), inst.values("team")
    if not _REPO.fullmatch(repo) or wrapperlib.has_dots(repo):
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
    return Source(inst, repo, users, team, int(backfill), base)


def _in_cloud() -> bool:
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"


def _sign_in(exe: str, source: Source) -> tuple[str, Gh]:
    return rest.cloud_sign_in(exe, source.users, source.repo) if _in_cloud() else rest.sign_in(exe, source.users)


def _signed_in(source: Source) -> Gh:
    return _sign_in(rest.find(), source)[1]


def _with_base(source: Source, gh: Gh) -> Source:
    return source if source.base else source._replace(base=rest.repository(gh, source.repo).default_branch)


# --- check -------------------------------------------------------------------------

def _read_files(source: Source, gh: Gh) -> None:
    try:
        rest.read_root_folder(gh, source.repo)
    except rest.NotAttached:
        raise
    except Refused as e:
        raise Refused(f"this account can't read the files of {source.repo}: {e}") from None


def op_check(source: Source) -> int:
    exe = rest.find()
    rest.check_syntax(exe)
    user, gh = _sign_in(exe, source)
    repo = rest.repository(gh, source.repo)
    _read_files(source, gh)
    out(f"account: {user}{', from this cloud session' if gh.cloud else ''}")
    out(f"repository: {source.repo} ({'private' if repo.private else 'public'}), "
        f"default branch {repo.default_branch}; its files can be read")
    out(f"base: {source.base or repo.default_branch}")
    out(f"team: {len(source.team)} login{'' if len(source.team) == 1 else 's'}")
    if repo.can_push:
        out("warning: this account can push to the repository; read-only rests on this wrapper, which sends only "
            f"GET calls{'' if gh.cloud else ' and one fixed query'}.")
    return 0


# --- list --------------------------------------------------------------------------

def _merged(source: Source, pulls: Iterable[Listed]) -> list[Listed]:
    """Those merged into the base, oldest merge first."""
    return sorted((p for p in pulls if p.merged_at and p.base == source.base), key=lambda p: (p.merged_at, p.number))


def _chosen(source: Source, pulls: Iterable[Listed], what: str) -> list[Listed]:
    eligible = [p for p in _merged(source, pulls) if record.on_team(p.node["user"], source.team)]
    if what == "backfill":
        return eligible[-source.backfill:]
    return [p for p in eligible if p.merged_at >= what]


def _since(source: Source, chosen: list[Listed], what: str) -> str:
    """The earliest merge time that can still be chosen, "" while a backfill
    has room."""
    if what != "backfill":
        return what
    return chosen[0].merged_at if len(chosen) == source.backfill else ""


def _reaches_back(source: Source, pulls: list[Listed], what: str) -> bool:
    """Whether no pull request past these can be chosen: none was merged
    later than its last update, and updates only get older."""
    since = _since(source, _chosen(source, pulls, what), what)
    return any(p.updated_at < since for p in pulls)


def _walked(source: Source, gh: Gh, call: Call) -> list[Listed]:
    """Page by page until the list is whole; page 1 again at the end, for what
    an update moved there meanwhile."""
    found: dict[int, Listed] = {}
    for number in range(1, call.max_pages + 1):
        page = rest.pulls_page(gh, source.repo, number)
        found |= {p.number: p for p in page.pulls}
        if not page.more or _reaches_back(source, list(found.values()), call.what):
            break
    else:
        raise Refused(f"the list isn't whole after {call.max_pages} pages ({call.max_pages * rest.PER_PAGE} pull "
                      "requests); nothing is listed. Run it again with a higher --max-pages=<n>.")
    newest = max((p.updated_at for p in found.values()), default="")
    again = rest.pulls_page(gh, source.repo, 1)
    # A tie counts as read: one more change in the newest one's very second, a
    # whole page back, is less likely than a bulk edit of that second, which
    # would otherwise be refused for good.
    if again.more and all(p.updated_at > newest for p in again.pulls):
        raise Refused("over 100 pull requests were updated while the list was read, so it may lack some; run it again.")
    return list((found | {p.number: p for p in again.pulls}).values())


def _list_line(source: Source, pull: Listed) -> str:
    facts = record.build(Reply(pull.node), {}, source.repo, source.team)
    return f"#{pull.number} {pull.merged_at} {record_view.title(facts)}"


def _other_bots(source: Source, pulls: list[Listed], since: str) -> int:
    """How many merged since then are by a bot not on the team list: a coding
    agent's account may have another name here than the list gives it."""
    return sum(p.merged_at >= since and record.is_bot(p.node["user"]) and not record.on_team(p.node["user"], source.team)
               for p in _merged(source, pulls))


def op_list(source: Source, call: Call) -> int:
    gh = _signed_in(source)
    source = _with_base(source, gh)
    pulls = _walked(source, gh, call)
    chosen = _chosen(source, pulls, call.what)
    lines = [_list_line(source, p) for p in chosen]
    for line in lines:
        out(line)
    if not lines:
        note("no pull request to list.")
    if bots := _other_bots(source, pulls, _since(source, chosen, call.what)):
        note(f"not listed: {bots} merged by bots that are not on the team list.")
    return 0


# --- fetch and resolve ----------------------------------------------------------------

def _merged_pull(source: Source, gh: Gh, number: int) -> Node:
    """The pull request, which is merged."""
    pull = rest.pull(gh, source.repo, number)
    if pull is None:
        raise Refused(f"#{number} is not a pull request of {source.repo}.")
    merged_at = pull["merged_at"]
    if not merged_at:
        raise Refused(f"#{number} is not merged.")
    if not rest.TIME.fullmatch(merged_at):
        raise Refused(f"GitHub gives #{number} a merge time in a form this wrapper doesn't know.")
    return pull


def _facts(source: Source, gh: Gh, number: int) -> record.Record:
    pull = _merged_pull(source, gh, number)
    if not record.on_team(pull["user"], source.team):
        raise Refused(f"#{number} is not by a login on the team list.")
    base = _with_base(source, gh).base
    if pull["base"]["ref"] != base:
        raise Refused(f"#{number} was merged into another branch than base ({base}).")
    said = rest.discussion(gh, source.repo, pull)
    reply = replace(said, files=rest.changed_files(gh, source.repo, number),
                    flags=rest.flags(gh, source.repo, number) if said.line_comments else {})
    texts = rest.texts(gh, source.repo, record.needed_texts(reply))
    return record.build(reply, texts, source.repo, source.team)


def _without_old_record(source: Source, number: int) -> str:
    """Where a long record goes, nothing there now: neither a link nor a
    record the team list may since have ruled out."""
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
    gh = _signed_in(source)
    reply = rest.discussion(gh, source.repo, _merged_pull(source, gh, number))
    facts = record.build(reply, dict.fromkeys(record.needed_texts(reply), NoText.GONE), source.repo, source.team)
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
