"""The made-up team wiki of the wiki-context tests (test_wiki_context_*.py).

One story, two forms:
- `fake_wiki()`: an in-memory FakeSource over TREES (wc_pages.Source, no
  process), for the queries and most reader tests;
- `commit_wiki(d)`: the same trees as a real git repository, built by one
  `git fast-import` (the `wiki/link.md` symlink entry, mode 120000, in every
  tree; fixed midday dates, so `%cs` is the same everywhere), for the git
  and check tests. `built_wiki` builds it once per module; `wiki_copy` copies
  it for a test that changes it.

The commits: C1 (pushed: refs/remotes/origin/main), its child `side`, its
child C2 (`main`, HEAD, not pushed), and `no-wiki`, a parentless commit
with only README.md. Names, places and addresses are made up; domains are
reserved (example.com). Non-ASCII text, CRs and the BOM are escapes here.

PARITY is the frontmatter table both readers run over (wc_pages.props
against frontmatter.props); NOT_SHARED names a case they may differ on, and why.
"""

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime

import pytest

from conftest import PLUGIN, git

WC = PLUGIN.parent / "wiki-context-mcp" / "server"
sys.path.insert(0, str(WC))

import wc_git  # noqa: E402
import wc_pages  # noqa: E402

WIKI_NAME = "team-wiki"
FOLDER = "/srv/wikis/" + WIKI_NAME
REGULAR, EXECUTABLE, SYMLINK = "100644", "100755", "120000"


def md(front, body):
    """A page: frontmatter lines (a string ending in a newline) and a body."""
    return "---\n" + front + "---\n" + body


def component(title, paths, body, extra=""):
    items = "".join("  - %s\n" % p for p in paths)
    return md("type: component\ntitle: %s\n%s%s" % (title, "paths:\n" + items if paths else "", extra), body)


def decision(title, front, body):
    return md("type: decision\ntitle: %s\n%s" % (title, front), body)


def _type(folder, *optional):
    return {"def": "d", "folder": folder, "required": [], "optional": list(optional)}


# The story's data model: every name is the fixed one. PROSE is the summary of its page.
PROSE = "Types: component, decision, topic."
MODEL = {
    "format": 1, "version": 1,
    "fields": {"status": {"kind": "enum", "values": ["current", "rejected", "superseded"]},
               "status_as_of": {"kind": "date"}, "paths": {"kind": "list"}},
    "relations": {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"},
                  "explains": {"def": "d", "to": ["component"], "inverse": "explained_by"}},
    "types": {"component": _type("components", "paths"), "topic": _type("topics"),
              "decision": _type("decisions", "explains", "supersedes", "status", "status_as_of")},
    "deprecated": {}, "cqs": []}


def ontology_md(model=MODEL, prose=PROSE):
    """An ontology.md holding the model (any JSON value)."""
    return "# Ontology\n\n%s\n\n```json\n%s\n```\n" % (prose, json.dumps(model, indent=1))


SECTIONS3 = "## Decisions\n\n{d}\n\n## Conventions\n\n{c}\n\n## Pitfalls\n\n{p}\n"

BILLING_C1 = component("Billing", ["src/billing"], (
    "# Billing\n\nBilling turns orders into invoices for customers of example.com.\n"
    "Every invoice is sent once.\n\n"
    + SECTIONS3.format(d="- [[use-decimal-money]]\n- [[floats-for-money|the float idea]]",
                       c="- Amounts are stored in cents.\n- Every invoice carries a currency code.",
                       p="- Rounding happens once, at export.")),
    extra="aliases: [invoicing]\nupdated: 2026-01-09\n")
BILLING_C2 = BILLING_C1.replace("- Rounding happens once, at export.",
                                "- Rounding happens once, at export.\n- Credit notes reuse the invoice number.")

BILL_C1 = component("Bill", ["src/bill"], "# Bill\n\nThe printed bill.\n\n" + SECTIONS3.format(
    d="- [[cycle-a]]", c="- One page per bill.", p="- The footer is fixed height."))

