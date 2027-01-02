"""settings_json.py: a settings.json's permission rules, or the first error
that makes it invalid JSON, with its line; and its misspelt keys. Takes the
file's text and reads nothing itself.
"""

from __future__ import annotations

import difflib
import json
import re

# Settings keys a wiki's settings.json uses, at the top level and under
# "permissions". A key one or two letters off one of these is almost
# certainly a typo; an unknown key once made Claude Code ignore the whole
# file, deny rules included, without an error (2026-11-19). Keys far from
# all of these pass: Claude Code adds settings faster than a list could.
SETTINGS_KEYS = ("$schema", "permissions", "hooks", "env", "enabledPlugins", "extraKnownMarketplaces",
                 "model", "statusLine", "sandbox", "disableAllHooks", "outputStyle", "includeCoAuthoredBy",
                 "cleanupPeriodDays", "enableAllProjectMcpServers", "enabledMcpjsonServers",
                 "disabledMcpjsonServers")
PERMISSION_KEYS = ("allow", "deny", "ask", "defaultMode", "additionalDirectories",
                   "disableBypassPermissionsMode")


def settings_key_typos(text: str) -> list[tuple[str, str]]:
    """[(key path, the known key it is close to)] for keys of a settings
    file that look like misspellings; [] when text isn't a JSON object."""
    try:
        d: object = json.loads(text)
    except ValueError:
        return []
    if not isinstance(d, dict):
        return []
    found: list[tuple[str, str]] = []

    def scan(obj: dict[str, object], known: tuple[str, ...], where: str) -> None:
        for k in obj:
            if k in known:
                continue
            m = difflib.get_close_matches(k, known, n=1, cutoff=0.75)
            if m:
                found.append((where + k, m[0]))

    scan(d, SETTINGS_KEYS, "")
    if isinstance(d.get("permissions"), dict):
        scan(d["permissions"], PERMISSION_KEYS, "permissions.")
    return found


class _ParseState:
    """settings_rules' parser state: i, the 1-based position in the text;
    err, the first error ("" while none); last, the last string read."""

    __slots__ = ("err", "i", "last")

    def __init__(self) -> None:
        self.i = 1
        self.err = ""
        self.last = ""


def settings_rules(text: str) -> tuple[list[str], str | None]:  # noqa: C901, PLR0915  # docs/adr.md, 22
    """src_settings_rules' JSON parser, as is: (rules, None), or ([], error)
    for text that isn't valid JSON. Positions are 1-based, as in the awk."""
    s = text if text.endswith("\n") or not text else text + "\n"
    n = len(s)
    st = _ParseState()
    rules: list[str] = []

    def ch(j: int | None = None) -> str:
        j = st.i if j is None else j
        return s[j - 1] if 1 <= j <= n else ""

    def fail(m: str) -> bool:
        if not st.err:
            line = s[:max(st.i, 0)].count("\n") + 1
            st.err = f"{m} (line {line})"
        return False

    def ws() -> None:
        while st.i <= n and ch() in " \t\r\n":
            st.i += 1

    def string() -> bool:
        st.i += 1
        o: list[str] = []
        while st.i <= n:
            c = ch()
            if c == "\\":
                c = ch(st.i + 1)
                o.append(c if c in ("\\", '"', "/") else "\\" + c)
                st.i += 2
                continue
            if c == '"':
                st.i += 1
                st.last = "".join(o)
                return True
            if c == "\n":
                return fail("line break inside a string")
            o.append(c)
            st.i += 1
        return fail("unterminated string")

    lit = re.compile(r"true|false|null|-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?")

    def value(key: str) -> bool:
        ws()
        c = ch()
        if c == "{":
            return obj()
        if c == "[":
            return arr(key)
        if c == '"':
            return string()
        m = lit.match(s, st.i - 1) if st.i >= 1 else None
        if m:
            st.i += m.end() - m.start()
            return True
        return fail("unexpected end of file" if c == "" else f'unexpected "{c}"')

    def obj() -> bool:  # noqa: PLR0911  # docs/adr.md, 22
        st.i += 1
        ws()
        if ch() == "}":
            st.i += 1
            return True
        while True:
            ws()
            if ch() != '"':
                return fail("expected a quoted key")
            if not string():
                return False
            k = st.last
            ws()
            if ch() != ":":
                return fail(f'expected : after "{k}"')
            st.i += 1
            if not value(k):
                return False
            ws()
            c = ch()
            if c == ",":
                st.i += 1
                ws()
                if ch() == "}":
                    return fail("comma before }")
                continue
            if c == "}":
                st.i += 1
                return True
            return fail("unexpected end of file" if c == "" else "expected , or } (a missing comma?)")

    def arr(key: str) -> bool:
        st.i += 1
        ws()
        if ch() == "]":
            st.i += 1
            return True
        while True:
            ws()
            if ch() == '"' and key in ("allow", "deny", "ask"):
                if not string():
                    return False
                rules.append(key + "\t" + st.last)
            elif not value(""):
                return False
            ws()
            c = ch()
            if c == ",":
                st.i += 1
                ws()
                if ch() == "]":
                    return fail("comma before ]")
                continue
            if c == "]":
                st.i += 1
                return True
            return fail("unexpected end of file" if c == "" else "expected , or ] (a missing comma?)")

    ok = value("")
    ws()
    if ok and st.i <= n:
        fail("text after the end")
    if st.err:
        return [], st.err
    return rules, None
