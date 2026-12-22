"""Observe already loaded plugin metadata/parameters via real MCP; no loading or DAW writes."""

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from flstudio_mcp.compatibility import inspect_plugin, validate_ref

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    refs = [{"scope": "channel", "index": index, "slot": -1} for index in args.channel]
    for value in args.effect:
        index, slot = map(int, value.split(":"))
        if not 0 <= index <= 999 or not 0 <= slot <= 9:
            raise ValueError("Effect ref must be mixer0..999:slot0..9")
        refs.append({"scope": "mixer", "index": index, "slot": slot})
    if not 1 <= len(refs) <= 16 or len({tuple(r.values()) for r in refs}) != len(refs):
        raise ValueError("Choose 1..16 unique loaded plugin refs")
    for ref in refs:
        validate_ref(ref)
    if args.output.exists():
        raise ValueError("Choose a new report path")
    report = {"daw_write_operations": [], "targets": [],
              "other_hosts_or_plugins_verified": False}
    parameters = StdioServerParameters(command=entry["command"], args=entry["args"],
                                      env={**os.environ, **entry["env"]}, cwd=str(ROOT))
    async with stdio_client(parameters) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()

            async def call(name, values=None):
                result = await session.call_tool(name, values or {})
                if result.isError:
                    raise ValueError(name + ": " + str(result.content))
                return json.loads(next(c.text for c in result.content if c.type == "text"))

            report["capabilities"] = await call("fl_capabilities")
            if report["capabilities"].get("backend") == "simulation":
                raise ValueError("Compatibility evidence requires a real FL host")
            report["tool_count"] = len((await session.list_tools()).tools)
            report["before"] = await call("fl_read_arrangement")
            if report["before"]["state"]["playing"] or report["before"]["state"]["recording"]:
                raise ValueError("Run compatibility probe stopped and Record off")
            for ref in refs:
                try:
                    row = await inspect_plugin(call, ref, args.parameter_limit,
                                               args.parameter_start)
                except ValueError as exc:
                    row = {"ref": ref, "status": "needs_review", "error": str(exc),
                           "write_tested": False, "render_tested": False}
                report["targets"].append(row)
            report["after"] = await call("fl_read_arrangement")
            report["daw_state_unchanged"] = report["before"]["state"] == report["after"]["state"]
    report["observed_at_utc"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # A new evidence file only, so an earlier compatibility run remains reviewable.
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)
    print(json.dumps({"targets": [{"ref": t["ref"], "status": t["status"]}
                                  for t in report["targets"]],
                      "daw_state_unchanged": report["daw_state_unchanged"]}))
    return 0 if report["daw_state_unchanged"] and all(
        t["status"] != "needs_review" for t in report["targets"]
    ) else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--channel", type=int, action="append", default=[])
    parser.add_argument("--effect", action="append", default=[], help="MIXER_INDEX:SLOT_INDEX")
    parser.add_argument("--parameter-limit", type=int, choices=range(1, 257), default=128)
    parser.add_argument("--parameter-start", type=int, default=0,
                        help="Bounded range start; nonzero ranges are not full inventories")
    parser.add_argument("--output", type=Path, required=True, help="New report path")
    raise SystemExit(asyncio.run(main(parser.parse_args())))
