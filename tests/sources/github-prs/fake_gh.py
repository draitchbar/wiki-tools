"""Stand-in for the gh CLI in tests/test_github_prs_process.py, first on its
PATH through a launcher (a shell script, or gh.cmd on Windows). Never touches
GitHub; every name in it is made up.

Every call is a JSON file of its own in the folder $FAKE_GH_LOG, named so that
they sort by time (calls may overlap, and on Windows two processes appending
to one file can overwrite each other): {"args", "input"
(stdin's JSON with `--input -`, else null), "env" (the host, repository and
token variables, and the switches, that reached it)}.
$FAKE_GH_MODE:
  ok      both --help texts show the options used, `auth token` one for dev1 on
          github.com, a GET the canned reply to its path, the flags' query one
          thread's
  help    api --help no longer shows --include
  errors  a GET answers 403, exit 1
  unattached  as errors for a repository's paths, as a cloud session's proxy
          says it; `user` answers
"""

import base64
import json
import os
import sys
import time
from pathlib import Path

NAMES = ("GH_HOST", "GH_REPO", "GH_TOKEN", "GITHUB_TOKEN", "GH_PROMPT_DISABLED", "GH_NO_UPDATE_NOTIFIER", "NO_COLOR")
DEV = {"login": "dev1", "id": 1, "type": "User"}
REPO = "repos/acme/widgets"
FILE = "kode/bl%C3%A5%20%7Bowner%7D%20%26%20100%25.py"  # kode/blå {owner} & 100%.py
PULL = {"number": 412, "title": "Retry the upload, også ved 503", "body": "", "merged_at": "2026-05-04T08:00:00Z",
        "updated_at": "2026-05-05T08:00:00Z", "base": {"ref": "main"}, "head": {"ref": "retry", "sha": "f" * 40},
        "user": DEV, "changed_files": 1}
LINE_COMMENT = {"id": 7, "user": DEV, "body": "Limit it.", "path": "kode/blå {owner} & 100%.py", "side": "RIGHT",
                "original_commit_id": "a" * 40, "pull_request_review_id": None, "original_line": 1}
REPLIES = {
    "user": DEV,
    REPO: {"private": True, "default_branch": "main", "permissions": {"push": False}}, f"{REPO}/contents": [],
    f"{REPO}/pulls": [PULL], f"{REPO}/pulls/412": PULL, f"{REPO}/pulls/412/reviews": [],
    f"{REPO}/pulls/412/comments": [LINE_COMMENT], f"{REPO}/pulls/412/files": [{"filename": "a.py"}],
    f"{REPO}/issues/412/comments": []}
THREADS = [{"isResolved": True, "isOutdated": False, "comments": {"nodes": [{"fullDatabaseId": "7"}]}}]

args, mode = sys.argv[1:], os.environ["FAKE_GH_MODE"]
body = json.loads(sys.stdin.buffer.read()) if args[-2:] == ["--input", "-"] else None
entry = json.dumps({"args": args, "input": body, "env": {n: os.environ[n] for n in NAMES if n in os.environ}})
Path(os.environ["FAKE_GH_LOG"], f"{time.time_ns():020}-{os.getpid()}.json").write_text(entry, encoding="utf-8")


def fail(message):
    sys.stderr.write(message + "\n")
    sys.exit(1)


def answer(reply, status="200 OK"):
    """As gh prints it with --include."""
    sys.stdout.buffer.write(f"HTTP/2.0 {status}\nContent-Type: application/json\r\n\r\n{json.dumps(reply)}".encode())


if args == ["api", "--help"]:
    print("USAGE\n  gh api <endpoint> [flags]\n\nFLAGS\n      --hostname string\n  -H, --header key:value\n"
          "      --input file\n  -X, --method string\n  -f, --raw-field key=value")
    if mode != "help":
        print("  -i, --include")
elif args == ["auth", "token", "--help"]:
    print("USAGE\n  gh auth token [flags]\n\nFLAGS\n  -h, --hostname string   The hostname\n  -u, --user string       The account")
elif args[:5] == ["auth", "token", "--hostname", "github.com", "-u"]:
    if args[5] != "dev1":
        fail("no oauth token found for github.com account " + args[5])
    print("fake-token-dev1")
elif args[:2] == ["api", "graphql"]:
    print(json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": THREADS}}}}}))
elif args[:3] != ["api", "--method", "GET"]:
    fail("fake gh: an unknown call")
elif mode == "errors":
    answer({"message": "Resource not accessible"}, "403 Forbidden")
    fail("gh: Resource not accessible (HTTP 403)")
elif mode == "unattached" and args[8] != "user":
    answer({"message": "GitHub access to this repository is not enabled for this session."}, "403 Forbidden")
    fail("gh: GitHub access to this repository is not enabled for this session. (HTTP 403)")
elif args[8] == f"{REPO}/contents/{FILE}":
    text = {"ref=" + "a" * 40: "while True:\n", "ref=" + "f" * 40: "while early:\n"}[args[10]]
    answer({"type": "file", "encoding": "base64", "content": base64.b64encode(text.encode()).decode()})
elif args[8] in REPLIES:
    answer(REPLIES[args[8]])
else:
    fail("fake gh: an unknown path")
