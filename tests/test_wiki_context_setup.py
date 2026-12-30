"""wc_setup.py: `setup`'s lines, whole for each system, what it refuses and
the Python it names; the printed lines through the real shells to stand-ins
for the clients that write down their arguments; and `check`'s registrations
and plugin settings from made-up settings files. Every run has a temporary home."""

import importlib
import json
import shutil
import sys
from dataclasses import replace

import pytest

from conftest import IS_WIN, call_main, git, posix, write
from wiki_context_story import WC, WIKI_NAME, built_wiki, wiki_copy  # noqa: F401  (fixtures)

wc_cli, wc_git, wc_pages, wc_serve, wc_setup, wiki_context = map(importlib.import_module, (
    "wc_cli", "wc_git", "wc_pages", "wc_serve", "wc_setup", "wiki_context"))

SCRIPT = "C:/src/wiki-tools" + wc_setup.TAIL
COMMIT = wc_pages.Commit("0123456789abcdef0123456789abcdef01234567", "2026-02-20")
SETUP = wc_serve.Setup(wikis=("C:/wikis/team wiki",), repos=("example/shop",))
SECRET = "s3cret-of-another-server"


def p(id_, *values, **more):
    return pytest.param(*values, id="wiki-context/" + id_, **more)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(folder))
    return folder


# --- the lines -----------------------------------------------------------------------------

@pytest.mark.parametrize("word,windows,elsewhere", [
    p("line-bare", "C:/src/a_b-c.d/x=1@2", "C:/src/a_b-c.d/x=1@2", "C:/src/a_b-c.d/x=1@2"),
    p("line-option", "--wiki", "--wiki", "--wiki"),
    p("line-dashes", "--", '"--"', "--"),
    p("line-space", "C:/team wiki", '"C:/team wiki"', "'C:/team wiki'"),
    p("line-at", "@x", '"@x"', "@x"),
    p("line-signs", "a&(b),c;d'e", '"a&(b),c;d\'e"', "'a&(b),c;d'\"'\"'e'"),
    p("line-ref", "HEAD~1^2", None, "'HEAD~1^2'"),
    p("line-not-ascii", "Størrelser", '"Størrelser"', "'Størrelser'"),
    p("line-dollar", "a$b", None, "'a$b'"),
])
def test_line(word, windows, elsewhere):
    assert wc_setup.line(["x", word], windows=False) == f"x {elsewhere}"
    if windows is not None:  # else refused before it gets here
        assert wc_setup.line(["x", word], windows=True) == f"x {windows}"


@pytest.mark.parametrize("value,want", [
    p("unwritable-none", "C:/a (b) & c's, d;e/~#{x}æ\\y", ""),
    p("unwritable-quote", 'a"$', '"'), p("unwritable-dollar", "a$b%", "$"), p("unwritable-backtick", "a`b", "`"),
    p("unwritable-percent", "%TEMP%", "%"), p("unwritable-exclamation", "a!", "!"),
    p("unwritable-curly-open", "a\u201cb", "\u201c"), p("unwritable-curly-close", "a\u201db", "\u201d"),
    p("unwritable-curly-low", "a\u201eb", "\u201e"), p("unwritable-control", "a\tb", "\t"),
    p("unwritable-caret", "HEAD~1^2", "^"), p("unwritable-pipe", "a|b", "|"),
    p("unwritable-less", "a<b", "<"), p("unwritable-greater", "a>b", ">"),
    p("unwritable-newline", "a\n", "\n"), p("unwritable-last-backslash", "a\\b\\", "\\"),
])
def test_unwritable(value, want):
    assert wc_setup.unwritable(value) == want


@pytest.mark.parametrize("windows,works,executable,want", [
    p("python-windows", True, True, "C:\\Py\\python.exe", ("py", "-3")),
    p("python-windows-none", True, False, "C:\\Py\\python.exe", ("C:/Py/python.exe",)),
    p("python-elsewhere", False, True, "/opt/py/bin/python", ("python3",)),
    p("python-elsewhere-none", False, False, "/opt/p\\y/bin/python", ("/opt/p\\y/bin/python",)),
])
def test_python(windows, works, executable, want):
    asked = []
    got = wc_setup.python(windows, lambda words: asked.append(words) or works, executable)
    assert (got, asked) == (want, [("py", "-3") if windows else ("python3",)])


@pytest.mark.checks("wiki-context/python-usable")
def test_usable(monkeypatch):
    """By its absolute path, and only a Python new enough."""
    ran = []

    def run(argv):
        ran.append(argv)
        try:
            exec(argv[-1])
        except SystemExit as e:
            return wc_git.Ran(int(e.code), b"", b"")

    monkeypatch.setattr(wc_git, "tool_path", lambda name: f"/bin/{name}" if name == "py" else None)
    monkeypatch.setattr(wc_git, "run", run)
    assert wc_setup.usable(("py", "-3")) and not wc_setup.usable(("python3",))
    assert [argv[:3] for argv in ran] == [["/bin/py", "-3", "-c"]]
    monkeypatch.setattr(sys, "version_info", (3, 10, 4, "final", 0))
    assert not wc_setup.usable(("py", "-3"))


