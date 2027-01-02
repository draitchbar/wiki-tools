"""wiki.py sources against a copy of guard-wiki (gmail, scans, teams, local type
books), the standard contracts, and the recorded edge cases in
fixtures/sources/edge.out (formerly the sources section of run-tests.sh).

The checks replay the old section's steps in order on one wiki (`Story`),
because the recorded edge cases depend on the state the steps leave.

Only the recorded edge cases run through the call form under --e2e
(`cli`); the other steps call sources.main in-process either way, as
wiki.py does (a launcher call is slow on Windows, #123)."""

import re
import sys

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib
from wikiplugin.sources import sources, validation_main

from conftest import (
    IS_WIN,
    PLUGIN,
    PLUGIN_BASH,
    TESTS,
    Story,
    call_main,
    cloud_on,
    copytree,
    git,
    msys,
    norm,
    posix,
    recorded,
    story_assert,
    write,
)

HOST = {"linux": "linux", "darwin": "macos"}.get(sys.platform, "windows")
OTHER = "macos" if HOST == "linux" else "linux"

# sexpect rows: name, text, args (on the wiki as the steps left it).
LIST_ETC = [
    ("list-raw", "- raw: built in (raw/), last checked: never", ["list"]),
    ("list-standard", "- gmail: type gmail (standard), valid, available here: yes, last checked: 2026-10-01", ["list"]),
    ("list-local", "- books: type bookish (local), valid", ["list"]),
    ("list-no-state", "last checked: no last_checked_scans line", ["list"]),
    ("list-manual", ("- web: manual key (no source file; enters via raw/ or user statements; /wiki:ingest "
                     "cannot read it), last checked: 2026-10-02"), ["list"]),
    ("show-header", "Source scans: valid", ["show", "scans"]),
    ("show-instance", "  - ~/Pictures/Receipts", ["show", "scans"]),
    # show ends with the contract's section names and how to read them,
    # not the contract (issue #228).
    ("show-contract-index", "Read the ones a step needs with {wiki} sources contract local-folder --section <name>",
     ["show", "scans"]),
    ("show-contract-sections", "\n- Resolve citation\n", ["show", "scans"]),
    ("show-raw", "raw is built in", ["show", "raw"]),
    ("show-unknown", "no source 'nosuch' in this wiki", ["show", "nosuch"]),
    ("catalog", "- bookish (local, script): Bookish (local test type)", ["catalog"]),
    ("contract", "type: gmail", ["contract", "gmail"]),
    ("settings-allow", '"Bash(bash .claude/sources/types/bookish/fetch.sh *)",', ["settings"]),
    # gmail's deny rules come from its instance's reader binding (reader_deny).
    ("settings-deny", '"mcp__claude_ai_Gmail__send_message",', ["settings"]),
    # proton-files (access: tools): only the deny rule for the CLI its
    # reader wraps; the reader's own rule lives in the user's settings.
    ("settings-proton-deny", '"Bash(proton-drive *)"', ["settings", "proton-files"]),
    ("settings-proton-note", "proton-files (access: tools) names no tools", ["settings", "proton-files"]),
    ("contract-call-form", "{wiki} run local-folder read.py <key> list", ["contract", "local-folder"]),
    # sources contract fills in ${CLAUDE_PLUGIN_ROOT} where a contract still has it.
    ("contract-root", "%s/sources/connectors.md" % PLUGIN_BASH, ["contract", "google-drive"]),
    # google-drive (access: tools): no tool rules until an instance is bound.
    ("settings-gdrive-note", "google-drive (access: tools) names no tools", ["settings", "google-drive"]),
    ("catalog-gdrive", "- google-drive (standard, tools): Google Drive", ["catalog"]),
    # notion (access: tools): as google-drive.
    ("settings-notion-note", "notion (access: tools) names no tools", ["settings", "notion"]),
    ("catalog-notion", "- notion (standard, tools): Notion", ["catalog"]),
    ("catalog-teams", "- ms-teams (standard, tools): Microsoft Teams", ["catalog"]),
    # gmail (access: tools, docs/adr.md 10): no tool rules until an instance
    # is bound; guard-wiki's gmail binds the connector, label writes and
    # draft reads denied.
    ("catalog-gmail", "- gmail (standard, tools): Gmail", ["catalog"]),
    ("settings-gmail-note", "gmail (access: tools) names no tools", ["settings", "gmail"]),
    ("settings-gmail-key", '"mcp__claude_ai_Gmail__download_gmail_attachment"', ["settings", "gmail", "--key", "gmail"]),
    ("settings-gmail-key-deny-label", '"mcp__claude_ai_Gmail__label_thread",', ["settings", "gmail", "--key", "gmail"]),
    ("settings-gmail-key-deny-drafts", '"mcp__claude_ai_Gmail__list_drafts",', ["settings", "gmail", "--key", "gmail"]),
    # jira (access: tools): no tool rules; the reader is settled per wiki.
    ("catalog-jira", "- jira (standard, tools): Jira", ["catalog"]),
    ("settings-jira-note", "jira (access: tools) names no tools", ["settings", "jira"]),
    ("settings-jira-note-key", "({wiki} sources settings jira --key <key>)", ["settings", "jira"]),
    # tracker's reader binding: its tools allowed, its write tools denied,
    # a dispatcher once whatever its limits.
    ("settings-reader-allow", '"mcp__claude_ai_Atlassian_MCP__getJiraIssue",', ["settings"]),
    ("settings-reader-deny", '"mcp__claude_ai_Atlassian_MCP__executeWrite",', ["settings"]),
    ("settings-reader-key", '"mcp__claude_ai_Atlassian_MCP__executeRead",', ["settings", "jira", "--key", "tracker"]),
    ("show-reader-valid", "Source tracker: valid", ["show", "tracker"]),
    # An access: tools instance without a reader binding: Check is needed
    # at every ingest until it is bound, not only after the file changed.
    ("show-unbound-check", ("Check needed: proton-files names no tools (access: tools) and this instance "
      "has no reader binding yet; /wiki:bind-reader proton drafts it."), ["show", "proton"]),
    ("list-research", ('- code: type codebase (standard), research (/wiki:research code "<question>"; '
                       'not ingested), valid'), ["list"]),
    ("catalog-codebase", "- codebase (standard, filesystem): Codebase", ["catalog"]),
    # github-prs: a call-form wrapper, so its cache rule is the only allow.
    ("catalog-github-prs", "- github-prs (standard, script): GitHub pull requests", ["catalog"]),
    ("settings-github-prs-read", '"Read(~/.cache/wiki-sources/sw/x/**)"', ["settings", "github-prs", "--key", "x"]),
    ("settings-github-prs-deny", '"Bash(gh api *)"', ["settings", "github-prs"]),
    # ms-teams (access: tools): only the walk file's cache rule; teams's
    # binding gives the connector's rules, Outlook and people tools denied.
    ("settings-teams-note", "ms-teams (access: tools) names no tools", ["settings", "ms-teams"]),
    ("settings-teams-edit", '"Edit(~/.cache/wiki-sources/*/*/walk.tsv)"', ["settings", "ms-teams"]),
    ("settings-teams-key", '"mcp__claude_ai_Microsoft_365__read_resource"', ["settings", "ms-teams", "--key", "teams"]),
    ("settings-teams-key-deny-outlook", '"mcp__claude_ai_Microsoft_365__outlook_email_search",',
     ["settings", "ms-teams", "--key", "teams"]),
    ("settings-teams-key-deny-write", '"mcp__claude_ai_Microsoft_365__teams_send_chat_message",',
     ["settings", "ms-teams", "--key", "teams"]),
    ("settings-teams-key-deny-me", '"mcp__claude_ai_Microsoft_365__get_me"', ["settings", "ms-teams", "--key", "teams"]),
    ("show-teams-valid", "Source teams: valid", ["show", "teams"]),
    ("settings-narrow-key", '"Edit(~/.cache/wiki-sources/sw/code/**)"', ["settings", "codebase", "--key", "code"]),
    ("settings-narrow-read", '"Read(~/.cache/wiki-sources/sw/code/**)"', ["settings", "codebase", "--key", "code"]),
    ("settings-narrow-teams", '"Edit(~/.cache/wiki-sources/sw/x/walk.tsv)"', ["settings", "ms-teams", "--key", "x"]),
    ("settings-narrow-all", '"Edit(~/.cache/wiki-sources/sw/code/**)"', ["settings"]),
    ("settings-narrow-note", "covers them too", ["settings", "codebase", "--key", "code"]),
    ("settings-key-alone", "--key goes with a type", ["settings", "--key", "code"]),
    ("settings-key-bad", "invalid instance key", ["settings", "codebase", "--key", "a b"]),
    ("catalog-onenote", "- onenote (standard, tools): OneNote", ["catalog"]),
    ("settings-tools-note", "onenote (access: tools) names no tools, so it adds no tool rules here",
     ["settings", "onenote"]),
    # Each binding rule of a paired connector under its cloud name too
    # (docs/adr.md, 17): allowed, denied, and the note on where they go.
    ("settings-cloud-allow", '"mcp__Atlassian_MCP__getJiraIssue",', ["settings"]),
    ("settings-cloud-deny", '"mcp__Gmail__send_message",', ["settings"]),
    ("settings-cloud-note", "Cloud names (the plugin's sources/connectors.md) go in this wiki's .claude/settings.json",
     ["settings"]),
    ("settings-cloud-key", '"mcp__Gmail__download_gmail_attachment"', ["settings", "gmail", "--key", "gmail"]),
]
COUNTS = [  # name, args, a regex no line may match
    ("settings-proton-no-allow", ["settings", "proton-files"], r"Bash\(bash|read\.sh|wiki-sources"),
    ("settings-jira-no-tools", ["settings", "jira"], r"mcp__|Bash\(|wiki-sources"),
    ("settings-gdrive-no-tools", ["settings", "google-drive"], r"mcp__|Bash\(|wiki-sources"),
    ("settings-notion-no-tools", ["settings", "notion"], r"mcp__|Bash\(|wiki-sources"),
    ("settings-teams-no-tools", ["settings", "ms-teams"], r"mcp__|Bash\("),
    ("settings-tools-empty", ["settings", "onenote"], r"mcp__|Bash\("),
    ("settings-gmail-no-tools", ["settings", "gmail"], r"mcp__|Bash\(|wiki-sources"),
    # A type that isn't access: tools prints no tools note.
    ("settings-tools-quiet", ["settings", "local-folder"], r"access: tools"),
    # local-folder runs in the call form, which the guard allows: no rule
    # for its wrappers (read_tools empty), in either form.
    ("settings-type-no-rule", ["settings", "local-folder"], r"read\.(sh|py)|Bash\("),
    ("settings-github-prs-no-wrapper", ["settings", "github-prs"], r"prs\.py|Edit\("),
    # Bound: no note for jira; executeRead once.
    ("settings-reader-no-note", ["settings"], r"^jira \(access: tools\)"),
    ("show-bound-no-check", ["show", "tracker"], r"^Check needed"),
    ("settings-reader-key-quiet", ["settings", "jira", "--key", "tracker"], r"access: tools"),
    # A type alone has no binding, so no cloud names; the pair table isn't a type.
    ("settings-jira-no-cloud", ["settings", "jira"], r"mcp__(Gmail|Microsoft_365|Atlassian_MCP)__|Cloud names"),
    ("catalog-no-connectors", ["catalog"], r"connectors"),
    ("show-no-contract-body", ["show", "scans"], r"^(# Source type:|## Check)"),
]
COUNT_ONE = [  # name, args, a regex exactly one line matches
    ("settings-reader-once", ["settings"], r'"mcp__claude_ai_Atlassian_MCP__executeRead"'),
    # The dispatcher bound only with limits: its cloud name only under deny.
    ("settings-cloud-execute-read-once", ["settings"], r'"mcp__Atlassian_MCP__executeRead"'),
]
NOTES = [
    ("show-tools-instance", "Source notes: valid", ["show", "notes"]),
    ("settings-tools-all", "onenote (access: tools) names no tools", ["settings"]),
    ("settings-tools-cache", '"Edit(~/.cache/wiki-sources/sw/notes/**)"', ["settings", "onenote", "--key", "notes"]),
]
# Bound before the `reader` list existed: a `## Reader` section alone is a
# binding in prose, still unbound (Check stops the ingest), but the messages
# say it needs binding again, not a first binding. A `## Reader` inside a
# fenced code block doesn't count.
PROSE = [
    ("show-prose-check", ("Check needed: proton-files names no tools (access: tools) and this instance's reader "
      "binding is in prose only (a '## Reader' section, no 'reader' list); run /wiki:bind-reader pdocs again to "
      "make it machine-readable."), ["show", "pdocs"]),
    ("show-fenced-unbound", "this instance has no reader binding yet; /wiki:bind-reader pfence drafts it.",
     ["show", "pfence"]),
    ("settings-prose-key", ("adds the reader's rules; bound in prose only (a '## Reader' section, no 'reader' "
      "list): pdocs (/wiki:bind-reader <key> again makes it machine-readable). How read-only"),
     ["settings", "proton-files", "--key", "pdocs"]),
    ("settings-prose-all", ("adds the reader's rules; not bound yet: pfence, proton (/wiki:bind-reader <key> "
      "drafts it); bound in prose only (a '## Reader' section, no 'reader' list): pdocs (/wiki:bind-reader <key> "
      "again makes it machine-readable). How read-only"), ["settings"]),
]
SHADOW = [
    ("shadow-fix-order", "delete the folder .claude/sources/types/onenote/", ["contract", "onenote"]),
    ("shadow-contract", "shown is the standard contract", ["contract", "onenote"]),
    ("shadow-contract-body", "# Source type: OneNote", ["contract", "onenote"]),
]
CONTRACTS = sorted(p.parent.name for p in PLUGIN.glob("sources/*/SOURCE.md"))
# sources contract --section (issue #228): the checks' names, in story order.
CONTRACT_USAGE = "sources: usage: {wiki} sources contract <type> [--section <name>]...\n"
SECTION_USAGE = {"no-name": ["gmail", "--section"], "option-first": ["--section", "Check", "gmail"],
                 "equals": ["gmail", "--section=Check"], "bare-word": ["gmail", "Check"]}
