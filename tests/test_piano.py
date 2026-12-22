import ast
import copy
import json
from types import SimpleNamespace

import pytest
from filelock import Timeout

from flstudio_mcp.piano import IDLE, PianoBridge, strict_json, validate_added, validate_score
from flstudio_mcp.piano_runtime import FIELDS, execute, snapshot
from flstudio_mcp.server import PianoNote, create_server
from flstudio_mcp.simulation import SimulatedClient

EMPTY = {"ppq": 96, "sig": [4, 4], "notes": []}
NOTE = {
    "pitch": 60,
    "time_ticks": 0,
    "length_ticks": 96,
    "velocity": 0.5,
    "pan": 0.25,
    "color": 3,
    "muted": False,
}


class Score:
    PPQ = 96
    tsnum = 4
    tsden = 4

    def __init__(self):
        self.notes = []
        self.deleted = []

    @property
    def noteCount(self):
        return len(self.notes)

    def getNote(self, index):
        return self.notes[index]

    def addNote(self, note):
        self.notes.append(note)
        # FL need not preserve insertion order.
        self.notes.sort(key=lambda n: (n.time, n.number))

    def deleteNote(self, index):
        self.deleted.append(index)
        del self.notes[index]


class Form:
    confirmed = True
    accepted = True
    during_dialog = None

    def __init__(self, *args):
        self.restoreFormValues = True

    def addInputCheckbox(self, name, default):
        assert default is False

    def execute(self):
        assert self.restoreFormValues is False
        if self.during_dialog:
            self.during_dialog()
        return self.accepted

    def getInputValue(self, name):
        return self.confirmed


class LiveClient:
    playing = False
    recording = False

    def request(self, op):
        assert op == "state"
        return {"playing": self.playing, "recording": self.recording}


@pytest.fixture
def bridge(tmp_path):
    bridge = PianoBridge(tmp_path / "scripts", tmp_path / "state", LiveClient(), now=lambda: 100)
    bridge.install()
    return bridge


def test_failed_state_flush_preserves_pending_and_installed_script(bridge, monkeypatch):
    state = bridge.load()
    bridge.save(state)
    before = bridge.state_path.read_bytes()
    script = bridge.script.read_bytes()
    state["pending"] = {"test_uncommitted": True}

    def fail(*_):
        raise OSError("injected fsync failure")

    monkeypatch.setattr("flstudio_mcp.storage.os.fsync", fail)
    with pytest.raises(OSError, match="injected"):
        bridge.save(state)
    assert bridge.state_path.read_bytes() == before
    assert bridge.load()["pending"] is None and bridge.script.read_bytes() == script


@pytest.fixture
def flp():
    return SimpleNamespace(
        score=Score(), Note=SimpleNamespace, ScriptDialog=type("Dialog", (Form,), {})
    )


def accept(bridge, prepared, result):
    response = bridge.accept(prepared["job_id"], json.dumps(result))
    if response["status"] == "awaiting_verification":
        # This helper's in-memory host commits immediately; separate tests simulate delayed drift.
        assert not bridge.load()["edits"].get(prepared["job_id"])
        response = bridge.accept(
            response["job_id"],
            json.dumps(
                {
                    "id": response["job_id"],
                    "status": "read",
                    "score": copy.deepcopy(result["score"]),
                }
            ),
        )
    return response


def read(bridge, flp):
    prepared = bridge.prepare("read", target_label="fixture / pattern 7 / channel 0")
    result = execute(flp, bridge.load()["pending"], now=lambda: 100)
    return accept(bridge, prepared, result)


def append(bridge, flp, source, notes=None):
    prepared = bridge.prepare("append", snapshot_id=source["snapshot_id"], notes=notes or [NOTE])
    result = execute(flp, bridge.load()["pending"], now=lambda: 100)
    return prepared, result


