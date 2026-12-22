"""G1 real-MCP journal smoke: creates/abandons a journal, never writes DAW state."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main(args):
    entry = json.loads(args.config.read_text(encoding="utf-8-sig"))["mcpServers"][
        "flstudio-phase-a"
    ]
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    parameters = StdioServerParameters(
        command=entry["command"],
        args=entry["args"],
        env={**os.environ, **entry["env"]},
        cwd=str(ROOT),
    )
    report = {"backend": "real-midi", "daw_write_operations": [], "cleanup_errors": []}

    def save():
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    async def transaction(callback):
        async with stdio_client(parameters) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()

                async def call(name, values):
                    result = await session.call_tool(name, values)
                    if result.isError:
                        raise RuntimeError(name + ": " + str(result.content))
                    return json.loads(next(c.text for c in result.content if c.type == "text"))

                return await callback(call, session)

    async def create(call, session):
        assert len((await session.list_tools()).tools) in (61, 63, 64)
        report["validation"] = await call("fl_song_validate_plan", {"plan": plan})
        created = await call("fl_song_create", {"plan": plan})
        report["workflow_id"] = created["workflow_id"]
        save()
        return await call(
            "fl_song_begin",
            {
                "workflow_id": created["workflow_id"],
                "expected_revision": created["revision"],
                "step_id": "setup",
            },
        )

    pending = report["before_restart"] = await transaction(create)
    save()

    async def resume(call, session):
        current = await call("fl_song_status", {"workflow_id": report["workflow_id"]})
        cursor, found = 0, False
        while cursor is not None:
            registry = await call("fl_song_list", {"start": cursor, "limit": 16})
            found |= any(row["workflow_id"] == report["workflow_id"] for row in registry["items"])
            cursor = registry["next_start"]
        assert found
        assert current["pending"] == pending["pending"]
        assert current["revision"] == pending["revision"]
        recovered = await call(
            "fl_song_recover",
            {
                "workflow_id": report["workflow_id"],
                "expected_revision": current["revision"],
                "action": "observe",
            },
        )
        assert not recovered["retry_permitted"] and not recovered["daw_changed"]
        assert recovered["pending"] == pending["pending"]
        report["recovery"] = recovered
        closed = await call(
            "fl_song_recover",
            {
                "workflow_id": report["workflow_id"],
                "expected_revision": recovered["revision"],
                "action": "abandon",
            },
        )
        assert closed["phase"] == "abandoned" and closed["pending"] == pending["pending"]
        return closed

    report["final"] = await transaction(resume)
    report["song_smoke_verified"] = True
    save()
    print(
        json.dumps(
            {
                "song_smoke_verified": True,
                "daw_write_operations": [],
                "workflow_id": report["workflow_id"],
                "final_phase": report["final"]["phase"],
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
