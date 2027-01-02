"""The wiki.py call form (guard.parse_call_form, guard.Context.wiki_check;
docs/dev/guard-internals.md).

In-process: the grammar's units, accepted and refused; whose wiki.py a
root names (as given, its realpath, an 8.3 name; never Git Bash's /c/...
form on Windows, never another case on Linux); the cwd rule; a broken
source file. The guard's decisions on whole payloads are the allow-wiki-,
block-wiki- and ask-wiki- fixtures (test_guard).

End to end, the process boundary the grammar is about: accepted commands
with their root replaced by a temp echo plugin (<tmp>/echo plug/scripts/
wiki.py prints sys.argv[1:] as JSON), all written to one script per shell
and run by the real shell with the real Python (`py -3` on Windows,
`python3` elsewhere; no PATH shim): bash (Linux), Git Bash (Windows), pwsh
(Windows; Linux when on PATH). Each shell's argv must equal the parser's.
Each counterexample carries the shells it diverges on: run through those
present (each with eval / Invoke-Expression, so a parse error stays in
its case), its argv differs from its literal reading; the grammar refuses
all of them.

The plain run takes the chosen cases: the grammar's units (ACCEPTED, the
bare words PowerShell might read as numbers among them) and the
counterexamples. The sweeps are e2e_only (docs/adr.md, 6; CI's e2e job
runs them): each allow-wiki- fixture's command, M1's generated cases, the
bare words holding a slash and the slash texts. The accepted ones share
calls, up to CALL_MAX characters each (_calls): each word is its own
argument to the shell and to Python, so a call per case adds processes
(slow on Windows), not coverage. A shared call that fails is run again
in halves until the case at fault is alone (_culprits).
"""

import itertools
import json
import os
import re
import shutil
import subprocess

import pytest
from wikiplugin.guard import guard

from codebase_story import doc_regex_forms
from conftest import BASH, IS_WIN, PLUGIN_P, TESTS, call_main, git, guard_verdict, posix, write
from test_guard import _link, _long_short, _place, gw, gw_read  # noqa: F401

FIXTURES = TESTS / "fixtures" / "guard"
ROOT = "'/p/scripts/wiki.py'"
PY = "py -3 -I -S -X utf8 "


def cf(args, py=PY, root=ROOT):
    return py + root + " " + args


# --- the grammar, in-process ---------------------------------------------

# (id, arguments after the root, wiki.py's argv after the script path)
ACCEPTED = [
    ("plain", "lint", ["lint"]),
    ("words", "sources show gmail", ["sources", "show", "gmail"]),
    ("text-space", "ocr 'raw/scan 1.pdf'", ["ocr", "raw/scan 1.pdf"]),
    # A contract section name with a space (sources contract --section, #228).
    ("text-with-space", "sources contract jira --section 'List new'",
     ["sources", "contract", "jira", "--section", "List new"]),
    # A page's name as query takes it: a quoted space and a non-ASCII letter.
    ("query-page-name", "query --page 'Søren Example'", ["query", "--page", "Søren Example"]),
    ("query-any-of", "query --type plant task --where season:spring season:summer --where 'applies_to:north bed'",
     ["query", "--type", "plant", "task", "--where", "season:spring", "season:summer", "--where",
      "applies_to:north bed"]),
    ("ontology-moves", "ontology migrate --moves 'wiki/a/x y.md' 'wiki/b/sø.md' --apply",
     ["ontology", "migrate", "--moves", "wiki/a/x y.md", "wiki/b/sø.md", "--apply"]),
    ("options", "lint --fix -a --since=2026-01-01 --x=1:2", ["lint", "--fix", "-a", "--since=2026-01-01",
                                                             "--x=1:2"]),
    ("pattern-file", "run codebase git.py code grep ref '@run/p.txt'",
     ["run", "codebase", "git.py", "code", "grep", "ref", "@run/p.txt"]),
    ("pattern-file-dot", "lint '@./p.txt'", ["lint", "@./p.txt"]),
    ("drive", "ocr 'C:/scans/a.pdf'", ["ocr", "C:/scans/a.pdf"]),
    ("numbers", "lint 1kb 0x10 1e5 1d 07 1.50 .5 +5 1..3", ["lint", "1kb", "0x10", "1e5", "1d", "07", "1.50",
                                                           ".5", "+5", "1..3"]),
    ("dot-punct-slash", "lint '.+/x' '._/x'", ["lint", ".+/x", "._/x"]),
    ("letter-punct-slash", "lint 'a+/x' 'x,/y' 'a=b/c' 'a=.b/c' 'a b=1/c'",
     ["lint", "a+/x", "x,/y", "a=b/c", "a=.b/c", "a b=1/c"]),
    ("non-ascii-slash", "lint '\u00e6/x' '\u00bd/x'", ["lint", "\u00e6/x", "\u00bd/x"]),
    ("allow-list", "lint 'a_b.c,d:e+f@g%h=i-k*l?m[n]o#p q' 'a_b.c,d+f@g%h=i/j-k*l?m[n]o#p q'",
     ["lint", "a_b.c,d:e+f@g%h=i-k*l?m[n]o#p q", "a_b.c,d+f@g%h=i/j-k*l?m[n]o#p q"]),
    ("colon-no-slash", "lint 'a:b' 'x=_y'", ["lint", "a:b", "x=_y"]),
    ("non-ascii", "lint '\u00e6\u00f8\u00e5' '\u65e5\u672c\u8a9e' '\u0661\u0662\u0663' 'e\u0301' '\u00bd'",
     ["lint", "\u00e6\u00f8\u00e5", "\u65e5\u672c\u8a9e", "\u0661\u0662\u0663", "e\u0301", "\u00bd"]),
    ("spaces", " lint   x  ", ["lint", "x"]),
    ("dots-in-word", "lint a..b x.", ["lint", "a..b", "x."]),
    # file-snapshot's clear and --merge (the repo state; _CF_OPTION).
    ("file-snapshot-clear", "file-snapshot notes clear", ["file-snapshot", "notes", "clear"]),
    ("file-snapshot-compare-merge", "file-snapshot notes compare --merge",
     ["file-snapshot", "notes", "compare", "--merge"]),
    ("file-snapshot-save-merge", "file-snapshot notes save --merge", ["file-snapshot", "notes", "save", "--merge"]),
    # R1 (copilot-readers step K): ^ \ { } in '<text>' and a bare --. The
    # grammar no longer judges a path written with \ (C:\x, \\srv\x, ..\x):
    # the cores do (test_call_form_cores.py).
    ("text-caret", "lint '^foo' 'a^b'", ["lint", "^foo", "a^b"]),
    ("text-backslash", "lint 'a\\b' '\\bFoo' '\\\\srv\\x' 'C:\\x' '..\\x' 'a\\\\b'",
     ["lint", "a\\b", "\\bFoo", "\\\\srv\\x", "C:\\x", "..\\x", "a\\\\b"]),
    # With a \ (a / to Git Bash): only a leading drive's : or one written [:].
    ("text-backslash-colon", "lint '\\bkey[:].value' 'C:\\x' 'c:\\a\\b.c' 'a\\b[:]c' '[:]\\w+[:].'",
     ["lint", "\\bkey[:].value", "C:\\x", "c:\\a\\b.c", "a\\b[:]c", "[:]\\w+[:]."]),
    ("text-braces", "lint '\\s{2}x' '{a}' 'a{1,3}'", ["lint", "\\s{2}x", "{a}", "a{1,3}"]),
    ("text-regex", "run codebase git.py code grep ref '^\\s{2}\\bFoo\\b'",
     ["run", "codebase", "git.py", "code", "grep", "ref", "^\\s{2}\\bFoo\\b"]),
    ("double-dash", "lint -- x --", ["lint", "--", "x", "--"]),
    # A path written bare (a loosening): a / inside a word, accepted when
    # '<word>' is.
    ("word-path-show", "run codebase git.py code show ref app/src/Foo.java",
     ["run", "codebase", "git.py", "code", "show", "ref", "app/src/Foo.java"]),
    ("word-path-log", "run codebase git.py code log ref -n 5 -- app/x.md",
     ["run", "codebase", "git.py", "code", "log", "ref", "-n", "5", "--", "app/x.md"]),
    ("word-path-grep", "run codebase git.py code grep ref -e 'Foo Bar' -- app/src docs/a.b/x-y_z.md",
     ["run", "codebase", "git.py", "code", "grep", "ref", "-e", "Foo Bar", "--", "app/src", "docs/a.b/x-y_z.md"]),
    ("word-path-shapes", "lint a/b ./a .a/b a//b a/b/ C:/x a:/b 1/2 .5/x 1e5/1 0x10/a a-b/c+d%e a/-b a/.b a/b.c",
     ["lint", "a/b", "./a", ".a/b", "a//b", "a/b/", "C:/x", "a:/b", "1/2", ".5/x", "1e5/1", "0x10/a", "a-b/c+d%e",
      "a/-b", "a/.b", "a/b.c"]),
]


