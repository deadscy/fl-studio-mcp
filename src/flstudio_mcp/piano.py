"""External, assisted Piano Roll bridge. Preparing a script does not execute it."""

import hashlib
import json
import logging
import math
import time
import uuid
from pathlib import Path

from filelock import FileLock

from . import piano_runtime
from .piano_runtime import BOOLS, FIELDS, FILE_MAX_NOTES, FLOATS, MAX_NOTES, canonical, normalized
from .storage import atomic_write

SCRIPT = "FL MCP C2.pyscript"
RESULT_FILE = "FL-MCP-C-result.json"
IDLE = (
    "import flpianoroll as flp\n"
    "flp.Utils.ShowMessage('FL MCP C2: no pending job. Prepare via MCP first.')\n"
)
LOG = logging.getLogger(__name__)


def default_piano_root():
    return Path.home() / "Documents/Image-Line/FL Studio/Settings/Piano roll scripts"


def strict_json(text, limit=16000):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def bad(value):
        raise ValueError("Non-finite JSON number: " + value)

    if not isinstance(text, str) or len(text) > limit:
        raise ValueError("JSON exceeds allowed size")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=bad)


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def validate_score(score, maximum=MAX_NOTES):
    if not isinstance(score, dict) or set(score) != {"ppq", "sig", "notes"}:
        raise ValueError("Score requires exactly ppq, sig, notes")
    if not integer(score["ppq"], 1, 9600):
        raise ValueError("Invalid PPQ")
    sig = score["sig"]
    if not isinstance(sig, list) or len(sig) != 2 or any(not integer(v, 1, 64) for v in sig):
        raise ValueError("Invalid time signature")
    rows = score["notes"]
    if not isinstance(rows, list) or len(rows) > maximum:
        raise ValueError("Score exceeds limit " + str(maximum))
    for row in rows:
        if not isinstance(row, list) or len(row) != len(FIELDS):
            raise ValueError("Invalid note row")
        ranges = {
            0: (0, 131),
            1: (0, 2147483647),
            2: (0, 2147483647),
            3: (0, 2147483647),
            7: (0, 15),
            10: (-120, 120),
            15: (0, 14),
        }
        if any(not integer(row[i], *bounds) for i, bounds in ranges.items()):
            raise ValueError("Invalid integer note property")
        if any(type(row[i]) is not bool for i in BOOLS):
            raise ValueError("Invalid boolean note property")
        if any(
            type(row[i]) not in (int, float) or not math.isfinite(row[i]) or not 0 <= row[i] <= 1
            for i in FLOATS
        ):
            raise ValueError("Invalid normalized note property")
    rows = [
        [normalized(value, i) if i in FLOATS else value for i, value in enumerate(row)]
        for row in rows
    ]
    return {"ppq": score["ppq"], "sig": sig, "notes": canonical(rows)}


def validate_added(notes, before, maximum=MAX_NOTES):
    if not isinstance(notes, list) or not 1 <= len(notes) <= maximum:
        raise ValueError("Append count exceeds limit " + str(maximum))
    if len(before["notes"]) + len(notes) > maximum:
        raise ValueError("Result would exceed note limit " + str(maximum))
    rows = []
    for note in notes:
        if not isinstance(note, dict) or set(note) != {
            "pitch",
            "time_ticks",
            "length_ticks",
            "velocity",
            "pan",
            "color",
            "muted",
        }:
            raise ValueError("Unexpected append note fields")
        if not integer(note["pitch"], 0, 127) or not integer(note["length_ticks"], 1, 2147483647):
            raise ValueError("Pitch must be 0..127; length_ticks must be positive integer")
        if not integer(note["time_ticks"], 0, 2147483647 - note["length_ticks"]):
            raise ValueError("Invalid time_ticks/end tick")
        row = [
            note["pitch"],
            note["time_ticks"],
            note["length_ticks"],
            0,
            note["pan"],
            note["velocity"],
            0.5,
            note["color"],
            0.5,
            0.5,
            0,
            False,
            False,
            note["muted"],
            False,
            0,
        ]
        rows.append(row)
    return validate_score({**before, "notes": rows}, maximum)["notes"]


EDIT_FIELDS = {
    "pitch": 0,
    "time_ticks": 1,
    "length_ticks": 2,
    "pan": 4,
    "velocity": 5,
    "color": 7,
    "muted": 13,
}


