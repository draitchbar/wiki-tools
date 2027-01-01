"""Stand-in for ocrmypdf in the ocr tests (tests/scripts/ingest/test_ocr.py), so tests
never run a real one. test_ocr.py puts an `ocrmypdf` launcher for it first
on PATH (a shell script, or ocrmypdf.cmd on Windows) that runs it with the
test's Python.

  ocrmypdf --quiet -l <langs> --skip-text --sidecar <sidecar> <in> <out>

Writes the sidecar: `langs=<langs>`, then `argv=<the arguments as JSON>`,
then `in=<the input's text>`; writes `ocr output` to <out>; nothing on
stdout. With $FAKE_OCR_LOG set, first writes the arguments there as JSON.
Exits $FAKE_OCR_EXIT (default 0); a non-zero exit writes nothing else.
"""

import json
import os
import sys

args = sys.argv[1:]
langs = side = None
pos = []
i = 0
while i < len(args):
    if args[i] == "-l":
        langs = args[i + 1]
        i += 2
    elif args[i] == "--sidecar":
        side = args[i + 1]
        i += 2
    elif args[i].startswith("-"):
        i += 1
    else:
        pos.append(args[i])
        i += 1
if os.environ.get("FAKE_OCR_LOG"):
    with open(os.environ["FAKE_OCR_LOG"], "w", encoding="utf-8") as fh:
        json.dump(args, fh)
rc = int(os.environ.get("FAKE_OCR_EXIT", "0"))
if rc:
    sys.stderr.write("fake ocrmypdf: failing as asked\n")
    sys.exit(rc)
with open(pos[0], "rb") as fh:
    text = fh.read().decode("utf-8")
with open(side, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("langs=%s\nargv=%s\nin=%s\n" % (langs, json.dumps(args, ensure_ascii=True), text))
with open(pos[1], "wb") as fh:
    fh.write(b"ocr output\n")
