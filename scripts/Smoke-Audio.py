"""G2 real MCP probe: read FL state and analyze owned renders; never changes DAW state."""

import argparse
import asyncio
import json
import os
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    parameters = StdioServerParameters(
        command=entry["command"], args=entry["args"],
        env={**os.environ, **entry["env"]}, cwd=str(ROOT),
    )
    report = {"daw_write_operations": [], "analyses": []}
    async with stdio_client(parameters) as (r, w):
        async with ClientSession(r, w, read_timeout_seconds=timedelta(seconds=180)) as session:
            await session.initialize()

            async def call(name, values=None):
                result = await session.call_tool(name, values or {})
                if result.isError:
                    raise RuntimeError(name + ": " + str(result.content))
                return json.loads(next(c.text for c in result.content if c.type == "text"))

            report["capabilities"] = await call("fl_capabilities")
            report["tool_count"] = len((await session.list_tools()).tools)
            assert report["tool_count"] in (61, 63, 64)
            report["before"] = await call("fl_read_arrangement")
            state = report["before"]["state"]
            assert not state["playing"] and not state["recording"]
            report["engine"] = await call("fl_audio_analysis_capabilities")
            assert report["engine"]["available"]
            for identity in args.job_id:
                result = await call("fl_analyze_render", {"job_id": identity})
                assert result["engine"]["executable_file"] == report["engine"]["executable_file"]
                assert not result["mastering_approved"] and not result["listened"]
                report["analyses"].append(result)
            report["after"] = await call("fl_read_arrangement")
            assert report["before"]["state"] == report["after"]["state"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"tool_count": report["tool_count"],
                      "jobs": len(report["analyses"]), "daw_state_unchanged": True}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--job-id", action="append", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/audio-smoke.json")
    asyncio.run(main(parser.parse_args()))