@pytest.mark.parametrize("args,want", [pytest.param(a, w, id="call-form/accept-" + n) for n, a, w in ACCEPTED])
def test_accepted(args, want):
    assert guard.parse_call_form(cf(args)) == (["/p/scripts/wiki.py"] + want, None)


@pytest.mark.parametrize("command,root", [
    pytest.param("python3 -I -S -X utf8 '/p/scripts/wiki.py' lint", "/p/scripts/wiki.py",
                 id="call-form/accept-python3"),
    pytest.param("py -3 -I -S -X utf8 /p/scripts/wiki.py lint", "/p/scripts/wiki.py", id="call-form/accept-bare-root"),
    pytest.param("py -3 -I -S -X utf8 'C:\\a b\\scripts\\wiki.py' lint", "C:\\a b\\scripts\\wiki.py",
                 id="call-form/accept-quoted-backslash-root"),
    pytest.param("py -3 -I -S -X utf8 C:/a+b%c/scripts/wiki.py lint", "C:/a+b%c/scripts/wiki.py",
                 id="call-form/accept-bare-drive-root"),
])
def test_accepted_root(command, root):
    assert guard.parse_call_form(command) == ([root, "lint"], None)


# (id, command, a part of the reason)
REFUSED = [
    ("no-py", "'/p/scripts/wiki.py' lint", "py -3 or python3"),
    ("python", "python -I -S -X utf8 '/p/scripts/wiki.py' lint", "py -3 or python3"),
    ("py-exe", "py.exe -3 -I -S -X utf8 '/p/scripts/wiki.py' lint", "py -3 or python3"),
    ("py-quoted", "'py' -3 -I -S -X utf8 '/p/scripts/wiki.py' lint", "py -3 or python3"),
    ("flags-order", "py -3 -I -X utf8 -S '/p/scripts/wiki.py' lint", "-I -S -X utf8"),
    ("flags-missing", "python3 '/p/scripts/wiki.py' lint", "-I -S -X utf8"),
    ("flags-extra", "py -3 -I -S -X utf8 -E '/p/scripts/wiki.py' lint", "no <plugin>/scripts/wiki.py"),
    ("no-root", "py -3 -I -S -X utf8", "no <plugin>/scripts/wiki.py"),
    ("root-other-file", "py -3 -I -S -X utf8 '/p/scripts/wiki.pyc' lint", "no <plugin>/scripts/wiki.py"),
    ("root-tilde", "py -3 -I -S -X utf8 '~/p/scripts/wiki.py' lint", "no <plugin>/scripts/wiki.py"),
    ("root-dollar", "py -3 -I -S -X utf8 '$HOME/p/scripts/wiki.py' lint", "no <plugin>/scripts/wiki.py"),
    ("root-double-quoted", 'py -3 -I -S -X utf8 "/p/scripts/wiki.py" lint', "no <plugin>/scripts/wiki.py"),
    ("root-bare-backslash", "py -3 -I -S -X utf8 C:\\p\\scripts\\wiki.py lint", "no <plugin>/scripts/wiki.py"),
    ("root-bare-space", "py -3 -I -S -X utf8 /a b/scripts/wiki.py lint", "no <plugin>/scripts/wiki.py"),
    ("no-command", cf(""), "no command"),
    ("command-quoted", cf("'lint'"), "is not a command"),
    ("command-upper", cf("Lint"), "is not a command"),
    ("command-chained", cf("lint;"), "is not a command"),
    ("unclosed", cf("lint 'a"), "an unclosed quote"),
    ("joined", cf("lint 'a'b"), "joined to other text"),
    ("quote-in-word", cf("lint a'b c'"), "a quote inside"),
    ("empty", cf("lint ''"), "an empty argument"),
    ("dash-text", cf("lint '-x'"), "starts with '-'"),
    ("dash-word", cf("lint -"), "is not an option"),
    # A bare -- is an argument (R1), never the command; grouped options
    # are never needed in the call form, so not accepted.
    ("end-of-options-command", cf("-- lint"), "is not a command"),
    ("double-dash-value", cf("lint --=x"), "is not an option"),
    ("option-group", cf("lint -ab"), "is not an option"),
    ("help", cf("-h"), "is not a command"),
    ("option-upper", cf("lint --Fix"), "is not an option"),
    ("option-empty-value", cf("lint --x="), "is not an option"),
    ("option-dash-value", cf("lint --x=-y"), "starts with '-'"),
    ("option-dash-dot", cf("lint -a.b"), "is not an option"),
    ("option-dash-comma", cf("lint -ab,c"), "is not an option"),
    ("stop-parsing", cf("lint --%"), "is not an option"),
    # A bare word holding a / (accepted since the loosening: word-path-*
    # above) keeps the rules '<text>' has.
    ("word-slash-first", cf("lint /etc/passwd"), "'/etc/passwd' starts with '/'"),
    ("word-slash-only", cf("lint /"), "starts with '/'"),
    # One letter before :/ is a drive (a:/b, as 'a:/b' and C:/x: accepted).
    ("word-colon-slash", cf("lint ab:/c"), "holds ':/'"),
    ("word-equals-slash", cf("lint x=/y"), "is not a plain word"),
    ("word-slash-dotdot", cf("lint a/../b"), "'..' segment"),
    ("word-slash-dotdot-first", cf("lint ../x.md"), "'..' segment"),
    ("word-slash-path-list", cf("lint a/b:.md"), "a ':' other than a leading drive's"),
    ("word-slash-drive-twice", cf("lint C:/x:/y"), "holds ':/'"),
    ("word-slash-plus", cf("lint +/x"), "starts with '+'"),
    ("word-slash-underscore", cf("lint _/x"), "starts with '_'"),
    ("word-slash-percent", cf("lint %/x"), "starts with '%'"),
    ("word-slash-comma", cf("lint a/b,c"), "is not a plain word"),
    ("word-slash-glob", cf("lint a/*.md"), "is not a plain word"),
    ("word-slash-backslash", cf("lint a/b\\c"), "is not a plain word"),
    ("word-slash-non-ascii", cf("lint a/\u00e6"), "is not a plain word"),
    ("word-message", cf("lint a,b"), "(letters, digits, _ . : + % - /, no leading /); text goes in '...'"),
    ("option-slash-value", cf("lint --x=a/b"), "is not an option"),
    ("command-slash", cf("li/nt"), "is not a command"),
    ("word-at", cf("lint @x"), "is not a plain word"),
    ("word-tilde", cf("lint ~/x"), "is not a plain word"),
    ("word-dollar", cf("lint $HOME"), "is not a plain word"),
    ("word-glob", cf("lint *"), "is not a plain word"),
    ("word-comma", cf("lint a,b"), "is not a plain word"),
    ("word-non-ascii", cf("lint \u00e6"), "is not a plain word"),
    ("text-slash", cf("lint '/api/v1'"), "starts with '/'"),
    ("text-at-absolute", cf("lint '@/tmp/p.txt'"), "starts with '/'"),
    ("text-at-drive", cf("lint '@C:/p.txt'"), "needs a relative path"),
    ("text-at-alone", cf("lint '@'"), "needs a relative path"),
    ("text-at-at", cf("lint '@@p.txt'"), "starts with '@'"),
    ("text-equals-slash", cf("lint 'k=/v'"), "holds '=/'"),
    ("text-colon-slash", cf("lint 'a,b:/c'"), "holds ':/'"),
    ("text-drive-twice", cf("lint 'C:/x:/y'"), "holds ':/'"),
    ("text-dotdot", cf("lint 'a/../b'"), "'..' segment"),
    ("text-dotdot-end", cf("lint 'a/..'"), "'..' segment"),
    ("option-dotdot", cf("lint --x=.."), "'..' segment"),
    ("text-caret-slash", cf("lint '^/x'"), "starts with '^'"),
    ("text-backslash-slash", cf("lint '\\/x'"), "starts with '\\'"),
    ("text-brace-slash", cf("lint '{/x'"), "starts with '{'"),
    ("text-paren-open", cf("lint 'a(b'"), "'('"),
    ("text-paren-close", cf("lint 'a)b'"), "')'"),
    ("text-pipe", cf("lint 'a|b'"), "'|'"),
    # A text ending in \ (a tightening of R1): PowerShell before 7.3 (and 7.3+
    # with Legacy argument passing) joins the arguments after it.
    ("text-trailing-backslash", cf("lint 'a\\'"), "ends with '\\'"),
    ("text-trailing-backslash-space", cf("lint 'a b\\' c"), "ends with '\\'"),
    ("text-only-backslash", cf("lint '\\'"), "ends with '\\'"),
    ("text-at-trailing-backslash", cf("lint '@a\\'"), "ends with '\\'"),
    ("text-dollar", cf("lint 'a$b'"), "'$'"),
    ("text-tilde", cf("lint 'a~b'"), "'~'"),
    ("text-double-quote", cf("lint 'a\"b'"), "'\"'"),
    ("text-backtick", cf("lint 'a`b'"), "'`'"),
    ("text-semicolon", cf("lint 'a;b'"), "';'"),
    ("text-bang", cf("lint 'a!b'"), "'!'"),
    ("text-typographic", cf("lint 'a\u2019b'"), "U+2019"),
    ("text-guillemet", cf("lint 'a\u00abb'"), "U+00AB"),
    ("text-nbsp", cf("lint 'a\u00a0b'"), "U+00A0"),
    ("text-en-dash", cf("lint 'a\u2013b'"), "U+2013"),
    ("text-zero-width", cf("lint 'a\u200bb'"), "U+200B"),
    ("text-hangul-filler", cf("lint 'a\u3164b'"), "U+3164"),
    ("text-variation-selector", cf("lint 'a\ufe0fb'"), "U+FE0F"),
    ("text-vertical-tab", cf("lint 'a\x0bb'"), "U+000B"),
    ("m1-hash", cf("lint '#/x'"), "starts with '#'"),
    ("m1-plus-plus", cf("lint '++/x'"), "starts with '+'"),
    ("m1-equals-plus", cf("lint '=+/x'"), "starts with '='"),
    ("m1-at-path", cf("lint '@+/x'"), "starts with '+'"),
    # Git Bash's other rewrites of a value holding "/" (review of T3).
    ("slash-path-list", cf("lint 'a/b:.md'"), "a ':' other than a leading drive's"),
    ("slash-path-list-number", cf("lint 'wiki/notes.md:.5'"), "a ':' other than"),
    ("slash-path-list-pattern", cf("lint '@p/a:.b'"), "a ':' other than"),
    ("slash-path-list-drive", cf("lint 'C:/a:.b'"), "a ':' other than"),
    ("slash-equals-punct", cf("lint 'k=_/etc'"), "an '=' not followed"),
    ("slash-equals-at", cf("lint 'a=@/x'"), "an '=' not followed"),
    ("slash-equals-pattern", cf("lint '@a=_/usr'"), "an '=' not followed"),
    ("slash-equals-end", cf("lint 'a/b='"), "an '=' not followed"),
    ("slash-equals-space", cf("lint 'a/b= c'"), "an '=' not followed"),
    ("slash-flag-underscore", cf("lint '_-I/usr'"), "starts with '_'"),
    ("slash-flag-plus", cf("lint '+-L/usr/lib'"), "starts with '+'"),
    ("slash-space-first", cf("lint ' a/b'"), "starts with ' '"),
    # A tightening (review of K2): Git Bash reads a \ as a /, so a text
    # holding one and a : is a path list to it ('\bkey:.value' arrives as
    # \bkey;.value).
    ("backslash-path-list", cf("lint '\\bkey:.value'"), "holds a '\\' and a ':' other than a leading drive's"),
    ("backslash-path-list-end", cf("lint '\\w+:.'"), "or one written '[:]'"),
    ("backslash-path-list-plain", cf("lint 'a\\b:c'"), "(Git Bash rewrites that as a path list)"),
    ("backslash-path-list-before", cf("lint 'a:.\\b'"), "holds a '\\' and a ':' other than"),
    ("backslash-path-list-drive", cf("lint 'C:\\x:y'"), "holds a '\\' and a ':' other than"),
    ("backslash-path-list-two-letters", cf("lint 'ab:\\x'"), "holds a '\\' and a ':' other than"),
    ("backslash-path-list-pattern", cf("lint '@p\\a:.b'"), "holds a '\\' and a ':' other than"),
    ("backslash-path-list-class", cf("lint '\\w[[:]:]'"), "holds a '\\' and a ':' other than"),
    ("backslash-path-list-posix-class", cf("lint '\\b[[:alpha:]]'"), "holds a '\\' and a ':' other than"),
    # With a / too, the / rule as before: X:\ is no leading drive to it.
    ("backslash-slash-drive", cf("lint 'C:\\x/y'"), "holds a '/' and a ':' other than a leading drive's"),
]