WINDOWS = """\
Nothing was changed: run the lines you want yourself.
wiki: C:/wikis/team wiki at 0123456789ab (2026-02-20)
answers only in: example/shop

Claude Code (PowerShell, cmd or Git Bash); the first line only when it doesn't know the marketplace wiki-tools yet:
  claude plugin marketplace add C:/src/wiki-tools
  claude plugin install wiki-context-mcp@wiki-tools --scope user --config "wikis=C:/wikis/team wiki" \
--config repos=example/shop
If you once registered the server with `claude mcp add`, remove that, or it runs twice:
  claude mcp remove --scope user wiki-context

Copilot CLI (PowerShell, cmd or Git Bash); the first line only when it doesn't know the marketplace wiki-tools yet:
  copilot plugin marketplace add C:/src/wiki-tools
  copilot plugin install wiki-context-mcp@wiki-tools
  copilot mcp add wiki-context "--" @SERVER@
If you start it as `gh copilot`:
  gh copilot "--" plugin marketplace add C:/src/wiki-tools
  gh copilot "--" plugin install wiki-context-mcp@wiki-tools
  gh copilot "--" mcp add wiki-context "--" @SERVER@
`mcp add` refuses a name that is already there. Remove it first:
  copilot mcp remove wiki-context
Copilot CLI, for one session: save the next line as a file and start `copilot --additional-mcp-config "@<file>"`:
  {"mcpServers": {"wiki-context": {"type": "local", "command": "py", "args": ["-3", "-I", "-S", "-X", "utf8", \
"@SCRIPT@", "serve", "--wiki", "C:/wikis/team wiki", "--repo", "example/shop"], "tools": ["*"]}}}

Then start a new session. To check the wiki and the registrations later:
  py -3 -I -S -X utf8 @SCRIPT@ check --wiki "C:/wikis/team wiki"
""".replace("@SERVER@", 'py -3 -I -S -X utf8 @SCRIPT@ serve --wiki "C:/wikis/team wiki" --repo example/shop'
            ).replace("@SCRIPT@", "C:/src/wiki-tools/plugins/wiki-context-mcp/server/wiki_context.py")

ELSEWHERE = """\
Nothing was changed: run the lines you want yourself.
wiki: /srv/shop wiki at 0123456789ab (2026-02-20), cited as Wiki shop-wiki
wiki: /srv/till-wiki at fedcba987654 (2026-03-01), cited as Wiki till-wiki
answers only in: example/shop, till

Claude Code; the first line only when it doesn't know the marketplace wiki-tools yet:
  claude plugin marketplace add /opt/wiki-tools
  claude plugin install wiki-context-mcp@wiki-tools --scope user --config 'wikis=/srv/shop wiki,/srv/till-wiki' \
--config repos=example/shop,till --config python=python3
If you once registered the server with `claude mcp add`, remove that, or it runs twice:
  claude mcp remove --scope user wiki-context

Copilot CLI; the first line only when it doesn't know the marketplace wiki-tools yet:
  copilot plugin marketplace add /opt/wiki-tools
  copilot plugin install wiki-context-mcp@wiki-tools
  copilot mcp add wiki-context -- @SERVER@
If you start it as `gh copilot`:
  gh copilot -- plugin marketplace add /opt/wiki-tools
  gh copilot -- plugin install wiki-context-mcp@wiki-tools
  gh copilot -- mcp add wiki-context -- @SERVER@
`mcp add` refuses a name that is already there. Remove it first:
  copilot mcp remove wiki-context
Copilot CLI, for one session: save the next line as a file and start `copilot --additional-mcp-config "@<file>"`:
  {"mcpServers": {"wiki-context": {"type": "local", "command": "python3", "args": ["-I", "-S", "-X", "utf8", \
"@SCRIPT@", "serve", "--wiki", "/srv/shop wiki", "--wiki", "/srv/till-wiki", "--repo", "example/shop", \
"--repo", "till"], "tools": ["*"]}}}

Then start a new session. To check the wiki and the registrations later:
  python3 -I -S -X utf8 @SCRIPT@ check --wiki '/srv/shop wiki' --wiki /srv/till-wiki
""".replace("@SERVER@", "python3 -I -S -X utf8 @SCRIPT@ serve --wiki '/srv/shop wiki' --wiki /srv/till-wiki "
                        "--repo example/shop --repo till"
            ).replace("@SCRIPT@", "/opt/wiki-tools/plugins/wiki-context-mcp/server/wiki_context.py")


def said(setup=SETUP, python=("py", "-3"), script=SCRIPT, windows=True):
    return wc_setup.text(wc_setup.Plan(python, script, setup, (COMMIT,) * len(setup.wikis)), windows).splitlines()


@pytest.mark.checks("wiki-context/setup-text-windows")
def test_text_windows():
    assert wc_setup.text(wc_setup.Plan(("py", "-3"), SCRIPT, SETUP, (COMMIT,)), windows=True) == WINDOWS


@pytest.mark.checks("wiki-context/setup-text-elsewhere")
def test_text_elsewhere():
    """Two wikis, each with its commit and the name citations give it."""
    setup = wc_serve.Setup(("/srv/shop wiki", "/srv/till-wiki"), repos=("example/shop", "till"))
    later = wc_pages.Commit("fedcba9876543210fedcba9876543210fedcba98", "2026-03-01")
    plan = wc_setup.Plan(("python3",), "/opt/wiki-tools" + wc_setup.TAIL, setup, (COMMIT, later))
    assert wc_setup.text(plan, windows=False) == ELSEWHERE


@pytest.mark.parametrize("changed,options", [
    p("setup-text-ref", {"ref": "origin/main"}, " --ref origin/main"),
    p("setup-text-cite-key", {"cite_key": "shop"}, " --cite-key shop"),
    p("setup-text-ref-and-cite-key", {"ref": "origin/main", "cite_key": "shop"}, " --ref origin/main --cite-key shop"),
])
def test_text_no_setting(changed, options):
    """The plugin can't carry them: said below its line; the other lines have them."""
    lines = said(replace(SETUP, **changed))
    at = next(n for n, ln in enumerate(lines) if ln.startswith("  claude plugin install"))
    assert "origin/main" not in lines[at] and lines[at + 1] == (
        "The plugin has no setting for --ref or --cite-key: Claude Code then reads HEAD, and cites one wiki as Wiki team; "
        'to set them, register the server by hand: docs/wiki-context.md, "By hand"')
    assert all(ln.endswith(options) for ln in lines if " mcp add wiki-context " in ln)
    assert lines[-1].endswith(" --ref origin/main") == ("ref" in changed)


