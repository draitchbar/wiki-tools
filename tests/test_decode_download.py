"""wiki.py decode-download (decode_download.py) against a throwaway wiki
iw with an instance gmail and a home of its own. Every case runs in-process through `cli`, in both modes (docs/adr.md,
6); the boundary cases (BOUNDARY below) cross the process boundary, each
with its reason."""

import base64
import json
import os
import sys
import tempfile

import decode_download
import pytest

from conftest import IS_WIN, SCRIPTS_P, git, norm, posix, write

# The cases that cross the process boundary, and the risk each covers.
BOUNDARY = {
    "decode-download/boundary-plain.b64": "the call form: the input path, HOME reaching Python, the "
                                          "wrote line on stdout",
    "decode-download/boundary-mount-path": "Windows: a Git Bash mount path in the call form arrives "
                                           "unconverted and is refused",
    "decode-download/boundary-wiki-py": "the module command through a real wiki.py process: a non-ASCII "
                                        "payload, a target with a space, the file in the source cache",
}

WANT = '<mxfile>\n  <diagram name="Plan"/>\n</mxfile>\n'
B64 = base64.b64encode(WANT.encode()).decode()


def _wrapped(s, n=76):
    return "".join(s[i:i + n] + "\n" for i in range(0, len(s), n))


INPUTS = {
    "plain.b64": _wrapped(B64),  # wrapped base64, as written with Write
    "saved.json": '{"content":"%s","mimeType":"application/xml"}' % B64.replace("/", "\\/"),
    "nested.json": json.dumps([{"type": "text", "text": json.dumps({"content": B64}, separators=(",", ":"))}],
                              separators=(",", ":")),
    # decode_download.py parses JSON, so base64 wrapped with \n inside a
    # "content" string decodes; the longest "content" wins; a cut-off saved
    # result, missing = padding and CRLF plain base64 decode too.
    "wrapped.json": '{"content":"%s\\n%s"}' % (B64[:20], B64[20:]),
    "two.json": '{"content":"%s","x":{"content":"QQ=="}}' % B64,
    "cut.json": '{"content":"%s' % B64,
    "nopad.b64": B64.rstrip("="),
    "crlf.b64": B64 + "\r\n",
    # Copilot's downloads: the bytes under "base64Content", at the top level,
    # nested in a JSON string, cut off; the longest wins across both keys.
    "b64content.json": '{"base64Content":"%s","contentType":"application/xml"}' % B64.replace("/", "\\/"),
    "b64nested.json": json.dumps([{"type": "text", "text": json.dumps({"base64Content": B64})}]),
    "b64cut.json": '{"base64Content":"%s' % B64,
    "b64two.json": '{"content":"QQ==","base64Content":"%s"}' % B64,
}


@pytest.mark.parametrize("name", [pytest.param(n, id="decode-download/" + n) for n in INPUTS])
def test_decode(name, tmp_path):
    """decode_download.decode finds the base64 and writes the file."""
    src, dest = write(tmp_path / name, INPUTS[name]), tmp_path / "plan.drawio"
    assert decode_download.decode(posix(src), posix(dest)) == (0, len(WANT))
    assert dest.read_text() == WANT


@pytest.fixture(scope="module")
def dw(tmp_path_factory):
    """A wiki iw (instance gmail), a home, and the input files in dd,
    outside the wiki: tmp."""
    t = tmp_path_factory.mktemp("dd")
    git(t, "init", "-q", "iw")
    write(t / "iw/.claude/sources/instances/gmail.md", "---\nkey: gmail\ntype: gmail\nlabels: Projects\n---\n")
    (t / "home").mkdir()
    for n, text in INPUTS.items():
        write(t / "dd" / n, text)
    write(t / "dd/bad.txt", "not base64 at all!\n")
    write(t / "dd/nocontent.json", '{"other":"x"}')
    write(t / "dd/stray.b64", "QUJDR")
    (t / "dd/blob.bin").write_bytes(bytes(range(256)) * 3)
    return t


