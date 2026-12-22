import os
import subprocess
import sys

import pytest

from flstudio_mcp.storage import atomic_write


@pytest.mark.parametrize("failure", ["fsync", "replace"])
def test_failed_flush_or_replace_preserves_canonical(tmp_path, monkeypatch, failure):
    path = tmp_path / "journal.json"
    path.write_text('{"revision":1}')

    def fail(*_):
        raise OSError("injected " + failure)

    monkeypatch.setattr("flstudio_mcp.storage.os." + failure, fail)
    with pytest.raises(OSError, match="injected"):
        atomic_write(path, '{"revision":2}')
    assert path.read_text() == '{"revision":1}'


def test_fsync_precedes_replace_and_flushes_complete_content(tmp_path, monkeypatch):
    path = tmp_path / "journal.json"
    events = []
    real_fsync, real_replace = os.fsync, os.replace

    def sync(fd):
        events.append("fsync")
        assert path.with_name("journal.json.tmp").read_bytes() == b"new content"
        real_fsync(fd)

    def replace(source, target):
        events.append("replace")
        return real_replace(source, target)

    monkeypatch.setattr("flstudio_mcp.storage.os.fsync", sync)
    monkeypatch.setattr("flstudio_mcp.storage.os.replace", replace)
    atomic_write(path, "new content")
    assert events == ["fsync", "replace"]
    assert path.read_text() == "new content"


def test_process_death_before_replace_preserves_previous_file(tmp_path):
    path = tmp_path / "journal.json"
    atomic_write(path, "previous committed revision")
    code = """
import os, sys
from pathlib import Path
from flstudio_mcp.storage import atomic_write
os.replace = lambda *_: os._exit(23)
atomic_write(Path(sys.argv[1]), 'uncommitted revision')
"""
    result = subprocess.run([sys.executable, "-c", code, str(path)], timeout=10)
    assert result.returncode == 23
    assert path.read_text() == "previous committed revision"
    assert path.with_name("journal.json.tmp").read_text() == "uncommitted revision"
