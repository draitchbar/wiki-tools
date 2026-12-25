"""ontology_migrate.py: brings a wiki's pages in line with a changed `ontology.md`.

  {wiki} ontology migrate [--moves ['<page>'...]] [--apply]

Without `--apply` it prints what it would do and writes nothing.
ontology_migrate_model.py has the rules; `--moves` also moves the named
pages, or without names all pages, into their type's folder. It never writes
`ontology.md`, `wiki/index.md` or `wiki/log.md`.

It changes only what git can give back: a page that is new, ignored or not
as committed is refused, and the rest goes on. Each page is moved first
(`git mv`) and rewritten second, so a run that was cut off is finished by the
next one: an exact staged rename counts as committed. Then it checks the
pages it wrote.

Exit 0; with `--apply` 1 when a page or template was refused or failed, or a
written page has errors; 2 for bad usage.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
import sys
import tempfile
from types import MappingProxyType
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ontology
import ontology_check
import pagelib
import sourcelib
from ontology_migrate_links import INDEX
from ontology_migrate_model import (
    TEMPLATES,
    WIKI,
    Facts,
    Page,
    arguments,
    git_state,
    is_settled,
    plan,
)
from ontology_migrate_view import report
from sourcelib import Die

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ontology import Ontology
    from ontology_migrate_model import Change, Git, Plan, Rename

NO_GIT_STATE = "git can't say which pages are committed, so nothing is planned; `git status` shows why."


# --- reading ---------------------------------------------------------------------

def _git(root: str) -> Git:
    listed, files = sourcelib.git(root, "ls-files", "-v", "-z", "--", WIKI, TEMPLATES)
    # Compared by git, so line endings it converts are no change.
    shown, status = sourcelib.git(root, "--no-optional-locks", "status", "--porcelain=v2", "-z", "--untracked-files=no",
                                  "--find-renames=100%", "--", WIKI, TEMPLATES)
    if listed or shown:
        raise Die(NO_GIT_STATE)
    return git_state(files, status)


def _template_files(root: str) -> tuple[str, ...]:
    try:
        return tuple(sorted(os.listdir(root + "/templates")))
    except OSError:
        return ()


class Asked(NamedTuple):
    pages: frozenset[str] | None  # that --moves asks for, None for all
    already: Mapping[str, str]  # a given path -> where an earlier run moved it


def _asked(root: str, model: Ontology, names: Sequence[str], pages: Sequence[Page]) -> Asked:
    """The pages --moves names. One that is gone, while a page of its file
    name lies in its type's folder, was moved by an earlier run."""
    found = ontology_check.resolve(root, names, {p.path.removeprefix(WIKI): p.text for p in pages})
    settled = {p.path.rpartition("/")[2]: p.path for p in pages if is_settled(model, p)}
    already = {given: settled.get(given.rpartition("/")[2], "") for given, page in found.items() if not page}
    if unknown := [given for given, path in already.items() if not path]:
        raise ontology_check.no_such_page(unknown)
    return Asked(frozenset([*(WIKI + page for page in found.values() if page), *already.values()]), already)


def _plan(root: str, model: Ontology, moves: tuple[str, ...] | None) -> tuple[Plan, Mapping[str, str]]:
    """The plan, and the pages --moves names that were moved before."""
    texts = ontology_check.read_texts(root)
    pages = tuple(Page(WIKI + p, text, pagelib.key_lines(text)) for p, text in texts.items()
                  if p not in ontology_check.NOT_PAGES)
    links = {INDEX: texts.get(INDEX.removeprefix(WIKI), ""), "CLAUDE.md": sourcelib.read_text(root + "/CLAUDE.md")}
    # () means every page to the command, None to the model.
    asked = _asked(root, model, moves, pages) if moves else Asked(None if moves == () else frozenset(), {})
    found = plan(Facts(model, ontology_check.model_at(root, "HEAD"), pages, _template_files(root),
                      MappingProxyType(links), _git(root), asked.pages))
    return found, asked.already


# --- writing -----------------------------------------------------------------------

def _move(root: str, old: str, new: str) -> str:
    """git mv, the folder made first; why it failed, "" when it didn't."""
    folder = new.rpartition("/")[0]
    parts = folder.split("/")
    if link := next((p for i in range(len(parts)) if os.path.islink(f"{root}/{(p := '/'.join(parts[:i + 1]))}")), ""):
        return f"`{link}` is a link to another place: move it by hand"
    # A template's name may change in case only, the same file on Windows and macOS.
    if os.path.lexists(f"{root}/{new}") and old.casefold() != new.casefold():
        return f"`{new}` exists already"
    try:
        os.makedirs(f"{root}/{folder}", exist_ok=True)
    except OSError as e:
        return f"can't make `{folder}/`: {e.strerror}"
    rc, _ = sourcelib.git(root, "mv", "--", old, new)
    return "`git mv` failed: is the file open, or another git command running (`.git/index.lock`)?" if rc else ""


def _replace(path: str, text: str) -> None:
    """text to the file, whole or not at all, with its mode."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".ontology-migrate-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8", errors="surrogateescape"))
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):  # gone, unless the replace failed
            os.chmod(tmp, stat.S_IREAD | stat.S_IWRITE)  # Windows doesn't delete a read-only file
            os.unlink(tmp)


def _why_unwritten(path: str, error: OSError) -> str:
    try:
        is_read_only = not os.stat(path).st_mode & stat.S_IWRITE
    except OSError:
        is_read_only = False
    return "the file is read-only; make it writable" if is_read_only else error.strerror or "no reason given"


def _write(root: str, change: Change) -> str:
    """One page moved, then rewritten; why it failed, "" when it didn't."""
    if sourcelib.read_text(f"{root}/{change.path}") != change.before:
        return "changed while migrate ran: run it again"
    is_moved = change.target != change.path
    if is_moved and (why := _move(root, change.path, change.target)):
        return why
    if change.after != change.before:
        try:
            _replace(f"{root}/{change.target}", change.after)
        except OSError as e:
            moved = f"moved to `{change.target}`, but " if is_moved else ""
            return f"{moved}can't be written ({_why_unwritten(f'{root}/{change.target}', e)}): run this again"
    return ""


def _apply(root: str, pages: Sequence[Change], templates: Sequence[Rename]) -> dict[str, str]:
    """The paths that failed -> why."""
    done = {**{c.path: _write(root, c) for c in pages}, **{t.path: _move(root, t.path, t.target) for t in templates}}
    return {path: why for path, why in done.items() if why}


# --- the command ---------------------------------------------------------------------

def op_migrate(root: str, args: Sequence[str]) -> int:
    options = arguments(args)
    if options is None:
        sourcelib.err(ontology.USAGE)
        return 2
    model = ontology.load(root)
    if model is None:
        sourcelib.out(f"ontology: no {ontology.FILE}; nothing to migrate.")
        return 0
    found, already = _plan(root, model, options.moves)
    if not options.apply:
        sourcelib.out(report(found, already=already))
        return 0
    failed = _apply(root, found.pages, found.templates)
    sourcelib.out(report(found, applied=True, failed=failed, already=already))
    errors = 0
    if written := frozenset(c.target.removeprefix(WIKI) for c in found.pages if c.path not in failed):
        text, errors = ontology_check.pages_report(root, model, written)
        sourcelib.out(f"\n## Check of these pages\n\n{text}")
    return 1 if found.refused or failed or errors else 0
