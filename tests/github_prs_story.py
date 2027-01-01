"""Shared by the github-prs record's tests: its modules, and made-up pull
requests as GitHub's REST interface answers them (record.Reply)."""

import sys

from conftest import PLUGIN

sys.path.insert(0, str(PLUGIN / "sources" / "github-prs"))

import record
import record_change  # noqa: F401  (for the tests)
import record_view
from record import NoText, Version

HEAD, OID = "f" * 40, "a" * 40
TEAM = ["Dev1", "rev2", "gone-member", "helper[bot]"]
PATH = "core/upload/retry.py"


def user(login):
    return {"login": login, "id": 1, "type": "User"}


def bot(login, id=2):
    return {"login": login, "id": id, "type": "Bot"}


BOT = bot("lint-app[bot]")
# As GitHub's REST interface names Copilot's two accounts: the reviewer on
# lines and in reviews, and the coding agent.
COPILOT_ON_LINES, COPILOT_IN_REVIEWS = bot("Copilot", 175728472), bot("copilot-pull-request-reviewer[bot]", 175728472)
COPILOT_AGENT = bot("Copilot", 198982749)


def line_comment(who, body, line=42, start=None, oid=OID, review=None, subject="line"):
    """`review`: the id of the review it came with."""
    return {"user": who, "body": body, "original_commit_id": oid, "original_line": line, "original_start_line": start,
            "subject_type": subject, "pull_request_review_id": review}


def thread(*comments, path=PATH, side="RIGHT"):
    return [{**c, "path": path, "side": side} for c in comments]


def review(who, body="", state="COMMENTED", id=0):
    return {"id": id, "state": state, "body": body, "user": who}


def comment(who, body):
    return {"body": body, "user": who}


def _in_one_list(threads):
    """Thread 1's comments have the ids 100, 101 and on, thread 2's 200 and on."""
    return [{**c, "id": 100 * t + n, **({"in_reply_to_id": 100 * t} if n else {})}
            for t, comments in enumerate(threads, 1) for n, c in enumerate(comments)]


def pull(threads=(), reviews=(), comments=(), files=(), flags=None, branch="retry", base="main", **facts):
    node = {"number": 412, "title": "Retry the upload on a 503", "body": "", "user": user("dev1"),
            "merged_at": "2026-05-04T08:00:00Z", "base": {"ref": base}, "head": {"ref": branch, "sha": HEAD},
            "changed_files": len(files), **facts}
    return record.Reply(node, list(reviews), _in_one_list(threads), list(comments), list(files), flags or {})


def sides(old, new, path=PATH, oid=OID):
    return {Version(oid, path): old, Version(HEAD, path): new}


SAME = sides("same\n", "same\n")


def built(p, texts=SAME, team=TEAM):
    return record.build(p, texts, "acme/widgets", team)


def printed(p, texts=SAME, team=TEAM):
    return record_view.render(built(p, texts, team))


def said(*comments, **over):
    """The record's lines for a pull request with these general comments."""
    return printed(pull(comments=comments, **over)).splitlines()


GONE, UNREADABLE = NoText.GONE, NoText.UNREADABLE