@pytest.mark.parametrize("changed", [
    p("setup-text-comma-wiki", {"wikis": ("C:/a", "C:/b, c")}), p("setup-text-comma-repo", {"repos": ("a/b,c",)}),
])
def test_text_comma(changed):
    """Nor a value with a comma: no line for Claude Code, all for Copilot CLI."""
    lines = said(replace(SETUP, **changed, ref="main"))
    at = lines.index("Claude Code:")
    assert lines[at + 1] == (
        "  not possible: the plugin's settings are split at commas, and a value has one; "
        'instead, register the server by hand: docs/wiki-context.md, "By hand"')
    assert lines[at + 2] == ""
    assert not [ln for ln in lines if ln.startswith("  claude ")]
    assert len([ln for ln in lines if ln.startswith(("  copilot ", "  gh "))]) == 7


@pytest.mark.parametrize("script,want", [
    p("marketplace-clone", "/opt/my tools/plugins/wiki-context-mcp/server/wiki_context.py", "/opt/my tools"),
    p("marketplace-installed-copy", "/c/plugins/cache/wiki-tools/wiki-context-mcp/0.1/server/wiki_context.py",
      "draitchbar/wiki-tools"),
])
def test_marketplace(script, want):
    assert wc_setup.marketplace(script) == want


@pytest.mark.checks("wiki-context/setup-text-quoted-python")
def test_text_quoted_python():
    """An absolute Python is the plugin's setting too. PowerShell takes a line
    that starts with a quote for a text, not a command."""
    python = "C:/Program Files/Python/python.exe"
    lines = said(python=(python,))
    assert next(ln for ln in lines if ln.startswith("  claude plugin install")).endswith(f' --config "python={python}"')
    assert lines[-2].startswith(f'  "{python}" -I -S')
    assert lines[-1] == "  In PowerShell, put & and a space before it."


# --- refusals ------------------------------------------------------------------------------

def unlike(what, character, fix="use a value without it"):
    return f"{what} has the character {character}, which PowerShell, cmd and Git Bash don't read alike: {fix}"


NO_NAME = '--repo "/" names no repository'
CITE_KEY = "--cite-key is refused: letters, digits, '.', '_' and '-' only"
CLASH = "--wiki gives two wikis the cite key A: rename one of the folders"


@pytest.mark.parametrize("changed,windows,elsewhere", [
    p("refusal-none", {}, "", ""),
    p("refusal-wiki", {"wikis": ("C:/a$b",)}, unlike("--wiki", "$"), ""),
    p("refusal-repo", {"repos": ("a/b", "a/%b")}, unlike("--repo", "%"), ""),
    p("refusal-repo-no-name", {"repos": ("a/b", "/")}, NO_NAME, NO_NAME),
    p("refusal-repo-no-name-one-line", {"repos": ("\n",)}, '--repo "\\x0a" names no repository',
      '--repo "\\x0a" names no repository'),
    p("refusal-ref", {"ref": "a\tb"}, unlike("--ref", "\\x09"), ""),
    p("refusal-ref-caret", {"ref": "HEAD~1^2"}, unlike("--ref", "^"), ""),
    p("refusal-cite-key", {"cite_key": "a b"}, CITE_KEY, CITE_KEY),
    p("refusal-second-wiki", {"wikis": ("C:/a", "C:/a$b")}, unlike("--wiki", "$"), ""),
    p("refusal-wikis-clash", {"wikis": ("C:/a", "C:/b/A")}, CLASH, CLASH),
    p("refusal-script", {"script": "C:/50%/wiki_context.py"},
      unlike("the path of wiki_context.py", "%", "use a clone in another folder"), ""),
    p("refusal-python", {"python": ("C:/a`b/python.exe",)}, unlike("the path of Python", "`", "use another Python"), ""),
    p("refusal-order-options", {"python": ("!",), "script": "%", "cite_key": "", "ref": "$", "repos": ("/",)},
      NO_NAME, NO_NAME),
    p("refusal-order-paths", {"python": ("!",), "script": "%"},
      unlike("the path of wiki_context.py", "%", "use a clone in another folder"), ""),
])
def test_refusal(changed, windows, elsewhere):
    given = {"wikis": SETUP.wikis, "ref": "HEAD", "cite_key": "team", "repos": SETUP.repos, "script": SCRIPT,
             "python": ("py", "-3"), **changed}
    script, python = given.pop("script"), given.pop("python")
    setup = wc_serve.Setup(**given)
    assert wc_setup.refusal(setup, script, python, windows=True) == windows
    assert wc_setup.refusal(setup, script, python, windows=False) == elsewhere


# --- through main --------------------------------------------------------------------------

def setup(*args, **more):
    return call_main(wiki_context.main, ["setup", *args], **more)


@pytest.mark.checks("wiki-context/setup-main")
def test_setup(built_wiki, home):  # noqa: F811
    """A real clone, a relative --wiki, the real choice of a Python; nothing
    is written, in the home or beside the wiki."""
    folder = built_wiki.path.parent
    before = sorted(folder.iterdir())
    r = setup("--repo", "example/shop", "--wiki", WIKI_NAME, "--ref", "origin/main", "--repo", "till", cwd=folder)
    assert (r.rc, r.err) == (0, b""), r
    lines = r.out.decode().splitlines()
    assert lines[1:3] == [f"wiki: {posix(built_wiki.path)} at {built_wiki.shas['C1'][:12]} (2026-01-10)",
                          "answers only in: example/shop, till"]
    server = json.loads(next(ln for ln in lines if ln.startswith("  {")))["mcpServers"]["wiki-context"]
    words = [server["command"], *server["args"]]
    assert words[words.index("-I"):] == [
        "-I", "-S", "-X", "utf8", posix((WC / "wiki_context.py").resolve()), "serve", "--wiki", posix(built_wiki.path),
        "--repo", "example/shop", "--repo", "till", "--ref", "origin/main"]
    assert b"\r" not in r.out and not list(home.iterdir()) and sorted(folder.iterdir()) == before


