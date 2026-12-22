"""Run a real MCP client against the real MIDI backend. Read-only unless a write flag is set.

--writes tests tempo and playback on a disposable project, then restores tempo.
--control-writes tests the six channel/mixer controls, guards and receipt restores.
The project may become dirty; this script does not save or close it.
"""
import argparse
import asyncio
import json
import math
import os
import sys
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def result_value(result):
    if result.isError:
        raise RuntimeError(next(item.text for item in result.content if item.type == "text"))
    return json.loads(next(item.text for item in result.content if item.type == "text"))


async def read_inventory(call, name, limit):
    start, items, pages, metadata = 0, [], 0, None
    while start is not None:
        page = await call(name, {"start": start, "limit": limit})
        current = {key: page[key] for key in (
            "total", "index_base", "index_scope", "current_pattern_index", "current_pattern_name")
                   if key in page}
        if metadata is None:
            metadata = current
        if current != metadata:
            raise RuntimeError("Inventory metadata changed while paging; retry the test")
        total = page["total"]
        if (type(total) is not int or total < 0 or page["start"] != start
                or page["requested_limit"] != limit
                or page["returned"] != len(page["items"])
                or not 0 <= page["returned"] <= limit):
            raise RuntimeError("Invalid page metadata or size")
        indexes = [row["index"] for row in page["items"]]
        previous = items[-1]["index"] if items else page["index_base"] - 1
        for index in indexes:
            if type(index) is not int or index <= previous:
                raise RuntimeError("Inventory indexes are duplicated or out of order")
            previous = index
        if name != "fl_list_patterns" and indexes != list(range(start, start + len(indexes))):
            raise RuntimeError("Channel/mixer pagination skipped indexes")
        items.extend(page["items"])
        pages += 1
        expected_next = start + page["returned"] if len(items) < total else None
        if (page["next_start"] != expected_next
                or (expected_next is not None and expected_next <= start)):
            raise RuntimeError("Invalid pagination cursor")
        if pages > 4096:
            raise RuntimeError("Inventory exceeds smoke-test page budget")
        start = page["next_start"]
    if len(items) != metadata["total"]:
        raise RuntimeError("Inventory pagination lost items")
    return {**metadata, "pages": pages, "items": items}


