"""Owned artifact file-dialog workflow; durable intent, explicit submit, never replay."""

import hashlib
import json
import logging
import os
import re
import time
import uuid

from filelock import FileLock

from .desktop_driver import DesktopError, file_dialog, local_path, one
from .piano import strict_json
from .storage import atomic_write
from .wav_validation import file_fingerprint

LOG = logging.getLogger(__name__)
ACTIONS = frozenset(("save_project", "open_project", "export_wav"))


class DesktopWorkflow:
    def __init__(self, driver, artifacts, client, now=None):
        self.driver, self.artifacts, self.client = driver, artifacts, client
        self.now = now or time.time
        self.root = local_path(driver.root / "operations", directory=True)
        self.lock = FileLock(str(local_path(driver.root / ".workflow.lock")), timeout=1)

    def _path(self, name):
        return local_path(self.root / name)

    def _read(self, name):
        with self._path(name).open("rb") as stream:
            raw = stream.read(65537)
        return strict_json(raw.decode("utf-8"), 65536)

    def _store(self, value):
        atomic_write(self._path(value["operation_id"] + ".json"), json.dumps(value, indent=2))
        LOG.info("desktop operation=%s phase=%s", value["operation_id"], value["phase"])

    def _pending(self):
        try:
            value = self._read("active.json")
            if (
                not isinstance(value, dict)
                or set(value) != {"operation_id"}
                or not isinstance(value["operation_id"], str)
                or not re.fullmatch("[0-9a-f]{32}", value["operation_id"])
            ):
                raise ValueError("Malformed active UI marker; preserve and inspect")
            return value
        except FileNotFoundError:
            return None

    def _load(self, operation_id):
        if not isinstance(operation_id, str) or not re.fullmatch("[0-9a-f]{32}", operation_id):
            raise ValueError("Invalid desktop operation ID")
        value = self._read(operation_id + ".json")
        if value.get("operation_id") != operation_id:
            raise ValueError("Desktop journal identity mismatch")
        return value

    def _activate(self, operation):
        self._store(operation)
        with self._path("active.json").open("xb") as stream:
            stream.write(json.dumps({"operation_id": operation["operation_id"]}).encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())

    def _release(self, operation):
        if self._pending() != {"operation_id": operation["operation_id"]}:
            raise ValueError("Desktop active marker changed; inspect local journal")
        self._path("active.json").unlink()

    def _native(self):
        state = self.client.request("state")
        if (
            state.get("backend") == "simulation"
            or state.get("playing") is not False
            or state.get("recording") is not False
        ):
            raise DesktopError("desktop_native_guard", "Real FL must be stopped with Record off")
        return state

    @staticmethod
    def _identity(window):
        return {key: window[key] for key in ("id", "pid", "process_instance", "title")}

    def _context(self, expected_main_title, action):
        windows = self.driver.windows()
        main = one((w for w in windows if w.get("title") == expected_main_title), "FL main window")
        title = "Open" if action == "open_project" else "Save As"
        dialog = one(
            (
                w
                for w in windows
                if w.get("title") == title
                and w["pid"] == main["pid"]
                and w["process_instance"] == main["process_instance"]
            ),
            "owned FL file dialog",
        )
        if any(
            w.get("minimized") or w.get("accessible") is not True or w.get("visible") is not True
            for w in (main, dialog)
        ):
            raise DesktopError("desktop_hidden", "FL main/dialog must be visible and accessible")
        snapshot = self.driver.snapshot(dialog["id"])
        controls = file_dialog(snapshot, action)
        return self._identity(main), self._identity(dialog), controls

    def _job(self, action, job_id):
        if action == "open_project":
            current = self.client.request("read_arrangement")["state"]
            if current.get("changed_flag") != 0:
                raise DesktopError(
                    "desktop_unsaved", "Save the current project before opening another copy"
                )
        kind = "render" if action == "export_wav" else "project_copy"
        job = self.artifacts.load(job_id, kind)
        expected_phase = "collected" if action == "open_project" else "prepared"
        if job["phase"] != expected_phase:
            raise ValueError("Artifact job is not in the required phase")
        path = local_path(
            self.artifacts.path(job_id, "render.wav" if kind == "render" else "project.flp")
        )
        if action == "open_project":
            if file_fingerprint(path) != job["result"]["file"]:
                raise ValueError("Collected project copy changed")
        elif path.exists():
            raise ValueError("Destination exists; never overwrite through desktop automation")
        if action == "export_wav":
            project = self.artifacts.load(job["project_job_id"], "project_copy")
            if (
                file_fingerprint(self.artifacts.path(project["job_id"], "project.flp"))
                != project["result"]["file"]
            ):
                raise ValueError("Render source copy changed")
        manifest = self.artifacts.path(job_id, "job.json")
        return path, hashlib.sha256(manifest.read_bytes()).hexdigest()

    @staticmethod
    def _text(value, label):
        if (
            not isinstance(value, str)
            or not 1 <= len(value.strip()) <= 400
            or any(ord(c) < 32 for c in value)
        ):
            raise ValueError(label + " requires explicit printable operator text")

    def status(self):
        with self.lock:
            pending = self._pending()
            return {
                **self.driver.status(),
                "active": self._load(pending["operation_id"]) if pending else None,
                "actions": sorted(ACTIONS),
                "artifact_root": str(self.artifacts.root),
                "evidence_root": str(self.driver.root),
                "opens_dialog_automatically": False,
                "render_settings_machine_verified": False,
                "automatic_retry": False,
            }

    def observe(self, expected_main_title):
        self._text(expected_main_title, "expected_main_title")
        with self.lock:
            self.driver.status()
            windows = self.driver.windows()
            main = one(
                (w for w in windows if w.get("title") == expected_main_title), "FL main window"
            )
            result = {
                "main": self._identity(main),
                "dialogs": [],
                "source_identity_machine_verified": False,
            }
            for window in windows:
                if (
                    window["pid"] != main["pid"]
                    or window["process_instance"] != main["process_instance"]
                ):
                    continue
                snapshot = self.driver.snapshot(window["id"])
                item = {
                    "window": self._identity(window),
                    "ref_count": snapshot.get("ref_count"),
                    "supported_actions": [],
                }
                for action in sorted(ACTIONS):
                    try:
                        controls = file_dialog(snapshot, action)
                    except DesktopError:
                        continue
                    item["supported_actions"].append(action)
                    item.update(
                        filename=controls["field"].get("value"), file_type=controls["file_type"]
                    )
                result["dialogs"].append(item)
            return result

    def operation_status(self, operation_id):
        """Observe one local journal entry without touching the desktop or MIDI."""
        with self.lock:
            try:
                operation = self._load(operation_id)
            except FileNotFoundError:
                operation = None
            active = self._pending()
            return operation, active == {"operation_id": operation_id}

    def stage(self, action, job_id, expected_main_title, operator_note):
        return self.stage_owned(action, job_id, expected_main_title, operator_note)

    def stage_owned(
        self, action, job_id, expected_main_title, operator_note, *,
        operation_id=None, expected_main=None,
    ):
        if not isinstance(action, str) or action not in ACTIONS:
            raise ValueError("Unsupported owned file-dialog action")
        self._text(expected_main_title, "expected_main_title")
        self._text(operator_note, "operator_note")
        with self.lock:
            if self._pending():
                raise DesktopError(
                    "needs_review", "Finish or explicitly review the active UI operation"
                )
            if len(list(self.root.glob("*.json"))) >= 128:
                raise ValueError("Desktop operation limit reached; use a new configured state root")
            self.driver.status()
            state = self._native()
            path, digest = self._job(action, job_id)
            main, dialog, controls = self._context(expected_main_title, action)
            if expected_main is not None and main != expected_main:
                raise DesktopError("desktop_conflict", "FL window changed before staging")
            if operation_id is not None:
                try:
                    self._load(operation_id)
                except FileNotFoundError:
                    pass
                else:
                    raise DesktopError("desktop_conflict", "Operation ID already exists")
            operation = {
                "operation_id": operation_id or uuid.uuid4().hex,
                "action": action,
                "job_id": job_id,
                "destination": str(path),
                "job_sha256": digest,
                "main": main,
                "dialog": dialog,
                "created_at": self.now(),
                "expires_at": self.now() + 300,
                "operator_note": operator_note,
                "source_identity_machine_verified": False,
                "native_before": state,
                "phase": "stage_pending",
                "automatic_retry": False,
            }
            self._activate(operation)
            try:
                operation["stage_delivery"] = self.driver.act(
                    "set-value", controls["field"]["ref_id"], str(path)
                )
                self._native()
                after_main, after_dialog, observed = self._context(expected_main_title, action)
                if (
                    after_main != main
                    or after_dialog != dialog
                    or observed["field"].get("value") != str(path)
                ):
                    raise DesktopError(
                        "desktop_readback", "Dialog identity or filename readback differs"
                    )
                operation.update(phase="staged", filename_readback_verified=True)
                self._store(operation)
                return operation
            except Exception as exc:
                self._failed(operation, exc)
                raise

    def _failed(self, operation, exc):
        envelope = getattr(exc, "envelope", None)
        disposition = (envelope or {}).get("error", {}).get("disposition", {})
        operation.update(
            phase="needs_review",
            error={"code": getattr(exc, "code", "local_io_error"), "message": str(exc)},
        )
        if envelope:
            operation["failure_disposition"] = disposition
        self._store(operation)

    def submit(self, operation_id):
        with self.lock:
            operation = self._load(operation_id)
            if self._pending() != {"operation_id": operation_id} or operation["phase"] != "staged":
                raise DesktopError("needs_review", "Operation is not a staged, unsubmitted intent")
            if self.now() > operation["expires_at"]:
                raise DesktopError(
                    "desktop_expired", "UI intent expired; observe/review, never replay"
                )
            self.driver.status()
            self._native()
            path, digest = self._job(operation["action"], operation["job_id"])
            if str(path) != operation["destination"] or digest != operation["job_sha256"]:
                raise DesktopError(
                    "desktop_job_changed", "Artifact job changed after filename staging"
                )
            main, dialog, controls = self._context(operation["main"]["title"], operation["action"])
            if (
                main != operation["main"]
                or dialog != operation["dialog"]
                or controls["field"].get("value") != str(path)
            ):
                raise DesktopError(
                    "desktop_conflict", "Fresh window/process/type/filename no longer matches"
                )
            operation["phase"] = "submit_pending"
            self._store(operation)
            try:
                operation["submit_delivery"] = self.driver.act(
                    "click", controls["button"]["ref_id"]
                )
                self._store(operation)
                self._verify(operation, path)
                self._store(operation)
                self._release(operation)
                return operation
            except Exception as exc:
                self._failed(operation, exc)
                raise

    def _verify(self, operation, path):
        deadline = time.monotonic() + 5
        windows = []
        while time.monotonic() < deadline:
            windows = self.driver.windows()
            if not any(w["id"] == operation["dialog"]["id"] for w in windows):
                break
            time.sleep(0.05)  # Bounded re-observation, never another UI dispatch.
        else:
            raise DesktopError(
                "desktop_dialog_pending", "Dialog persists; inspect, do not submit again"
            )
        candidates = [
            w
            for w in windows
            if w["id"] == operation["main"]["id"]
            and w["pid"] == operation["main"]["pid"]
            and w["process_instance"] == operation["main"]["process_instance"]
        ]
        main = one(candidates, "same FL process/main window after dispatch")
        operation.update(
            native_after=self._native(),
            main_after=self._identity(main),
            dialog_closed_verified=True,
            content_verified=False,
            source_identity_machine_verified=False,
        )
        if operation["action"] == "export_wav":
            operation.update(
                phase="handoff_required",
                render_started_by_backend=False,
                render_settings_machine_verified=False,
                next="Visually verify render settings and Start; then collect via artifact tools.",
            )
        elif operation["action"] == "save_project":
            if main["title"] != path.name + " - FL Studio 2026":
                raise DesktopError("desktop_title", "Saved-copy window title has not been observed")
            operation.update(
                phase="file_collected",
                result=self.artifacts.collect_project_copy(operation["job_id"]),
            )
        else:
            if main["title"] != path.name + " - FL Studio 2026":
                raise DesktopError(
                    "desktop_title", "Opened-copy title differs; possible save-changes prompt"
                )
            job = self.artifacts.load(operation["job_id"], "project_copy")
            if file_fingerprint(path) != job["result"]["file"]:
                raise DesktopError("desktop_source_changed", "Opened copy changed on disk")
            # A dialog disappearing alone does not prove that project loading ended.
            # A fresh arrangement read supplies bounded host evidence, not file identity.
            operation.update(
                phase="reopened_observed",
                arrangement=self.client.request("read_arrangement"),
                file=job["result"]["file"],
                next="Verify musical content independently.",
            )

    def review(self, operation_id, operator_note):
        self._text(operator_note, "operator_note")
        with self.lock:
            operation = self._load(operation_id)
            if self._pending() != {"operation_id": operation_id}:
                raise DesktopError("desktop_conflict", "No matching active UI operation")
            state = self._native()
            windows = self.driver.windows()
            previous_phase = operation["phase"]
            operation.update(
                phase="reviewed_no_replay",
                review={
                    "note": operator_note,
                    "at": self.now(),
                    "state": state,
                    "windows": [self._identity(w) for w in windows],
                    "outcome_proven": False,
                    "replayed": False,
                    "previous_phase": previous_phase,
                },
            )
            self._store(operation)
            self._release(operation)
            return operation
