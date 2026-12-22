"""Checkpoint a supervised Save As, reopen and whole-song WAV delivery."""

import json
import logging
import re
import uuid
from typing import Literal

from filelock import FileLock

from .desktop_driver import local_path, one
from .piano import strict_json
from .storage import atomic_write
from .wav_validation import file_fingerprint

LOG = logging.getLogger(__name__)
DeliveryAction = Literal[
    "stage", "submit", "prepare_render", "collect_render", "recover", "abandon"
]
STEPS = {
    "save_project": ("file_collected", "open_project", "ready"),
    "open_project": ("reopened_observed", "export_wav", "prepare_render"),
    "export_wav": ("handoff_required", "export_wav", "render_handoff"),
}
NEXT = {
    "ready": ["stage", "abandon"],
    "staged": ["submit", "abandon"],
    "pending": ["recover", "abandon"],
    "prepare_render": ["prepare_render", "abandon"],
    "render_handoff": ["collect_render", "abandon"],
    "render_review": ["abandon"],
    "complete": [],
    "abandoned": [],
}
SONG_FIELDS = (
    "project_title", "mode", "ppq", "ticks_per_bar", "song_length_ticks", "song_length_ms",
    "selection_start_raw", "selection_end_raw",
)


class DeliveryWorkflow:
    def __init__(self, root, desktop):
        self.root = local_path(root, directory=True)
        self.desktop = desktop
        self.artifacts = desktop.artifacts
        self.lock = FileLock(str(local_path(self.root / ".delivery.lock")), timeout=1)
        self.context = {
            "desktop_root": str(desktop.driver.root), "artifact_root": str(self.artifacts.root),
        }

    def _path(self, run_id):
        if not isinstance(run_id, str) or not re.fullmatch("[0-9a-f]{32}", run_id):
            raise ValueError("Invalid delivery run ID")
        return local_path(self.root / (run_id + ".json"))

    def _load(self, run_id):
        with self._path(run_id).open("rb") as stream:
            run = strict_json(stream.read(131073).decode("utf-8"), 131072)
        if run["schema"] != 1 or run["run_id"] != run_id or run["context"] != self.context:
            raise ValueError("Delivery journal belongs to a different workflow configuration")
        return run

    def _store(self, run, action, note):
        run["revision"] += 1
        run["history"].append({
            "revision": run["revision"], "action": action, "step": run["step"],
            "phase": run["phase"], "at": self.desktop.now(), "operator_note": note,
        })
        data = json.dumps(run, allow_nan=False, indent=2)
        if len(data) > 131072:
            raise ValueError("Delivery journal exceeds supported size")
        atomic_write(self._path(run["run_id"]), data)
        LOG.info(
            "delivery run=%s revision=%s phase=%s", run["run_id"], run["revision"], run["phase"]
        )

    def _observe(self, title, expected_main=None):
        self.desktop.driver.status()
        main = one(
            (w for w in self.desktop.driver.windows() if w["title"] == title), "FL main window"
        )
        if (
            main.get("visible") is not True or main.get("accessible") is not True
            or main.get("minimized")
        ):
            raise ValueError("FL main window must be visible and accessible")
        identity = {key: main[key] for key in ("title", "id", "pid", "process_instance")}
        if expected_main is not None and identity != expected_main:
            raise ValueError("FL window/process changed since the checkpoint")
        snapshot = self.artifacts.snapshot()
        state = snapshot["state"]
        if state["playing"] is not False or state["recording"] is not False:
            raise ValueError("Delivery needs stopped FL and Record off")
        if state["changed_flag"] != 0:
            raise ValueError("Delivery needs a saved project without unsaved changes")
        if state["mode"] != 1 or not 0 < state["song_length_ms"] <= 600000:
            raise ValueError("Delivery needs a nonempty Song of at most 600 seconds")
        if (
            state["selection_start_raw"] >= 0
            and state["selection_end_raw"] > state["selection_start_raw"]
        ):
            raise ValueError("Clear the timeline selection for whole-song delivery")
        return identity, snapshot

    @staticmethod
    def _song(snapshot):
        return {key: snapshot["state"][key] for key in SONG_FIELDS}

    def _verify_song(self, run, snapshot):
        if self._song(snapshot) != run["song"]:
            raise ValueError("Native arrangement metadata changed since delivery began")

    def _verify_copy(self, run, result=None):
        if result is None:
            result = run.get("project_copy")
        if result is None:
            return
        job_id = run["project_job"]["job_id"]
        path = self.artifacts.path(job_id, "project.flp")
        job = self.artifacts.load(job_id, "project_copy")
        if (
            job["phase"] != "collected" or job["result"] != result
            or result["path"] != str(path) or file_fingerprint(path) != result["file"]
        ):
            raise ValueError("Verified project copy changed since the checkpoint")

    def _check(self, run, main=None):
        main = main or run["main"]
        _, snapshot = self._observe(main["title"], main)
        self._verify_song(run, snapshot)
        self._verify_copy(run)
        return snapshot

    def _view(self, run):
        view = {
            **run, "next_actions": NEXT[run["phase"]], "machine_project_identity_verified": False,
        }
        if run.get("operation_id"):
            operation, active = self.desktop.operation_status(run["operation_id"])
            view["desktop_checkpoint"] = {
                "operation_id": run["operation_id"],
                "phase": operation["phase"] if operation else None,
                "active": active,
            }
        return view

    def start(self, label, expected_main_title, operator_note):
        self.desktop._text(expected_main_title, "expected_main_title")
        self.desktop._text(operator_note, "operator_note")
        with self.lock:
            main, snapshot = self._observe(expected_main_title)
            project = self.artifacts.prepare_project_copy(label)
            if self._song(project["snapshot"]) != self._song(snapshot):
                raise ValueError("Arrangement changed while preparing the copy")
            if project["snapshot"]["state"]["changed_flag"] != 0:
                raise ValueError("Project became unsaved while preparing the copy")
            run = {
                "schema": 1, "run_id": uuid.uuid4().hex, "revision": 0, "context": self.context,
                "phase": "ready", "step": "save_project", "main": main,
                "song": self._song(snapshot),
                "project_job": project, "history": [], "operations": {},
            }
            self._store(run, "start", operator_note)
            return self._view(run)

    def status(self, run_id):
        """Read persisted state, including an outstanding I3 operation, without FL or MIDI."""
        with self.lock:
            return self._view(self._load(run_id))

    def _job_id(self, run):
        key = "render_job" if run["step"] == "export_wav" else "project_job"
        return run[key]["job_id"]

    def _finish_ui(self, run, operation):
        expected, next_step, next_phase = STEPS[run["step"]]
        if operation["phase"] != expected or not operation["dialog_closed_verified"]:
            raise ValueError("I3 has not independently verified the dialog outcome")
        self._check(run, operation["main_after"])
        if run["step"] == "save_project":
            self._verify_copy(run, operation["result"])
            run["project_copy"] = operation["result"]
        elif run["step"] == "open_project":
            self._verify_song(run, operation["arrangement"])
            if operation["file"] != run["project_copy"]["file"]:
                raise ValueError("Reopened copy fingerprint differs from the stored copy")
            run["reopen_observation"] = operation["arrangement"]
        run["operations"][run["step"]] = operation["operation_id"]
        run.update(main=operation["main_after"], step=next_step, phase=next_phase)
        run.pop("operation_id")
        run.pop("pending_action")

    def _recover(self, run):
        operation, active = self.desktop.operation_status(run["operation_id"])
        if operation is None:
            if active or run["pending_action"] != "stage":
                raise ValueError("Missing I3 journal for pending operation. Inspect and abandon.")
            self._check(run)
            run.pop("operation_id")
            run.update(phase="ready")
        elif operation["job_id"] != self._job_id(run) or operation["action"] != run["step"]:
            raise ValueError("I3 journal does not match the delivery checkpoint")
        elif operation["phase"] == "staged" and active:
            self._check(run)
            run.update(phase="staged")  # Submit will independently re-check the current dialog.
        elif operation["phase"] == STEPS[run["step"]][0] and not active:
            self._finish_ui(run, operation)
            return
        else:
            raise ValueError(
                "I3 outcome needs review. Inspect the dialog and artifacts, then use I3 review "
                "if active and abandon this run. Recovery never repeats a dispatch."
            )
        run.pop("pending_action")

    def step(self, run_id, expected_revision, action: DeliveryAction, operator_note):
        self.desktop._text(operator_note, "operator_note")
        with self.lock:
            run = self._load(run_id)
            if type(expected_revision) is not int or expected_revision != run["revision"]:
                raise ValueError("Delivery revision changed. Refresh status before proceeding.")
            if action not in NEXT[run["phase"]]:
                raise ValueError("Action is unavailable at this delivery checkpoint")
            if action == "abandon":
                run["phase"] = "abandoned"
            elif action == "recover":
                self._recover(run)
            else:
                self._advance(run, action, operator_note)
            self._store(run, action, operator_note)
            return self._view(run)

    def _advance(self, run, action, note):
        self._check(run)
        if action == "prepare_render":
            render = self.artifacts.prepare_render(
                run["project_job"]["job_id"], 44100, 2, 2.0, tail_mode="cut"
            )
            render_job = self.artifacts.load(render["job_id"], "render")
            self._verify_song(run, render_job["snapshot"])
            run.update(phase="ready", render_job=render)
            return
        if action == "collect_render":
            result = self.artifacts.collect_render(self._job_id(run))
            phase = "complete" if result["audio_verified"] else "render_review"
            run.update(render=result, phase=phase)
            return

        if action == "stage":
            run["operation_id"] = uuid.uuid4().hex
        run.update(phase="pending", pending_action=action)
        self._store(run, action + "_intent", note)
        if action == "stage":
            self.desktop.stage_owned(
                run["step"], self._job_id(run), run["main"]["title"], note,
                operation_id=run["operation_id"], expected_main=run["main"],
            )
            run.update(phase="staged")
            run.pop("pending_action")
        else:
            self._finish_ui(run, self.desktop.submit(run["operation_id"]))
