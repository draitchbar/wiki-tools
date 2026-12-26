"""save.py: save a wiki's commits to its own remote.

`wiki.py save` (docs/adr.md, 4; {wiki} save in the skills). The model
never gets a push: this script does it, to the URL and branch pinned in
the `save` section of the wiki's committed settings file,
`.claude/settings.wiki.json`, read from HEAD (never from the working tree,
which must match it).

  save                       integrate the remote's base, then push HEAD to it
  save --check               everything but the merge and the push (a dry run)
  save --update              fetch the base from the pinned URL and merge it, no push
  save --unattended          as save; paths that need permission go to a
                             holding branch (+ a draft pull request on GitHub)
  save --update --unattended as --update; refused while a holding branch
                             (refs/heads/claude/wiki-<12 hex>) not yet in the
                             remote's base is on the remote
  save --allow <path>...     push with these paths, which need permission;
                             the list must be exactly the paths that do

Any other argument list is refused. `--plugin DIR` first (the tests')
names the plugin folder; the call form never passes it. The `--allow` call this prints is
in the wiki.py call form, the context's {wiki} line with the root filled
in: <py> -I -S -X utf8 '<root>/scripts/wiki.py' save --allow '<path>'...
(<py> `py -3` on Windows, `python3` elsewhere; <root> the plugin folder
with forward slashes, a Git Bash /c/... as C:/...).

The settings file is a JSON object of per-feature sections; saving reads
only its `save` object (other top-level keys are left to later features).
Saving is off without the file, without a `save` object, or unless
save.enabled is true. Fields of `save`: enabled (true to save), url (https://, ssh:// or user@host:path),
base (the branch), content_paths (default wiki/ raw/ outputs/ open-questions.md;
a trailing / is a folder). Paths changed between the remote's base and the
commit: within content_paths, pushed; symlinks, submodules and .gitmodules,
never; anything else, only with the user's permission (--allow, or the
holding branch).

Git runs in a cleaned environment: every inherited GIT_* variable is dropped
except GIT_SSL_CAINFO and GIT_SSL_CAPATH, and so is MSYS2_ARG_CONV_EXCL
(see clean_env); GIT_TERMINAL_PROMPT=0,
GIT_NO_REPLACE_OBJECTS=1, `-c core.hooksPath=<the plugin's git-hooks-off
folder>` and `-c http.sslVerify=true`. Pushes go to the
explicit URL, `<sha>:refs/heads/<branch>`, never forced, with
--no-follow-tags. The URL must survive `git ls-remote --get-url` unchanged,
no url.*.pushInsteadOf may exist, and in a cloud session
(CLAUDE_CODE_REMOTE=true, any case) origin must be the pinned URL; there,
every form is refused first while the `cloud` section (wiki_settings.py)
doesn't turn cloud sessions on. On github.com the
base's ruleset is checked through `gh api` (not with --update). When origin
is the pinned URL, refs/remotes/origin/<base> follows the remote's base:
to the fetched base before any merge (every form but --check), then to
the pushed commit after a save to the base (never for a holding branch);
a failure there is only a warning.

Output: stdout's first line on success is one of
  saved <short sha> to <base>
  held <branch>
  checked: would push <short sha> to <base>
  updated <base>: ff | merge | up to date
A refusal is one `save: refused: <reason>` line on stderr plus details,
exit 1; where it prints a `look:` line, `commit: <short sha> <subject>` lines
follow it, the commits changing the paths it names (save_merge.py). A merge
conflict is left in progress, exit 3: save first resolves the rule-shaped
hunks (merge_rules.py) and stages each file it fully resolved, listed on
stdout as `resolved: <path>: <rule>` lines, then the files left as
`conflict: <path>` lines; never a commit of the merge.

Test seam (tests only): WIKI_SAVE_TEST_FILE_URLS=1 (exactly "1", which no
wiki session sets) accepts a local file:///path url in the config, so the
tests use a local bare repository as the remote (no host, no UNC path).
The tests reach a github.com pin's checks in-process by patching
transport(); nothing in the environment can redirect it.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unicodedata
from typing import Any, TextIO

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import wiki_settings
from wiki_settings import CONFIG, clean_env

SECTION = "save"
DEFAULT_CONTENT = ["wiki/", "raw/", "outputs/", "open-questions.md"]
KEYS = ("enabled", "url", "base", "content_paths")
# The fields of the first, flat format: at the top level they mean a file
# written before the `save` section existed.
FLAT_KEYS = ("enabled", "url", "base")
HOLD_PREFIX = "claude/wiki-"
# A holding branch: exactly the name save gives one; other claude/wiki-*
# branches are not its business.
_HOLD_REF = re.compile(r"refs/heads/claude/wiki-[0-9a-f]{12}")
# The guard's limits for an --allow call (guard.py's SAVE_MAX_PATHS and
# SAVE_MAX_CHARS, which a hook can't share with this script; a test checks
# they are equal): a longer call is refused there, so it is never printed.
ALLOW_MAX_PATHS = 50
ALLOW_MAX_CHARS = 2000
# The guard's no_push reads a command with the word "git" and, after it,
# the word "push" as a git push (guard.py's _PUSH, on the lowercased text).
_GUARD_PUSH = re.compile(r"\bgit\b.*\bpush\b", re.ASCII | re.DOTALL)
_WORD_PUSH = re.compile(r"\bpush\b", re.ASCII)  # on the guard's text (lowercased)
_PAGE = 100  # rules asked for in one page; a full page refuses
HOOKS_DIR = "git-hooks-off"
SETUP = 'docs/setup.md, "Optional: the wiki on GitHub"'
MERGE_MSG = "Merge %s from the wiki's remote"
USAGE = ("usage: {wiki} save [--check | --update | --unattended | --update --unattended "
         "| --allow <path>...]")
FORMS = {(): "save", ("--check",): "check", ("--update",): "update",
         ("--unattended",): "unattended", ("--update", "--unattended"): "update-unattended"}
_NEVER_MODES = ("120000", "160000")
# Names that configure Claude or git: a path with one of these as a
# component, at any depth, needs permission even inside content_paths.
_CONTROL = {"claude.md", "claude.local.md", ".claude", ".mcp.json", ".gitattributes", ".gitignore",
            ".github", ".githooks"}
# A conflict left in a file: both a start and an end marker line (a lone
# ======= line is a Markdown setext heading).
_MARK_START = re.compile(rb"^<<<<<<< ", re.MULTILINE)
_MARK_END = re.compile(rb"^>>>>>>> ", re.MULTILINE)

# URL forms (printable ASCII, no spaces). The host is group 1, the path group 2.
_HOST = r"([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)"
_USER = r"(?:[A-Za-z0-9._~-]+@)?"
_URLS = (re.compile(r"https://" + _USER + _HOST + r"(?::[0-9]{1,5})?(/[!-~]*)"),
         re.compile(r"ssh://" + _USER + _HOST + r"(?::[0-9]{1,5})?(/[!-~]*)"),
         re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]*@" + _HOST + r":([!-~]+)"))
_FILE_URL = re.compile(r"file://(/(?!/)[!-~]*)")  # no host, no UNC (file:////)
_GH_NAME = re.compile(r"[A-Za-z0-9._-]+")
_GH_BRANCH = re.compile(r"[A-Za-z0-9._/-]+")
_BAD_REF = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]")
_PUSH_INSTEAD = re.compile(r"url\..*\.pushinsteadof", re.DOTALL)  # git's ^...$, . matching \n too
_FETCHED = re.compile(rb"([0-9a-f]{40}|[0-9a-f]{64})(?:\t|\n|\Z)")  # FETCH_HEAD's first sha


class Refused(Exception):  # noqa: N818  # named for the outcome it prints (save: refused:)
    """`save: refused: <reason>` and the details on stderr, exit 1."""

    def __init__(self, reason: str, *details: str) -> None:
        super().__init__(reason)
        self.reason, self.details = reason, details


class Conflict(Exception):  # noqa: N818  # named for the outcome: a merge left in progress
    """A merge left in progress with these files unmerged (and these
    (path, rule) resolved by save, with these warnings): exit 3."""

    def __init__(self, base: str, files: list[str], resolved: list[tuple[str, str]], warnings: list[str]) -> None:
        super().__init__(base)
        self.base, self.files, self.resolved, self.warnings = base, files, resolved, warnings


class Progress:
    """What run() has pushed and has to say, for main() also when an exception ends the run."""

    def __init__(self) -> None:
        self.warnings: list[str] = []  # for stderr once the save is done (a refusal shows only its own)
        self.pushes: list[str] = []  # "<sha> is on <branch>"

    def warn(self, text: str | None) -> None:
        if text:
            self.warnings.append(text)

    def pushed(self, sha: str, branch: str) -> None:
        self.pushes.append("%s is on %s" % (sha[:12], branch))


def _put(stream: TextIO, s: str) -> None:
    """Text as UTF-8 bytes; a path that isn't UTF-8 goes out as git gave it."""
    stream.buffer.write(s.encode("utf-8", "surrogateescape"))
    stream.flush()


