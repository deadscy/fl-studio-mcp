from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import MAX_FRAME, MAX_PAGE_FRAME, decode_frame, encode_frame

from .conftest import request


@pytest.fixture
def inventory(daw):
    names = [f"Channel {index}" for index in range(30)]
    channels = SimpleNamespace(
        channelCount=Mock(return_value=len(names)),
        getChannelName=Mock(side_effect=lambda index, use_global: names[index]),
        getChannelVolume=Mock(return_value=0.75), getChannelPan=Mock(return_value=-0.25),
        isChannelMuted=Mock(return_value=False), getTargetFxTrack=Mock(return_value=2))
    daw.controller.channels = channels
    daw.controller.patterns = SimpleNamespace(
        patternMax=lambda: 999, isPatternDefault=lambda index: index > 5,
        patternNumber=lambda: 3,
        getPatternName=Mock(side_effect=lambda index: f"Pattern {index}"))
    daw.mixer.getTrackCount = lambda: 16
    daw.mixer.getTrackName = lambda index: "Master" if index == 0 else f"Insert {index}"
    daw.mixer.getTrackVolume = lambda index, mode: 0.8
    daw.mixer.getTrackPan = lambda index: 0.0
    daw.mixer.isTrackMuted = lambda index: False
    return SimpleNamespace(daw=daw, controller=daw.controller, names=names, channels=channels)


def test_channels_use_consistent_global_indexes_and_never_write(inventory):
    page = inventory.controller.handle(request("list_channels", {"start": 2, "limit": 2}))[
        "result"]
    assert page["index_scope"] == "global"
    assert [row["index"] for row in page["items"]] == [2, 3]
    assert page["next_start"] == 4
    inventory.channels.channelCount.assert_called_once_with(1)
    inventory.channels.getChannelName.assert_any_call(2, True)
    inventory.channels.getChannelVolume.assert_any_call(2, 0, True)
    inventory.channels.getTargetFxTrack.assert_any_call(2, True)
    inventory.daw.mixer.setCurrentTempo.assert_not_called()
    inventory.daw.transport.start.assert_not_called()
    inventory.daw.transport.stop.assert_not_called()


def test_patterns_have_one_based_indexes_but_zero_based_offset(inventory):
    page = inventory.controller.handle(request("list_patterns", {"start": 2, "limit": 2}))[
        "result"]
    assert page["index_base"] == 1
    assert page["items"] == [
        {"index": 3, "name": "Pattern 3", "current": True},
        {"index": 4, "name": "Pattern 4", "current": False}]


def test_mixer_last_page_and_out_of_range(inventory):
    last = inventory.controller.handle(request("list_mixer", {"start": 16, "limit": 16}))[
        "result"]
    assert last["returned"] == 1
    assert last["total"] == 17
    assert last["items"][0]["index"] == 16
    assert last["next_start"] is None
    empty = inventory.controller.handle(request("list_mixer", {"start": 200, "limit": 8},
                                                identity="b" * 32))["result"]
    assert empty["items"] == []
    assert empty["next_start"] is None


def test_mixer_count_updates_after_user_adds_inserts(inventory):
    first = inventory.controller.handle(request("list_mixer", {"start": 16, "limit": 4}))
    assert first["result"]["total"] == 17
    inventory.daw.mixer.getTrackCount = lambda: 20
    expanded = inventory.controller.handle(request("list_mixer", {"start": 17, "limit": 4},
                                                   identity="b" * 32))["result"]
    assert expanded["total"] == 21
    assert [row["index"] for row in expanded["items"]] == [17, 18, 19, 20]
    assert expanded["next_start"] is None


def test_empty_channels(inventory):
    inventory.channels.channelCount.return_value = 0
    page = inventory.controller.handle(request("list_channels", {"start": 0, "limit": 8}))[
        "result"]
    assert page["total"] == 0
    assert page["returned"] == 0
    assert page["next_start"] is None
    inventory.channels.getChannelName.assert_not_called()


def test_empty_pattern_bank_still_reports_current_slot(inventory):
    inventory.controller.patterns.isPatternDefault = lambda index: True
    inventory.controller.patterns.patternNumber = lambda: 1
    inventory.controller.patterns.getPatternName.return_value = ""
    inventory.controller.patterns.getPatternName.side_effect = None
    result = inventory.controller.handle(request("list_patterns", {"start": 0, "limit": 8}))
    assert result["ok"]
    assert result["result"]["items"] == []
    assert result["result"]["current_pattern_index"] == 1
    assert result["result"]["current_pattern_name"] == ""
    inventory.controller.patterns.getPatternName.assert_called_once_with(1)