@pytest.mark.parametrize("command,part", [pytest.param(c, p, id="call-form/refuse-" + n) for n, c, p in REFUSED])
def test_refused(command, part):
    argv, why = guard.parse_call_form(command)
    assert argv is None and part in why, why


# The plain-word characters and "/", with a letter, a drive letter and a digit.
WORD_ALPHABET = "aC1:.+%_-/"


def _slash_words():
    """Every word of up to 4 characters over WORD_ALPHABET holding a "/"."""
    for n in range(1, 5):
        for t in itertools.product(WORD_ALPHABET, repeat=n):
            if "/" in t:
                yield "".join(t)


@pytest.mark.checks("call-form/word-slash-as-text")
def test_word_slash_as_text():
    """A bare word holding a "/" is accepted exactly when '<word>' is, with
    the same argv (an option, which starts with "-", is neither); never
    with a leading "/"."""
    accepted = 0
    for w in _slash_words():
        bare, text = guard.parse_call_form(cf("lint " + w)), guard.parse_call_form(cf("lint '%s'" % w))
        assert bare[0] == text[0], (w, bare, text)
        accepted += bare[0] is not None
        assert bare[0] is None or (w[0] != "/" and bare[0][2:] == [w]), w
    assert accepted > 500


# --- whose wiki.py, the working folder, in-process --------------------------