def _say(s: str) -> None:
    _put(sys.stdout, s + "\n")


def _warn(s: str) -> None:
    sys.stdout.flush()
    _put(sys.stderr, "save: %s\n" % s)


def _file_urls_on() -> bool:
    """The file:// test seam (see the docstring)."""
    return os.environ.get("WIKI_SAVE_TEST_FILE_URLS") == "1"


# --- the config ------------------------------------------------------------

def valid_branch(name: str) -> bool:
    """A branch name git accepts (`git check-ref-format --branch`, the
    common rules)."""
    if not name or name.startswith(("-", "/")) or name.endswith(("/", ".", ".lock")):
        return False
    if name == "@" or ".." in name or "//" in name or "@{" in name or _BAD_REF.search(name):
        return False
    return all(not c.startswith(".") and not c.endswith(".lock") for c in name.split("/"))


def url_parts(url: str) -> tuple[str, str] | None:
    """(host in lower case, path) of an accepted URL form, else None. A
    file:// URL only with the test seam (host "")."""
    for rx in _URLS:
        m = rx.fullmatch(url)
        if m:
            return m.group(1).lower(), m.group(2)
    if _file_urls_on():
        m = _FILE_URL.fullmatch(url)
        if m:
            return "", m.group(1)
    return None


def normal(url: str) -> str:
    """For comparing two spellings: the host in lower case, no trailing /
    or .git."""
    p = url_parts(url)
    if p and p[0]:
        i = url.lower().find(p[0])
        url = url[:i] + p[0] + url[i + len(p[0]):]
    url = url.rstrip("/")
    return url[:-4].rstrip("/") if url.endswith(".git") else url


def github_repo(url: str) -> tuple[str, str] | None:
    """(owner, repo) of a URL on GitHub (github.com, or a host under it such
    as ssh.github.com), else None. A GitHub URL whose owner or repo gh
    would expand, or that breaks the API path, refuses: it must never fall
    back to the unchecked other-host case."""
    p = url_parts(url)
    if not p or not (p[0] == "github.com" or p[0].endswith(".github.com")):
        return None
    path = p[1].strip("/").removesuffix(".git")
    parts = path.split("/")
    if len(parts) != 2 or not all(_GH_NAME.fullmatch(x) for x in parts):
        raise Refused("can't check a GitHub repository named %s" % path,
                      "Pin the URL as https://github.com/<owner>/<repo> (you, not Claude).")
    return parts[0], parts[1]


def content_path_error(p: object) -> str | None:
    if not isinstance(p, str) or not p:
        return "%s is not a non-empty string" % json.dumps(p)
    if p.startswith("/") or "\\" in p:
        return "%s must be relative, with / as separator" % json.dumps(p)
    if any(c in ("", ".", "..") for c in p.rstrip("/").split("/")):
        return "%s has an empty, . or .. part" % json.dumps(p)
    return None


def flat_keys(cfg: object) -> list[str]:
    """The save fields a settings file has at its top level (the old,
    flat format), which saving ignores."""
    return [k for k in FLAT_KEYS if isinstance(cfg, dict) and k in cfg]


def validate(sec: object) -> tuple[list[str], list[str]]:
    """(errors, unknown keys) of a parsed `save` section; messages and
    keys are named save.<field>."""
    if not isinstance(sec, dict):
        return ["`save` must be a JSON object"], []
    errs: list[str] = []
    if not isinstance(sec.get("enabled"), bool):
        errs.append("`save.enabled` must be true or false")
    url = sec.get("url")
    if not isinstance(url, str) or url_parts(url) is None:
        errs.append("`save.url` must be an https://, ssh:// or user@host:path URL")
    base = sec.get("base")
    if not isinstance(base, str) or not valid_branch(base):
        errs.append("`save.base` must be a branch name")
    cps = sec.get("content_paths", DEFAULT_CONTENT)
    if not isinstance(cps, list):
        errs.append("`save.content_paths` must be a list of paths")
    else:
        errs += ["`save.content_paths`: %s" % e for e in map(content_path_error, cps) if e]
    return errs, sorted("save." + k for k in sec if k not in KEYS)


