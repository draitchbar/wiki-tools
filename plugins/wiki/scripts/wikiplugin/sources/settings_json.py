"""settings_json.py: a settings.json's permission rules, or the first error
that makes it invalid JSON, with its line; and its misspelt keys. Takes the
file's text and reads nothing itself.
"""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Callable
from functools import partial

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
# A list under one of these keys, at any depth, holds permission rules.
RULE_KEYS = ("allow", "deny", "ask")
_LITERAL = re.compile(r"true|false|null|-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?")
# The surrogates surrogateescape can't encode. U+DC80-DCFF are the file's own
# bytes that aren't UTF-8.
_UNPRINTABLE = re.compile("[\ud800-\udc7f\udd00-\udfff]")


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


class _RulesParser:
    """A recursive descent over a settings text. A method that reads a part
    starts at its first character and ends just after it, or records the
    error and returns False (_string: None), which stops its callers."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._pos = 0
        self.rules: list[str] = []
        self.error: str | None = None

    def read(self) -> bool:
        """The whole text: one value, then nothing but space."""
        if not self._value(""):
            return False
        self._skip_space()
        return self._pos >= len(self._text) or self._fail("text after the end")

    def _char(self) -> str:
        """The character at the position, "" at the end of the text."""
        return self._text[self._pos:self._pos + 1]

    def _skip_space(self) -> None:
        while self._char() in (" ", "\t", "\r", "\n"):
            self._pos += 1

    def _fail(self, message: str) -> bool:
        # A final line break starts no line: the end of the file is on the last one.
        line = self._text.count("\n", 0, min(self._pos, len(self._text) - 1)) + 1
        self.error = f"{message} (line {line})"
        return False

    def _value(self, key: str) -> bool:
        """Any value; key is its key in an object, "" elsewhere."""
        self._skip_space()
        c = self._char()
        if c == "{":
            return self._items("}", self._member)
        if c == "[":
            return self._items("]", partial(self._element, key))
        if c == '"':
            return self._string() is not None
        literal = _LITERAL.match(self._text, self._pos)
        if literal:
            self._pos = literal.end()
            return True
        return self._fail(f'unexpected "{c}"' if c else "unexpected end of file")

    def _items(self, close: str, read_item: Callable[[], bool]) -> bool:
        """An object or a list, from its opening bracket to close."""
        self._pos += 1
        self._skip_space()
        if self._char() == close:
            self._pos += 1
            return True
        while read_item():
            self._skip_space()
            c = self._char()
            if c == close:
                self._pos += 1
                return True
            if c != ",":
                return self._fail(f"expected , or {close} (a missing comma?)" if c else "unexpected end of file")
            self._pos += 1
            self._skip_space()
            if self._char() == close:
                return self._fail(f"comma before {close}")
        return False

    def _member(self) -> bool:
        if self._char() != '"':
            return self._fail("expected a quoted key")
        key = self._string()
        if key is None:
            return False
        self._skip_space()
        if self._char() != ":":
            return self._fail(f'expected : after "{key}"')
        self._pos += 1
        return self._value(key)

    def _element(self, list_key: str) -> bool:
        if self._char() != '"' or list_key not in RULE_KEYS:
            return self._value("")
        rule = self._string()
        if rule is None:
            return False
        self.rules.append(f"{list_key}\t{rule}")
        return True

    def _string(self) -> str | None:
        """A string's text, decoded; a lone surrogate that can't be printed stays an escape."""
        try:
            value, self._pos = json.JSONDecoder().raw_decode(self._text, self._pos)
        except json.JSONDecodeError as e:
            self._pos = e.pos
            c = self._char()
            if c == '"':
                self._fail("unterminated string")
            elif c in ("\r", "\n"):
                self._fail("line break inside a string")
            else:
                self._fail("control character inside a string" if c < " " else "invalid escape in a string")
            return None
        return _UNPRINTABLE.sub(lambda m: f"\\u{ord(m[0]):04x}", str(value))


def settings_rules(text: str) -> tuple[list[str], str | None]:
    """(rules, None), each rule as "<key>\\t<rule>" in the file's order, or
    ([], the first error with its line). What JSON refuses is an error, NaN
    and Infinity included."""
    parser = _RulesParser(text)
    return (parser.rules, None) if parser.read() else ([], parser.error)