@pytest.mark.parametrize("args,want", [
    p("setup-main-repo", ["--repo", "/"], NO_NAME),
    p("setup-main-cite-key", ["--repo", "example/shop", "--cite-key", "a:b"], CITE_KEY),
    p("setup-main-clash", ["--repo", "example/shop", "--wiki", "a/W"],
      "--wiki gives two wikis the cite key W: rename one of the folders"),
    p("setup-main-cite-key-two", ["--repo", "example/shop", "--wiki", "v", "--cite-key", "x"],
      "--cite-key is for one wiki: with several, each wiki's key is its folder's name"),
    p("setup-main-character", ["--repo", "example/$shop"], unlike("--repo", "$"),
      marks=pytest.mark.skipif(not IS_WIN, reason="only Windows' shells differ")),
])
def test_setup_refused(monkeypatch, args, want):
    """Exit 2, before the wiki is opened."""
    monkeypatch.setattr(wc_setup, "usable", lambda words: True)
    monkeypatch.setattr(wc_git, "open_clone", lambda config: pytest.fail("opened"))
    r = setup("--wiki", "w", *args)
    assert (r.rc, r.out, r.err.decode()) == (2, b"", f"wiki-context: {want}\n"), r


@pytest.mark.checks("wiki-context/setup-main-two")
def test_setup_two(built_wiki, wiki_copy, tmp_path, monkeypatch):  # noqa: F811
    """Each wiki at its own commit; one that can't be read: no lines, exit 1."""
    monkeypatch.setattr(wc_setup, "usable", lambda words: True)
    other = wiki_copy.path.rename(tmp_path / "till wiki")
    git(other, "checkout", "-q", "--detach", wiki_copy.shas["C1"])
    both = ("--wiki", posix(built_wiki.path), "--wiki", posix(other), "--repo", "example/shop")
    r = setup(*both)
    assert (r.rc, r.err) == (0, b""), r
    assert r.out.decode().splitlines()[1:3] == [
        f"wiki: {posix(built_wiki.path)} at {built_wiki.shas['C2'][:12]} (2026-02-20), cited as Wiki {WIKI_NAME}",
        f"wiki: {posix(other)} at {built_wiki.shas['C1'][:12]} (2026-01-10), cited as Wiki till-wiki"]
    r = setup(*both, "--wiki", posix(tmp_path / "missing"))
    assert (r.rc, r.out, r.err.decode()) == (
        1, b"", f"wiki-context: {posix(tmp_path / 'missing')} is not a folder\n"), r


@pytest.mark.parametrize("ref,want", [
    p("setup-bad-ref", "nope", "ref nope is not a commit in this clone"),
    p("setup-no-wiki", "no-wiki", "no wiki/ folder at no-wiki (@SHA@) in team-wiki"),
])
def test_setup_unreadable(built_wiki, monkeypatch, ref, want):  # noqa: F811
    """Exit 1, with check's words."""
    monkeypatch.setattr(wc_setup, "usable", lambda words: True)
    r = setup("--wiki", posix(built_wiki.path), "--repo", "example/shop", "--ref", ref)
    first = r.err.decode().splitlines()[0]
    assert (r.rc, r.out) == (1, b"")
    assert first == "wiki-context: " + want.replace("@SHA@", built_wiki.shas["no-wiki"][:12])


# --- the printed lines in real shells ------------------------------------------------------

CLIENTS = ("claude", "copilot", "gh")
NAMED = ("py", "-3") if IS_WIN else ("python3",)
AWKWARD = wc_serve.Setup(
    ("C:/wikis/a (b) & c's, d;e/team wiki æ" if IS_WIN else "/srv/a$b `c` \"d\" 'e' %f! \\g/team wiki æ",),
    "v1.10~1", "team-2", ("example/shop", "git@git.example.com:example/shop.git", "my project/_git/shop", "@x"))


PAIR = wc_serve.Setup(
    ("C:/wikis/a (b) & c's; d/shop wiki", "C:/wikis/R&D/till") if IS_WIN else
    ("/srv/a$b `c` \"d\" 'e' %f! \\g/shop wiki", "/srv/R&D/till"),
    repos=("example/shop", "my project/_git/shop", "@x"))


def _words(option, values):
    return [word for value in values for word in (option, value)]


def meant(given):
    """The words of each line setup prints for given."""
    python = [*NAMED, "-I", "-S", "-X", "utf8", SCRIPT]
    ref = [] if given.ref == "HEAD" else ["--ref", given.ref]
    server = [*python, "serve", *_words("--wiki", given.wikis), *_words("--repo", given.repos), *ref,
              *([] if given.cite_key == "team" else ["--cite-key", given.cite_key])]
    plugin = "wiki-context-mcp@wiki-tools"
    copilot = [["plugin", "marketplace", "add", "C:/src/wiki-tools"], ["plugin", "install", plugin],
               ["mcp", "add", "wiki-context", "--", *server]]
    claude = [["claude", "plugin", "marketplace", "add", "C:/src/wiki-tools"],
              ["claude", "plugin", "install", plugin, "--scope", "user", "--config", "wikis=" + ",".join(given.wikis),
               "--config", "repos=" + ",".join(given.repos), *([] if IS_WIN else ["--config", "python=python3"])],
              ["claude", "mcp", "remove", "--scope", "user", "wiki-context"]]
    return [*([] if "," in "".join(given.wikis) else claude),
            *(["copilot", *words] for words in copilot), *(["gh", "copilot", "--", *words] for words in copilot),
            ["copilot", "mcp", "remove", "wiki-context"], [*python, "check", *_words("--wiki", given.wikis), *ref]]


