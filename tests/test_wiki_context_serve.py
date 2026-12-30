"""wiki_context.py's serve and log-summary: `serve` through main(argv) on the
story's real clone and a made-up code repository, two runs of the real
command line over pipes, a client that goes away, a link to the script,
`log-summary` on made-up logs, and the last edge's exit code 3. Every run has
a temporary home."""

import importlib
import json
import os
import re
import subprocess
import sys

import pytest

from conftest import IS_WIN, boundary_run, call_main, git, posix, write
from wiki_context_story import FOLDER, WC, built_wiki, fake_wiki, wiki_copy  # noqa: F401  (fixtures)

wc_cli, wc_git, wc_log, wc_repo, wc_serve, wc_setup, wiki_context = map(
    importlib.import_module, ("wc_cli", "wc_git", "wc_log", "wc_repo", "wc_serve", "wc_setup", "wiki_context"))

ENTRY = posix(WC / "wiki_context.py")
BILLING = "wiki/components/billing.md"
TITLE = "Størrelser – 尺寸"
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def p(id_, *values, **more):
    return pytest.param(*values, id="wiki-context/" + id_, **more)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(folder))
    return folder


def home_env(home):
    return {"HOME": str(home), "USERPROFILE": str(home)}


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    """A code repository, example/shop, without a commit: the least git takes for one."""
    d = tmp_path_factory.mktemp("code") / "shop"
    for name in ("objects", "refs"):
        (d / ".git" / name).mkdir(parents=True)
    write(d / ".git/HEAD", "ref: refs/heads/main\n")
    write(d / ".git/config", '[core]\n\trepositoryformatversion = 0\n\tbare = false\n'
                             '[remote "origin"]\n\turl = https://ann:s3cret@git.example.com/Example/Shop.git\n')
    return d


@pytest.fixture(scope="module")
def sizes(tmp_path_factory):
    """A wiki of one page, whose title is not ASCII."""
    d = tmp_path_factory.mktemp("wiki") / "sizes-wiki"
    write(d / "wiki/topics/sizes.md", f"---\ntype: topic\ntitle: {TITLE}\n---\n\n# {TITLE}\n\nÆ, 5 – 7.\n")
    git(d, "init", "-q")
    git(d, "add", "wiki")
    git(d, "commit", "-q", "-m", "sizes")
    return d


def messages(*calls):
    """What a client sends: the newer protocol's probe, the handshake, the
    list, then the calls, ids from 2."""
    said = [
        {"jsonrpc": "2.0", "id": "server-discover-probe-1", "method": "server/discover",
         "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}},
        {"method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                            "clientInfo": {"name": "claude-code", "version": "2.1.358"}},
         "jsonrpc": "2.0", "id": 0},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"method": "tools/list", "params": {"_meta": {"com.example/x": {}}}, "jsonrpc": "2.0", "id": 1},
        *({"method": "tools/call", "params": {"name": name, "arguments": arguments, "_meta": {"progressToken": n}},
           "jsonrpc": "2.0", "id": n} for n, (name, arguments) in enumerate(calls, 2))]
    return "".join(json.dumps(m) + "\n" for m in said).encode()


def texts(result):
    """The calls' texts and whether each is an error; the run was clean."""
    assert (result.rc, result.err) == (0, b""), result
    assert b"\r" not in result.out and not result.out.startswith(b"\xef\xbb\xbf")
    replies = [json.loads(line) for line in result.out.splitlines()]
    assert [r["id"] for r in replies] == ["server-discover-probe-1", *range(len(replies) - 1)]
    assert replies[0]["error"]["code"] == -32601
    assert replies[1]["result"]["protocolVersion"] == "2025-11-25" and len(replies[2]["result"]["tools"]) == 4
    return [(r["result"]["content"][0]["text"], r["result"]["isError"]) for r in replies[3:]]


def logged(home, wiki):
    path = home / ".cache/wiki-context" / wiki / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]


# --- serve ---------------------------------------------------------------------------------

