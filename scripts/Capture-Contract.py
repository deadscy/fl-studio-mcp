"""Capture the public tool schemas/annotations without connecting to FL or opening MIDI."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from flstudio_mcp.server import create_server
from flstudio_mcp.simulation import SimulatedClient


async def capture():
    tools = await create_server(SimulatedClient()).list_tools()
    contract = [{"name": t.name, "inputSchema": t.inputSchema,
                 "annotations": t.annotations.model_dump(exclude_none=True)}
                for t in sorted(tools, key=lambda t: t.name)]
    canonical = json.dumps(contract, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"schema_version": 1, "tool_count": len(contract), "tools": contract,
            "contract_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "scope": "public schemas and annotations; does not verify runtime behavior"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(capture())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=True, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items() if k != "tools"}))
