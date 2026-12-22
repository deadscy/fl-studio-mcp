from unittest.mock import Mock

import pytest

from flstudio_mcp import controller
from flstudio_mcp.controller import EDIT_OPS, encode_frame
from flstudio_mcp.simulation import SimulatedClient

from .conftest import request


@pytest.fixture
def editable():
    client = SimulatedClient()
    client.controller.now = lambda: 100
    for module, names in [(client.controller.channels,
                           ("setChannelVolume", "setChannelPan", "muteChannel")),
                          (client.controller.mixer,
                           ("setTrackVolume", "setTrackPan", "muteTrack"))]:
        for name in names:
            setattr(module, name, Mock(wraps=getattr(module, name)))
    return client


def arguments(op, index=0):
    control = op.rsplit("_", 1)[-1]
    return {"index": index, "value": {"volume": 0.4375, "pan": -0.375, "mute": True}[control],
            "expected_value": {"volume": 0.8, "pan": 0.0, "mute": False}[control],
            "expected_name": "Simulated channel" if "channel" in op else "Master"}


def setters(client):
    return [getattr(client.controller.channels, name) for name in (
        "setChannelVolume", "setChannelPan", "muteChannel")] + [
        getattr(client.controller.mixer, name) for name in (
            "setTrackVolume", "setTrackPan", "muteTrack")]


@pytest.mark.parametrize("op", EDIT_OPS)
def test_edit_readback_duplicate_and_guarded_restore(editable, op):
    daw = editable.controller
    req = request(op, arguments(op))
    result = daw.handle(req)
    assert result["ok"]
    assert result["result"]["verified"]
    assert result["result"]["observed_value"] == arguments(op)["value"]
    assert result["result"]["previous_value"] == arguments(op)["expected_value"]
    assert daw.handle(req) == result
    assert sum(setter.call_count for setter in setters(editable)) == 1
    restored = daw.handle(request("revert_edit", {"edit_id": result["result"]["edit_id"]},
                                  identity="b" * 32))
    assert restored["ok"]
    assert restored["result"]["observed_value"] == arguments(op)["expected_value"]
    assert len(encode_frame(result)) < 1024
    assert daw.handle(request("revert_edit", {"edit_id": result["result"]["edit_id"]},
                              identity="c" * 32))["error"]["code"] == "edit_not_found"


def test_channel_setter_always_uses_global_index_and_explicit_pickup(editable):
    daw = editable.controller
    for i, op in enumerate(EDIT_OPS[:3]):
        assert daw.handle(request(op, arguments(op), identity=f"{i:032x}"))["ok"]
    daw.channels.setChannelVolume.assert_called_once_with(0, 0.4375, 0, True)
    daw.channels.setChannelPan.assert_called_once_with(0, -0.375, 0, True)
    daw.channels.muteChannel.assert_called_once_with(0, 1, True)


@pytest.mark.parametrize("op", EDIT_OPS)
@pytest.mark.parametrize("mode", ["busy", "playing", "recording"])
def test_edits_refuse_unsafe_transport_states(editable, op, mode):
    daw = editable.controller
    if mode == "busy":
        daw.general.safeToEdit = lambda: False
    else:
        setattr(daw.transport, "is" + mode.title(), lambda: True)
    result = daw.handle(request(op, arguments(op)))
    assert result["error"]["code"] == mode
    assert all(setter.call_count == 0 for setter in setters(editable))


@pytest.mark.parametrize("change", [
    {"index": True}, {"index": -1}, {"index": 0.0}, {"index": "0"},
    {"value": True}, {"value": -0.1}, {"value": 1.1}, {"value": "0.5"},
    {"value": float("nan")}, {"expected_value": float("inf")},
    {"expected_name": None}, {"expected_value": False}, {"extra": 1}])
def test_invalid_edit_request_never_writes(editable, change):
    args = {**arguments("set_channel_volume"), **change}
    result = editable.controller.handle(request("set_channel_volume", args))
    assert result["error"]["code"] == "invalid_request"
    assert not any(setter.called for setter in setters(editable))


@pytest.mark.parametrize("value", [0, 1, -1, "true", None])
def test_mute_requires_boolean_not_toggle_or_coerced_integer(editable, value):
    result = editable.controller.handle(request("set_mixer_mute", {
        **arguments("set_mixer_mute"), "value": value}))
    assert result["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("change,code", [
    ({"index": 1}, "invalid_index"), ({"expected_name": "Other"}, "conflict"),
    ({"expected_value": 0.6}, "conflict")])
def test_stale_or_missing_target_never_writes(editable, change, code):
    result = editable.controller.handle(request("set_channel_volume", {
        **arguments("set_channel_volume"), **change}))
    assert result["error"]["code"] == code
    assert not any(setter.called for setter in setters(editable))


def test_noop_does_not_write_or_create_receipt(editable):
    result = editable.controller.handle(request("set_channel_volume", {
        **arguments("set_channel_volume"), "value": 0.8}))["result"]
    assert not result["changed"] and result["edit_id"] is None
    assert not any(setter.called for setter in setters(editable))


def test_readback_mismatch_never_claims_success_or_auto_retries(editable):
    editable.controller.channels.setChannelVolume = Mock()  # Host ignores setter.
    result = editable.controller.handle(request(
        "set_channel_volume", arguments("set_channel_volume")))
    assert result["error"]["code"] == "verification_failed"
    editable.controller.channels.setChannelVolume.assert_called_once()
    assert not editable.controller.edits