SECTIONS = (["section-order", "section-once", "section-root-filled", "section-fenced-heading", "section-unknown",
             "section-crlf", "section-unknown-invalid", "section-no-final-newline"] + ["section-all-%s" % t for t in CONTRACTS]
            + ["section-usage-" + n for n in SECTION_USAGE] + ["shadow-section", "shadow-section-unknown"])


def _first(pattern, repl):
    """sed '0,/re/s//repl/': the first line matching re, changed."""
    def f(text):
        lines = text.split("\n")
        for i, ln in enumerate(lines):
            if re.search(pattern, ln):
                lines[i] = re.sub(pattern, repl, ln, count=1)
                break
        return "\n".join(lines)
    return f


def _lines(fn):
    return lambda text: "\n".join(fn(ln) for ln in text.split("\n"))


def _drop(pred):
    return lambda text: "\n".join(ln for ln in text.split("\n") if not pred(ln))


def _sub(a, b):
    return lambda text: text.replace(a, b)


def _seq(*fns):
    def f(text):
        for fn in fns:
            text = fn(text)
        return text
    return f


CODE_EDIT = '"Edit(~/.cache/wiki-sources/sw/code/**)"'
MISSING_CODE = "allow: Edit(~/.cache/wiki-sources/sw/code/**)"
STALE = ("stale (allow rules for source scripts, helper scripts and MCP tools that no source instance uses; "
         "remove any that nothing else needs):")
