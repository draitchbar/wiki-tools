"""sync_status.py: how long ago each source in raw/sync-log.md was checked.

`wiki.py sync-status` (docs/adr.md, 4). Runs as a SessionStart hook
(stdout becomes session context) and from the /wiki:sync-status skill.
Prints nothing when the wiki has no sync-log. Read-only, always exit 0.

A value of "never" (set by /wiki:init and /wiki:add-source) means the
source was never ingested. Instances in .claude/sources/instances/ that
have no line yet are listed too, and keys with no instance file are marked
as manual once the wiki has instances. Research instances (mode: research)
aren't ingested, so they are left out. A dated raw line says
"nothing new in raw/" when git shows nothing new there (raw_unchanged;
raw/sync-log.md and raw/state/ don't count).
Open questions in open-questions.md (deferred by an unattended ingest) are
counted in a line, with the oldest.
With an ontology.md, a last line names its version and page types, and from
FILING_REVIEW open filing questions asks the agent to tell the user to run
/wiki:init review, then /wiki:clarify (the Open questions line names the same
order); a malformed file gives no line. Without one, a last line asks the
agent to tell the user to run /wiki:init, which offers to derive it: from
OFFER_INGESTED pages when every ingestible instance has had its first
ingest, from OFFER_ANYWAY regardless. CLAUDE.md's "No `ontology.md`, by
choice" line silences it, its "No `ontology.md` yet (..., N pages)" line
until the wiki has twice as many pages. Pages are counted, never read.

With saving on (HEAD's .claude/settings.wiki.json, save.py's own reading
of it), one more line, `unsaved: ...`, when commits in HEAD but not in
refs/remotes/origin/<base> (origin being the pinned URL, as save.py's
track_origin keeps it) change paths that need the user's permission
(save.py's tiers, with HEAD's content_paths): a protected change seen at
the session start, not days later at save time. Read-only, no network,
also without raw/sync-log.md; anything unexpected prints nothing. Git runs
through wiki_settings.git_bytes: once with saving off, twice with nothing
protected, five times at most.

Same output as the bash version (checked by recording every call of the
test suite on both), except:
- a date is a real YYYY-MM-DD date; anything else (bash took whatever
  `date -d` parses, an empty value as today) is "unreadable date";
- days are calendar days, not epoch seconds / 86400 (time zone and clock
  changes made the bash count drift by one);
- keys match literally where bash's grep took them as a regex;
- the "nothing new in raw/" note is an addition, not in bash.

  wiki.py sync-status [--plugin DIR]

Environment: CLAUDE_PROJECT_DIR (set by Claude Code for hooks) is the wiki;
else the git toplevel of the current directory.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sys

from wikiplugin.guard import contract
from wikiplugin.shared import questions as shared_questions
from wikiplugin.shared import sourcelib, validation, wiki_settings
from wikiplugin.shared.sourcelib import git_out

TYPE_CHECKING = False
if TYPE_CHECKING:
    from wikiplugin.ontology.ontology import Ontology
    from wikiplugin.shared.questions import Question

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
SPACE = re.compile(r"[ \t\n\v\f\r]")
FILING_REVIEW = 3
# Pages from which a wiki without an ontology.md is offered one: with every source's first ingest done, and regardless.
OFFER_INGESTED = 30
OFFER_ANYWAY = 50
# The two notes /wiki:init writes in CLAUDE.md (skills/init/SKILL.md, Check mode).
_BY_CHOICE = re.compile(r"No\s+`?ontology\.md`?,\s+by\s+choice\b", re.IGNORECASE)
# The count may stand right after the date's comma, but is never the tail of a longer number (1,200).
_NOT_NOW = re.compile(r"No\s+`?ontology\.md`?\s+yet\s*\([^()]*?"
                      r"(?:(?<![\d.,])|(?<=[0-9]{4}-[0-9]{2}-[0-9]{2},))([0-9]{1,6})\s+pages?\b", re.IGNORECASE)


def plugin_note(plugin: str) -> str | None:
    """A plugin from a local-directory marketplace runs from the wiki-tools
    working tree, not from a copy pinned to a commit: uncommitted edits there
    are live in every wiki, and skills (read at session start) can differ from
    scripts (read at each call). Say so when that tree has uncommitted plugin
    changes."""
    top = git_out(plugin, "rev-parse", "--show-toplevel")
    if top is None:
        return None
    dirty = git_out(plugin, "status", "--porcelain", "--", ".") or ""
    dirty = "\n".join(dirty.split("\n")[:5])
    if not dirty:
        return None
    head = git_out(plugin, "rev-parse", "--short", "HEAD") or ""
    return ("Note: the wiki plugin runs from the working tree %s (commit %s), which has "
            "uncommitted changes in the plugin:\n%s\nSkills were read when this session "
            "started, scripts are read at each call, so they may not match. Commit the "
            "changes and run /reload-plugins (or restart)." % (top, head, dirty))


def day(v: str) -> datetime.date | None:
    if not _DATE.fullmatch(v):
        return None
    try:
        return datetime.date(int(v[:4]), int(v[5:7]), int(v[8:]))
    except ValueError:
        return None


def _changed_since(path: str, since: float) -> bool:
    """True when the file at path, or any file under it, was modified or
    created at or after the timestamp since. ctime counts too (creation on
    Windows, inode change elsewhere), so a copy that kept an old mtime is
    still new."""
    paths = [path]
    if os.path.isdir(path):
        paths = [os.path.join(dp, f) for dp, _, fs in os.walk(path) for f in fs]
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            return True
        if max(st.st_mtime, st.st_ctime) >= since:
            return True
    return False


def raw_unchanged(root: str, d: datetime.date) -> bool:
    """True when raw/ has no change but raw/sync-log.md and raw/state/ (written
    by a script, not a new download) since day d: none
    uncommitted or untracked, no ignored file modified or created that day
    or later (git can't date one, so its file times decide: wikis ignore
    raw/ PDFs), and no commit dated d or later (the whole day counts: a
    check that day may have come before the commit). False when git can't
    tell."""
    spec = ["--", "raw", ":(exclude)raw/sync-log.md", ":(exclude)raw/state"]
    st = git_out(root, "status", "--porcelain", "-z", "--untracked-files=all", "--ignored", *spec)
    if st is None:
        return False
    since = datetime.datetime.combine(d, datetime.time()).timestamp()
    for entry in filter(None, st.split("\0")):
        if not entry.startswith("!! ") or _changed_since(os.path.join(root, entry[3:]), since):
            return False
    return git_out(root, "log", "-1", "--format=%H", "--since=%s 00:00:00" % d.isoformat(), "HEAD", *spec) == ""


def report(root: str, plugin: str, today: datetime.date) -> str | None:  # noqa: C901  # docs/adr.md, 22
    """The report for the wiki at root, or None."""
    log = root + "/raw/sync-log.md"
    if not os.path.isfile(log):
        return None
    with open(log, "rb") as fh:
        text = fh.read().decode("utf-8", errors="surrogateescape")
    keys = sourcelib.words(contract.instances(root))

    # Keys with a line but no instance file, once the wiki has instances:
    # they are kept by hand and can't be ingested. The strings and their
    # " key " tests are as in bash.
    manual = ""
    if keys:
        manual = " " + "".join(k + " " for k in validation.manual_keys(root))
    research = " "
    for k, _, c in sourcelib.contracts_of(root, plugin, keys):
        if contract.field(c, "mode") == "research":
            research += k + " "

    out: list[str] = []
    # `while read`: a last line without a newline isn't shown.
    for key, val in checked(text[:text.rfind("\n") + 1]):
        if " %s " % key in research:
            continue
        note = " (manual key: enters via raw/ or user statements)" if " %s " % key in manual else ""
        d = day(val)
        if val == "never" and note:
            out.append("- %s: never checked%s" % (key, note))
        elif val == "never":
            out.append("- %s: never checked (first ingest asks for a starting point)" % key)
        elif d is not None:
            quiet = ", nothing new in raw/" if key == "raw" and raw_unchanged(root, d) else ""
            out.append("- %s: last checked %s (%d days ago)%s%s" % (key, val, (today - d).days, note, quiet))
        else:
            out.append("- %s: unreadable date '%s'" % (key, val))

    ingestible = [k for k in keys if " %s " % k not in research]
    pairs = checked(text)
    out.extend("- %s: no last_checked_%s line yet (treated as never checked)" % (k, k)
               for k in ingestible if all(key != k for key, _ in pairs))
    read = shared_questions.read_questions(root)
    questions = read[0] if read else []
    model = usable_model(root)
    review = filing_to_review(questions) if model else 0
    waiting = any(waits_for_ingest(pairs, k) for k in ingestible)
    last = ontology_line(model, review) if model else _ontology_offer(root, waiting)
    tail = [ln for ln in (questions_line(questions, today, review > 0), last) if ln]
    if not out and not tail:
        return None
    return "Wiki sync status (raw/sync-log.md):\n" + "\n".join(out + tail)


def filing_to_review(questions: list[Question]) -> int:
    """How many filing questions /wiki:init review should settle together: 0
    below FILING_REVIEW."""
    filing = sum(q.kind == "filing" for q in questions)
    return filing if filing >= FILING_REVIEW else 0


def questions_line(questions: list[Question], today: datetime.date, review_first: bool = False) -> str | None:
    """The open questions of open-questions.md (/wiki:ingest --unattended
    defers them there): how many, and the oldest by its raised date (a date
    in the future doesn't count; lint reports it). With review_first the
    review comes before /wiki:clarify. None when there are none."""
    if not questions:
        return None
    dated = [(d, q) for q in questions if (d := q.raised_date) is not None and d <= today]
    line = "Open questions (%s): %d" % (shared_questions.QUESTIONS, len(questions))
    if dated:
        d, old = min(dated, key=lambda x: x[0])
        line += ", oldest %s (raised %s, %d days ago)" % (old.id, d.isoformat(), (today - d).days)
    if review_first:
        return line + ". Run /wiki:init review first, then /wiki:clarify."
    return line + ". Answer them with /wiki:clarify."


def usable_model(root: str) -> Ontology | None:
    """The wiki's ontology.md, None without one or when it is malformed."""
    if not os.path.isfile(root + "/ontology.md"):
        return None
    from wikiplugin.ontology import ontology  # only with the file: most wikis have none

    try:
        return ontology.load(root)
    except ontology.OntologyError:
        return None


def ontology_line(model: Ontology, review: int) -> str:
    """The model's version and page types, and the request to tell the user of
    the review when it should settle that many filing questions."""
    line = f"Ontology v{model.version}: {', '.join(model.types)} ({{wiki}} ontology show <type>)."
    if not review:
        return line
    return (f"{line} {review} filing questions: unless this run is unattended, tell the user in your first reply "
            "to run /wiki:init review first (it settles them together), then /wiki:clarify for the rest.")


def checked(text: str) -> list[tuple[str, str]]:
    """The key and the value, without spaces, of each last_checked_<key>: line
    of the sync-log text."""
    parts = [ln.removeprefix("last_checked_").partition(":") for ln in text.split("\n")
             if ln.startswith("last_checked_")]
    return [(key, SPACE.sub("", value)) for key, colon, value in parts if colon]


def waits_for_ingest(pairs: list[tuple[str, str]], key: str) -> bool:
    """True when the sync-log's pairs have none for the source key, or one that
    says never: its first ingest is still to come."""
    values = [value for k, value in pairs if k == key]
    return not values or "never" in values


def offer_from(claude_md: str, waiting: bool) -> int | None:
    """The number of pages from which a wiki without an ontology.md is offered
    one, None when its CLAUDE.md says it has none by choice. A "yet" note
    without a readable count doesn't count."""
    if _BY_CHOICE.search(claude_md):
        return None
    noted = [2 * int(n) for n in _NOT_NOW.findall(claude_md)]
    return max([OFFER_ANYWAY if waiting else OFFER_INGESTED, *noted])


def offer_line(pages: int) -> str:
    return (f"Ontology: none yet. {pages} pages: unless this run is unattended, tell the user in your first reply to run "
            '/wiki:init, which offers to derive an ontology.md from them (or notes "not now" or "no").')


def ontology_offer(root: str, waiting: bool) -> str | None:
    """The offer for the wiki at root, or None: anything named ontology.md is
    there (a malformed one too), the user declined, or it is too small."""
    if os.path.lexists(root + "/ontology.md"):
        return None
    start = offer_from(sourcelib.read_text(root + "/CLAUDE.md"), waiting)
    if start is None:
        return None
    from wikiplugin.lint import model as lint_model  # with pagelib, only for a wiki without a model
    from wikiplugin.shared import pagelib

    pages = sum(p not in lint_model.NOT_PAGES for p in pagelib.pages_of(root + "/wiki"))
    return offer_line(pages) if pages >= start else None


def _ontology_offer(root: str, waiting: bool) -> str | None:
    """ontology_offer, but never a failure: the rest of the report stays."""
    try:
        return ontology_offer(root, waiting)
    except Exception:  # noqa: BLE001  # part of a hook: no offer, never a lost report
        return None


def save_pin(root: str) -> tuple[str, str, list[str]] | None:
    """(url, base, content_paths) of HEAD's `save` section when saving is
    on and the section is valid (save.validate), else None."""
    blob = wiki_settings.head_blob(root)
    if blob is None:
        return None
    try:
        data = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    sec = data.get(contract.SAVE_SECTION) if isinstance(data, dict) else None
    if not isinstance(sec, dict) or sec.get("enabled") is not True:
        return None
    from wikiplugin.save import save  # only with saving on: most wikis never load it here

    if save.validate(sec)[0]:
        return None
    return sec["url"], sec["base"], sec.get("content_paths", save.DEFAULT_CONTENT)


def protected(root: str, base: str, cps: list[str]) -> list[str] | None:
    """The paths changed from the merge base of refs/remotes/origin/<base>
    and HEAD to HEAD that need permission (save.tiers), or None (none, or
    git can't tell: no such ref, no merge base)."""
    out = wiki_settings.git_bytes(root, "diff", "--raw", "--no-renames", "--no-abbrev", "--no-ext-diff", "-z",
                                  "refs/remotes/origin/%s...HEAD" % base, "--")
    if out is None:
        return None
    from wikiplugin.save import save

    perm = save.tiers(save.parse_raw(out.decode("utf-8", "surrogateescape")), cps)[1]
    return perm or None


def _at_origin(root: str, url: str) -> bool:
    """root is the work tree's top (diff's paths are top-relative,
    rev-list's root-relative; save reads the top's config) and origin is
    the pinned URL (no origin: git prints `origin` back, no match)."""
    prefix = wiki_settings.git_bytes(root, "rev-parse", "--show-prefix")
    if prefix is None or prefix.rstrip(b"\r\n") != b"":
        return False
    origin = wiki_settings.git_bytes(root, "ls-remote", "--get-url", "origin")
    if origin is None:
        return False
    from wikiplugin.save import save

    return save.normal(origin.decode("utf-8", "surrogateescape").rstrip("\r\n")) == save.normal(url)


def local_commits(root: str, base: str, perm: list[str]) -> tuple[int, str] | None:
    """(how many commits in HEAD but not in refs/remotes/origin/<base>
    change perm's paths, the oldest commit date), or None. A path holding
    a line break can't be passed on stdin: left out, and none left is None
    (an empty path list limits nothing). Paths go on stdin (Windows'
    command-line limit); rev-list, not log (log.* config changes log's
    output)."""
    paths = [p for p in perm if "\n" not in p and "\r" not in p]
    if not paths:
        return None
    spec = ("refs/remotes/origin/%s..HEAD\n--\n" % base).encode("utf-8")
    spec += b"".join(p.encode("utf-8", "surrogateescape") + b"\n" for p in paths)
    out = wiki_settings.git_bytes(root, "--literal-pathspecs", "rev-list", "--encoding=UTF-8", "--format=%as",
                                  "--stdin", input=spec)
    if out is None:
        return None
    lines = out.decode("utf-8", "surrogateescape").split("\n")
    n = sum(ln.startswith("commit ") for ln in lines)
    # Not the last line: the order is topological, not by date.
    dates = [ln for ln in lines if _DATE.fullmatch(ln) and day(ln) is not None]
    if n == 0 or not dates:
        return None
    return n, min(dates)


def _cut(p: str) -> str:
    return p if len(p) <= 200 else p[:199] + "\u2026"


def unsaved_text(n: int, perm: list[str], oldest: str) -> str:
    from wikiplugin.save import save

    more = " and %d more" % (len(perm) - 5) if len(perm) > 5 else ""
    return ("unsaved: %d local commit(s) change paths that need your permission: %s%s (oldest %s); "
            "/wiki:save shows them and asks" % (n, " ".join(_cut(save.printable(p)) for p in perm[:5]), more, oldest))


def unsaved_line(root: str) -> str | None:
    """The `unsaved:` line for the wiki at root, or None. The cheap common
    case first: saving off is one git call, nothing protected two."""
    pin = save_pin(root)
    if pin is None:
        return None
    url, base, cps = pin
    perm = protected(root, base, cps)
    if perm is None or not _at_origin(root, url):
        return None
    got = local_commits(root, base, perm)
    return None if got is None else unsaved_text(got[0], perm, got[1])


def _unsaved(root: str) -> str | None:
    """unsaved_line, but never a failure: anything unexpected prints nothing."""
    try:
        return unsaved_line(root)
    except Exception:  # noqa: BLE001  # part of a hook: no unsaved line, never a failed session start
        return None


def project_root(project_dir: str, cwd: str) -> str:
    """The wiki: project_dir (CLAUDE_PROJECT_DIR) if it is a folder, else
    the work tree holding cwd; "" if neither."""
    if project_dir and os.path.isdir(project_dir):
        return project_dir
    return sourcelib.toplevel(cwd)


def _main(argv: list[str]) -> int:
    given, _ = contract.plugin_arg(argv)
    plugin = contract.PLUGIN if given is None else sourcelib.native(given)
    note = plugin_note(plugin)
    if note:
        sourcelib.out(note)
    root = project_root(os.environ.get("CLAUDE_PROJECT_DIR") or "", os.getcwd())
    if not root:
        return 0
    r = report(root, plugin, datetime.date.today())
    if r:
        sourcelib.out(r)
    u = _unsaved(root)
    if u:
        sourcelib.out(u)
    return 0


def main(argv: list[str]) -> int:
    try:
        rc = _main(argv)
    except Exception as e:  # noqa: BLE001  # a hook: say it, but never fail the session start
        sys.stdout.flush()
        sourcelib.out("sync-status: internal error: %s: %s" % (type(e).__name__, e))
        rc = 0
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    return rc
