"""Real stage-E MCP smoke. Read-only unless --writes/--playback; use a project COPY.

Requires an accessible instrument/effect already loaded. Does not load presets or save FL.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from flstudio_mcp.compatibility import inspect_plugin

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    report = {"backend": "real-midi", "targets": [], "cleanup_errors": []}
    receipts = []

    def save():
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    params = StdioServerParameters(
        command=entry["command"],
        args=entry["args"],
        env={**os.environ, **entry["env"]},
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()

            async def call(name, values=None, expected_error=None):
                result = await client.call_tool(name, values or {})
                if expected_error:
                    assert result.isError and expected_error in str(result.content), result
                    return {"expected_error": expected_error, "observed": str(result.content)}
                if result.isError:
                    raise RuntimeError(name + ": " + str(result.content))
                return json.loads(next(c.text for c in result.content if c.type == "text"))

            try:
                report["tool_count"] = len((await client.list_tools()).tools)
                report["capabilities"] = await call("fl_capabilities")
                report["initial_state"] = await call("fl_read_state")
                assert report["tool_count"] in (43, 51, 57, 58, 60, 61, 63, 64)
                assert report["capabilities"]["operations"]["set_plugin_param"]
                if args.writes or args.playback:
                    assert not report["initial_state"]["playing"]
                    assert not report["initial_state"]["recording"]
                for ref, parameter in [
                    (dict(scope="channel", index=args.channel, slot=-1), args.channel_parameter),
                    (dict(scope="mixer", index=args.mixer, slot=args.slot), args.effect_parameter),
                ]:
                    row = await inspect_plugin(call, ref, args.parameter_limit)
                    info = row["metadata"]
                    assert row["status"] == "observed" and info["state"]["valid"]
                    report["targets"].append(row)
                    query = dict(**ref, parameter=parameter)
                    before = row["before"] = await call("fl_read_plugin_parameter", query)
                    if args.writes:
                        assert before["state"]["value"] is not None, (
                            "Choose a normalized parameter to test writes"
                        )
                        value = 0.625 if before["state"]["value"] < 0.6 else 0.375
                        changed = row["changed"] = await call(
                            "fl_set_plugin_parameter",
                            dict(**query, value=value, expected_token=before["token"]),
                        )
                        if changed["edit_id"]:
                            receipts.append(changed["edit_id"])
                        assert changed["verified"] and changed["changed"]
                        observed = row["independent_read"] = await call(
                            "fl_read_plugin_parameter", query
                        )
                        assert observed["state"] == changed["state"]
                        assert abs(observed["state"]["value"] - value) <= 1e-5
                        row["noop"] = await call(
                            "fl_set_plugin_parameter",
                            dict(
                                **query,
                                value=observed["state"]["value"],
                                expected_token=observed["token"],
                            ),
                        )
                        assert not row["noop"]["changed"]
                        row["stale_guard"] = await call(
                            "fl_set_plugin_parameter",
                            dict(**query, value=value, expected_token=before["token"]),
                            "conflict",
                        )
                        row["restored"] = await call(
                            "fl_revert_edit", dict(edit_id=changed["edit_id"])
                        )
                        receipts.remove(changed["edit_id"])
                        assert (await call("fl_read_plugin_parameter", query))["state"] == before[
                            "state"
                        ]
                        row["write_tested"] = True
                        row["restore_verified"] = True
                    row["bad_index"] = await call(
                        "fl_read_plugin_parameter",
                        dict(**ref, parameter=info["state"]["parameter_count"]),
                        "invalid_index",
                    )
                    save()
                report["empty_slot"] = await call(
                    "fl_read_plugin", dict(scope="mixer", index=args.mixer, slot=9)
                )
                assert not report["empty_slot"]["state"]["valid"]
                report["stopped_meter"] = await call("fl_read_audio_levels", dict(index=0))
                if args.playback:
                    await call("fl_transport", dict(action="play"))
                    try:
                        report["playing_guard"] = await call(
                            "fl_set_plugin_parameter",
                            dict(
                                **report["targets"][0]["ref"],
                                parameter=args.channel_parameter,
                                value=0.625,
                                expected_token=report["targets"][0]["before"]["token"],
                            ),
                            "playing",
                        )
                        samples = report["meter_samples"] = []
                        for _ in range(16):
                            samples.append(
                                {
                                    str(i): await call("fl_read_audio_levels", dict(index=i))
                                    for i in (0, args.mixer)
                                }
                            )
                            await asyncio.sleep(0.05)
                        report["master_peak_observed"] = max(
                            max(v["0"]["left"], v["0"]["right"]) for v in samples
                        )
                        assert report["master_peak_observed"] > 0
                    finally:
                        await call("fl_transport", dict(action="stop"))
                report["plugin_smoke_verified"] = True
            except Exception as exc:
                report["error"] = str(exc)
                raise
            finally:
                for identity in reversed(receipts):
                    try:
                        await call("fl_revert_edit", {"edit_id": identity})
                    except Exception as exc:
                        report["cleanup_errors"].append(str(exc))
                report["final_state"] = await call("fl_read_state")
                save()
    print(
        json.dumps(
            {
                k: report[k]
                for k in ("tool_count", "plugin_smoke_verified", "cleanup_errors", "final_state")
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--writes", action="store_true")
    parser.add_argument("--playback", action="store_true")
    parser.add_argument("--channel", type=int, default=1)
    parser.add_argument("--channel-parameter", type=int, default=0)
    parser.add_argument("--mixer", type=int, default=2)
    parser.add_argument("--slot", type=int, default=0)
    parser.add_argument("--effect-parameter", type=int, default=0)
    parser.add_argument("--parameter-limit", type=int, choices=range(1, 257), default=128)
    try:
        asyncio.run(main(parser.parse_args()))
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
