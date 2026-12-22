"""Read-only MCP recovery probe; --interactive keeps the same server alive across FL restarts."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from flstudio_mcp.storage import atomic_write

COMMANDS = {
    "status": "fl_connection_status", "reconnect": "fl_reconnect", "state": "fl_read_state",
    "arrangement": "fl_read_arrangement", "capabilities": "fl_capabilities",
    "disconnect": "fl_disconnect",
}


async def run(args):
    report = args.report.expanduser().absolute()
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("x", encoding="utf-8") as stream:
        stream.write('{"status":"starting","calls":[]}')
        stream.flush()
        os.fsync(stream.fileno())
    data = {"status": "running", "daw_writes": 0, "calls": []}
    atomic_write(report, json.dumps(data, indent=2))
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][args.server]
    params = StdioServerParameters(
        command=entry["command"], args=entry.get("args", []),
        env={**os.environ, **entry.get("env", {})}, cwd=str(args.config.resolve().parents[1]),
    )
    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                data["tool_count"] = len((await session.list_tools()).tools)

                async def call(command, label):
                    result = await session.call_tool(COMMANDS[command], {})
                    texts = [c.text for c in result.content if c.type == "text"]
                    value = json.loads(texts[0]) if not result.isError else texts
                    row = {"command": command, "label": label, "is_error": result.isError,
                           "result": value}
                    data["calls"].append(row)
                    atomic_write(report, json.dumps(data, indent=2, allow_nan=False))
                    print(json.dumps(row, allow_nan=False), flush=True)

                await call("status", "initial")
                if args.interactive:
                    print('Ready: one JSON line {"command":"reconnect","label":"after-restart"}; '
                          'commands: status/reconnect/disconnect/state/arrangement/'
                          'capabilities/exit',
                          flush=True)
                    while len(data["calls"]) < 256:
                        line = await asyncio.to_thread(input)
                        item = json.loads(line)
                        if not isinstance(item, dict) or set(item) - {"command", "label"}:
                            raise ValueError("Expected command and optional label only")
                        if item.get("command") == "exit":
                            break
                        if item.get("command") not in COMMANDS:
                            raise ValueError("Unknown read-only probe command")
                        label = item.get("label", "operator")
                        if not isinstance(label, str) or len(label) > 128:
                            raise ValueError("label must be a string up to 128 characters")
                        await call(item["command"], label)
                else:
                    await call("reconnect", "handshake")
                    await call("status", "after-handshake")
                    await call("disconnect", "release")
                data["status"] = "completed"
    except BaseException:
        data["status"] = "interrupted_or_failed"
        raise
    finally:
        atomic_write(report, json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--server", default="flstudio-phase-a")
    parser.add_argument("--report", type=Path, required=True, help="New path; refuses overwrite")
    parser.add_argument("--interactive", action="store_true")
    asyncio.run(run(parser.parse_args()))