def test_runtime_append_restore_preserves_original_objects_and_markers(bridge, flp):
    # An existing note with group/slide/filter/etc must survive without being recreated.
    row = validate_added([{**NOTE, "pitch": 72, "time_ticks": 240}], EMPTY)[0]
    row[3], row[8], row[11], row[14] = 9, 0.375, True, True
    original = SimpleNamespace(**dict(zip(FIELDS, row)))
    flp.score.notes.append(original)
    flp.score.markers = [object()]
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source, [NOTE, NOTE])
    assert result["status"] == "applied"
    edited = accept(bridge, prepared, result)
    restore = bridge.prepare("restore", edit_id=edited["edit_id"])
    restored = execute(flp, bridge.load()["pending"], now=lambda: 100)
    assert restored["status"] == "applied"
    accept(bridge, restore, restored)
    assert flp.score.notes == [original]
    assert flp.score.getNote(0) is original
    assert len(flp.score.markers) == 1
    assert flp.score.deleted == [1, 0]
    with pytest.raises(ValueError, match="consumed"):
        bridge.prepare("restore", edit_id=edited["edit_id"])
    assert bridge.script.read_text() == IDLE


def test_conflict_and_duplicate_run_never_append_again(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source)
    job = bridge.load()["pending"]
    duplicate = execute(flp, job, now=lambda: 100)
    assert duplicate["status"] == "error" and "conflict" in duplicate["error"]
    assert not duplicate["outcome_unknown"] and flp.score.noteCount == 1
    accept(bridge, prepared, result)
    with pytest.raises(ValueError, match="pending"):
        accept(bridge, prepared, result)


@pytest.mark.parametrize("accepted,confirmed", [(False, True), (True, False)])
def test_dialog_cancel_or_unchecked_confirmation_no_write(bridge, flp, accepted, confirmed):
    source = read(bridge, flp)
    flp.ScriptDialog.accepted = accepted
    flp.ScriptDialog.confirmed = confirmed
    _, result = append(bridge, flp, source)
    assert result["status"] == "cancelled" and flp.score.noteCount == 0


def test_change_during_modal_prevents_write(bridge, flp):
    source = read(bridge, flp)
    flp.ScriptDialog.during_dialog = staticmethod(lambda: setattr(flp.score, "tsnum", 3))
    _, result = append(bridge, flp, source)
    assert result["status"] == "error" and flp.score.noteCount == 0
    assert not result["outcome_unknown"]


def test_expired_script_and_expired_modal_do_not_write(bridge, flp):
    source = read(bridge, flp)
    bridge.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE])
    job = bridge.load()["pending"]
    assert "expired" in execute(flp, job, now=lambda: 401)["error"]
    clock = iter([100, 401])
    assert execute(flp, job, now=lambda: next(clock))["status"] == "error"
    assert flp.score.noteCount == 0


def test_partial_write_failure_is_unknown_and_does_not_auto_retry(bridge, flp):
    source = read(bridge, flp)
    bridge.prepare("append", snapshot_id=source["snapshot_id"], notes=[NOTE, NOTE])
    original_add = flp.score.addNote

    def broken(note):
        if flp.score.noteCount:
            raise RuntimeError("host failure")
        original_add(note)

    flp.score.addNote = broken
    result = execute(flp, bridge.load()["pending"], now=lambda: 100)
    assert result["outcome_unknown"] and flp.score.noteCount == 1
    assert result["status"] == "error"


def test_changed_score_refuses_restore(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source)
    edited = accept(bridge, prepared, result)
    bridge.prepare("restore", edit_id=edited["edit_id"])
    flp.score.notes[0].velocity = 0.75
    result = execute(flp, bridge.load()["pending"], now=lambda: 100)
    assert "conflict" in result["error"] and flp.score.noteCount == 1


@pytest.mark.parametrize("playing,recording", [(True, False), (False, True)])
def test_live_preflight_guards(bridge, playing, recording):
    bridge.client.playing, bridge.client.recording = playing, recording
    with pytest.raises(ValueError, match="stopped"):
        bridge.prepare("read", target_label="fixture")


def test_no_live_client_and_simulation_are_rejected(bridge):
    bridge.client = None
    with pytest.raises(ValueError, match="Live MIDI"):
        bridge.prepare("read", target_label="fixture")
    bridge.client = SimulatedClient()
    with pytest.raises(ValueError, match="live FL"):
        bridge.prepare("read", target_label="fixture")


