"""Bounded installation inspection; no MIDI or FL preference changes."""

import hashlib
import json
import struct
import sys
from pathlib import Path

from .installer import inspect_controller
from .piano import RESULT_FILE, SCRIPT, default_piano_root, strict_json


def inspect_piano(config):
    root = Path(config.piano_root or default_piano_root()).expanduser().resolve()
    state_dir = Path(config.piano_state_dir or config.log_dir.parent / "piano").resolve()
    script, manifest = root / SCRIPT, root / ".fl-mcp-c2-manifest.json"
    result = {"path": str(script), "state_dir": str(state_dir), "status": "missing",
              "ownership_verified": False, "file_channel_verified": False}
    try:
        if not script.is_file() or not manifest.is_file():
            return result
        if any(p.resolve() != p or p.is_symlink() for p in (script, manifest)):
            raise ValueError("Piano installation path redirected")
        with manifest.open("rb") as stream:
            raw = stream.read(16385)
        data = strict_json(raw.decode("utf-8"), 16384)
        owned = (isinstance(data, dict) and data.get("script") == SCRIPT
                 and data.get("state_dir") == str(state_dir)
                 and data.get("sha256") == hashlib.sha256(script.read_bytes()).hexdigest())
        result["ownership_verified"] = owned
        if not owned:
            result["status"] = "modified_or_other_profile"
            return result
        mode = data.get("result_mode", "dialog")
        result.update(result_mode=mode, configured_result_mode=config.piano_results)
        if mode != config.piano_results:
            result["status"] = "mode_mismatch"
            return result
        state_path = state_dir / "piano.json"
        state = {"pending": None, "snapshots": {}, "edits": {}}
        if state_path.exists():
            if state_path.resolve() != state_path or state_path.is_symlink():
                raise ValueError("Piano state path redirected")
            with state_path.open("rb") as stream:
                raw = stream.read(33554433)
            state = strict_json(raw.decode("utf-8"), 33554432)
        result.update(pending_job=bool(state.get("pending")),
                      snapshots=len(state["snapshots"]), receipts=len(state["edits"]))
        if mode == "file":
            channel = root / RESULT_FILE
            if (data.get("result_file") != RESULT_FILE or not channel.is_file()
                    or channel.is_symlink() or channel.resolve() != channel):
                raise ValueError("Owned regular Piano result file missing")
            result["file_channel_verified"] = state.get("file_channel_verified") is True
        result["status"] = "ok"
    except (ValueError, OSError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        result.update(status="invalid_installation", error=str(exc))
    return result


def installation_report(config, hardware_root=None):
    runtime = {"python_supported": (3, 10) <= sys.version_info[:2] < (3, 13),
               "pointer_bits": struct.calcsize("P") * 8, "windows": sys.platform == "win32"}
    try:
        controller = inspect_controller(hardware_root)
    except (ValueError, OSError) as exc:
        controller = {"status": "invalid_installation", "error": str(exc)}
    return {"runtime": runtime, "controller": controller, "piano": inspect_piano(config),
            "paths": {"logs": str(config.log_dir), "artifacts": str(config.artifact_root),
                      "songs": str(config.song_root)},
            "fl_midi_mapping": {"status": "manual_verification_required",
                "reason": "No verified public API reads FL global port mapping/persistence",
                "expected": "Requests input enabled; one Responses output with matching FL port; "
                            "Requests output uses a different unused FL port if unassigned "
                            "does not persist; Responses input disabled. Tested locally: "
                            "Requests output101, Responses output102, Requests input102"},
            "fl_process_exit": {"status": "manual_verification_required",
                "reason": "A live MIDI handshake does not prove clean FL process shutdown"}}
