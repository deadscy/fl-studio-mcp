from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import encode_frame
from flstudio_mcp.installer import controller_source
from flstudio_mcp.simulation import SimulatedClient

from .conftest import request


@pytest.fixture
def song():
    client = SimulatedClient()
    client.controller.now = lambda: 100
    serial = 0

    def call(op, args=None, error=False):
        nonlocal serial
        serial += 1
        response = client.controller.handle(request(op, args, identity=f"{serial:032x}"))
        if error:
            return response
        assert response["ok"], response
        return response["result"]

    client.call = call
    return client


def test_mode_and_seek_independent_read_restore_and_noop(song):
    before = song.call("read_arrangement")
    mode = song.call("set_playback_mode", {"mode": "pattern", "expected_token": before["token"]})
    assert mode["verified"] and mode["state"]["mode"] == 0
    assert song.call("read_arrangement")["state"] == mode["state"]
    song.call("revert_edit", {"edit_id": mode["edit_id"]})
    assert song.call("read_arrangement") == before
    seek = song.call(
        "set_song_position", {"position_ticks": 384, "expected_token": before["token"]}
    )
    assert song.call("read_arrangement")["state"]["position_ticks"] == 384
    song.call("revert_edit", {"edit_id": seek["edit_id"]})
    assert song.call("read_arrangement") == before
    toggle = song.controller.transport.setLoopMode = Mock()
    result = song.call("set_playback_mode", {"mode": "song", "expected_token": before["token"]})
    assert not result["changed"] and result["edit_id"] is None
    toggle.assert_not_called()


def test_seek_scope_and_external_edit_restore_conflict(song):
    before = song.call("read_arrangement")
    edit = song.call(
        "set_song_position", {"position_ticks": 384, "expected_token": before["token"]}
    )
    song.song["position"] = 500
    assert (
        song.call("revert_edit", {"edit_id": edit["edit_id"]}, True)["error"]["code"] == "conflict"
    )
    song.song["mode"] = 0
    before = song.call("read_arrangement")
    put = song.controller.transport.setSongPos = Mock()
    assert (
        song.call(
            "set_song_position", {"position_ticks": 0, "expected_token": before["token"]}, True
        )["error"]["code"]
        == "invalid_state"
    )
    song.song["mode"] = 1
    before = song.call("read_arrangement")
    assert (
        song.call(
            "set_song_position", {"position_ticks": 3073, "expected_token": before["token"]}, True
        )["error"]["code"]
        == "invalid_state"
    )
    put.assert_not_called()


@pytest.mark.parametrize("guard", ["playing", "recording", "busy"])
def test_stopped_record_and_safe_edit_guards(song, guard):
    if guard == "playing":
        song.playing = True
    elif guard == "recording":
        song.controller.transport.isRecording = lambda: True
    else:
        song.controller.general.safeToEdit = lambda: False
    before = song.call("read_arrangement")
    toggle = song.controller.transport.setLoopMode = Mock()
    result = song.call(
        "set_playback_mode", {"mode": "pattern", "expected_token": before["token"]}, True
    )
    assert result["error"]["code"] == guard
    toggle.assert_not_called()


def test_stale_song_and_load_epoch_tokens_never_toggle(song):
    before = song.call("read_arrangement")
    song.song["length"] += 384
    toggle = song.controller.transport.setLoopMode = Mock()
    assert (
        song.call(
            "set_playback_mode", {"mode": "pattern", "expected_token": before["token"]}, True
        )["error"]["code"]
        == "conflict"
    )
    before = song.call("read_arrangement")
    song.controller.workflow_epoch += 1
    assert (
        song.call(
            "set_playback_mode", {"mode": "pattern", "expected_token": before["token"]}, True
        )["error"]["code"]
        == "conflict"
    )
    toggle.assert_not_called()


def test_playing_guard_precedes_a_moving_snapshot_conflict(song):
    before = song.call("read_arrangement")
    song.playing = True
    song.song["position"] = 192
    toggle = song.controller.transport.setLoopMode = Mock()
    error = song.call(
        "set_playback_mode", {"mode": "pattern", "expected_token": before["token"]}, True
    )
    assert error["error"]["code"] == "playing"
    toggle.assert_not_called()


def test_duplicate_toggle_pending_once_and_timeout_no_receipt(song):
    daw = song.controller
    daw.defer_verification = True
    before = song.call("read_arrangement")
    toggle = Mock(wraps=daw.transport.setLoopMode)
    daw.transport.setLoopMode = toggle
    req = request(
        "set_playback_mode",
        {"mode": "pattern", "expected_token": before["token"]},
        identity="a" * 32,
    )
    assert daw.handle(req) is None and daw.handle(req) is None
    result = daw.flush_pending()
    assert result["ok"] and daw.handle(req) == result and toggle.call_count == 1
    before = song.call("read_arrangement")
    daw.transport.setLoopMode = Mock()  # Host fails to apply toggle.
    req = request(
        "set_playback_mode", {"mode": "song", "expected_token": before["token"]}, identity="b" * 32
    )
    assert daw.handle(req) is None
    assert daw.flush_pending() is None
    daw.now = lambda: 101
    assert daw.flush_pending()["error"]["code"] == "verification_failed"
    assert "b" * 32 not in daw.edits and daw.transport.setLoopMode.call_count == 1


def test_playlist_is_bounded_metadata_and_pages_keep_names(song):
    song.controller.playlist.getTrackName = lambda i: "Nhạc " + str(i) + "界" * 15
    result = song.call("list_playlist_tracks", {"start": 1, "limit": 16})
    assert result["total"] is None and not result["clips_available"]
    assert 0 < result["returned"] < 16 and result["next_start"] == result["returned"] + 1
    assert result["items"][0]["name"] == "Nhạc 1" + "界" * 15
    assert (
        len(encode_frame({"kind": "response", "id": "0" * 32, "ok": True, "result": result}))
        <= 1024
    )
    assert song.call("list_playlist_tracks", {"start": 128, "limit": 16})["next_start"] is None


@pytest.mark.parametrize(
    "op,args",
    [
        ("list_playlist_tracks", {"start": 0, "limit": 8}),
        ("list_playlist_tracks", {"start": 129, "limit": 8}),
        ("list_playlist_tracks", {"start": True, "limit": 8}),
        ("set_song_position", {"position_ticks": True, "expected_token": "0" * 64}),
        ("set_song_position", {"position_ticks": float("nan"), "expected_token": "0" * 64}),
        ("set_playback_mode", {"mode": "toggle", "expected_token": "0" * 64}),
        ("read_arrangement", {"path": "C:/any.flp"}),
    ],
)
def test_schema_strict(song, op, args):
    assert song.call(op, args, True)["error"]["code"] == "invalid_request"


def test_capability_extension_budget_and_standalone(song):
    for op in ("capabilities", "plugin_caps", "arrangement_caps"):
        result = song.call(op, error=True)
        assert result["ok"] and len(encode_frame(result)) <= 1024
    del song.controller.transport.setSongPos
    assert not song.call("arrangement_caps")["operations"]["set_song_position"]
    namespace = {"__name__": "installed_test"}
    source = controller_source()
    assert b"from .arrangement_runtime" not in source
    exec(compile(source, "installed.py", "exec"), namespace)
    assert "ArrangementMixin" in namespace
