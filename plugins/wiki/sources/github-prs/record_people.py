"""record_people.py: who took part in a pull request, and the masking of who
they are. Pure functions; a sibling module of record.py.

A known login (a participant's or a team member's) becomes its role where a
text mentions it, links its GitHub pages, names a branch under it
(`<login>/fix`) or holds its noreply address. Every other e-mail address
becomes `<e-mail>`, and the name in a trailer such as `Reviewed-by:`
`<name>`. A login or name written plainly stays: it can't be told from a word.

In doubt, as with a matrix product (`@`) of an attribute with a short name,
a text is masked and a changed line of code is kept.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import reduce
from typing import Any, NamedTuple

AUTHOR, REVIEWER, OTHER, TEAM_MEMBER = "author", "reviewer", "other", "team-member"
GHOST = "ghost"
# REST names both of Copilot's accounts `Copilot`, the reviewer only on lines;
# by these ids each keeps the one name it has elsewhere.
_COPILOT = {175728472: "copilot-pull-request-reviewer[bot]", 198982749: "copilot-swe-agent[bot]"}

_LETTER = r"[^\W\d_]"
_COMMON_TLD = rf"(?:com|org|net|io|dev|example|invalid|test)(?!{_LETTER})"
# `git@host` is a remote, `pkg@1.2.3` a version, also with alpha, beta or rc.
_BEFORE_TLD = (r"(?<![\w.%+-])(?!git@)(?P<local>[\w.%+-]+(?:'[\w.%+-]+){0,2}(?:\[bot\])?)"
               r"@(?!v?[0-9]+\.(?:[0-9]|alpha|beta|rc))(?P<domain>(?:[\w-]+\.)+")
# Before a `(` only with a common ending: else it is a method call after a matrix product.
_EMAIL = rf"{_BEFORE_TLD}(?:{_COMMON_TLD}|{_LETTER}{{2,}}(?!{_LETTER}|\()))"
# In code the domain ends there, and a country's ending counts only for an
# address in quotes, `<>` or a mailto: attributes can have two letters too.
_EMAIL_IN_CODE = rf"{_BEFORE_TLD}(?:{_COMMON_TLD}|(?P<country>(?-i:[a-z]{{2}}))))(?![\w(\[-]|\.\w)"
_OPENS, _CLOSES = ("<", '"', "'", "`", "mailto:"), (">", '"', "'", "`")
# Bots write these after an `@` so as not to notify anyone.
_ZERO_WIDTH = r"[\u200b-\u200d\u2060\ufeff]*"
_MENTION = re.compile(rf"(?<![A-Za-z0-9])@{_ZERO_WIDTH}([A-Za-z0-9]+(?:[-_]+[A-Za-z0-9]+)*)")
# What a login follows in an address.
_SITES = r"github\.com/(?:apps/|orgs/[\w.-]+/people/)?|github\.com:|[?&]author="
_NOREPLY = "users.noreply.github.com"
# A trailer's name: up to its `<address>`, or the rest of its line. Where the
# word before `-by:` isn't one of git's, only what looks like a name.
_SIGNED = r"(?:co-authored|signed-off|reviewed|acked|tested)-by:[ \t]*"
_OTHER_BY = r"[\w-]{1,40}-by:[ \t]*"
_NAME_WORD = rf"(?-i:[^\W\d_a-z](?:{_LETTER}|[.'-])*)"
_TRAILERS = tuple(re.compile(p, re.IGNORECASE | re.MULTILINE) for p in (
    rf"({_SIGNED})[^<\n]{{0,199}}[^<\s](?=[ \t]*<)",
    rf"^([\W_]{{0,20}}{_SIGNED})[^<\s][^<\n]*$"))
_OTHER_TRAILERS = tuple(re.compile(p, re.IGNORECASE | re.MULTILINE) for p in (
    rf"((?<![\w-]){_OTHER_BY})[^<\n]{{0,199}}[^<\s](?=[ \t]*<[^<>\s]{{1,100}}@)",
    rf"^([\W_]{{0,20}}{_OTHER_BY}){_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{0,4}}[ \t]*$"))


def other_mentions_masked(text: str) -> str:
    """Every @mention but the author's and a team member's role as `@other`;
    `@Override` goes too, as it may be a login."""
    return _MENTION.sub(lambda m: m[0] if m[1] in (AUTHOR, TEAM_MEMBER) else f"@{OTHER}", text)


class Account(NamedTuple):
    name: str  # in lower case, without a [bot] at the end
    bot: bool


def named(login: str, bot: bool) -> Account:
    name = login.casefold()
    return Account(name.removesuffix("[bot]"), bot or name.endswith("[bot]"))


def account(author: Mapping[str, Any] | None) -> Account | None:
    """None: a deleted account, which GitHub also names `ghost`."""
    if not author or author["login"].casefold() == GHOST:
        return None
    return named(_COPILOT.get(author["id"], author["login"]), author["type"] == "Bot")


def is_bot(author: Mapping[str, Any] | None) -> bool:
    who = account(author)
    return who is not None and who.bot


def on_team(author: Mapping[str, Any] | None, team: Iterable[str]) -> bool:
    """Whether a pull request's or comment's `author` is in the team list,
    where a bot is `name[bot]` (GitHub leaves the ending out of some logins)."""
    return account(author) in {named(t, bot=False) for t in team}


@dataclass(frozen=True)
class People:
    roles: dict[Account, str]
    team: frozenset[Account]
    masks: dict[str, str]  # {a login in lower case: what an @mention of it becomes}

    def label(self, author: Mapping[str, Any] | None) -> str:
        who = account(author)
        if who is None:
            return GHOST
        return ", ".join([self.roles[who], *["bot"] * who.bot, *["team"] * (who in self.team)])

    def _role(self, m: re.Match[str]) -> str:
        """What stands for the address, link, mention or branch folder found."""
        found = m.groupdict()
        if found.get("country") and not (m.string.endswith(_OPENS, 0, m.start())
                                         or m.string.startswith(_CLOSES, m.end())):
            return m[0]
        if found["local"]:
            login = found["local"].rpartition("+")[2].lower()
            known = found["domain"].lower() == _NOREPLY and login in self.masks
            return f"@{self.masks[login]}" if known else "<e-mail>"
        login = next(filter(None, map(found.get, ("linked", "pages", "mentioned", "folder"))), "")
        return f"{found.get('site') or ''}@{self.masks[login.lower()]}"

    def masker(self, repo: str, *, code: bool = False) -> Callable[[str], str]:
        """`repo`'s own links stay, whoever owns it. In `code` a login before
        a `/` stays too: it is likelier a folder than a branch's."""
        patterns = [_EMAIL_IN_CODE if code else _EMAIL]
        trailers = _TRAILERS if code else _TRAILERS + _OTHER_TRAILERS
        if self.masks:
            logins = _either(self.masks)
            # The end of a login: not inside a longer one, but before `_` or `-` as punctuation.
            end = r"(?![A-Za-z0-9]|[-_]+[A-Za-z0-9])"
            elsewhere = rf"(?!{re.escape(repo)}(?![\w-]|\.(?!git\b)\w))"
            patterns += [rf"(?P<site>{_SITES}){elsewhere}(?P<linked>(?a:{logins})){end}",
                         rf"(?<![\w.-])(?<!{re.escape(repo.partition('/')[0])}/)(?P<pages>(?a:{logins}))(?=\.github\.io)",
                         rf"(?<![A-Za-z0-9])@{_ZERO_WIDTH}(?P<mentioned>(?a:{logins})){end}"]
            if not code:
                # `<login>/<name>#<n>` is an issue of another repository, no branch.
                patterns.append(rf"(?<![\w@.-]){elsewhere}(?P<folder>(?a:{logins}))(?=/(?![\w.-]+#[0-9]))")
        personal = re.compile("|".join(patterns), re.IGNORECASE)

        def mask(text: str) -> str:
            unnamed = reduce(lambda t, trailer: trailer.sub(r"\1<name>", t), trailers, text)
            return personal.sub(self._role, unnamed)

        return mask

    def mask_branch(self, name: str) -> str:
        """A branch name often holds a login without an `@`. One that a number
        follows is left: `abc-12` is a ticket, also where a login is `abc`."""
        if not self.masks:
            return name
        return re.sub(rf"(?<![A-Za-z0-9])(?a:{_either(self.masks)})(?![A-Za-z0-9]|-[0-9])", "@", name, flags=re.IGNORECASE)


def _either(logins: Iterable[str]) -> str:
    return "|".join(re.escape(n) for n in sorted(logins, key=len, reverse=True))


def masks_of(masks: Mapping[Account, str]) -> dict[str, str]:
    """{a login in lower case: its mask}: a bot's with and without its
    ending, a person's before a bot's of the same name."""
    bots = {who.name: mask for who, mask in masks.items() if who.bot}
    persons = {who.name: mask for who, mask in masks.items() if not who.bot}
    return bots | {f"{name}[bot]": mask for name, mask in bots.items()} | persons