@pytest.fixture
def dd(dw, cli):
    """dd(*args, cwd="iw", env=None, launcher=False, keep=False) -> Result;
    the target plan.drawio removed first unless keep."""
    out = dw / "home/.cache/wiki-sources/iw/gmail/Projects/plan.drawio"

    def _dd(*args, cwd="iw", env=None, launcher=False, keep=False):
        if out.exists() and not keep:
            out.unlink()
        return cli("decode-download", *args, cwd=dw / cwd, env=dict({"HOME": posix(dw / "home")}, **(env or {})),
                   launcher=launcher)
    _dd.out = out
    return _dd


WROTE = "decode-download: wrote @TMP@/home/.cache/wiki-sources/iw/gmail/Projects/plan.drawio"
USAGE = ("usage: {wiki} decode-download [--raw] <key> '<input file>' '<path below the folder>' "
         "(any may be '@<file>')")
TARGET = "the target must be a relative path below the source folder, e.g. 'Projects/plan.drawio'."
DOTS = "'.' and '..' are not allowed in the target path."


@pytest.mark.checks("decode-download/wrote")
@pytest.mark.boundary("decode-download/boundary-plain.b64", BOUNDARY["decode-download/boundary-plain.b64"])
def test_decode_wrote(dd, dw):
    r = dd("gmail", posix(dw / "dd/plain.b64"), "Projects/plan.drawio")
    assert (r.rc, norm(r.out, dw), r.err) == (0, WROTE + " (%d bytes)\n" % len(WANT), b""), r
    assert dd.out.read_text() == WANT


@pytest.mark.parametrize("args,msg", [
    pytest.param(["gmail", "@D/plain.b64", "../../x.drawio"], DOTS, id="decode-download/refuse-dotdot"),
    pytest.param(["gmail", "@D/plain.b64", "/tmp/x.drawio"], TARGET, id="decode-download/refuse-absolute"),
    pytest.param(["gmail", "@D/plain.b64", "C:x.drawio"], TARGET, id="decode-download/target-drive-colon"),
    pytest.param(["gmail", "@D/plain.b64", "~/x.drawio"], None, id="decode-download/target-tilde-relative"),
    pytest.param(["gmail", "@D/plain.b64", ""], TARGET, id="decode-download/target-empty"),
    pytest.param(["gmail", "@D/plain.b64", "./"], TARGET, id="decode-download/target-dot-slash-only"),
    pytest.param(["gmail", "@D/plain.b64", "././plan.drawio"], DOTS, id="decode-download/target-single-dot-strip"),
    pytest.param(["gmail", "@D/plain.b64", "a\\..\\plan.drawio"], DOTS, id="decode-download/target-backslash-dots"),
    pytest.param(["nosuch", "@D/plain.b64", "a.drawio"], "no instance 'nosuch' in this wiki.",
                 id="decode-download/refuse-no-key"),
    pytest.param(["../x", "@D/plain.b64", "a.drawio"], "invalid instance key '../x'",
                 id="decode-download/refuse-bad-key"),
    pytest.param(["gmail", "@D/plain.b64"], USAGE, id="decode-download/refuse-args"),
    pytest.param(["--raw", "gmail", "@D/plain.b64"], USAGE, id="decode-download/refuse-raw-args"),
    pytest.param(["gmail", "@D/plain.b64", "a", "--raw"], USAGE, id="decode-download/refuse-raw-last"),
    pytest.param(["--raw", "gmail", "@D/blob.bin", "../x.drawio"], DOTS, id="decode-download/raw-refuse-dotdot"),
    pytest.param(["--raw", "gmail", "@D/nosuch.bin", "a.drawio"], "no input file '@TMP@/dd/nosuch.bin'",
                 id="decode-download/raw-refuse-no-input"),
    pytest.param(["gmail", "../dd/plain.b64", "a.drawio"], "the input file must be a path below the wiki or the "
                 "cache folder of gmail, without '.' or '..' segments.", id="decode-download/refuse-relative-dotdot"),
    pytest.param(["gmail", "./", "a.drawio"], "the input file must be a path below the wiki or the "
                 "cache folder of gmail, without '.' or '..' segments.", id="decode-download/refuse-relative-empty"),
    pytest.param(["gmail", "_in/nosuch.b64", "a.drawio"],
                 "no input file '_in/nosuch.b64' below the wiki or the cache folder of gmail",
                 id="decode-download/refuse-relative-missing"),
    pytest.param(["gmail", "@D/bad.txt", "a.drawio"], "'@TMP@/dd/bad.txt' isn't base64 (or a saved result with "
                 "a \"content\" or \"base64Content\" field); if it is the file itself (raw bytes, e.g. a .bin tool "
                 "result), use --raw.",
                 id="decode-download/refuse-not-b64"),
    pytest.param(["gmail", "@D/nocontent.json", "a.drawio"], "no base64 content found in '@TMP@/dd/nocontent.json'.",
                 id="decode-download/refuse-no-content"),
])
def test_decode_refused(args, msg, dd, dw):
    """Each refusal: exit 1, its message on stderr, nothing on stdout or
    in the cache. ~/x as a target is a relative path below the folder."""
    r = dd(*[a.replace("@D", posix(dw / "dd")) for a in args])
    if msg is None:
        assert r.rc == 0 and (dw / "home/.cache/wiki-sources/iw/gmail/~/x.drawio").is_file(), r
        return
    assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "decode-download: %s\n" % msg), r
    assert not dd.out.exists()


