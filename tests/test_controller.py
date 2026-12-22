import json
from types import SimpleNamespace

import pytest

from flstudio_mcp import controller
from flstudio_mcp.controller import (
    HEADER,
    BridgeError,
    decode_frame,
    encode_frame,
    validate_request,
)

from .conftest import request


def test_ascii_wire_roundtrip_with_unicode():
    value = {"text": "Tiếng Việt", "value": 123.45}
    frame = encode_frame(value)
    assert all(byte < 128 for byte in frame[1:-1])
    assert decode_frame(frame) == value


@pytest.mark.parametrize("frame", [
    b"bad", HEADER + b"{}", HEADER + b"[]\xf7", HEADER + b'{"a":1,"a":2}\xf7',
    HEADER + b'{"x":NaN}\xf7', HEADER + b"\xff\xf7",
    HEADER + (b" " * 4096) + b"\xf7", HEADER + b'{"a":\xf7',
])
def test_bad_frames(frame):
    with pytest.raises((ValueError, UnicodeError)):
        decode_frame(frame)


def test_encode_size_and_nonfinite():
    with pytest.raises(ValueError):
        encode_frame({"big": "x" * 4096})
    with pytest.raises(ValueError):
        encode_frame({"bpm": float("nan")})


@pytest.mark.parametrize("bpm", [True, False, "120", None, -1, 9.999, 522.001,
                                  float("nan"), float("inf")])
def test_invalid_bpm_never_calls_setter(daw, bpm):
    result = daw.controller.handle(request("set_tempo", {"bpm": bpm}))
    assert result["error"]["code"] == "invalid_request"
    daw.mixer.setCurrentTempo.assert_not_called()


@pytest.mark.parametrize("bpm", [10, 120.125, 522])
def test_valid_bpm_readback(daw, bpm):
    result = daw.controller.handle(request("set_tempo", {"bpm": bpm}))
    assert result["result"]["observed_bpm"] == bpm
    daw.mixer.setCurrentTempo.assert_called_once_with(float(bpm), 1)


def test_tempo_units_match_api45_and_preserve_fractional_bpm(daw):
    daw.state["bpm"] = 140.125
    assert daw.mixer.getCurrentTempo() == 140125
    assert daw.controller.state()["tempo_bpm"] == 140.125
    assert daw.controller.handle(request("set_tempo", {"bpm": 141.375}))["result"] == {
        "requested_bpm": 141.375, "observed_bpm": 141.375}
    daw.mixer.setCurrentTempo.assert_called_once_with(141.375, 1)


def test_invalid_host_tempo_is_not_returned_as_success(daw):
    daw.mixer.getCurrentTempo.side_effect = None
    daw.mixer.getCurrentTempo.return_value = 140000
    result = daw.controller.handle(request())
    assert result["ok"] is False
    assert result["error"]["code"] == "invalid_state"


def test_unverified_api_version_does_not_enable_tempo(daw):
    daw.state["api"] = 37
    assert daw.controller.capabilities()["operations"]["set_tempo"] is False
    assert daw.controller.handle(request("set_tempo", {"bpm": 121}))["error"]["code"] == (
        "unsupported")
    daw.mixer.setCurrentTempo.assert_not_called()


def test_missing_function_is_reported_not_guessed(daw):
    del daw.mixer.setCurrentTempo
    assert daw.controller.capabilities()["operations"]["set_tempo"] is False
    del daw.general.safeToEdit
    assert daw.controller.capabilities()["operations"]["play"] is False


def test_state(daw):
    result = daw.controller.handle(request())
    assert result["ok"] is True
    assert result["result"] == {"playing": False, "recording": False, "loop_mode": 1,
                                "song_position_normalized": 0.25, "tempo_bpm": 120.0,
                                "api_version": 38}


def test_play_stop_idempotent_and_duplicate_suppression(daw):
    play = request("play")
    assert daw.controller.handle(play)["result"]["playing"] is True
    assert daw.controller.handle(json.loads(json.dumps(play)))["ok"] is True
    assert daw.controller.handle(request("play", identity="b" * 32))["ok"] is True
    daw.transport.start.assert_called_once()
    assert daw.controller.handle(request("stop", identity="c" * 32))["result"]["playing"] is False
    assert daw.controller.handle(request("stop", identity="d" * 32))["ok"] is True
    daw.transport.stop.assert_called_once()


def test_same_id_different_content_is_rejected(daw):
    daw.controller.handle(request("play"))
    assert daw.controller.handle(request("stop"))["error"]["code"] == "id_collision"
    daw.transport.stop.assert_not_called()


@pytest.mark.parametrize("expiry,code", [(99, "expired"), (100, "expired"),
                                         (116, "invalid_request"), (True, "invalid_request")])
def test_deadline_blocks_execution(daw, expiry, code):
    assert daw.controller.handle(request("play", expiry=expiry))["error"]["code"] == code
    daw.transport.start.assert_not_called()


@pytest.mark.parametrize("op", ["play", "stop", "set_tempo"])
def test_busy_host_blocks_all_writes(daw, op):
    daw.state["safe"] = False
    args = {"bpm": 120} if op == "set_tempo" else {}
    assert daw.controller.handle(request(op, args))["error"]["code"] == "busy"
    daw.transport.start.assert_not_called()
    daw.transport.stop.assert_not_called()
    daw.mixer.setCurrentTempo.assert_not_called()


def test_recording_guard(daw):
    daw.state["recording"] = True
    assert daw.controller.handle(request("play"))["error"]["code"] == "recording"
    daw.transport.start.assert_not_called()


def test_no_arbitrary_execution_and_no_extra_args():
    with pytest.raises(BridgeError, match="allowlist"):
        validate_request(request("exec"), now=100)
    with pytest.raises(BridgeError):
        validate_request(request("play", {"code": "danger"}), now=100)


def test_cache_is_bounded(daw):
    for index in range(100):
        daw.controller.handle(request(identity=f"{index:032x}"))
    assert len(daw.controller.cache) == 64


def test_callback_consumes_only_our_requests(daw, monkeypatch):
    output = []
    monkeypatch.setattr(controller, "_runtime", daw.controller)
    monkeypatch.setattr(controller, "_device", SimpleNamespace(midiOutSysex=output.append))
    foreign = SimpleNamespace(sysex=b"\xf0\x7e\x00\xf7", handled=False)
    controller.OnSysEx(foreign)
    assert not foreign.handled
    event = SimpleNamespace(sysex=encode_frame(request()), handled=False)
    controller.OnSysEx(event)
    assert event.handled
    assert decode_frame(output[0])["ok"] is True
    response = SimpleNamespace(sysex=output[0], handled=False)
    controller.OnSysEx(response)
    assert response.handled
    assert len(output) == 1


def test_api_exception_is_not_reported_as_success(daw):
    daw.transport.start.side_effect = RuntimeError("private project data")
    result = daw.controller.handle(request("play"))
    assert result["ok"] is False
    assert result["error"] == {"code": "fl_api_error", "message": "RuntimeError"}
