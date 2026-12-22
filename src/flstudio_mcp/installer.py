import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock

from . import __version__, arrangement_runtime, controller, plugin_runtime, workflow_runtime
from .storage import atomic_write

FOLDER = "FLMCPPhaseA"
SCRIPT = "device_FLMCPPhaseA.py"


def controller_source():
    source = Path(controller.__file__).read_text(encoding="utf-8")
    for marker, module in (
        (
            "from .arrangement_runtime import (\n"
            "    ARRANGEMENT_READS,\n    ARRANGEMENT_WRITES,\n"
            "    ArrangementMixin,\n    validate_arrangement,\n)",
            arrangement_runtime,
        ),
        (
            "from .workflow_runtime import WORKFLOW_READS, WORKFLOW_WRITES, "
            "WorkflowMixin, validate_workflow",
            workflow_runtime,
        ),
        (
            "from .plugin_runtime import PLUGIN_READS, PLUGIN_WRITES, PluginMixin, validate_plugin",
            plugin_runtime,
        ),
    ):
        if source.count(marker) != 1:
            raise ValueError("Controller embedding marker missing or ambiguous")
        source = source.replace(marker, Path(module.__file__).read_text(encoding="utf-8"))
    return source.encode("utf-8")


def default_hardware_root():
    # User data can be relocated in FL. This is a default, never an assertion about FL settings.
    return Path.home() / "Documents/Image-Line/FL Studio/Settings/Hardware"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def controller_paths(hardware_root=None):
    root = Path(hardware_root or default_hardware_root()).expanduser().resolve()
    target = root / FOLDER
    paths = (target, target / SCRIPT, target / "install-manifest.json")
    if any(p.resolve() != p or p.is_symlink() for p in paths):
        raise ValueError("Controller installation path redirected; files preserved")
    return root, *paths


def load_manifest(path):
    from .piano import strict_json

    with path.open("rb") as stream:
        content = stream.read(16385)
    if len(content) > 16384:
        raise ValueError("Controller manifest exceeds supported size; file preserved")
    result = strict_json(content.decode("utf-8"), 16384)
    if not isinstance(result, dict) or result.get("script") != SCRIPT:
        raise ValueError("Unrecognized controller manifest; file preserved")
    return result


def inspect_controller(hardware_root=None):
    """Read only; no folder creation, script reload or MIDI input."""
    _, _, script, manifest = controller_paths(hardware_root)
    result = {"path": str(script), "exists": script.is_file(), "status": "missing",
              "matches_bundled_source": False, "ownership_verified": False}
    if script.is_file():
        actual = sha256(script.read_bytes())
        result.update(sha256=actual, matches_bundled_source=actual == sha256(controller_source()),
                      status="unmanaged")
        if manifest.is_file():
            try:
                recorded = load_manifest(manifest)
                result["ownership_verified"] = recorded.get("sha256") == actual
                result["status"] = ("ok" if result["ownership_verified"]
                                    and result["matches_bundled_source"] else "modified_or_old")
            except (ValueError, OSError) as exc:
                result.update(status="invalid_manifest", error=str(exc))
    return result


def install(hardware_root=None, force=False):
    root, target, script, manifest_path = controller_paths(hardware_root)
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(str(root / ".fl-mcp-install.lock"), timeout=1):
        target.mkdir(exist_ok=True)
        source = controller_source()
        manifest = load_manifest(manifest_path) if manifest_path.exists() else None
        previous = script.read_bytes() if script.exists() else None
        if previous == source and manifest and manifest.get("sha256") == sha256(source):
            return {"installed": str(script), "sha256": sha256(source), "changed": False}
        backup = None
        if previous is not None and previous != source:
            if not force:
                raise ValueError("Existing controller differs; use --force to back up and replace")
            backup = script.with_name(
                script.name + "." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                + ".bak")
            # Exclusive backup, flushed before any replacement.
            import os

            with backup.open("xb") as stream:
                stream.write(previous)
                stream.flush()
                os.fsync(stream.fileno())
        if previous != source:
            atomic_write(script, source)
        manifest = {"version": __version__, "script": SCRIPT, "sha256": sha256(source),
                    "installed_at": datetime.now(timezone.utc).isoformat()}
        atomic_write(manifest_path, json.dumps(manifest, indent=2))
        return {"installed": str(script), "sha256": manifest["sha256"], "changed": True,
                "backup": str(backup) if backup else None,
                "previous_sha256": sha256(previous) if previous is not None else None,
                "next": "Select FL MCP Phase A on a dedicated FL MIDI input; map response output."}


def uninstall(hardware_root=None):
    root, target, script, manifest_path = controller_paths(hardware_root)
    with FileLock(str(root / ".fl-mcp-install.lock"), timeout=1):
        manifest = load_manifest(manifest_path)
        if sha256(script.read_bytes()) != manifest.get("sha256"):
            raise ValueError("Installed script was modified; preserve it and remove manually")
        script.unlink()
        manifest_path.unlink()
        if not any(target.iterdir()):
            target.rmdir()
        return {"removed": str(script), "note": "Backups and unrelated files are preserved."}
