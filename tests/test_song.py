import copy
import json
import struct
import wave
from types import SimpleNamespace

import pytest
from filelock import FileLock
from pydantic import ValidationError

from flstudio_mcp.artifacts import ArtifactBridge
from flstudio_mcp.piano import validate_added
from flstudio_mcp.song import SongWorkflow, validate_plan


@pytest.fixture
def plan():
    return {
        "label": "g-test",
        "tempo_bpm": 120.0,
        "ppq": 96,
        "voices": [
            {
                "role": "keys",
                "channel": 0,
                "name": "Keys",
                "mixer": 1,
                "mixer_name": "Keys bus",
                "volume": 0.5,
            }
        ],
        "patterns": [
            {
                "slot": 10,
                "name": "G Keys",
                "bars": 4,
                "parts": [
                    {
                        "role": "keys",
                        "notes": [{"pitch": 60, "time_ticks": 0, "length_ticks": 1536}],
                    }
                ],
            }
        ],
        "sections": [
            {"name": purpose, "purpose": purpose, "pattern": 10}
            for purpose in ("intro", "main", "variation", "outro")
        ],
    }


class Host:
    def __init__(self):
        self.state = {
            "project_title": "",
            "changed_flag": 0,
            "mode": 1,
            "playing": False,
            "recording": False,
            "position_ticks": 0,
            "song_length_ticks": 6143,
            "song_length_ms": 31995,
            "ppq": 96,
            "ticks_per_bar": 384,
            "selection_start_raw": -1,
            "selection_end_raw": -1,
        }
        self.calls = []
        self.volume = 0.5

    def request(self, op, args):
        self.calls.append((op, args))
        if op == "read_arrangement":
            return {"state": copy.deepcopy(self.state), "token": "0" * 64}
        if op == "state":
            return {
                "tempo_bpm": 120.0,
                "playing": self.state["playing"],
                "recording": self.state["recording"],
            }
        if op == "list_channels":
            return {
                "items": [
                    {
                        "index": 0,
                        "name": "Keys",
                        "target_mixer_index": 1,
                        "volume_normalized": self.volume,
                        "pan": 0,
                        "muted": False,
                    }
                ]
            }
        if op == "list_mixer":
            return {"items": [{"index": 1, "name": "Keys bus", "muted": False}]}
        if op == "read_target":
            return {"state": {"name": "G Keys", "default": False}}
        raise AssertionError("Unexpected operation: " + op)


@pytest.fixture
def flow(tmp_path):
    client = Host()
    piano = SimpleNamespace(lock=FileLock(str(tmp_path / "piano.lock")), snapshots={})
    piano.load = lambda: {"snapshots": piano.snapshots}
    artifacts = ArtifactBridge(tmp_path / "artifacts", client, now=lambda: 100)
    return SongWorkflow(tmp_path / "songs", client, piano, artifacts, now=lambda: 100)


@pytest.mark.parametrize("failure", ["fsync", "replace"])
def test_failed_commit_keeps_last_revision_and_pending_work(flow, plan, monkeypatch, failure):
    state = begin(flow, flow.create(plan))
    expected = flow.status(state["workflow_id"])
    path = flow.path(state["workflow_id"])
    before = path.read_bytes()

    def fail(*_):
        raise OSError("injected storage failure")

    with monkeypatch.context() as patch:
        patch.setattr("flstudio_mcp.storage.os." + failure, fail)
        with pytest.raises(OSError, match="injected storage"):
            flow.recover(state["workflow_id"], state["revision"], "observe")
    assert path.read_bytes() == before
    restarted = SongWorkflow(flow.root, flow.client, flow.piano, flow.artifacts)
    assert restarted.status(state["workflow_id"]) == expected
    assert restarted.status(state["workflow_id"])["pending"] is not None


def test_corrupt_canonical_does_not_promote_temporary_or_write_to_daw(flow, plan):
    state = begin(flow, flow.create(plan))
    path = flow.path(state["workflow_id"])
    path.with_name("workflow.tmp").write_bytes(path.read_bytes())
    path.write_text('{"truncated":')
    flow.client.calls.clear()
    with pytest.raises(ValueError):
        flow.status(state["workflow_id"])
    assert not flow.list()["items"][0]["readable"]
    assert not flow.client.calls
    assert path.read_text() == '{"truncated":'


