import argparse
import inspect
import json
import os
import platform
import sys
from importlib.metadata import version
from pathlib import Path

from filelock import Timeout

from . import __version__
from .arrangement_runtime import ARRANGEMENT_READS, ARRANGEMENT_WRITES, validate_arrangement
from .artifacts import ArtifactBridge
from .client import MidiClient, list_ports
from .config import Config
from .controller import EDIT_OPS, OPS, PAGE_OPS, BridgeError
from .delivery import DeliveryWorkflow
from .deployment import entry_environment, merge_config, remove_client, restore_config
from .desktop_setup import add_options as add_desktop_options
from .desktop_setup import create_desktop
from .diagnostics import inspect_piano, installation_report
from .installer import default_hardware_root, inspect_controller, install, uninstall
from .logging_setup import configure_logging
from .loudness import LoudnessAnalyzer
from .piano import PianoBridge, default_piano_root, strict_json
from .plugin_catalog import PluginCatalog
from .plugin_runtime import PLUGIN_READS, PLUGIN_WRITES, validate_plugin
from .preset_load import PresetLoad
from .song import SongWorkflow, validate_plan
from .workflow_runtime import WORKFLOW_READS, WORKFLOW_WRITES


def piano_bridge(config, client=None):
    return PianoBridge(
        config.piano_root or default_piano_root(),
        config.piano_state_dir or config.log_dir.parent / "piano",
        client,
        result_mode=config.piano_results,
    )


def print_json(value, stream=None):
    print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False), file=stream)


def call_named(method, json_file):
    values = strict_json(json_file.read_text(encoding="utf-8-sig"), 65536) if json_file else {}
    if not isinstance(values, dict):
        raise ValueError("Action arguments require a JSON object")
    try:
        inspect.signature(method).bind(**values)
    except TypeError as exc:
        raise ValueError("Arguments do not match the selected action") from exc
    return method(**values)


def configuration(config, simulate=False):
    args = ["-m", "flstudio_mcp", "serve"] + (["--simulate"] if simulate else [])
    return {"mcpServers": {"flstudio-phase-a": {
        "command": str(Path(sys.executable).resolve()), "args": args,
        "env": {"FL_MCP_REQUEST_PORT": config.request_port,
                "FL_MCP_RESPONSE_PORT": config.response_port,
                "FL_MCP_TIMEOUT": str(config.timeout), "FL_MCP_LOG_DIR": str(config.log_dir),
                "FL_MCP_PIANO_ROOT": str(config.piano_root or default_piano_root()),
                "FL_MCP_PIANO_STATE": str(
                    config.piano_state_dir or config.log_dir.parent / "piano"),
                "FL_MCP_PIANO_RESULTS": config.piano_results,
                "FL_MCP_ARTIFACT_ROOT": str(config.artifact_root),
                "FL_MCP_SONG_ROOT": str(config.song_root),
                **({"FL_MCP_PLUGIN_DATABASE_ROOT": str(config.plugin_database_root)}
                   if config.plugin_database_root else {}),
                **({"FL_MCP_FFMPEG": str(config.ffmpeg_path)} if config.ffmpeg_path else {})}}}}