@pytest.mark.checks("decode-download/refuse-bad-length")
def test_decode_bad_length(dd, dw):
    """Decoding fails: the message, and an earlier file at the target is
    removed."""
    write(dd.out, "x\n")
    r = dd("gmail", posix(dw / "dd/stray.b64"), "Projects/plan.drawio", keep=True)
    assert (r.rc, norm(r.err, dw)) == (1, "decode-download: base64 decoding failed for '@TMP@/dd/stray.b64'.\n"), r
    assert not dd.out.exists()


@pytest.mark.checks("decode-download/raw")
def test_decode_raw(dd, dw):
    """--raw copies the reader's saved file as is, bytes not text."""
    r = dd("--raw", "gmail", posix(dw / "dd/blob.bin"), "Projects/plan.drawio")
    assert (r.rc, norm(r.out, dw), r.err) == (0, WROTE + " (768 bytes, copied as is)\n", b""), r
    assert dd.out.read_bytes() == bytes(range(256)) * 3


@pytest.mark.checks("decode-download/target-folded")
def test_decode_target_folded(dd, dw):
    """Backslashes and repeated slashes in the target fold; one leading ./
    goes."""
    r = dd("gmail", posix(dw / "dd/plain.b64"), ".//Projects\\\\sub//plan.drawio")
    want = "decode-download: wrote @TMP@/home/.cache/wiki-sources/iw/gmail/Projects/sub/plan.drawio (%d bytes)\n"
    assert (r.rc, norm(r.out, dw)) == (0, want % len(WANT)), r


@pytest.mark.parametrize("where,args", [
    pytest.param("iw/_in", ["gmail", "_in/plain.b64"], id="decode-download/relative-wiki"),
    pytest.param("iw/_in", ["gmail", "./_in/plain.b64"], id="decode-download/relative-dot-slash"),
    pytest.param("iw/_in", ["gmail", "_in\\plain.b64"], id="decode-download/relative-backslash"),
    pytest.param("home/.cache/wiki-sources/iw/gmail/dl", ["gmail", "dl/plain.b64"], id="decode-download/relative-cache"),
    pytest.param("home/.cache/wiki-sources/iw/gmail/dl", ["--raw", "gmail", "dl/plain.b64"],
                 id="decode-download/raw-relative-cache"),
])
def test_decode_relative(where, args, dd, dw):
    """A relative input is below the wiki's top folder, else below the
    key's cache folder; from a subfolder of the wiki too."""
    src = write(dw / where / "plain.b64", INPUTS["plain.b64"])
    try:
        r = dd(*args, "Projects/plan.drawio", cwd="iw/.claude")
        assert r.rc == 0 and r.err == b"", r
        assert dd.out.read_text() == (INPUTS["plain.b64"] if args[0] == "--raw" else WANT)
    finally:
        src.unlink()


# '@<file>' (sourcelib.at_file): any positional's value is the first line
# of a file below the wiki or (input and target) the key's cache folder.

@pytest.fixture
def at(dw):
    """at(rel, text): a path file written below tmp, removed after."""
    made = []

    def _at(rel, text):
        made.append(write(dw / rel, text))
    yield _at
    for f in made:
        f.unlink()


@pytest.mark.checks("decode-download/at-file-key", "decode-download/at-file-input",
                    "decode-download/at-file-target")