PAGES_C1 = {
    "ontology.md": ontology_md(),
    "wiki/components/billing.md": BILLING_C1,
    "wiki/components/billing-export.md": component("Billing export", ["src/billing/export"], (
        "# Billing export\n\nWrites invoices as CSV for the ledger.\n\n" + SECTIONS3.format(
            d="- [[csv-export-v3]]", c="- One file per day.", p="- Excel reads the file as cp1252."))),
    "wiki/components/bill.md": BILL_C1,
    "wiki/components/api-docs.md": component("API docs", ["docs/API", "docs\\API\\v1"], (
        "# API docs\n\nThe public API's reference.\n\n" + SECTIONS3.format(
            d="- [[old-status]]", c="- Examples use api.example.com.", p="- Version 1 is frozen."))),
    "wiki/components/no-shape.md": md("type: component\ntitle: No shape\n", (
        "# No shape\n\nA component without paths or pitfalls.\n\n"
        "## Decisions\n\n- [[no-status]]\n\n## Conventions\n\n- None yet.\n")),
    "wiki/components/bad-paths.md": component("Bad paths", ["../up"], (
        "# Bad paths\n\nIts paths item leaves the repository.\n\n" + SECTIONS3.format(
            d="- none", c="- none", p="- none"))),
    "wiki/decisions/use-decimal-money.md": decision("Use decimal money", (
        'explains: ["[[billing]]"]\nstatus: current\nstatus_as_of: 2026-01-08\n'),
        "Money is stored as integer cents, never as floats.\n"),
    "wiki/decisions/floats-for-money.md": decision("Floats for money", (
        "explains:\n  - \"[[billing]]\"\nstatus: rejected\nstatus_as_of: 2025-12-01\n"),
        "Floats lose cents on rounding, so this was rejected.\n"),
    "wiki/decisions/csv-export-v1.md": decision("CSV export v1", (
        "explains: [\"[[billing-export]]\"]\nstatus: superseded\nstatus_as_of: 2025-10-01\n"),
        "Comma-separated, no header.\n"),
    "wiki/decisions/csv-export-v2.md": decision("CSV export v2", (
        "explains: [\"[[billing-export]]\"]\nsupersedes: [\"[[wiki/decisions/csv-export-v1]]\"]\n"
        "status: superseded\nstatus_as_of: 2025-11-01\n"),
        "Adds a header row.\n"),
    "wiki/decisions/csv-export-v3.md": decision("CSV export v3", (
        "explains: [\"[[billing-export]]\"]\nsupersedes: [\"[[csv-export-v2]]\"]\n"
        "status: current\nstatus_as_of: 2025-12-15\n"),
        "Semicolons, a header row and UTF-8 with a BOM.\n"),
    "wiki/decisions/cycle-a.md": decision("Cycle A", (
        "explains: [\"[[bill]]\"]\nsupersedes: [\"[[cycle-b]]\"]\nstatus: current\nstatus_as_of: 2025-09-01\n"),
        "A supersedes B.\n"),
    "wiki/decisions/cycle-b.md": decision("Cycle B", (
        "explains: [\"[[bill]]\"]\nsupersedes: [\"[[cycle-a]]\"]\nstatus: current\nstatus_as_of: 2025-09-02\n"),
        "B supersedes A.\n"),
    "wiki/decisions/old-status.md": decision("Old status", (
        "explains: [\"[[api-docs]]\"]\nstatus: superseded\nstatus_as_of: 2025-06-01\n"),
        "Marked superseded, though nothing supersedes it.\n"),
    "wiki/decisions/no-status.md": decision("No status", "", "A decision page without explains or status.\n"),
    "wiki/decisions/cache-invoices.md": decision("Cache invoices", (
        "explains: [\"[[billing]]\"]\nstatus: current\nstatus_as_of: 2026-01-05\n"),
        "Rendered invoices are cached for a day.\n"),
    "wiki/topics/release-notes.md": md(
        "type: topic\ntitle: Release notes\nsources:\n  - Ticket XYZ-9\n  - src/billing/invoice.py\n", (
            "# Release notes\n\nWhat changed in billing, release by release.\n\n"
            "## January\n\n- ABC-123: src/billing/invoice.py rounds once.\n"
            "- A stale build left src/billing/invoice.pyc behind.\n")),
    "wiki/topics/heading-zoo.md": md("type: topic\ntitle: Heading zoo\n", (
        "# Heading zoo\n\nOne heading of each kind.\n\n"
        "## Decisions\n"
        '## Re: offer "v2"\n'
        "## Gr\u00f8m \u00c6vel\n"
        "## \u0395\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac\n"
        "## \u0939\u093f\u0928\u094d\u0926\u0940 \u0928\u094b\u091f\u094d\u0938\n"
        "## \u0e44\u0e21\u0e49\u0e15\u0e23\u0e35\n"
        "## Cafe\u0301\n"
        "## Caf\u00e9\n"
        "## \u0130lmo\n"
        "## Stra\u00dfe\n"
        "## ???\n"
        "## A\n"
        "## A\n"
        "## A 2\n"
        "## A 2\n"
        "## A\n"
        "## A\n"
        "## Intro\n"
        "## ???\n"
        "## Intro\n"
        "### Star\ufe0fFall\n"
        "## Closing ##\n\n"
        "```\n# not a heading\n```\n\nThe end.\n")),
    "wiki/topics/crlf-page.md": md("type: topic\ntitle: CRLF page\n", (
        "# CRLF page\n\nWritten on Windows.\n\n## Steps\n\n- One [[billing]] step.\n")).replace("\n", "\r\n"),
    "wiki/topics/bom-page.md": "\ufeff" + md("type: topic\ntitle: BOM page\n", "# BOM page\n\nStarts with a BOM.\n"),
    "wiki/topics/broken-frontmatter.md": "---\ntype: topic\ntitle: Broken\n\nThe closing fence is missing.\n",
    "wiki/topics/unresolved.md": "# Unresolved links\n\nSee [[nowhere]] and [[billing]].\n",
    "wiki/topics/fl\u00f8jn-guide.md": "A guide with a non-ASCII name and no heading.\n",
    "wiki/other/billing.md": md("type: topic\ntitle: Billing (other)\n", "# Billing elsewhere\n\nA second page named billing.\n"),
}