def doctor(config, live=False, hardware_root=None):
    port_error = None
    try:
        ports = list_ports()
    except Exception as exc:
        ports = {"inputs": [], "outputs": []}
        port_error = type(exc).__name__
    report = {
        "server_version": __version__,
        "python": sys.version,
        "platform": platform.platform(),
        "dependencies": {
            name: version(name) for name in ("mcp", "mido", "python-rtmidi", "filelock")
        },
        "ports": ports,
        "configured_request_port": config.request_port,
        "configured_response_port": config.response_port,
        "ports_found": config.request_port in ports["outputs"]
        and config.response_port in ports["inputs"],
        "default_hardware_root": str(default_hardware_root()),
        "hardware_root_note": "Verify FL User data folder if relocated",
        "live_verified": False,
        "audio_analysis": LoudnessAnalyzer(config.ffmpeg_path).capabilities(),
        "installation": installation_report(config, hardware_root),
        "port_enumeration_error": port_error,
    }
    if live:
        client = MidiClient(config)
        try:
            report["capabilities"] = client.request("capabilities")
            report["state"] = client.request("state")
            report["live_verified"] = True
        except BridgeError as exc:
            report["live_error"] = {"code": exc.code, "message": str(exc)}
        finally:
            report["connection"] = client.connection_status()
            client.close()
    findings = []
    installed = report["installation"]
    if (not installed["runtime"]["python_supported"]
            or installed["runtime"]["pointer_bits"] != 64
            or not installed["runtime"]["windows"]):
        findings.append({"code": "runtime", "severity": "error",
                         "next": "Use Windows x64 Python3.10..3.12"})
    for name in ("controller", "piano"):
        if installed[name]["status"] != "ok":
            findings.append({"code": name + "_installation", "severity": "error",
                "next": "Check explicit FL User data roots and ownership before installing; "
                        "never force over a modified file without backup"})
    if not report["ports_found"]:
        findings.append({"code": "port_missing", "severity": "error",
                         "next": "Keep loopMIDI running; copy exact names from ports into config"})
    if live and not report["live_verified"]:
        code = report["live_error"]["code"]
        findings.append({"code": code, "severity": "error", "next": (
            "Disconnect the other MCP/probe holding the response port; do not delete its lock"
            if code == "bridge_in_use" else
            "Check FL input Enable/script and ensure only Responses output has the matching "
            "FL port. Check Script output; FL may have unloaded MIDI without closing its UI. "
            "Do not retry a timed-out write")})
    if not report["audio_analysis"].get("available"):
        findings.append({"code": "optional_audio_engine", "severity": "warning",
                         "next": "Install the pinned analysis engine or set FL_MCP_FFMPEG"})
    if (installed["piano"].get("result_mode") == "file"
            and not installed["piano"]["file_channel_verified"]):
        findings.append({"code": "piano_handshake", "severity": "warning",
                         "next": "Run the assisted read/collect/independent verification workflow"})
    report["findings"] = findings
    report["ok"] = not any(f["severity"] == "error" for f in findings)
    return report


