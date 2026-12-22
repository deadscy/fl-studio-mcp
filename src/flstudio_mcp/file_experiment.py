"""Installer and CLI for the isolated I1 file transport experiment."""

import argparse
import ast
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock, Timeout

from . import file_runtime
from .controller import BridgeError
from .file_client import FileClient, checked_root
from .file_runtime import FILE_READS, FILE_WRITES
from .installer import controller_source
from .logging_setup import configure_logging
from .storage import atomic_write

FOLDER = "FLMCPFileI1"
SCRIPT = "device_FLMCPFileI1.py"


def experimental_source(ipc_root, allow_writes=False):
    source = controller_source().decode("utf-8")
    if source.count("\ndef OnInit():") != 1:
        raise ValueError("Controller callback embedding marker changed")
    source = source.split("\ndef OnInit():")[0]
    source = source.replace("# name=FL MCP Phase A", "# name=FL MCP File I1 (experimental)", 1)
    runtime = Path(file_runtime.__file__).read_text(encoding="utf-8")
    imports = [
        node
        for node in ast.parse(runtime).body
        if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == "controller"
    ]
    if len(imports) != 1:
        raise ValueError("File runtime embedding marker changed")
    lines = runtime.splitlines(keepends=True)
    runtime = "".join(lines[: imports[0].lineno - 1] + lines[imports[0].end_lineno :])
    callbacks = """
_file_host = None

def OnInit():
    global _file_host
    import arrangement, channels, general, midi, mixer, patterns, playlist, plugins, transport, ui
    runtime = Controller(general, transport, mixer, channels=channels, patterns=patterns,
                         defer_verification=True, ui=ui, midi=midi, plugins=plugins,
                         playlist=playlist, arrangement=arrangement)
    _file_host = FileHost(_FILE_ROOT, runtime, allow_writes=_FILE_WRITES_ENABLED)
    _file_host.heartbeat(force=True)
    print("FL MCP File I1 ready; API", runtime.capabilities()["api_version"],
          "session", _file_host.session, "writes", _FILE_WRITES_ENABLED)

def OnIdle():
    if _file_host is not None:
        _file_host.tick()

def OnProjectLoad(status):
    if _file_host is not None:
        _file_host.project_load(status)

def OnDeInit():
    global _file_host
    if _file_host is not None:
        try:
            _file_host.close()
        except Exception as exc:
            print("File I1 shutdown heartbeat failed:", type(exc).__name__)
        _file_host = None
"""
    constants = (
        "\n_FILE_ROOT = "
        + json.dumps(str(ipc_root), ensure_ascii=True)
        + "\n_FILE_WRITES_ENABLED = "
        + repr(bool(allow_writes))
        + "\n"
    )
    result = source + "\n" + runtime + constants + callbacks
    compile(result, SCRIPT, "exec")
    return result.encode("utf-8")


def install_experiment(hardware_root, ipc_root, allow_writes=False):
    # This installer does not touch the normal FLMCPPhaseA folder/config/ports.
    hardware = checked_root(hardware_root)
    ipc = Path(ipc_root).expanduser().absolute()
    if ipc.resolve() != ipc or ipc.is_symlink() or str(ipc).startswith(("\\\\", "//")):
        raise ValueError("Use an unredirected local experiment directory")
    ipc.mkdir(parents=True, exist_ok=True)
    checked_root(ipc)
    target = hardware / FOLDER
    if target.resolve() != target or target.is_symlink():
        raise ValueError("Experiment controller folder redirected")
    target.mkdir(exist_ok=True)
    script, manifest = target / SCRIPT, target / "file-install-manifest.json"
    for path in (script, manifest):
        if path.resolve() != path or path.is_symlink():
            raise ValueError("Experiment installation path redirected")
    source = experimental_source(ipc, allow_writes)
    with FileLock(str(target / ".install.lock"), timeout=1):
        previous = script.read_bytes() if script.exists() else None
        recorded = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else None
        if previous is not None and (
            not isinstance(recorded, dict)
            or recorded.get("sha256") != hashlib.sha256(previous).hexdigest()
        ):
            raise ValueError("Unmanaged/modified experiment controller; preserve and review")
        backup = None
        if previous is not None and previous != source:
            backup = script.with_name(
                SCRIPT + "." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".bak"
            )
            with backup.open("xb") as stream:
                stream.write(previous)
                stream.flush()
                os.fsync(stream.fileno())
        if previous != source:
            atomic_write(script, source)
        data = {
            "schema": 1,
            "experimental": True,
            "script": SCRIPT,
            "sha256": hashlib.sha256(source).hexdigest(),
            "ipc_root": str(ipc),
            "test_writes_enabled": allow_writes,
            "default_midi_changed": False,
        }
        if not recorded or recorded != data:
            atomic_write(manifest, json.dumps(data, indent=2))
    return {
        **data,
        "installed": str(script),
        "backup": str(backup) if backup else None,
        "changed": previous != source,
        "next": "Select FL MCP File I1 on a dedicated enabled input; verify heartbeat. "
        "No MIDI messages are sent, but callback activation may still need a matching "
        "output assignment on this host. Keep the ordinary controller available.",
    }


