import json
from pathlib import Path

import pytest

from flstudio_mcp.deployment import (
    entry_environment,
    merge_config,
    read_config,
    remove_client,
    restore_config,
)


@pytest.fixture
def entry():
    return {"command": "C:/profile/python.exe", "args": ["-m", "flstudio_mcp", "serve"],
            "env": {"FL_MCP_REQUEST_PORT": "requests 2", "FL_MCP_RESPONSE_PORT": "responses 2"}}


def test_merge_preserves_other_servers_custom_env_options_and_noop_bytes(tmp_path, entry):
    path = tmp_path / "Profile thử space" / "client.json"
    path.parent.mkdir()
    original = {"mcpServers": {"other": {"command": "untouched"}, "flstudio-phase-a": {
        **entry, "env": {"CUSTOM_SETTING": "preserve", "FL_MCP_REQUEST_PORT": "old"},
        "startup_timeout_sec": 30, "cwd": "C:/custom"}}, "client_preference": {"x": 1}}
    path.write_text(json.dumps(original))
    prior = path.read_bytes()
    result = merge_config(path, entry)
    assert result["changed"] and Path(result["backup"]).read_bytes() == prior
    actual, _ = read_config(path)
    assert actual["mcpServers"]["other"] == original["mcpServers"]["other"]
    assert actual["client_preference"] == {"x": 1}
    managed = actual["mcpServers"]["flstudio-phase-a"]
    assert managed["cwd"] == "C:/custom" and managed["startup_timeout_sec"] == 30
    assert managed["env"] == {**original["mcpServers"]["flstudio-phase-a"]["env"], **entry["env"]}
    assert entry_environment(path)["CUSTOM_SETTING"] == "preserve"
    saved = path.read_bytes()
    assert not merge_config(path, entry)["changed"]
    assert path.read_bytes() == saved and len(list(path.parent.glob("*.bak"))) == 1


def test_rollback_preserves_exact_BOM_and_retains_both_revisions(tmp_path, entry):
    path = tmp_path / "client.json"
    previous = b'\xef\xbb\xbf{"mcpServers": {}, "unicode": "\\u0111"}\r\n'
    path.write_bytes(previous)
    installed = merge_config(path, entry)
    current = path.read_bytes()
    result = restore_config(path, installed["backup"], installed["sha256"],
                            installed["backup_sha256"])
    assert path.read_bytes() == previous
    assert Path(result["previous_revision_backup"]).read_bytes() == current


@pytest.mark.parametrize("change", ["current", "backup"])
def test_rollback_refuses_intervening_edit(tmp_path, entry, change):
    path = tmp_path / "client.json"
    path.write_text('{"mcpServers":{}}')
    result = merge_config(path, entry)
    changed = path if change == "current" else Path(result["backup"])
    changed.write_text('{"mcpServers":{},"intervening":true}')
    before = path.read_bytes()
    with pytest.raises(ValueError, match="changed"):
        restore_config(path, result["backup"], result["sha256"], result["backup_sha256"])
    assert path.read_bytes() == before


@pytest.mark.parametrize("raw", ['{}', '{"mcpServers":[]}', '{"mcpServers":{},"mcpServers":{}}',
                               '{"mcpServers": {"flstudio-phase-a":{"args":["foreign"]}}}'])
def test_invalid_or_foreign_configuration_never_overwritten(tmp_path, entry, raw):
    path = tmp_path / "client.json"
    path.write_text(raw)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        merge_config(path, entry)
    assert path.read_bytes() == before and not list(tmp_path.glob("*.bak"))


def test_config_replace_failure_preserves_original_and_backup(tmp_path, entry, monkeypatch):
    path = tmp_path / "client.json"
    path.write_text('{"mcpServers":{}}')
    before = path.read_bytes()

    def fail(*_):
        raise OSError("injected replace failure")

    monkeypatch.setattr("flstudio_mcp.storage.os.replace", fail)
    with pytest.raises(OSError):
        merge_config(path, entry)
    assert path.read_bytes() == before
    assert next(tmp_path.glob("*.bak")).read_bytes() == before


def test_remove_only_managed_entry_and_backup_it(tmp_path, entry):
    path = tmp_path / "client.json"
    path.write_text('{"mcpServers":{"other":{"command":"keep"}}}')
    merge_config(path, entry)
    before = path.read_bytes()
    removed = remove_client(path)
    assert Path(removed["backup"]).read_bytes() == before
    assert json.loads(path.read_text()) == {"mcpServers": {"other": {"command": "keep"}}}
    assert not remove_client(path)["changed"]