@pytest.mark.checks("wiki-context/serve-tools")
def test_serve(built_wiki, shop, home):  # noqa: F811
    """Calls on a real clone, from the code repository --repo names (search_wiki
    on one: test_wiki_context_check.py)."""
    r = call_main(wiki_context.main,
                  ["serve", "--repo", "example/till", "--wiki", posix(built_wiki.path), "--repo", "example/shop",
                   "--cite-key", "shop"],
                  cwd=shop, input=messages(
                      ("context_for_files", {"paths": [posix(shop.resolve() / "src/billing/invoice.py")]}),
                      ("read_page", {"path": BILLING, "section": "pitfalls"}),
                      ("wiki_info", {"rev": "nope"})))
    said = texts(r)
    sha = built_wiki.shas["C2"]
    assert [bad for _, bad in said] == [False, False, True]
    assert all(f'"team-wiki" at {sha[:12]} (2026-02-20)' in text.splitlines()[0] for text, _ in said[:2])
    assert "component: Billing (wiki/components/billing.md), matches src/billing" in said[0][0].splitlines()
    assert said[1][0].endswith(f"cite as: Wiki shop: {BILLING}#pitfalls @{sha[:12]}\n")
    assert said[2][0] == "ref nope is not a commit in this clone"
    start, *calls, end = logged(home, "team-wiki")
    assert start == {"event": "start", "time": start["time"], "session": start["session"], "pid": os.getpid(),
                     "client": "claude-code", "client_version": "2.1.358", "protocol": "2025-11-25",
                     "folder": "shop", "branch": "", "head": "", "commit": sha}
    assert TIME.fullmatch(start["time"]) and re.fullmatch("[0-9a-f]{8}", start["session"])
    assert [(c["tool"], c["outcome"], c["commit"]) for c in calls] == [
        ("context_for_files", "ok", sha), ("read_page", "ok", sha), ("wiki_info", "error", "")]
    assert {c["session"] for c in (*calls, end)} == {start["session"]} and end["event"] == "end"
    assert "s3cret" not in json.dumps([start, calls]) and b"s3cret" not in r.out


@pytest.mark.checks("wiki-context/serve-two")
def test_serve_two(wiki_copy, sizes, shop, home):  # noqa: F811
    """Two real clones by the plugin's lists: a block and a log for each."""
    docs = wiki_copy.path.rename(wiki_copy.path.with_name("shop docs"))
    r = call_main(wiki_context.main,
                  ["serve", "--wikis", f"{posix(docs)}, {posix(sizes)}", "--repos", "example/till,example/shop"],
                  cwd=shop, input=messages(
                      ("search_wiki", {"query": "rounding"}), ("search_wiki", {"query": "rounding", "wiki": "shop-docs"})))
    (both, bad), (narrowed, _) = texts(r)
    sha = wiki_copy.shas["C2"]
    first, second = both.split("\n\n")
    assert not bad and first + "\n" == narrowed
    assert first.startswith(f'[wiki-context: team wiki "shop docs" at {sha[:12]} ') and BILLING in first
    assert second.startswith('[wiki-context: team wiki "sizes-wiki" at ') and second.endswith("no page matches\n")
    first, second = logged(home, "shop-docs"), logged(home, "sizes-wiki")
    assert [r.get("tool", r["event"]) for r in first] == ["start", "search_wiki", "search_wiki", "end"]
    assert [r.get("tool", r["event"]) for r in second] == ["start", "search_wiki", "end"]
    assert {r["commit"] for r in first[:-1]} == {sha} and sha not in json.dumps(second)


def setup_of(*words):
    parsed = wc_cli.parse(["serve", *words])
    assert parsed, words
    return wc_cli._setup(parsed[1])


def root(name):
    """An absolute folder as serve spells it."""
    return posix(os.path.abspath(f"/w/{name}"))