def test_two_instances_reject_stale_revision_without_losing_pending(flow, plan):
    state = flow.create(plan)
    other = SongWorkflow(flow.root, flow.client, flow.piano, flow.artifacts)
    pending = begin(flow, state)
    with pytest.raises(ValueError, match="revision"):
        other.begin(state["workflow_id"], state["revision"], state["next_step"])
    assert other.status(state["workflow_id"]) == flow.status(pending["workflow_id"])


def begin(flow, state):
    return flow.begin(state["workflow_id"], state["revision"], state["next_step"])


def checkpoint(flow, state, **evidence):
    return flow.checkpoint(
        state["workflow_id"],
        state["revision"],
        state["pending"]["attempt_id"],
        {"ui_observation": "Observed intended target and stopped/Record off.", **evidence},
    )


def pattern_snapshot(flow, state, plan):
    notes = plan["patterns"][0]["parts"][0]["notes"]
    from flstudio_mcp.song_models import SongPlan

    normalized = SongPlan.model_validate(plan).patterns[0].parts[0].notes
    score = {"ppq": 96, "sig": [4, 4], "notes": []}
    score["notes"] = validate_added([n.model_dump() for n in normalized], score, 512)
    assert len(score["notes"]) == len(notes)
    identity = "1" * 32
    flow.piano.snapshots[identity] = {
        "target_label": f"{state['workflow_id']}:{state['pending']['attempt_id']}:10:keys",
        "score": score,
    }
    return {"keys": identity}


def through_arrangement(flow, plan):
    state = checkpoint(flow, begin(flow, flow.create(plan)))
    state = begin(flow, state)
    state = checkpoint(flow, state, piano_snapshots=pattern_snapshot(flow, state, plan))
    return checkpoint(flow, begin(flow, state))


def test_plan_validation_offsets_pure_and_bounded(plan):
    result = validate_plan(plan)
    assert result["bars"] == 16 and result["estimated_seconds"] == 32
    assert [s["start_bar"] for s in result["arrangement"]] == [1, 5, 9, 13]
    assert not result["executed"] and not result["target_machine_verified"]


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update(tempo_bpm=True),
        lambda p: p.update(ppq=96.5),
        lambda p: p.update(unexpected=True),
        lambda p: p["voices"].append(copy.deepcopy(p["voices"][0])),
        lambda p: p["sections"][0].update(pattern=999),
        lambda p: p["sections"][0].update(repeats=32),
        lambda p: p["sections"][0].update(purpose="main"),
        lambda p: p["patterns"][0]["parts"][0]["notes"][0].update(length_ticks=1537),
        lambda p: p["patterns"][0]["parts"][0].update(steps=[False] * 64),
        lambda p: p["patterns"][0]["parts"][0].update(notes=None, steps=[False] * 16),
        lambda p: p["patterns"][0]["parts"][0].update(role="unknown"),
        lambda p: p["voices"][0].update(name="bad\nname"),
    ],
)
def test_bad_plans_refused(plan, change):
    change(plan)
    with pytest.raises((ValidationError, ValueError)):
        validate_plan(plan)


def test_pending_survives_restart_revision_order_and_no_replay(flow, plan):
    state = flow.create(plan)
    with pytest.raises(ValueError, match="dependency"):
        flow.begin(state["workflow_id"], state["revision"], "render")
    pending = begin(flow, state)
    assert not pending["executed"]
    other = SongWorkflow(flow.root, flow.client, flow.piano, flow.artifacts)
    assert other.status(state["workflow_id"])["pending"] == pending["pending"]
    with pytest.raises(ValueError, match="revision"):
        begin(other, state)
    with pytest.raises(ValueError, match="Pending"):
        begin(other, pending)
    recovered = other.recover(pending["workflow_id"], pending["revision"], "observe")
    assert not recovered["retry_permitted"] and recovered["pending"] == pending["pending"]
    state = checkpoint(other, recovered)
    assert state["next_step"] == "pattern:10"
    assert {op for op, _ in flow.client.calls} <= {
        "read_arrangement",
        "state",
        "list_channels",
        "list_mixer",
    }


