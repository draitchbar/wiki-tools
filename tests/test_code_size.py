"""Module size (docs/adr.md, 22): every tracked .py under plugins/ and
scripts/ is at most LIMIT lines. A module over it that predates the limit
has a ceiling in CEILINGS; it fails when over its ceiling, more than SLACK
lines under it (the ceiling follows the file down), or back at or under
LIMIT while still listed. A pull request raises a ceiling only when it says
why. Lines are counted as `wc -l` does: the number of newlines."""

import subprocess

import pytest

from conftest import TESTS

REPO = TESTS.parent
LIMIT = 600
SLACK = 20
CEILINGS = {
    # One file by design (docs/adr.md, 3 and 16): the ceiling shows growth.
    # Raised from 2631 by J1 (copilot-readers): mcp: items in add_reader and the source denies;
    # an unreadable new reader_deny form breaks the wiki; a newer reader item's tools refused.
    # Raised from 2655 by J2 (copilot-readers): Copilot's exact MCP names (Sources.copilot,
    # copilot_names, decide once per canonical name); then to 2710 by its review fixes: a newer-form
    # item's Copilot name refused (copilot_unread), "github" in any server split, the called name in a reason.
    # Then to 2720 by the integration review's fixes: an opened Copilot name checked as every tool the reader
    # items name under it (copilot_open), an unread tool refused only where Claude refuses it.
    # Then to 2721 by issue #217: Copilot's saved approvals and session-loaded files protected.
    # Raised from 2721 by W1 (onenote-source): reader_inputs, the string inputs of bound MCP reader tools
    # checked against protected paths and source roots (Sources.bound, with paired cloud names).
    # Raised from 2757 by Copilot's read tools of workiq, its connector and browser-use, passed unbound
    # as Claude's (copilot_read), from a live denial.
    # Raised from 2782 by W1 (google-mcp): that list moved to the data file sources/copilot-reads.md, read
    # per row, fail closed (copilot_reads, Context.copilot_reads; the row pattern in contract.py), and reader_inputs checks its tools too.
    # Then by R1 (copilot-readers step K2). The call form takes `^ \ { }` and a bare `--`.
    # A text ending in a backslash is refused. save's paths may hold ^.
    # A run call's refused argument names the form to use (text_form). The hint comes from the
    # type's contract (form_hint, shared with chained_message).
    # Then by K2's review: a text holding a backslash may hold no colon but a leading
    # drive's or one written [:]. Git Bash reads the backslash as a slash and turns such a colon
    # into a semicolon (a path list). Three lines of rule, two in the grammar's comment.
    # Together with W1's, 2840.
    # Lowered by #311: Copilot's MCP names moved to guard_copilot.py (docs/adr.md, 22);
    # then up 21 by its opt-out (known_tool's DENIED, other-spelling, github and dash rules, decide's
    # short cut), still under 2840; then up 19 by its O1 (#311): Sources.servers and unbound_for_copilot,
    # filled in add_reader and add_tool_names, copilot_bound, Context.read_servers.
    # Then up 1 by its review fixes (known servers from every mcp: item and broken rows; an unreadable
    # copilot-reads.md refuses every unopened dashed name).
    # Then up 29, past 2840, by #311: settings denies: Sources.add_settings reads the wiki's
    # .claude/settings.json and settings.local.json permissions.deny as source denies, a file it can't use
    # breaks the wiki (set_broken names a settings file and its fix); the guard's own JSON read (ADR 22).
    # Then up 18 by its review (#311: settings denies): a settings rule's glued * has no right boundary,
    # as in Claude; MCP only as a whole rule (_SETTINGS_MCP); a broken file's valid lines still hold;
    # NaN and a lone surrogate break the file; then up 1: the glued check reads whitespace as deny_pattern does.
    # Then up 1 by #322: form_hint names the call form's regex swaps (merged beside #311, each under alone).
    # Then up 1 by #311: copilot-allows refused from a tool call by name (_NOT_CALLABLE).
    "plugins/wiki/scripts/guard.py": 2868,
    # Raised from 1293 by the one main (run_main, Die, home, cache_dir); split in phase 4.
    # Raised from 1325 by C3 (copilot-readers): at_file ('@<file>' arguments), the
    # recommended_tools rules and settings_check's third list, the legacy helper shape.
    # Lowered to 1406 by the cloud setting's review: cloud_missing moved to readers.py.
    # Raised from 1406 by W1 (google-mcp): copilot_reads, the data file's rows and problems for wiki-check.
    # Then lowered by 36 by step K (k2-retire): instance-fields, the bash bridge's only command, gone.
    # Raised from 1402 by issue #260: a reader_allow cache item not among the contract's
    # recommended_tools rules refused, naming them; the reader_allow checks split out (_allow_errors).
    "plugins/wiki/scripts/sourcelib.py": 1416,
    # Raised from 1005 by issue #123 (fewer git calls per save): MERGE_HEAD and FETCH_HEAD read
    # as files, the config's status with the diffs only when it lists the file, one config list;
    # then to 1025 by its review: the start call's lines checked exactly (fail closed).
    # Then to 1028 by issue #216: a gh 404 on the protection check also hints at gh's account.
    # Lowered to 1023 by the cloud setting: CONFIG and clean_env moved to wiki_settings.py.
    # Raised to 1050 by issue #288: the look: line names the folder the guard runs (look_folder).
    # Raised to 1072 by issue #168: parse_raw, printable and is_control, shared with sync_status and save_merge;
    # origin/<base> tracked before the merge, so a save that stops after it leaves no false `unsaved:` line.
    # Raised to 1094 by issue #168: the merge's rule-shaped resolution and the refusal's commit lines
    # are called from here (save_merge.py); Conflict's resolved files and _report_conflict.
    "plugins/wiki/scripts/save.py": 1094,
    # Raised from 711 by J3 (copilot-readers): sources select (op_select, the instance
    # preamble shared with show). Raised from 738 by J3's review: select refuses
    # what cloud_blocked blocks, before any reader call. Raised from 741 by issue #248
    # (codebase step K): availability of an access: filesystem instance, a root here
    # (here, no_reader), and show's and select's refusal with its fix line.
    # Raised from 767 by compact-sources-show: `sources contract --section` (keeping a file's missing
    # final newline) and `show`'s contract index (#228).
    "plugins/wiki/scripts/sources.py": 788,
    # Raised from 634 by the cloud setting (check 5c, wiki_settings.report): a check step is one
    # call in Check.run; moving another check out to make room reads worse.
    # Raised from 642 by W1 (google-mcp): check 6b, a broken row of sources/copilot-reads.md (WARN).
    # Then by 4 for step K (k2-retire): a local .sh wrapper that sources the removed bash
    # library is a FAIL with its fix, in the local-types loop that already reads them.
    # Then by 13 for K4 (copilot-readers step K): INFO for a filesystem source with no root
    # on this machine (sources.here, as `sources` says it; not where cloud sessions are off) and
    # for a local .sh type's call form (only its own Bash rule, anchored).
    # Then by 11 for issue #289: INFO when .gitattributes lacks `* text=auto eol=lf`.
    # Then by 6 for #311: O1, INFO for an access: tools source not bound for Copilot.
    # Then by 3 for #311: Copilot's saved approvals (copilot_allows.report, check 5d).
    "plugins/wiki/scripts/wiki_check.py": 684,
}


