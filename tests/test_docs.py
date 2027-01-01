"""The docs scan (docs/adr.md, 28): a page of PAGES over LONG words opens with
a TL;DR of at most TLDR_LIMIT words, or with a table of contents that links
only to headings of the page and lists every `##` one, which a shorter page's
table of contents does too; each part in PARTS has
its mermaid diagram on its page, marked by a line `%% part: <name>` in it; and
every `name.py` in a mermaid diagram on those pages is a tracked file. Also
the two CLOUD_PAGES have the same cloud setup script and plugin folders."""

import re
import subprocess

import pytest

from conftest import TESTS

REPO = TESTS.parent
PAGES = ("README.md", "docs/*.md", "docs/dev/*.md", "docs/plans/*.md")
LONG = 1500
TLDR = "**TL;DR**"
TLDR_LIMIT = 120
CONTENTS = "**Contents**"
# A named complex part and the page that holds its diagram.
PARTS = {
    "architecture": "docs/dev/architecture.md",
    "folders": "docs/dev/architecture.md",
    "guard": "docs/guard.md",
    "review": "docs/dev/agent-pr-flow.md",
    "save": "docs/skills.md",
    "source": "docs/sources.md",
}
DIAGRAM = re.compile(r"^[ \t]*```mermaid\n(.*?)^[ \t]*```$", re.M | re.S)
PART = re.compile(r"^\s*%% part: (\S+)$", re.M)
PY_FILE = re.compile(r"[\w./-]*\w\.py\b")
FENCED = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[ \t]*$", re.M | re.S)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", re.M)
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+\.) ")
ANCHOR = re.compile(r"\[[^\]]+\]\(#([^)\s]*)\)")
CLOUD_PAGES = ("docs/setup.md", "plugins/wiki/cloud/SETUP.md")
CLOUD_SCRIPT = re.compile(r"^```bash\n(#!/bin/bash\n.*?)^```$", re.M | re.S)
READER_LINES = re.compile(r"^```bash\n(# reader:.*?)^```$", re.M | re.S)
WIKI_DIR = "/opt/wiki-tools/plugins/wiki"
PLUGIN_DIRS = re.compile(r"`(?:CLAUDE_CODE_PLUGIN_DIRS=)?(%s(?::[^`\s]+)?)`" % WIKI_DIR)


def slug(title):
    """The anchor GitHub gives a heading, before it numbers repeats."""
    return re.sub(r"[^\w\- ]", "", LINK.sub(r"\1", title).lower()).replace(" ", "-")


def headings(text):
    """(level, anchor) of each heading outside fenced blocks, a repeat numbered -1, -2."""
    found = [(len(marks), slug(title)) for marks, title in HEADING.findall(FENCED.sub("", text))]
    slugs = [s for _, s in found]
    return [(level, "%s-%d" % (s, slugs[:i].count(s)) if s in slugs[:i] else s)
            for i, (level, s) in enumerate(found)]


def contents_problems(name, text, block):
    """What is wrong with the table of contents in block, given the page's text."""
    items = block.split("\n")[1:]
    if not items:
        return ["%s: the contents list is empty (no blank line after `%s`)" % (name, CONTENTS)]
    anchors = headings(text)
    existing = {a for _, a in anchors}
    links = [ANCHOR.findall(item) if LIST_ITEM.match(item) else [] for item in items]
    listed = {a for found in links for a in found}
    return (["%s: a contents line isn't a list item with one link to a heading: %s" % (name, item.strip())
             for item, found in zip(items, links, strict=True) if len(found) != 1]
            + ["%s: the contents link to #%s, which isn't a heading" % (name, a) for a in sorted(listed - existing)]
            + ["%s: the contents don't list #%s" % (name, a)
               for level, a in anchors if level == 2 and a not in listed])


