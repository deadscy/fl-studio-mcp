import copy
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from flstudio_mcp.piano import IDLE, PianoBridge, make_plan, planned_score, validate_added
from flstudio_mcp.piano_runtime import FIELDS, run, snapshot
from tests.test_piano import EMPTY, NOTE, Form, LiveClient, Score


@pytest.fixture
def host():
    return SimpleNamespace(
        score=Score(),
        Note=SimpleNamespace,
        ScriptDialog=type("Dialog", (Form,), {}),
        Utils=SimpleNamespace(log=Mock(), ShowMessage=Mock()),
    )


@pytest.fixture
def service(tmp_path):
    service = PianoBridge(
        tmp_path / "scripts", tmp_path / "state", LiveClient(), now=lambda: 100, result_mode="file"
    )
    service.install()
    return service


def runtime_job(service):
    job = copy.deepcopy(service.load()["pending"])
    job["result_file"] = str(service.result_path)
    job["expires_at"] = 9999999999  # External and fake host clocks deliberately differ in tests.
    return job


def run_collect(service, host, prepared, finish=True):
    run(host, runtime_job(service))
    result = service.collect(prepared["job_id"])
    if finish and result["status"] == "awaiting_verification":
        assert not service.load()["edits"].get(prepared["job_id"])
        run(host, runtime_job(service))
        result = service.collect(result["job_id"])
    return result


def read(service, host):
    return run_collect(service, host, service.prepare("read", target_label="fixture / 7 / Kick"))


def append(service, host, source, notes=None):
    return run_collect(
        service,
        host,
        service.prepare("append", snapshot_id=source["snapshot_id"], notes=notes or [NOTE]),
    )


def test_file_handshake_and_actual_runtime_result(service, host):
    assert not service.status()["file_channel_verified"]
    with pytest.raises(ValueError, match="verify the host"):
        service.prepare("append", snapshot_id="unknown", notes=[NOTE])
    result = read(service, host)
    assert result["score"] == EMPTY and result["verification_source"] == "fl_file"
    assert service.status()["file_channel_verified"]
    assert host.Utils.ShowMessage.call_count == 0


def test_receipt_requires_distinct_post_commit_execution(service, host):
    source = read(service, host)
    prepared = service.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE])
    stage = run_collect(service, host, prepared, finish=False)
    assert stage["status"] == "awaiting_verification" and "edit_id" not in stage
    assert service.load()["edits"] == {}
    assert stage["job_id"] != prepared["job_id"]
    # Old immediate response cannot masquerade as a verification response.
    service.result_path.write_text(
        json.dumps({"id": prepared["job_id"], "status": "read", "score": snapshot(host)})
    )
    with pytest.raises(ValueError, match="nonce"):
        service.collect(stage["job_id"])


def test_mismatch_after_host_commit_has_no_success_receipt(service, host):
    source = read(service, host)
    prepared = service.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE])
    stage = run_collect(service, host, prepared, finish=False)
    host.score.notes[0].number = 72
    result = run_collect(service, host, stage)
    assert result["status"] == "verification_failed" and result["outcome_unknown"]
    assert not service.load()["edits"] and service.load()["pending"] is None
    assert service.load()["incidents"][prepared["job_id"]]["before"] == EMPTY


def test_edit_delete_and_reverse_preserve_complex_unmodified_properties(service, host):
    rows = validate_added([NOTE, {**NOTE, "pitch": 72, "time_ticks": 192}], EMPTY)
    rows[0][3], rows[0][11], rows[0][12], rows[0][15] = 4, True, True, 3
    original = [SimpleNamespace(**dict(zip(FIELDS, row))) for row in rows]
    host.score.notes = original.copy()
    source = read(service, host)
    edited = run_collect(
        service,
        host,
        service.prepare(
            "edit",
            snapshot_id=source["snapshot_id"],
            changes=[
                {
                    "note_index": 0,
                    "pitch": 76,
                    "time_ticks": 384,
                    "length_ticks": 48,
                    "velocity": 0.8,
                    "pan": 0.37,
                    "muted": True,
                    "color": 9,
                },
                {"note_index": 1, "pitch": 48},
            ],
        ),
    )
    assert edited["post_commit_verified"]
    assert host.score.notes[0] is original[0] and host.score.notes[1] is original[1]
    assert (original[0].group, original[0].slide, original[0].porta, original[0].repeats) == (
        4,
        True,
        True,
        3,
    )
    after_edit = snapshot(host)
    deleted = run_collect(
        service,
        host,
        service.prepare("delete", snapshot_id=edited["snapshot_id"], note_indices=[0]),
    )
    assert host.score.noteCount == 1
    restored_delete = run_collect(
        service, host, service.prepare("restore", edit_id=deleted["edit_id"])
    )
    assert restored_delete["score"] == after_edit
    restored_edit = run_collect(
        service, host, service.prepare("restore", edit_id=edited["edit_id"])
    )
    assert restored_edit["score"] == source["score"]


def test_noop_edit_checks_actual_score_but_creates_no_receipt(service, host):
    source = append(service, host, read(service, host))
    result = run_collect(
        service,
        host,
        service.prepare(
            "edit", snapshot_id=source["snapshot_id"], changes=[{"note_index": 0, "pitch": 60}]
        ),
    )
    assert result["changed"] is False and result["edit_id"] is None


