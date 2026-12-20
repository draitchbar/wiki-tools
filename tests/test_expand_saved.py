"""wiki.py expand-saved (expand_saved.py) against test_decode_download's
throwaway wiki iw (instance gmail, a home of its own) and fake temp
folder. Every case runs in-process through `cli`; the boundary case
(BOUNDARY below) crosses the process boundary."""

import json
import os
import shutil
import time

import expand_saved
import pytest
import test_decode_download as tdd

from conftest import norm, posix, write

# test_decode_download's wiki and fake temp folder (fixtures), and its names.
dw, tmpd = tdd.dw, tdd.tmpd
GONE, NOT_FOUND, SAVED = tdd.GONE, tdd.NOT_FOUND, tdd.SAVED

BOUNDARY = {
    "expand-saved/boundary-saved-output": "the call form: the temp folder's env reaching Python, the bare "
                                          "saved name, HOME, the wrote line on stdout",
}

USAGE = "usage: {wiki} expand-saved <key> '<saved file>' (either may be '@<file>')"
CACHE = "home/.cache/wiki-sources/iw/gmail"
WROTE = "expand-saved: wrote @TMP@/" + CACHE + "/saved/%s (%d lines, longest %d characters)\n"
# A Copilot result: a listing as JSON inside a JSON string, on one line.
SAVED_TEXT = '[{"type":"text","text":"{\\"items\\":[{\\"a\\":\\"æ\\"}],\\"next\\":\\"p2\\"}"}]'
SAVED_WANT = ('[\n {\n  "type": "text",\n  "text": {\n   "items": [\n    {\n     "a": "æ"\n    }\n   ],\n'
              '   "next": "p2"\n  }\n }\n]\n')


def _wrote(name, text):
    lines = text.split("\n")
    return WROTE % (name, text.count("\n"), max(len(x) for x in lines))


def _clear(p):
    """Remove p: a file, or a folder and what is in it."""
    if p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def _dir_link(link, target):
    """link made a link (Windows: else a junction) to folder target; False
    if neither can be made here."""
    try:
        link.symlink_to(target, target_is_directory=True)
        return True
    except OSError:
        pass
    if os.name == "nt":
        import _winapi
        try:
            _winapi.CreateJunction(str(target), str(link))
            return True
        except OSError:
            pass
    return False


def _file_link(link, target):
    try:
        link.symlink_to(target)
        return True
    except OSError:
        return False


@pytest.fixture
def es(dw, cli):
    """es(*args, cwd="iw", env=None) -> Result; the key's saved/ folder
    removed first unless keep."""
    saved = dw / CACHE / "saved"

    def _es(*args, cwd="iw", env=None, keep=False):
        if not keep:
            _clear(saved)
        return cli("expand-saved", *args, cwd=dw / cwd, env=dict({"HOME": posix(dw / "home")}, **(env or {})))
    _es.saved = saved
    return _es


@pytest.fixture
def made(dw):
    """made(rel, text): a file written below tmp, removed after."""
    files = []

    def _made(rel, text):
        files.append(write(dw / rel, text))
        return files[-1]
    yield _made
    for f in files:
        if f.exists():
            f.unlink()


@pytest.mark.checks("expand-saved/saved-output")
@pytest.mark.boundary("expand-saved/boundary-saved-output", BOUNDARY["expand-saved/boundary-saved-output"])
def test_expand_saved_output(es, dw, tmpd):
    """Copilot's saved result, by bare name from the temp folder: written
    indented below the key's cache, JSON in strings expanded, LF only."""
    t, env = tmpd
    write(t / SAVED, SAVED_TEXT)
    name = SAVED[:-4] + ".json"
    r = es("gmail", SAVED, env=env)
    assert (r.rc, norm(r.out, dw), r.err) == (0, _wrote(name, SAVED_WANT), b""), r
    data = (es.saved / name).read_bytes()
    assert data == SAVED_WANT.encode("utf-8") and b"\r" not in data
    assert '   "next": "p2"\n' in data.decode("utf-8")


@pytest.mark.checks("expand-saved/google-listing-session")
def test_expand_google_listing(es, tmpd):
    """A Drive listing from Google's server that Copilot saved in its session
    folder: each field on its own line, the paging token last."""
    t, env = tmpd
    item = {"id": "1AbCdEf", "title": "plan.pdf", "mimeType": "application/pdf",
            "modifiedTime": "2026-12-01T10:00:00Z"}
    listing = {"files": [item, dict(item, id="2AbCdEf")], "nextPageToken": "p2"}
    write(t / tdd.SESSION / SAVED, json.dumps(listing))
    r = es("gmail", SAVED, env=env)
    assert (r.rc, r.err) == (0, b""), r
    text = (es.saved / (SAVED[:-4] + ".json")).read_text(encoding="utf-8")
    assert json.loads(text) == listing and text.endswith('\n "nextPageToken": "p2"\n}\n')


