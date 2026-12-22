"""Durable composition checkpoints. Never dispatches a DAW write or retries one."""

import hashlib
import json
import logging
import re
import time
import uuid
from pathlib import Path

from filelock import FileLock

from .piano import strict_json, validate_added, validate_score
from .song_models import CheckpointEvidence, SongPlan
from .storage import atomic_write
from .wav_validation import file_fingerprint

LOG = logging.getLogger(__name__)
MAX_BYTES = 4 * 1024 * 1024
MAX_EVENTS = 256


def checksum(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode()
    ).hexdigest()


def validate_plan(plan):
    model = SongPlan.model_validate(plan)
    return {
        "valid": True,
        "plan": model.model_dump(),
        "plan_sha256": checksum(model.model_dump()),
        "bars": model.bars,
        "signature": [4, 4],
        "arrangement": model.arrangement(),
        "estimated_seconds": model.bars * 4 * 60 / model.tempo_bpm,
        "executed": False,
        "target_machine_verified": False,
    }


class SongWorkflow:
    def __init__(self, root, client, piano, artifacts, now=None):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.client, self.piano, self.artifacts = client, piano, artifacts
        self.now = now or time.time
        self.lock = FileLock(str(self.root / ".song.lock"), timeout=1)

    def path(self, identity):
        if not isinstance(identity, str) or not re.fullmatch("[0-9a-f]{32}", identity):
            raise ValueError("Invalid workflow ID")
        path = self.root / identity / "workflow.json"
        if path.resolve() != path or path.is_symlink():
            raise ValueError("Workflow path redirected")
        return path

    def load(self, identity):
        with self.path(identity).open(encoding="utf-8") as stream:
            data = strict_json(stream.read(MAX_BYTES + 1), MAX_BYTES)
        fields = {
            "workflow_id",
            "revision",
            "history",
            "phase",
            "plan",
            "plan_sha256",
            "steps",
            "pending",
            "checksum",
        }
        if not isinstance(data, dict) or set(data) != fields:
            raise ValueError("Invalid workflow journal fields; file preserved")
        recorded = data.pop("checksum")
        if checksum(data) != recorded or data["workflow_id"] != identity:
            raise ValueError("Workflow checksum/identity mismatch; file preserved")
        if checksum(data["plan"]) != data["plan_sha256"]:
            raise ValueError("Workflow plan changed")
        if not isinstance(data["history"], list) or not 1 <= len(data["history"]) <= MAX_EVENTS:
            raise ValueError("Invalid workflow history")
        previous = "0" * 64
        for index, event in enumerate(data["history"], 1):
            body = {k: v for k, v in event.items() if k != "sha256"}
            if (
                event["revision"] != index
                or event["previous"] != previous
                or checksum(body) != event["sha256"]
            ):
                raise ValueError("Workflow history damaged")
            previous = event["sha256"]
        if data["revision"] != len(data["history"]):
            raise ValueError("Workflow revision damaged")
        return data

    def store(self, data, action, details):
        if len(data["history"]) >= MAX_EVENTS:
            raise ValueError("Workflow history limit reached; files retained")
        revision = data["revision"] + 1
        body = {
            "revision": revision,
            "at": self.now(),
            "action": action,
            "details": details,
            "previous": data["history"][-1]["sha256"] if data["history"] else "0" * 64,
        }
        data["history"].append({**body, "sha256": checksum(body)})
        data["revision"] = revision
        content = json.dumps(
            {**data, "checksum": checksum(data)}, ensure_ascii=True, allow_nan=False, indent=2
        )
        if len(content) > MAX_BYTES:
            raise ValueError("Workflow journal exceeds size limit")
        path = self.path(data["workflow_id"])
        temporary = path.with_name("workflow.tmp")
        if temporary.resolve() != temporary or temporary.is_symlink():
            raise ValueError("Workflow temporary path redirected")
        atomic_write(path, content, temporary)
        LOG.info("song id=%s revision=%s action=%s", data["workflow_id"], revision, action)

    def observe(self):
        song = self.client.request("read_arrangement", {})
        transport = self.client.request("state", {})
        if song.get("backend") == "simulation" or transport.get("backend") == "simulation":
            raise ValueError("Song checkpoints require a real FL host")
        if any(v["playing"] or v["recording"] for v in (song["state"], transport)):
            raise ValueError("Song checkpoints require stopped playback and Record off")
        return {"arrangement": song, "transport": transport}

    @staticmethod
    def summary(data):
        pending = data["pending"]
        return {
            "workflow_id": data["workflow_id"],
            "revision": data["revision"],
            "phase": data["phase"],
            "plan_sha256": data["plan_sha256"],
            "plan": data["plan"],
            "steps": data["steps"],
            "pending": pending,
            "next_step": next((s["id"] for s in data["steps"] if s["status"] != "verified"), None),
            "journal_sha256": checksum(data),
            "history_events": len(data["history"]),
            "automatic_daw_execution": False,
            "automatic_retry": False,
            "target_machine_verified": False,
            "recovery": "Outcome may be unknown. Read fresh evidence, then checkpoint or abandon."
            if pending
            else None,
        }

    def create(self, plan):
        validated = validate_plan(plan)
        before = self.observe()
        with self.lock:
            if len(list(self.root.glob("*/workflow.json"))) >= 128:
                raise ValueError("Workflow limit reached; choose a new configured root")
            identity = uuid.uuid4().hex
            (self.root / identity).mkdir()
            stages = [
                "setup",
                *(f"pattern:{p['slot']}" for p in validated["plan"]["patterns"]),
                "arrangement",
                "save",
                "reopen",
                "render",
                "review",
            ]
            data = {
                "workflow_id": identity,
                "revision": 0,
                "history": [],
                "phase": "active",
                "plan": validated["plan"],
                "plan_sha256": validated["plan_sha256"],
                "steps": [{"id": step, "status": "pending"} for step in stages],
                "pending": None,
            }
            self.store(data, "created", {"before": before})
            return self.summary(data)

    def status(self, identity):
        with self.lock:
            return self.summary(self.load(identity))

    def list(self, start=0, limit=8):
        if (
            type(start) is not int
            or not 0 <= start <= 128
            or type(limit) is not int
            or not 1 <= limit <= 16
        ):
            raise ValueError("Workflow list requires start0..128 and limit1..16")
        with self.lock:
            paths = sorted(
                p
                for p in self.root.glob("*/workflow.json")
                if re.fullmatch("[0-9a-f]{32}", p.parent.name)
            )
            rows = []
            for path in paths[start : start + limit]:
                identity = path.parent.name
                try:
                    data = self.load(identity)
                    rows.append(
                        {
                            "workflow_id": identity,
                            "readable": True,
                            "label": data["plan"]["label"],
                            "phase": data["phase"],
                            "revision": data["revision"],
                            "pending_step": data["pending"]["step_id"] if data["pending"] else None,
                        }
                    )
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    rows.append(
                        {"workflow_id": identity, "readable": False, "error": str(exc)[:200]}
                    )
            next_start = start + len(rows)
            return {
                "start": start,
                "returned": len(rows),
                "total": len(paths),
                "next_start": next_start if next_start < len(paths) else None,
                "items": rows,
            }

    def current(self, identity, revision):
        data = self.load(identity)
        if type(revision) is not int or revision != data["revision"]:
            raise ValueError("Workflow revision conflict; read status before continuing")
        if data["phase"] in ("completed", "abandoned"):
            raise ValueError("Workflow is closed")
        return data

    def begin(self, identity, revision, step_id):
        with self.lock:
            data = self.current(identity, revision)
            if data["pending"] is not None:
                raise ValueError(
                    "Pending attempt has an unknown external outcome; checkpoint or recover"
                )
            step = next(s for s in data["steps"] if s["status"] != "verified")
            if step["id"] != step_id:
                raise ValueError("Steps must follow dependency order")
            pending = {
                "attempt_id": uuid.uuid4().hex,
                "step_id": step_id,
                "started_at": self.now(),
                "before": self.observe(),
            }
            data["pending"] = pending
            step["status"] = "awaiting_external_work"
            self.store(data, "began", pending)
            return {
                **self.summary(data),
                "executed": False,
                "piano_label_format": identity + ":" + pending["attempt_id"] + ":PATTERN_SLOT:ROLE",
            }

    def context(self, plan, observation):
        state = observation["arrangement"]["state"]
        if state["ppq"] != plan.ppq or state["ticks_per_bar"] != plan.ppq * 4:
            raise ValueError("Live timebase differs from planned 4/4")
        if abs(observation["transport"]["tempo_bpm"] - plan.tempo_bpm) > 1e-5:
            raise ValueError("Live tempo differs from plan")

    def voices(self, plan):
        results = []
        for voice in plan.voices:
            row = self.client.request("list_channels", {"start": voice.channel, "limit": 1})[
                "items"
            ]
            mixer = self.client.request("list_mixer", {"start": voice.mixer, "limit": 1})["items"]
            if not row or not mixer:
                raise ValueError("Planned channel/mixer not present")
            actual = row[0]
            if (
                actual["index"] != voice.channel
                or actual["name"] != voice.name
                or actual["target_mixer_index"] != voice.mixer
                or actual["muted"]
                or abs(actual["volume_normalized"] - voice.volume) > 1e-5
                or abs(actual["pan"] - voice.pan) > 1e-5
                or mixer[0]["index"] != voice.mixer
                or mixer[0]["name"] != voice.mixer_name
                or mixer[0]["muted"]
            ):
                raise ValueError("Planned voice name/routing/mix differs from live inventory")
            results.append({"role": voice.role, "channel": actual, "mixer": mixer[0]})
        return results

    def pattern(self, data, plan, slot, evidence):
        pattern = next(p for p in plan.patterns if p.slot == slot)
        actual = self.client.request("read_target", {"scope": "pattern", "index": slot})["state"]
        if actual["name"] != pattern.name or actual["default"]:
            raise ValueError("Planned pattern metadata differs from host")
        required = {p.role for p in pattern.parts if p.notes is not None}
        if set(evidence.piano_snapshots) != required:
            raise ValueError("Provide one owned Piano snapshot ID for every note part")
        voices = {v.role: v for v in plan.voices}
        results = []
        for part in pattern.parts:
            if part.steps is not None:
                windows = []
                for start in range(0, len(part.steps), 16):
                    expected_steps = part.steps[start : start + 16]
                    value = self.client.request(
                        "read_steps",
                        {
                            "channel": voices[part.role].channel,
                            "pattern": slot,
                            "start": start,
                            "length": len(expected_steps),
                        },
                    )["state"]
                    if not value["assigned"] or value["steps"] != expected_steps:
                        raise ValueError("Step content differs from plan")
                    windows.append(value)
                results.append({"role": part.role, "steps_sha256": checksum(windows)})
            else:
                with self.piano.lock:
                    source = self.piano.load()["snapshots"].get(evidence.piano_snapshots[part.role])
                label = f"{data['workflow_id']}:{data['pending']['attempt_id']}:{slot}:{part.role}"
                if source is None or source["target_label"] != label:
                    raise ValueError("Unknown Piano snapshot or target label mismatch")
                score = validate_score(source["score"], 512)
                if score["ppq"] != plan.ppq or score["sig"] != [4, 4]:
                    raise ValueError("Piano snapshot timebase differs from plan")
                expected = (
                    validate_added(
                        [n.model_dump() for n in part.notes], {**score, "notes": []}, 512
                    )
                    if part.notes
                    else []
                )
                if score["notes"] != expected:
                    raise ValueError("Piano content differs from planned normalized notes")
                results.append(
                    {
                        "role": part.role,
                        "snapshot_id": evidence.piano_snapshots[part.role],
                        "score_sha256": checksum(score),
                        "note_count": len(score["notes"]),
                        "target_machine_verified": False,
                    }
                )
        return {"metadata": actual, "parts": results}

    @staticmethod
    def completed(data, name):
        return next(
            s["result"] for s in data["steps"] if s["id"] == name and s["status"] == "verified"
        )

    def song_length(self, plan, observation):
        state = observation["arrangement"]["state"]
        if state["mode"] != 1 or abs(state["song_length_ticks"] - plan.bars * plan.ppq * 4) > 1:
            raise ValueError("Song mode/length differs from arrangement plan")
        if abs(state["song_length_ms"] / 1000 - plan.bars * 4 * 60 / plan.tempo_bpm) > 0.05:
            raise ValueError("Song duration differs from plan")

    def verify(self, data, evidence, observation):
        plan = SongPlan.model_validate(data["plan"])
        self.context(plan, observation)
        step = data["pending"]["step_id"]
        if (
            (evidence.piano_snapshots and not step.startswith("pattern:"))
            or (evidence.project_job_id is not None and step not in ("save", "reopen"))
            or (evidence.render_job_id is not None and step != "render")
            or (evidence.listening != "not_assessed" and step != "review")
        ):
            raise ValueError("Evidence fields do not apply to the pending step")
        if step == "setup":
            return {"voices": self.voices(plan)}
        if step.startswith("pattern:"):
            return self.pattern(data, plan, int(step.split(":")[1]), evidence)
        self.song_length(plan, observation)
        if step == "arrangement":
            return {
                "bars": plan.bars,
                "sections": plan.arrangement(),
                "clip_content_machine_verified": False,
            }
        if step in ("save", "reopen"):
            if evidence.project_job_id is None:
                raise ValueError("Provide an owned collected project copy job")
            if (
                step == "reopen"
                and evidence.project_job_id != self.completed(data, "save")["job_id"]
            ):
                raise ValueError("Reopen must refer to this workflow's saved copy")
            with self.artifacts.lock:
                job = self.artifacts.load(evidence.project_job_id, "project_copy")
            if step == "save" and job["created_at"] < data["pending"]["started_at"]:
                raise ValueError("Save job predates this attempt")
            if (
                step == "reopen"
                and job["result"]["path"].casefold() not in evidence.ui_observation.casefold()
            ):
                raise ValueError("Reopen UI observation must include the exact saved copy path")
            result = self.artifacts.collect_project_copy(evidence.project_job_id)
            if observation["arrangement"]["state"]["changed_flag"] != 0:
                raise ValueError("Save/reopen requires clean project state")
            if step == "reopen":
                result["voices"] = self.voices(plan)
                for pattern in plan.patterns:
                    actual = self.client.request(
                        "read_target", {"scope": "pattern", "index": pattern.slot}
                    )["state"]
                    if actual["name"] != pattern.name or actual["default"]:
                        raise ValueError("Reopened pattern metadata differs from plan")
            return result
        if step == "render":
            if evidence.render_job_id is None:
                raise ValueError("Provide an owned render job")
            with self.artifacts.lock:
                job = self.artifacts.load(evidence.render_job_id, "render")
            if job["expected"].get("render_scope", "song") != "song":
                raise ValueError("Song workflow requires a whole-song render, not a selection")
            if (
                job["project_job_id"] != self.completed(data, "save")["job_id"]
                or job["created_at"] < data["pending"]["started_at"]
            ):
                raise ValueError("Render belongs to another source/attempt")
            result = self.artifacts.collect_render(evidence.render_job_id)
            if not result["audio_verified"]:
                raise ValueError("Render numeric checks need review")
            return result
        render, copy = self.completed(data, "render"), self.completed(data, "save")
        for record, filename, expected in (
            (render, "render.wav", render["audio"]),
            (copy, "project.flp", copy["file"]),
        ):
            actual = file_fingerprint(self.artifacts.path(record["job_id"], filename))
            if actual != {k: expected[k] for k in ("bytes", "sha256")}:
                raise ValueError("Workflow output changed after verification")
        analysis = self.artifacts.recorded_analysis(render["job_id"])
        return {
            "listening": evidence.listening,
            "listening_source": "operator_attestation",
            "listening_machine_verified": False,
            "true_peak_or_loudness_measured": (
                analysis["true_peak_or_loudness_measured"] if analysis else False
            ),
            "audio_analysis": analysis,
            "render_job_id": render["job_id"],
        }

    def checkpoint(self, identity, revision, attempt_id, evidence):
        evidence = CheckpointEvidence.model_validate(evidence)
        with self.lock:
            data = self.current(identity, revision)
            if data["pending"] is None or data["pending"]["attempt_id"] != attempt_id:
                raise ValueError("Attempt mismatch; read workflow status")
            try:
                observation = self.observe()
                result = self.verify(data, evidence, observation)
            except Exception as exc:
                self.store(
                    data, "checkpoint_failed", {"error": str(exc)[:300], "pending_retained": True}
                )
                raise ValueError(
                    "Checkpoint not verified; read status before continuing: " + str(exc)
                ) from exc
            step = next(s for s in data["steps"] if s["id"] == data["pending"]["step_id"])
            if step["id"] == "review" and evidence.listening != "passed":
                data["phase"] = (
                    "awaiting_listening" if evidence.listening == "not_assessed" else "needs_review"
                )
                self.store(
                    data,
                    "review_pending",
                    {"result": result, "evidence": evidence.model_dump(), "observed": observation},
                )
                return self.summary(data)
            step.update(
                status="verified",
                result=result,
                evidence=evidence.model_dump(),
                receipt_references_verified=False,
                observed=observation,
            )
            data["pending"] = None
            data["phase"] = "completed" if step["id"] == "review" else "active"
            self.store(data, "verified", {"step_id": step["id"], "result_sha256": checksum(result)})
            return self.summary(data)

    def recover(self, identity, revision, action):
        if action not in ("observe", "abandon"):
            raise ValueError("Recovery only observes or abandons; never retries DAW operations")
        with self.lock:
            data = self.current(identity, revision)
            observation = self.observe()
            if action == "abandon":
                data["phase"] = "abandoned"
            self.store(
                data, "recovery_" + action, {"observed": observation, "pending_retained": True}
            )
            return {
                **self.summary(data),
                "fresh_observation": observation,
                "retry_permitted": False,
                "daw_changed": False,
                "files_deleted": False,
            }