@pytest.fixture(scope="module")
def gw_git(gw_read):  # noqa: F811
    """The guard wiki as a git repository, for the tests that only read it."""
    return gw_read(True)


def _guard(gw, command, cwd=None, plugin=None, env=None, monkeypatch=None, tool="Bash", agent=None):  # noqa: F811
    """The guard in-process on a Bash call of command, in the guard wiki gw
    (a git repository), HOME /home/u; plugin: contract.PLUGIN for this run;
    agent: the call's agent_id (a subagent's call), else the main session."""
    from wikiplugin.guard import contract
    if plugin is not None:
        monkeypatch.setattr(contract, "PLUGIN", posix(plugin))
    if not (gw / ".git").exists():
        git(gw, "init", "-q")
    data = json.dumps({"session_id": "t", "cwd": posix(cwd or gw), "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_input": {"command": command},
                       **({"agent_id": agent} if agent else {})})
    e = {"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw)}
    e.update(env or {})
    return guard_verdict(call_main(guard.main, None, env=e, input=data.encode("utf-8")))


def _cf_root(root, args="lint", py=PY):
    return py + "'%s/scripts/wiki.py' %s" % (root, args)


@pytest.mark.checks("call-form/root-own")
@pytest.mark.usefixtures("real_git")
def test_root_own(gw_git):
    assert _guard(gw_git, _cf_root(PLUGIN_P))[0] == "allow"


@pytest.mark.checks("call-form/root-slash-form-windows")
@pytest.mark.skipif(not IS_WIN, reason="Git Bash's /c/... form is Windows only")
def test_root_slash_form_windows(gw_git):
    """Git Bash's /c/... spelling of the plugin is refused: PowerShell would
    open \\c\\... on the current drive, another file."""
    from conftest import msys
    d, why = _guard(gw_git, _cf_root(msys(PLUGIN_P)))
    assert d == "deny" and "is not this plugin's wiki.py" in why


@pytest.mark.checks("call-form/root-case-linux")
@pytest.mark.skipif(IS_WIN, reason="case matters off Windows only")
def test_root_case_linux(gw_git):
    d, why = _guard(gw_git, _cf_root(PLUGIN_P.swapcase()))
    assert d == "deny" and "is not this plugin's wiki.py" in why


@pytest.mark.checks("call-form/root-case-windows")
@pytest.mark.skipif(not IS_WIN, reason="Windows paths ignore case")
def test_root_case_windows(gw_git):
    assert _guard(gw_git, _cf_root(PLUGIN_P.swapcase()))[0] == "allow"


@pytest.mark.checks("call-form/root-dotdot")
def test_root_dotdot(gw_git):
    """A root through .. names the folder but isn't one of its spellings."""
    d, why = _guard(gw_git, _cf_root(PLUGIN_P + "/../wiki"))
    assert d == "deny" and "is not this plugin's wiki.py" in why


@pytest.mark.parametrize("path,want", [
    pytest.param("/opt/plug/scripts/wiki.py", True, id="call-form/root-posix-exact"),
    pytest.param("/opt/plug/SCRIPTS/Wiki.py", False, id="call-form/root-posix-suffix-case"),
    pytest.param("/opt/plug\\scripts\\wiki.py", False, id="call-form/root-posix-suffix-backslash"),
    pytest.param("/opt/Plug/scripts/wiki.py", False, id="call-form/root-posix-folder-case"),
    pytest.param("/opt/plug/./scripts/wiki.py", False, id="call-form/root-posix-dot"),
])
def test_root_posix(path, want, monkeypatch):
    """Off Windows the whole path must be <plugin>/scripts/wiki.py exactly:
    case and backslashes name another file there (the Linux branch run
    on any system, os.name set to posix, the plugin /opt/plug)."""
    from wikiplugin.guard import hookjson
    call = hookjson.parse(json.dumps({"tool_name": "Bash", "tool_input": {"command": "x"}}).encode())
    ctx = guard.Context(call)
    ctx.plugin = "/opt/plug"
    monkeypatch.setattr(guard, "real_path", lambda p: p)
    monkeypatch.setattr(guard.os, "name", "posix")
    assert ctx.own_wiki_py(path) is want


@pytest.mark.parametrize("args", [
    pytest.param("lint --plugin plug", id="call-form/plugin-option"),
    pytest.param("sources --plugin=x list", id="call-form/plugin-option-value"),
    pytest.param("run codebase git.py code status --plugin", id="call-form/plugin-option-run"),
])
def test_plugin_option(args, gw_git):
    """--plugin, in any spelling, for any command: wiki.py's plugin is the
    folder it runs from, never one the call names."""
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, args))
    assert d == "deny" and "with --plugin" in why, why


# A bare -- (R1) moves the argv positions the guard reads: type and wrapper
# (run_problem, argv[2:4]), key and operation (wiki_form, argv[4:6]).
# wiki.py run drops one leading --, a wrapper may ignore one anywhere; the
# guard reads the fixed positions and fails closed on a -- there. code is
# the guard wiki's agent_only codebase instance (status is a main_op).
@pytest.mark.parametrize("args,main,sub,part", [
    pytest.param("run -- codebase git.py code grep ref 'x'", "deny", "deny", "invalid source type name '--'", id="call-form/double-dash-type"),
    pytest.param("run codebase -- git.py code status", "deny", "deny", "'--' is not a script", id="call-form/double-dash-wrapper"),
    pytest.param("run codebase git.py -- code grep ref 'x'", "deny", "allow", "'?' of git.py", id="call-form/double-dash-key"),
    pytest.param("run codebase git.py code -- status", "deny", "allow", "'?' of git.py", id="call-form/double-dash-op"),
    pytest.param("run codebase git.py code status --", "allow", "allow", None, id="call-form/double-dash-last"),
    pytest.param("run codebase git.py code grep ref -- 'x'", "deny", "allow", "'grep' of git.py", id="call-form/double-dash-arg"),
    pytest.param("save -- --check", "deny", "deny", "'--' is not --allow", id="call-form/double-dash-save"),
])
def test_double_dash(args, main, sub, part, gw_git):
    """In the main session no -- gets an agent_only operation past main_ops:
    the guard reads a -- as the key or operation, which fails closed. save's
    -- is the permission case (not --allow): refused."""
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, args))
    assert d == main and (part is None or part in why), why
    assert _guard(gw_git, _cf_root(PLUGIN_P, args), agent="a1")[0] == sub


# The call-form twins of test_guard's main-op-quoted and main-op-backslash
# (the plain .sh path, on the guard wiki's local agent_only type): a key or
# operation that isn't a plain word fails closed in the main session.
@pytest.mark.parametrize("args", [
    pytest.param("run codebase git.py 'code status' grep x", id="call-form/main-key-not-plain"),
    pytest.param("run codebase git.py code 'status grep' x", id="call-form/main-op-not-plain"),
    # A bare word may hold a / (a path); a key or an operation may not.
    pytest.param("run codebase git.py co/de status x", id="call-form/main-key-slash"),
    pytest.param("run codebase git.py code sta/tus x", id="call-form/main-op-slash"),
    pytest.param("run codebase git.py code/status status x", id="call-form/main-key-slash-op"),
])
def test_main_op_not_plain(args, gw_git):
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, args))
    assert d == "deny" and "'?' of git.py" in why, why
    assert _guard(gw_git, _cf_root(PLUGIN_P, args), agent="a1")[0] == "allow"