PAGES_C2 = {
    **{p: t for p, t in PAGES_C1.items() if p != "wiki/topics/release-notes.md"},
    "wiki/components/billing.md": BILLING_C2,
    "wiki/decisions/use-money-type.md": decision("Use a money type", (
        "explains: [\"[[billing]]\"]\nsupersedes: [\"[[use-decimal-money]]\"]\n"
        "status: current\nstatus_as_of: 2026-02-18\n"),
        "A Money type carries amount and currency together.\n"),
    "wiki/decisions/cache-invoices.md": PAGES_C1["wiki/decisions/cache-invoices.md"].replace(
        "status: current\nstatus_as_of: 2026-01-05", "status: rejected\nstatus_as_of: 2026-02-10"),
    "wiki/topics/heading-zoo.md": PAGES_C1["wiki/topics/heading-zoo.md"].replace("## Stra\u00dfe\n", ""),
}

# In every tree, never served.
NOT_SERVED = {
    "raw/x.md": (REGULAR, "raw\n"),
    ".claude/x.md": (REGULAR, "claude\n"),
    "open-questions.md": (REGULAR, "- open\n"),
    "outputs/o.md": (REGULAR, "output\n"),
    "inbox/i.md": (REGULAR, "inbox\n"),
    "wiki/notes.txt": (REGULAR, "notes\n"),
    "wiki/link.md": (SYMLINK, "a.md"),
    "wiki/new\nline.md": (REGULAR, "a control character in the path\n"),
}
EXECUTABLE_PAGES = {"wiki/topics/unresolved.md"}


def tree(pages):
    """path -> (mode, text): the served pages and the NOT_SERVED entries."""
    return {**{p: (EXECUTABLE if p in EXECUTABLE_PAGES else REGULAR, t) for p, t in pages.items()}, **NOT_SERVED}


PAGES_SIDE = {**PAGES_C1, "wiki/components/bill.md": BILL_C1.replace(
    "- The footer is fixed height.", "- The footer is fixed height.\n- Logos are SVG.")}

# name -> (branch ref, parent name, committer date, tree), in build order.
COMMITS = {
    "C1": ("refs/heads/main", None, "2026-01-10T12:00:00+01:00", tree(PAGES_C1)),
    "side": ("refs/heads/side", "C1", "2026-01-15T12:00:00+01:00", tree(PAGES_SIDE)),
    "C2": ("refs/heads/main", "C1", "2026-02-20T12:00:00+01:00", tree(PAGES_C2)),
    "no-wiki": ("refs/heads/no-wiki", None, "2026-01-05T12:00:00+01:00", {"README.md": (REGULAR, "No wiki here.\n")}),
}
PUSHED = ("C1",)  # refs/remotes/origin/main
FAKE_SHAS = {"C1": "a1" * 20, "side": "b2" * 20, "C2": "c3" * 20, "no-wiki": "d4" * 20}
FAKE_REFS = {"HEAD": "C2", "main": "C2", "side": "side", "no-wiki": "no-wiki", "origin/main": "C1"}