def test_decode_at_file(dd, dw, at):
    """Key, input (an absolute path, as Claude's saved tool-results/*.bin
    is) and target (a name the call form can't carry), each from a path
    file below the wiki; called from a subfolder."""
    at("iw/_at/key.txt", "gmail\n")
    at("iw/_at/in.txt", posix(dw / "dd/blob.bin") + "\r\n")
    at("iw/_at/to.txt", "Projects/a&b (1) 'x'!.bin\n")
    r = dd("--raw", "@_at/key.txt", "@_at/in.txt", "@./_at/to.txt", cwd="iw/.claude")
    assert (r.rc, r.err) == (0, b""), r
    assert (dw / "home/.cache/wiki-sources/iw/gmail/Projects/a&b (1) 'x'!.bin").read_bytes() == bytes(range(256)) * 3


@pytest.mark.checks("decode-download/at-file-cache")
def test_decode_at_file_cache(dd, dw, at):
    """The input's and the target's path files may be in the key's cache
    folder."""
    at("home/.cache/wiki-sources/iw/gmail/p/in.txt", posix(dw / "dd/plain.b64") + "\n")
    at("home/.cache/wiki-sources/iw/gmail/p/to.txt", "Projects/plan.drawio\n")
    r = dd("gmail", "@p/in.txt", "@p/to.txt")
    assert (r.rc, r.err) == (0, b""), r
    assert dd.out.read_text() == WANT


AT_REL = "a file argument is a relative path below the wiki%s, without '.' or '..' segments."
AT_KEY = " or the cache folder of gmail"


@pytest.mark.parametrize("args,files,msg", [
    pytest.param(["@../dd/k.txt", "@D/plain.b64", "a.drawio"], {}, "'@../dd/k.txt': " + AT_REL % "",
                 id="decode-download/at-file-key-dotdot"),
    pytest.param(["@k.txt", "@D/plain.b64", "a.drawio"], {"home/.cache/wiki-sources/iw/gmail/k.txt": "gmail\n"},
                 "'@k.txt': no such file below the wiki.", id="decode-download/at-file-key-not-in-cache"),
    pytest.param(["@_at/k.txt", "@D/plain.b64", "a.drawio"], {"iw/_at/k.txt": "../x\n"},
                 "invalid instance key '../x'", id="decode-download/at-file-key-checked"),
    pytest.param(["gmail", "@/x/in.txt", "a.drawio"], {}, "'@/x/in.txt': " + AT_REL % AT_KEY,
                 id="decode-download/at-file-input-absolute"),
    pytest.param(["gmail", "@C:/x/in.txt", "a.drawio"], {}, "'@C:/x/in.txt': " + AT_REL % AT_KEY,
                 id="decode-download/at-file-input-drive"),
    pytest.param(["gmail", "@_at/../_at/in.txt", "a.drawio"], {}, "'@_at/../_at/in.txt': " + AT_REL % AT_KEY,
                 id="decode-download/at-file-input-dotdot"),
    pytest.param(["gmail", "@_at/nosuch.txt", "a.drawio"], {},
                 "'@_at/nosuch.txt': no such file below the wiki" + AT_KEY + ".", id="decode-download/at-file-missing"),
    pytest.param(["gmail", "@_at/in.txt", "a.drawio"], {"iw/_at/in.txt": ""}, "'@_at/in.txt': its first line is empty.",
                 id="decode-download/at-file-empty"),
    pytest.param(["gmail", "@_at/in.txt", "a.drawio"], {"iw/_at/in.txt": "\xff\n".encode("latin-1")},
                 "'@_at/in.txt': can't be read as UTF-8 text.", id="decode-download/at-file-not-utf8"),
    pytest.param(["gmail", "@D/plain.b64", "@../to.txt"], {}, "'@../to.txt': " + AT_REL % AT_KEY,
                 id="decode-download/at-file-target-dotdot"),
    pytest.param(["gmail", "@D/plain.b64", "@_at/to.txt"], {"iw/_at/to.txt": "../../x.drawio\n"}, DOTS,
                 id="decode-download/at-file-target-checked"),
    pytest.param(["gmail", "@D/plain.b64", "@_at/to.txt"], {"iw/_at/to.txt": "/tmp/x.drawio\n"}, TARGET,
                 id="decode-download/at-file-target-absolute"),
])
def test_decode_at_file_refused(args, files, msg, dd, dw, at):
    for rel, text in files.items():
        at(rel, text)
    r = dd(*[a.replace("@D", posix(dw / "dd")) for a in args])
    assert (r.rc, r.out, norm(r.err, dw)) == (1, b"", "decode-download: %s\n" % msg), r
    assert not dd.out.exists()