@pytest.mark.parametrize("args,part", [
    pytest.param("run code/base git.py code status", "invalid source type name 'code/base'",
                 id="call-form/type-slash"),
    pytest.param("run codebase sub/git.py code status", "'sub/git.py' is not a script of type 'codebase'",
                 id="call-form/wrapper-slash"),
    pytest.param("run codebase codebase/git.py code status", "is not a script of type 'codebase'",
                 id="call-form/wrapper-slash-type"),
])
def test_run_name_slash(args, part, gw_git):
    """A bare word may hold a / (a path); run's type and wrapper may not,
    in the main session or an agent's call."""
    for agent in (None, "a1"):
        d, why = _guard(gw_git, _cf_root(PLUGIN_P, args), agent=agent)
        assert d == "deny" and part in why, why


@pytest.mark.parametrize("args,main", [
    pytest.param("run codebase git.py code show ref app/src/Foo.java", "'show' of git.py", id="call-form/path-show"),
    pytest.param("run codebase git.py code log ref -n 5 -- app/x.md", "'log' of git.py", id="call-form/path-log"),
    pytest.param("run codebase git.py code grep ref Foo -- app/src docs/x.md", "'grep' of git.py",
                 id="call-form/path-grep"),
    pytest.param("ocr raw/scan.pdf eng", None, id="call-form/path-ocr"),
])
def test_bare_path(args, main, gw_git):
    """A path written bare passes as '<path>' does: an agent's call is
    allowed, and the main session keeps its main_ops rule."""
    quoted = " ".join("'%s'" % a if "/" in a else a for a in args.split(" "))
    assert quoted != args
    for form in (args, quoted):
        assert _guard(gw_git, _cf_root(PLUGIN_P, form), agent="a1")[0] == "allow", form
        d, why = _guard(gw_git, _cf_root(PLUGIN_P, form))
        assert d == "allow" if main is None else d == "deny" and main in why, (form, why)


@pytest.mark.parametrize("arg,part", [
    pytest.param("/etc/passwd", "starts with '/'", id="call-form/path-leading-slash"),
    pytest.param("ab:/c", "holds ':/'", id="call-form/path-colon-slash"),
    pytest.param("x=/y", "is not a plain word", id="call-form/path-equals-slash"),
    pytest.param("app/../x.md", "'..' segment", id="call-form/path-dotdot"),
])
def test_bare_path_refused(arg, part, gw_git):
    """What '<path>' may not be, a bare path may not be either (x=/y: no
    bare word holds "=", and 'x=/y' is refused too)."""
    for form in (arg, "'%s'" % arg):
        d, why = _guard(gw_git, _cf_root(PLUGIN_P, "run codebase git.py code show ref " + form), agent="a1")
        assert d == "deny" and "not in the call form" in why, (form, why)
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, "run codebase git.py code show ref " + arg), agent="a1")
    assert part in why, why


_PATFILE = (" For an argument that needs one (e.g. a regex): one -e per alternative for a | or a "
            "group, the source's case-insensitive flag for (?i) or its path filter for a regex on the "
            "path (no leading /) if it has them, else (an end anchor $, anything else) a pattern file, "
            "as codebase's SOURCE.md says.")


@pytest.mark.parametrize("args,hint", [
    pytest.param("run codebase git.py code grep ref 'Foo|Bar'",
                 _PATFILE, id="call-form/text-form-pattern-file"),
    pytest.param("run codebase git.py code grep ref 'Foo\\'",
                 _PATFILE, id="call-form/text-form-trailing-backslash"),
    pytest.param("run codebase git.py code grep ref -e '-x'", _PATFILE, id="call-form/text-form-leading-dash"),
    pytest.param("run codebase git.py code grep ref 'http://x'", _PATFILE, id="call-form/text-form-url"),
    pytest.param("run codebase git.py code grep ref '^/x'", _PATFILE, id="call-form/text-form-slash-rewrite"),
    pytest.param("run codebase git.py code grep ref '*dir*/x'", _PATFILE, id="call-form/text-form-path-regex"),
    pytest.param("run codebase git.py code grep ref '\\bkey:.value'", _PATFILE,
                 id="call-form/text-form-backslash-colon"),
    pytest.param("run local-folder read.py scans info '~x'",
                 " For an argument that needs one, see local-folder's SOURCE.md.", id="call-form/text-form-value-contract"),
    pytest.param("run codebase git.py code grep ref 'a/../b'", "'@<path>'.", id="call-form/text-form-dotdot"),
    pytest.param("run local-folder read.py scans info 'a(b'",
                 " For an argument that needs one, see local-folder's SOURCE.md.", id="call-form/text-form-contract"),
    pytest.param("run nosuch x.py k 'a|b'", "'@<path>'.", id="call-form/text-form-unknown-type"),
    pytest.param("lint 'a|b'", "'@<path>'.", id="call-form/text-form-not-run"),
    pytest.param("run codebase git.py code grep ref a|b", "'@<path>'.", id="call-form/text-form-unquoted"),
])
def test_text_form(args, hint, gw_git):
    """A run call's argument refused for a character or a value rule (a
    leading - @ ~ /, a :/ or =/, a / or \\ Git Bash rewrites) names the form to use,
    from the type's contract, in chained_message's words (form_hint): a
    pattern file only when the contract mentions pattern files. Other
    refusals keep their text."""
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, args))
    assert d == "deny" and why.endswith(hint), why


_REGEX_FORMS = doc_regex_forms()


@pytest.mark.parametrize("span", [pytest.param(k, id="call-form/doc-regex %s" % k) for k in _REGEX_FORMS])
def test_doc_regex_forms(span, gw_git):
    """Every regex form codebase's SOURCE.md documents passes the guard as
    an agent's call (git.py runs each in test_codebase_grep)."""
    args = " ".join("'%s'" % a if a[:1] != "-" and not re.fullmatch(r"[A-Za-z0-9_.:+%-]+", a) else a
                    for a in _REGEX_FORMS[span])
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, "run codebase git.py code " + args), agent="a1")
    assert d == "allow", (args, why)


def test_doc_regex_forms_found():
    """The paragraph still holds the forms (the parse found them)."""
    assert len(_REGEX_FORMS) >= 7 and "-e '[-]{2}'" in _REGEX_FORMS, _REGEX_FORMS


@pytest.mark.parametrize("arg,part", [
    pytest.param("'-{2}'", "starts with '-'", id="call-form/regex-dash"),
    pytest.param("'[/]x'", "holds a '/'", id="call-form/regex-bracket-slash"),
    pytest.param("'^/x'", "holds a '/'", id="call-form/regex-anchor-slash"),
    pytest.param("'~x'", "holds '~'", id="call-form/regex-tilde"),
    pytest.param("'/x'", "starts with '/'", id="call-form/regex-slash"),
    pytest.param("'http://x'", "holds ':/'", id="call-form/regex-url"),
    pytest.param("'a=/b'", "holds '=/'", id="call-form/regex-eq-slash"),
    pytest.param("'a\\'", "ends with '\\'", id="call-form/regex-backslash-end"),
    pytest.param("'\\w+:.'", "holds a '\\' and a ':'", id="call-form/regex-backslash-colon"),
    pytest.param("'\\bkey:value'", "one written '[:]'", id="call-form/regex-backslash-colon-word"),
])
def test_doc_regex_refused(arg, part, gw_git):
    """What SOURCE.md says the call form refuses is refused, naming the
    pattern file (text_form)."""
    d, why = _guard(gw_git, _cf_root(PLUGIN_P, "run codebase git.py code grep ref -e " + arg), agent="a1")
    assert d == "deny" and part in why and why.endswith(_PATFILE), why


