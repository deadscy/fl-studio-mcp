"""Stage-D live smoke over real MCP stdio. Writes require --writes on a project COPY.

Normal writes restore their verified receipts. --clone leaves a new cloned pattern:
retain a saved copy and reload it afterwards; no destructive clone undo is attempted.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    report = {"backend": "real-midi", "stages": {}, "cleanup_errors": []}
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

            async def call(name, values=None, error=False):
                result = await client.call_tool(name, values or {})
                if error:
                    assert result.isError, (name, result)
                    return str(result.content)
                if result.isError:
                    raise RuntimeError(name + ": " + str(result.content))
                return json.loads(next(c.text for c in result.content if c.type == "text"))

            async def remember(name, values):
                result = await call(name, values)
                if result.get("edit_id"):
                    receipts.append(result["edit_id"])
                return result

            async def restore(result):
                identity = result["edit_id"]
                restored = await call("fl_revert_edit", {"edit_id": identity})
                receipts.remove(identity)
                return restored

            try:
                report["tool_count"] = len((await client.list_tools()).tools)
                report["capabilities"] = await call("fl_capabilities")
                report["initial_state"] = await call("fl_read_state")
                report["piano_status"] = await call("fl_piano_status")
                assert report["capabilities"]["bridge_version"] in ("0.6.0", "0.7.0", "0.8.0")
                assert report["tool_count"] in (37, 43, 51, 57, 58, 60, 61, 63, 64)
                if args.writes:
                    assert report["initial_state"]["playing"] is False
                    assert report["initial_state"]["recording"] is False
                targets = [
                    ("channel", args.channel),
                    ("mixer", args.mixer),
                    ("pattern", args.pattern),
                ]
                for scope, index in targets:
                    before = await call("fl_read_target", dict(scope=scope, index=index))
                    report["stages"][scope] = {"before": before}
                    if not args.writes:
                        continue
                    for tool, values in (
                        ("fl_rename_target", {"name": "D " + scope + " - Thử"}),
                        ("fl_color_target", {"rgb": 0xFF4020}),
                    ):
                        changed = await remember(
                            tool,
                            dict(
                                scope=scope, index=index, expected_token=before["token"], **values
                            ),
                        )
                        observed = await call("fl_read_target", dict(scope=scope, index=index))
                        assert observed["state"] == changed["state"]
                        report["stages"][scope][tool] = changed
                        await restore(changed)
                        assert (
                            await call("fl_read_target", dict(scope=scope, index=index)) == before
                        )
                        save()
                for scope, index in (("channel", args.channel), ("mixer", args.mixer)):
                    before = await call("fl_read_solo_bank", dict(scope=scope))
                    report["stages"]["solo_" + scope] = {"before": before}
                    if args.writes:
                        changed = await remember(
                            "fl_solo_target",
                            dict(scope=scope, index=index, expected_token=before["token"]),
                        )
                        report["stages"]["solo_" + scope]["after"] = changed
                        await restore(changed)
                        assert await call("fl_read_solo_bank", dict(scope=scope)) == before
                        save()
                before = await call("fl_read_target", dict(scope="channel", index=args.channel))
                dest = await call(
                    "fl_read_target", dict(scope="mixer", index=args.route_destination)
                )
                if args.writes:
                    changed = await remember(
                        "fl_route_channel",
                        dict(
                            index=args.channel,
                            destination=args.route_destination,
                            expected_destination_name=dest["state"]["name"],
                            expected_token=before["token"],
                        ),
                    )
                    report["stages"]["channel_route"] = changed
                    if changed["edit_id"]:
                        await restore(changed)
                    assert (
                        await call("fl_read_target", dict(scope="channel", index=args.channel))
                        == before
                    )
                route = dict(source=args.route_source, destination=args.mixer)
                before = await call("fl_read_mixer_route", route)
                report["stages"]["mixer_route"] = {"before": before}
                if args.writes:
                    changed = await remember(
                        "fl_connect_mixer_route",
                        dict(**route, level=1.0, expected_token=before["token"]),
                    )
                    report["stages"]["mixer_route"]["after"] = changed
                    reverse = await call(
                        "fl_read_mixer_route",
                        dict(source=args.mixer, destination=args.route_source),
                    )
                    report["stages"]["cycle_rejected"] = await call(
                        "fl_connect_mixer_route",
                        dict(
                            source=args.mixer,
                            destination=args.route_source,
                            level=1.0,
                            expected_token=reverse["token"],
                        ),
                        error=True,
                    )
                    if changed["edit_id"]:
                        await restore(changed)
                    assert await call("fl_read_mixer_route", route) == before
                for channel in range(3):
                    query = dict(channel=channel, pattern=args.pattern, start=0, length=16)
                    before = await call("fl_read_steps", query)
                    report["stages"]["steps_" + str(channel)] = {"before": before}
                    if args.writes:
                        changed = await remember(
                            "fl_write_steps",
                            dict(
                                channel=channel,
                                pattern=args.pattern,
                                start=0,
                                steps=[i % (4 + channel) == 0 for i in range(16)],
                                expected_token=before["token"],
                            ),
                        )
                        report["stages"]["steps_" + str(channel)]["after"] = changed
                        assert (await call("fl_read_steps", query))["state"] == changed["state"]
                        if changed["edit_id"]:
                            await restore(changed)
                        assert await call("fl_read_steps", query) == before
                        save()
                if args.writes:
                    before = await call(
                        "fl_read_target", dict(scope="pattern", index=args.empty_pattern)
                    )
                    created = await remember(
                        "fl_create_pattern",
                        dict(
                            index=args.empty_pattern,
                            name="D Empty - Thử",
                            expected_token=before["token"],
                        ),
                    )
                    report["stages"]["create"] = created
                    await restore(created)
                    assert (
                        await call(
                            "fl_read_target", dict(scope="pattern", index=args.empty_pattern)
                        )
                        == before
                    )
                if args.clone:
                    assert args.writes, "--clone also requires --writes"
                    source = await call("fl_read_target", dict(scope="pattern", index=args.pattern))
                    dest = await call(
                        "fl_read_target", dict(scope="pattern", index=args.empty_pattern)
                    )
                    report["stages"]["clone"] = await call(
                        "fl_clone_pattern",
                        dict(
                            source=args.pattern,
                            destination=args.empty_pattern,
                            source_token=source["token"],
                            destination_token=dest["token"],
                        ),
                    )
                    report["clone_requires_project_reload"] = True
                report["final_state"] = await call("fl_read_state")
                report["workflow_verified"] = True
            except Exception as exc:
                report["error"] = str(exc)
                raise
            finally:
                for identity in reversed(receipts):
                    try:
                        await call("fl_revert_edit", {"edit_id": identity})
                    except Exception as exc:
                        report["cleanup_errors"].append(str(exc))
                save()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--writes", action="store_true")
    parser.add_argument("--clone", action="store_true")
    parser.add_argument("--channel", type=int, default=2)
    parser.add_argument("--mixer", type=int, default=17)
    parser.add_argument("--pattern", type=int, default=7)
    parser.add_argument("--empty-pattern", type=int, default=8)
    parser.add_argument("--route-source", type=int, default=1)
    parser.add_argument("--route-destination", type=int, default=1)
    try:
        asyncio.run(main(parser.parse_args()))
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