SCK = [  # name, exit, text, change to the settings `settings` prints
    ("ok", 0, "missing: none", None),
    ("ok-json", 0, "settings.json: valid JSON", None),
    ("ok-keys", 0, "misspelled keys: none", None),
    # A misspelled key once made Claude Code ignore the whole file, deny rules included.
    ("typo-key", 1, "misspelled keys (Claude Code may ignore the whole file",
     lambda t: t.replace("{\n", '{\n  "hoooks": {},\n', 1)),
    ("typo-permissions", 1, "permissions.alow (allow?)", lambda t: t.replace('"allow"', '"alow"', 1)),
    ("unknown-key-far", 0, "misspelled keys: none",
     lambda t: t.replace("{\n", '{\n  "spinnerTipsEnabled": true,\n', 1)),
    ("trailing", 1, "NOT valid JSON: comma before ]",
     _seq(_first(r'",$', '",\n'), _first(r'^      "[^"]*"$', lambda m: m.group(0) + ","))),
    ("no-comma", 1, "NOT valid JSON: expected , or ] (a missing comma?)", _first(r'",$', '"')),
    ("unclosed", 1, "NOT valid JSON: unexpected end of file", lambda t: "\n".join(t.split("\n")[:-2]) + "\n"),
    ("missing", 1, MISSING_CODE, _drop(lambda ln: 'wiki-sources/sw/code/**)"' in ln and "Edit" in ln)),
    # The Gmail send_message deny comes from guard-wiki's gmail reader_deny.
    ("dup", 1, "duplicates:", _lines(lambda ln: re.sub(r'^(      "mcp__claude_ai_Gmail__send_message")(,?)$',
                                                      r"\1,\n\1\2", ln))),
    ("conflict", 1, "in both allow and deny",
     _lines(lambda ln: re.sub(r'^(      "Bash\(bash \.claude/sources/types/bookish/fetch\.sh \*\)")(,?)$',
                              r'\1,\n      "mcp__claude_ai_Gmail__send_message"\2', ln))),
    ("broad-ok", 0, "note: these rules reach every wiki", _sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/**)"')),
    # A broader Read/Edit rule on a folder that holds the needed path covers it.
    ("broad-wiki", 0, "missing: none", _sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/sw/**)"')),
    ("broad-star", 1, MISSING_CODE, _sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/*/code/**)"')),
    ("broad-lead-star", 1, MISSING_CODE, _sub(CODE_EDIT, '"Edit(*/**)"')),
    # A broader rule in deny doesn't cover a needed allow rule.
    ("broad-deny", 1, MISSING_CODE, _seq(_sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/sw/code/x/**)"'),
                                         _sub('"deny": [', '"deny": [ "Edit(~/.cache/wiki-sources/**)",'))),
    # A deny rule that covers a needed allow rule blocks it: deny wins.
    ("deny-broad", 1, "allow: Edit(~/.cache/wiki-sources/sw/code/**) (deny: Edit(~/.cache/wiki-sources/**))",
     _sub('"deny": [', '"deny": [ "Edit(~/.cache/wiki-sources/**)",')),
    ("deny-exact", 1, "allow: Edit(~/.cache/wiki-sources/sw/code/**) (deny: Edit(~/.cache/wiki-sources/sw/code/**))",
     _sub('"deny": [', '"deny": [ %s,' % CODE_EDIT)),
    ("deny-other", 0, "blocked by deny: none", _sub('"deny": [', '"deny": [ "Edit(~/.cache/wiki-sources/other/**)",')),
    ("broad-other", 1, MISSING_CODE, _sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/other/**)"')),
    ("broad-tool", 1, MISSING_CODE, _sub(CODE_EDIT, '"Read(~/.cache/wiki-sources/**)"')),
    ("broad-file", 1, MISSING_CODE, _sub(CODE_EDIT, '"Edit(~/.cache/wiki-sources/sw/code)"')),
    # Stale allow rules (a source script or an MCP tool no instance needs):
    # reported, never a failure. Needed and unrelated rules aren't.
    ("stale-none", 0, "stale: none", None),
    ("stale-wrapper", 0, STALE + "\n  allow: Bash(bash */sources/ms-teams/snapshot.sh *)\n",
     _sub('"allow": [', '"allow": [ "Bash(bash */sources/ms-teams/snapshot.sh *)",')),
    ("stale-local", 0, STALE + "\n  allow: Bash(bash .claude/sources/types/oldtype/fetch.sh *)\n",
     _sub('"allow": [', '"allow": [ "Bash(bash .claude/sources/types/oldtype/fetch.sh *)",')),
    ("stale-mcp", 0, STALE + "\n  allow: mcp__example_reader__get_note\n  allow: mcp__example_reader__list_notes\n",
     _sub('"allow": [', '"allow": [ "mcp__example_reader__list_notes", "mcp__example_reader__get_note",')),
    ("stale-helper", 0, STALE + "\n  allow: Bash(bash */scripts/file-snapshot.sh *)\n",
     _sub('"allow": [', '"allow": [ "Bash(bash */scripts/file-snapshot.sh *)",')),
    # local-folder's old read.sh rule, with a local-folder instance in the
    # wiki: its wrapper now runs in the call form, which needs no rule.
    ("stale-read-sh", 0, STALE + "\n  allow: Bash(bash */sources/local-folder/read.sh *)\n",
     _sub('"allow": [', '"allow": [ "Bash(bash */sources/local-folder/read.sh *)",')),
    # A rule on the call form of a source script: the guard's allow covers it.
    ("stale-call-form", 0, STALE + "\n  allow: Bash(python3 -I -S -X utf8 */scripts/wiki.py run local-folder "
     "read.py *)\n  allow: PowerShell(py -3 -I -S -X utf8 '*/scripts/wiki.py' run codebase git.py *)\n",
     _sub('"allow": [', '"allow": [ "Bash(python3 -I -S -X utf8 */scripts/wiki.py run local-folder read.py *)", '
          '"PowerShell(py -3 -I -S -X utf8 \'*/scripts/wiki.py\' run codebase git.py *)",')),
    ("stale-unrelated", 0, "\nstale: none\n",
     _seq(_sub('"allow": [', '"allow": [ "Bash(git status *)", "Bash(bash */scripts/save.sh *)", '
               '"WebFetch", "Skill(wiki:ingest)", "Read(~/.cache/wiki-sources/**)", "mcp__claude_ai_Gmail",'),
          _sub('"deny": [', '"deny": [ "mcp__example_reader__delete_note", '
               '"Bash(bash */sources/ms-teams/snapshot.sh *)",'))),
    # A cloud name missing: reported as such (docs/adr.md, 17).
    ("cloud-missing", 1, "  allow: mcp__Gmail__get_thread (cloud name)\n", _sub('      "mcp__Gmail__get_thread",\n', "")),
]
PLACEHOLDERS = ["FOLDER-ID-TBD", "<label>", "todo", "?", "..."]
EDGE_ARGS = [a.split() for a in ("", "bogus", "list extra", "show", "show a?b", "show raw", "catalog x",
                                 "contract", "contract nosuch", "check-settings extra", "settings nosuch",
                                 "settings --key", "settings gmail --key x --key y", "settings onenote gmail",
                                 "show -x")]
