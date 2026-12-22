"""Bounded compatibility observations and explicit single-parameter round trips."""

import math


def validate_ref(ref):
    if (not isinstance(ref, dict) or set(ref) != {"scope", "index", "slot"}
            or ref["scope"] not in ("channel", "mixer")
            or type(ref["index"]) is not int or not 0 <= ref["index"] <= 999
            or type(ref["slot"]) is not int
            or (ref["scope"] == "channel" and ref["slot"] != -1)
            or (ref["scope"] == "mixer" and not 0 <= ref["slot"] <= 9)):
        raise ValueError("Choose a channel0..999/slot=-1 or mixer0..999/slot0..9 ref")


def normalized(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


async def inspect_plugin(call, ref, parameter_limit=128, parameter_start=0):
    validate_ref(ref)
    if type(parameter_limit) is not int or not 1 <= parameter_limit <= 256:
        raise ValueError("parameter_limit must be 1..256")
    if type(parameter_start) is not int or not 0 <= parameter_start < 65536:
        raise ValueError("parameter_start must be 0..65535")
    info = await call("fl_read_plugin", ref)
    result = {
        "ref": ref, "metadata": info, "pages": [], "parameters_observed": 0,
        "normalized_values_observed": 0, "non_normalized_values_observed": 0,
        "write_tested": False, "render_tested": False, "metadata_stable": False,
        "complete_parameter_inventory": False,
        "parameter_start": parameter_start, "unnamed_parameters_observed": 0,
        "write_support_inferred_from_values": False,
    }
    if not info["state"]["valid"]:
        return {**result, "status": "unavailable_or_empty"}
    total = info["state"]["parameter_count"]
    if type(total) is not int or not 0 <= total <= 65536:
        raise ValueError("Invalid plugin parameter count")
    if parameter_start >= total and parameter_start != 0:
        raise ValueError("parameter_start exceeds host parameter range")
    result["host_parameter_count"] = total
    cursor = parameter_start
    budget = min(total - parameter_start, parameter_limit)
    while cursor is not None and result["parameters_observed"] < budget:
        page = await call("fl_list_plugin_parameters", {
            **ref, "start": cursor,
            "limit": min(16, parameter_limit - result["parameters_observed"]),
            "expected_token": info["token"],
        })
        size = page["returned"]
        next_cursor = page["next_start"]
        if (
            type(page["start"]) is not int or page["start"] != cursor
            or type(page["total"]) is not int or page["total"] != total
            or type(size) is not int or not 1 <= size <= min(16, total - cursor)
            or size > parameter_limit - result["parameters_observed"]
            or len(page["items"]) != size
            or any(type(p["index"]) is not int for p in page["items"])
            or [p["index"] for p in page["items"]] != list(range(cursor, cursor + size))
            or (next_cursor is not None and type(next_cursor) is not int)
            or next_cursor != (cursor + size if cursor + size < total else None)
        ):
            raise ValueError("Invalid/non-progressing plugin parameter page")
        result["pages"].append(page)
        result["parameters_observed"] += size
        for parameter in page["items"]:
            value = parameter["value"]
            if not str(parameter.get("name") or "").strip():
                result["unnamed_parameters_observed"] += 1
            if normalized(value):
                result["normalized_values_observed"] += 1
            else:
                result["non_normalized_values_observed"] += 1
        cursor = next_cursor
    after = await call("fl_read_plugin", ref)
    if after != info:
        raise ValueError("Plugin metadata changed during compatibility probe")
    result.update(
        status="observed", metadata_stable=True,
        complete_parameter_inventory=(parameter_start == 0
                                      and result["parameters_observed"] == total),
        next_start=(cursor if parameter_start + result["parameters_observed"] < total else None),
        observed_end=parameter_start + result["parameters_observed"],
    )
    return result


async def parameter_roundtrip(call, ref, parameter, plugin_name, parameter_name, value,
                             report, checkpoint):
    """One explicit write then guarded receipt restore; unknown writes are never retried.

    checkpoint persists report before each mutation. Caller must reserve a new report first.
    No cleanup write is attempted after an error: the report retains the last phase/receipt
    and recovery read so an operator can decide from current state.
    """
    validate_ref(ref)
    if type(parameter) is not int or not 0 <= parameter < 65536:
        raise ValueError("parameter must be 0..65535")
    if not plugin_name.strip() or not parameter_name.strip() or not normalized(value):
        raise ValueError("Explicit plugin/parameter names and a normalized test value required")
    report.update(ref=dict(ref), parameter=parameter, plugin_name=plugin_name,
                  parameter_name=parameter_name, test_value=value, status="checking",
                  write_tested=False, restore_verified=False, render_tested=False,
                  automatic_write_retry=False)
    query = {**ref, "parameter": parameter}
    try:
        before_state = report["arrangement_before"] = await call("fl_read_arrangement", {})
        if before_state["state"]["playing"] or before_state["state"]["recording"]:
            raise ValueError("Roundtrip requires stopped playback and Record off")
        info = report["metadata"] = await call("fl_read_plugin", ref)
        if not info["state"]["valid"] or info["state"]["name"] != plugin_name:
            raise ValueError("Plugin does not match explicitly selected name")
        before = report["before"] = await call("fl_read_plugin_parameter", query)
        state = before["state"]
        if (state["plugin"] != info["state"] or state["name"] != parameter_name
                or state["parameter"] != parameter or not normalized(state["value"])
                or state.get("writable") is False or abs(state["value"] - value) <= 1e-5):
            raise ValueError("Parameter mismatch, non-normalized, non-writable or no-op value")
        report["status"] = "write_pending"
        checkpoint()
        changed = report["changed"] = await call("fl_set_plugin_parameter", {
            **query, "expected_token": before["token"], "value": value,
        })
        report["status"] = "write_returned"
        checkpoint()
        if not changed.get("verified") or not changed.get("changed") or not changed.get("edit_id"):
            raise ValueError("Setter did not return a verified change and restore receipt")
        observed = report["independent_read"] = await call("fl_read_plugin_parameter", query)
        if (observed["state"] != changed["state"]
                or not normalized(observed["state"]["value"])
                or abs(observed["state"]["value"] - value) > 1e-5):
            raise ValueError("Independent write verification failed")
        report["write_tested"] = True
        report["status"] = "restore_pending"
        checkpoint()
        report["restore"] = await call("fl_revert_edit", {"edit_id": changed["edit_id"]})
        report["status"] = "restore_returned"
        checkpoint()
        if not report["restore"].get("verified"):
            raise ValueError("Restore did not return verified evidence")
        restored = report["after"] = await call("fl_read_plugin_parameter", query)
        if restored["state"] != before["state"]:
            raise ValueError("Independent restore verification failed")
        report["arrangement_after"] = await call("fl_read_arrangement", {})
        # Dirty state can change due to a successful edit/restore; transport/PPQ must not.
        keys = ("playing", "recording", "mode", "ppq", "ticks_per_bar", "position_ticks",
                "song_length_ticks", "selection_start_raw", "selection_end_raw")
        if any(before_state["state"][k] != report["arrangement_after"]["state"][k] for k in keys):
            raise ValueError("Arrangement changed during parameter roundtrip")
        report.update(status="passed", restore_verified=True)
    except Exception as exc:
        report["failure_phase"] = report["status"]
        report.update(status="needs_review", error=str(exc))
        try:
            report["recovery_read"] = await call("fl_read_plugin_parameter", query)
        except Exception as read_error:
            report["recovery_read_error"] = str(read_error)
        checkpoint()
        raise
    checkpoint()
    return report
