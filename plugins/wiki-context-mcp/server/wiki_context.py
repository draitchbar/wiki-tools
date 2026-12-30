"""wiki_context.py: the wiki-context server's entry point (docs/adr.md, 4).

  <py> -I -S -X utf8 <this folder>/wiki_context.py serve [--wiki <folder>]... [--ref <ref>]
                                                         [--cite-key <key>] [--repo <owner/name>]...
  <py> -I -S -X utf8 <this folder>/wiki_context.py serve --wikis <folder>,... --repos <owner/name>,...
  <py> -I -S -X utf8 <this folder>/wiki_context.py setup --wiki <folder>... --repo <owner/name>...
                                                         [--ref <ref>] [--cite-key <key>]
  <py> -I -S -X utf8 <this folder>/wiki_context.py check --wiki <folder>... [--ref <ref>]
  <py> -I -S -X utf8 <this folder>/wiki_context.py log-summary [--wiki <folder>]
                                                         [--since <YYYY-MM-DD>] [--by-branch]
  <py> -I -S -X utf8 <this folder>/wiki_context.py -h

<py> is `py -3` on Windows, `python3` elsewhere. Started by an MCP client
(serve) or by the user in a terminal, never by wiki.py and never imported by
the wiki plugin; its wc_*.py modules import only each other and the
standard library.

serve: the MCP server on stdin and stdout, over the team wiki's clone at
<folder> (its top), read through git at <ref> (default HEAD). With several
wikis each answers for itself, cited by its folder's name. With --repo it
answers only in a clone of one of those repositories. --wikis and --repos are
the same as lists, for a client's plugin settings. It stays up when its
values are wrong: each call then says what to fix. It logs its calls below
~/.cache/wiki-context/ (WIKI_CONTEXT_LOG: another folder, or `off`).
setup: the lines that install the plugin in Claude Code with these values,
and in Copilot CLI the plugin and serve as a server of the user's, for the
user to run; it changes nothing itself.
check: each wiki as serve would read it: the folder, the ref's commit and
date, the pages by type and the shape problems that keep a page out of the
tools' answers. Then the plugin in Claude Code's user settings and the
server's registrations in the two clients', what in a stale one is no longer
there, and whether Claude Code starts the server twice.
log-summary: the call log in numbers, of that wiki or of all.

Exit 0 when serve's input ends or its client is gone, when setup or check
can read every wiki (a shape problem or a stale registration is a warning) and
always for log-summary; 1 when they can't read one (`wiki-context: <why>` on
stderr, and what git said); 2 for bad usage, a value setup refuses, wikis
that serve can't have together (check too) or a Python older than FLOOR; 3 for
an unexpected error (one line on stderr; WIKI_CONTEXT_DEBUG=1 adds the
traceback).

The version check comes first in main, with nothing but sys and os
imported before it; this file compiles on Python 3.7 (no __future__
import, no walrus, no match) and its annotations are strings or names.
"""

import os
import sys

FLOOR = (3, 11)
# This folder: -I leaves it off sys.path. A link to this file elsewhere works too.
HERE = os.path.dirname(os.path.realpath(__file__))

if sys.version_info >= FLOOR:
    import traceback

    sys.path.insert(0, HERE)
    import wc_cli

NAME = "wiki-context"
DEBUG = "WIKI_CONTEXT_DEBUG"


def main(argv: "list[str]") -> int:
    if sys.version_info < FLOOR:
        sys.stderr.write(f"{NAME}: Python {FLOOR[0]}.{FLOOR[1]} or later is needed, "
                         f"{sys.executable or 'python'} is {sys.version_info[0]}.{sys.version_info[1]}\n")
        return 2
    try:
        return wc_cli.main(argv)
    except Exception as e:  # noqa: BLE001  (the last edge: one line, and never the message, which can hold a path)
        if os.environ.get(DEBUG):
            wc_cli.emit(sys.stderr, traceback.format_exc())
        wc_cli.emit(sys.stderr, f"{NAME}: unexpected error ({type(e).__name__}); {DEBUG}=1 shows where\n")
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