@pytest.mark.checks("decode-download/at-file-outside-link")
def test_core_at_file_link(dw, tmp_path, monkeypatch):
    """A path file that is a link to a file outside the wiki is refused."""
    import sourcelib
    monkeypatch.setenv("HOME", posix(dw / "home"))
    out = write(tmp_path / "secret.txt", "x\n")
    link = dw / "iw/_link.txt"
    try:
        link.symlink_to(out)
    except OSError:
        pytest.skip("no symlinks here")
    try:
        with pytest.raises(sourcelib.Die, match="no such file below the wiki"):
            sourcelib.at_file(posix(dw / "iw"), "", "@_link.txt")
        assert sourcelib.at_file(posix(dw / "iw"), "", "plain") == "plain"
    finally:
        link.unlink()


# Copilot CLI's saved tool output: by bare name, from the temp folder.

SAVED = "1765180800000-copilot-tool-output-" + "0123456789abcdef" * 2 + ".txt"
SESSION = "copilot-4e057ad7-0000-4000-8000-0123456789ab"
# The folders a miss names: the fake temp folder (@TMP@) once, in any
# spelling, then /tmp on POSIX.
GONE = ("no input file '%%s' below the wiki, the cache folder of gmail or the temp folder (%s); Copilot CLI "
        "deletes its saved tool output (<ms>-copilot-tool-output-<32 hex>.txt) when the session ends: run "
        "decode-download in the same session" % ("@TMP@" if IS_WIN else "@TMP@, /tmp"))
NOT_FOUND = "no input file '%s' below the wiki or the cache folder of gmail"


@pytest.fixture
def tmpd(tmp_path, monkeypatch):
    """A fake temp folder: its path, and the env that names it."""
    t = tmp_path / "temp"
    t.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", None)
    return t, {k: posix(t) for k in ("TMPDIR", "TEMP", "TMP")}


@pytest.mark.parametrize("name", [
    pytest.param(SAVED, id="decode-download/saved-output"),
    pytest.param(SAVED.replace("abcdef", "ABCDEF"), id="decode-download/saved-output-upper-hex"),
])
def test_decode_saved_output(name, dd, tmpd):
    """The file Copilot saved, named bare, decodes into the cache."""
    t, env = tmpd
    write(t / name, INPUTS["b64content.json"])
    r = dd("gmail", name, "Projects/plan.drawio", env=env)
    assert (r.rc, r.err) == (0, b""), r
    assert dd.out.read_text() == WANT


@pytest.mark.checks("decode-download/saved-output-session-folder")
def test_decode_saved_output_session(dd, tmpd):
    """Copilot CLI 1.0.129 saves into the session's copilot-<uuid> folder in
    the temp folder: the bare name finds it there, beside other sessions'."""
    t, env = tmpd
    (t / SESSION.replace("4e05", "0a0b")).mkdir()
    write(t / SESSION / SAVED, INPUTS["b64content.json"])
    r = dd("gmail", SAVED, "Projects/plan.drawio", env=env)
    assert (r.rc, r.err) == (0, b""), r
    assert dd.out.read_text() == WANT


# Google's Drive server (docs/plans/google-mcp.md, "Spike results", S3): one
# JSON object, the base64 under "content", the title able to hold anything.
GOOGLE_SAVED = json.dumps({"id": "1AbCdEf", "title": 'plan "content": v2.drawio', "mimeType": "application/xml",
                           "content": B64})


@pytest.mark.checks("decode-download/google-copilot-session")
def test_decode_google_copilot(dd, tmpd):
    """Copilot's saved download from Google's server, in its session folder."""
    t, env = tmpd
    write(t / SESSION / SAVED, GOOGLE_SAVED)
    r = dd("gmail", SAVED, "Projects/plan.drawio", env=env)
    assert (r.rc, r.err) == (0, b""), r
    assert b"(%d bytes)" % len(WANT) in r.out and dd.out.read_text() == WANT


