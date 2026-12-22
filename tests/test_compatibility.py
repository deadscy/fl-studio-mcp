import asyncio
import copy

import pytest

from flstudio_mcp.compatibility import inspect_plugin, parameter_roundtrip, validate_ref


def run_probe(total=5, limit=128, invalid_page=False, changed=False, valid=True):
    calls = []
    reads = 0

    async def call(name, values):
        nonlocal reads
        calls.append((name, values))
        if name == "fl_read_plugin":
            reads += 1
            return {"state": {"valid": valid, "parameter_count": total},
                    "token": "changed" if changed and reads > 1 else "stable"}
        assert name == "fl_list_plugin_parameters"  # No setter or UI operation is permitted.
        start = values["start"]
        size = min(values["limit"], 2, total - start)  # Simulate a small SysEx reply budget.
        return {"start": start, "total": total, "returned": size,
                "next_start": start if invalid_page else (
                    start + size if start + size < total else None),
                "items": [{"index": i, "value": None if i == 1 else 0.5,
                           "raw_value": -1 if i == 1 else 0.5}
                          for i in range(start, start + size)]}

    result = asyncio.run(inspect_plugin(call, {"scope": "channel", "index": 0, "slot": -1},
                                       parameter_limit=limit))
    return result, calls


def test_small_pages_complete_and_non_normalized_values_stay_distinct():
    result, calls = run_probe()
    assert result["parameters_observed"] == 5 and result["complete_parameter_inventory"]
    assert result["normalized_values_observed"] == 4
    assert result["non_normalized_values_observed"] == 1
    assert result["metadata_stable"] and not result["write_tested"]
    assert not result["render_tested"]
    assert {name for name, _ in calls} == {"fl_read_plugin", "fl_list_plugin_parameters"}


def test_partial_inventory_and_zero_or_inaccessible_plugin():
    result, _ = run_probe(total=8, limit=3)
    assert result["parameters_observed"] == 3 and result["next_start"] == 3
    assert not result["complete_parameter_inventory"]
    result, calls = run_probe(valid=False)
    assert result["status"] == "unavailable_or_empty" and len(calls) == 1
    result, calls = run_probe(total=0)
    assert result["complete_parameter_inventory"] and len(calls) == 2
    assert result["next_start"] is None


@pytest.mark.parametrize("options", [{"invalid_page": True}, {"changed": True}])
def test_context_drift_or_non_progressing_pages_cannot_pass(options):
    with pytest.raises(ValueError):
        run_probe(**options)


@pytest.mark.parametrize("ref", [
    {"scope": "channel", "index": True, "slot": -1},
    {"scope": "channel", "index": -1, "slot": -1},
    {"scope": "channel", "index": 0, "slot": 0},
    {"scope": "mixer", "index": 0, "slot": -1},
    {"scope": "mixer", "index": 0, "slot": 10},
    {"scope": "mixer", "index": 0, "slot": False},
    {"scope": "other", "index": 0, "slot": -1},
])
def test_invalid_refs_rejected_before_host_calls(ref):
    with pytest.raises(ValueError):
        validate_ref(ref)


@pytest.mark.parametrize("options", [
    {"parameter_start": -1}, {"parameter_start": True}, {"parameter_start": 65536},
    {"parameter_start": 1.5}, {"parameter_limit": 0}, {"parameter_limit": 257},
    {"parameter_limit": False},
])
def test_invalid_range_does_not_reach_host(options):
    async def forbidden_call(*args):
        raise AssertionError("Invalid input must not reach host")

    with pytest.raises(ValueError):
        asyncio.run(inspect_plugin(
            forbidden_call, {"scope": "channel", "index": 1, "slot": -1}, **options,
        ))


@pytest.mark.parametrize("start,observed,next_start", [(4096, 128, 4224), (4232, 8, None)])
def test_large_parameter_bank_bounded_offset_ranges(start, observed, next_start):
    calls = []

    async def call(name, values):
        calls.append((name, values))
        if name == "fl_read_plugin":
            return {"state": {"valid": True, "parameter_count": 4240}, "token": "stable"}
        n = min(values["limit"], 4240 - values["start"])
        end = values["start"] + n
        return {"start": values["start"], "total": 4240, "returned": n,
                "next_start": end if end < 4240 else None,
                "items": [{"index": i, "name": "", "value": 0.5}
                          for i in range(values["start"], end)]}

    result = asyncio.run(inspect_plugin(call, {"scope": "channel", "index": 1, "slot": -1},
                                       parameter_start=start))
    assert result["parameters_observed"] == observed
    assert result["unnamed_parameters_observed"] == observed
    assert result["next_start"] == next_start
    assert not result["complete_parameter_inventory"]
    assert not result["write_support_inferred_from_values"]
    assert all(values["start"] >= start for name, values in calls if name != "fl_read_plugin")