def test_sparse_patterns_keep_slot_indexes_and_page_by_ordinal(inventory):
    inventory.controller.patterns.isPatternDefault = lambda index: index not in (1, 3, 7)
    inventory.controller.patterns.patternNumber = lambda: 7
    pages = [inventory.controller.execute("list_patterns", {"start": i, "limit": 1})
             for i in range(4)]
    assert [p["total"] for p in pages] == [3] * 4
    assert [p["next_start"] for p in pages] == [1, 2, None, None]
    assert [row["index"] for p in pages for row in p["items"]] == [1, 3, 7]
    assert pages[2]["items"][0]["current"] is True
    assert pages[3]["items"] == []


def test_highest_nondefault_pattern_and_empty_current_slot(inventory):
    inventory.controller.patterns.isPatternDefault = lambda index: index != 999
    inventory.controller.patterns.patternNumber = lambda: 2
    page = inventory.controller.execute("list_patterns", {"start": 0, "limit": 16})
    assert page["total"] == 1
    assert page["items"] == [{"index": 999, "name": "Pattern 999", "current": False}]
    assert page["current_pattern_index"] == 2


def test_pattern_capability_requires_documented_default_slot_api(inventory):
    inventory.daw.state["api"] = 22
    assert not inventory.controller.capabilities()["operations"]["list_patterns"]
    inventory.daw.state["api"] = 45
    del inventory.controller.patterns.isPatternDefault
    assert not inventory.controller.capabilities()["operations"]["list_patterns"]


def test_negative_pattern_slot_limit_is_an_error(inventory):
    inventory.controller.patterns.patternMax = lambda: -1
    result = inventory.controller.handle(request("list_patterns", {"start": 0, "limit": 1}))
    assert result["error"]["code"] == "invalid_state"


def test_unicode_pages_fit_wire_without_lost_or_truncated_names(inventory):
    inventory.names[:] = [f"{index}:" + "樂" * 80 for index in range(30)]
    start, all_items = 0, []
    while start is not None:
        response = inventory.controller.handle(request(
            "list_channels", {"start": start, "limit": 16}, identity=f"{start:032x}"))
        assert response["ok"]
        frame = encode_frame(response)
        assert len(frame) <= MAX_PAGE_FRAME
        page = decode_frame(frame)["result"]
        assert page["returned"] >= 1
        all_items.extend(page["items"])
        next_start = page["next_start"]
        assert next_start is None or next_start > start
        start = next_start
    assert [row["name"] for row in all_items] == inventory.names
    assert [row["index"] for row in all_items] == list(range(30))


def test_single_oversized_name_is_an_explicit_error(inventory):
    inventory.names[0] = "x" * MAX_FRAME
    response = inventory.controller.handle(request("list_channels", {"start": 0, "limit": 1}))
    assert response["ok"] is False
    assert response["error"]["code"] == "response_too_large"


@pytest.mark.parametrize("operation", ["list_channels", "list_mixer", "list_patterns"])
@pytest.mark.parametrize("args", [
    {"start": True, "limit": 8}, {"start": -1, "limit": 8},
    {"start": 0, "limit": 17}, {"start": 0, "limit": 0},
    {"start": 0, "limit": "8"}, {"start": 0, "limit": 8, "call": "anything"}])
def test_invalid_page_arguments_never_reach_fl(inventory, operation, args):
    result = inventory.controller.handle(request(operation, args))
    assert result["error"]["code"] == "invalid_request"
    inventory.channels.channelCount.assert_not_called()


def test_global_channel_api_version_gate(inventory):
    inventory.daw.state["api"] = 32
    assert not inventory.controller.capabilities()["operations"]["list_channels"]
    result = inventory.controller.handle(request("list_channels", {"start": 0, "limit": 8}))
    assert result["error"]["code"] == "unsupported"


def test_reads_work_while_editing_is_unsafe(inventory):
    inventory.daw.state["safe"] = False
    for index, operation in enumerate(("list_channels", "list_mixer", "list_patterns")):
        assert inventory.controller.handle(request(operation, {"start": 0, "limit": 8},
                                                    identity=f"{index:032x}"))["ok"]


def test_negative_host_count_is_an_error(inventory):
    inventory.daw.mixer.getTrackCount = lambda: -1
    response = inventory.controller.handle(request("list_mixer", {"start": 0, "limit": 8}))
    assert response["error"]["code"] == "invalid_state"