def test_failed_checkpoint_persists_pending_and_requires_new_revision(flow, plan):
    state = begin(flow, flow.create(plan))
    flow.client.volume = 0.1
    with pytest.raises(ValueError, match="mix differs"):
        checkpoint(flow, state)
    current = flow.status(state["workflow_id"])
    assert current["revision"] == state["revision"] + 1 and current["pending"] == state["pending"]
    with pytest.raises(ValueError, match="revision"):
        checkpoint(flow, state)
    flow.client.volume = 0.5
    assert checkpoint(flow, current)["next_step"] == "pattern:10"


def test_piano_snapshot_label_content_and_timebase_checked(flow, plan):
    state = begin(flow, checkpoint(flow, begin(flow, flow.create(plan))))
    evidence = pattern_snapshot(flow, state, plan)
    flow.piano.snapshots[evidence["keys"]]["target_label"] = "old target"
    with pytest.raises(ValueError, match="label"):
        checkpoint(flow, state, piano_snapshots=evidence)
    state = flow.status(state["workflow_id"])
    evidence = pattern_snapshot(flow, state, plan)
    flow.piano.snapshots[evidence["keys"]]["score"]["notes"][0][0] = 61
    with pytest.raises(ValueError, match="content differs"):
        checkpoint(flow, state, piano_snapshots=evidence)
    state = flow.status(state["workflow_id"])
    evidence = pattern_snapshot(flow, state, plan)
    assert checkpoint(flow, state, piano_snapshots=evidence)["next_step"] == "arrangement"


@pytest.mark.parametrize("with_analysis", [False, True])
def test_full_pipeline_review_requires_explicit_listening_and_output_hash(
    flow, plan, with_analysis,
):
    state = begin(flow, through_arrangement(flow, plan))
    saved = flow.artifacts.prepare_project_copy("test")
    flow.artifacts.path(saved["job_id"], "project.flp").write_bytes(b"test bytes; not a real FLP")
    flow.artifacts.collect_project_copy(saved["job_id"])
    state = checkpoint(flow, state, project_job_id=saved["job_id"])
    state = checkpoint(
        flow,
        begin(flow, state),
        project_job_id=saved["job_id"],
        ui_observation="Opened copy " + saved["save_as_path"],
    )
    state = begin(flow, state)
    rendered = flow.artifacts.prepare_render(saved["job_id"], 8000, 1, 2.0)
    with wave.open(str(flow.artifacts.path(rendered["job_id"], "render.wav")), "wb") as output:
        output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        output.writeframes(struct.pack("<h", 1000) * 256000)
    flow.artifacts.collect_render(rendered["job_id"])
    job = flow.artifacts.load(rendered["job_id"], "render")
    job["expected"]["render_scope"] = "selection"
    flow.artifacts.store(job)
    with pytest.raises(ValueError, match="whole-song"):
        checkpoint(flow, state, render_job_id=rendered["job_id"])
    state = flow.status(state["workflow_id"])
    assert state["pending"] is not None
    job["expected"]["render_scope"] = "song"
    flow.artifacts.store(job)
    state = checkpoint(flow, state, render_job_id=rendered["job_id"])
    if with_analysis:
        job = flow.artifacts.load(rendered["job_id"], "render")
        report = {"job_id": job["job_id"],
                  "source_copy_sha256": job["source_sha256"],
                  "file": {k: job["result"]["audio"][k] for k in ("bytes", "sha256")},
                  "true_peak_or_loudness_measured": True, "unit_only": True}
        flow.artifacts.path(job["job_id"], "analysis.json").write_text(json.dumps(report))
    state = checkpoint(flow, begin(flow, state))
    assert state["phase"] == "awaiting_listening" and state["pending"]
    state = checkpoint(flow, state, listening="needs_review")
    assert state["phase"] == "needs_review"
    state = checkpoint(flow, state, listening="passed")
    assert state["phase"] == "completed" and state["pending"] is None
    assert all(s["status"] == "verified" for s in state["steps"])
    assert not state["target_machine_verified"]
    review = next(s["result"] for s in state["steps"] if s["id"] == "review")
    assert review["true_peak_or_loudness_measured"] is with_analysis
    assert (review["audio_analysis"] is not None) is with_analysis
    with pytest.raises(ValueError, match="closed"):
        flow.recover(state["workflow_id"], state["revision"], "observe")