@pytest.mark.checks("decode-download/google-claude-tool-results")
def test_decode_google_claude(dd, dw, at):
    """The same result saved by Claude Code: an absolute tool-results/ path,
    through a path file."""
    at("dd/tool-results/mcp-google_drive-1.txt", GOOGLE_SAVED)
    at("iw/in.txt", posix(dw / "dd/tool-results/mcp-google_drive-1.txt") + "\n")
    r = dd("gmail", "@in.txt", "Projects/plan.drawio")
    assert (r.rc, r.err) == (0, b""), r
    assert dd.out.read_text() == WANT


@pytest.mark.parametrize("name,where,msg", [
    pytest.param(SAVED, None, GONE % SAVED, id="decode-download/saved-output-gone"),
    pytest.param(SAVED, "copilot-x/" + SAVED, GONE % SAVED, id="decode-download/saved-output-other-folder"),
    pytest.param(SAVED, SESSION + "/sub/" + SAVED, GONE % SAVED, id="decode-download/saved-output-too-deep"),
    pytest.param(SESSION + "/" + SAVED, SESSION + "/" + SAVED, NOT_FOUND % (SESSION + "/" + SAVED),
                 id="decode-download/saved-output-session-path"),
    pytest.param(SAVED.replace("abcdef", "ABCDEF"), None, GONE % SAVED.replace("abcdef", "ABCDEF"),
                 id="decode-download/saved-output-upper-hex-gone"),
    pytest.param("other.txt", "other.txt", NOT_FOUND % "other.txt", id="decode-download/saved-output-other-name"),
    pytest.param("1-copilot-tool-output-abc.txt", "1-copilot-tool-output-abc.txt",
                 NOT_FOUND % "1-copilot-tool-output-abc.txt", id="decode-download/saved-output-short-hex"),
    pytest.param("x/" + SAVED, SAVED, NOT_FOUND % ("x/" + SAVED), id="decode-download/saved-output-slash"),
    pytest.param("x\\" + SAVED, SAVED, NOT_FOUND % ("x/" + SAVED), id="decode-download/saved-output-backslash"),
    pytest.param("./" + SAVED, SAVED, NOT_FOUND % SAVED, id="decode-download/saved-output-dot-slash"),
])
def test_decode_saved_output_refused(name, where, msg, dd, tmpd):
    """Only a bare saved-output name is looked up in the temp folder; a
    miss names the folders and says Copilot deletes it at session end."""
    t, env = tmpd
    if where:
        write(t / where, INPUTS["b64content.json"])
    r = dd("gmail", name, "Projects/plan.drawio", env=env)
    assert (r.rc, r.out, norm(r.err, t)) == (1, b"", "decode-download: %s\n" % msg), r
    assert not dd.out.exists()


@pytest.mark.parametrize("target", [
    pytest.param("elsewhere/" + SAVED, id="decode-download/saved-output-link-out"),
    pytest.param("temp/other.txt", id="decode-download/saved-output-link-other-name"),
])
def test_decode_saved_output_link(target, dd, tmpd, tmp_path):
    """A link in the temp folder, to a file elsewhere or to another file
    there, is not read."""
    t, env = tmpd
    out = write(tmp_path / target, INPUTS["b64content.json"])
    try:
        (t / SAVED).symlink_to(out)
    except OSError:
        pytest.skip("no symlinks here")
    r = dd("gmail", SAVED, "Projects/plan.drawio", env=env)
    assert (r.rc, norm(r.err, t)) == (1, "decode-download: %s\n" % (GONE % SAVED)), r
    assert not dd.out.exists()


@pytest.mark.checks("decode-download/saved-output-session-link")
def test_decode_saved_output_session_link(dd, tmpd, tmp_path):
    """Neither a session folder that is a link out nor a link inside a real
    one is followed."""
    t, env = tmpd
    out = write(tmp_path / "elsewhere" / SAVED, INPUTS["b64content.json"])
    real = t / SESSION.replace("4e05", "0a0b")
    real.mkdir()
    try:
        (t / SESSION).symlink_to(out.parent, target_is_directory=True)
        (real / SAVED).symlink_to(out)
    except OSError:
        pytest.skip("no symlinks here")
    r = dd("gmail", SAVED, "Projects/plan.drawio", env=env)
    assert (r.rc, norm(r.err, t)) == (1, "decode-download: %s\n" % (GONE % SAVED)), r
    assert not dd.out.exists()