def roundtrip_host(fail=None, plugin="Fixture", parameter_name="Gain", playing=False):
    calls, checkpoints, report = [], [], {}
    metadata = {"valid": True, "name": plugin, "parameter_count": 4240}
    current = 0.5
    state = {"playing": playing, "recording": False, "mode": 1, "ppq": 96,
             "ticks_per_bar": 384, "position_ticks": 0, "song_length_ticks": 6143,
             "selection_start_raw": -1, "selection_end_raw": -1}

    def snapshot():
        return {"plugin": metadata.copy(), "parameter": 0, "name": parameter_name,
                "value": current}

    async def call(name, args):
        nonlocal current
        calls.append((name, args))
        if name == "fl_read_arrangement":
            return {"state": state.copy()}
        if name == "fl_read_plugin":
            return {"state": metadata.copy()}
        if name == "fl_read_plugin_parameter":
            return {"state": snapshot(), "token": "fresh"}
        if name == "fl_set_plugin_parameter":
            assert checkpoints[-1]["status"] == "write_pending"
            current = args["value"]
            if fail == "write_timeout":
                raise TimeoutError("Unknown outcome")
            result = {"verified": True, "changed": True, "edit_id": "receipt",
                      "state": snapshot()}
            if fail == "unverified":
                result["verified"] = False
            if fail == "read_mismatch":
                current = 0.3
            return result
        if name == "fl_revert_edit":
            assert checkpoints[-1]["status"] == "restore_pending"
            assert checkpoints[-1]["changed"]["edit_id"] == "receipt"
            if fail == "restore_conflict":
                raise ValueError("conflict")
            current = 0.5
            return {"verified": True}
        raise AssertionError(name)

    return call, calls, report, lambda: checkpoints.append(copy.deepcopy(report))


def test_explicit_parameter_roundtrip_checkpoints_readbacks_and_receipt_restore():
    call, calls, report, checkpoint = roundtrip_host()
    result = asyncio.run(parameter_roundtrip(
        call, {"scope": "channel", "index": 1, "slot": -1}, 0,
        "Fixture", "Gain", 0.625, report, checkpoint,
    ))
    assert result["status"] == "passed" and result["restore_verified"]
    assert result["write_tested"] and not result["render_tested"]
    assert result["after"]["state"] == result["before"]["state"]
    assert [name for name, _ in calls].count("fl_set_plugin_parameter") == 1
    assert [name for name, _ in calls].count("fl_revert_edit") == 1


@pytest.mark.parametrize("failure,restores", [
    ("write_timeout", 0), ("unverified", 0), ("read_mismatch", 0), ("restore_conflict", 1),
])
def test_roundtrip_unknown_write_or_restore_conflict_never_retries(failure, restores):
    call, calls, report, checkpoint = roundtrip_host(fail=failure)
    with pytest.raises((ValueError, TimeoutError)):
        asyncio.run(parameter_roundtrip(
            call, {"scope": "channel", "index": 1, "slot": -1}, 0,
            "Fixture", "Gain", 0.625, report, checkpoint,
        ))
    assert report["status"] == "needs_review" and not report["restore_verified"]
    assert "recovery_read" in report
    assert [name for name, _ in calls].count("fl_set_plugin_parameter") == 1
    assert [name for name, _ in calls].count("fl_revert_edit") == restores


@pytest.mark.parametrize("options,value", [
    ({"plugin": "Other"}, 0.625), ({"parameter_name": "Other"}, 0.625),
    ({"playing": True}, 0.625), ({}, 0.5), ({}, float("nan")), ({}, True),
])
def test_roundtrip_mismatch_playing_and_invalid_values_do_not_write(options, value):
    call, calls, report, checkpoint = roundtrip_host(**options)
    with pytest.raises(ValueError):
        asyncio.run(parameter_roundtrip(
            call, {"scope": "channel", "index": 1, "slot": -1}, 0,
            "Fixture", "Gain", value, report, checkpoint,
        ))
    assert not any(name in ("fl_set_plugin_parameter", "fl_revert_edit") for name, _ in calls)