def opening_problems(name, text):
    """What is wrong with a page's opening: the block (up to a blank line) that
    starts with the line TLDR or CONTENTS, after the title and at most one intro
    paragraph, before the first `##` heading. A page of at most LONG words needs
    none, but a table of contents there is checked too."""
    blocks = re.split(r"\n\s*\n", text.strip())
    at = next((i for i, b in enumerate(blocks[:3]) if i and b.split("\n")[0].rstrip() in (TLDR, CONTENTS)), None)
    opens = at is not None and not any(re.search(r"^##", b, re.M) for b in blocks[:at])
    if opens and blocks[at].split("\n")[0].rstrip() == CONTENTS:
        return contents_problems(name, text, blocks[at])
    if len(text.split()) <= LONG:
        return []
    if not opens:
        return ["%s: over %d words without a `%s` or `%s` line after the title and at most one paragraph"
                % (name, LONG, TLDR, CONTENTS)]
    size = len(blocks[at].split())
    if blocks[at].strip() == TLDR:
        return ["%s: the TL;DR is empty (no blank line after `%s`)" % (name, TLDR)]
    return ["%s: the TL;DR has %d words, over %d" % (name, size, TLDR_LIMIT)] if size > TLDR_LIMIT else []


def part_problems(parts, pages):
    """The parts, {name: page}, without a diagram on their page, given {page: text}."""
    return ["%s: no mermaid diagram with the line `%%%% part: %s`" % (page, part) for part, page in parts.items()
            if not any(part in PART.findall(d) for d in DIAGRAM.findall(pages.get(page, "")))]


def file_problems(name, text, tracked):
    """The .py files the page's diagrams name, by name or by the end of the path, that aren't tracked."""
    return ["%s: a diagram names %s, which isn't a tracked file" % (name, f)
            for d in DIAGRAM.findall(text) for f in PY_FILE.findall(d)
            if not any(("/" + t).endswith("/" + f.removeprefix("./").lstrip("/")) for t in tracked)]


def cloud_script(text):
    """The page's setup script: its one unindented bash block that starts
    `#!/bin/bash`, or None if it has none or several."""
    found = CLOUD_SCRIPT.findall(text)
    return found[0] if len(found) == 1 else None


def script_problems(pages):
    """What is wrong with the setup script's copies, given {page: text}."""
    scripts = {name: cloud_script(text) for name, text in pages.items()}
    missing = ["%s: not exactly one unindented bash block starting #!/bin/bash" % name
               for name, script in scripts.items() if script is None]
    if missing or len(set(scripts.values())) <= 1:
        return missing
    return ["%s: the setup scripts differ" % ", ".join(scripts)]


def reader_lines(text):
    """The page's extra setup script lines for a reader plugin: every bash block that starts `# reader:`."""
    return READER_LINES.findall(text)


def plugin_dirs(text):
    """The CLAUDE_CODE_PLUGIN_DIRS values the page gives in code spans, without and with a reader plugin."""
    return set(PLUGIN_DIRS.findall(text))


def pages():
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8")
            for glob in PAGES for p in sorted(REPO.glob(glob))}


@pytest.mark.checks("docs/pages-found")
def test_scan_finds_the_pages():
    found = pages()
    assert {"README.md", "docs/adr.md", *PARTS.values()} <= set(found)
    assert any(n.startswith("docs/plans/") for n in found)
    assert any(len(t.split()) > LONG for t in found.values())