def day(iso):
    return iso[:10]


# --- the real repository --------------------------------------------------------

IDENT = "Ann Example <ann@example.com>"


def _when(iso):
    t = datetime.fromisoformat(iso)
    off = t.strftime("%z")
    return "%d %s" % (int(t.timestamp()), off)


def _data(text):
    b = text.encode("utf-8")
    return b"data %d\n" % len(b) + b + b"\n"


def _fi_path(path):
    """A path as fast-import reads it: C-quoted when it holds a control character."""
    if not any(ord(c) < 32 or c == '"' for c in path):
        return path
    return '"%s"' % "".join({"\\": "\\\\", '"': '\\"', "\n": "\\n"}.get(c) or (
        "\\%03o" % ord(c) if ord(c) < 32 else c) for c in path)


def stream():
    """The fast-import stream of COMMITS (each tree in full) and the remote ref."""
    marks = {name: i for i, name in enumerate(COMMITS, 1)}
    out = []
    for name, (ref, parent, iso, entries) in COMMITS.items():
        out.append(("commit %s\nmark :%d\nauthor %s %s\ncommitter %s %s\n"
                    % (ref, marks[name], IDENT, _when(iso), IDENT, _when(iso))).encode())
        out.append(_data(name))
        out.append(b"from :%d\n" % marks[parent] if parent else b"")
        out.append(b"deleteall\n")
        for path in sorted(entries, key=lambda p: p.encode()):
            mode, text = entries[path]
            out.append(("M %s inline %s\n" % (mode, _fi_path(path))).encode() + _data(text))
        out.append(b"\n")
    out.append(b"".join(b"reset refs/remotes/origin/main\nfrom :%d\n\n" % marks[n] for n in PUSHED))
    return b"".join(out)


def _ref_sha(gitdir, ref):
    """A ref's commit from its loose file, else from packed-refs; no process."""
    loose = gitdir / ref
    if loose.is_file():
        return loose.read_text().strip()
    packed = (gitdir / "packed-refs").read_text()
    return re.search(r"^([0-9a-f]{40}) %s$" % re.escape(ref), packed, re.M).group(1)


