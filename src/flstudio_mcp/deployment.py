"""Operator-only configuration maintenance. Never edits FL preferences or dispatches MIDI."""

import copy
import hashlib
import json
import os
import uuid
from pathlib import Path

from filelock import FileLock

from .storage import atomic_write

SERVER = "flstudio-phase-a"
MAX_CONFIG_BYTES = 1024 * 1024


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_path(path):
    path = Path(path).expanduser().absolute()
    if path.resolve() != path or path.is_symlink():
        raise ValueError("Configuration path redirected; file preserved")
    return path


def read_config(path):
    from .piano import strict_json

    path = checked_path(path)
    with path.open("rb") as stream:
        raw = stream.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ValueError("Configuration exceeds 1 MiB; file preserved")
    value = strict_json(raw.decode("utf-8-sig"), MAX_CONFIG_BYTES)
    if not isinstance(value, dict) or not isinstance(value.get("mcpServers"), dict):
        raise ValueError("Configuration requires an mcpServers object; file preserved")
    return value, raw


def entry_environment(path):
    value, _ = read_config(path)
    entry = value["mcpServers"].get(SERVER)
    if not isinstance(entry, dict) or not isinstance(entry.get("env", {}), dict):
        raise ValueError("Missing or invalid flstudio-phase-a entry")
    env = entry.get("env", {})
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in env.items()):
        raise ValueError("Configuration env must contain string keys and values")
    return dict(env)


def merge_config(path, proposed):
    """Update only this package's entry; retain unrelated servers/options/custom env."""
    path = checked_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(path) + ".lock", timeout=1):
        original, raw = read_config(path) if path.exists() else ({"mcpServers": {}}, None)
        previous = original["mcpServers"].get(SERVER, {})
        if not isinstance(previous, dict) or not isinstance(previous.get("env", {}), dict):
            raise ValueError("Existing server entry invalid; configuration preserved")
        # A matching key alone is not permission to overwrite another program's launch command.
        if previous and (not isinstance(previous.get("args"), list)
                         or previous["args"][:3] != ["-m", "flstudio_mcp", "serve"]):
            raise ValueError("Existing entry is not the managed module command; file preserved")
        entry = copy.deepcopy(previous)
        entry.update(command=proposed["command"], args=previous.get("args", proposed["args"]))
        entry["env"] = {**previous.get("env", {}), **proposed["env"]}
        merged = copy.deepcopy(original)
        merged["mcpServers"][SERVER] = entry
        if merged == original:
            return {"path": str(path), "changed": False, "sha256": fingerprint(raw),
                    "backup": None}
        content = json.dumps(merged, indent=2, ensure_ascii=True, allow_nan=False)
        if len(content) > MAX_CONFIG_BYTES:
            raise ValueError("Merged configuration exceeds 1 MiB; file preserved")
        backup = None
        if raw is not None:
            backup = path.with_name(path.name + "." + uuid.uuid4().hex + ".bak")
            with backup.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        atomic_write(path, content)
        return {"path": str(path), "changed": True, "sha256": fingerprint(path.read_bytes()),
                "backup": str(backup) if backup else None,
                "backup_sha256": fingerprint(raw) if raw is not None else None}


def restore_config(path, backup, expected_current_sha256, expected_backup_sha256):
    """Explicit guarded rollback; refuses an intervening edit or unrelated backup path."""
    path, backup = checked_path(path), checked_path(backup)
    if (backup.parent != path.parent or not backup.name.startswith(path.name + ".")
            or not backup.name.endswith(".bak")):
        raise ValueError("Backup must be this configuration's sibling backup")
    with FileLock(str(path) + ".lock", timeout=1):
        _, current = read_config(path)
        _, previous = read_config(backup)
        if (fingerprint(current) != expected_current_sha256
                or fingerprint(previous) != expected_backup_sha256):
            raise ValueError("Configuration/backup changed; rollback refused, files preserved")
        # Preserve the current revision as well, so rollback can itself be reversed.
        result = path.with_name(path.name + "." + uuid.uuid4().hex + ".bak")
        with result.open("xb") as stream:
            stream.write(current)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_write(path, previous)
        return {"restored": str(path), "sha256": fingerprint(path.read_bytes()),
                "previous_revision_backup": str(result), "backup_sha256": fingerprint(current)}


def remove_client(path):
    path = checked_path(path)
    with FileLock(str(path) + ".lock", timeout=1):
        document, raw = read_config(path)
        entry = document["mcpServers"].get(SERVER)
        if entry is None:
            return {"changed": False, "path": str(path)}
        if (not isinstance(entry, dict) or not isinstance(entry.get("args"), list)
                or entry["args"][:3] != ["-m", "flstudio_mcp", "serve"]):
            raise ValueError("Entry is not the managed module command; configuration preserved")
        backup = path.with_name(path.name + "." + uuid.uuid4().hex + ".bak")
        with backup.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        del document["mcpServers"][SERVER]
        atomic_write(path, json.dumps(document, indent=2, ensure_ascii=True, allow_nan=False))
        return {"changed": True, "path": str(path), "backup": str(backup),
                "backup_sha256": fingerprint(raw), "sha256": fingerprint(path.read_bytes())}
