"""wiki_context.py: the wiki-context server's entry point (docs/adr.md, 4).

  <py> -I -S -X utf8 <this folder>/wiki_context.py check --wiki <folder> [--ref <ref>]
  <py> -I -S -X utf8 <this folder>/wiki_context.py -h

<py> is `py -3` on Windows, `python3` elsewhere. Started by the user in a
terminal (an MCP client later), never by wiki.py and never imported by the
plugin's core; its wc_*.py modules import only each other and the standard
library.

check: the team wiki's clone at <folder> (its top), read through git at
<ref> (default HEAD): the folder, the ref's commit and date, the pages by
type and the shape problems that keep a page out of the tools' answers.
Exit 0 when the wiki reads (a shape problem is a warning), 1 when it can't
be read (`wiki-context: <why>` on stderr, and what git said), 2 for bad
usage or a Python older than FLOOR.

The version check comes first in main, with nothing but sys and os
imported before it; this file compiles on Python 3.7 (no __future__
import, no walrus, no match) and its annotations are strings or names.
"""

import os
import sys

FLOOR = (3, 11)
# This folder: -I leaves it off sys.path.
HERE = os.path.dirname(os.path.abspath(__file__))

if sys.version_info >= FLOOR:
    sys.path.insert(0, HERE)
    import wc_check
    import wc_git
    import wc_pages
    import wc_render

NAME = "wiki-context"
USAGE = "usage: wiki_context.py check --wiki <folder> [--ref <ref>]"
OPTIONS = ("--wiki", "--ref")


def options(argv: "list[str]") -> "dict[str, str] | None":
    """check's options by name, or None for bad usage: options only as
    separate words, each once, each with a value that is neither empty nor
    an option's (a leading -), --wiki required."""
    words = argv[1:]
    pairs = list(zip(words[::2], words[1::2], strict=False))
    names = [name for name, _ in pairs]
    usable = (argv[:1] == ["check"] and len(words) % 2 == 0 and set(names) <= set(OPTIONS)
              and len(set(names)) == len(names) and "--wiki" in names
              and all(value and not value.startswith("-") for _, value in pairs))
    return dict(pairs) if usable else None


def emit(stream: "object", text: str) -> "None":
    """text to stdout or stderr as UTF-8 with LF line ends on every platform,
    whatever the console's encoding (a Windows text stream writes CRLF)."""
    stream.buffer.write(text.encode("utf-8"))  # type: ignore[attr-defined]
    stream.flush()  # type: ignore[attr-defined]


def error_text(error: "wc_pages.ToolError") -> str:
    """A ToolError as check's stderr: its message, then git's detail."""
    detail = f"{NAME}: git said: {error.detail}\n" if error.detail else ""
    return f"{NAME}: {error.message}\n{detail}"


def op_check(found: "dict[str, str]") -> int:
    folder = os.path.abspath(found["--wiki"]).replace("\\", "/")
    config = wc_pages.Config(folder=folder, ref=found.get("--ref", wc_pages.DEFAULT_REF))
    clone = wc_git.open_clone(config)
    report = clone if isinstance(clone, wc_pages.ToolError) else wc_check.check(clone, config)
    if isinstance(report, wc_pages.ToolError):
        emit(sys.stderr, error_text(report))
        return 1
    emit(sys.stdout, wc_render.render_check(report))
    return 0


def main(argv: "list[str]") -> int:
    if sys.version_info < FLOOR:
        sys.stderr.write(f"{NAME}: Python {FLOOR[0]}.{FLOOR[1]} or later is needed, "
                         f"{sys.executable or 'python'} is {sys.version_info[0]}.{sys.version_info[1]}\n")
        return 2
    if argv in (["-h"], ["--help"], ["check", "-h"], ["check", "--help"]):
        emit(sys.stdout, USAGE + "\n")
        return 0
    found = options(argv)
    if found is None:
        emit(sys.stderr, f"{NAME}: {USAGE}\n")
        return 2
    return op_check(found)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