@pytest.mark.parametrize("change", ["name", "value", "count"])
def test_restore_refuses_intervening_user_changes(editable, change):
    daw = editable.controller
    edit_id = daw.handle(request("set_channel_volume", arguments("set_channel_volume")))[
        "result"]["edit_id"]
    if change == "name":
        daw.channels.getChannelName = lambda *args: "Renamed"
    elif change == "value":
        editable.channel_values[0]["volume"] = 0.75
    else:
        daw.channels.channelCount = lambda *args: 2
    result = daw.handle(request("revert_edit", {"edit_id": edit_id}, identity="b" * 32))
    assert result["error"]["code"] == "conflict"
    assert edit_id in daw.edits
    daw.channels.setChannelVolume.assert_called_once()


def test_receipts_are_bounded_and_invalidated_on_project_load(editable, monkeypatch):
    daw = editable.controller
    for i in range(35):
        before = editable.channel_values[0]["volume"]
        result = daw.handle(request("set_channel_volume", {
            **arguments("set_channel_volume"), "expected_value": before,
            "value": 0.25 if before != 0.25 else 0.5}, identity=f"{i:032x}"))
        assert result["ok"]
    assert len(daw.edits) == 32
    monkeypatch.setattr(controller, "_runtime", daw)
    controller.OnProjectLoad(100)
    assert len(daw.edits) == 32
    controller.OnProjectLoad(0)
    assert not daw.edits and not daw.cache


def test_edit_capabilities_require_version_and_actual_functions(editable):
    daw = editable.controller
    daw.general.getVersion = lambda: 32
    assert not any(daw.capabilities()["operations"][op] for op in EDIT_OPS)
    daw.general.getVersion = lambda: 45
    del daw.channels.setChannelVolume
    assert not daw.capabilities()["operations"]["set_channel_volume"]
    assert daw.capabilities()["operations"]["set_channel_pan"]


@pytest.mark.parametrize("op", EDIT_OPS)
def test_delayed_host_readback_completes_without_resending_setter(editable, op):
    daw = editable.controller
    daw.defer_verification = True
    module, setter_name = ((daw.channels, {"volume": "setChannelVolume", "pan": "setChannelPan",
                                           "mute": "muteChannel"}[op.rsplit("_", 1)[1]])
                           if "channel" in op else
                           (daw.mixer, {"volume": "setTrackVolume", "pan": "setTrackPan",
                                        "mute": "muteTrack"}[op.rsplit("_", 1)[1]]))
    setter = Mock()  # Change only becomes visible after another host callback.
    setattr(module, setter_name, setter)
    req = request(op, arguments(op))
    assert daw.handle(req) is None
    assert daw.handle(req) is None
    collision = daw.handle({**req, "args": {**req["args"], "expected_name": "Other"}})
    assert collision["error"]["code"] == "id_collision"
    assert daw.handle({**req, "args": {}})["error"]["code"] == "invalid_request"
    assert daw.flush_pending() is None
    assert daw.handle(request("state", identity="b" * 32))["ok"]
    assert daw.handle(request(op, arguments(op), identity="c" * 32))["error"]["code"] == "busy"
    values = editable.channel_values if "channel" in op else editable.mixer_values
    values[0][op.rsplit("_", 1)[1]] = arguments(op)["value"]
    response = daw.flush_pending()
    assert response["ok"] and response["result"]["verified"]
    assert response["result"]["edit_id"] == req["id"]
    assert daw.handle(req) == response
    setter.assert_called_once()


def test_deferred_timeout_is_error_and_does_not_retry(editable):
    daw = editable.controller
    daw.defer_verification = True
    daw.mixer.muteTrack = Mock()
    assert daw.handle(request("set_mixer_mute", arguments("set_mixer_mute"))) is None
    daw.now = lambda: 101
    result = daw.flush_pending()
    assert result["error"]["code"] == "verification_failed"
    assert not daw.pending and not daw.edits
    daw.mixer.muteTrack.assert_called_once()


def test_idle_sends_only_final_response_and_load_cancels_pending(editable, monkeypatch):
    daw = editable.controller
    daw.defer_verification = True
    daw.mixer.muteTrack = Mock()
    output = []
    from types import SimpleNamespace

    monkeypatch.setattr(controller, "_runtime", daw)
    monkeypatch.setattr(controller, "_device", SimpleNamespace(midiOutSysex=output.append))
    event = SimpleNamespace(sysex=encode_frame(request("set_mixer_mute", arguments(
        "set_mixer_mute"))), handled=False)
    controller.OnSysEx(event)
    assert event.handled and not output
    controller.OnIdle()
    assert not output
    controller.OnProjectLoad(0)
    assert len(output) == 1
    from flstudio_mcp.controller import decode_frame

    assert decode_frame(output[0])["error"]["code"] == "project_changed"
    controller.OnIdle()
    assert len(output) == 1


@pytest.mark.parametrize("mode", ["busy", "playing", "recording"])
def test_restore_respects_transport_guards(editable, mode):
    daw = editable.controller
    edit_id = daw.handle(request("set_channel_volume", arguments("set_channel_volume")))[
        "result"]["edit_id"]
    if mode == "busy":
        daw.general.safeToEdit = lambda: False
    else:
        setattr(daw.transport, "is" + mode.title(), lambda: True)
    result = daw.handle(request("revert_edit", {"edit_id": edit_id}, identity="b" * 32))
    assert result["error"]["code"] == mode
    daw.channels.setChannelVolume.assert_called_once()
