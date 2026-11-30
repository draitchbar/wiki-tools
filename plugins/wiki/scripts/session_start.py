"""session_start.py: the SessionStart context hooks, one part per hook.

  wiki.py hook session-start wiki-conventions|wiki-layout|status

wiki-conventions, wiki-layout: one file of the shared wiki schema,
schema/<part>.md of this plugin, with ${CLAUDE_PLUGIN_ROOT} filled in (the
plugin folder, forward slashes), after a header line and a blank line. It
runs on every start, resume, /clear and compaction (stdout becomes session
context), so a wiki needs no CLAUDE.md import and no fixed clone path.
Claude Code caps each hook's context at 10,000 characters; the tests keep
each part under 9,000 bytes, with a long plugin path filled in. Every CR
in the file is dropped; the output is bytes, so no CRLF on Windows.

status: sync_status.main([]), how long ago each source was checked.

The same output as schema.sh and sync-status.sh before them, but for the
plugin path on Windows: Python's C:/... where bash's pwd gave /c/....
schema.sh is now a shim that runs this (docs/adr.md, 19: an old hooks.json
line keeps working). Read-only.

Environment (for tests only): WIKI_SCHEMA_ROOT replaces the plugin path
that is filled in.
"""

from __future__ import annotations

import os
import sys

# The plugin folder, forward slashes.
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
SCHEMA_PARTS = ("wiki-conventions", "wiki-layout")
USAGE = "wiki: usage: wiki.py hook session-start %s|status\n" % "|".join(SCHEMA_PARTS)


def schema(part: str, root: str) -> bytes:
    """schema/<part>.md of the plugin, as the hook prints it with root
    filled in."""
    with open(PLUGIN + "/schema/%s.md" % part, "rb") as f:
        body = f.read()
    head = "# Shared wiki schema: %s (loaded by the wiki plugin)\n\n" % part
    return head.encode() + body.replace(b"\r", b"").replace(
        b"${CLAUDE_PLUGIN_ROOT}", root.encode("utf-8", "surrogateescape"))


def main(argv: list[str]) -> int:
    if argv == ["status"]:
        import sync_status
        return sync_status.main([])
    if len(argv) != 1 or argv[0] not in SCHEMA_PARTS:
        sys.stderr.write(USAGE)
        return 2
    data = schema(argv[0], os.environ.get("WIKI_SCHEMA_ROOT") or PLUGIN)
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    return 0