def main():
    parser = argparse.ArgumentParser(description="FL Studio MCP (documented APIs only)")
    parser.add_argument("--config-file", type=Path,
                        help="Load FL_MCP_* env from a client JSON; never executes its command")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="Run MCP over stdio; stdout is protocol only")
    serve.add_argument(
        "--simulate", action="store_true", help="Explicit fake DAW; never opens MIDI"
    )
    add_desktop_options(serve)
    serve.add_argument("--delivery-state-root", type=Path, help="Opt in to I4 delivery")
    serve.add_argument("--preset-load-state-root", type=Path, help="Opt in to assisted I6 loads")
    desktop_cmd = sub.add_parser(
        "desktop", help="Opt-in owned FL file-dialog actions; no generic UI"
    )
    add_desktop_options(desktop_cmd, required=True)
    desktop_cmd.add_argument("action", choices=("status", "observe", "stage", "submit", "review"))
    desktop_cmd.add_argument("--json-file", type=Path, help="Exact action arguments object")
    delivery_cmd = sub.add_parser("delivery", help="Supervised project copy and WAV workflow")
    add_desktop_options(delivery_cmd, required=True)
    delivery_cmd.add_argument("--delivery-state-root", type=Path, required=True)
    delivery_cmd.add_argument("action", choices=("start", "status", "step"))
    delivery_cmd.add_argument("--json-file", type=Path, required=True)
    sub.add_parser("ports", help="List exact RtMidi input/output port names")
    sub.add_parser(
        "install-piano", help="Install idle assisted Piano Roll script; preserves others"
    )
    sub.add_parser(
        "uninstall-piano", help="Remove only owned Piano Roll script; retain local state"
    )
    piano_cmd = sub.add_parser("piano", help="Assisted Piano Roll CLI; never triggers FL UI")
    piano_cmd.add_argument(
        "action",
        choices=[
            "status",
            "read",
            "append",
            "edit",
            "delete",
            "restore",
            "accept",
            "collect",
            "cancel",
        ],
    )
    piano_cmd.add_argument("--target-label")
    piano_cmd.add_argument("--snapshot-id")
    piano_cmd.add_argument("--edit-id")
    piano_cmd.add_argument("--job-id")
    piano_cmd.add_argument(
        "--json-file", type=Path, help="Notes array or exact observed result JSON"
    )
    diagnose = sub.add_parser("doctor", help="Check runtime and ports; --live checks FL read-only")
    diagnose.add_argument("--live", action="store_true")
    diagnose.add_argument("--hardware-root", type=Path)
    diagnose.add_argument("--report", type=Path, help="New JSON report path; refuses overwrite")
    add_desktop_options(diagnose)
    configure = sub.add_parser("configure-client", help="Merge managed entry with backup")
    configure.add_argument("--path", type=Path, required=True)
    restore = sub.add_parser("restore-client", help="Guarded config rollback; retains revisions")
    restore.add_argument("--path", type=Path, required=True)
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--expected-current-sha256", required=True)
    restore.add_argument("--expected-backup-sha256", required=True)
    remove = sub.add_parser("remove-client", help="Remove only managed config entry with backup")
    remove.add_argument("--path", type=Path, required=True)
    bridges = sub.add_parser("uninstall-bridges", help="Preflight both bridges before removal")
    bridges.add_argument("--hardware-root", type=Path)
    for name in ("install-controller", "uninstall-controller"):
        target = sub.add_parser(name)
        target.add_argument(
            "--hardware-root", type=Path, help="Actual FL User data folder / Settings / Hardware"
        )
        if name == "install-controller":
            target.add_argument("--force", action="store_true", help="Backup before replacing")
    config_parser = sub.add_parser("config", help="Print client JSON with absolute Python path")
    config_parser.add_argument("--simulate", action="store_true")
    probe = sub.add_parser("probe", help="Send one allowlisted request directly, without MCP")
    probe.add_argument(
        "operation",
        choices=tuple(
            op
            for op in OPS
            if op
            not in WORKFLOW_READS
            + WORKFLOW_WRITES
            + PLUGIN_READS
            + PLUGIN_WRITES
            + ARRANGEMENT_READS
            + ARRANGEMENT_WRITES
        ),
    )
    probe.add_argument("--bpm", type=float)
    probe.add_argument("--start", type=int, default=0)
    probe.add_argument("--limit", type=int, default=8)
    probe.add_argument("--index", type=int)
    probe.add_argument("--value", help="JSON number or boolean for a control edit")
    probe.add_argument("--expected-value", help="JSON number or boolean from inventory")
    probe.add_argument("--expected-name", help="Exact inventory name, including Unicode")
    probe.add_argument("--edit-id", help="Receipt returned by a control edit")
    workflow = sub.add_parser("workflow", help="One allowlisted stage-D operation")
    workflow.add_argument("operation", choices=WORKFLOW_READS + WORKFLOW_WRITES)
    workflow.add_argument("--json-file", type=Path, required=True, help="Operation argument JSON")
    plugin = sub.add_parser("plugin", help="One bounded stage-E plugin operation")
    plugin.add_argument("operation", choices=PLUGIN_READS + PLUGIN_WRITES)
    plugin.add_argument("--json-file", type=Path, required=True)
    song = sub.add_parser("arrangement", help="One bounded stage-F MIDI operation")
    song.add_argument("operation", choices=ARRANGEMENT_READS + ARRANGEMENT_WRITES)
    song.add_argument("--json-file", type=Path, required=True)
    output = sub.add_parser("artifact", help="Prepare/collect assisted Save As or WAV export")
    output.add_argument(
        "action", choices=("prepare-copy", "collect-copy", "prepare-render", "collect-render",
                           "prepare-selection-render", "analyze-render", "analysis-capabilities")
    )
    output.add_argument("--label")
    output.add_argument("--job-id")
    output.add_argument("--sample-rate", type=int, default=44100)
    output.add_argument("--channels", type=int, default=2)
    output.add_argument("--max-silence-seconds", type=float, default=2.0)
    output.add_argument("--tail-mode", choices=("cut", "leave", "wrap"), default="cut")
    output.add_argument("--max-tail-seconds", type=float, default=10.0)
    output.add_argument("--expected-token")
    output.add_argument("--selection-duration-seconds", type=float)
    song_flow = sub.add_parser("song", help="Validate plans and journal composition checkpoints")
    song_flow.add_argument(
        "action", choices=("validate", "create", "list", "status", "begin", "checkpoint", "recover")
    )
    song_flow.add_argument("--json-file", type=Path, required=True)
    args = parser.parse_args()
    client = None
    try:
        if args.config_file:
            os.environ.update({k: v for k, v in entry_environment(args.config_file).items()
                               if k.startswith("FL_MCP_")})
        config = Config.from_env()
        configure_logging(config.log_dir)
        if args.command == "serve":
            from .server import create_server

            if args.delivery_state_root and not args.desktop_executable:
                raise ValueError("I4 delivery requires an explicit I3 desktop backend")
            if args.preset_load_state_root and (
                not args.desktop_executable or not config.plugin_database_root
            ):
                raise ValueError("I6 requires the I3 desktop backend and I5 plugin database root")
            if args.simulate:
                if args.desktop_executable or args.desktop_sha256 or args.desktop_state_root:
                    raise ValueError("Desktop actions cannot be combined with simulation")
                from .simulation import SimulatedClient

                client = SimulatedClient()
            else:
                client = MidiClient(config)
            artifacts = None if args.simulate else ArtifactBridge(
                config.artifact_root, client, analyzer=LoudnessAnalyzer(config.ffmpeg_path)
            )
            piano = None if args.simulate else piano_bridge(config, client)
            songs = (
                None if args.simulate else SongWorkflow(config.song_root, client, piano, artifacts)
            )
            desktop = create_desktop(args, config, client, artifacts)
            delivery = (
                DeliveryWorkflow(args.delivery_state_root, desktop) if args.delivery_state_root
                else None
            )
            catalog = (
                PluginCatalog(config.plugin_database_root) if config.plugin_database_root else None
            )
            preset_loader = (
                PresetLoad(args.preset_load_state_root, catalog, desktop)
                if args.preset_load_state_root else None
            )
            create_server(
                client, piano, artifacts, songs,
                desktop=desktop, delivery=delivery, catalog=catalog, preset_loader=preset_loader,
            ).run(transport="stdio")
        elif args.command in ("desktop", "delivery"):
            client = MidiClient(config)
            artifacts = ArtifactBridge(config.artifact_root, client)
            desktop = create_desktop(args, config, client, artifacts)
            if args.command == "desktop":
                actions = {
                    "status": desktop.status, "observe": desktop.observe,
                    "stage": desktop.stage, "submit": desktop.submit, "review": desktop.review,
                }
            else:
                delivery = DeliveryWorkflow(args.delivery_state_root, desktop)
                actions = {
                    "start": delivery.start, "status": delivery.status, "step": delivery.step,
                }
            print_json(call_named(actions[args.action], args.json_file))
        elif args.command == "ports":
            print_json(list_ports())
        elif args.command == "doctor":
            report = doctor(config, args.live, args.hardware_root)
            if args.desktop_executable or args.desktop_sha256 or args.desktop_state_root:
                try:
                    client = MidiClient(config)
                    ui = create_desktop(
                        args, config, client, ArtifactBridge(config.artifact_root, client)
                    )
                    report["desktop"] = ui.status()
                    if report["desktop"]["active"]:
                        report["findings"].append({"code": "desktop_active", "severity": "warning",
                            "next": "Observe/review the active UI intent; never replay it"})
                except (BridgeError, ValueError, OSError) as exc:
                    report["desktop"] = {"available": False, "error": str(exc)}
                    report["findings"].append({"code": "desktop_setup", "severity": "error",
                        "next": "Check optional executable hash/version and local UI journal"})
                    report["ok"] = False
            if args.report:
                with args.report.expanduser().absolute().open("x", encoding="utf-8") as stream:
                    print_json(report, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
            print_json(report)
            return 0 if report["ok"] else 2
        elif args.command == "configure-client":
            proposed = configuration(config)["mcpServers"]["flstudio-phase-a"]
            print_json(merge_config(args.path, proposed))
        elif args.command == "restore-client":
            print_json(restore_config(args.path, args.backup, args.expected_current_sha256,
                                      args.expected_backup_sha256))
        elif args.command == "remove-client":
            print_json(remove_client(args.path))
        elif args.command == "uninstall-bridges":
            native, score = inspect_controller(args.hardware_root), inspect_piano(config)
            if native.get("exists") and not native.get("ownership_verified"):
                raise ValueError("Controller ownership not verified; both bridges preserved")
            if score["status"] != "missing" and (
                    not score["ownership_verified"] or score.get("pending_job", True)):
                raise ValueError("Piano modified/pending/unreadable; both bridges preserved")
            removed = {}
            if score["status"] != "missing":
                removed["piano"] = piano_bridge(config).uninstall()
            if native.get("exists"):
                removed["controller"] = uninstall(args.hardware_root)
            print_json({"removed": removed, "data_directories_deleted": False})
        elif args.command == "install-controller":
            print_json(install(args.hardware_root, args.force))
        elif args.command == "uninstall-controller":
            print_json(uninstall(args.hardware_root))
        elif args.command in ("install-piano", "uninstall-piano"):
            bridge = piano_bridge(config)
            print_json(bridge.install() if args.command == "install-piano" else bridge.uninstall())
        elif args.command == "piano":
            if args.action in ("read", "append", "edit", "delete", "restore"):
                client = MidiClient(config)
            bridge = piano_bridge(config, client)
            if args.action == "status":
                result = bridge.status()
            elif args.action == "collect":
                result = bridge.collect(args.job_id)
            elif args.action == "accept":
                if args.json_file is None or args.job_id is None:
                    raise ValueError("accept requires --job-id and --json-file from FL UI")
                result = bridge.accept(args.job_id, args.json_file.read_text(encoding="utf-8-sig"))
            elif args.action == "cancel":
                result = bridge.cancel(args.job_id)
            else:
                from .server import PianoChange, PianoNote

                notes, changes, note_indices = None, None, None
                if args.action == "append":
                    if args.json_file is None:
                        raise ValueError("append requires --json-file notes array")
                    raw = strict_json(args.json_file.read_text(encoding="utf-8-sig"), 1048576)
                    if not isinstance(raw, list):
                        raise ValueError("Expected notes array")
                    notes = [PianoNote.model_validate(note).model_dump() for note in raw]
                elif args.action in ("edit", "delete"):
                    if args.json_file is None:
                        raise ValueError("edit/delete require --json-file array")
                    raw = strict_json(args.json_file.read_text(encoding="utf-8-sig"), 1048576)
                    if args.action == "edit":
                        if not isinstance(raw, list):
                            raise ValueError("Expected changes array")
                        changes = [
                            PianoChange.model_validate(item).model_dump(exclude_unset=True)
                            for item in raw
                        ]
                    else:
                        note_indices = raw
                result = bridge.prepare(
                    args.action,
                    target_label=args.target_label,
                    snapshot_id=args.snapshot_id,
                    notes=notes,
                    edit_id=args.edit_id,
                    changes=changes,
                    note_indices=note_indices,
                )
            print_json(result)
        elif args.command == "config":
            print_json(configuration(config, args.simulate))
        elif args.command == "song":

            values = strict_json(args.json_file.read_text(encoding="utf-8-sig"), 1048576)
            if args.action == "validate":
                print_json(validate_plan(values))
            else:
                client = MidiClient(config)
                songs = SongWorkflow(
                    config.song_root,
                    client,
                    piano_bridge(config, client),
                    ArtifactBridge(config.artifact_root, client,
                                   analyzer=LoudnessAnalyzer(config.ffmpeg_path)),
                )
                if args.action == "create":
                    result = songs.create(values)
                else:
                    fields = {
                        "list": {"start", "limit"},
                        "status": {"workflow_id"},
                        "begin": {"workflow_id", "expected_revision", "step_id"},
                        "checkpoint": {
                            "workflow_id",
                            "expected_revision",
                            "attempt_id",
                            "evidence",
                        },
                        "recover": {"workflow_id", "expected_revision", "action"},
                    }[args.action]
                    if not isinstance(values, dict) or set(values) != fields:
                        raise ValueError(
                            "Exact song action fields required: " + ", ".join(sorted(fields))
                        )
                    identity = values.get("workflow_id")
                    if args.action == "list":
                        result = songs.list(values["start"], values["limit"])
                    elif args.action == "status":
                        result = songs.status(identity)
                    elif args.action == "begin":
                        result = songs.begin(
                            identity, values["expected_revision"], values["step_id"]
                        )
                    elif args.action == "checkpoint":
                        result = songs.checkpoint(
                            identity,
                            values["expected_revision"],
                            values["attempt_id"],
                            values["evidence"],
                        )
                    else:
                        result = songs.recover(
                            identity, values["expected_revision"], values["action"]
                        )
                print_json(result)
        elif args.command == "artifact":
            if args.action in ("prepare-copy", "prepare-render", "prepare-selection-render"):
                client = MidiClient(config)
            bridge = ArtifactBridge(config.artifact_root, client,
                                    analyzer=LoudnessAnalyzer(config.ffmpeg_path))
            if args.action == "prepare-copy":
                result = bridge.prepare_project_copy(args.label)
            elif args.action == "collect-copy":
                result = bridge.collect_project_copy(args.job_id)
            elif args.action in ("prepare-render", "prepare-selection-render"):
                result = bridge.prepare_render(
                    args.job_id, args.sample_rate, args.channels, args.max_silence_seconds,
                    args.tail_mode, args.max_tail_seconds,
                    render_scope=(
                        "selection" if args.action == "prepare-selection-render" else "song"
                    ),
                    expected_token=args.expected_token,
                    selection_duration_seconds=args.selection_duration_seconds,
                )
            elif args.action == "analysis-capabilities":
                result = bridge.analyzer.capabilities()
            elif args.action == "analyze-render":
                result = bridge.analyze_render(args.job_id)
            else:
                result = bridge.collect_render(args.job_id)
            print_json(result)
        elif args.command in ("workflow", "plugin", "arrangement"):
            from .workflow_runtime import validate_workflow

            arguments = strict_json(args.json_file.read_text(encoding="utf-8-sig"), 12000)
            if not isinstance(arguments, dict):
                raise ValueError("Workflow arguments must be a JSON object")
            (
                validate_arrangement
                if args.command == "arrangement"
                else validate_plugin
                if args.command == "plugin"
                else validate_workflow
            )(args.operation, arguments)
            client = MidiClient(config)
            print_json(client.request(args.operation, arguments))
        elif args.command == "probe":
            if args.operation != "set_tempo" and args.bpm is not None:
                raise ValueError("--bpm is only valid for set_tempo")
            if args.operation not in EDIT_OPS and any(
                value is not None
                for value in (args.index, args.value, args.expected_value, args.expected_name)
            ):
                raise ValueError("--index/--value/--expected-* require a control edit operation")
            if args.operation != "revert_edit" and args.edit_id is not None:
                raise ValueError("--edit-id is only valid for revert_edit")
            client = MidiClient(config)
            arguments = {"bpm": args.bpm} if args.operation == "set_tempo" else {}
            if args.operation in PAGE_OPS:
                arguments = {"start": args.start, "limit": args.limit}
            elif args.operation in EDIT_OPS:
                if any(
                    value is None
                    for value in (args.index, args.value, args.expected_value, args.expected_name)
                ):
                    raise ValueError(
                        "Control edit requires --index/--value/--expected-name/--expected-value"
                    )
                arguments = {
                    "index": args.index,
                    "value": json.loads(args.value),
                    "expected_name": args.expected_name,
                    "expected_value": json.loads(args.expected_value),
                }
            elif args.operation == "revert_edit":
                arguments = {"edit_id": args.edit_id}
            print_json(client.request(args.operation, arguments))
    except (BridgeError, ValueError, OSError, Timeout) as exc:
        print_json(
            {"error": {"code": getattr(exc, "code", "setup_error"), "message": str(exc)}},
            stream=sys.stderr if args.command == "serve" else sys.stdout,
        )
        return 2
    finally:
        if client is not None:
            client.close()
    return 0