def test_guard_bad_evidence_abandon_and_damage_detection(flow, plan):
    flow.client.state["recording"] = True
    with pytest.raises(ValueError, match="Record off"):
        flow.create(plan)
    flow.client.state["recording"] = False
    state = begin(flow, flow.create(plan))
    with pytest.raises(ValueError, match="fields do not apply"):
        checkpoint(flow, state, render_job_id="1" * 32)
    state = flow.status(state["workflow_id"])
    state = flow.recover(state["workflow_id"], state["revision"], "abandon")
    assert state["phase"] == "abandoned" and state["pending"] is not None
    path = flow.path(state["workflow_id"])
    data = json.loads(path.read_text())
    data["phase"] = "completed"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum"):
        flow.status(state["workflow_id"])
    with pytest.raises(ValueError):
        flow.status("../outside")


def test_step_pages_and_mismatch_never_writes(flow, plan):
    part = plan["patterns"][0]["parts"][0]
    part.update(notes=None, steps=[i % 4 == 0 for i in range(64)])
    original = flow.client.request
    mismatch = [True]

    def request(op, args):
        if op != "read_steps":
            return original(op, args)
        assert args["length"] == 16
        steps = part["steps"][args["start"] : args["start"] + 16]
        if mismatch[0] and args["start"] == 48:
            steps[0] = not steps[0]
        flow.client.calls.append((op, args))
        return {"state": {"assigned": True, "steps": steps}}

    flow.client.request = request
    state = begin(flow, checkpoint(flow, begin(flow, flow.create(plan))))
    with pytest.raises(ValueError, match="Step content"):
        checkpoint(flow, state)
    mismatch[0] = False
    state = checkpoint(flow, flow.status(state["workflow_id"]))
    assert state["next_step"] == "arrangement"
    assert [v["start"] for op, v in flow.client.calls if op == "read_steps"] == [0, 16, 32, 48] * 2


def test_large_score_comparison_not_limited_by_existing_notes(flow, plan):
    note = plan["patterns"][0]["parts"][0]["notes"][0]
    note["length_ticks"] = 1
    plan["patterns"][0]["parts"][0]["notes"] = [copy.deepcopy(note) for _ in range(512)]
    state = begin(flow, checkpoint(flow, begin(flow, flow.create(plan))))
    evidence = pattern_snapshot(flow, state, plan)
    assert checkpoint(flow, state, piano_snapshots=evidence)["next_step"] == "arrangement"


def test_tempo_length_timebase_and_missing_journal_fields(flow, plan):
    state = through_arrangement(flow, plan)
    state = begin(flow, state)
    flow.client.state["ppq"] = 192
    with pytest.raises(ValueError, match="timebase"):
        checkpoint(flow, state)
    state = flow.status(state["workflow_id"])
    flow.client.state["ppq"] = 96
    flow.client.state["song_length_ticks"] = 3000
    with pytest.raises(ValueError, match="length"):
        checkpoint(flow, state)
    path = flow.path(state["workflow_id"])
    path.write_text("{}")
    with pytest.raises(ValueError, match="fields"):
        flow.status(state["workflow_id"])


def test_registry_discovery_pagination_and_damaged_entry(flow, plan):
    first = flow.create(plan)
    second = flow.create(plan)
    registry = flow.list(0, 1)
    assert registry["total"] == 2 and registry["next_start"] == 1
    rows = registry["items"] + flow.list(1, 1)["items"]
    assert {r["workflow_id"] for r in rows} == {first["workflow_id"], second["workflow_id"]}
    flow.path(second["workflow_id"]).write_text("{}")
    assert sum(not r["readable"] for r in flow.list()["items"]) == 1
    with pytest.raises(ValueError):
        flow.list(True, 1)