def verify_expected(inventory, expected):
    """Compare a known fixture, including exact slot indexes and selected property values."""
    for name, wanted in expected.items():
        actual = inventory[name]
        if actual["total"] != wanted["total"]:
            raise RuntimeError(name + ": fixture total mismatch")
        rows = {row["index"]: row for row in actual["items"]}
        if sorted(rows) != wanted["indexes"]:
            raise RuntimeError(name + ": fixture indexes mismatch")
        for row in wanted.get("items", []):
            for key, value in row.items():
                observed = rows[row["index"]][key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    equal = (not isinstance(observed, bool)
                             and math.isclose(observed, value, abs_tol=1e-6))
                else:
                    equal = type(observed) is type(value) and observed == value
                if not equal:
                    raise RuntimeError(f"{name}: fixture property mismatch at {row['index']}/{key}")


async def exercise_controls(call, reject, channel_index, mixer_index):
    results = []

    async def item(scope, index):
        page = await call("fl_list_channels" if scope == "channel" else "fl_list_mixer",
                          {"start": index, "limit": 1})
        if len(page["items"]) != 1 or page["items"][0]["index"] != index:
            raise RuntimeError("Requested control target is missing")
        return page["items"][0]

    for scope, index in [("channel", channel_index), ("mixer", mixer_index)]:
        for control, field in [("volume", "volume_normalized"), ("pan", "pan"), ("mute", "muted")]:
            baseline = await item(scope, index)
            before = baseline[field]
            after = (not before if control == "mute" else
                     (0.4375 if control == "volume" else -0.375))
            if after == before:
                after = 0.625 if control == "volume" else 0.25
            name = "fl_set_" + scope + "_" + control
            args = {"index": index, "value": after, "expected_name": baseline["name"],
                    "expected_value": before}
            edited = None
            try:
                edited = await call(name, args)
                if not edited["verified"] or not edited["changed"] or not edited["edit_id"]:
                    raise RuntimeError("Edit response did not confirm a verified change")
                actual = await item(scope, index)
                if not math.isclose(actual[field], after, abs_tol=1e-5):
                    raise RuntimeError("Independent inventory read-back mismatch")
                noop = await call(name, {**args, "expected_value": actual[field]})
                if noop["changed"] or noop["edit_id"] is not None:
                    raise RuntimeError("No-op created a write receipt")
                await reject(name, {**args, "value": before}, "conflict")
                await reject(name, {**args, "expected_name": baseline["name"] + " (stale)"},
                             "conflict")
                await reject(name, {**args, "index": 1000000}, "invalid_index")
            finally:
                # Read first, including after a timeout; never resend the original write.
                current = await item(scope, index)
                if current["name"] != baseline["name"]:
                    raise RuntimeError("Cleanup needs attention: target renamed")
                if not math.isclose(current[field], before, abs_tol=1e-5):
                    if not math.isclose(current[field], after, abs_tol=1e-5):
                        raise RuntimeError("Cleanup needs attention: intervening value change")
                    if edited is not None and edited.get("edit_id"):
                        await call("fl_revert_edit", {"edit_id": edited["edit_id"]})
                    else:
                        await call(name, {**args, "value": before,
                                          "expected_value": current[field]})
                restored = await item(scope, index)
                for key in baseline:
                    left, right = restored[key], baseline[key]
                    equal = (math.isclose(left, right, abs_tol=1e-5)
                             if type(right) is float else left == right)
                    if not equal:
                        raise RuntimeError("Cleanup inventory differs from baseline: " + key)
            results.append({"tool": name, "index": index, "before": before,
                            "requested": after, "observed": actual[field], "restored": True,
                            "noop_and_conflict_guards_verified": True})
    # Exercise the stopped-only policy using a known no-op request; always attempt stop.
    baseline = await item("channel", channel_index)
    try:
        await call("fl_transport", {"action": "play"})
        if not (await call("fl_read_state"))["playing"]:
            raise RuntimeError("Playback guard test could not start transport")
        await reject("fl_set_channel_volume", {
            "index": channel_index, "value": baseline["volume_normalized"],
            "expected_name": baseline["name"], "expected_value": baseline["volume_normalized"]},
            "playing")
    finally:
        await call("fl_transport", {"action": "stop"})
    return results


async def run(writes, inspect=False, limit=16, expected=None, control_targets=None):
    report = {"backend": "real-midi", "read_verified": False, "writes_verified": False}
    params = StdioServerParameters(command=sys.executable,
                                  args=["-m", "flstudio_mcp", "serve"], env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(
                read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
            await session.initialize()

            async def call(name, args=None):
                return result_value(await session.call_tool(name, args or {}))

            async def reject(name, args, code):
                result = await session.call_tool(name, args)
                text = " ".join(part.text for part in result.content if part.type == "text")
                if not result.isError or code + ":" not in text:
                    raise RuntimeError("Expected guarded rejection: " + name + "/" + code)

            report["capabilities"] = await call("fl_capabilities")
            state = report["initial_state"] = await call("fl_read_state")
            report["read_verified"] = True
            if inspect or expected is not None or control_targets is not None:
                report["inventory"] = {}
                for name in ("fl_list_channels", "fl_list_mixer", "fl_list_patterns"):
                    report["inventory"][name] = await read_inventory(call, name, limit)
                report["inventory_verified"] = True
                if expected is not None:
                    verify_expected(report["inventory"], expected)
                    report["fixture_verified"] = True
            if control_targets is not None:
                if state["playing"] or state["recording"]:
                    raise RuntimeError("Control write test needs stopped playback and Record off")
                required = ["set_" + scope + "_" + control
                            for scope in ("channel", "mixer")
                            for control in ("volume", "pan", "mute")]
                required += ["revert_edit", "play", "stop", "state"]
                if not all(report["capabilities"]["operations"].get(op) for op in required):
                    raise RuntimeError("Controller lacks a required C1 capability; refusing writes")
                if not report["capabilities"].get("edit_policy", {}).get("deferred_readback"):
                    raise RuntimeError("Reload controller with OnIdle verification before writing")
                report["control_edits"] = await exercise_controls(call, reject, *control_targets)
                report["final_inventory"] = {}
                for name in ("fl_list_channels", "fl_list_mixer", "fl_list_patterns"):
                    report["final_inventory"][name] = await read_inventory(call, name, limit)
                if expected is not None:
                    verify_expected(report["final_inventory"], expected)
                report["final_state"] = await call("fl_read_state")
                if report["final_state"]["playing"] or report["final_state"]["recording"]:
                    raise RuntimeError("Control write test did not leave transport stopped")
                report["control_writes_verified"] = True
            if writes:
                if state["playing"] or state["recording"]:
                    raise RuntimeError("Write test needs a stopped, non-recording test project")
                ops = report["capabilities"]["operations"]
                if not all(ops.get(op) for op in ("play", "stop", "set_tempo")):
                    raise RuntimeError("Live API lacks one of the write capabilities")
                original = state["tempo_bpm"]
                if not math.isfinite(original) or not 10 <= original <= 522:
                    raise RuntimeError("Initial tempo is outside BPM range; refusing all writes")
                # Fractional BPM exercises the host's units/precision, not just integer tempo.
                changed = round(original + 0.125 if original <= 521.875 else original - 0.125, 3)
                try:
                    report["tempo"] = await call("fl_set_tempo", {"bpm": changed})
                    observed = (await call("fl_read_state"))["tempo_bpm"]
                    if abs(observed - changed) > 0.01:
                        raise RuntimeError("Tempo read-back mismatch; inspect API BPM semantics")
                    await call("fl_transport", {"action": "play"})
                    await asyncio.sleep(0.25)
                    if not (await call("fl_read_state"))["playing"]:
                        raise RuntimeError("Playback did not start")
                finally:
                    # Cleanup attempts are independent so a stop error cannot skip tempo restore.
                    cleanup_errors = []
                    for name, args in [("fl_transport", {"action": "stop"}),
                                       ("fl_set_tempo", {"bpm": original})]:
                        try:
                            await call(name, args)
                        except Exception as exc:
                            cleanup_errors.append(str(exc))
                    if cleanup_errors:
                        raise RuntimeError("Cleanup needs attention: " + "; ".join(cleanup_errors))
                final = report["final_state"] = await call("fl_read_state")
                if final["playing"] or abs(final["tempo_bpm"] - original) > 0.01:
                    raise RuntimeError("Stop/tempo restoration was not confirmed")
                report["writes_verified"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--writes", action="store_true")
    parser.add_argument("--control-writes", action="store_true",
                        help="Edit and restore all six controls on a disposable project")
    parser.add_argument("--channel-index", type=int)
    parser.add_argument("--mixer-index", type=int)
    parser.add_argument("--inspect", action="store_true", help="Read all Phase B inventory pages")
    parser.add_argument("--limit", type=int, choices=range(1, 17), default=16,
                        help="Page size; use 1 to exercise sparse pattern cursors")
    parser.add_argument("--expect", type=Path,
                        help="Known fixture inventory JSON (implies --inspect)")
    args = parser.parse_args()
    if args.control_writes and any(index is None or index < 0 for index in (
            args.channel_index, args.mixer_index)):
        parser.error("--control-writes requires non-negative --channel-index and --mixer-index")
    if not args.control_writes and (args.channel_index is not None or args.mixer_index is not None):
        parser.error("Control target indexes require --control-writes")
    try:
        expected = json.loads(args.expect.read_text(encoding="utf-8-sig")) if args.expect else None
        targets = (args.channel_index, args.mixer_index) if args.control_writes else None
        report = asyncio.run(run(args.writes, args.inspect, args.limit, expected, targets))
    except Exception as exc:
        print(json.dumps({"live_smoke": "failed", "errors": error_details(exc)}, indent=2))
        return 2
    print(json.dumps(report, indent=2))
    return 0


def error_details(exc):
    # anyio wraps client/server failures in ExceptionGroup on Python 3.10 too.
    children = getattr(exc, "exceptions", None)
    if children:
        return [detail for child in children for detail in error_details(child)]
    return [str(exc)]


if __name__ == "__main__":
    raise SystemExit(main())