@pytest.mark.parametrize("payload", ['{"a":1,"a":2}', '{"a":NaN}', "[]" * 9000])
def test_bad_json(payload):
    with pytest.raises(ValueError):
        strict_json(payload)


@pytest.mark.parametrize(
    "key,value",
    [
        ("pitch", True),
        ("time_ticks", 0.5),
        ("length_ticks", 0),
        ("velocity", float("inf")),
        ("pan", -0.1),
        ("color", 16),
        ("muted", 1),
        ("pitch", 128),
        ("time_ticks", 2147483647),
    ],
)
def test_strict_note_validation(key, value):
    with pytest.raises(ValueError):
        validate_added([{**NOTE, key: value}], EMPTY)
    if key != "time_ticks" or value != 2147483647:
        with pytest.raises(ValueError):
            PianoNote.model_validate({**NOTE, key: value})


def test_note_limit_and_integer_tick_limit(bridge, flp):
    row = validate_added([NOTE], EMPTY)[0]
    with pytest.raises(ValueError):
        validate_score({**EMPTY, "notes": [row] * 9})
    flp.score.notes = [SimpleNamespace(**dict(zip(FIELDS, row))) for _ in range(9)]
    job = {"id": "x", "action": "read", "expires_at": 400}
    result = execute(flp, job, now=lambda: 100)
    assert "score_too_large" in result["error"] and not result["outcome_unknown"]


def test_prepare_is_data_only_escaped_and_not_execution(bridge):
    label = "' ); __import__('os').remove('x') #"
    result = bridge.prepare("read", target_label=label)
    assert result["executed"] is False
    content = bridge.script.read_text(encoding="utf-8")
    tree = ast.parse(content)
    # Embedded request is a literal string passed to JSON, never substituted as Python code.
    call = tree.body[-1].value
    assert json.loads(call.args[1].args[0].value)["target_label"] == label
    assert "eval(" not in content and "import os" not in content
    assert "result_file" not in json.loads(call.args[1].args[0].value)
    assert bridge.load()["pending"]["id"] == result["job_id"]


def test_pending_and_process_lock_serialize_servers(bridge):
    bridge.prepare("read", target_label="fixture")
    with pytest.raises(ValueError, match="Pending"):
        bridge.prepare("read", target_label="fixture")
    other = PianoBridge(bridge.root, bridge.state_dir, bridge.client)
    other.lock.timeout = 0
    with bridge.lock:
        with pytest.raises(Timeout):
            other.status()


def test_wrong_result_or_score_is_not_accepted(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source)
    with pytest.raises(ValueError, match="match pending"):
        bridge.accept("wrong", json.dumps(result))
    wrong = copy.deepcopy(result)
    wrong["score"]["notes"][0][0] = 62
    with pytest.raises(ValueError):
        accept(bridge, prepared, wrong)
    assert bridge.load()["pending"]
    accepted = accept(bridge, prepared, result)
    assert accepted["verification_source"] == "assisted_ui"
    assert accepted["target_machine_verified"] is False


def test_cancel_retire_and_modified_script_preservation(bridge):
    prepared = bridge.prepare("read", target_label="fixture")
    with pytest.raises(ValueError):
        bridge.cancel("wrong")
    assert bridge.cancel(prepared["job_id"])["outcome_unknown"] is True
    assert bridge.script.read_text() == IDLE
    bridge.script.write_text("user modified", encoding="utf-8")
    for operation in (bridge.install, bridge.uninstall):
        with pytest.raises(ValueError, match="preserved"):
            operation()
    assert bridge.script.read_text() == "user modified"


def test_install_uninstall_preserve_unrelated_and_state(bridge, flp):
    read(bridge, flp)
    unrelated = bridge.root / "CodexAgent.pyscript"
    unrelated.write_text("user script", encoding="utf-8")
    bridge.install()
    bridge.uninstall()
    assert unrelated.read_text() == "user script"
    assert bridge.state_path.exists()
    assert not bridge.script.exists()


def test_full_snapshot_tracks_all_properties_and_order(flp):
    rows = validate_added([NOTE, {**NOTE, "pitch": 72}], EMPTY)
    flp.score.notes = [SimpleNamespace(**dict(zip(FIELDS, row))) for row in reversed(rows)]
    observed = snapshot(flp)
    assert observed["notes"] == rows
    assert len(rows[0]) == 16