@pytest.mark.checks("call-form/root-realpath-link")
def test_root_realpath_link(tmp_path, gw_git, monkeypatch):
    """The plugin run through a link (symlink, or a junction on Windows):
    its realpath is its folder too; a sibling of either is not."""
    real = _place(tmp_path / "pl-real" / "wiki")
    _link(real, tmp_path / "pl-link")
    link = posix(tmp_path / "pl-link")
    for root, want in ((link, "allow"), (posix(real), "allow"), (posix(tmp_path / "pl-other"), "deny")):
        assert _guard(gw_git, _cf_root(root), plugin=link, monkeypatch=monkeypatch)[0] == want, root


@pytest.mark.checks("call-form/root-realpath-8dot3")
@pytest.mark.skipif(not IS_WIN, reason="8.3 names are Windows only")
def test_root_realpath_short(short_names_tmp, gw_git, monkeypatch):
    """The plugin run as an 8.3 folder (CLAUDE_PLUGIN_ROOT as Copilot gives
    it): that form and its realpath, the long one, are both this plugin's.
    Run as the long form, the 8.3 one is not: the guard resolves the
    plugin's path, never the call's (a link the session made)."""
    lp, sp = _long_short(_place(short_names_tmp("cf-short") / "plugin folder long" / "wiki"))
    for plugin, root, want in ((sp, sp, "allow"), (sp, lp, "allow"), (lp, lp, "allow"), (lp, sp, "deny")):
        assert _guard(gw_git, _cf_root(root), plugin=plugin, monkeypatch=monkeypatch)[0] == want, (plugin, root)


@pytest.mark.checks("call-form/cwd-subfolder")
@pytest.mark.usefixtures("real_git")
def test_cwd_subfolder(gw):  # noqa: F811
    """A call from a folder inside the wiki: its git top level is the wiki."""
    (gw / "wiki").mkdir(exist_ok=True)
    assert _guard(gw, _cf_root(PLUGIN_P), cwd=gw / "wiki")[0] == "allow"


@pytest.mark.checks("call-form/cwd-other-repo")
@pytest.mark.usefixtures("real_git")
def test_cwd_other_repo(tmp_path, gw_git):
    """A call from another git repository: wiki.py would read that one's
    sources, not the wiki's the guard checked."""
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    d, why = _guard(gw_git, _cf_root(PLUGIN_P), cwd=other)
    assert d == "deny" and "which is not in this wiki" in why


@pytest.mark.checks("call-form/cwd-no-project-dir")
@pytest.mark.usefixtures("real_git")
def test_cwd_no_project_dir(gw_git):
    """Without CLAUDE_PROJECT_DIR (Copilot) the wiki is the cwd's git top level."""
    assert _guard(gw_git, _cf_root(PLUGIN_P), env={"CLAUDE_PROJECT_DIR": None})[0] == "allow"


@pytest.mark.checks("call-form/broken-sources-diagnostic")
def test_broken_sources(gw):  # noqa: F811
    """While a source file can't be used: sources list/show/contract in the
    call form still runs (diagnostic_ok); any other call is refused with
    the broken file's message."""
    write(gw / ".claude/sources/instances/bad.md", "no frontmatter\n")
    for args, want in (("sources list", "allow"), ("sources show gmail", "allow"),
                       ("sources contract codebase", "allow"), ("sources due", "deny"), ("lint", "deny")):
        d, why = _guard(gw, _cf_root(PLUGIN_P, args))
        assert d == want, (args, why)
        if want == "deny":
            assert "can't be used" in why


@pytest.mark.checks("call-form/run-py-wrapper")
def test_run_py_wrapper(gw):  # noqa: F811
    """run of a local type's .py wrapper its contract lists is allowed (the
    guard checks scripts: as wiki.py does; validation.py accepts only .sh until
    phase 2); a .py it doesn't list is refused."""
    write(gw / ".claude/sources/types/pytype/SOURCE.md",
          "---\ntype: pytype\naccess: script\nscripts:\n  - read.py\n---\n")
    assert _guard(gw, _cf_root(PLUGIN_P, "run pytype read.py x"))[0] == "allow"
    d, why = _guard(gw, _cf_root(PLUGIN_P, "run pytype other.py x"))
    assert d == "deny" and "is not a script of type 'pytype'" in why


@pytest.mark.checks("call-form/run-local-shadows-standard")
def test_run_local_shadows(gw):  # noqa: F811
    write(gw / ".claude/sources/types/codebase/SOURCE.md",
          "---\ntype: codebase\naccess: script\nscripts:\n  - git.py\n---\n")
    d, why = _guard(gw, _cf_root(PLUGIN_P, "run codebase git.py code status"))
    assert d == "deny" and "shadows the standard type" in why


@pytest.mark.checks("call-form/no-allow-for-plain-call", "call-form/old-form-refused")
def test_no_allow_for_plain_call(gw_git):
    """A plain wrapper call (a local type's .sh) passes silently: no JSON
    allow for it. The old .sh form of a core script is refused, naming the
    call form."""
    assert _guard(gw_git, "bash .claude/sources/types/bookish/fetch.sh books list") == ("allow", None)
    d, why = _guard(gw_git, "bash %s/scripts/lint.sh" % PLUGIN_P)
    assert d == "deny" and "{wiki} lint <arguments>" in why, why


@pytest.mark.checks("call-form/not-triggered")
def test_not_triggered(gw_git):
    """A command naming wiki.py without /scripts/ before it isn't judged as a
    call (an ordinary command; no allow)."""
    assert _guard(gw_git, "python3 wiki.py lint") == ("allow", None)


# --- end to end: the shells ------------------------------------------------

ECHO = 'import json, sys\nsys.stdout.buffer.write(json.dumps(sys.argv[1:]).encode("ascii") + b"\\n")\n'
INTERP = "py -3" if IS_WIN else "python3"
# The allow-list's ASCII characters, each before /x (M1): the accepted ones
# must arrive unchanged.
M1_CHARS = sorted(guard._CF_TEXT_ASCII)