@pytest.fixture(scope="module")
def stand_ins(tmp_path_factory):
    """A folder with the clients and the named Python, each in the forms an
    npm install makes; each adds its name and arguments to $ARGV_FILE."""
    d = tmp_path_factory.mktemp("stand-ins")
    script = write(d / "argv.py", "import json, os, sys\n"
                                  "with open(os.environ['ARGV_FILE'], 'a', encoding='utf-8') as f:\n"
                                  "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n")
    start = f'"{posix(sys.executable)}" -I "{posix(script)}"'
    for name in (*CLIENTS, NAMED[0]):
        write(d / name, f'#!/bin/sh\nexec {start} {name} "$@"\n').chmod(0o755)
        write(d / f"{name}.cmd", f"@{start} {name} %*\n")
        write(d / f"{name}.ps1", f"& {start} {name} $args\n")
    return d


def _powershell(name, file, body):
    exe = shutil.which(name)
    if exe is None:
        return None
    file.write_text(body, encoding="utf-8-sig")  # without the mark 5.1 reads another encoding
    return [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(file)], b""


def _start(shell, file, body):
    """(argv, stdin) that runs body in shell; None when it isn't installed."""
    if shell == "bash":
        return ["bash", posix(write(file, body))], b""
    if shell == "cmd":  # typed, as the user does: a batch file reads % its own way
        exe = shutil.which("cmd")
        return exe and ([exe, "/d", "/q"], body.replace("\n", "\r\n").encode("ascii"))
    return _powershell(shell, file, body)


def on_windows(*marks):
    return (pytest.mark.skipif(not IS_WIN, reason="setup prints these lines for Windows only"), *marks)


@pytest.mark.parametrize("shell", [
    p("setup-lines-bash", "bash"),
    p("setup-lines-pwsh", "pwsh", marks=on_windows()),
    p("setup-lines-powershell", "powershell", marks=on_windows(pytest.mark.e2e_only("another shell"))),
    p("setup-lines-cmd", "cmd", marks=on_windows(pytest.mark.e2e_only("another shell"))),
])
def test_lines_in_shells(shell, run, base_env, stand_ins, tmp_path):
    """Every line setup prints, run as printed, brings the clients the words meant;
    the plugin's joined settings too, which on Windows AWKWARD's comma rules out.
    cmd reads what is typed in the machine's code page, which may lack æ."""
    wiki = AWKWARD.wikis[0].replace("æ", "ae") if shell == "cmd" else AWKWARD.wikis[0]
    setups = (replace(AWKWARD, wikis=(wiki,)), PAIR)
    names = (*CLIENTS, NAMED[0])
    lines = [ln.strip() for given in setups for ln in said(given, NAMED, windows=IS_WIN)
             if ln.startswith("  ") and ln.split()[0] in names]
    want = [words for given in setups for words in meant(given)]
    assert len(lines) == len(want)
    started = _start(shell, tmp_path / ("lines.sh" if shell == "bash" else "lines.ps1"), "\n".join(lines) + "\n")
    if started is None:
        pytest.skip(f"{shell} is not installed")
    argv, typed = started
    arrived = tmp_path / "arrived"
    path = f"{stand_ins}{';' if IS_WIN else ':'}{base_env['PATH']}"
    r = run(argv, env={"ARGV_FILE": str(arrived), "PATH": path}, input=typed)
    assert arrived.exists(), r
    assert [json.loads(ln) for ln in arrived.read_text(encoding="utf-8").splitlines()] == want, r


# --- check's registrations -----------------------------------------------------------------

@pytest.mark.parametrize("env,windows,want", [
    p("config-files-windows", {"HOME": "/c/u", "USERPROFILE": "C:\\Users\\user"}, True,
      ("C:/Users/user/.claude.json", "C:/Users/user/.copilot/mcp-config.json")),
    p("config-files-windows-home", {"HOME": "C:/u"}, True, ("C:/u/.claude.json", "C:/u/.copilot/mcp-config.json")),
    p("config-files-elsewhere", {"HOME": "/home/user", "USERPROFILE": "C:\\Users\\user"}, False,
      ("/home/user/.claude.json", "/home/user/.copilot/mcp-config.json")),
    p("config-files-variables", {"HOME": "/home/user", "CLAUDE_CONFIG_DIR": "/c", "COPILOT_HOME": "/p"}, False,
      ("/c/.claude.json", "/p/mcp-config.json")),
    p("config-files-empty-variables", {"HOME": "/home/user", "CLAUDE_CONFIG_DIR": "", "COPILOT_HOME": ""}, False,
      ("/home/user/.claude.json", "/home/user/.copilot/mcp-config.json")),
])
def test_config_files(env, windows, want):
    assert wc_setup.config_files(env, windows) == (("Claude Code", want[0]), ("Copilot CLI", want[1]))


@pytest.mark.parametrize("env,windows,want", [
    p("plugin-file-windows", {"HOME": "/c/u", "USERPROFILE": "C:\\Users\\user"}, True,
      "C:/Users/user/.claude/settings.json"),
    p("plugin-file-elsewhere", {"HOME": "/home/user", "USERPROFILE": "C:\\Users\\user"}, False,
      "/home/user/.claude/settings.json"),
    p("plugin-file-variable", {"HOME": "/home/user", "CLAUDE_CONFIG_DIR": "/c"}, False, "/c/settings.json"),
    p("plugin-file-empty-variable", {"HOME": "/home/user", "CLAUDE_CONFIG_DIR": ""}, False,
      "/home/user/.claude/settings.json"),
    p("plugin-file-no-home", {}, True, ""),
])
def test_plugin_file(env, windows, want):
    assert wc_setup.plugin_file(env, windows) == want