def commit_wiki(d):
    """Build the story as a git repository in folder d; name -> commit sha."""
    git(d, "init", "-q")
    # Git for Windows refuses a control character in a path (the NOT_SERVED
    # newline page) while protectNTFS is on; the server only reads trees.
    git(d, "config", "core.protectNTFS", "false")
    done = subprocess.run(["git", "-C", str(d), "fast-import", "--quiet"], input=stream(),
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    gitdir = d / ".git"
    return {"C1": _ref_sha(gitdir, "refs/remotes/origin/main"), "side": _ref_sha(gitdir, "refs/heads/side"),
            "C2": _ref_sha(gitdir, "refs/heads/main"), "no-wiki": _ref_sha(gitdir, "refs/heads/no-wiki")}


@dataclass(frozen=True)
class Built:
    path: object  # the clone's top (a pathlib.Path)
    shas: dict  # commit name -> real sha

    def real(self, fake):
        """The real sha of a FakeSource sha (and any other text unchanged)."""
        return next((self.shas[n] for n, s in FAKE_SHAS.items() if s == fake), fake)


@pytest.fixture(scope="module")
def built_wiki(tmp_path_factory):
    d = tmp_path_factory.mktemp("wcstory") / WIKI_NAME
    d.mkdir()
    return Built(d, commit_wiki(d))


@pytest.fixture
def wiki_copy(built_wiki, tmp_path):
    d = tmp_path / WIKI_NAME
    shutil.copytree(built_wiki.path, d, symlinks=True)
    return Built(d, built_wiki.shas)


# --- the fake ---------------------------------------------------------------------

E_NO_WIKI = wc_git.E_NO_WIKI
_REV = re.compile(r"[A-Za-z0-9._/@^~-]+")
_REV_PARTS = re.compile(r"([^~^]+)((?:[~^][0-9]*)*)")
_STEP = re.compile(r"([~^])([0-9]*)")
_HEX = wc_pages.HEX


@dataclass(frozen=True)
class FakeCommit:
    date: str
    parents: tuple  # shas
    entries: tuple  # (mode, type, path, text)


class FakeSource:
    """wc_pages.Source in memory: commits {sha: FakeCommit}, refs {name:
    sha}, the remote branches' shas. What git would say, by the rules
    wc_git keeps (the resolve texts and kinds, last_changed by first
    parents, the failures that give False or None)."""

    def __init__(self, commits, refs, remotes, config):
        self.commits, self.refs, self.remotes, self.config = commits, refs, tuple(remotes), config

    # git's lookup of a ref name (gitrevisions, "<refname>"): these full names, in order.
    _LOOKUP = ("{}", "refs/{}", "refs/tags/{}", "refs/heads/{}", "refs/remotes/{}", "refs/remotes/{}/HEAD")

    @staticmethod
    def _full(short):
        """A ref's full name; the story names HEAD, branches, and remote
        branches as <remote>/<branch>."""
        return short if short == "HEAD" else ("refs/remotes/" if "/" in short else "refs/heads/") + short

    def _base(self, name):
        name = {"@": "HEAD"}.get(name, name)
        full = {self._full(r): sha for r, sha in self.refs.items()}
        hit = next((full[f.format(name)] for f in self._LOOKUP if f.format(name) in full), None)
        if hit:
            return hit
        hits = [s for s in self.commits if re.fullmatch("[0-9a-fA-F]{4,40}", name) and s.startswith(name.lower())]
        return hits[0] if len(hits) == 1 else None

    def _parent(self, sha, index):
        parents = self.commits[sha].parents
        return parents[index] if index < len(parents) else None

    def _walk(self, sha, steps):
        """sha after rev steps such as ~2 and ^ (^0 itself, ^n the nth parent)."""
        for op, n in _STEP.findall(steps):
            count = int(n or 1)
            hops = [0] * count if op == "~" else [count - 1] if count else []
            for index in hops:
                sha = sha and self._parent(sha, index)
        return sha

    def resolve(self, rev):
        m = _REV_PARTS.fullmatch(rev) if _REV.fullmatch(rev) and not rev.startswith("-") else None
        sha = self._base(m.group(1)) if m else None
        sha = self._walk(sha, m.group(2)) if sha else None
        if sha:
            return wc_pages.Commit(sha, self.commits[sha].date)
        if m and _HEX.fullmatch(rev):
            return wc_pages.ToolError(wc_pages.E_NOT_IN_CLONE.format(x=rev), wc_pages.NOT_IN_CLONE)
        return wc_pages.ToolError(wc_pages.E_BAD_REF.format(ref=rev))

    def snapshot(self, commit):
        c = self.commits.get(commit.sha)
        if c is None:
            return wc_pages.ToolError(wc_pages.E_NOT_IN_CLONE.format(x=commit.sha), wc_pages.NOT_IN_CLONE)
        if not any(e[2].startswith("wiki/") for e in c.entries):
            ref = self.resolve(self.config.ref)
            return wc_git.no_wiki(self.config, commit.sha, ref.sha if isinstance(ref, wc_pages.Commit) else None)
        texts = {e[2]: e[3] for e in c.entries}
        keep = wc_pages.served((mode, kind, path) for mode, kind, path, _ in c.entries)
        return wc_pages.Snapshot(commit, {p: wc_pages.parse_page(p, texts[p]) for p in keep})

    def _entry(self, sha, path):
        """The entries at path, or under it as a folder, as git's log -- <path> compares them."""
        under = path.rstrip("/") + "/"
        return tuple(e for e in self.commits[sha].entries if e[2] == path or e[2].startswith(under)) if sha else ()

    def last_changed(self, sha, path):
        while sha in self.commits:
            parent = next(iter(self.commits[sha].parents), None)
            if self._entry(sha, path) != self._entry(parent, path):
                return wc_pages.Change(sha, self.commits[sha].date)
            sha = parent
        return None

    def is_ancestor(self, older, newer):
        if older == newer:
            return True
        todo, seen = [newer], set()
        while todo:
            sha = todo.pop()
            if sha in seen or sha not in self.commits:
                continue
            seen.add(sha)
            if older in self.commits[sha].parents:
                return True
            todo.extend(self.commits[sha].parents)
        return False

    def pushed(self, sha):
        return sha in self.commits and any(self.is_ancestor(sha, r) for r in self.remotes)


def fake_commits():
    """FAKE_SHAS -> FakeCommit, from COMMITS."""
    return {FAKE_SHAS[name]: FakeCommit(day(iso), (FAKE_SHAS[parent],) if parent else (),
                                        tuple((mode, "commit" if mode == "160000" else "blob", path, text)
                                              for path, (mode, text) in sorted(entries.items(), key=lambda i: i[0].encode())))
            for name, (_, parent, iso, entries) in COMMITS.items()}


def fake_wiki(config=None):
    """The story as a FakeSource (config: a wc_pages.Config, FOLDER by default)."""
    return FakeSource(fake_commits(), {r: FAKE_SHAS[n] for r, n in FAKE_REFS.items()},
                      [FAKE_SHAS[n] for n in PUSHED], config or wc_pages.Config(folder=FOLDER))


# --- the frontmatter both readers read (C2) ----------------------------------------

def fm_page(*lines):
    return "\n".join(["---", *lines, "---", "", "body: not a key", ""])


# Copied from tests/scripts/shared/test_frontmatter.py: PROPS (as pages, by fm_page, its `page`)
# and test_page's texts. Add a case there and here.
PARITY = [(n, fm_page(*ls)) for n, ls in [
    ("scalar", ["title: Heat pump offer"]),
    ("scalar-colon", ["title: Offer: v2#3"]),
    ("scalar-no-space", ["type:offer"]),
    ("scalar-spaces", ["title:   Offer  \t"]),
    ("scalar-empty", ["title:", "type: "]),
    ("scalar-non-ascii", ["title: S\u00f8ren Example"]),
    ("double-quoted", ['title: "Offer: v2"']),
    ("double-quoted-escapes", ['title: "\\"Re: offer\\" C:\\\\x"']),
    ("single-quoted", ["title: 'It''s \\\" here'"]),
    ("one-pair-only", ["title: \"'Offer'\""]),
    ("quote-unpaired", ["title: \"Offer", "role: \""]),
    ("inline-list", ['aliases: [a, "b, c", \'d\']']),
    ("inline-list-empty", ["related: []", "sources: [ ]"]),
    ("inline-list-inner-quotes", ['aliases: [it\'s, "a\\"b", 5" pipe]']),
    ("inline-list-links", ['about: ["[[a]]", [[b, c]]]']),
    ("bare-link", ["about: [[a]]"]),
    ("quoted-link", ['about: "[[a|A]]"']),
    ("inline-list-unclosed", ["aliases: [a, b"]),
    ("block-list", ["about:", '  - "[[a]]"', "  - b c", "type: x"]),
    ("block-list-no-indent", ["about:", "- a", "- b"]),
    ("block-list-gaps", ["about:", "", "  # note", "  - a", "", "  - b"]),
    ("block-list-empty-items", ["about:", "  -", '  - ""', "  - a"]),
    ("block-list-item-colon", ["sources:", "  - web: example.com"]),
    ("block-list-deeper-items", ["about:", "  - a:", "    - x", "  - b"]),
    ("block-list-after-value", ["about: a", "  - b"]),
    ("dash-without-space", ["about:", "  -a"]),
    ("nested-map", ["x:", "  y: 1", "  z:", "    - a", "type: offer"]),
    ("inline-map", ["x: {y: 1}"]),
    ("comment-scalar", ["status: open # c", "role: a#b", "title:\t# c"]),
    ("comment-after-quotes", ['title: "a # b" # c', "role: 'a # b'\t# c"]),
    ("comment-unpaired-quote", ["title: it's a \"draft # c"]),
    ("comment-inline-list", ['aliases: [a, "b # x", c#d] # c']),
    ("comment-block-list", ["aliases: # c", '  - "b" # d', "  - # e", '  - "[[x#y]]"']),
    ("key-characters", ["due-date: 1", "Meeting_Note2: 2"]),
    ("key-unreadable", ["due date: 1", "\u00e9: 2", " x: 3"]),
    ("key-unreadable-list", ["about:", "  - a", "due date:", "  - b"]),
    ("key-repeated", ["title: a", "title: b"]),
    ("item-without-key", ["  - a", "title: b"]),
]] + [
    ("crlf", "---\r\ntitle: A\r\nabout:\r\n  - b\r\n---\r\n"),
    ("cr-kept-is-space", "---\ntitle: A\r\r\n---\n"),
    ("bom", "\ufeff---\ntitle: A\n---\n"),
    ("fence-spaces", "--- \ntitle: A\n---\t\n"),
    ("no-final-newline", "---\ntitle: A\n---"),
    ("empty", ""),
    ("fence-only", "---"),
    ("no-frontmatter", "title: A\n"),
    ("fence-not-first", "\n---\ntitle: A\n---\n"),
    ("not-closed", "---\ntitle: A\n\nNote: text\n"),
]
NOT_SHARED = {}  # case id -> why the two readers differ on it
