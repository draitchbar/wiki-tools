"""Shared by the github-prs record's tests: its modules, and made-up
`pullRequest` objects as the PULL query answers them."""

import sys

from conftest import PLUGIN

sys.path.insert(0, str(PLUGIN / "sources" / "github-prs"))

import record
import record_change  # noqa: F401  (for the tests)
import record_view

HEAD, OID = "f" * 40, "a" * 40
CUTOFF = "2026-06-01"
BEFORE, AFTER = "2026-05-02T10:00:00Z", "2026-06-01T00:00:00Z"
TEAM = ["Dev1", "rev2", "gone-member", "helper[bot]"]
PATH = "core/upload/retry.py"
BOT = {"login": "lint-app", "__typename": "Bot"}


def user(login):
    return {"login": login, "__typename": "User"}


def nodes(items, total=None):
    return {"totalCount": len(items) if total is None else total, "nodes": list(items),
            "pageInfo": {"hasNextPage": False, "endCursor": None}}


def line_comment(who, body, line=42, start=None, at=BEFORE, edited=None, oid=OID, state="COMMENTED"):
    return {"body": body, "publishedAt": at, "lastEditedAt": edited, "originalCommit": oid and {"oid": oid},
            "originalLine": line, "originalStartLine": start,
            "pullRequestReview": state and {"state": state}, "author": who}


def thread(*comments, path=PATH, total=None, **facts):
    return {"isResolved": False, "isOutdated": False, "resolutionReason": None, "path": path, "diffSide": "RIGHT",
            "resolvedBy": None, "comments": nodes(comments, total), **facts}


def review(who, body="", state="COMMENTED", at=BEFORE, edited=None):
    return {"state": state, "body": body, "submittedAt": at, "lastEditedAt": edited, "author": who}


def comment(who, body, at=BEFORE, edited=None):
    return {"body": body, "createdAt": at, "lastEditedAt": edited, "author": who}


def pull(**over):
    return {"number": 412, "title": "Retry the upload on a 503", "body": "", "lastEditedAt": None,
            "mergedAt": "2026-05-04T08:00:00Z", "baseRefName": "main", "headRefName": "retry", "headRefOid": HEAD,
            "author": user("dev1"), "closingIssuesReferences": nodes([]), "files": nodes([]),
            "reviews": nodes([]), "comments": nodes([]), "reviewThreads": nodes([]), **over}


def blob(text, truncated=False):
    return {"text": text, "isTruncated": truncated}


def sides(old, new, path=PATH, oid=OID):
    return {f"{oid}:{path}": old, f"{HEAD}:{path}": new}


SAME = sides(blob("same\n"), blob("same\n"))


def built(p, blobs=SAME, cutoff=CUTOFF, team=TEAM):
    return record.build(p, blobs, "acme/widgets", team, cutoff)


def printed(p, blobs=SAME, cutoff=CUTOFF, team=TEAM):
    return record_view.render(built(p, blobs, cutoff, team))


def said(*comments, **over):
    """The record's lines for a pull request with these general comments."""
    return printed(pull(comments=nodes(comments), **over)).splitlines()