@pytest.mark.checks("wiki-context/config-files-no-home")
def test_config_files_no_home():
    assert wc_setup.config_files({}, windows=True) == wc_setup.config_files({}, windows=False) == ()
    assert wc_setup.config_files({"COPILOT_HOME": "/p"}, windows=False) == (("Copilot CLI", "/p/mcp-config.json"),)


@pytest.mark.checks("wiki-context/read-config")
def test_read_config(tmp_path):
    (tmp_path / "file").write_bytes(b"\xef\xbb\xbfx")
    assert wc_setup.read_config(posix(tmp_path / "file")) == b"\xef\xbb\xbfx"
    for missing in ("missing", "missing/file", "file/file"):
        assert wc_setup.found("Copilot CLI", wc_setup.read_config(posix(tmp_path / missing))) == ()
    assert wc_setup.read_config(posix(tmp_path)) is None  # a folder: can't be opened


def entry(command="py", *args, **more):
    return {"type": "stdio", "command": command, "args": list(args), "env": {"TOKEN": SECRET}, **more}


def reg(*command, client="Claude Code", scope="user"):
    return wc_setup.Registration(client, scope, command[0], command[1:])


OTHER = {"tickets": {"command": SECRET, "args": [SECRET], "headers": {"Authorization": SECRET}}}
BOTH = {"mcpServers": {**OTHER, "wiki-context": entry("py", "-3", "a.py")},
        "projects": {f"/srv/{SECRET}": {"mcpServers": {"wiki-context": entry("python3", "b.py")}},
                     "/srv/other": {"mcpServers": OTHER}, "/srv/none": {}, "/srv/odd": []}}


@pytest.mark.parametrize("client,data,want", [
    p("found-user-and-folder", "Claude Code", json.dumps(BOTH).encode(),
      (reg("py", "-3", "a.py"), reg("python3", "b.py", scope="one folder"))),
    p("found-copilot-no-folders", "Copilot CLI", json.dumps(BOTH).encode(),
      (reg("py", "-3", "a.py", client="Copilot CLI"),)),
    p("found-byte-order-mark", "Claude Code", b"\xef\xbb\xbf" + json.dumps(BOTH).encode(),
      (reg("py", "-3", "a.py"), reg("python3", "b.py", scope="one folder"))),
    p("found-none", "Claude Code", b"{}", ()),
    p("found-other-server", "Claude Code", json.dumps({"mcpServers": OTHER}).encode(), ()),
    p("found-broken", "Claude Code", b'{"mcpServers": {"wiki-context"', None),
    p("found-empty", "Claude Code", b"", None),
    p("found-not-utf8", "Claude Code", b'{"a": "\xff"}', None),
    p("found-too-deep", "Claude Code", b"[" * 200000, None),
    p("found-list", "Claude Code", b"[1]", ()),
    p("found-servers-list", "Claude Code", b'{"mcpServers": ["wiki-context"], "projects": ["wiki-context"]}', ()),
    p("found-servers-null", "Claude Code", b'{"mcpServers": null, "projects": null}', ()),
    p("found-entry-text", "Claude Code", b'{"mcpServers": {"wiki-context": "x"}}', (reg(""),)),
    p("found-entry-remote", "Claude Code", b'{"mcpServers": {"wiki-context": {"type": "http", "url": "x"}}}', (reg(""),)),
    p("found-args-text", "Claude Code", b'{"mcpServers": {"wiki-context": {"command": "py", "args": "a"}}}', (reg(""),)),
    p("found-args-number", "Claude Code", b'{"mcpServers": {"wiki-context": {"command": "py", "args": ["a", 1]}}}',
      (reg(""),)),
    p("found-command-list", "Claude Code", b'{"mcpServers": {"wiki-context": {"command": ["py"], "args": []}}}', (reg(""),)),
])
def test_found(client, data, want):
    got = wc_setup.found(client, data)
    assert got == want and SECRET not in repr(got)


PLUGIN = "wiki-context-mcp@wiki-tools"
UNSET = ("",)


def plugin(on=True, python="py", wikis=("/wikis/team",), repos=("a/b",)):
    return wc_setup.Installed(on, python, wikis, repos)


def settings(enabled=True, **options):
    """Claude Code's settings.json with the plugin beside others' private values."""
    return json.dumps({
        "env": {"TOKEN": SECRET}, "enabledPlugins": {"tickets@x": True, PLUGIN: enabled},
        "pluginConfigs": {"tickets@x": {"options": {"token": SECRET, "wikis": SECRET}},
                          PLUGIN: {"options": {**options, "other": SECRET}, "mcpServers": {"x": SECRET}}}}).encode()


