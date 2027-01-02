# The record of a calibration run

What `calibrate.py` adds to the rubric (`docs/dev/review-rubric.md`), so that a script can score the answer. Where the two differ, this page wins.

- Answer H2 and H3 for code too: there is no refactoring review here.
- Number the findings F1, F2, and give each its question's id.
- End with the record line, the last line of your answer.

## A local run

Said at the top if this is one. There is no title, description or comment:
- Leave out B4. For T2 and H4, a reason in a commit message counts as one in the description.
- Write no reviewer guide, and leave `blast` and `risk` out of the record. Number the findings L1, L2.

## The record line

One line with single spaces and the keys in this order. No free text goes in it.

```
<!-- review-record v=1 head=1a2b3c4 rubric=5d6e7f8 yes=T2,S1 blast=one-source risk=low findings=F1:T2:open:tests/test_x.py,F2:S1:declined:scripts/y.sh -->
```

A local run's:

```
<!-- review-record v=1 head=0f9e8d7 rubric=5d6e7f8 yes=S2 findings=L1:S2:open:scripts/y.sh -->
```

| Key | Value |
|---|---|
| `head` | the commit you judged, 7 to 40 hex digits |
| `rubric` | the rubric's blob hash, as given to you |
| `yes` | the ids answered yes, each once, joined by commas, or `none`. Include G1, a yes the limit left out, and every question with a finding |
| `blast`, `risk` | the guide's, with a hyphen for a space: `none`, `contributors`, `one-source`, `all-wikis`, `guard` or `irreversible`; `low`, `medium` or `high` |
| `findings` | `<number>:<id>:<state>:<place>` for each finding, joined by commas, or `none`. In a first run every state is `open` |

The place is a path in the repo without a line number, or `pr` for the title or description.
