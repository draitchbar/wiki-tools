"""filelib.py: with_file."""

import pytest
from wikiplugin.session import filelib


@pytest.mark.checks("filelib/with-file")
def test_with_file(tmp_path):
    p = tmp_path / "f"
    p.write_bytes(b"a\r\n\xff")
    assert filelib.with_file(str(p), lambda data: (len(data), data)) == (4, b"a\r\n\xff")


@pytest.mark.checks("filelib/errors-pass-through")
def test_with_file_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        filelib.with_file(str(tmp_path / "missing"), len)
    p = tmp_path / "f"
    p.write_bytes(b"\xff")
    with pytest.raises(UnicodeDecodeError):
        filelib.with_file(str(p), lambda data: data.decode("utf-8"))