EDGE_ARGS += [["show", ""], ["show", "a b"], ["contract", "bad name"], ["settings", ""], ["settings", "gmail jira"]]
# The whole contract, a section name with a space (quoted in the call form
# under --e2e) and an unknown name, through the launcher.
EDGE_ARGS += [["contract", "local-folder"], ["contract", "local-folder", "--section", "List new"],
              ["contract", "gmail", "--section", "Nosuch"]]

NAMES = (["sources/" + n for n, _, _ in LIST_ETC + NOTES + PROSE + SHADOW] + ["sources/contract-root-filled"]
         + ["sources/" + n for n, _, _ in COUNTS + COUNT_ONE] +["sources/check-settings-" + n for n, _, _, _ in SCK]
         + ["sources/check-settings-none"] + ["contract/%s-valid" % t for t in CONTRACTS]
         + ["sources/check-uncommitted", "sources/check-same-commit", "sources/check-committed-after",
            "sources/check-not-needed", "sources/check-not-for-never"]
         + ["sources/placeholder-" + v for v in PLACEHOLDERS]
         + ["sources/placeholder-word-inside", "sources/show-platform", "sources/show-invalid",
            "sources-edge/same", "sources-edge/cases"]
         + ["sources/" + n for n in SECTIONS])


@pytest.fixture(scope="module")
def story(tmp_path_factory, cli, request):
    t = tmp_path_factory.mktemp("src")
    sw = copytree(TESTS / "guard-wiki", t / "sw")
    git(sw, "init", "-q")
    cloud_on(sw)  # its cloud-name checks and edge cases (off: test_sources_cloud_off.py)
    write(sw / "raw/sync-log.md", "last_checked_gmail: 2026-10-01\nlast_checked_raw: never\nlast_checked_web: 2026-10-02\n")
    st = Story()
    inst = sw / ".claude/sources/instances"
    # A home folder holding scans's second root, ~/Pictures/Receipts, so
    # scans is available here (issue #248); code's root is nowhere. The
    # recorded edge cases run without it: both are "available here: no".
    (t / "home/Pictures/Receipts").mkdir(parents=True)

    def inproc(*args):
        """sources' Result, in-process: sources.main as wiki.py calls it."""
        return call_main(sources.main, ["--plugin", PLUGIN_BASH] + list(args), cwd=sw,
                         env={"HOME": posix(t / "home"), "USERPROFILE": None})

    def srun(*args, memo=None):
        """sources' output; with memo (a dict, for steps on one unchanged
        wiki) each argument list runs once."""
        if memo is None or args not in memo:
            o = inproc(*args).merged.decode("utf-8", errors="surrogateescape")
            if memo is None:
                return o
            memo[args] = o
        return memo[args]

    def expect(rows):
        memo = {}
        for n, text, args in rows:
            st.found("sources/" + n, text, srun(*args, memo=memo))

    memo = {}
    for n, text, args in LIST_ETC:
        st.found("sources/" + n, text, srun(*args, memo=memo))
    st.check("sources/contract-root-filled", "${CLAUDE_PLUGIN_ROOT}" not in srun("contract", "gmail", memo=memo))
    for n, args, rx in COUNTS:
        st.eq("sources/" + n, 0, sum(bool(re.search(rx, ln)) for ln in srun(*args, memo=memo).split("\n")))
    for n, args, rx in COUNT_ONE:
        st.eq("sources/" + n, 1, sum(bool(re.search(rx, ln)) for ln in srun(*args, memo=memo).split("\n")))
    sections_story(st, inproc, sw)
    write(inst / "notes.md", "---\nkey: notes\ntype: onenote\nsections:\n  - Book > Tab\nstate:\n"
          "  - last_checked\n  - cursor\n---\n")
    expect(NOTES)
    (inst / "notes.md").unlink()
    pfm = "---\nkey: %s\ntype: proton-files\nroots:\n  - /my-files/Projects/beta\nstate:\n  - last_checked\n---\n"
    write(inst / "pdocs.md", pfm % "pdocs" + "Read with the example-drive plugin.\n\n## Reader\n\n"
          "list: drive.sh list <root>\n")
    write(inst / "pfence.md", pfm % "pfence" + "Example:\n\n```\n## Reader\n```\n")
    expect(PROSE)
    (inst / "pdocs.md").unlink()
    (inst / "pfence.md").unlink()
    # A local type shadowing a standard one: the error names the fix order,
    # and `contract` still shows the standard contract to migrate to.
    shadow = sw / ".claude/sources/types/onenote/SOURCE.md"
    write(shadow, (sw / ".claude/sources/types/bookish/SOURCE.md").read_bytes())
    expect(SHADOW)
    r = inproc("contract", "onenote", "--section", "Check")
    o = r.out.decode("utf-8", "surrogateescape")
    st.check("sources/shadow-section", r.rc == 0 and o.startswith("WARNING: shown is the standard contract")
             and "\n===== Contract " in o and "\n## Check\n" in o and "# Source type: OneNote" not in o
             and "\n## List new" not in o, r)
    r = inproc("contract", "onenote", "--section", "Nosuch")
    e = r.err.decode("utf-8", "surrogateescape")
    st.check("sources/shadow-section-unknown", r.rc == 1 and not r.out and "shadows the standard type" in e
             and "\nsources: no section 'Nosuch' in type onenote's contract (" in e, r)
    shadow.unlink()
    shadow.parent.rmdir()
    # check-settings: start from what `settings` prints, then plant one fault each.
    out = srun("settings").split("\n")
    a = next(i for i, ln in enumerate(out) if ln.startswith("{"))
    b = next(i for i, ln in enumerate(out) if i > a and ln.startswith("}"))
    sjson = "\n".join(out[a:b + 1]) + "\n"
    for n, code, text, change in SCK:
        write(sw / ".claude/settings.json", change(sjson) if change else sjson)
        r = inproc("check-settings")
        o = r.merged.decode("utf-8", errors="surrogateescape")
        st.check("sources/check-settings-" + n, text in o and r.rc == code, "rc %d, output:\n%s" % (r.rc, o))
    (sw / ".claude/settings.json").unlink()
    st.found("sources/check-settings-none", "settings.json: missing", srun("check-settings"))
    # Every standard contract validates.
    for c in CONTRACTS:
        r = call_main(validation_main.main, ["validate-contract", posix(PLUGIN / "sources" / c / "SOURCE.md")])
        st.check("contract/%s-valid" % c, r.rc == 0 and not r.merged, r)
    # Check needed: the instance file changed since the last ingest.
    st.found("sources/check-uncommitted", "Check needed: the instance file has uncommitted changes since the "
             "last ingest (2026-10-01).", srun("show", "gmail"))

    def swc(date, msg):
        git(sw, "add", "-A")
        git(sw, "commit", "-qm", msg, date=date)

    swc("2026-10-01T10:00:00", "init")
    st.check("sources/check-same-commit", "Check needed" not in srun("show", "gmail"))
    write(inst / "gmail.md", (inst / "gmail.md").read_bytes() + b"\nNotes.\n")
    swc("2026-10-01T15:00:00", "edit instance")
    st.found("sources/check-committed-after", "Check needed: the instance file changed (2026-10-01) since the "
             "last ingest (2026-10-01).", srun("show", "gmail"))
    log = sw / "raw/sync-log.md"
    write(log, re.sub(r"(?m)^last_checked_gmail: .*$", "last_checked_gmail: 2026-10-02", log.read_text()))
    swc("2026-10-02T09:00:00", "ingest")
    st.check("sources/check-not-needed", "Check needed" not in srun("show", "gmail"))
    st.check("sources/check-not-for-never", "Check needed" not in srun("show", "books"))
    # Placeholders in parameter values.
    for v in PLACEHOLDERS:
        write(inst / "ph.md", "---\nkey: ph\ntype: gmail\nlabels: %s\n---\n" % v)
        st.found("sources/placeholder-" + v, "parameter 'labels' holds a placeholder", srun("show", "ph"))
    write(inst / "ph.md", "---\nkey: ph\ntype: gmail\nlabels: Todoroki\nsenders:\n  - xxl@example.com\n---\n")
    st.check("sources/placeholder-word-inside", re.search(r"(?m)^Source ph: valid", srun("show", "ph")))
    (inst / "ph.md").unlink()
    # Leave bookish only a platform that isn't this host's.
    bk = sw / ".claude/sources/types/bookish/SOURCE.md"
    text = re.sub(r"(?m)^  - (linux|macos|windows)\n", "", bk.read_text())
    write(bk, text.replace("platforms:\n", "platforms:\n  - %s\n" % OTHER, 1))
    st.found("sources/show-platform", "isn't available on", srun("show", "books"))
    write(inst / "bad.md", "---\nkey: worse\ntype: gmail\n---\n")
    st.found("sources/show-invalid", "doesn't validate", srun("show", "bad"))

    # Edge cases (recorded): usage, odd keys and types, a key file with a
    # space, a manual key and a sync-log with CRs and trailing spaces.
    cases = []

    def plat(s):
        return (s.replace("(platform: %s)" % HOST, "(platform: @HOST@)", 1)
                .replace("not available on %s)" % HOST, "not available on @HOST@)", 1)
                .replace(": valid, available on %s," % HOST, ": valid, available on @HOST@,", 1)
                .replace("(only %s)" % OTHER, "(only @OTHER@)", 1))

    def se_case(args, d=sw):
        r = cli("sources", *args, cwd=d, both=True, launcher="e2e",
                env={"HOME": posix(t / "nohome"), "USERPROFILE": None})  # no root of scans's there
        block = "rc=%d\n-- out\n%s-- err\n%s-- merged\n%s" % (
            r.rc, r.out.decode("utf-8", "surrogateescape"), r.err.decode("utf-8", "surrogateescape"),
            r.merged.decode("utf-8", "surrogateescape"))
        block = "\n".join(plat(ln) for ln in norm(block.rstrip("\n"), t).split("\n"))
        cases.append("== %s\n%s\n" % (norm(" ".join(args), t), block))

    for a in EDGE_ARGS:
        se_case(a)
    write(inst / "two words.md", "---\nkey: two words\ntype: gmail\n---\n")
    write(inst / "odd.md", "---\nkey: odd\ntype: nosuchtype\n---\n")
    write(log, "last_checked_gmail: 2026-10-01\r\nlast_checked_odd:   2026-10-03  \r\nlast_checked_x_y: never\n"
          "last_checked_: x\nlast_checked_raw:\n")
    for a in (["list"], ["show", "odd"], ["show", "two"], ["settings"], ["catalog"]):
        se_case(a)
    (inst / "two words.md").unlink()
    (inst / "odd.md").unlink()
    log.unlink()
    se_case(["list"])
    se_case(["show", "gmail"])
    se_case(["list"], d=t)  # outside a git repo
    out = "".join(cases)
    try:
        recorded(request, TESTS / "fixtures/sources/edge.out", out)
        st.check("sources-edge/same", True)
    except AssertionError:
        want = (TESTS / "fixtures/sources/edge.out").read_text(encoding="utf-8", errors="surrogateescape")
        import difflib
        st.check("sources-edge/same", False, "".join(difflib.unified_diff(
            want.splitlines(True), out.splitlines(True), "recorded", "now"))[:4000])
    st.eq("sources-edge/cases", 31, len(cases))
    return st