@pytest.mark.checks("docs/tldr")
def test_long_pages_start_with_a_tldr():
    bad = [p for name, text in pages().items() for p in opening_problems(name, text)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("docs/cloud-script-same", "docs/cloud-plugin-dirs-same")
def test_cloud_pages_agree():
    found = {name: (REPO / name).read_text(encoding="utf-8") for name in CLOUD_PAGES}
    bad = script_problems(found)
    assert not bad, "\n".join(bad)
    setup, guided = (plugin_dirs(text) for text in found.values())
    assert setup == guided == {WIKI_DIR, WIKI_DIR + ":/opt/aitchbar-ai-tools/plugins/onenote"}
    setup, guided = (reader_lines(text) for text in found.values())
    assert setup == guided and len(setup) == 1, "the OneNote reader's setup script lines differ"


@pytest.mark.checks("docs/parts-drawn")
def test_named_parts_have_a_diagram():
    bad = part_problems(PARTS, pages())
    assert not bad, "\n".join(bad)


@pytest.mark.checks("docs/diagram-files", "docs/diagram-files-found")
def test_diagrams_name_tracked_files():
    out = subprocess.run(["git", "ls-files", "-z", "*.py"], cwd=REPO, capture_output=True, check=True).stdout
    tracked = out.decode("utf-8").split("\0")[:-1]
    found = pages()
    assert any(PY_FILE.search(d) for t in found.values() for d in DIAGRAM.findall(t)), "no file named in a diagram"
    bad = [p for name, text in found.items() for p in file_problems(name, text, tracked)]
    assert not bad, "\n".join(bad)


def page(*blocks, size=LONG + 1):
    """A page of these blocks, filled up to size words."""
    text = "\n\n".join(blocks) + "\n\n"
    return text + "w " * (size - len(text.split()))


def tldr(size):
    return TLDR + "\n- " + "w " * (size - 2)


@pytest.mark.parametrize("text, flagged", [
    (page("# T", "Intro.", "## A", size=LONG), False),
    (page("# T", "Intro.", "## A"), True),
    (page("# T", tldr(9), "## A"), False),
    (page("# T", "Intro.", tldr(9), "## A"), False),
    (page("# T", "Intro.", "More.", tldr(9), "## A"), True),
    (page("# T", "## A", tldr(9)), True),
    (page("# T", "Intro.\n## A", tldr(9)), True),
    (page("# T", "Intro.", "In short: " + tldr(9), "## A"), True),
    (page("# T", TLDR, "- one"), True),
    (page("# T", tldr(TLDR_LIMIT), "## A"), False),
    (page("# T", tldr(TLDR_LIMIT + 1), "## A"), True),
], ids=["docs/tldr-short-page", "docs/tldr-missing", "docs/tldr-after-title", "docs/tldr-after-intro",
        "docs/tldr-after-two-paragraphs", "docs/tldr-after-heading", "docs/tldr-after-heading-in-block",
        "docs/tldr-inside-a-line", "docs/tldr-empty", "docs/tldr-at-limit", "docs/tldr-over-limit"])
def test_tldr_problems(text, flagged):
    assert bool(opening_problems("f", text)) == flagged


def contents(*items):
    return "\n".join([CONTENTS, *items])


A, B = "- [A](#a)", "- [B](#b)"


@pytest.mark.parametrize("text, flagged", [
    (page("# T", "Intro.", contents(A, B), "## A", "## B"), False),
    (page("# T", contents(A, "  - [C](#c)"), "## A", "### C"), False),
    (page("# T", contents(A), "## A", "w " * (TLDR_LIMIT + 1)), False),
    (page("# T", "## A", contents(A)), True),
    (page("# T", CONTENTS, A, "## A"), True),
    (page("# T", contents(A, "- B"), "## A"), True),
    (page("# T", contents(A, "[A](#a)"), "## A"), True),
    (page("# T", contents(A, B), "## A"), True),
    (page("# T", contents(A), "## A", "## B"), True),
    (page("# T", contents(A), "## A", "```bash\n## B\n```"), False),
    (page("# T", contents(A, B), "## A", "```\n## B\n```"), True),
    (page("# T", contents(A, "- [A again](#a-1)"), "## A", "## A"), False),
    (page("# T", contents(A), "## A", "## A"), True),
    (page("# T", contents(A, B), "## A", size=0), True),
    (page("# T", contents(A), "## A", size=0), False),
    (page("# T", contents("- [Run it](#run-wikipy---e2e-now)"), "## Run `wiki.py` (`--e2e`), now?"), False),
], ids=["docs/contents-complete", "docs/contents-nested-item", "docs/contents-no-word-limit",
        "docs/contents-after-heading", "docs/contents-empty", "docs/contents-item-without-link",
        "docs/contents-line-not-an-item", "docs/contents-missing-heading", "docs/contents-heading-unlisted",
        "docs/contents-fenced-heading-ignored", "docs/contents-link-into-fence", "docs/contents-repeated-heading",
        "docs/contents-repeat-unlisted", "docs/contents-short-page-dead-link", "docs/contents-short-page",
        "docs/contents-punctuation"])
def test_contents_problems(text, flagged):
    assert bool(opening_problems("f", text)) == flagged


def script(*lines, indent=""):
    return "\n".join(indent + line for line in ["```bash", "#!/bin/bash", *lines, "```"]) + "\n"


@pytest.mark.parametrize("one, other, flagged", [
    (script("a", "b"), "Text.\n\n" + script("a", "b") + "\n```bash\nc\n```\n", False),
    (script("a", "b"), script("a", "c"), True),
    (script("a"), "```bash\na\n```\n", True),
    (script("a"), script("a", indent="   "), True),
    (script("a"), script("a") + script("a"), True),
    ("", "", True),
], ids=["docs/script-equal", "docs/script-line-changed", "docs/script-missing", "docs/script-indented",
        "docs/script-two", "docs/script-missing-on-both"])
def test_script_problems(one, other, flagged):
    assert bool(script_problems({"one.md": one, "other.md": other})) == flagged


@pytest.mark.parametrize("text, found", [
    ("| `V` | `%s` |" % WIKI_DIR, {WIKI_DIR}),
    ("- `CLAUDE_CODE_PLUGIN_DIRS=%s:/opt/b`" % WIKI_DIR, {WIKI_DIR + ":/opt/b"}),
    ("`python3 '%s/scripts/wiki.py'` and %s" % (WIKI_DIR, WIKI_DIR), set()),
], ids=["docs/plugin-dirs-in-table", "docs/plugin-dirs-assigned", "docs/plugin-dirs-other-paths"])
def test_plugin_dirs(text, found):
    assert plugin_dirs(text) == found


def diagram(*lines):
    return "\n".join(["Text.", "", "```mermaid", *lines, "```", ""])


@pytest.mark.parametrize("text, flagged", [
    (diagram("flowchart TD", "  %% part: a", "  x --> y"), False),
    (diagram("flowchart TD", "  %% part: b", "  x --> y"), True),
    (diagram("flowchart TD", "  %% part: ab", "  x --> y"), True),
    (diagram("  x --> y", "  %% part: a").replace("```", "   ```"), False),
    ("%% part: a\n", True),
    (diagram("x --> y").replace("mermaid", "text") + "%% part: a\n", True),
], ids=["docs/part-drawn", "docs/part-other-diagram", "docs/part-longer-name", "docs/part-in-a-list",
        "docs/part-no-diagram",
        "docs/part-other-block"])
def test_part_problems(text, flagged):
    assert bool(part_problems({"a": "p.md"}, {"p.md": text})) == flagged


@pytest.mark.parametrize("text, flagged", [
    (diagram('x["Runs a.py"]'), False),
    (diagram('x["Runs s/a.py"]'), False),
    (diagram('x["Runs {plugin}/s/a.py, ./s/a.py"]'), False),
    (diagram('x["Runs {plugin}/s/b.py"]'), True),
    (diagram('x["Runs b.py"]'), True),
    (diagram('x["Runs t/a.py"]'), True),
    (diagram('x["Runs xa.py"]'), True),
    ("Runs b.py.\n", False),
], ids=["docs/file-tracked", "docs/file-tracked-path", "docs/file-plugin-path", "docs/file-plugin-path-missing",
        "docs/file-missing", "docs/file-other-folder",
        "docs/file-end-of-a-name", "docs/file-outside-a-diagram"])
def test_file_problems(text, flagged):
    assert bool(file_problems("f", text, ["p/s/a.py"])) == flagged
