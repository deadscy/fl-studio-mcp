"""Stage-F real MCP smoke. --writes changes/restores controls on a project COPY.

Does not place clips or save/render. --playback starts playback briefly, then stops.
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
    params = StdioServerParameters(
        command=entry["command"],
        args=entry["args"],
        env={**os.environ, **entry["env"]},
        cwd=str(ROOT),
    )
    report = {"backend": "real-midi", "cleanup_errors": [], "playlist_pages": []}
    receipts = []
    started = False
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()

            async def call(name, values=None, error=None):
                result = await client.call_tool(name, values or {})
                if error:
                    assert result.isError and error in str(result.content), result
                    return {"expected_error": error, "observed": str(result.content)}
                if result.isError:
                    raise RuntimeError(name + ": " + str(result.content))
                return json.loads(next(c.text for c in result.content if c.type == "text"))

            async def restore(edit):
                result = await call("fl_revert_edit", {"edit_id": edit["edit_id"]})
                receipts.remove(edit["edit_id"])
                return result

            try:
                report["tool_count"] = len((await client.list_tools()).tools)
                assert report["tool_count"] in (51, 57, 58, 60, 61, 63, 64)
                report["capabilities"] = await call("fl_capabilities")
                before = report["initial"] = await call("fl_read_arrangement")
                cursor, count = 1, 0
                while cursor is not None:
                    page = await call("fl_list_playlist_tracks", {"start": cursor, "limit": 16})
                    assert page["total"] is None and not page["clips_available"]
                    assert [v["index"] for v in page["items"]] == list(
                        range(cursor, cursor + page["returned"])
                    )
                    count += page["returned"]
                    report["playlist_pages"].append(page)
                    cursor = page["next_start"]
                assert count == 128
                if args.writes:
                    assert not before["state"]["playing"] and not before["state"]["recording"]
                    mode = "song" if before["state"]["mode"] == 0 else "pattern"
                    edit = report["mode_edit"] = await call(
                        "fl_set_playback_mode", {"mode": mode, "expected_token": before["token"]}
                    )
                    receipts.append(edit["edit_id"])
                    assert (await call("fl_read_arrangement"))["state"]["mode"] == edit["state"][
                        "mode"
                    ]
                    assert not (
                        await call(
                            "fl_set_playback_mode", {"mode": mode, "expected_token": edit["token"]}
                        )
                    )["changed"]
                    report["stale_guard"] = await call(
                        "fl_set_playback_mode",
                        {"mode": mode, "expected_token": before["token"]},
                        "conflict",
                    )
                    report["mode_restore"] = await restore(edit)
                    current = await call("fl_read_arrangement")
                    assert current["state"]["mode"] == before["state"]["mode"]
                    if (
                        current["state"]["mode"] == 1
                        and current["state"]["song_length_ticks"] >= current["state"]["ppq"]
                    ):
                        seek = report["seek"] = await call(
                            "fl_set_song_position",
                            {
                                "position_ticks": current["state"]["ppq"],
                                "expected_token": current["token"],
                            },
                        )
                        receipts.append(seek["edit_id"])
                        assert (await call("fl_read_arrangement"))["state"][
                            "position_ticks"
                        ] == current["state"]["ppq"]
                        report["seek_restore"] = await restore(seek)
                    else:
                        report["seek_not_exercised"] = (
                            "Needs a nonempty Song; create arrangement through UI first"
                        )
                if args.playback:
                    assert not before["state"]["playing"] and not before["state"]["recording"]
                    await call("fl_transport", {"action": "play"})
                    started = True
                    current = await call("fl_read_arrangement")
                    report["playing_guard"] = await call(
                        "fl_set_playback_mode",
                        {"mode": "song", "expected_token": current["token"]},
                        "playing",
                    )
                    await asyncio.sleep(0.2)
                    report["playing_meter"] = await call("fl_read_audio_levels")
                    await call("fl_transport", {"action": "stop"})
                    started = False
                report["arrangement_smoke_verified"] = True
            except Exception as exc:
                report["error"] = str(exc)
                raise
            finally:
                if started:
                    try:
                        await call("fl_transport", {"action": "stop"})
                    except Exception as exc:
                        report["cleanup_errors"].append(str(exc))
                for identity in reversed(receipts):
                    try:
                        await call("fl_revert_edit", {"edit_id": identity})
                    except Exception as exc:
                        report["cleanup_errors"].append(str(exc))
                report["final"] = await call("fl_read_arrangement")
                if args.output:
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "verified": report["arrangement_smoke_verified"],
                "cleanup_errors": report["cleanup_errors"],
                "final": report["final"],
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".local/mcp.config.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--writes", action="store_true")
    parser.add_argument("--playback", action="store_true")
    try:
        asyncio.run(main(parser.parse_args()))
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