@pytest.mark.parametrize("words,wikis,repos,from_plugin", [
    p("words-none", [], [], (), False),
    p("words-one", ["--wiki", "/w/a, b", "--repo", "x/y"], ["a, b"], ("x/y",), False),
    p("words-two", ["--wiki", "/w/b", "--repo", "x/y", "--wiki", "/w/a", "--repo", "z"], ["b", "a"], ("x/y", "z"), False),
    p("words-same-twice", ["--wiki", "/w/a", "--wiki", "/w/x/../a/"], ["a"], (), False),
    p("words-lists", ["--wikis", " /w/a , /w/b,", "--repos", "x/y,z"], ["a", "b"], ("x/y", "z"), True),
    p("words-both", ["--wikis", "/w/b,/w/a", "--wiki", "/w/a", "--repos", "z", "--repo", "x/y"], ["a", "b"],
      ("x/y", "z"), True),
    p("words-empty-wikis", ["--wikis", ""], [], (), True),
    p("words-commas", ["--wikis", ","], [], (), True),
    p("words-empty-repos", ["--wiki", "/w/a", "--repos", ""], ["a"], ("",), True),
    p("words-dash", ["--repos", "-x"], [], ("-x",), True),
])
def test_setup_of_serve(words, wikis, repos, from_plugin):
    again = "run /plugin configure" if from_plugin else "run setup again"
    assert setup_of(*words) == wc_serve.Setup(tuple(map(root, wikis)), repos=repos, again=again)


@pytest.mark.checks("wiki-context/once")
def test_once():
    """Windows doesn't tell /w/A from /w/a; elsewhere they are two folders."""
    assert wc_cli._once(["/w/A", "/w/b", "/w/a"], windows=True) == ("/w/A", "/w/b")
    assert wc_cli._once(["/w/A", "/w/b", "/w/a", "/w/b"], windows=False) == ("/w/A", "/w/b", "/w/a")


@pytest.mark.parametrize("given,want", [
    p("serve-empty-repos", ["--wikis", "/w/a", "--repos", ""], "wiki-context's --repo names no repository; run /plugin configure"),
    p("serve-empty-settings", ["--wikis", "", "--repos", "example/shop"],
      "wiki-context has no wiki: its registration needs --wiki <folder>; run /plugin configure"),
    p("serve-json-wikis", ["--wikis", '["/w/a","/w/b"]', "--repos", "example/shop"],
      "the wiki folder in wiki-context's registration is not there; run /plugin configure with the wiki's folder"),
])
def test_serve_unfilled_settings(tmp_path, monkeypatch, given, want):
    """Empty repos answer nowhere, never everywhere. No git is needed to say so."""
    place = wc_repo.Place("/srv/shop", "shop", ("git.example.com", "example", "shop"))
    monkeypatch.setattr(wc_repo, "find", lambda git, folder: place)
    monkeypatch.setattr(wc_repo, "head", lambda git, top: wc_repo.Head())
    monkeypatch.setattr(wc_git, "run", lambda argv, data=None: pytest.fail(f"ran {argv}"))
    r = call_main(wiki_context.main, ["serve", *given], cwd=tmp_path, input=messages(("wiki_info", {})))
    assert texts(r) == [(want, True)]


@pytest.mark.checks("wiki-context/serve-outside")
def test_serve_outside(sizes, tmp_path, home):
    """From an unrelated folder: the refusal, and a log that says no more."""
    private = tmp_path / "private-thing"
    private.mkdir()
    r = call_main(wiki_context.main, ["serve", "--wiki", posix(sizes), "--repo", "example/shop"], cwd=private,
                  input=messages(("read_page", {"path": "private.md"})))
    assert texts(r) == [("wiki-context is set up for example/shop; not this folder", True)]
    found = logged(home, "sizes-wiki")
    assert [{k: v for k, v in r.items() if k != "time"} for r in found] == [
        {"event": "start", "outside": True},
        {"event": "call", "tool": "read_page", "outcome": "error", "outside": True}]


@pytest.mark.checks("wiki-context/serve-unconfigured")
def test_serve_unconfigured(tmp_path, home):
    """Nothing given: the server stays up and says what is missing."""
    r = call_main(wiki_context.main, ["serve"], cwd=tmp_path, input=messages(("wiki_info", {})))
    ((text, bad),) = texts(r)
    assert bad and text.startswith("wiki-context has no wiki: its registration needs --wiki <folder>")
    assert [r["event"] for r in logged(home, "unconfigured")] == ["start", "call", "end"]