def sections_story(st, inproc, sw):
    """sources contract --section on the wiki as the steps left it: the
    parts named, in contract order, once each; the root filled in, CRs
    dropped; an unknown name or a fenced heading refused with nothing on
    stdout; every name at once is the whole contract; the usage."""
    def run(*args):
        r = inproc("contract", *args)
        return r, r.out.decode("utf-8", "surrogateescape"), r.err.decode("utf-8", "surrogateescape")

    r, o, _ = run("local-folder", "--section", "Fetch", "--section", "top")
    st.check("sources/section-order", r.rc == 0 and -1 < o.find("\ntype: local-folder\n") < o.find("\n## Fetch\n")
             and "## Check" not in o and o.startswith("===== Contract "), r)
    r, o, _ = run("local-folder", "--section", "Fetch", "--section", "Fetch")
    st.eq("sources/section-once", (0, 1), (r.rc, o.split("\n").count("## Fetch")))
    r, o, _ = run("google-drive", "--section", "Bind")
    st.check("sources/section-root-filled", r.rc == 0 and "%s/sources/connectors.md" % PLUGIN_BASH in o
             and "${CLAUDE_PLUGIN_ROOT}" not in o and "\n## Check" not in o, r)
    # jira's `## Jira` is inside a fenced example: not a section.
    r, o, e = run("jira", "--section", "Jira")
    st.check("sources/section-fenced-heading", r.rc == 1 and not o and "its sections: top, Scopes, Bind," in e, r)
    r, o, e = run("gmail", "--section", "Nosuch", "--section", "Check")
    st.check("sources/section-unknown", r.rc == 1 and not o and e.startswith(
        "sources: no section 'Nosuch' in type gmail's contract (%s/sources/gmail/SOURCE.md); its sections: top, Bind, "
        "Check, List new, Fetch, Mark ingested, Cite, Resolve citation, Caveats.\n" % PLUGIN_BASH)
        and "'Check'" not in e, r)
    # A local type with CRLF lines and a stray CR, which doesn't validate.
    crlf = sw / ".claude/sources/types/crlf/SOURCE.md"
    write(crlf, b"---\r\ntype: crlf\r\n---\r\n\r\n# T\r\n\r\n## Check\r\n\r\nA\rB\xff\r\n## Fetch\r\nx\r\n")
    r, o, _ = run("crlf", "--section", "Check", "--section", "top")
    st.check("sources/section-crlf", r.rc == 0 and b"\r" not in r.out
             and b"\n---\n\n# T\n\n## Check\n\nAB\xff\n" in r.out and "## Fetch" not in o, r)
    whole, (r, o, e) = run("crlf")[1], run("crlf", "--section", "Nosuch")
    st.check("sources/section-unknown-invalid", r.rc == 1 and not o and "no section 'Nosuch'" in e
             and whole.startswith("WARNING: contract does not validate:"), (whole, r))
    crlf.unlink()
    crlf.parent.rmdir()
    # A last line without a newline: the parts print no newline the file lacks.
    nonl = sw / ".claude/sources/types/nonl/SOURCE.md"
    write(nonl, b"---\ntype: nonl\n---\n# T\n## Check\nc\n## Fetch\nlast")
    whole = run("nonl")[0].out
    r = run("nonl", "--section", "Fetch", "--section", "Check", "--section", "top")[0]
    st.check("sources/section-no-final-newline", r.rc == 0 and r.out == whole and whole.endswith(b"\n## Fetch\nlast"),
             (whole, r))
    nonl.unlink()
    nonl.parent.rmdir()
    for t in CONTRACTS:
        whole = run(t)[1]
        names = contract.section_names(posix(PLUGIN / "sources" / t / "SOURCE.md"))
        r, o, _ = run(t, *[a for n in names[::-1] for a in ("--section", n)])
        st.check("sources/section-all-" + t, r.rc == 0 and o == whole, "rc %d, %d bytes of %d" % (r.rc, len(o), len(whole)))
    for n, args in SECTION_USAGE.items():
        r, o, e = run(*args)
        st.eq("sources/section-usage-" + n, (1, "", CONTRACT_USAGE), (r.rc, o, e))


