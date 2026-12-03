"""The allow-list behind capture.sh's mode `allow-list`: which reads of a
real connector a live run may make (docs/plans/copilot-readers.md,
section 4, S8: every call denied except reads named in advance).
setup.sh copies it beside the capture hook as spike-allow-list.py.

    python allow-list.py <list file>      (the hook input on stdin)

Prints ALLOW, or DENY:<reason>. The list file holds one rule per line,
`<field> <regex>`; blank lines and lines starting with # are skipped. A
call is allowed only when, for every field the file names, the input's
`tool_input` (or Copilot's `toolArgs`) has that field, and each of its
values (a string, a list of strings, or a JSON string holding either)
fully matches one of that field's regexes and holds no `..` and no
`%2e` (any case; a server may decode it into a dot). Fields the
file doesn't name aren't checked. Standard library only.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any


def values(v: Any) -> list[Any]:
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return [v]
    return v if isinstance(v, list) else [v]


def dotted(v: str) -> bool:
    """`..`, or a percent-encoded dot (`%2e`, any case), which a server
    may decode into one."""
    return ".." in v or "%2e" in v.lower()


def check(rules: dict[str, list[str]], event: Any) -> str:
    args = event.get("tool_input", event.get("toolArgs")) if isinstance(event, dict) else None
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return "DENY:arguments are a non-JSON string"
    if not isinstance(args, dict) or not rules:
        return "DENY:no arguments object, or an empty list file"
    for field, patterns in rules.items():
        if field not in args:
            return "DENY:no field %s" % field
        found = values(args[field])
        if not found:
            return "DENY:field %s is empty" % field
        for v in found:
            if not isinstance(v, str) or dotted(v) or not any(re.fullmatch(p, v) for p in patterns):
                return "DENY:field %s outside the allow-list" % field
    return "ALLOW"


def main() -> int:
    rules: dict[str, list[str]] = {}
    with open(sys.argv[1], encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                field, _, pattern = line.partition(" ")
                rules.setdefault(field, []).append(pattern.strip())
    try:
        event = json.loads(sys.stdin.read())
    except ValueError:
        print("DENY:unparsable hook input")
        return 0
    print(check(rules, event))
    return 0


if __name__ == "__main__":
    sys.exit(main())
