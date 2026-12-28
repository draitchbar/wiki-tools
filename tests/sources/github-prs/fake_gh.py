"""Stand-in for the gh CLI in tests/test_github_prs_process.py, first on its
PATH through a launcher (a shell script, or gh.cmd on Windows). Never touches
GitHub; every name in it is made up.

Every call is appended to $FAKE_GH_LOG as one JSON line: {"args", "input"
(stdin's JSON with `--input -`, else null), "env" (the host, repository and
token variables, and the switches, that reached it)}. $FAKE_GH_MODE:
  ok      both --help texts show the options used, `auth token` one for dev1 on
          github.com, a GraphQL call the canned reply to its query
  help    api --help no longer shows --input
  errors  a GraphQL call answers with `errors`, exit 0
"""

import json
import os
import sys

NAMES = ("GH_HOST", "GH_REPO", "GH_TOKEN", "GITHUB_TOKEN", "GH_PROMPT_DISABLED", "GH_NO_UPDATE_NOTIFIER", "NO_COLOR")
DEV = {"login": "dev1", "__typename": "User"}
NONE = {"totalCount": 0, "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}
REPO = {"isPrivate": True, "viewerPermission": "READ", "defaultBranchRef": {"name": "main"}}
LISTED = {"number": 412, "title": "Retry the upload, også ved 503", "mergedAt": "2026-05-04T08:00:00Z",
          "updatedAt": "2026-05-05T08:00:00Z", "author": DEV}
PULL = {"number": 412, "title": LISTED["title"], "body": "", "lastEditedAt": None, "mergedAt": LISTED["mergedAt"],
        "baseRefName": "main", "headRefName": "retry", "headRefOid": "f" * 40, "author": DEV,
        "closingIssuesReferences": NONE, "files": NONE, "reviews": NONE, "comments": NONE, "reviewThreads": NONE}

args, mode = sys.argv[1:], os.environ["FAKE_GH_MODE"]
body = json.loads(sys.stdin.buffer.read()) if args[-2:] == ["--input", "-"] else None
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": args, "input": body, "env": {n: os.environ[n] for n in NAMES if n in os.environ}}) + "\n")


def fail(message):
    sys.stderr.write(message + "\n")
    sys.exit(1)


def answer(query):
    if "viewerPermission" in query:
        return REPO
    if "pullRequests(" in query:
        return {"pullRequests": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [LISTED]}}
    if "pullRequest(" in query:
        return {"pullRequest": PULL}
    return fail("fake gh: an unknown query")


if args == ["api", "--help"]:
    print("USAGE\n  gh api <endpoint> [flags]\n\nFLAGS\n      --hostname string   The GitHub hostname")
    if mode != "help":
        print('      --input file        The file to use as body (use "-" to read from standard input)')
elif args == ["auth", "token", "--help"]:
    print("USAGE\n  gh auth token [flags]\n\nFLAGS\n  -h, --hostname string   The hostname\n  -u, --user string       The account")
elif args[:5] == ["auth", "token", "--hostname", "github.com", "-u"]:
    if args[5] != "dev1":
        fail("no oauth token found for github.com account " + args[5])
    print("fake-token-dev1")
elif args[:2] == ["api", "graphql"] and mode == "errors":
    print(json.dumps({"data": None, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible"}]}))
elif args[:2] == ["api", "graphql"]:
    print(json.dumps({"data": {"repository": answer(body["query"])}}))
else:
    fail("fake gh: an unknown call")