@pytest.mark.parametrize("name", [pytest.param(n, id=n) for n in NAMES])
def test_sources(name, story):
    story_assert(story, name)


@pytest.mark.checks("sources/every-check-run")
def test_every_check_run(story):
    assert sorted(story.results) == sorted(NAMES)


# Availability (issue #248): an access: filesystem instance is available here
# only if one of its roots exists on this machine, folder or file; the
# others are unchanged. guard-wiki's code (/home/u/src/components) and scans
# (/home/u/Scans, ~/Pictures/Receipts) have no root here unless a test makes one.
NO_ROOT = "available here: no (no root is on this machine)"
REFUSED = ("sources: source '%s' (type %s) isn't available here: no root is on this machine.\nTo use it here, add "
           "this machine's path to its roots: (drafted, installed with {wiki} install-source-file, committed); "
           "see {wiki} sources contract %s.\n")


@pytest.fixture
def aw(tmp_path):
    """A git copy of guard-wiki, cloud sessions on, and an empty home folder."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "aw")
    git(w, "init", "-q")
    cloud_on(w)
    (tmp_path / "home").mkdir()
    return w


def src(cli, w, *args, remote=False):
    env = {"HOME": posix(w.parent / "home"), "USERPROFILE": None}
    if remote:
        env["CLAUDE_CODE_REMOTE"] = "true"
    r = cli("sources", *args, cwd=w, env=env)
    return (r.rc, r.out.decode("utf-8", "surrogateescape").replace("\r", ""),
            r.err.decode("utf-8", "surrogateescape").replace("\r", ""))


def line(out, k):
    return next(ln for ln in out.split("\n") if ln.startswith("- %s: " % k))


def folder_instance(w, k, *roots):
    write(w / (".claude/sources/instances/%s.md" % k), "---\nkey: %s\ntype: local-folder\nroots:\n%sstate:\n"
          "  - last_checked\n---\n" % (k, "".join("  - %s\n" % r for r in roots)))


@pytest.mark.checks("sources/available-no-root")
def test_available_no_root(cli, aw):
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0
    for k in ("code", "scans"):
        assert NO_ROOT in line(o, k), o
    assert "available here: yes" in line(o, "gmail"), o


@pytest.mark.checks("sources/available-one-of-two")
def test_available_one_of_two(cli, aw):
    """scans's second root exists, its first doesn't: available, shown."""
    (aw.parent / "home/Pictures/Receipts").mkdir(parents=True)
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0 and "valid, available here: yes" in line(o, "scans"), o
    rc, o, e = src(cli, aw, "show", "scans")
    assert rc == 0 and o.startswith("Source scans: valid"), (o, e)


@pytest.mark.checks("sources/available-file-root")
def test_available_file_root(cli, aw, tmp_path):
    """A local-folder instance whose only root is a file stays available."""
    write(tmp_path / "docs/bill.pdf", "%PDF-1.4\n")
    folder_instance(aw, "bill", posix(tmp_path / "docs/bill.pdf"))
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0 and "valid, available here: yes" in line(o, "bill"), o
    rc, o, e = src(cli, aw, "show", "bill")
    assert rc == 0 and o.startswith("Source bill: valid"), (o, e)


@pytest.mark.checks("sources/available-linux-path-on-windows")
def test_available_other_platform_path(cli, aw, tmp_path):
    """A path that names a folder only on another platform is not here: on
    Windows a Git Bash path other than a drive's (/usr), on Linux a drive
    path (C:/x, even with a folder C:/x below the working directory). On
    Windows the Git Bash spelling of a drive path (/c/x) is that path."""
    if IS_WIN:
        folder_instance(aw, "other", "/usr")
    else:
        (aw / "C:/x").mkdir(parents=True)
        folder_instance(aw, "other", "C:/x")
    (tmp_path / "docs").mkdir()
    folder_instance(aw, "here", msys(tmp_path / "docs"))
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0 and NO_ROOT in line(o, "other"), o
    assert "valid, available here: yes" in line(o, "here"), o


@pytest.mark.checks("sources/available-cloud-session")
def test_available_cloud_session(cli, aw):
    """A cloud session (CLAUDE_CODE_REMOTE) without the roots: unavailable,
    show refuses, not a wrapper failure later."""
    rc, o, _ = src(cli, aw, "list", remote=True)
    assert rc == 0 and NO_ROOT in line(o, "scans") and NO_ROOT in line(o, "code"), o
    assert src(cli, aw, "show", "scans", remote=True) == (1, "", REFUSED % ("scans", "local-folder", "local-folder"))


@pytest.mark.checks("sources/available-tools-type-roots-unaffected")
def test_available_tools_roots(cli, aw):
    """proton's roots are remote paths (access: tools): no root check."""
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0 and "valid, available here: yes" in line(o, "proton"), o