# Counterexamples: (id, arguments after the root, the literal argv after the
# script path, the shells whose argv differs from it). The grammar refuses
# each; e2e checks the divergence on the tagged shells present.
COUNTER = [
    ("typographic-double-quotes", 'lint "x\u201c; Write-Output INJECTED; \u201cy"',
     ["lint", "x\u201c; Write-Output INJECTED; \u201cy"], {"pwsh"}),
    ("typographic-single-quotes", "lint 'x\u2019; Write-Output INJECTED; \u2018y'",
     ["lint", "x\u2019; Write-Output INJECTED; \u2018y"], {"pwsh"}),
    # pwsh 7.7 on Windows expands ~ too; older ones don't, so it isn't tagged.
    ("tilde", "lint ~/x", ["lint", "~/x"], {"bash", "gitbash"}),
    ("dash-dot", "lint -a.b", ["lint", "-a.b"], {"pwsh"}),
    ("dash-comma", "lint -ab,c", ["lint", "-ab,c"], {"pwsh"}),
    ("backslash-in-double-quotes", 'lint "a\\\\b"', ["lint", "a\\\\b"], {"bash", "gitbash"}),
    ("api-path", "lint '/api/v1'", ["lint", "/api/v1"], {"gitbash"}),
    ("key-slash", "lint 'k=/v'", ["lint", "k=/v"], {"gitbash"}),
    ("option-slash", "lint --opt=/x", ["lint", "--opt=/x"], {"gitbash"}),
    ("bare-at", "lint @x", ["lint", "@x"], {"pwsh"}),
    ("dotdot", "lint '../x.md'", ["lint", "../x.md"], set()),
    ("empty-quotes", "lint ''", ["lint", ""], set()),
    ("dollar", "lint $HOME", ["lint", "$HOME"], {"bash", "gitbash", "pwsh"}),
    ("semicolon", "lint x;echo INJECTED", ["lint", "x;echo", "INJECTED"], {"bash", "gitbash", "pwsh"}),
    ("tab", "lint 'a\tb'", ["lint", "a b"], {"bash", "gitbash", "pwsh"}),
    ("m1-hash", "lint '#/x'", ["lint", "#/x"], {"gitbash"}),
    ("m1-plus", "lint '+/x'", ["lint", "+/x"], {"gitbash"}),
    ("m1-underscore", "lint '_/x'", ["lint", "_/x"], {"gitbash"}),
    ("m1-comma", "lint ',/x'", ["lint", ",/x"], {"gitbash"}),
    ("m1-percent", "lint '%/x'", ["lint", "%/x"], {"gitbash"}),
    ("m1-equals", "lint '=/x'", ["lint", "=/x"], {"gitbash"}),
    ("m1-at", "lint '@/x'", ["lint", "@/x"], {"gitbash"}),
    ("m1-equals-plus", "lint '=+/x'", ["lint", "=+/x"], {"gitbash"}),
    ("m1-colon", "lint ':/x'", ["lint", ":/x"], set()),
    ("m1-star", "lint '*/x'", ["lint", "*/x"], set()),
]


@pytest.mark.parametrize("args,literal", [pytest.param(a, lit, id="call-form/counterexample-" + n)
                                          for n, a, lit, _ in COUNTER])
def test_counterexample_refused(args, literal):
    """The grammar refuses every counterexample (the guard's tab check:
    hookjson turns the tab into a space first, so the parser sees literal)."""
    command = cf(args)
    if "\t" in command:
        command = command.replace("\t", " ")
        assert guard.parse_call_form(command)[0] == ["/p/scripts/wiki.py"] + literal
        return
    assert guard.parse_call_form(command)[0] is None