@pytest.mark.parametrize("repo,want", [
    p("serve-no-folder", [], "the wiki folder in wiki-context's registration is not there; "
                             "run setup again with the wiki's folder"),
    p("serve-no-folder-repo", ["--repo", "example/shop"], "wiki-context is set up for example/shop; not this folder"),
])
def test_serve_without_a_working_folder(tmp_path, home, repo, want):
    """Deleted under the server, as Linux allows: it stays up, and no git
    runs, which would take an empty folder as the current one."""
    absolute = os.path.abspath

    def gone():
        raise FileNotFoundError(2, "No such file or directory")

    def main(argv):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(os, "getcwd", gone)
            patch.setattr(os.path, "abspath", lambda path: absolute(path) if os.path.isabs(path) else gone())
            patch.setattr(wc_git, "run", lambda argv, data=None: pytest.fail(f"ran {argv}"))
            return wiki_context.main(argv)

    r = call_main(main, ["serve", "--wiki", "../team-wiki", *repo], cwd=tmp_path, input=messages(("wiki_info", {})))
    assert texts(r) == [(want, True)]
    assert [r.get("folder", "outside") for r in logged(home, "team-wiki")[:2]] == (["outside"] * 2 if repo else ["", ""])


@pytest.mark.checks("wiki-context/serve-ctrl-c")
def test_serve_ctrl_c(monkeypatch):
    def stopped(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(wc_cli.wc_mcp, "serve", stopped)
    r = call_main(wiki_context.main, ["serve"])
    assert (r.rc, r.out, r.err) == (0, b"", b"")


def serve_sizes(sizes, tmp_path, home, run, *flags):
    """One read of the page over the real pipes, or in-process."""
    argv, sent = ["serve", "--wiki", posix(sizes)], messages(("read_page", {"path": "wiki/topics/sizes.md"}))
    if boundary_run():
        r = run([sys.executable, "-I", "-S", *flags, ENTRY, *argv], cwd=tmp_path, env=home_env(home), input=sent)
    else:
        r = call_main(wiki_context.main, argv, cwd=tmp_path, input=sent)
    ((text, bad),) = texts(r)
    assert not bad and f"title: {TITLE}" in text.splitlines() and "| Æ, 5 – 7." in text.splitlines()
    found = logged(home, "sizes-wiki")
    assert [r["event"] for r in found] == ["start", "call", "end"]
    assert (found[0]["client"], found[1]["pages"]) == ("claude-code", ["wiki/topics/sizes.md"])


@pytest.mark.boundary("wiki-context/boundary-serve", "the real pipes: line ends, encoding, exit at end of input")
def test_boundary_serve(sizes, tmp_path, home, run):
    serve_sizes(sizes, tmp_path, home, run, "-X", "utf8")


@pytest.mark.boundary("wiki-context/boundary-serve-no-utf8",
                      "the same without -X utf8, where Windows' stdout is not UTF-8")
def test_boundary_serve_no_utf8(sizes, tmp_path, home, run):
    """utf8=0: the default until Python 3.15, which made UTF-8 its own."""
    serve_sizes(sizes, tmp_path, home, run, "-X", "utf8=0")


@pytest.mark.e2e_only("a real client that goes away, stdin still open")
@pytest.mark.checks("wiki-context/broken-pipe")
def test_broken_pipe(base_env, tmp_path, home):
    argv = [sys.executable, "-I", "-S", "-X", "utf8", ENTRY, "serve"]
    with subprocess.Popen(argv, cwd=tmp_path, env={**base_env, **home_env(home)}, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        proc.stdout.close()
        proc.stdin.write(messages())
        proc.stdin.flush()
        code = proc.wait(timeout=30)
        assert (code, proc.stderr.read()) == (0, b"")


@pytest.mark.e2e_only("a real stderr nobody reads, written to")
@pytest.mark.checks("wiki-context/broken-stderr")
def test_broken_stderr(base_env, tmp_path, home):
    """The line about the log is lost; the calls and the exit code are not."""
    argv = [sys.executable, "-I", "-S", "-X", "utf8", ENTRY, "serve"]
    env = {**base_env, **home_env(home), "WIKI_CONTEXT_LOG": "not-absolute"}
    with subprocess.Popen(argv, cwd=tmp_path, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        proc.stderr.close()
        proc.stdin.write(messages(("wiki_info", {})))
        proc.stdin.close()
        replies = proc.stdout.read().splitlines()
        assert (proc.wait(timeout=30), len(replies)) == (0, 4)


@pytest.mark.skipif(IS_WIN, reason="making a link needs a right on Windows")
@pytest.mark.checks("wiki-context/symlinked-entry")
def test_symlinked_entry(run, tmp_path, home):
    """A link elsewhere finds its modules beside the real file."""
    link = tmp_path / "wiki-context.py"
    link.symlink_to(WC / "wiki_context.py")
    r = run([sys.executable, "-I", "-S", link, "-h"], env=home_env(home))
    assert (r.rc, r.out, r.err) == (0, wc_cli.USAGE.encode(), b"")


# --- log-summary ---------------------------------------------------------------------------

SEEN = wc_log.Seen("shop", "feat/invoices", "6c" * 20)


def log_call(folder, day, file="calls.jsonl"):
    record = wc_log.call_record(f"{day}T10:00:00Z", wc_log.Session("a1b2c3d4", 1), SEEN, ("wiki_info", {}),
                                wc_log.Outcome("ok", "c3" * 20))
    assert wc_log.append(str(folder), file, record) == ""


def log_summary(*args, **env):
    r = call_main(wiki_context.main, ["log-summary", *args], env=env)
    assert (r.rc, r.err) == (0, b""), r
    return r.out.decode()


@pytest.fixture
def logs(home):
    """Two wikis' logs in the home, one with another wiki's reads, and a file beside them."""
    top = home / ".cache/wiki-context"
    log_call(top / "team-wiki", "2026-12-20")
    log_call(top / "team-wiki", "2026-12-29")
    log_call(top / "team-wiki", "2026-12-29", "source-calls.jsonl")
    log_call(top / "other-wiki", "2026-12-01")
    write(top / "notes.txt", "x")
    return top


def blocks(text):
    return [line for line in text.splitlines() if not line.startswith(" ")]


@pytest.mark.parametrize("args,want", [
    p("log-summary-all", [], ["wiki: other-wiki", "wiki: team-wiki", "wiki: team-wiki, calls from other wikis"]),
    p("log-summary-wiki", ["--wiki", "gone/team-wiki"], ["wiki: team-wiki", "wiki: team-wiki, calls from other wikis"]),
    p("log-summary-since", ["--since", "2026-12-02"], ["wiki: team-wiki", "wiki: team-wiki, calls from other wikis"]),
    p("log-summary-nothing", ["--wiki", "new-wiki"], ["no calls logged"]),
    p("log-summary-nothing-since", ["--since", "2026-12-30"], ["no calls logged since 2026-12-30"]),
])
def test_log_summary(logs, args, want):
    assert blocks(log_summary(*args)) == want
    assert not (logs / "new-wiki").exists()


@pytest.mark.checks("wiki-context/log-summary-by-branch")
def test_log_summary_by_branch(logs):
    line = "  branch feat/invoices: sessions 1; calls 2 (ok 2, empty 0, error 0); pages none"
    assert line in log_summary("--by-branch", "--wiki", "team-wiki").splitlines()
    assert line not in log_summary("--wiki", "team-wiki").splitlines()


@pytest.mark.checks("wiki-context/log-summary-variable")
def test_log_summary_variable(logs, tmp_path):
    """WIKI_CONTEXT_LOG: its folder alone, whatever --wiki says; off; refused."""
    log_call(tmp_path / "trial", "2026-12-29")
    folder = str(tmp_path / "trial")
    assert blocks(log_summary("--wiki", "team-wiki", WIKI_CONTEXT_LOG=folder)) == ["wiki: trial"]
    assert log_summary(WIKI_CONTEXT_LOG="OFF") == "the call log is off (WIKI_CONTEXT_LOG=off)\n"
    assert log_summary(WIKI_CONTEXT_LOG="logs") == "no call log: WIKI_CONTEXT_LOG is not an absolute folder\n"
    assert log_summary(HOME=None, USERPROFILE=None) == "no call log: HOME is not set\n"


@pytest.mark.checks("wiki-context/log-summary-no-logs")
def test_log_summary_no_logs(home):
    assert log_summary() == "no calls logged\n"
    assert not list(home.iterdir())


# --- the edges -----------------------------------------------------------------------------

@pytest.mark.checks("wiki-context/log-summary-unlisted")
def test_log_summary_unlisted(logs, monkeypatch):
    """The folder of the logs can't be listed: why, without its path."""
    def refused(path):
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr(os, "listdir", refused)
    assert log_summary() == "no call log: Permission denied\n"


def gone_stdout():
    """A pipe's writing end whose reader is gone."""
    reader, writer = os.pipe()
    os.close(reader)
    return writer


@pytest.mark.checks("wiki-context/stdout-gone")
def test_stdout_gone(monkeypatch):
    """Exit 0 and no word for each command that prints; an OSError from
    elsewhere is still an unexpected error."""
    monkeypatch.setattr(wc_git, "open_clone", lambda config: fake_wiki())
    monkeypatch.setattr(wc_setup, "usable", lambda words: True)
    wiki = ["--wiki", FOLDER]
    for argv in (["-h"], ["log-summary"], ["check", *wiki], ["setup", *wiki, "--repo", "example/shop"]):
        with open(gone_stdout(), "w", encoding="utf-8") as out:
            def main(argv, out=out):
                sys.stdout = out  # call_main puts it back
                return wiki_context.main(argv)

            r = call_main(main, argv)
        assert (r.rc, r.err) == (0, b""), (argv, r)

    def broken(config):
        raise OSError(22, "Invalid argument")

    monkeypatch.setattr(wc_git, "open_clone", broken)
    r = call_main(wiki_context.main, ["check", *wiki])
    assert (r.rc, r.out, r.err.count(b"\n")) == (3, b"", 1)


@pytest.mark.checks("wiki-context/stdout-full")
def test_stdout_full(monkeypatch):
    """Output that can't be written for another reason is no success."""
    real, silenced = wc_cli.emit, []

    def emit(stream, text):
        if stream is sys.stdout:
            raise OSError(28, "No space left on device")
        real(stream, text)

    monkeypatch.setattr(wc_cli, "emit", emit)
    monkeypatch.setattr(wc_cli, "_to_null_device", silenced.append)
    r = call_main(wiki_context.main, ["-h"])
    assert (r.rc, r.out, r.err.count(b"\n"), len(silenced)) == (3, b"", 1, 1)


@pytest.mark.skipif(not IS_WIN, reason="Windows' own spelling of a folder")
@pytest.mark.checks("wiki-context/wiki-backslashes")
def test_wiki_backslashes():
    """The wiki's name and its log folder are cut from what this gives."""
    assert wc_cli._folder({"--wiki": ("C:\\wikis\\team\\",)}) == "C:/wikis/team"


@pytest.mark.e2e_only("a real stdout nobody reads, and Python's own flush at exit")
@pytest.mark.checks("wiki-context/stdout-gone-exit")
def test_stdout_gone_exit(base_env, home):
    out = gone_stdout()
    try:
        r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", ENTRY, "-h"], env={**base_env, **home_env(home)},
                           stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, check=False)
    finally:
        os.close(out)
    assert (r.returncode, r.stderr) == (0, b"")


@pytest.mark.checks("wiki-context/unexpected-error")
def test_unexpected_error(monkeypatch):
    """Exit 3 and one line, which leaves out the exception's text; the
    traceback only when asked for."""
    def broken(argv):
        raise KeyError("C:/secret")

    monkeypatch.setattr(wc_cli, "main", broken)
    line = "wiki-context: unexpected error (KeyError); WIKI_CONTEXT_DEBUG=1 shows where\n"
    for value in (None, ""):
        r = call_main(wiki_context.main, ["check"], env={"WIKI_CONTEXT_DEBUG": value})
        assert (r.rc, r.out, r.err.decode()) == (3, b"", line)
    r = call_main(wiki_context.main, ["check"], env={"WIKI_CONTEXT_DEBUG": "1"})
    said = r.err.decode()
    assert (r.rc, r.out) == (3, b"") and said.startswith("Traceback") and said.endswith("KeyError: 'C:/secret'\n" + line)


@pytest.mark.checks("wiki-context/emit-console")
def test_emit_to_a_console():
    """A console gets text: UTF-8 bytes would show æ wrongly on Windows."""
    class Console:
        written = ""

        def isatty(self):
            return True

        def write(self, text):
            self.written += text

        def flush(self):
            pass

    console = Console()
    wc_cli.emit(console, "Størrelser\n")
    assert console.written == "Størrelser\n"