def uninstall_experiment(hardware_root, ipc_root):
    """Remove only the hash-matching owned script; preserve IPC, logs and backups."""
    hardware, ipc = checked_root(hardware_root), checked_root(ipc_root)
    target = checked_root(hardware / FOLDER)
    script, manifest = target / SCRIPT, target / "file-install-manifest.json"
    for path in (script, manifest):
        if path.resolve() != path or path.is_symlink():
            raise ValueError("Experiment installation path redirected")
    with FileLock(str(target / ".install.lock"), timeout=1):
        recorded = json.loads(manifest.read_text(encoding="utf-8"))
        source = script.read_bytes()
        if (
            not isinstance(recorded, dict)
            or recorded.get("schema") != 1
            or recorded.get("script") != SCRIPT
            or recorded.get("ipc_root") != str(ipc)
            or recorded.get("sha256") != hashlib.sha256(source).hexdigest()
        ):
            raise ValueError("Unmanaged/modified experiment controller; preserve and review")
        client = FileClient(ipc)
        try:
            client._open()  # Do not remove a controller another client is using.
            if client.path("pending-write.json").exists():
                raise ValueError("Pending write requires review before uninstall")
            beat = client.read("heartbeat.json")
            if beat is not None and (
                type(beat.get("at")) not in (int, float)
                or (beat.get("active") is not False and time.time() - beat["at"] <= 2)
            ):
                raise ValueError("Deselect the file controller or close FL before uninstall")
            backup = script.with_name(
                SCRIPT + "." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".bak"
            )
            with backup.open("xb") as stream:
                stream.write(source)
                stream.flush()
                os.fsync(stream.fileno())
            script.unlink()
            manifest.unlink()
        finally:
            client.close()
    return {"uninstalled": str(script), "backup": str(backup), "ipc_preserved": str(ipc)}


def write_config(ipc_root, python, output, allow_writes=False):
    """Create a separate reviewable MCP config, never merge/overwrite a client config."""
    ipc = checked_root(ipc_root)
    python, output = Path(python).absolute(), Path(output).absolute()
    if not python.is_file() or python.resolve() != python or python.is_symlink():
        raise ValueError("Use an existing, explicit Python executable")
    if output.resolve() != output or output.is_symlink():
        raise ValueError("Redirected config output refused")
    args = ["-m", "flstudio_mcp.file_experiment", "--ipc-root", str(ipc)]
    if allow_writes:
        args.append("--allow-test-writes")
    data = {"mcpServers": {"flstudio-file-i1": {"command": str(python), "args": [*args, "serve"]}}}
    with output.open("xb") as stream:
        stream.write(json.dumps(data, indent=2, ensure_ascii=True).encode("ascii"))
        stream.flush()
        os.fsync(stream.fileno())
    return {"config": str(output), "experimental": True, "writes_enabled": allow_writes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipc-root", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=3)
    parser.add_argument("--allow-test-writes", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    install = sub.add_parser("install")
    install.add_argument("--hardware-root", type=Path, required=True)
    uninstall = sub.add_parser("uninstall")
    uninstall.add_argument("--hardware-root", type=Path, required=True)
    config = sub.add_parser("config")
    config.add_argument("--python", type=Path, default=Path(sys.executable))
    config.add_argument("--output", type=Path, required=True)
    sub.add_parser("status")
    sub.add_parser("reconnect")
    sub.add_parser("io-probe")
    probe = sub.add_parser("probe")
    probe.add_argument("operation", choices=sorted(FILE_READS | FILE_WRITES))
    probe.add_argument("--args-file", type=Path)
    sub.add_parser("serve")
    review = sub.add_parser("review-write", help="Explicit local acknowledgement; fresh reads only")
    review.add_argument("--request-id", required=True)
    review.add_argument("--channel", type=int, required=True)
    review.add_argument("--expected-name", required=True)
    review.add_argument("--expected-pan", type=float, required=True)
    review.add_argument("--note", required=True)
    args = parser.parse_args()
    client = None
    try:
        if args.action == "install":
            result = install_experiment(args.hardware_root, args.ipc_root, args.allow_test_writes)
        elif args.action == "uninstall":
            result = uninstall_experiment(args.hardware_root, args.ipc_root)
        elif args.action == "config":
            result = write_config(args.ipc_root, args.python, args.output, args.allow_test_writes)
        else:
            client = FileClient(
                args.ipc_root, timeout=args.timeout, allow_writes=args.allow_test_writes
            )
            configure_logging(args.ipc_root / "logs")
            if args.action == "status":
                result = client.connection_status()
                try:
                    result["heartbeat"] = client.heartbeat()
                except BridgeError as exc:
                    result["heartbeat_error"] = {"code": exc.code, "message": str(exc)}
            elif args.action == "reconnect":
                result = client.reconnect()
            elif args.action == "io-probe":
                result = client.request("file_io_probe")
            elif args.action == "probe":
                from .file_runtime import file_json

                values = file_json(args.args_file.read_bytes()) if args.args_file else {}
                result = client.request(args.operation, values)
            elif args.action == "review-write":
                result = client.review_pending(
                    args.request_id, args.channel, args.expected_name, args.expected_pan, args.note
                )
            else:
                from .server import create_server

                server = create_server(
                    client,
                    instructions_prefix=(
                        "I1 experimental file transport. No MIDI ports are opened by this server. "
                        "Only read operations are enabled by default; opt-in writes are limited to "
                        "channel pan and receipt restore. Other tools may be unavailable. "
                        "After an unknown write, inspect pending-write.json; never replay. "
                    ),
                )
                server.run(transport="stdio")
                return 0
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    except (BridgeError, ValueError, OSError, Timeout) as exc:
        print(
            json.dumps(
                {"error": {"code": getattr(exc, "code", "setup_error"), "message": str(exc)}},
                ensure_ascii=True,
            ),
            file=sys.stderr if args.action == "serve" else sys.stdout,
        )
        return 2
    finally:
        if client is not None:
            client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
