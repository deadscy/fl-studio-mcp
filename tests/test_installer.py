from pathlib import Path

import pytest

from flstudio_mcp.installer import FOLDER, SCRIPT, controller_source, install, uninstall


def test_install_identical_script_and_uninstall_preserves_other_files(tmp_path):
    other = tmp_path / "CodexAgent" / "device_existing.py"
    other.parent.mkdir()
    other.write_text("existing", encoding="utf-8")
    result = install(tmp_path)
    script = Path(result["installed"])
    assert script.read_bytes() == controller_source()
    assert script.read_text(encoding="utf-8").splitlines()[0] == "# name=FL MCP Phase A"
    install(tmp_path)  # Re-installing identical content is safe.
    extra = script.parent / "keep.txt"
    extra.write_text("keep", encoding="utf-8")
    uninstall(tmp_path)
    assert other.read_text(encoding="utf-8") == "existing"
    assert extra.exists()
    assert not script.exists()


def test_replacement_requires_force_and_creates_backup(tmp_path):
    script = tmp_path / FOLDER / SCRIPT
    script.parent.mkdir()
    script.write_text("custom content", encoding="utf-8")
    with pytest.raises(ValueError, match="differs"):
        install(tmp_path)
    install(tmp_path, force=True)
    backup, = script.parent.glob("*.bak")
    assert backup.read_text(encoding="utf-8") == "custom content"


def test_uninstall_refuses_modified_file(tmp_path):
    result = install(tmp_path)
    script = Path(result["installed"])
    script.write_text("my changes", encoding="utf-8")
    with pytest.raises(ValueError, match="modified"):
        uninstall(tmp_path)
    assert script.exists()


def test_identical_upgrade_preserves_manifest_and_script_bytes(tmp_path):
    result = install(tmp_path)
    script = Path(result["installed"])
    manifest = script.parent / "install-manifest.json"
    before = script.read_bytes(), manifest.read_bytes()
    assert not install(tmp_path)["changed"]
    assert (script.read_bytes(), manifest.read_bytes()) == before


def test_corrupt_manifest_blocks_upgrade_and_uninstall_without_overwriting(tmp_path):
    result = install(tmp_path)
    script = Path(result["installed"])
    manifest = script.parent / "install-manifest.json"
    manifest.write_text("{truncated")
    before = script.read_bytes()
    for operation in (install, uninstall):
        with pytest.raises(ValueError):
            operation(tmp_path)
    assert script.read_bytes() == before and manifest.read_text() == "{truncated"