def test_fl_filter_quantization_after_script_does_not_break_receipt(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source)
    edited = accept(bridge, prepared, result)
    flp.score.notes[0].fcut = 128 / 255
    flp.score.notes[0].fres = 128 / 255
    assert snapshot(flp) == edited["score"]
    bridge.prepare("restore", edit_id=edited["edit_id"])
    assert execute(flp, bridge.load()["pending"], now=lambda: 100)["status"] == "applied"


def test_one_committed_filter_step_still_conflicts(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source)
    edited = accept(bridge, prepared, result)
    bridge.prepare("restore", edit_id=edited["edit_id"])
    flp.score.notes[0].fcut = 129 / 255
    result = execute(flp, bridge.load()["pending"], now=lambda: 100)
    assert "conflict" in result["error"] and not flp.score.deleted


def test_velocity_and_pan_committed_steps_survive_independent_read(bridge, flp):
    source = read(bridge, flp)
    prepared, result = append(bridge, flp, source, [{**NOTE, "velocity": 0.8, "pan": 0.37}])
    edited = accept(bridge, prepared, result)
    assert edited["score"]["notes"][0][4:6] == [0.367188, 0.796875]
    flp.score.notes[0].velocity = 102 / 128
    flp.score.notes[0].pan = 47 / 128
    assert snapshot(flp) == edited["score"]
    bridge.prepare("restore", edit_id=edited["edit_id"])
    assert execute(flp, bridge.load()["pending"], now=lambda: 100)["status"] == "applied"


def test_restart_preserves_pending_and_install_does_not_replace_it(bridge):
    prepared = bridge.prepare("read", target_label="fixture")
    content = bridge.script.read_bytes()
    restarted = PianoBridge(bridge.root, bridge.state_dir, bridge.client)
    assert restarted.status()["pending"]["id"] == prepared["job_id"]
    restarted.install()
    assert bridge.script.read_bytes() == content


def test_fail_closed_when_transport_flags_missing(bridge):
    bridge.client = SimpleNamespace(request=lambda op: {})
    with pytest.raises(ValueError, match="stopped"):
        bridge.prepare("read", target_label="fixture")


def test_failure_result_types_cannot_hide_unknown_outcome(bridge):
    prepared = bridge.prepare("read", target_label="fixture")
    wrong = {
        "id": prepared["job_id"],
        "status": "error",
        "error": "host failed",
        "outcome_unknown": "false",
    }
    with pytest.raises(ValueError, match="types"):
        accept(bridge, prepared, wrong)
    wrong["outcome_unknown"] = True
    assert accept(bridge, prepared, wrong)["outcome_unknown"] is True


def test_state_bound_and_reload_beyond_ui_json_size(bridge):
    state = bridge.load()
    row = validate_added([NOTE], EMPTY)[0]
    for i in range(40):
        state["snapshots"][str(i)] = {
            "target_label": "fixture" * 25,
            "score": {**EMPTY, "notes": [row] * 8},
        }
    bridge.save(state)
    assert bridge.state_path.stat().st_size > 16000
    assert len(bridge.load()["snapshots"]) == 32


def test_mcp_assisted_tools_call_real_bridge_without_claiming_execution(bridge, flp):
    import asyncio

    async def run():
        mcp = create_server(SimulatedClient(), bridge)
        raw = await mcp.call_tool("fl_piano_prepare_read", {"target_label": "fixture"})
        prepared = json.loads(raw[0].text)
        assert prepared["executed"] is False
        result = execute(flp, bridge.load()["pending"], now=lambda: 100)
        raw = await mcp.call_tool(
            "fl_piano_accept_result",
            {"job_id": prepared["job_id"], "result_json": json.dumps(result)},
        )
        source = json.loads(raw[0].text)
        raw = await mcp.call_tool(
            "fl_piano_prepare_append", {"snapshot_id": source["snapshot_id"], "notes": [NOTE]}
        )
        assert json.loads(raw[0].text)["executed"] is False

    asyncio.run(run())
