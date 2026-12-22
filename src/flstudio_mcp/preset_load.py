"""Prepare and verify supervised plugin loads. Only the operator performs input in FL."""

import json
import logging
import re
import time
import uuid
from pathlib import Path

from filelock import FileLock

from .controller import BridgeError
from .desktop_driver import local_path, one
from .piano import strict_json
from .plugin_catalog import normalized
from .storage import atomic_write
from .wav_validation import file_fingerprint

LOG = logging.getLogger(__name__)
OPEN_PHASES = {"awaiting_ui", "needs_review"}
IDENTITY_FIELDS = ("project_title", "ppq", "ticks_per_bar")
PLUGIN_FIELDS = ("valid", "name", "user_name", "parameter_count", "native_id")
JOURNAL_LIMIT = 262144


class PresetLoad:
    def __init__(self, root, catalog, desktop):
        self.root = local_path(root, directory=True)
        self.catalog = catalog
        self.desktop = desktop
        self.artifacts = desktop.artifacts
        self.client = desktop.client
        self.lock = FileLock(str(local_path(self.root / ".preset-load.lock")), timeout=1)
        self.context = {"catalog": str(catalog.root), "artifacts": str(self.artifacts.root)}

    def _read(self, path):
        with local_path(path).open("rb") as stream:
            return strict_json(stream.read(JOURNAL_LIMIT + 1).decode("utf-8"), JOURNAL_LIMIT)

    def _load(self, load_id):
        if not isinstance(load_id, str) or not re.fullmatch(r"[0-9a-f]{32}", load_id):
            raise ValueError("Invalid preset load ID")
        entry = self._read(self.root / (load_id + ".json"))
        if entry["load_id"] != load_id or entry["context"] != self.context:
            raise ValueError("Preset load journal does not match this configuration")
        return entry

    def _active(self):
        try:
            pointer = self._read(self.root / "active.json")
        except FileNotFoundError:
            return None
        entry = self._load(pointer["load_id"])
        return entry if entry["phase"] in OPEN_PHASES else None

    def _store(self, entry):
        content = json.dumps(entry, indent=2, allow_nan=False)
        if len(content) > JOURNAL_LIMIT:
            raise ValueError("Preset load journal exceeds supported size")
        atomic_write(local_path(self.root / (entry["load_id"] + ".json")), content)
        LOG.info("preset_load id=%s phase=%s", entry["load_id"], entry["phase"])

    def _main(self, title):
        windows = self.desktop.driver.windows()
        window = one((w for w in windows if w["title"] == title), "FL project copy window")
        if not window["visible"] or not window["accessible"] or window["minimized"]:
            raise ValueError("FL project copy must be visible and accessible")
        return {key: window[key] for key in ("title", "id", "pid", "process_instance")}

    def _project(self, project_job_id):
        job = self.artifacts.load(project_job_id, "project_copy", allow_expired=True)
        if job["phase"] != "collected":
            raise ValueError("Collect the saved project copy before loading a preset")
        path = self.artifacts.path(project_job_id, "project.flp")
        if file_fingerprint(path) != job["result"]["file"]:
            raise ValueError("Saved project copy changed since collection")
        if self.desktop.status()["active"] is not None:
            raise ValueError("Inspect the active I3 file dialog operation before loading a preset")
        window = self._main(path.name + " - FL Studio 2026")
        state = self.artifacts.snapshot()["state"]
        return {
            "job_id": project_job_id, "path": str(path), "file": job["result"]["file"],
            "window": window, "arrangement": {key: state[key] for key in IDENTITY_FIELDS},
        }

    def _channels(self):
        rows, start, total = [], 0, None
        while True:
            page = self.client.request("list_channels", {"start": start, "limit": 16})
            if total not in (None, page["total"]) or page["total"] > 1024:
                raise ValueError("Channel inventory changed or exceeded the supported size")
            total = page["total"]
            for row in page["items"]:
                if row["index"] != len(rows):
                    raise ValueError("Unexpected index in the global channel inventory")
                rows.append({key: row[key] for key in ("index", "name", "target_mixer_index")})
            if page["next_start"] is None and len(rows) == total:
                return rows
            if not start < len(rows) < total or page["next_start"] != len(rows):
                raise ValueError("Channel inventory pagination changed")
            start = len(rows)

    def _plugin(self, scope, index, slot):
        return self.client.request("read_plugin", {"scope": scope, "index": index, "slot": slot})

    def _rack(self, index):
        states = [self._plugin("mixer", index, slot)["state"] for slot in range(10)]
        if len({(s["target_name"], s["target_count"]) for s in states}) != 1:
            raise ValueError("Mixer track changed while reading the rack")
        return {
            "track_name": states[0]["target_name"], "track_count": states[0]["target_count"],
            "slots": [{key: row[key] for key in PLUGIN_FIELDS if key in row} for row in states],
        }

    def _preset(self, relative_path):
        item = self.catalog.lookup(relative_path)
        path = local_path(Path(item["preset_path"]))
        return {
            **item, "file": file_fingerprint(path, maximum=128 * 1024 * 1024),
            "expected_plugin_name": item["plugin_name"] or item["name"],
        }

    def prepare(self, project_job_id, relative_path, operator_note, mixer_index=None, slot=None):
        self.desktop._text(operator_note, "operator_note")
        with self.lock:
            if self._active():
                raise ValueError("Verify or abandon the active preset load first")
            preset = self._preset(relative_path)
            project = self._project(project_job_id)
            if preset["kind"] == "generator":
                if mixer_index is not None or slot is not None:
                    raise ValueError("Generators append a new channel; omit Mixer index and slot")
                before = self._channels()
                target = {"scope": "channel", "index": len(before), "slot": -1}
            else:
                if type(mixer_index) is not int or mixer_index < 0 or type(slot) is not int:
                    raise ValueError("Effects require a Mixer index and a slot from 0 through 9")
                if not 0 <= slot <= 9:
                    raise ValueError("Mixer slot must be 0 through 9 (UI Slot 1 through 10)")
                before = self._rack(mixer_index)
                if before["slots"][slot]["valid"] is not False:
                    raise ValueError("Target Mixer slot already contains a readable plugin")
                target = {"scope": "mixer", "index": mixer_index, "slot": slot,
                          "track_name": before["track_name"], "ui_slot": slot + 1}
            if self._main(project["window"]["title"]) != project["window"]:
                raise ValueError("FL project window changed during preparation")
            entry = {
                "load_id": uuid.uuid4().hex, "context": self.context, "phase": "awaiting_ui",
                "created_at": time.time(), "project": project, "preset": preset,
                "target": target, "before": before, "operator_note": operator_note,
                "plugin_metadata_verified": False, "preset_state_verified": False,
                "project_path_machine_verified": False,
            }
            self._store(entry)
            atomic_write(local_path(self.root / "active.json"), json.dumps({
                "load_id": entry["load_id"],
            }))
            return entry

    def status(self, load_id=None):
        with self.lock:
            return self._load(load_id) if load_id is not None else {"active": self._active()}

    def _observe_load(self, entry):
        target, before = entry["target"], entry["before"]
        scope, index, slot = target["scope"], target["index"], target["slot"]
        if scope == "channel":
            observed = self._channels()
            if len(observed) != index + 1 or observed[:index] != before:
                return None, "Expected exactly one appended channel with existing channels matching"
        else:
            observed = self._rack(index)
            for key in ("track_name", "track_count"):
                if before[key] != observed[key]:
                    return None, "Mixer track changed since preparation"
            for position, state in enumerate(observed["slots"]):
                if position != slot and state != before["slots"][position]:
                    return None, "Another Mixer slot changed since preparation"
        state = self._plugin(scope, index, slot)["state"]
        if scope == "channel" and (
            state["target_count"] != len(observed)
            or state["target_name"] != observed[index]["name"] or self._channels() != observed
        ):
            return state, "Channel inventory changed during verification"
        if scope == "mixer" and observed["slots"][slot] != {
            key: state[key] for key in PLUGIN_FIELDS if key in state
        }:
            return state, "Mixer slot changed during verification"
        if scope == "mixer" and (state["target_name"], state["target_count"]) != (
            observed["track_name"], observed["track_count"],
        ):
            return state, "Mixer track changed during verification"
        if state["valid"] is not True:
            return state, "Expected destination is empty or plugin metadata is unavailable"
        if normalized(state["name"]) != normalized(entry["preset"]["expected_plugin_name"]):
            return state, "Loaded plugin name differs from the catalog name"
        return state, None

    def verify(self, load_id, operator_note):
        self.desktop._text(operator_note, "operator_note")
        with self.lock:
            entry = self._load(load_id)
            if entry["phase"] not in OPEN_PHASES:
                return entry
            try:
                project = self._project(entry["project"]["job_id"])
                if project != entry["project"]:
                    raise ValueError("FL project context changed since preparation")
                if self._preset(entry["preset"]["relative_path"]) != entry["preset"]:
                    raise ValueError("Preset catalog entry or file changed since preparation")
                state, reason = self._observe_load(entry)
                if self._main(project["window"]["title"]) != project["window"]:
                    raise ValueError("FL project window changed during verification")
            except (BridgeError, OSError, ValueError) as exc:
                state, reason = None, str(exc)
            entry.update(phase="needs_review" if reason else "verified",
                         plugin_metadata_verified=reason is None,
                         observation={"plugin": state, "reason": reason, "at": time.time(),
                                      "operator_note": operator_note})
            self._store(entry)
            return entry

    def abandon(self, load_id, operator_note):
        self.desktop._text(operator_note, "operator_note")
        with self.lock:
            entry = self._load(load_id)
            if entry["phase"] not in OPEN_PHASES:
                raise ValueError("Preset load is already closed")
            entry.update(phase="abandoned", abandoned_at=time.time(), review_note=operator_note)
            self._store(entry)
            return entry