def modules():
    out = subprocess.run(["git", "ls-files", "-z", "--", "plugins/*.py", "scripts/*.py"],
                         cwd=REPO, capture_output=True, check=True).stdout
    return sorted(n for n in out.decode("utf-8").split("\0") if n)


def lines(name):
    return (REPO / name).read_bytes().count(b"\n")


def problems(sizes, ceilings):
    """What breaks the limits, given {module: lines} and {module: ceiling}."""
    bad = []
    for name, n in sorted(sizes.items()):
        top = ceilings.get(name)
        if top is None:
            if n > LIMIT:
                bad.append("%s: %d lines, over %d (split it by responsibility)" % (name, n, LIMIT))
        elif n <= LIMIT:
            bad.append("%s: %d lines, at or under %d: remove its ceiling" % (name, n, LIMIT))
        elif n > top:
            bad.append("%s: %d lines, over its ceiling %d" % (name, n, top))
        elif n < top - SLACK:
            bad.append("%s: %d lines, more than %d under its ceiling %d: lower it" % (name, n, SLACK, top))
    bad.extend("%s: has a ceiling but no file" % name for name in sorted(set(ceilings) - set(sizes)))
    return bad


@pytest.mark.checks("code-size/modules-within-limits")
def test_modules_within_limits():
    bad = problems({name: lines(name) for name in modules()}, CEILINGS)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("code-size/scan-finds-modules")
def test_scan_finds_modules():
    # Guards the scan itself: a pathspec that stopped matching would pass
    # the test above with nothing checked.
    found = modules()
    assert len(found) > 10, found
    assert set(CEILINGS) <= set(found)


@pytest.mark.parametrize("sizes, ceilings, flagged", [
    ({"a.py": 600}, {}, False),
    ({"a.py": 601}, {}, True),
    ({"a.py": 700}, {"a.py": 700}, False),
    ({"a.py": 680}, {"a.py": 700}, False),
    ({"a.py": 701}, {"a.py": 700}, True),
    ({"a.py": 679}, {"a.py": 700}, True),
    ({"a.py": 600}, {"a.py": 610}, True),
    ({}, {"a.py": 700}, True),
], ids=["code-size/at-limit", "code-size/over-limit", "code-size/at-ceiling",
        "code-size/within-slack", "code-size/over-ceiling", "code-size/under-slack",
        "code-size/back-under-limit", "code-size/ceiling-without-file"])
def test_problems(sizes, ceilings, flagged):
    assert bool(problems(sizes, ceilings)) == flagged