def _fixture_commands():
    """Each allow-wiki- fixture's command (once)."""
    out = []
    for f in sorted(FIXTURES.glob("allow-wiki-*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))["tool_input"]["command"]
        if c not in out:
            out.append(c)
    return out


def _with_echo(command, echo):
    """command with the echo plugin's wiki.py as its root and this system's
    Python as its interpreter."""
    for root in ("'@PLUGIN_DRIVE@/scripts/wiki.py'", "@PLUGIN_DRIVE@/scripts/wiki.py", ROOT):
        command = command.replace(root, "'%s'" % echo)
    for py in ("py -3 ", "python3 "):
        if command.startswith(py):
            command = INTERP + " " + command[len(py):]
    return command


# A shared call's longest command line (with a short root): a quarter of
# what Windows takes, 32,767 characters, since Git Bash and the py launcher
# each write it anew.
CALL_MAX = 8000
# The units whose place in the line is their point, a call each: an option,
# a -- (first and last), spaces around the words.
ALONE = ("options", "double-dash", "spaces")


def _case(name, args):
    """One accepted text: (name, args as they follow the root, the parser's
    argv after the script path)."""
    argv, why = guard.parse_call_form(cf(args))
    assert argv is not None, (name, args, why)
    return name, args, argv[1:]


def _call(cases):
    """The arguments of one call with every case's text, in order."""
    return " ".join(args for _, args, _ in cases)


def _calls(cases, head=()):
    """cases in as few calls as CALL_MAX allows, each a list of cases that
    starts with head's. Nothing follows a case that holds a bare --, which
    changes how PowerShell reads the words after it; those come last."""
    out, room = [], 0
    for c in sorted(cases, key=lambda c: "--" in c[2]):
        if not out or len(c[1]) + 1 > room or "--" in out[-1][-1][2]:
            out.append(list(head))
            room = CALL_MAX - len(cf(_call(head)))
        out[-1].append(c)
        room -= len(c[1]) + 1
    for call in out:
        # Joining changes no word: the parser reads the call as its cases.
        assert guard.parse_call_form(cf(_call(call)))[0][1:] == [w for c in call for w in c[2]]
    return out


LINT = _case("lint", "lint")


def _words(texts):
    """Calls of lint with each text (a word or a '<text>') as an argument,
    those the grammar accepts."""
    cases = []
    for t in texts:
        argv = guard.parse_call_form(cf("lint " + t))[0]
        if argv is not None:
            cases.append((t, t, argv[2:]))
    return _calls(cases, [LINT])


def _unit_calls():
    """The grammar's units: ALONE's a call each, the others joined."""
    units = [_case(n, a) for n, a, _ in ACCEPTED]
    return [[u] for u in units if u[0] in ALONE] + _calls([u for u in units if u[0] not in ALONE])


def _fixture_calls():
    """The arguments of each allow-wiki- fixture's command."""
    start, cases = _with_echo(cf(""), "/p/scripts/wiki.py"), []
    for c in _fixture_commands():
        e = _with_echo(c, "/p/scripts/wiki.py")
        assert e.startswith(start), c
        cases.append(_case(c, e[len(start):]))
    return _calls(cases)


# Every text of up to 4 characters holding a "/" or a "\" (a "/" to Git
# Bash) over these (the allow-list's ASCII punctuation, R1's ^ \ { } among
# them, space, a letter, a digit) that the grammar accepts: Git Bash and
# bash must pass each unchanged (pwsh passes '...' as written). Also the
# 5-character texts holding a "\" over PATH_LIST_ALPHABET (a review of K2
# found '\w:.x' arriving as \w;.x there), and the texts of up to 5
# PATH_LIST_UNITS holding a "\" and the "[:]" that carries a colon past the
# rule.
SLASH_ALPHABET = "aC1:.,@=+%_-# *?[]/^\\{}"
PATH_LIST_ALPHABET = "a.\\:=,/"
PATH_LIST_UNITS = ("a", "C", ".", "\\", ":", "=", ",", "[:]", " ")


def _slash_texts():
    for n in range(1, 5):
        for t in itertools.product(SLASH_ALPHABET, repeat=n):
            yield "".join(t)
    for t in itertools.product(PATH_LIST_ALPHABET, repeat=5):
        if "\\" in t:
            yield "".join(t)
    for n in range(2, 6):
        for t in itertools.product(PATH_LIST_UNITS, repeat=n):
            if "\\" in t and "[:]" in t:
                yield "".join(t)


def _slash_calls():
    return _words("'%s'" % t for t in dict.fromkeys(_slash_texts()) if "/" in t or "\\" in t)


def _shells():
    """(name, argv to run a script file) for each shell present: bash
    (Linux) or Git Bash (Windows), and pwsh (required on Windows)."""
    out = [("gitbash" if IS_WIN else "bash", lambda f: [BASH, posix(f)])]
    pwsh = shutil.which("pwsh")
    if pwsh is None and IS_WIN:
        pytest.fail("pwsh (PowerShell 7) not on PATH")
    if pwsh is not None:
        out.append(("pwsh", lambda f: [pwsh, "-NoProfile", "-NonInteractive", "-File", posix(f)]))
    return out


def _quote(shell, s):
    """s as one single-quoted word for eval (bash) or Invoke-Expression (pwsh)."""
    if shell == "pwsh":
        return "'" + s.replace("'", "''") + "'"
    return "'" + s.replace("'", "'\\''") + "'"


def _run_script(shell, argv_of, lines, path):
    """Run the cases [(id, line)] as one script, written to path (.ps1 added
    for pwsh, .sh else); {id: output lines}."""
    body = "".join("echo '@@ %s'\n%s\n" % (n, line) for n, line in lines) + "echo '@@ end'\n"
    f = write(str(path) + (".ps1" if shell == "pwsh" else ".sh"), body)
    # The real Python, PATH as the environment has it (no shim, M6).
    r = subprocess.run(argv_of(f), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=dict(os.environ), timeout=600)
    out, cur = {}, None
    for ln in r.stdout.decode("utf-8", errors="replace").replace("\r", "").split("\n"):
        if ln.startswith("@@ "):
            cur = ln[3:]
            out[cur] = []
        elif cur is not None and ln:
            out[cur].append(ln)
    if "end" not in out:  # the script stopped: its last output says where
        print(shell, "stopped:", r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    return out


def _culprits(call, passes, most=5):
    """The parts of a failing call that are at fault, at most `most`: each a
    case alone, or cases that fail only together. passes(cases): whether a
    call of just these gives the parser's argv."""
    half = len(call) // 2
    out = []
    for part in (call[:half], call[half:]) if half else ():
        if len(out) < most and not passes(part):
            out += _culprits(part, passes, most - len(out))
    return out or [call]


class ShellRuns:
    """The cases of this mode, one script per shell present: .calls {group:
    its calls}, each call as the grammar accepts it (a-<group>-<i>); each
    counterexample in the shells it is tagged with (c-<id>), through eval or
    Invoke-Expression. .runs: {shell: {case id: output lines}}."""

    def __init__(self, folder, e2e):
        self.folder, self.n = folder, 0
        self.echo = posix(write(folder / "echo plug" / "scripts" / "wiki.py", ECHO))
        self.calls = {"unit": _unit_calls()}
        if e2e:
            self.calls.update(fixture=_fixture_calls(), m1=_words("'%s/x'" % c for c in M1_CHARS),
                              word=_words(_slash_words()), slash=_slash_calls())
        self.shells = dict(_shells())
        self.runs = {}
        for shell in self.shells:
            lines = [("a-%s-%d" % (g, i), self.command(call)) for g, calls in self.calls.items()
                     # pwsh passes '...' as written: no slash texts there.
                     if (g, shell) != ("slash", "pwsh") for i, call in enumerate(calls)]
            run = "try { Invoke-Expression %s } catch { echo 'error' }" if shell == "pwsh" else "eval %s"
            lines += [("c-" + n, run % _quote(shell, self.command([(n, a, None)])))
                      for n, a, _, tags in COUNTER if shell in tags]
            self.runs[shell] = self.script(shell, lines)

    def command(self, call):
        return _with_echo(cf(_call(call)), self.echo)

    def script(self, shell, lines):
        self.n += 1
        return _run_script(shell, self.shells[shell], lines, self.folder / ("%s%d" % (shell, self.n)))

    def check(self, *groups):
        """Fail when a case of groups didn't give wiki.py the parser's argv in
        a shell that ran it, naming the case (the first five): a failing call
        is run again in halves (_culprits)."""
        bad = []
        for shell, got in self.runs.items():
            def alone(call, shell=shell):
                return self.script(shell, [("x", self.command(call))]).get("x")
            ran = [("%s-%d" % (g, i), call) for g in groups if (g, shell) != ("slash", "pwsh")
                   for i, call in enumerate(self.calls[g])]
            for name, call in ran:
                if got.get("a-" + name) != _printed(call) and len(bad) < 5:
                    bad += ["%s, %s: %s\n  want %s\n  got  %s" % (shell, name, [c[0] for c in part], _printed(part), alone(part))
                            for part in _culprits(call, lambda p, alone=alone: alone(p) == _printed(p))]
        if bad:
            pytest.fail("\n".join(bad), pytrace=False)


def _printed(call):
    """What the echo plugin prints for the call: the parser's argv, one line."""
    return [json.dumps([w for c in call for w in c[2]])]


@pytest.fixture(scope="module")
def shell_runs(tmp_path_factory, e2e):
    if shutil.which("py" if IS_WIN else "python3") is None:
        pytest.fail("%s not on PATH: the hooks and the call form need it" % INTERP)
    return ShellRuns(tmp_path_factory.mktemp("cf"), e2e)


@pytest.mark.checks("call-form/e2e-names-the-case")
def test_culprits():
    """A shared call that fails names the case at fault, or the smallest
    part that fails only as a whole; a broken shell stops after five."""
    call = list("abcdefg")
    assert _culprits(call, lambda p: "c" not in p) == [["c"]]
    assert _culprits(call, lambda p: not {"b", "g"} & set(p)) == [["b"], ["g"]]
    assert _culprits(call, lambda p: not {"a", "c"} <= set(p)) == [["a", "b", "c"]]
    assert _culprits(call, lambda p: False) == [["a"], ["b"], ["c"], ["d"], ["e"]]


@pytest.mark.checks("call-form/e2e-accepted")
def test_e2e_accepted(shell_runs):
    """Every unit of the grammar gives wiki.py the parser's argv in each shell."""
    calls = shell_runs.calls["unit"]
    assert sorted(c[0] for call in calls for c in call) == sorted(n for n, _, _ in ACCEPTED)
    assert {call[0][0] for call in calls if len(call) == 1} >= set(ALONE)
    shell_runs.check("unit")


@pytest.mark.e2e_only("a sweep: every allow-wiki- fixture's command and M1's generated texts")
@pytest.mark.checks("call-form/e2e-fixtures")
def test_e2e_fixtures(shell_runs):
    """Every allow-wiki- fixture's command, every M1 text the grammar
    accepts, and every bare word of up to 4 characters holding a "/" that
    it accepts (_slash_words), gives wiki.py the parser's argv in each
    shell."""
    n = {g: sum(c is not LINT for call in shell_runs.calls[g] for c in call) for g in ("fixture", "m1", "word")}
    assert n["fixture"] == len(_fixture_commands()) and n["m1"] > 40 and n["word"] > 500, n
    shell_runs.check("fixture", "m1", "word")


@pytest.mark.e2e_only("a sweep: every short text holding a slash")
@pytest.mark.checks("call-form/e2e-slash-texts")
def test_e2e_slash_texts(shell_runs):
    """Every accepted text of up to 4 characters holding a "/" or a "\\"
    (over SLASH_ALPHABET), and the longer ones of _slash_texts, reaches
    wiki.py unchanged through bash or Git Bash."""
    texts = {w for call in shell_runs.calls["slash"] for c in call[1:] for w in c[2]}
    assert len(texts) > 30000 and sum(1 for a in texts if "[:]" in a) > 1000
    assert {"a/C", "a\\C", "C:\\a", "\\a[:]."} <= texts
    shell_runs.check("slash")


@pytest.mark.checks("call-form/e2e-counterexamples")
def test_e2e_counterexamples(shell_runs):
    """Each counterexample's argv differs from its literal reading on the
    shells it is tagged with (those present)."""
    for shell, got in shell_runs.runs.items():
        tagged = [(n, lit) for n, _, lit, tags in COUNTER if shell in tags]
        assert tagged and "end" in got and all("c-" + n in got for n, _ in tagged), (shell, sorted(got))
        same = [(n, got["c-" + n]) for n, lit in tagged if got["c-" + n] == [json.dumps(lit)]]
        assert not same, (shell, same)