def test_claim_survives_duplicate_run_and_undo_to_before(service, host):
    source = read(service, host)
    service.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE])
    job = runtime_job(service)
    run(host, job)
    assert host.score.noteCount == 1
    host.score.notes.clear()  # Simulate undo before external collection.
    run(host, job)
    assert host.score.noteCount == 0  # Durable claim, not merely score comparison.
    assert json.loads(service.result_path.read_text())["status"] == "applied"


@pytest.mark.parametrize("status", ["executing", "retired"])
def test_crash_or_retired_claim_cannot_execute_again(service, host, status):
    source = read(service, host)
    prepared = service.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE])
    job = runtime_job(service)
    service.result_path.write_text(json.dumps({"id": prepared["job_id"], "status": status}))
    run(host, job)
    assert host.score.noteCount == 0


def test_cannot_claim_unwritable_file_before_mutation(service, host):
    read(service, host)
    job = {"id": "x", "action": "append", "result_file": str(service.root / "absent" / "file")}
    run(host, job)
    assert host.score.noteCount == 0 and host.Utils.ShowMessage.called


def test_file_partial_json_pending_and_executing_results(service, host):
    prepared = service.prepare("read", target_label="fixture")
    assert service.collect(prepared["job_id"])["status"] == "awaiting_fl"
    service.result_path.write_text('{"id":')
    assert service.collect(prepared["job_id"])["status"] == "incomplete_result"
    service.result_path.write_text(json.dumps({"id": prepared["job_id"], "status": "executing"}))
    result = service.collect(prepared["job_id"])
    assert result["status"] == "executing" and result["outcome_unknown"]
    with pytest.raises(ValueError, match="injection"):
        service.accept(prepared["job_id"], "{}")


def test_large_score_512_boundary_and_restore(service, host):
    source = read(service, host)
    notes = [{**NOTE, "pitch": i % 128, "time_ticks": i * 24} for i in range(512)]
    edited = append(service, host, source, notes)
    assert len(edited["score"]["notes"]) == 512
    with pytest.raises(ValueError, match="limit"):
        service.prepare("append", snapshot_id=edited["snapshot_id"], notes=[NOTE])
    restored = run_collect(service, host, service.prepare("restore", edit_id=edited["edit_id"]))
    assert restored["score"] == EMPTY


@pytest.mark.parametrize(
    "action,changes",
    [
        ("edit", [{"note_index": True, "pitch": 61}]),
        ("edit", [{"note_index": 0}]),
        ("edit", [{"note_index": 0, "unknown": 1}]),
        ("edit", [{"note_index": 0, "pan": None}]),
        ("edit", [{"note_index": 0, "pitch": True}]),
        ("edit", [{"note_index": 0, "length_ticks": 0}]),
        ("edit", [{"note_index": 0, "muted": 1}]),
        ("edit", [{"note_index": 1, "pitch": 61}]),
        ("delete", [0, 0]),
        ("delete", [True]),
        ("delete", [-1]),
        ("delete", [1]),
    ],
)
def test_bad_plans_rejected_before_any_file_or_daw_mutation(action, changes):
    before = {**EMPTY, "notes": validate_added([NOTE], EMPTY)}
    with pytest.raises(ValueError):
        make_plan(before, action, changes)


def test_existing_extension_pitch_and_step_length_can_keep_values():
    rows = validate_added([NOTE], EMPTY)
    rows[0][0], rows[0][2] = 131, 0
    before = {**EMPTY, "notes": rows}
    desired = planned_score(before, make_plan(before, "edit", [{"note_index": 0, "muted": True}]))
    assert desired["notes"][0][0:3] == [131, 0, 0]
    assert desired["notes"][0][13] is True


def test_mode_change_and_result_path_collision_preserve_existing_files(tmp_path):
    root = tmp_path / "scripts"
    root.mkdir()
    result = root / "FL-MCP-C-result.json"
    result.write_text("user data")
    service = PianoBridge(root, tmp_path / "state", LiveClient(), result_mode="file")
    with pytest.raises(ValueError, match="preserved"):
        service.install()
    assert result.read_text() == "user data"


def test_upgrade_preserves_verified_file_channel_snapshots_and_results(service, host):
    read(service, host)
    paths = [service.script, service.manifest, service.state_path, service.result_path]
    before = {p: p.read_bytes() for p in paths}
    assert service.status()["file_channel_verified"]
    assert service.install()["preserved_existing_state"]
    assert all(p.read_bytes() == raw for p, raw in before.items())
    assert service.status()["file_channel_verified"]


def test_uninstall_refuses_pending_job_and_preserves_files(service):
    service.prepare("read", target_label="pending-before-uninstall")
    before = {p: p.read_bytes() for p in [service.script, service.manifest, service.state_path]}
    with pytest.raises(ValueError, match="pending"):
        service.uninstall()
    assert all(p.read_bytes() == raw for p, raw in before.items())


def test_legacy_dialog_receipt_can_be_restored_after_upgrade(service, host):
    source = read(service, host)
    edited = append(service, host, source)
    state = service.load()
    del state["edits"][edited["edit_id"]]["undo"]
    service.save(state)
    result = run_collect(service, host, service.prepare("restore", edit_id=edited["edit_id"]))
    assert result["score"] == EMPTY and service.script.read_text() == IDLE