@pytest.mark.checks("sources/show-refused-no-root")
def test_show_refused_no_root(cli, aw):
    assert src(cli, aw, "show", "code") == (1, "", REFUSED % ("code", "codebase", "codebase"))
    assert src(cli, aw, "show", "scans") == (1, "", REFUSED % ("scans", "local-folder", "local-folder"))


@pytest.mark.checks("sources/available-home-unset")
def test_available_home_unset(cli, aw):
    """A `~/` root with no home folder (HOME and USERPROFILE unset) is not
    here, not taken as `/<rest>` (`~/tmp` is no `/tmp`, which exists on Linux)."""
    folder_instance(aw, "tilde", "~/tmp")
    r = cli("sources", "list", cwd=aw, env={"HOME": None, "USERPROFILE": None})
    assert r.rc == 0 and NO_ROOT in line(r.out.decode("utf-8", "surrogateescape"), "tilde"), r


@pytest.mark.checks("sources/available-unrecorded")
def test_available_unrecorded(tmp_path):
    """The root check converts a Git Bash drive path without recording it
    in sourcelib's (native, as given) pairs, which would turn printed
    paths back into the root's spelling (`/C/...` in show's headers)."""
    p = posix(tmp_path)
    given = "/%s%s" % (p[0].upper(), p[2:]) if IS_WIN else p
    before = list(sourcelib._shown)
    assert sources.here(given) and sourcelib._shown == before
    assert not sources.here(given + "/nowhere")


@pytest.mark.checks("sources/available-broken-link")
def test_available_broken_link(cli, aw, tmp_path):
    """A root that is a link to nothing counts as here (os.path.lexists), as
    local-folder's read.py finds it: sources and the wrapper agree."""
    link = tmp_path / "gone"
    try:
        link.symlink_to(tmp_path / "nothing")
    except OSError:
        pytest.skip("no symlinks here (Windows without the privilege)")
    folder_instance(aw, "dangling", posix(link))
    rc, o, _ = src(cli, aw, "list")
    assert rc == 0 and "valid, available here: yes" in line(o, "dangling"), o