@pytest.mark.parametrize("where", [
    pytest.param("iw", id="decode-download/saved-output-wiki-wins"),
    pytest.param("home/.cache/wiki-sources/iw/gmail", id="decode-download/saved-output-cache-wins"),
])
def test_decode_saved_output_order(where, dd, at, tmpd):
    """A copy below the wiki or the cache folder wins over the temp folder."""
    t, env = tmpd
    write(t / SAVED, '{"base64Content":"QQ=="}')
    at(where + "/" + SAVED, INPUTS["b64content.json"])
    r = dd("gmail", SAVED, "Projects/plan.drawio", env=env)
    assert (r.rc, r.err) == (0, b""), r
    assert dd.out.read_text() == WANT


def _alias(t, tmp_path):
    """Another spelling of folder t: a Windows 8.3 short name, else a link."""
    if IS_WIN:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(t), buf, 1024)
        return buf.value if n and buf.value.lower() != str(t).lower() else None
    link = tmp_path / "alias"
    try:
        link.symlink_to(t, target_is_directory=True)
    except OSError:
        return None
    return str(link)


@pytest.mark.checks("decode-download/core-saved-output")
def test_core_saved_output(tmp_path, monkeypatch):
    """TMPDIR before TEMP before TMP, each folder looked in once; Python's
    temp folder asked for only after they miss, and skipped if that fails;
    the temp folder named another way (8.3 short name or link) still finds
    the file."""
    first, second = tmp_path / "Long Folder Name", tmp_path / "second"
    first.mkdir()
    write(second / SAVED, "x")

    asked = []

    def no_temp():
        asked.append(1)
        raise FileNotFoundError("no usable temporary directory")
    monkeypatch.setattr(tempfile, "gettempdir", no_temp)
    for k, v in (("TMPDIR", first), ("TEMP", second), ("TMP", first)):
        monkeypatch.setenv(k, posix(v))
    tried = []
    assert os.path.samefile(decode_download.saved_output(SAVED, tried), second / SAVED)
    assert (tried, asked) == ([posix(first), posix(second)], [])
    write(first / SAVED, "y")
    assert os.path.samefile(decode_download.saved_output(SAVED, []), first / SAVED)
    tried = []
    assert decode_download.saved_output(SAVED.replace("0123", "4567"), tried) is None
    assert (tried, asked) == ([posix(first), posix(second)] + ([] if IS_WIN else ["/tmp"]), [1])
    alias = _alias(first, tmp_path)
    if alias is None:
        pytest.skip("no other spelling of a folder here")
    monkeypatch.setenv("TMPDIR", alias)
    assert os.path.samefile(decode_download.saved_output(SAVED, []), first / SAVED)


@pytest.mark.checks("decode-download/outside-git")
def test_decode_outside_git(dd):
    r = dd("gmail", "plain.b64", "a.drawio", cwd=".")
    assert (r.rc, r.err) == (1, b"decode-download: not inside a git repo; run from a wiki.\n"), r


@pytest.mark.checks("decode-download/internal-error")
def test_decode_internal_error(dd, dw, monkeypatch):
    """An unexpected failure: its type and text, exit 1."""
    def boom(src, dest):
        raise RuntimeError("boom")
    monkeypatch.setattr(decode_download, "decode", boom)
    r = dd("gmail", posix(dw / "dd/plain.b64"), "a.drawio")
    assert (r.rc, r.out, r.err) == (1, b"", b"decode-download: internal error: RuntimeError: boom\n"), r



@pytest.mark.skipif(not IS_WIN, reason="Git Bash mount paths: Windows")
@pytest.mark.checks("decode-download/mount-path")
@pytest.mark.boundary("decode-download/boundary-mount-path", BOUNDARY["decode-download/boundary-mount-path"])
def test_decode_mount_path(dd):
    r = dd("gmail", "/tmp/nosuch.b64", "a.drawio")
    assert (r.rc, r.out, r.err.decode()) == (1, b"", "decode-download: /tmp/nosuch.b64 is a Git Bash path, which "
                                             "Python on Windows can't use; hand it over as `pwd -W` prints it\n"), r