@pytest.mark.parametrize("where,arg,name", [
    pytest.param("iw/_in/list.txt", "_in/list.txt", "list.json", id="expand-saved/relative-wiki"),
    pytest.param("iw/_in/list.txt", "_in\\list.txt", "list.json", id="expand-saved/relative-backslash"),
    pytest.param(CACHE + "/dl/list", "dl/list", "list.json", id="expand-saved/relative-cache"),
    pytest.param("dd/x/list.json", "@D/x/list.json", "list.json", id="expand-saved/absolute"),
])
def test_expand_places(where, arg, name, es, dw, made):
    """The input below the wiki, the key's cache or absolute; the output
    named after its file name, extension dropped. Scalars and strings that
    aren't an object or array stay strings."""
    made(where, '\ufeff{"n":"123","s":"[not json","o":" {\\"a\\":[1]} ","e":"{}","k":5}')
    r = es("gmail", arg.replace("@D", posix(dw / "dd")), cwd="iw/.claude")
    want = '{\n "n": "123",\n "s": "[not json",\n "o": {\n  "a": [\n   1\n  ]\n },\n "e": {},\n "k": 5\n}\n'
    assert (r.rc, norm(r.out, dw), r.err) == (0, _wrote(name, want), b""), r
    assert (es.saved / name).read_text(encoding="utf-8") == want


@pytest.mark.checks("expand-saved/at-file")
def test_expand_at_file(es, dw, made):
    """Key and input from path files below the wiki and the key's cache."""
    made("iw/_at/key.txt", "gmail\n")
    made(CACHE + "/p/in.txt", posix(dw / "dd/x/at.txt") + "\r\n")
    made("dd/x/at.txt", "[1]")
    r = es("@_at/key.txt", "@p/in.txt")
    assert (r.rc, norm(r.out, dw), r.err) == (0, _wrote("at.json", "[\n 1\n]\n"), b""), r


@pytest.mark.checks("expand-saved/overwrite", "expand-saved/prune", "expand-saved/input-is-dest")
def test_expand_overwrite_prune(es, dw, made):
    """The output is overwritten; files *.json in saved/ older than a day
    go first (not one under a day old, not another name); re-expanding a
    file in saved/ itself works, an old one too."""
    _clear(es.saved)
    old, day = time.time() - 25 * 3600, time.time() - 23 * 3600
    for n in ("old.json", "old.txt", "fresh.json", "keep.json"):
        made(CACHE + "/saved/" + n, '{"x":"[2]"}')
    for n in ("old.json", "old.txt"):
        os.utime(es.saved / n, (old, old))
    os.utime(es.saved / "keep.json", (day, day))
    made("iw/_in/fresh.txt", '{"y":1}')
    r = es("gmail", "_in/fresh.txt", keep=True)
    assert (r.rc, r.err) == (0, b""), r
    assert sorted(p.name for p in es.saved.iterdir()) == ["fresh.json", "keep.json", "old.txt"]
    assert (es.saved / "keep.json").read_text() == '{"x":"[2]"}'
    assert (es.saved / "fresh.json").read_text() == '{\n "y": 1\n}\n'
    made(CACHE + "/saved/again.json", '{"x":"[2]"}')
    os.utime(es.saved / "again.json", (old, old))
    r = es("gmail", "saved/again.json", keep=True)
    assert (r.rc, r.err) == (0, b""), r
    assert (es.saved / "again.json").read_text() == '{\n "x": [\n  2\n ]\n}\n'


@pytest.mark.checks("expand-saved/prune-not-json")
def test_expand_prune_not_json(es, made):
    """An input that isn't JSON still prunes old copies (the input was
    read); nothing is written."""
    _clear(es.saved)
    made(CACHE + "/saved/old.json", "{}")
    old = time.time() - 25 * 3600
    os.utime(es.saved / "old.json", (old, old))
    made("iw/_in/bad.txt", "{")
    r = es("gmail", "_in/bad.txt", keep=True)
    assert (r.rc, r.out) == (1, b""), r
    assert list(es.saved.iterdir()) == []


