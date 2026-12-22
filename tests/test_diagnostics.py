import json
from dataclasses import replace

import pytest

from flstudio_mcp.cli import configuration, doctor, main
from flstudio_mcp.config import Config
from flstudio_mcp.controller import BridgeError
from flstudio_mcp.diagnostics import inspect_piano, installation_report
from flstudio_mcp.installer import install
from flstudio_mcp.piano import PianoBridge


@pytest.fixture
def profile(tmp_path):
    config = Config(
        request_port="req",
        response_port="resp",
        log_dir=tmp_path / "logs",
        piano_root=tmp_path / "FL Scripts",
        piano_state_dir=tmp_path / "piano",
        piano_results="file",
        artifact_root=tmp_path / "artifacts",
        song_root=tmp_path / "songs",
    )
    hardware = tmp_path / "FL Hardware"
    install(hardware)
    PianoBridge(config.piano_root, config.piano_state_dir, result_mode="file").install()
    return config, hardware


def test_doctor_inspects_installation_without_resetting_handshake(profile, monkeypatch):
    config, hardware = profile
    bridge = PianoBridge(config.piano_root, config.piano_state_dir, result_mode="file")
    state = bridge.load()
    state["file_channel_verified"] = True
    bridge.save(state)
    before = {
        p: p.read_bytes()
        for folder in (hardware, config.piano_root, config.piano_state_dir)
        for p in folder.rglob("*")
        if p.is_file()
    }
    monkeypatch.setattr(
        "flstudio_mcp.cli.list_ports", lambda: {"inputs": ["resp"], "outputs": ["req"]}
    )
    monkeypatch.setattr(
        "flstudio_mcp.cli.LoudnessAnalyzer.capabilities", lambda _: {"available": True}
    )
    report = doctor(config, hardware_root=hardware)
    assert report["ok"] and not report["live_verified"]
    assert report["installation"]["piano"]["file_channel_verified"]
    assert report["installation"]["fl_midi_mapping"]["status"] == "manual_verification_required"
    assert all(p.read_bytes() == raw for p, raw in before.items())


def test_diagnostics_reports_wrong_state_profile_and_modified_script(profile, tmp_path):
    config, hardware = profile
    wrong = replace(config, piano_state_dir=tmp_path / "another-profile")
    assert inspect_piano(wrong)["status"] == "modified_or_other_profile"
    script = config.piano_root / "FL MCP C2.pyscript"
    script.write_text("user edit")
    report = installation_report(config, hardware)
    assert not report["piano"]["ownership_verified"]
    assert script.read_text() == "user edit"


def test_doctor_handles_port_driver_failure_and_optional_engine(profile, monkeypatch):
    config, hardware = profile

    def fail():
        raise OSError("driver not ready")

    monkeypatch.setattr("flstudio_mcp.cli.list_ports", fail)
    monkeypatch.setattr(
        "flstudio_mcp.cli.LoudnessAnalyzer.capabilities", lambda _: {"available": False}
    )
    report = doctor(config, hardware_root=hardware)
    assert not report["ok"] and report["port_enumeration_error"] == "OSError"
    assert {f["code"] for f in report["findings"]} >= {"port_missing", "optional_audio_engine"}


def test_live_timeout_returns_recovery_guidance_and_connection_status(profile, monkeypatch):
    config, hardware = profile

    class Offline:
        def __init__(self, _):
            pass

        def request(self, _):
            raise BridgeError("timeout", "test timeout")

        def close(self):
            pass

        def connection_status(self):
            return {"ports_open": False, "lease_owned": False}

    monkeypatch.setattr("flstudio_mcp.cli.MidiClient", Offline)
    monkeypatch.setattr(
        "flstudio_mcp.cli.list_ports", lambda: {"inputs": ["resp"], "outputs": ["req"]}
    )
    monkeypatch.setattr(
        "flstudio_mcp.cli.LoudnessAnalyzer.capabilities", lambda _: {"available": True}
    )
    report = doctor(config, live=True, hardware_root=hardware)
    assert not report["ok"] and not report["connection"]["ports_open"]
    assert report["live_error"]["code"] == "timeout"
    assert "only Responses" in next(f["next"] for f in report["findings"] if f["code"] == "timeout")


def test_uninstall_preflights_both_bridges_before_any_removal(
    profile, tmp_path, monkeypatch, capsys
):
    config, hardware = profile
    path = tmp_path / "client.json"
    path.write_text(json.dumps(configuration(config)))
    (config.piano_root / "FL MCP C2.pyscript").write_text("foreign script")
    monkeypatch.setattr(
        "sys.argv",
        [
            "flstudio-mcp",
            "--config-file",
            str(path),
            "uninstall-bridges",
            "--hardware-root",
            str(hardware),
        ],
    )
    assert main() == 2
    assert "preserved" in capsys.readouterr().out
    assert (hardware / "FLMCPPhaseA/device_FLMCPPhaseA.py").is_file()
