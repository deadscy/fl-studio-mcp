import asyncio
import copy
import runpy
from pathlib import Path

import pytest

from flstudio_mcp.controller import BridgeError
from flstudio_mcp.simulation import SimulatedClient

smoke = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "Smoke-Live.py"))


def read_pages(pages, name="fl_list_patterns"):
    remaining = iter(pages)

    async def call(tool, args):
        assert tool == name
        return next(remaining)

    return asyncio.run(smoke["read_inventory"](call, name, 1))


def page(start, index, total=3):
    return {"start": start, "requested_limit": 1, "total": total, "returned": 1,
            "index_base": 1, "index_scope": "pattern", "items": [{"index": index}],
            "next_start": start + 1 if start + 1 < total else None}


def test_live_validator_accepts_sparse_slots_and_ordinal_cursors():
    result = read_pages([page(0, 1), page(1, 3), page(2, 7)])
    assert [row["index"] for row in result["items"]] == [1, 3, 7]
    assert result["pages"] == 3


@pytest.mark.parametrize("change", [
    {"next_start": 3}, {"next_start": None}, {"start": 1}, {"returned": 0},
    {"requested_limit": 2}])
def test_live_validator_rejects_corrupt_pagination(change):
    broken = {**page(0, 1), **change}
    with pytest.raises(RuntimeError):
        read_pages([broken])


def test_live_validator_rejects_duplicate_indexes_and_metadata_changes():
    for second in [page(1, 1), page(1, 3, total=4)]:
        with pytest.raises(RuntimeError):
            read_pages([page(0, 1), second])


def test_known_fixture_catches_original_sparse_pattern_bug_and_wrong_properties():
    wanted = {"fl_list_patterns": {"total": 3, "indexes": [1, 3, 7],
                                   "items": [{"index": 7, "name": "B Kết", "current": True}]}}
    correct = {"fl_list_patterns": {"total": 3, "items": [
        {"index": 1}, {"index": 3}, {"index": 7, "name": "B Kết", "current": True}]}}
    smoke["verify_expected"](correct, wanted)
    for field, value in [("index", 2), ("name", "B Ket"), ("current", False)]:
        broken = copy.deepcopy(correct)
        broken["fl_list_patterns"]["items"][-1][field] = value
        with pytest.raises(RuntimeError):
            smoke["verify_expected"](broken, wanted)


def control_smoke(client, inject=None):
    async def call(name, args=None):
        op = name.removeprefix("fl_").replace("read_state", "state")
        result = (client.request(args["action"]) if op == "transport"
                  else client.request(op, args))
        if inject:
            inject(name, args or {}, result)
        return result

    async def reject(name, args, code):
        with pytest.raises(BridgeError) as error:
            await call(name, args)
        assert error.value.code == code

    return asyncio.run(smoke["exercise_controls"](call, reject, 0, 1))


def test_control_smoke_restores_baseline_and_stops_playback():
    client = SimulatedClient()
    before = copy.deepcopy((client.channel_values, client.mixer_values))
    results = control_smoke(client)
    assert len(results) == 6
    assert all(result["restored"] for result in results)
    assert (client.channel_values, client.mixer_values) == before
    assert not client.playing


def test_control_smoke_does_not_overwrite_intervening_user_edit():
    client = SimulatedClient()

    def inject(name, args, result):
        if name == "fl_set_channel_volume":
            client.channel_values[0]["volume"] = 0.9

    with pytest.raises(RuntimeError, match="intervening value change"):
        control_smoke(client, inject)
    assert client.channel_values[0]["volume"] == 0.9