@pytest.mark.checks("expand-saved/line-breaks")
def test_expand_line_breaks(es, dw, made):
    """U+2028, U+2029 and U+0085 are written as \\u escapes: the lines are
    the same however a viewer splits them; the JSON is unchanged."""
    made("iw/_in/b.txt", '{"s":"a\u2028b\u2029c\u0085d"}')
    r = es("gmail", "_in/b.txt")
    want = '{\n "s": "a\\u2028b\\u2029c\\u0085d"\n}\n'
    assert (r.rc, norm(r.out, dw), r.err) == (0, _wrote("b.json", want), b""), r
    text = (es.saved / "b.json").read_text(encoding="utf-8")
    assert text == want and text.splitlines() == text.split("\n")[:-1]
    assert json.loads(text) == {"s": "a\u2028b\u2029c\u0085d"}


SAVED_DIR = "@TMP@/" + CACHE + "/saved"


@pytest.mark.checks("expand-saved/cannot-create")
def test_expand_cannot_create(es, dw, made):
    """saved is a file: refused, the file unchanged."""
    _clear(es.saved)
    made(CACHE + "/saved", "x")
    made("iw/_in/a.txt", "[]")
    r = es("gmail", "_in/a.txt", keep=True)
    assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "expand-saved: cannot create %s\n" % SAVED_DIR), r
    assert es.saved.read_text() == "x"


@pytest.mark.checks("expand-saved/cannot-write")
def test_expand_cannot_write(es, dw, made):
    """The output is a folder: refused, the folder left."""
    _clear(es.saved)
    (es.saved / "a.json").mkdir(parents=True)
    made("iw/_in/a.txt", "[]")
    r = es("gmail", "_in/a.txt", keep=True)
    assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "expand-saved: cannot write %s/a.json\n" % SAVED_DIR), r
    assert (es.saved / "a.json").is_dir()


@pytest.mark.checks("expand-saved/saved-link-out")
def test_expand_saved_link_out(es, dw, made, tmp_path):
    """saved/ a link (or junction) to a folder elsewhere: refused, nothing
    there pruned or written."""
    _clear(es.saved)
    out = tmp_path / "elsewhere"
    made_old = write(out / "old.json", "{}")
    old = time.time() - 25 * 3600
    os.utime(made_old, (old, old))
    es.saved.parent.mkdir(parents=True, exist_ok=True)
    if not _dir_link(es.saved, out):
        pytest.skip("no folder links here")
    try:
        made("iw/_in/a.txt", "[]")
        r = es("gmail", "_in/a.txt", keep=True)
        assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "expand-saved: %s is a link or leads out of the cache "
                                                  "folder of gmail; nothing changed.\n" % SAVED_DIR), r
        assert sorted(p.name for p in out.iterdir()) == ["old.json"]
    finally:
        try:
            os.unlink(es.saved)
        except OSError:
            os.rmdir(es.saved)


@pytest.mark.checks("expand-saved/dest-link", "expand-saved/prune-keeps-links")
def test_expand_file_links(es, dw, made, tmp_path):
    """The output a link: refused, its target unchanged. A link *.json in
    saved/ to an old file is never pruned."""
    _clear(es.saved)
    es.saved.mkdir(parents=True)
    target = write(tmp_path / "t.json", "{}")
    old = time.time() - 25 * 3600
    os.utime(target, (old, old))
    if not (_file_link(es.saved / "a.json", target) and _file_link(es.saved / "ln.json", target)):
        pytest.skip("no file links here")
    made("iw/_in/a.txt", "[]")
    r = es("gmail", "_in/a.txt", keep=True)
    assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "expand-saved: %s/a.json is a link; nothing written.\n"
                                              % SAVED_DIR), r
    assert target.read_text() == "{}" and (es.saved / "ln.json").is_symlink()


@pytest.mark.checks("expand-saved/lone-surrogate")
def test_expand_lone_surrogate(es, dw, made):
    """A string UTF-8 can't hold is written with ? in its place."""
    made("iw/_in/s.txt", '{"s":"a\\ud800b"}')
    r = es("gmail", "_in/s.txt")
    assert (r.rc, r.err) == (0, b""), r
    assert (es.saved / "s.json").read_bytes() == b'{\n "s": "a?b"\n}\n'


NOT_JSON = "'%s' isn't JSON; nothing written."


