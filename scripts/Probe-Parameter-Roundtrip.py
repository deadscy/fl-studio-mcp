"""Explicit single-parameter write/read/receipt-restore test on a disposable project copy."""

import argparse
import asyncio
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from flstudio_mcp.compatibility import parameter_roundtrip

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 1, "observed_at_utc": datetime.now(timezone.utc).isoformat(),
              "status": "initializing", "source_identity_machine_verified": False}
    # Reserve before connecting or editing; never clobber an earlier report.
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)

    def checkpoint():
        # Replace atomically so a partial checkpoint cannot erase the last receipt.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                         dir=args.output.parent, prefix=args.output.name + ".",
                                         suffix=".tmp") as stream:
            temporary_path = Path(stream.name)
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(temporary_path, args.output)
        finally:
            temporary_path.unlink(missing_ok=True)

    parameters = StdioServerParameters(command=entry["command"], args=entry["args"],
                                      env={**os.environ, **entry["env"]}, cwd=str(ROOT))
    try:
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()

                async def call(name, values):
                    response = await session.call_tool(name, values)
                    if response.isError:
                        raise ValueError(name + ": " + str(response.content))
                    return json.loads(next(c.text for c in response.content if c.type == "text"))

                report["capabilities"] = await call("fl_capabilities", {})
                if report["capabilities"].get("backend") == "simulation":
                    raise ValueError("Roundtrip evidence requires a real FL host")
                report["tool_count"] = len((await session.list_tools()).tools)
                await parameter_roundtrip(
                    call, {"scope": args.scope, "index": args.index, "slot": args.slot},
                    args.parameter, args.plugin_name, args.parameter_name, args.value,
                    report, checkpoint,
                )
    except Exception as exc:
        # AnyIO can wrap the original guard error in a TaskGroup exception.
        # Preserve the specific reason already recorded by the roundtrip.
        report["status"] = "needs_review"
        report.setdefault("error", str(exc))
        report["session_error"] = str(exc)
        checkpoint()
        print(json.dumps({"status": report["status"], "error": report["error"]}))
        return 2
    print(json.dumps({"status": report["status"], "write_tested": report["write_tested"],
                      "restore_verified": report["restore_verified"]}))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--scope", choices=("channel", "mixer"), required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--slot", type=int, default=-1)
    parser.add_argument("--parameter", type=int, required=True)
    parser.add_argument("--plugin-name", required=True)
    parser.add_argument("--parameter-name", required=True)
    parser.add_argument("--value", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(asyncio.run(main(parser.parse_args())))
