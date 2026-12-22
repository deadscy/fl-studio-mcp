"""Assisted Save As/export jobs; never operates FL UI or overwrites output files."""

import json
import logging
import math
import re
import time
import uuid
from pathlib import Path

from filelock import FileLock

from .loudness import LoudnessAnalyzer
from .piano import strict_json
from .storage import atomic_write
from .wav_validation import file_fingerprint, inspect_pcm_wav

LOG = logging.getLogger(__name__)
TTL = 3600
MAX_JOBS = 128


class ArtifactBridge:
    def __init__(self, root, client, now=None, analyzer=None):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.client = client
        self.now = now or time.time
        self.lock = FileLock(str(self.root / ".jobs.lock"), timeout=1)
        self.analyzer = analyzer or LoudnessAnalyzer()

    def path(self, job_id, filename):
        if not isinstance(job_id, str) or not re.fullmatch("[0-9a-f]{32}", job_id):
            raise ValueError("Invalid artifact job ID")
        path = self.root / job_id / filename
        if path.resolve() != path or path.is_symlink():
            raise ValueError("Artifact path redirected; refusing access")
        return path

    def load(self, job_id, kind, allow_expired=False):
        path = self.path(job_id, "job.json")
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("Artifact manifest exceeds supported size")
        job = strict_json(raw.decode("utf-8"), 65536)
        if job.get("job_id") != job_id or job.get("kind") != kind:
            raise ValueError("Artifact job type/identity mismatch")
        if not allow_expired and self.now() > job["expires_at"]:
            raise ValueError("Artifact job expired; files retained for manual review")
        return job

    def store(self, job):
        path = self.path(job["job_id"], "job.json")
        temporary = self.path(job["job_id"], "job.tmp")
        atomic_write(path, json.dumps(job, ensure_ascii=True, allow_nan=False, indent=2), temporary)

    def snapshot(self):
        state = self.client.request("read_arrangement", {})
        if state.get("backend") == "simulation":
            raise ValueError("Artifact preparation requires a real FL host, not simulation")
        if state["state"]["playing"] or state["state"]["recording"]:
            raise ValueError("Artifact preparation requires stopped playback and Record off")
        return state

    def new(self, kind, label, snapshot):
        if not isinstance(label, str) or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,47}", label):
            raise ValueError("label must contain 1..48 ASCII letters/digits/underscore/hyphen")
        if len(list(self.root.glob("*/job.json"))) >= MAX_JOBS:
            raise ValueError("Artifact job limit reached; choose a new configured output root")
        identity = uuid.uuid4().hex
        folder = self.root / identity
        folder.mkdir()  # Exclusive: output paths must not exist before the UI operation.
        job = {
            "job_id": identity,
            "kind": kind,
            "label": label,
            "phase": "prepared",
            "created_at": self.now(),
            "expires_at": self.now() + TTL,
            "snapshot": snapshot,
        }
        LOG.info("artifact kind=%s id=%s outcome=prepared", kind, identity)
        return job

    def prepare_project_copy(self, label):
        snapshot = self.snapshot()
        with self.lock:
            job = self.new("project_copy", label, snapshot)
            self.store(job)
            return {
                "job_id": job["job_id"],
                "executed": False,
                "target_machine_verified": False,
                "save_as_path": str(self.path(job["job_id"], "project.flp")),
                "expires_at": job["expires_at"],
                "snapshot": snapshot,
                "ui_steps": [
                    "Visually confirm the intended project, stopped and Record off.",
                    "Use File > Save as (Ctrl+Shift+S) with save_as_path; avoid existing files.",
                    "Collect after Save As completes; reopen and verify content separately.",
                ],
            }

    def collect_project_copy(self, job_id):
        with self.lock:
            job = self.load(job_id, "project_copy")
            path = self.path(job_id, "project.flp")
            actual = file_fingerprint(path)
            if job.get("result") and job["result"]["file"] != actual:
                raise ValueError("Saved copy changed after collection")
            result = {
                "job_id": job_id,
                "path": str(path),
                "file": actual,
                "file_verified": True,
                "content_verified": False,
                "target_machine_verified": False,
                "next": "Reopen in FL and verify project/arrangement visually and with read tools.",
            }
            job.update(phase="collected", result=result)
            self.store(job)
            LOG.info("artifact kind=project_copy id=%s outcome=collected", job_id)
            return result

    def prepare_render(
        self, project_job_id, sample_rate, channels, max_silence_seconds,
        tail_mode="cut", max_tail_seconds=10.0,
        *, render_scope="song", expected_token=None, selection_duration_seconds=None,
    ):
        if type(sample_rate) is not int or not 8000 <= sample_rate <= 192000:
            raise ValueError("sample_rate must be an integer 8000..192000")
        if type(channels) is not int or channels not in (1, 2):
            raise ValueError("channels must be mono1 or stereo2")
        if (
            type(max_silence_seconds) not in (int, float)
            or not math.isfinite(max_silence_seconds)
            or not 0 <= max_silence_seconds <= 600
        ):
            raise ValueError("max_silence_seconds must be finite 0..600")
        if tail_mode not in ("cut", "leave", "wrap"):
            raise ValueError("tail_mode must be cut, leave or wrap")
        if render_scope not in ("song", "selection"):
            raise ValueError("render_scope must be song or selection")
        if render_scope == "selection":
            if (
                type(selection_duration_seconds) not in (int, float)
                or not math.isfinite(selection_duration_seconds)
                or not 0 < selection_duration_seconds <= 600
            ):
                raise ValueError("selection_duration_seconds must be finite >0..600")
            if (
                not isinstance(expected_token, str)
                or not re.fullmatch("[0-9a-f]{64}", expected_token)
            ):
                raise ValueError("A fresh arrangement expected_token is required for selection")
        elif expected_token is not None or selection_duration_seconds is not None:
            raise ValueError("Selection arguments are only valid for render_scope=selection")
        if (
            type(max_tail_seconds) not in (int, float)
            or not math.isfinite(max_tail_seconds)
            or not 0 < max_tail_seconds <= 60
        ):
            raise ValueError("max_tail_seconds must be finite >0..60")
        snapshot = self.snapshot()
        state = snapshot["state"]
        if state["mode"] != 1 or not 0 < state["song_length_ms"] <= 600000:
            raise ValueError("Render requires a nonempty Song of at most600 seconds")
        if state["changed_flag"] != 0:
            raise ValueError("Save the arranged project copy before preparing render")
        has_selection = (
            state["selection_start_raw"] >= 0
            and state["selection_end_raw"] > state["selection_start_raw"]
        )
        if render_scope == "song" and has_selection:
            raise ValueError("Clear timeline selection before preparing whole-song render")
        if render_scope == "selection":
            if not has_selection:
                raise ValueError("Selection render requires a positive timeline selection")
            if snapshot["token"] != expected_token:
                raise ValueError("Selection context changed; reread arrangement before preparing")
        duration = (
            float(selection_duration_seconds) if render_scope == "selection"
            else state["song_length_ms"] / 1000
        )
        if tail_mode == "leave" and duration + max_tail_seconds > 600:
            raise ValueError("Render plus maximum tail exceeds the 600 second analysis limit")
        with self.lock:
            project = self.load(project_job_id, "project_copy")
            if project["phase"] != "collected":
                raise ValueError("Collect the saved project copy before preparing render")
            if (
                file_fingerprint(self.path(project_job_id, "project.flp"))
                != project["result"]["file"]
            ):
                raise ValueError("Source project copy changed after collection")
            job = self.new("render", project["label"], snapshot)
            job.update(
                project_job_id=project_job_id,
                source_sha256=project["result"]["file"]["sha256"],
                expected={
                    "sample_rate": sample_rate,
                    "channels": channels,
                    "duration_seconds": duration,
                    "max_silence_seconds": float(max_silence_seconds),
                    "tail_mode": tail_mode,
                    "max_tail_seconds": float(max_tail_seconds) if tail_mode == "leave" else 0.0,
                    "render_scope": render_scope,
                    "duration_source": (
                        "operator_expectation" if render_scope == "selection"
                        else "native_song_length_ms"
                    ),
                    "selection_raw": ({
                        "start": state["selection_start_raw"], "end": state["selection_end_raw"],
                    } if render_scope == "selection" else None),
                },
            )
            self.store(job)
            return {
                "job_id": job["job_id"],
                "executed": False,
                "target_machine_verified": False,
                "export_path": str(self.path(job["job_id"], "render.wav")),
                "source_copy_path": project["result"]["path"],
                "expected": job["expected"],
                "expires_at": job["expires_at"],
                "ui_steps": [
                    "Verify the saved source copy is open; project title is not its path.",
                    "Use File > Export > Wave file (Ctrl+R) with export_path.",
                    "Verify %s, %s remainder, WAV16/24-bit integer and expected rate/channels."
                    % ("Song selection" if render_scope == "selection" else "Full song",
                       {"cut": "Cut", "leave": "Leave", "wrap": "Wrap"}[tail_mode]),
                    "Compare FL Total time/Length with expected duration; cancel on mismatch.",
                    "Do not select FL 32-bit float; this collector requires integer PCM.",
                    "Disable split mixer tracks and extra formats for this export.",
                    "Start export in FL, wait for completion, then collect this job.",
                ],
            }

    def collect_render(self, job_id):
        with self.lock:
            job = self.load(job_id, "render")
            project = self.load(job["project_job_id"], "project_copy")
            if (
                file_fingerprint(self.path(project["job_id"], "project.flp"))["sha256"]
                != job["source_sha256"]
            ):
                raise ValueError("Source project copy changed; render provenance needs review")
            path = self.path(job_id, "render.wav")
            stats = inspect_pcm_wav(path)
            if job.get("result") and job["result"]["audio"]["sha256"] != stats["sha256"]:
                raise ValueError("Rendered output changed after collection")
            expected = job["expected"]
            tail_mode = expected.get("tail_mode", "cut")  # F/G1 manifests remain valid.
            delta = stats["duration_seconds"] - expected["duration_seconds"]
            checks = {
                "sample_rate_matches": stats["sample_rate"] == expected["sample_rate"],
                "channels_match": stats["channels"] == expected["channels"],
                "duration_matches": (
                    -0.05 <= delta <= expected["max_tail_seconds"] + 0.05
                    if tail_mode == "leave" else abs(delta) <= 0.05
                ),
                "non_silent": stats["rms"] > 1e-6,
                "no_integer_full_scale_samples": stats["integer_full_scale_samples"] == 0,
                "silence_within_limit": stats["longest_silence_seconds"]
                <= expected["max_silence_seconds"],
            }
            result = {
                "job_id": job_id,
                "path": str(path),
                "audio": stats,
                "checks": checks,
                "audio_verified": all(checks.values()),
                "content_matches_project_verified": False,
                "target_machine_verified": False,
                "source_copy_sha256": job["source_sha256"],
                "render_profile": {
                    "render_scope_requested": expected.get("render_scope", "song"),
                    "duration_source": expected.get("duration_source", "native_song_length_ms"),
                    "selection_raw": expected.get("selection_raw"),
                    "scope_machine_verified": False,
                    "tail_mode_requested": tail_mode,
                    "tail_mode_machine_verified": False,
                    "extra_duration_seconds": max(0.0, delta),
                    "tail_complete_verified": False,
                    "loop_seam_listened": False,
                },
            }
            job.update(
                phase="collected" if result["audio_verified"] else "needs_review", result=result
            )
            self.store(job)
            LOG.info("artifact kind=render id=%s outcome=%s", job_id, job["phase"])
            return result

    def analyze_render(self, job_id):
        """Analyze an owned, already collected WAV, even after preparation TTL expires.

        Store a separate derived report: old job/journal and source WAV bytes stay untouched.
        TTL still applies to every prepare/collect operation.
        """
        with self.lock:
            job = self.load(job_id, "render", allow_expired=True)
            if job["phase"] not in ("collected", "needs_review") or not job.get("result"):
                raise ValueError("Collect this render before loudness analysis")
            expected = {k: job["result"]["audio"][k] for k in ("bytes", "sha256")}
            project = self.load(job["project_job_id"], "project_copy", allow_expired=True)
            if (
                file_fingerprint(self.path(project["job_id"], "project.flp"))
                != project["result"]["file"]
                or project["result"]["file"]["sha256"] != job["source_sha256"]
            ):
                raise ValueError("Source project copy changed; analysis provenance needs review")
            result = {
                "job_id": job_id, "analyzed_at": self.now(),
                "source_copy_sha256": job["source_sha256"],
                **self.analyzer.analyze(self.path(job_id, "render.wav"), expected),
            }
            if (
                file_fingerprint(self.path(project["job_id"], "project.flp"))
                != project["result"]["file"]
            ):
                raise ValueError("Source project copy changed during analysis")
            temporary = self.path(job_id, "analysis.tmp")
            atomic_write(self.path(job_id, "analysis.json"),
                         json.dumps(result, allow_nan=False, indent=2), temporary)
            LOG.info("artifact kind=loudness id=%s outcome=%s", job_id, result["status"])
            return result

    def recorded_analysis(self, job_id):
        """Read a derived report for new review checkpoints, verifying its WAV binding."""
        with self.lock:
            path = self.path(job_id, "analysis.json")
            if not path.exists():
                return None
            with path.open("rb") as stream:
                raw = stream.read(16385)
            if len(raw) > 16384:
                raise ValueError("Audio analysis report exceeds supported size")
            result = strict_json(raw.decode("utf-8"), 16384)
            if not isinstance(result, dict) or type(
                result.get("true_peak_or_loudness_measured")
            ) is not bool:
                raise ValueError("Invalid recorded audio analysis report")
            job = self.load(job_id, "render", allow_expired=True)
            expected = {k: job["result"]["audio"][k] for k in ("bytes", "sha256")}
            if (
                result.get("job_id") != job_id or result.get("file") != expected
                or result.get("source_copy_sha256") != job["source_sha256"]
                or file_fingerprint(self.path(job_id, "render.wav")) != expected
            ):
                raise ValueError("Recorded analysis does not match this collected render")
            return result