@pytest.mark.parametrize("args,files,msg", [
    pytest.param(["gmail", "_in/bad.txt"], {"iw/_in/bad.txt": '{"a":'}, NOT_JSON % "_in/bad.txt",
                 id="expand-saved/not-json"),
    pytest.param(["gmail", "_in/empty.txt"], {"iw/_in/empty.txt": ""}, NOT_JSON % "_in/empty.txt",
                 id="expand-saved/empty-file"),
    pytest.param(["gmail", SAVED], {}, GONE.replace("decode-download in", "expand-saved in") % SAVED,
                 id="expand-saved/saved-output-gone"),
    pytest.param(["gmail", "other.txt"], {"T/other.txt": "[]"}, NOT_FOUND % "other.txt",
                 id="expand-saved/saved-output-other-name"),
    pytest.param(["gmail", "1-copilot-tool-output-abc.txt"], {"T/1-copilot-tool-output-abc.txt": "[]"},
                 NOT_FOUND % "1-copilot-tool-output-abc.txt", id="expand-saved/saved-output-short-hex"),
    pytest.param(["gmail", "x/" + SAVED], {"T/" + SAVED: "[]"}, NOT_FOUND % ("x/" + SAVED),
                 id="expand-saved/saved-output-slash"),
    pytest.param(["gmail", "./" + SAVED], {"T/" + SAVED: "[]"}, NOT_FOUND % SAVED,
                 id="expand-saved/saved-output-dot-slash"),
    pytest.param(["gmail", "../dd/plain.b64"], {}, "the input file must be a path below the wiki or the cache "
                 "folder of gmail, without '.' or '..' segments.", id="expand-saved/dotdot"),
    pytest.param(["../x", "_in/a.txt"], {}, "invalid instance key '../x'", id="expand-saved/invalid-key"),
    pytest.param(["nosuch", "_in/a.txt"], {}, "no instance 'nosuch' in this wiki.", id="expand-saved/no-instance"),
    pytest.param(["gmail"], {}, USAGE, id="expand-saved/usage-one"),
    pytest.param(["gmail", "a", "b"], {}, USAGE, id="expand-saved/usage-three"),
])
def test_expand_refused(args, files, msg, es, dw, made, tmpd):
    """Each refusal: exit 1, its message on stderr, nothing on stdout,
    no saved/ folder."""
    t, env = tmpd
    for rel, text in files.items():
        if rel.startswith("T/"):
            write(t / rel[2:], text)
        else:
            made(rel, text)
    r = es(*args, env=env)
    assert (r.rc, r.out, norm(r.err, t)) == (1, b"", "expand-saved: %s\n" % msg), r
    assert not es.saved.exists()


@pytest.mark.checks("expand-saved/outside-git")
def test_expand_outside_git(es):
    r = es("gmail", "a.txt", cwd=".")
    assert (r.rc, r.out, r.err) == (1, b"", b"expand-saved: not inside a git repo; run from a wiki.\n"), r


@pytest.mark.checks("expand-saved/internal-error")
def test_expand_internal_error(es, dw, made, monkeypatch):
    """An unexpected failure: its type and text, exit 1."""
    def boom(text):
        raise RuntimeError("boom")
    monkeypatch.setattr(expand_saved, "parse", boom)
    made("iw/_in/a.txt", "[]")
    r = es("gmail", "_in/a.txt")
    assert (r.rc, r.out, r.err) == (1, b"", b"expand-saved: internal error: RuntimeError: boom\n"), r
    assert not es.saved.exists()


# The core, with plain values (docs/adr.md, 22).

@pytest.mark.checks("expand-saved/core-expand")
def test_core_expand():
    v = {"a": ' [{"b": "{\\"c\\": \\"[1]\\"}"}] ', "n": "1", "t": "true", "x": "{bad", "l": ["[]", 2, None]}
    assert expand_saved.expand(v) == {"a": [{"b": {"c": [1]}}], "n": "1", "t": "true", "x": "{bad",
                                      "l": [[], 2, None]}
    assert expand_saved.expand('"[1]"') == '"[1]"'
    assert json.loads(json.dumps(expand_saved.expand("[1]"))) == [1]


@pytest.mark.checks("expand-saved/core-saved-name")
def test_core_saved_name():
    """The output's name: the input's file name, extension dropped, a
    backslash a separator too."""
    for inp, want in [("C:\\t\\" + SAVED, SAVED[:-4] + ".json"), ("/a/b.c/list", "list.json"),
                      ("x.json", "x.json"), ("a/.hidden", ".hidden.json")]:
        assert expand_saved.saved_name(inp) == want, inp