@pytest.mark.parametrize("data,want", [
    p("installed-arrays", settings(wikis=["/a b", "/c"], repos=["a/b", "c"], python="python3"),
      (plugin(True, "python3", ("/a b", "/c"), ("a/b", "c")),)),
    p("installed-joined", settings(wikis="/a b, /c,", repos="a/b,c"), (plugin(True, "py", ("/a b", "/c"), ("a/b", "c")),)),
    p("installed-item-comma", settings(wikis=["/a,b"], repos=["a/b"]), (plugin(wikis=("/a", "b")),)),
    p("installed-no-options", settings(), (plugin(wikis=UNSET, repos=UNSET),)),
    p("installed-empty", settings(wikis=[], repos="", python=""), (plugin(wikis=UNSET, repos=UNSET),)),
    p("installed-odd-types", settings(wikis=["/a", 1], repos={"a": 1}, python=["py"]), (plugin(wikis=UNSET, repos=UNSET),)),
    p("installed-off", settings(False, wikis=["/a"], repos=["a/b"]), (plugin(False, wikis=("/a",)),)),
    p("installed-enabled-odd", settings("yes", wikis=["/a"], repos=["a/b"]), (plugin(False, wikis=("/a",)),)),
    p("installed-enabled-only", json.dumps({"enabledPlugins": {PLUGIN: True}}).encode(),
      (plugin(wikis=UNSET, repos=UNSET),)),
    p("installed-options-only", json.dumps({"pluginConfigs": {PLUGIN: {"options": {"wikis": ["/a"], "repos": ["a/b"]}}}}
                                           ).encode(), (plugin(False, wikis=("/a",)),)),
    p("installed-byte-order-mark", b"\xef\xbb\xbf" + settings(wikis="/a", repos="a/b"), (plugin(wikis=("/a",)),)),
    p("installed-others-only", json.dumps({"enabledPlugins": {"wiki-context-mcp@other": True},
                                           "pluginConfigs": {"x@y": {"options": {"token": SECRET}}}}).encode(), ()),
    p("installed-none", b"{}", ()),
    p("installed-list", b"[1]", ()),
    p("installed-keys-odd", b'{"enabledPlugins": ["wiki-context-mcp@wiki-tools"], "pluginConfigs": null}', ()),
    p("installed-config-odd", json.dumps({"pluginConfigs": {PLUGIN: SECRET}}).encode(),
      (plugin(False, wikis=UNSET, repos=UNSET),)),
    p("installed-broken", b'{"pluginConfigs": {', None),
    p("installed-not-utf8", b'{"a": "\xff"}', None),
    p("installed-too-deep", b"[" * 200000, None),
])
def test_installed(data, want):
    got = wc_setup.installed(data)
    assert got == want and SECRET not in repr(got)


SERVE = ("-I", "/clone/wiki_context.py", "serve")
NOT_SERVE = "it doesn't start serve with options it knows"


@pytest.mark.parametrize("command,want", [
    p("problem-none", ("py", *SERVE, "--wiki", "/wikis/team"), ""),
    p("problem-none-path", ("/bin/python3", *SERVE, "--wiki", "/wikis/team"), ""),
    p("problem-no-script", ("py", "-I", "/clone/other.py", "my_wiki_context.py"), "it starts no wiki_context.py"),
    p("problem-odd-entry", ("",), "it starts no wiki_context.py"),
    p("problem-command", ("python9", *SERVE), "python9 is not there"),
    p("problem-command-path", ("C:\\old\\python.exe", *SERVE), "C:\\old\\python.exe is not there"),
    p("problem-script", ("py", "C:\\old\\wiki_context.py", "--wiki", "/old"), "C:\\old\\wiki_context.py is not there"),
    p("problem-wiki", ("py", *SERVE, "--wiki", "/wikis/old", "--repo", "a/b"), "/wikis/old is not there"),
    p("problem-no-wiki", ("py", *SERVE), "it names no --wiki"),
    p("problem-wiki-no-value", ("py", *SERVE, "--wiki"), "it names no --wiki"),
    p("problem-every-option", ("py", *SERVE, "--wiki", "/wikis/team", "--repo", "a/b", "--repo", "c", "--ref", "main",
                               "--cite-key", "x"), ""),
    p("problem-no-serve", ("py", *SERVE[:-1], "--wiki", "/wikis/team"), NOT_SERVE),
    p("problem-other-command", ("py", *SERVE[:-1], "check", "--wiki", "/wikis/team"), NOT_SERVE),
    p("problem-repeated-option", ("py", *SERVE, "--wiki", "/wikis/team", "--ref", "a", "--ref", "b"), NOT_SERVE),
    p("problem-unknown-option", ("py", *SERVE, "--wiki", "/wikis/team", "--key", "x"), NOT_SERVE),
    p("problem-missing-value", ("py", *SERVE, "--wiki", "/wikis/team", "--repo"), NOT_SERVE),
    p("problem-missing-first", ("py", *SERVE, "--wiki", "/wikis/old", "--key", "x"), "/wikis/old is not there"),
    p("problem-two-wikis", ("py", *SERVE, "--wiki", "/wikis/team", "--wiki", "/wikis/till"), ""),
    p("problem-second-wiki", ("py", *SERVE, "--wiki", "/wikis/team", "--repo", "a/b", "--wiki", "/wikis/old"),
      "/wikis/old is not there"),
    p("problem-second-wiki-no-value", ("py", *SERVE, "--wiki", "/wikis/team", "--wiki"), "it names no --wiki"),
    p("problem-wikis", ("py", *SERVE, "--wikis", "/wikis/team"), "it names no --wiki"),
    p("problem-cite-key", ("py", *SERVE, "--wiki", "/wikis/team", "--cite-key", "a b"), CITE_KEY),
    p("problem-cite-key-two", ("py", *SERVE, "--wiki", "/wikis/team", "--wiki", "/wikis/till", "--cite-key", "x"),
      "--cite-key is for one wiki: with several, each wiki's key is its folder's name"),
    p("problem-one-line", ("py", *SERVE, "--wiki", "/a\nb\ud800"), "/a\\x0ab? is not there"),
])
def test_problem(command, want):
    there = {"/bin/python3", "/clone/wiki_context.py", "/wikis/team", "/wikis/till"}
    assert wc_setup.problem(reg(*command), there.__contains__, {"py"}.__contains__, wc_cli._served) == want


