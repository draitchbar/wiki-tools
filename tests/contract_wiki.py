"""The shared setup of the source types' contract tests (test_*_contract*.py):
a section of a type's SOURCE.md, a git wiki holding made-up instances, and
`sources select` on one of them."""

import re
from typing import NamedTuple

from wikiplugin.guard import contract
from wikiplugin.sources import readers

from conftest import PLUGIN, git, posix, write
from test_guard_copilot_names import INST


def section(type_, name):
    """The `## <name>` section of the type's SOURCE.md, without its heading."""
    text = (PLUGIN / "sources" / type_ / "SOURCE.md").read_text(encoding="utf-8")
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), text, re.M | re.S)
    assert m, name
    return m.group(1)


def wiki_of(folder, tmp_path, instances):
    """A git wiki at tmp_path/folder with these instances, {name: text}."""
    w = tmp_path / folder
    git(tmp_path, "init", "-q", folder)
    write(w / "CLAUDE.md", "# W\n")
    for name, text in instances.items():
        write(w / INST / (name + ".md"), text)
    contract._cache.clear()
    return posix(w)


def select(type_, w, name, sess, present):
    """`sources select` for the instance in a session with the tools in present."""
    contract._cache.clear()
    c = contract.contract(w, type_, posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), "%s/%s.md" % (contract.instance_dir(w), name), c, sess, set(present))


class Instance(NamedTuple):
    """The one instance a test module works with."""
    type: str
    name: str
    folder: str  # the wiki's, which its cache rules name

    def section(self, heading):
        return section(self.type, heading)

    def wiki_of(self, tmp_path, text):
        return wiki_of(self.folder, tmp_path, {self.name: text})

    def select(self, w, sess, present):
        return select(self.type, w, self.name, sess, present)
