"""ontology_history.py: how a wiki's `ontology.md` came to be what it is, for
`ontology check`: the version rules against git's history and the log. Only
the model is compared, so the `format` number plays no part.
"""

from __future__ import annotations

import os
import re
import sys

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ontology
import sourcelib
from ontology import FILE, Ontology, OntologyError
from ontology_check_view import HISTORY, MERGED, Finding

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable

LOG = "log.md"


def _code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


def model_at(root: str, commit: str) -> Ontology | None:
    """The commit's model, None without a readable one (no such commit
    here, no file in it, a malformed one)."""
    rc, text = sourcelib.git(root, "show", f"{commit}:{FILE}")
    try:
        return ontology.parse(text) if rc == 0 else None
    except OntologyError:
        return None


def _live_names(model: Ontology) -> set[str]:
    return {*model.types, *model.fields, *model.relations}


def changes(before: Ontology, after: Ontology) -> list[str]:
    """What a commit from before to after did that a change may not do."""
    if before == after:
        return []
    removed = sorted(_live_names(before) - _live_names(after) - set(after.deprecated))
    redefined = sorted(set(before.deprecated) & _live_names(after))
    return [*([f"changed without a version bump (still v{after.version})"] if after.version == before.version else []),
            *([f"removed without deprecation: {_code(removed)}"] if removed else []),
            *([f"redefined, though deprecated before: {_code(redefined)}"] if redefined else [])]


def _last_commit(root: str, committed: Ontology) -> list[Finding]:
    """The last commit that touched the file, against its parents."""
    commit, _, rest = sourcelib.git(root, "log", "-1", "--format=%H%x00%P", "--", FILE)[1].strip().partition("\0")
    parents = [m for p in rest.split() if (m := model_at(root, p)) is not None]
    if not parents or len(parents) < len(rest.split()):
        return []
    if len(parents) == 1:
        return [Finding(HISTORY, f"- commit {commit[:10]}: {c}") for c in changes(parents[0], committed)]
    differ = any(p != parents[0] for p in parents)
    if differ and all(p.version == committed.version for p in parents):
        return [Finding(MERGED, f"- merged two v{committed.version}: bump in the next `schema` commit")]
    return []


def _logged(log: str, version: int) -> bool:
    """Whether a schema or init heading of wiki/log.md names the version."""
    return bool(re.search(rf"^## .*\| *(?:schema|init) *\|.*\bontology v{version}(?!\d)", log,
                          re.MULTILINE | re.IGNORECASE))


def history(root: str, model: Ontology, log: str) -> list[Finding]:
    """How the model came to be what it is; log: wiki/log.md's text."""
    committed = model_at(root, "HEAD")
    found = [] if committed is None else _last_commit(root, committed)
    if committed is not None and committed != model and model.version <= committed.version:
        found.insert(0, Finding(HISTORY, f"- uncommitted changes without a version bump (v{committed.version} is "
                                         f"committed, the file says v{model.version})"))
    if not _logged(log, model.version):
        found.append(Finding(HISTORY, f"- no schema log entry: no `| schema |` or `| init |` heading in `wiki/{LOG}` "
                                      f"names `ontology v{model.version}`"))
    return found