def make_plan(before, action, changes, maximum=MAX_NOTES):
    """Canonical row indexes are snapshot-local. Resolve every index before any FL write."""
    plan = {"sets": [], "deletes": [], "adds": []}
    if action == "append":
        plan["adds"] = validate_added(changes, before, maximum)
    elif action in ("edit", "delete"):
        if not isinstance(changes, list) or not 1 <= len(changes) <= maximum:
            raise ValueError("Require a bounded list of distinct snapshot note indexes")
        seen = set()
        for item in changes:
            index = item.get("note_index") if isinstance(item, dict) else item
            if not integer(index, 0, len(before["notes"]) - 1) or index in seen:
                raise ValueError("Invalid or duplicate snapshot note_index")
            seen.add(index)
            old = before["notes"][index]
            if action == "delete":
                if type(item) is not int:
                    raise ValueError("Delete requires integer note indexes")
                plan["deletes"].append(old)
            else:
                if (
                    not isinstance(item, dict)
                    or not set(item) <= {"note_index", *EDIT_FIELDS}
                    or not set(item) - {"note_index"}
                ):
                    raise ValueError("Edit requires note_index and at least one allowed property")
                new = old.copy()
                for field in set(item) - {"note_index"}:
                    new[EDIT_FIELDS[field]] = item[field]
                if ("pitch" in item and not integer(new[0], 0, 127)) or (
                    "length_ticks" in item and not integer(new[2], 1, 2147483647)
                ):
                    raise ValueError("New pitch/length outside MIDI edit policy")
                if not integer(new[1], 0, 2147483647 - new[2]):
                    raise ValueError("Invalid new note start/end")
                new = validate_score({**before, "notes": [new]}, maximum)["notes"][0]
                if new != old:
                    plan["sets"].append({"before": old, "after": new})
    else:
        raise ValueError("Unsupported note plan action")
    return plan


def inverse_plan(plan):
    return {
        "sets": [{"before": item["after"], "after": item["before"]} for item in plan["sets"]],
        "deletes": plan["adds"],
        "adds": plan["deletes"],
    }


def planned_score(before, plan, maximum=MAX_NOTES):
    rows = [row.copy() for row in before["notes"]]
    for row in plan["deletes"]:
        rows.remove(row)
    for change in plan["sets"]:
        rows.remove(change["before"])
    rows.extend(change["after"] for change in plan["sets"])
    rows.extend(plan["adds"])
    return validate_score({**before, "notes": rows}, maximum)


def digest(content):
    return hashlib.sha256(content).hexdigest()