@pytest.mark.parametrize("changed,want", [
    p("plugin-problem-none", {}, ""),
    p("plugin-problem-none-path", {"python": "/bin/python3", "wikis": ("/wikis/team", "/wikis/till")}, ""),
    p("plugin-problem-same-wiki-twice", {"wikis": ("/wikis/team", "/wikis/team")}, ""),
    p("plugin-problem-no-wikis", {"wikis": UNSET, "python": "old"}, "its settings are not filled in"),
    p("plugin-problem-no-repos", {"repos": UNSET, "python": "old"}, "its settings are not filled in"),
    p("plugin-problem-python", {"python": "python9", "wikis": ("/old",)}, "python9 is not there"),
    p("plugin-problem-python-path", {"python": "C:\\old\\python.exe"}, "C:\\old\\python.exe is not there"),
    p("plugin-problem-second-wiki", {"wikis": ("/wikis/team", "/a\nb\ud800"), "repos": ("/",)},
      "/a\\x0ab? is not there"),
    p("plugin-problem-repo", {"repos": ("a/b", "/"), "wikis": ("/wikis/team", "/else/Team")},
      '"/" names no repository'),
    p("plugin-problem-clash", {"wikis": ("/wikis/team", "/else/Team")},
      "--wiki gives two wikis the cite key Team: rename one of the folders"),
])
def test_plugin_problem(changed, want):
    there = {"/bin/python3", "/wikis/team", "/wikis/till", "/else/Team"}
    got = wc_setup.plugin_problem(plugin(**changed), there.__contains__, {"py"}.__contains__, wc_cli._served)
    assert got == want


@pytest.mark.checks("wiki-context/registrations-real-lookups")
def test_registrations_real_lookups():
    """Whatever a registration names, looking it up never raises."""
    python, script = posix(sys.executable), posix(WC / "wiki_context.py")
    for odd in ("a\0b", "a\ud800b", "x" * 40000):
        regs = (reg(odd, script, "--wiki", posix(WC)), reg(f"/{odd}", script, "--wiki", posix(WC)),
                reg(python, f"/{odd}/wiki_context.py", "--wiki", posix(WC)), reg(python, script, "--wiki", f"/{odd}"),
                reg(python, script, "serve", "--wiki", posix(WC)))
        lines = wc_setup.registrations([("Claude Code", regs)], (plugin(python=odd), plugin(python=python, wikis=(odd,))),
                                       wc_setup.there, wc_setup.on_path, wc_cli._served).splitlines()
        ends = [" is not there; run /plugin configure"] * 2 + [" is not there; run setup again"] * 4
        assert [ln.endswith(end) for ln, end in zip(lines[1:-1], ends, strict=True)] == [True] * 6
        assert lines[-1] == "  Claude Code (user): ok"


@pytest.mark.checks("wiki-context/registrations")
def test_registrations():
    good = reg("py", *SERVE, "--wiki", "/wikis/team")
    old = reg("py", "/old/wiki_context.py", client="Copilot CLI")
    in_folder = reg("", scope="one folder")

    def shown(*files, plugin=()):
        return wc_setup.registrations(files, plugin, lambda path: "old" not in path, lambda name: name == "py",
                                      wc_cli._served)

    assert shown(("Claude Code", ()), ("Copilot CLI", ())) == "registrations: none\n"
    assert shown(("Claude Code", (good, in_folder)), ("Copilot CLI", (old,))) == (
        "registrations: 3\n  Claude Code (user): ok\n"
        "  Claude Code (one folder): stale: it starts no wiki_context.py; run setup again\n"
        "  Copilot CLI (user): stale: /old/wiki_context.py is not there; run setup again\n")
    assert shown(("Claude Code", None), ("Copilot CLI", ())) == (
        "registrations: none\n  Claude Code: its settings file can't be read\n")
    assert shown(("Claude Code", None), plugin=None) == (
        "registrations: none\n  Claude Code: its settings.json can't be read\n"
        "  Claude Code: its settings file can't be read\n")
    assert shown(("Claude Code", ()), ("Copilot CLI", (old,)), plugin=(plugin(python="python9"),)) == (
        "registrations: 2\n  Claude Code (plugin, user): stale: python9 is not there; run /plugin configure\n"
        "  Copilot CLI (user): stale: /old/wiki_context.py is not there; run setup again\n")


@pytest.mark.checks("wiki-context/registrations-twice")
def test_registrations_twice():
    """Only Claude Code's own registrations, beside a plugin that is on for the
    user and has no problem: else the advice would remove the one that works; a line for each scope, however many folders."""
    user = reg("py", *SERVE, "--wiki", "/wikis/team")
    folder, copilot = replace(user, scope="one folder"), replace(user, client="Copilot CLI")
    of_user = ("  Claude Code has the server twice: keep the plugin and run "
               "`claude mcp remove --scope user wiki-context`")
    of_folder = ("  Claude Code has the server twice: keep the plugin and run "
                 "`claude mcp remove --scope local wiki-context` in that folder")

    def shown(on, *regs, **changed):
        lines = wc_setup.registrations([("Claude Code", regs)], (plugin(on, **changed),), lambda path: True,
                                       lambda name: name == "py", wc_cli._served).splitlines()
        assert lines[0] == f"registrations: {len(regs) + 1}"
        return lines[1], lines[2 + len(regs):]

    assert shown(True, user) == ("  Claude Code (plugin, user): ok", [of_user])
    assert shown(True, folder, folder) == ("  Claude Code (plugin, user): ok", [of_folder])
    assert shown(True, user, folder)[1] == [of_user, of_folder]
    assert shown(True)[1] == shown(True, copilot)[1] == []
    assert shown(True, user, folder, wikis=UNSET, repos=UNSET) == (
        "  Claude Code (plugin, user): stale: its settings are not filled in; run /plugin configure", [])
    assert shown(True, user, folder, python="python9") == (
        "  Claude Code (plugin, user): stale: python9 is not there; run /plugin configure", [])
    assert shown(False, user, folder) == ("  Claude Code (plugin, not on for the user): ok", [])