@pytest.mark.checks("decode-download/boundary-wiki-py")
def test_decode_wiki_py(dw, run, tmp_path):
    """python wiki.py decode-download: a real process; the file lands in the
    source cache."""
    inp = write(tmp_path / "in.b64", base64.b64encode("hello æ\n".encode()).decode() + "\n")
    r = run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "decode-download", "gmail",
             posix(inp), "sub dir/out.txt"], cwd=dw / "iw", env={"HOME": posix(dw / "home")})
    assert (r.rc, r.err) == (0, b""), r
    assert norm(r.out, dw) == "decode-download: wrote @TMP@/home/.cache/wiki-sources/iw/gmail/sub dir/out.txt (9 bytes)\n"
    assert (dw / "home/.cache/wiki-sources/iw/gmail/sub dir/out.txt").read_bytes() == "hello æ\n".encode()


@pytest.mark.parametrize("args", [
    pytest.param(["gmail", "@D/plain.b64", "a.drawio"], id="decode-download/refuse-home-unset"),
    pytest.param(["gmail", "_in/nosuch.b64", "a.drawio"], id="decode-download/refuse-home-unset-relative"),
    pytest.param(["--raw", "gmail", "@D/blob.bin", "a.bin"], id="decode-download/raw-refuse-home-unset"),
])
def test_decode_home_unset(args, dd, dw):
    """Neither HOME nor USERPROFILE: refused, never /.cache."""
    r = dd(*[a.replace("@D", posix(dw / "dd")) for a in args], env={"HOME": None, "USERPROFILE": None})
    assert (r.rc, r.out, r.err) == (1, b"", b"decode-download: HOME is not set.\n"), r


# The core, with plain values (docs/adr.md, 22).

@pytest.mark.checks("decode-download/core-input-file")
def test_core_input_file(dw, monkeypatch):
    home, w, d = posix(dw / "home"), posix(dw / "iw"), posix(dw / "dd")
    monkeypatch.setenv("HOME", home)
    cache = dw / "home/.cache/wiki-sources/iw/gmail"
    write(dw / "iw/in/a.b64", "QQ==")
    write(cache / "c.b64", "QQ==")
    assert decode_download.input_file(w, "gmail", "./in/a.b64") == w + "/in/a.b64"
    assert decode_download.input_file(w, "gmail", "c.b64") == home + "/.cache/wiki-sources/iw/gmail/c.b64"
    assert decode_download.input_file(w, "gmail", d + "/plain.b64") == d + "/plain.b64"
    for inp, msg in [("in/../in/a.b64", "the input file must be a path below the wiki or the cache folder of "
                                        "gmail, without '.' or '..' segments."),
                     ("nosuch.b64", "no input file 'nosuch.b64' below the wiki or the cache folder of gmail"),
                     (d + "/nosuch.b64", "no input file '%s/nosuch.b64'" % d)]:
        with pytest.raises(decode_download.Die) as e:
            decode_download.input_file(w, "gmail", inp)
        assert str(e.value) == msg


@pytest.mark.checks("decode-download/core-target-store")
def test_core_target_store(dw, monkeypatch):
    home, w, d = posix(dw / "home"), posix(dw / "iw"), posix(dw / "dd")
    monkeypatch.setenv("HOME", home)
    dest = decode_download.target(w, "gmail", ".\\core//one/plan.drawio")
    assert dest == home + "/.cache/wiki-sources/iw/gmail/core/one/plan.drawio"
    assert (dw / "home/.cache/wiki-sources/iw/gmail/core/one").is_dir()
    for rel, msg in [("/x", TARGET), ("C:x", TARGET), ("", TARGET), ("a/../b", DOTS)]:
        with pytest.raises(decode_download.Die) as e:
            decode_download.target(w, "gmail", rel)
        assert str(e.value) == msg
    assert decode_download.store(d + "/plain.b64", dest, False) == len(WANT)
    assert (dw / "home/.cache/wiki-sources/iw/gmail/core/one/plan.drawio").read_text() == WANT
    assert decode_download.store(d + "/blob.bin", dest, True) == 768
    with pytest.raises(decode_download.Die, match="^base64 decoding failed for '.*/stray.b64'.$"):
        decode_download.store(d + "/stray.b64", dest, False)
    assert not (dw / "home/.cache/wiki-sources/iw/gmail/core/one/plan.drawio").exists()