class PianoBridge:
    def __init__(self, root, state_dir, client=None, now=None, result_mode="dialog"):
        if result_mode not in ("dialog", "file"):
            raise ValueError("Piano results mode must be dialog or file")
        self.root = Path(root).expanduser().resolve()
        self.state_dir = Path(state_dir).expanduser().resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        # Lock by script location, so two differently configured servers still serialize.
        self.lock = FileLock(str(self.root / ".fl-mcp-c2.lock"), timeout=1)
        self.state_path = self.state_dir / "piano.json"
        self.manifest = self.root / ".fl-mcp-c2-manifest.json"
        self.script = self.root / SCRIPT
        self.result_mode = result_mode
        self.maximum = FILE_MAX_NOTES if result_mode == "file" else MAX_NOTES
        self.result_path = self.root / RESULT_FILE
        self.client = client
        self.now = time.time if now is None else now

    def load(self):
        if self.state_path.exists():
            return strict_json(self.state_path.read_text(encoding="utf-8"), limit=33554432)
        return {"pending": None, "snapshots": {}, "edits": {}}

    def save(self, state):
        for key in ("snapshots", "edits"):
            while len(state[key]) > 32:
                del state[key][next(iter(state[key]))]
        atomic_write(self.state_path, json.dumps(state, allow_nan=False))

    def check_owned(self):
        if not self.script.exists() or not self.manifest.exists():
            raise ValueError("Run install-piano before preparing scripts")
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        if (
            manifest.get("script") != SCRIPT
            or manifest.get("state_dir") != str(self.state_dir)
            or manifest.get("sha256") != digest(self.script.read_bytes())
        ):
            raise ValueError(
                "Piano script modified or belongs to another state directory; preserved"
            )

    def replace_script(self, content):
        atomic_write(self.script, content)
        atomic_write(
            self.manifest,
            json.dumps(
                {
                    "script": SCRIPT,
                    "state_dir": str(self.state_dir),
                    "sha256": digest(self.script.read_bytes()),
                    "result_mode": self.result_mode,
                    "result_file": RESULT_FILE if self.result_mode == "file" else None,
                }
            ),
        )

    def install(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with self.lock:
            if self.script.exists():
                self.check_owned()
                manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
                if self.load()["pending"]:
                    if manifest.get("result_mode", "dialog") != self.result_mode:
                        raise ValueError("Finish/cancel pending job before changing result mode")
                    return {"installed": str(self.script), "preserved_existing_job": True}
                if manifest.get("result_mode", "dialog") == self.result_mode:
                    self.check_channel()
                    return {"installed": str(self.script), "mode": self.result_mode,
                            "preserved_existing_state": True, "automatic_trigger": False}
            elif self.manifest.exists():
                raise ValueError("Orphan manifest; inspect installation before replacing")
            else:
                manifest = {}
            if self.result_mode == "file":
                if self.result_path.exists() and manifest.get("result_file") != RESULT_FILE:
                    raise ValueError("Result path exists without ownership; preserved")
                atomic_write(self.result_path, '{"id":null,"status":"idle"}')
                state = self.load()
                state["file_channel_verified"] = False
                self.save(state)
            self.replace_script(IDLE)
            return {
                "installed": str(self.script),
                "mode": self.result_mode,
                "automatic_trigger": False,
                "next": "Prepare/read/collect to verify host I/O.",
            }

    def check_channel(self):
        self.check_owned()
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        if manifest.get("result_mode", "dialog") != self.result_mode:
            raise ValueError("Run install-piano to select the configured result mode")
        if self.result_mode == "file" and (
            manifest.get("result_file") != RESULT_FILE
            or not self.result_path.is_file()
            or self.result_path.is_symlink()
        ):
            raise ValueError("Owned regular result file required; reinstall/inspect path")

    def uninstall(self):
        with self.lock:
            self.check_owned()
            if self.load()["pending"]:
                raise ValueError("Finish/cancel pending Piano job before uninstall; files retained")
            manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
            self.script.unlink()
            if manifest.get("result_file") == RESULT_FILE:
                self.result_path.unlink(missing_ok=True)
            self.manifest.unlink()
        return {"removed": str(self.script), "state_preserved": str(self.state_path)}

    def status(self):
        if not self.root.exists():
            return {"mode": self.result_mode, "installed": False, "automatic_trigger": False}
        with self.lock:
            state = self.load()
            pending = state["pending"]
            return {
                "mode": "ui_trigger_file_results" if self.result_mode == "file" else "assisted_ui",
                "automatic_trigger": False,
                "automatic_result_channel": self.result_mode == "file",
                "transport_guard_in_fl": False,
                "target_identity_in_fl": False,
                "max_notes": self.maximum,
                "post_commit_verification_required": True,
                "durable_claim": self.result_mode == "file",
                "file_channel_verified": state.get("file_channel_verified", False),
                "note_value_policy": {"pan_steps": 128, "velocity_steps": 128, "filter_steps": 255},
                "installed": self.script.exists(),
                "script": str(self.script),
                "pending": None
                if not pending
                else {
                    k: pending[k]
                    for k in ("id", "action", "target_label", "expires_at", "phase")
                    if k in pending
                },
                "snapshot_note_fields": list(FIELDS),
            }

    def preflight(self):
        if self.client is None:
            raise ValueError("Live MIDI preflight required; simulation cannot prepare FL scripts")
        state = self.client.request("state")
        if (
            state.get("backend") == "simulation"
            or state.get("playing") is not False
            or state.get("recording") is not False
        ):
            raise ValueError("Piano preparation requires live FL, stopped playback and Record off")
        return state

    def arm(self, job):
        public = {key: value for key, value in job.items() if key != "origin"}
        if self.result_mode == "file":
            public["result_file"] = str(self.result_path)
            atomic_write(self.result_path, json.dumps({"id": job["id"], "status": "pending"}))
        source = Path(piano_runtime.__file__).read_text(encoding="utf-8")
        payload = json.dumps(public, ensure_ascii=True, allow_nan=False)
        self.replace_script(
            source + "\nimport flpianoroll as flp\nrun(flp, json.loads(" + repr(payload) + "))\n"
        )

    def prepared(self, job, status="prepared"):
        return {
            "status": status,
            "executed": False,
            "job_id": job["id"],
            "phase": job["phase"],
            "target_label": job["target_label"],
            "expires_at": job["expires_at"],
            "script": str(self.script),
            "mode": self.result_mode,
            "max_notes": self.maximum,
            "normalized_added_note_rows": job.get("plan", {}).get("adds"),
            "next": "Verify project/pattern/channel, stopped and Record off. "
            "Run Piano Roll Tools > FL MCP C2 (legacy menu name). "
            "Ctrl+Alt+Y only if that was the last script. "
            + (
                "Then call fl_piano_collect_result with this job_id."
                if self.result_mode == "file"
                else "Then send the exact JSON dialog to fl_piano_accept_result."
            ),
        }

    def prepare(
        self,
        action,
        target_label=None,
        snapshot_id=None,
        notes=None,
        edit_id=None,
        changes=None,
        note_indices=None,
    ):
        if action not in ("read", "append", "edit", "delete", "restore"):
            raise ValueError("Unsupported Piano Roll action")
        self.preflight()
        with self.lock:
            self.check_channel()
            state = self.load()
            if state["pending"]:
                raise ValueError("Pending job exists; collect/accept or cancel before preparing")
            if (
                self.result_mode == "file"
                and action != "read"
                and not state.get("file_channel_verified", False)
            ):
                raise ValueError("First run and collect a read to verify the host result channel")
            job = {
                "id": uuid.uuid4().hex,
                "action": action,
                "phase": "execute",
                "expires_at": self.now() + 300,
                "max_notes": self.maximum,
            }
            if action == "read":
                if (
                    not isinstance(target_label, str)
                    or not 1 <= len(target_label) <= 200
                    or any(ord(c) < 32 for c in target_label)
                ):
                    raise ValueError("Target label must identify project/pattern/channel")
                job["target_label"] = target_label
            elif action in ("append", "edit", "delete"):
                if snapshot_id not in state["snapshots"]:
                    raise ValueError("Unknown snapshot; first read and accept current Piano Roll")
                source = state["snapshots"][snapshot_id]
                job.update(
                    target_label=source["target_label"],
                    before=validate_score(source["score"], self.maximum),
                )
                payload = (
                    notes if action == "append" else changes if action == "edit" else note_indices
                )
                job["plan"] = make_plan(job["before"], action, payload, self.maximum)
                job["desired"] = planned_score(job["before"], job["plan"], self.maximum)
            else:
                if edit_id not in state["edits"]:
                    raise ValueError("Unknown or consumed Piano Roll receipt")
                edit = state["edits"][edit_id]
                job.update(
                    target_label=edit["target_label"],
                    edit_id=edit_id,
                    before=validate_score(edit["after"], self.maximum),
                    desired=validate_score(edit["before"], self.maximum),
                )
                if "undo" in edit:
                    job["plan"] = edit["undo"]
                else:
                    # Migration of pre-C3 append receipts: preserve equivalent row multiplicities.
                    remaining = [row.copy() for row in job["before"]["notes"]]
                    added = []
                    for row in job["desired"]["notes"]:
                        if row in remaining:
                            remaining.remove(row)
                        else:
                            added.append(row)
                    job["plan"] = {"sets": [], "deletes": remaining, "adds": added}
                if planned_score(job["before"], job["plan"], self.maximum) != job["desired"]:
                    raise ValueError("Receipt plan does not match stored score")
            state["pending"] = job
            self.save(state)
            self.arm(job)
            LOG.info("piano prepared id=%s action=%s", job["id"], action)
            return self.prepared(job)

    def retire(self, state, identity):
        self.replace_script(IDLE)
        if self.result_mode == "file":
            atomic_write(self.result_path, json.dumps({"id": identity, "status": "retired"}))
        state["pending"] = None
        self.save(state)

    def collect(self, job_id):
        if self.result_mode != "file":
            raise ValueError("collect requires configured file result mode")
        with self.lock:
            self.check_channel()
            pending = self.load()["pending"]
            if not pending or pending["id"] != job_id:
                raise ValueError("No matching pending job")
            if self.result_path.stat().st_size > 1048576:
                raise ValueError("Result file exceeds 1 MiB")
            try:
                text = self.result_path.read_text(encoding="utf-8")
                result = strict_json(text, 1048576)
            except (json.JSONDecodeError, UnicodeDecodeError):
                return {
                    "status": "incomplete_result",
                    "job_id": job_id,
                    "next": "No write retry. Collect again after FL finishes; inspect on crash.",
                }
            if not isinstance(result, dict) or result.get("id") != job_id:
                raise ValueError("Result nonce does not match pending job")
            if result.get("status") in ("pending", "executing"):
                return {
                    "status": "awaiting_fl" if result["status"] == "pending" else "executing",
                    "job_id": job_id,
                    "outcome_unknown": result["status"] == "executing",
                    "next": "Run prepared script if pending; do not replay an executing write.",
                }
            return self.accept(job_id, text, _from_file=True)

    def accept(self, job_id, result_json, _from_file=False):
        if self.result_mode == "file" and not _from_file:
            raise ValueError("File mode uses collect; manual result injection is disabled")
        result = strict_json(result_json, 1048576 if _from_file else 16000)
        if not isinstance(result, dict):
            raise ValueError("Expected result object from FL")
        with self.lock:
            self.check_channel()
            state = self.load()
            job = state["pending"]
            if not job or job["id"] != job_id or result.get("id") != job_id:
                raise ValueError("Result does not match pending job")
            status = result.get("status")
            expected = "read" if job["action"] == "read" else "applied"
            if status == expected:
                if set(result) != {"id", "status", "score"}:
                    raise ValueError("Unexpected result fields")
                score = validate_score(result["score"], self.maximum)
                if job["action"] != "read":
                    if score != job["desired"]:
                        raise ValueError("Immediate result differs from plan; read before recovery")
                    verify = {
                        "id": uuid.uuid4().hex,
                        "action": "read",
                        "phase": "verify",
                        "target_label": job["target_label"],
                        "expires_at": self.now() + 300,
                        "max_notes": self.maximum,
                        "origin": job,
                    }
                    state["pending"] = verify
                    self.save(state)
                    self.arm(verify)
                    return self.prepared(verify, "awaiting_verification")
                edit_id = None
                changed = False
                if job.get("phase") == "verify":
                    origin = job["origin"]
                    if score != origin["desired"]:
                        state.setdefault("incidents", {})[origin["id"]] = {
                            "before": origin["before"],
                            "observed": score,
                            "action": origin["action"],
                        }
                        while len(state["incidents"]) > 8:
                            del state["incidents"][next(iter(state["incidents"]))]
                        self.retire(state, job_id)
                        return {
                            "status": "verification_failed",
                            "outcome_unknown": True,
                            "score": score,
                            "edit_id": None,
                            "next": "Committed score differs. Inspect before preparing a new edit.",
                        }
                    changed = origin["before"] != score
                    if origin["action"] == "restore":
                        del state["edits"][origin["edit_id"]]
                    elif changed:
                        edit_id = origin["id"]
                        state["edits"][edit_id] = {
                            "target_label": origin["target_label"],
                            "before": origin["before"],
                            "after": score,
                            "undo": inverse_plan(origin["plan"]),
                            "action": origin["action"],
                        }
                if _from_file:
                    state["file_channel_verified"] = True
                state["snapshots"][job_id] = {"target_label": job["target_label"], "score": score}
                response = {
                    "status": "accepted",
                    "snapshot_id": job_id,
                    "score": score,
                    "edit_id": edit_id,
                    "changed": changed,
                    "verification_source": "fl_file" if _from_file else "assisted_ui",
                    "post_commit_verified": job.get("phase") == "verify",
                    "target_machine_verified": False,
                }
            elif status in ("error", "cancelled"):
                allowed = (
                    {"id", "status", "error", "outcome_unknown"}
                    if status == "error"
                    else {"id", "status"}
                )
                if set(result) != allowed:
                    raise ValueError("Unexpected failure result fields")
                if status == "error" and (
                    not isinstance(result["error"], str)
                    or type(result["outcome_unknown"]) is not bool
                ):
                    raise ValueError("Invalid error/outcome_unknown result types")
                response = {
                    "status": status,
                    "error": str(result.get("error", ""))[:500],
                    "outcome_unknown": result.get("outcome_unknown") is True
                    or job.get("phase") == "verify",
                    "next": "Read score before any retry.",
                }
            else:
                raise ValueError("Unexpected result status")
            self.retire(state, job_id)
            LOG.info("piano accepted id=%s status=%s", job_id, status)
            return response

    def cancel(self, job_id):
        with self.lock:
            self.check_channel()
            state = self.load()
            if not state["pending"] or state["pending"]["id"] != job_id:
                raise ValueError("No matching pending job")
            self.retire(state, job_id)
            return {
                "status": "cancelled",
                "outcome_unknown": True,
                "next": "Script retired. Close FL modals; cannot undo a running job.",
            }