def in_content(path: str, cps: list[str]) -> bool:
    return any(path.startswith(c) if c.endswith("/") else path == c for c in cps)


# --- git -------------------------------------------------------------------

def hooks_dir() -> str:
    """The plugin's empty hooks folder (core.hooksPath for every git call):
    it holds only its README, never a hook."""
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), HOOKS_DIR)
    try:
        extra = sorted(e for e in os.listdir(d) if e != "README")
    except OSError:
        raise Refused("the plugin's empty hooks folder %s is missing; reinstall the wiki plugin"
                      % d.replace("\\", "/")) from None
    if extra:
        raise Refused("the plugin's hooks folder %s must hold only its README, not %s"
                      % (d.replace("\\", "/"), " ".join(extra)))
    return d.replace("\\", "/")


class Git:
    """git in the cleaned environment, in the wiki's root."""

    def __init__(self) -> None:
        self.env = clean_env()
        self.hooks = hooks_dir()
        self.root: str | None = None
        # One call (a process is slow on Windows, #123): the root, MERGE_HEAD's and FETCH_HEAD's
        # paths from here (files, also with reftable), HEAD's commit (head, fixed until integrate);
        # when it fails, one without HEAD tells no commit yet (head "") from no repo. Any
        # other line count (a newline in a path) refuses.
        start = ("rev-parse", "--show-toplevel", "--git-path", "MERGE_HEAD", "--git-path", "FETCH_HEAD")
        r, n = self.run(*start, "--verify", "-q", "HEAD^{commit}"), 4
        if r.returncode != 0:
            r, n = self.run(*start), 3
        got = r.stdout.decode("utf-8", "surrogateescape").split("\n") if r.returncode == 0 else []
        if len(got) != n + 1 or got[n] or not got[0]:
            raise Refused("not inside a git repo; run it from the wiki")
        self.root, self.head = got[0], (got[3] if n == 4 else "")
        self.merge_head, self.fetch_head = (os.path.join(os.getcwd(), p) for p in got[1:3])

    def argv(self, *args: str) -> list[str]:
        return ["git", "-c", "core.hooksPath=" + self.hooks, "-c", "http.sslVerify=true", *args]

    def run(self, *args: str, input: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(self.argv(*args),
                                  cwd=self.root, env=self.env, input=input,
                                  capture_output=True, check=False)
        except OSError as e:
            raise Refused("git can't be started: %s" % e) from None

    def out(self, *args: str) -> str | None:
        """stdout, or None when git fails."""
        r = self.run(*args)
        return r.stdout.decode("utf-8", "surrogateescape") if r.returncode == 0 else None

    def ok(self, *args: str) -> bool:
        return self.run(*args).returncode == 0

    def must(self, why: str, *args: str) -> str:
        r = self.run(*args)
        if r.returncode != 0:
            raise Refused(why, *output_lines(r.stderr))
        return r.stdout.decode("utf-8", "surrogateescape")

    def blob(self, spec: str) -> bytes | None:
        r = self.run("cat-file", "blob", spec)
        return r.stdout if r.returncode == 0 else None

    def short(self, sha: str) -> str:
        return (self.out("rev-parse", "--short", sha) or sha[:7]).strip()


def output_lines(b: bytes) -> list[str]:
    return [ln for ln in b.decode("utf-8", "surrogateescape").replace("\r", "").split("\n") if ln]


# --- the steps ---------------------------------------------------------------

# What the guard lets through after --allow: plain tokens, so no quoting,
# wildcard, shell or brace character, no space or control character.
_ALLOW_BAD = re.compile(r"""[\s*?\[\]\\{}()~#="'!$`&|;<>^]""")
# The call form's quoted argument '<text>' (guard.py's _CF_TEXT_ASCII,
# _CF_INVISIBLE, _CF_DRIVE and _CF_DOTDOT, which a hook can't share with
# this script; a test checks they are equal, the text set a subset): ASCII letters, digits, space
# and these; any other character only as a visible Unicode letter, mark or
# digit.
_CF_TEXT_ASCII = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _.,:+@%=/-*?[]#")
_CF_INVISIBLE = re.compile("[͏ᅟᅠ឴឵᠋-᠏ㅤ︀-️ﾠ"
                           "\U000e0100-\U000e01ef]")
_CF_DRIVE = re.compile(r"[A-Za-z]:/", re.ASCII)
_CF_DOTDOT = re.compile(r"(?:\A|[/=:,@ ])\.\.(?=\Z|[/=:,@ ])")
_GIT_BASH_DRIVE = re.compile(r"/([A-Za-z])(?=/|\Z)", re.ASCII)


def allow_path_ok(p: str) -> bool:
    """A path that can follow --allow: relative, no .. part, no leading -
    or /, nothing outside plain tokens, printable."""
    return (bool(p) and p.isprintable() and not p.startswith(("-", "/"))
            and not _ALLOW_BAD.search(p) and ".." not in p.split("/"))


def parse_args(argv: list[str]) -> tuple[str, list[str]]:
    """Exactly one of the accepted argument lists; no abbreviation, no
    --flag=value form."""
    t = tuple(argv)
    if t in FORMS:
        return FORMS[t], []
    if len(t) >= 2 and t[0] == "--allow":
        bad = [p for p in t[1:] if not allow_path_ok(p)]
        if bad:
            raise Refused("not a plain relative path after --allow: %s" % shlex.join(bad),
                          "--allow takes the paths save printed: relative, with no .. part, no "
                          "leading - or /, no space, quote, wildcard, shell or control character.")
        return "allow", list(t[1:])
    raise Refused("unknown arguments: %s" % (shlex.join(argv) or "(none)"), USAGE)


def load_config(g: Git, head: bytes | None) -> dict[str, Any]:
    """The `save` section of HEAD's file (head, its bytes), checked; the
    working tree's copy of the whole file must match HEAD's."""
    if head is None:
        raise Refused("saving is off for this wiki (no committed %s)" % CONFIG)
    # Through git, so line-ending conversion (core.autocrlf) counts as no
    # change; staged and working-tree changes both refuse. A clean file takes
    # one status call; else the diffs decide (status lists a CRLF copy of an LF blob).
    if ((g.out("status", "--porcelain", "-z", "--", CONFIG) != ""
         and (not g.ok("diff", "--quiet", "--no-ext-diff", "HEAD", "--", CONFIG)
              or not g.ok("diff", "--quiet", "--no-ext-diff", "--cached", "HEAD", "--", CONFIG)))
            or not os.path.isfile(os.path.join(str(g.root), CONFIG))):
        raise Refused("%s differs from the committed one" % CONFIG,
                      "Commit or restore it (you, not Claude): saving reads only the committed config.")
    try:
        cfg = json.loads(head.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise Refused("%s is not valid JSON: %s" % (CONFIG, e)) from None
    if not isinstance(cfg, dict):
        raise Refused("saving is off for this wiki (%s is not a JSON object)" % CONFIG)
    sec = cfg.get(SECTION)
    if not isinstance(sec, dict):
        flat = flat_keys(cfg)
        raise Refused("saving is off for this wiki (no `save` section in %s)" % CONFIG,
                      *(["Move %s under `save` (you, not Claude): saving reads only that section."
                         % ", ".join("`%s`" % k for k in flat)] if flat else []))
    if sec.get("enabled") is not True:
        raise Refused("saving is off for this wiki (`save.enabled` isn't true in %s)" % CONFIG)
    errs, _ = validate(sec)
    if errs:
        raise Refused("%s is invalid: %s" % (CONFIG, "; ".join(errs)))
    sec.setdefault("content_paths", list(DEFAULT_CONTENT))
    return sec


def check_url(g: Git, url: str) -> str | None:
    """The URL git will really use is the pinned one. In a cloud session,
    returns origin's URL (for track_origin; git config doesn't change
    during a save), else None."""
    # git's config in one call: (key as --get-regexp matches it, value or None); pi as it prints them.
    conf = [(k, v if nl else None) for k, nl, v in
            (e.partition("\n") for e in g.must("can't read git's config", "config", "-z", "--list").split("\0") if e)]
    pi = "".join(k + ("" if v is None else " " + v) + "\n" for k, v in conf if _PUSH_INSTEAD.fullmatch(k))
    if pi:
        raise Refused("git config has a url.*.pushInsteadOf setting, which could send the push "
                      "elsewhere", *pi.rstrip("\n").split("\n"),
                      "Remove it (you, not Claude): `git config --show-origin --get-regexp "
                      "pushinsteadof` shows where it is.")
    # git takes a URL argument as a remote's name first: remote.<url>.pushurl
    # (or .url, ...) would send the push elsewhere. Spellings git might
    # match are refused too.
    named = sorted({k for k, _ in conf if k.startswith("remote.") and k.count(".") >= 2
                    and normal(k[len("remote."):k.rindex(".")]) == normal(url)})
    if named:
        raise Refused("git config has a remote named like the wiki's URL, which could send the push "
                      "elsewhere", *named,
                      "Remove it (you, not Claude): `git config --show-origin --get-regexp '^remote\\.'` "
                      "shows where it is.")
    r = g.run("remote", "get-url", "--push", "--all", url)
    if r.returncode == 0 and any(ln != url for ln in output_lines(r.stdout)):
        raise Refused("git has a remote named like the wiki's URL, which could send the push elsewhere",
                      *output_lines(r.stdout))
    got = (g.out("ls-remote", "--get-url", url) or "").rstrip("\r\n")
    if got != url:
        raise Refused("git rewrites the wiki's URL %s to %s (a url.*.insteadOf setting)" % (url, got),
                      "Remove that setting (you, not Claude): `git config --show-origin "
                      "--get-regexp insteadof` shows where it is.")
    if wiki_settings.in_cloud():
        origin = (g.out("ls-remote", "--get-url", "origin") or "").rstrip("\r\n")
        if normal(origin) != normal(url):
            raise Refused("this session's repository is not the wiki's pinned remote",
                          "origin: %s" % origin, "pinned: %s" % url)
        return origin
    return None


def transport(url: str) -> str:
    """The URL git talks to: the pinned one. (The tests patch this function
    in-process to reach a local repository for a github.com pin.)"""
    return url


def gh_json(gh: str, env: dict[str, str], *args: str, body: object = None) -> object:
    """`gh api --hostname github.com ARGS` as JSON; GH_HOST is dropped, so
    gh can't be pointed at another host. A body goes as JSON on stdin
    (`--input -`), never in the arguments: on Windows gh can be a .cmd
    launcher, which cuts an argument at a newline."""
    env = {k: v for k, v in env.items() if k.upper() != "GH_HOST"}
    argv = [gh, "api", "--hostname", "github.com", *args]
    if body is not None:
        argv += ["--input", "-"]
    try:
        r = subprocess.run(argv, env=env,
                           input=b"" if body is None else json.dumps(body).encode("utf-8"),
                           capture_output=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise _GhError("gh can't be run: %s" % e) from None
    if r.returncode != 0:
        msg = output_lines(r.stderr) or output_lines(r.stdout) or ["gh exit %d" % r.returncode]
        raise _GhError(msg[-1])
    try:
        return json.loads(r.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise _GhError("gh's reply is not JSON") from None


class _GhError(Exception):
    pass


def protection(g: Git, url: str, base: str) -> str:  # noqa: C901, PLR0912  # docs/adr.md, 22
    """The base refuses force pushes and deletion: checked on GitHub; for
    another host, the reminder to print when the save is done."""
    gr = github_repo(url)
    if gr is None:
        host = (url_parts(url) or ("the host", ""))[0] or "this host"
        return ("note: %s can't be checked from here; it must refuse force pushes and deletion "
                "of %s (docs/setup.md)" % (host, base))
    o, r = gr
    if not _GH_BRANCH.fullmatch(base):
        raise Refused("can't check GitHub's protection of a branch named %s" % base)
    gh = shutil.which("gh")
    fix = "Set up the ruleset as %s shows." % SETUP
    if not gh:
        raise Refused("gh isn't installed, so %s/%s's protection of %s can't be checked" % (o, r, base),
                      fix)
    try:
        rules = gh_json(gh, g.env, "repos/%s/%s/rules/branches/%s?per_page=%d" % (o, r, base, _PAGE))
        if not isinstance(rules, list):
            raise _GhError("the rules reply is not a list")  # noqa: TRY301  # refused below, as an error of gh's own
        if len(rules) >= _PAGE:
            raise Refused("%s/%s has %d or more rules on %s; too many to check" % (o, r, _PAGE, base), fix)
        rules = [x for x in rules if isinstance(x, dict)]
        types = {x.get("type") for x in rules}
        missing = [t for t in ("non_fast_forward", "deletion") if t not in types]
        if missing:
            raise Refused("%s/%s doesn't protect %s: no %s rule" % (o, r, base, " or ".join(missing)),
                          fix)
        ids: set[int] = set()
        for x in rules:
            if x.get("type") not in ("non_fast_forward", "deletion"):
                continue
            i = x.get("ruleset_id")
            if not isinstance(i, int) or isinstance(i, bool):
                raise Refused("%s/%s's %s rule names no ruleset, so who can bypass it can't be checked"
                              % (o, r, x.get("type")), fix)
            ids.add(i)
        for i in sorted(ids):
            rs = gh_json(gh, g.env, "repos/%s/%s/rulesets/%d" % (o, r, i))
            if not isinstance(rs, dict) or "current_user_can_bypass" not in rs:
                raise Refused("%s/%s's ruleset %d doesn't say whether you can bypass it (no "
                              "current_user_can_bypass)" % (o, r, i), fix)
            by = rs["current_user_can_bypass"]
            if by != "never":
                raise Refused("%s/%s's ruleset %d lets you bypass it (current_user_can_bypass: %s)"
                              % (o, r, i, by), fix)
    except _GhError as e:  # GitHub answers 404 also for a repository gh's account can't see
        hint = ("gh's active account may have no access to %s/%s (GitHub answers 404 then too): check "
                "`gh auth status` and switch with `gh auth switch -u <account>`." % (o, r))
        raise Refused("can't check %s/%s's protection of %s: %s" % (o, r, base, e),
                      *([hint] if "HTTP 404" in str(e) else []), fix) from None
    return ""


def remote_heads(g: Git, turl: str) -> dict[str, str]:
    """ref -> sha of the remote's branches."""
    out = g.must("can't reach the wiki's remote", "ls-remote", "--heads", turl)
    heads = {}
    for ln in out.split("\n"):
        sha, _, ref = ln.partition("\t")
        if ref:
            heads[ref] = sha
    return heads


def fetch_base(g: Git, turl: str, base: str) -> tuple[str, str]:
    """The remote's base, fetched (and the history unshallowed once when
    HEAD and it have no merge base): its sha and that merge base."""
    g.must("can't fetch %s from the wiki's remote" % base,
           "fetch", "--no-tags", "--no-recurse-submodules", turl, "refs/heads/" + base)
    try:  # the fetched sha, from FETCH_HEAD itself
        with open(g.fetch_head, "rb") as f:
            m = _FETCHED.match(f.readline())
    except OSError:
        m = None
    if m is None:
        raise Refused("can't fetch %s from the wiki's remote" % base)
    rsha = m.group(1).decode("ascii")
    mb = g.out("merge-base", "HEAD", rsha)
    if mb is None:
        if (g.out("rev-parse", "--is-shallow-repository") or "").strip() == "true":
            g.must("can't fetch the full history of %s" % base, "fetch", "--unshallow", "--no-tags",
                   "--no-recurse-submodules", turl, "refs/heads/" + base)
        mb = g.out("merge-base", "HEAD", rsha)
        if mb is None:
            raise Refused("this wiki and its remote's %s share no history" % base)
    return rsha, mb.strip()


def check_pin(g: Git, rsha: str, url: str, own: list[str]) -> list[str]:  # noqa: PLR0911  # docs/adr.md, 22
    """A different pin on the remote: the change must come from the user.
    Returns the content_paths that sort the paths: the remote base's (a
    commit can't widen them for itself), the defaults when its `save`
    section lacks them or the file or section is unreadable, this
    commit's (own) when it has no file or no `save` key."""
    b = g.blob("%s:%s" % (rsha, CONFIG))
    if b is None:
        return own
    try:
        rc = json.loads(b.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return list(DEFAULT_CONTENT)
    if not isinstance(rc, dict):
        return list(DEFAULT_CONTENT)
    if SECTION not in rc:
        return own
    rc = rc[SECTION]
    if not isinstance(rc, dict):
        return list(DEFAULT_CONTENT)
    if isinstance(rc.get("url"), str) and rc["url"] != url:
        raise Refused("the wiki's remote pins %s, this commit %s" % (rc["url"], url),
                      "A change of the pin comes from you, through the remote: pull it by hand "
                      "(you, not Claude).")
    cps = rc.get("content_paths", DEFAULT_CONTENT)
    if not isinstance(cps, list) or any(content_path_error(p) for p in cps):
        return list(DEFAULT_CONTENT)
    return [str(p) for p in cps]


def ancestor(g: Git, a: str, b: str) -> bool:
    return g.ok("merge-base", "--is-ancestor", a, b)


def integrate(g: Git, head: str, rsha: str, mb: str, base: str) -> str:
    """Bring the remote's base into HEAD (head; mb their merge base): "up
    to date", "ff" or "merge"."""
    # One is an ancestor of the other exactly when it is their merge base.
    if mb == rsha:
        return "up to date"
    if mb == head:
        g.must("can't fast-forward to %s from the wiki's remote" % base, "merge", "--ff-only", rsha)
        return "ff"
    r = g.run("merge", "--no-ff", "--no-edit", "-m", MERGE_MSG % base, rsha)
    if r.returncode == 0:
        return "merge"
    if os.path.exists(g.merge_head):
        out = g.out("diff", "--name-only", "--diff-filter=U", "-z") or ""
        import save_merge
        resolved, left, warns = save_merge.resolve_rules(g, sorted({f for f in out.split("\0") if f}))
        raise Conflict(base, left, resolved, warns)
    raise Refused("can't merge %s from the wiki's remote" % base, *output_lines(r.stderr + r.stdout))


def changes(g: Git, a: str, b: str) -> list[tuple[str, str, str, str]]:
    """(old mode, new mode, new blob, path) of each path changed a..b."""
    return parse_raw(g.must("can't list the changes", "diff", "--raw", "--no-renames", "--no-abbrev",
                            "--no-ext-diff", "-z", a, b))


def parse_raw(out: str) -> list[tuple[str, str, str, str]]:
    """(old mode, new mode, new blob, path) of each entry of `git diff --raw -z` output."""
    toks = out.split("\0")
    res = []
    for meta, path in zip(toks[0::2], toks[1::2], strict=False):
        f = meta.lstrip(":").split(" ")
        if len(f) >= 4 and path:
            res.append((f[0], f[1], f[3], path))
    return res


def marked(g: Git, ch: list[tuple[str, str, str, str]]) -> list[str]:
    """Changed files (text, still there) that hold conflict markers."""
    todo = [(blob, path) for om, nm, blob, path in ch
            if nm.startswith("100") and blob.strip("0")]
    if not todo:
        return []
    bad: list[str] = []
    try:
        p = subprocess.Popen(g.argv("cat-file", "--batch"), cwd=g.root, env=g.env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise Refused("git can't be started: %s" % e) from None
    assert p.stdin is not None and p.stdout is not None
    try:
        # One blob at a time: a wiki's raw/ can be large.
        for blob, path in todo:
            why = "can't read %s to check it for conflict markers" % path
            try:
                p.stdin.write(blob.encode("ascii") + b"\n")
                p.stdin.flush()
                head = p.stdout.readline().split()
            except (OSError, UnicodeEncodeError):
                raise Refused(why) from None
            if len(head) != 3 or head[1] != b"blob" or not head[2].isdigit():
                raise Refused(why)
            size = int(head[2])
            body = p.stdout.read(size)
            if len(body) != size or p.stdout.read(1) != b"\n":
                raise Refused(why)
            if b"\0" not in body[:8000] and _MARK_START.search(body) and _MARK_END.search(body):
                bad.append(path)
    finally:
        with contextlib.suppress(OSError):
            p.stdin.close()
        p.stdout.close()
        p.wait()
    return bad


def tiers(ch: list[tuple[str, str, str, str]], cps: list[str]) -> tuple[list[str], list[str]]:
    """(never, needs permission) paths, each sorted."""
    # A symlink or submodule removed (or turned into a file) needs
    # permission; one added or changed is never saved.
    never = sorted({p for _, nm, _, p in ch if nm in _NEVER_MODES
                    or _parts(p) & {".gitmodules"}}, key=_key)
    perm = sorted({p for om, _, _, p in ch if p not in never
                   and (p == CONFIG or om in _NEVER_MODES or is_control(p)
                        or not in_content(p, cps))}, key=_key)
    return never, perm


def is_control(path: str) -> bool:
    """A component of path names a control file (_CONTROL), at any depth."""
    return bool(_parts(path) & _CONTROL)


def printable(s: str) -> str:
    """s with each character of category Cc, Cf, Zl or Zp as `?`; lone
    surrogates (bytes of a non-UTF-8 path) kept as they are."""
    return "".join("?" if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in s)


def _parts(p: str) -> set[str]:
    """The path's components in lower case (case-insensitive file systems)."""
    return {c.lower() for c in p.split("/")}


def _key(p: str) -> bytes:
    return p.encode("utf-8", "surrogateescape")


_WAY_OUT = "Rename it, or save with --unattended (a holding branch for you to merge)"
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_STASH_PUSH = re.compile(r"\bgit(\.exe)?\s+stash\s+push\b", re.ASCII)


def _guard_text(s: str) -> str:
    """The text the guard's no_push matches: ASCII lowercased, \\ as /,
    `git stash push` taken out (guard.py's norm and _STASH_PUSH)."""
    return _STASH_PUSH.sub("git stash", s.replace("\\", "/").translate(_ASCII_LOWER))


def call_root(plugin: str) -> tuple[str, str]:
    """(the plugin folder as the call form names it, "") or ("", why no
    call can name it), as the session context's header decides: forward
    slashes, on Windows a Git Bash /c/... as C:/...; never a root holding
    a quote mark (', or a typographic one PowerShell reads as a quote:
    session_start.unquotable) or a control character (Unicode Cc), and on
    Windows only a drive path (the guard takes no //server/share or //?/
    root). Other characters (U+00A0, U+3000 and the like) go in '...'."""
    root = plugin.replace("\\", "/")
    m = _GIT_BASH_DRIVE.match(root) if os.name == "nt" else None
    if m:
        root = m.group(1).upper() + ":" + root[2:]
    import session_start
    if session_start.unquotable(root):
        return "", "holds a quote mark (' or a typographic one) or a control character"
    if os.name == "nt" and not _CF_DRIVE.match(root):
        return "", "is not on a drive (a network or \\\\?\\ path)"
    return root, ""


def wiki_call(root: str) -> str:
    """The context's {wiki} line for root (call_root's), up to the
    command."""
    return "%s -I -S -X utf8 '%s/scripts/wiki.py'" % ("py -3" if os.name == "nt" else "python3", root)


def call_arg_ok(p: str) -> bool:  # noqa: PLR0911  # docs/adr.md, 22
    """True if p can be written as '<p>' in the call form: the guard's
    _cf_arg_problem finds nothing in it (a leading @, a file argument's
    mark there, is checked as the guard does: the rest as a relative path;
    wiki.py hands save the argument as it is)."""
    if not p or not all(c in _CF_TEXT_ASCII or (c >= "\x80" and not _CF_INVISIBLE.match(c)
                                                and unicodedata.category(c)[0] in "LMN") for c in p):
        return False
    if p[0] == "@":
        p = p[1:]
        if not p or _CF_DRIVE.match(p):
            return False
    if p[0] in "-@~/":
        return False
    s = p[3:] if _CF_DRIVE.match(p) else p
    if any(bad in s for bad in ("=/", "=~", ":/")) or _CF_DOTDOT.search(p):
        return False
    if "/" in p:
        # Git Bash would rewrite it as a path.
        if not (p[0].isalnum() or p[0] == ".") or ":" in (p[2:] if _CF_DRIVE.match(p) else p):
            return False
        if any(c == "=" and not (i + 1 < len(p) and (p[i + 1].isalnum() or p[i + 1] == "."))
               for i, c in enumerate(p)):
            return False
    return True


# The look: line's folders: the guard refuses a command naming a path
# under .claude/settings, sources, skills, agents or plugins, a .mcp.json or
# .github/hooks and the like (docs/dev/guard-internals.md), not the bare folder. A
# simpler rule than the guard's, not imported from it; a test runs the guard.
_LOOK_GITHUB = {"hooks", "copilot", "skills", "agents", "mcp.json"}


def look_folder(path: str) -> str:
    """A path under .claude/ or a protected one under .github/ as that
    folder (a/.claude/x: a/.claude), a .mcp.json as its folder (. at the
    root), any other path as it is."""
    parts = path.split("/")
    low = [c.lower() for c in parts]
    for i, c in enumerate(low[:-1]):
        if c == ".claude" or (c == ".github" and low[i + 1] in _LOOK_GITHUB):
            return "/".join(parts[:i + 1])
    if low[-1] == ".mcp.json":
        return "/".join(parts[:-1]) or "."
    return path


def look_line(frm: str, to: str, perm: list[str]) -> str:
    """The diff of the paths that need permission, in the form the guard
    runs: each look_folder once, in order."""
    paths = dict.fromkeys(look_folder(p) for p in perm)
    return "look: git diff %s %s -- %s" % (frm, to, " ".join(shlex.quote(p) for p in paths))


def call(plugin: str, paths: list[str]) -> str:
    """The detail line with the exact --allow call (or the plain one, with
    no paths) in the call form, as the guard asks for it; when the guard
    would refuse that call (a path it can't pass, more than its limits,
    the words git and push) or no call can name the plugin's folder, the
    way out instead."""
    bad = [p for p in paths if not allow_path_ok(p) or not call_arg_ok(p)]
    if bad:
        return "can't be allowed by --allow: %s. %s" % (" ".join(shlex.quote(p) for p in bad), _WAY_OUT)
    if len(paths) > ALLOW_MAX_PATHS or len(" ".join(["--allow", *paths])) > ALLOW_MAX_CHARS:
        return ("can't be allowed by --allow: %d paths, more than one call carries (at most %d paths "
                "and %d characters). Save with --unattended (a holding branch for you to merge)"
                % (len(paths), ALLOW_MAX_PATHS, ALLOW_MAX_CHARS))
    root, why = call_root(plugin)
    if why:
        return ("the plugin's path %s %s, so no call can name it; run save from a plugin path "
                "without that" % (plugin, why))
    line = wiki_call(root) + " save" + (" --allow" + "".join(" '%s'" % p for p in paths) if paths else "")
    if _GUARD_PUSH.search(_guard_text(line)):
        # The guard's no_push would refuse the call: name the paths with the
        # word push; with none, it and git are both in the plugin's path.
        culprits = [p for p in paths if _WORD_PUSH.search(_guard_text(p))]
        if culprits:
            return ("can't be allowed by --allow: %s (the guard refuses a call that holds the words "
                    "git and push, as a git push). %s" % (" ".join(culprits), _WAY_OUT))
        return ("the plugin's path %s holds the words git and push, which the guard refuses as a git "
                "push; run save from a plugin path without them" % root)
    return "run: " + line


def push(g: Git, turl: str, url: str, sha: str, branch: str, held: bool = False) -> None:  # noqa: PLR0913  # docs/adr.md, 22
    r = g.run("push", "--no-follow-tags", "--no-signed", "--recurse-submodules=no", turl,
              "%s:refs/heads/%s" % (sha, branch))
    if r.returncode != 0:
        err = output_lines(r.stderr)
        if any("[rejected]" in ln or "non-fast-forward" in ln or "fetch first" in ln for ln in err):
            if held:
                raise Refused("%s already exists on the wiki's remote: merge it, then delete the branch"
                              % branch, *err)
            raise Refused("%s on the wiki's remote moved meanwhile; run save again" % branch, *err)
        raise Refused("the push to %s failed" % url, *err)


def track_origin(g: Git, url: str, base: str, sha: str, origin: str | None) -> tuple[str, str | None]:
    """When the remote named origin is the pinned URL (a cloud session's
    clone), move refs/remotes/origin/<base> to what the remote's base now
    is: the push went to the URL, not to origin, so git's own view of
    origin would lag. Only ever after the remote's base is known; a
    failure is a warning, never a refusal (the push already happened).
    origin: its URL as check_url read it, None when it didn't; returns the URL used and the warning."""
    if origin is None:
        origin = (g.out("ls-remote", "--get-url", "origin") or "").rstrip("\r\n")
    if normal(origin) != normal(url):
        return origin, None
    r = g.run("update-ref", "refs/remotes/origin/" + base, sha)
    why = " ".join(output_lines(r.stderr)) or "git update-ref failed"
    return origin, ("warning: origin/%s not updated: %s" % (base, why) if r.returncode != 0 else None)


def open_pr(g: Git, url: str, branch: str, base: str, perm: list[str]) -> str | None:
    """A draft pull request for the holding branch (GitHub, REST), or the warning or note to show."""
    gr = github_repo(url)
    if gr is None:
        return ("note: open a merge request for %s into %s on the wiki's host; merging it is the "
                "permission: merge it, then delete the branch" % (branch, base))
    gh = shutil.which("gh")
    body = ("An unattended wiki run changed paths that need your permission:\n\n%s\n\n"
            "Look at the diff; merging this pull request is the permission. Merge it, then delete "
            "the branch: unattended runs stop while it is there (after a squash merge too)."
            % "\n".join("- `%s`" % p for p in perm))
    u, why = None, "gh isn't installed"
    if gh:
        try:
            pr = gh_json(gh, g.env, "-X", "POST", "repos/%s/%s/pulls" % gr,
                         body={"title": "Wiki changes that need your permission", "head": branch,
                               "base": base, "body": body, "draft": True})
            u, why = (pr.get("html_url") if isinstance(pr, dict) else None), "no html_url in the reply"
        except _GhError as e:
            why = str(e)
    if not isinstance(u, str):
        return "warning: no draft pull request opened (%s); open one for %s into %s" % (why, branch, base)
    _say("draft pull request: %s" % u)
    return None


def dirty_warning(g: Git) -> str | None:
    dirty = g.out("status", "--porcelain", "-z")
    return "warning: uncommitted changes aren't saved, only commits (`git status` lists them)" if dirty else None


# --- the forms --------------------------------------------------------------

def run(progress: Progress, form: str, allow: list[str], plugin: str) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    g = Git()
    # In a cloud session, HEAD's settings file is read first: every form is refused while
    # cloud sessions are off. Elsewhere it is read where the config is (the same call count).
    remote = wiki_settings.in_cloud()
    blob = g.blob("HEAD:" + CONFIG) if remote and g.head else None
    if remote and not (c := wiki_settings.cloud_of(blob)).on:
        raise Refused("cloud sessions are off for this wiki (%s)" % c.why, "Nothing was merged or pushed. Turn "
                      "them on in a local session (you, not Claude): %s." % wiki_settings.TURN_ON)
    if os.path.exists(g.merge_head):  # the file: one naming no commit refuses too
        raise Refused("a merge is in progress", "Resolve its conflicts, commit the merge, then save again.")
    head = g.head
    if not head:
        raise Refused("this wiki has no commit yet")
    cfg = load_config(g, blob if remote else g.blob("HEAD:" + CONFIG))
    url, base, cps = cfg["url"], cfg["base"], cfg["content_paths"]
    origin = check_url(g, url)
    turl = transport(url)
    update = form.startswith("update")
    note = "" if update else protection(g, url, base)
    heads = remote_heads(g, turl)
    if "refs/heads/" + base not in heads:
        raise Refused("the wiki's remote has no %s yet: create %s on the remote first (you, not Claude)"
                      % (base, base))
    rsha, mb = fetch_base(g, turl, base)
    cps = check_pin(g, rsha, url, cps)
    if form in ("unattended", "update-unattended"):
        # A holding branch whose tip the base already has was merged; one
        # merged by squash (or not there locally) still counts.
        held = sorted(r[len("refs/heads/"):] for r, sha in heads.items()
                      if _HOLD_REF.fullmatch(r) and not ancestor(g, sha, rsha))
        if held:
            raise Refused("a holding branch is on the wiki's remote (%s): merge it, then delete the branch"
                          % " ".join(held),
                          "An unattended save waits there for your permission; runs don't build on it.")

    if form != "check":
        # Before the merge: a save that stops after it (a conflict, a refusal,
        # a failed push) leaves the remote's commits merged in, and sync-status
        # would count them as local.
        origin, warning = track_origin(g, url, base, rsha, origin)
        progress.warn(warning)
    if update:
        how = integrate(g, head, rsha, mb, base)
        _say("updated %s: %s" % (base, how))
        return 0

    how, frm, sha = "up to date", rsha, head
    if form == "check":
        # No merge: the paths are those HEAD changed since the common base.
        frm = mb
        if mb not in (rsha, head):
            how = "merge"
        # nothing new: HEAD is in the remote's base.
        nothing = mb == head
    else:
        how = integrate(g, head, rsha, mb, base)
        if how == "ff":
            sha = rsha
        elif how == "merge":
            sha = g.must("no commit at HEAD", "rev-parse", "HEAD").strip()
        # Up to date: HEAD has rsha, so rsha has HEAD only when they are one
        # commit; a fast-forward moved HEAD to rsha; a merge is a new commit.
        nothing = sha == rsha
    ch = changes(g, frm, sha)
    bad = marked(g, ch)
    if bad:
        raise Refused("conflict markers left in %s" % " ".join(bad),
                      "Resolve them and commit, then save again.")
    never, perm = tiers(ch, cps)
    if never:
        raise Refused("symlinks and submodules are never saved: %s" % " ".join(never),
                      "Remove them from the commits (you decide how), then save again.")
    short = g.short(sha)

    def look() -> list[str]:
        import save_merge
        return [look_line(g.short(frm), short, perm), *save_merge.commit_lines(g, frm, sha, perm)]
    if form == "allow" and set(allow) != set(perm):
        if not perm:
            raise Refused("no path needs permission", call(plugin, []))
        raise Refused("the --allow list isn't the set of paths that need permission",
                      "need permission: %s" % " ".join(perm), *look(), call(plugin, perm))
    if perm and form in ("save", "check"):
        raise Refused("these changes need your permission: %s" % " ".join(perm), *look(),
                      call(plugin, perm))

    progress.warn(dirty_warning(g))
    progress.warn(note)
    if form == "check":
        _say("checked: would push %s to %s" % (short, base))
        if how == "merge":
            _say("would merge %s from the wiki's remote first" % base)
        elif nothing:
            _say("nothing new: %s already has it" % base)
        return 0
    if perm and form == "unattended":
        revs = g.must("can't list the commits", "rev-list", "--reverse", "%s..%s" % (rsha, sha)).split()
        branch = HOLD_PREFIX + revs[0][:12]
        push(g, turl, url, sha, branch, held=True)
        progress.pushed(sha, branch)
        _say("held %s" % branch)
        progress.warn(open_pr(g, url, branch, base, perm))
        _say("needs your permission: %s" % " ".join(perm))
        return 0
    if not nothing:
        push(g, turl, url, sha, base)
        progress.pushed(sha, base)
        progress.warn(track_origin(g, url, base, sha, origin)[1])  # the remote's base is now sha
    _say("saved %s to %s" % (short, base))
    if how != "up to date":
        _say("merged %s from the wiki's remote first (%s)" % (base, how))
    if nothing:
        _say("nothing new: %s already has it" % base)
    return 0


def main(argv: list[str]) -> int:
    given, argv = contract.plugin_arg(argv)
    plugin = contract.PLUGIN if given is None else given
    progress = Progress()
    try:
        form, allow = parse_args(argv)
        rc = run(progress, form, allow, plugin)
        for w in progress.warnings:
            _warn(w)
    except Refused as e:
        sys.stdout.flush()
        _put(sys.stderr, "save: refused: %s\n" % e.reason + "".join(d + "\n" for d in e.details))
        rc = 1
    except Conflict as e:
        rc = _report_conflict(e, progress.warnings + e.warnings)
    except Exception as e:  # noqa: BLE001  # the outer edge: an internal error is never a save
        sys.stdout.flush()
        if progress.pushes:
            _warn("internal error after the push (%s): %s: %s" % (", ".join(progress.pushes), type(e).__name__, e))
        else:
            _put(sys.stderr, "save: refused: internal error: %s: %s\n" % (type(e).__name__, e))
        rc = 1
    sys.stdout.flush()
    return rc


def _report_conflict(e: Conflict, warnings: list[str]) -> int:
    """stdout: a `resolved: <path>: <rule>` line per resolved file, then a
    `conflict: <path>` line per file left; stderr: the merge-conflict
    warning, then the other warnings; 3."""
    for f, rule in e.resolved:
        _say("resolved: %s: %s" % (f, rule))
    for f in e.files:
        _say("conflict: %s" % f)
    todo = ("resolve the files listed, commit the merge" if e.files or not e.resolved else
            "save resolved every file by its rules (the resolved: lines): log the merge, commit it")
    _warn("merge conflict: the merge of %s from the wiki's remote is left in progress; %s, then save "
          "again" % (e.base, todo))
    for w in warnings:
        _warn(w)
    return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
