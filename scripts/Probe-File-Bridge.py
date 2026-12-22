"""Read benchmark and optional guarded pan roundtrip on an operator-confirmed project copy."""

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "src"
if source.is_dir():
    sys.path.insert(0, str(source))

from flstudio_mcp.client import MidiClient  # noqa: E402
from flstudio_mcp.config import Config  # noqa: E402
from flstudio_mcp.file_client import FileClient  # noqa: E402
from flstudio_mcp.storage import atomic_write  # noqa: E402


def main(args):
    if not 1 <= args.samples <= 100:
        raise ValueError("samples must be 1..100")
    if args.write_test and (
        args.backend != "file"
        or args.channel is None
        or args.expected_name is None
        or args.context != "idle"
    ):
        raise ValueError("Pan test requires file backend, idle context, channel and exact name")
    project = args.project_copy.resolve(strict=True)
    report = {
        "schema": 1,
        "status": "initializing",
        "backend": args.backend,
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "context_operator_label": args.context,
        "project_copy_operator_path": str(project),
        "project_copy_sha256": hashlib.sha256(project.read_bytes()).hexdigest(),
        "source_identity_machine_verified": False,
        "samples": [],
        "errors": [],
        "daw_write_test_requested": args.write_test,
        "automatic_retry": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream)

    def checkpoint():
        atomic_write(
            args.output.resolve(), json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False)
        )

    client = (
        FileClient(args.ipc_root, timeout=args.timeout, allow_writes=args.write_test)
        if args.backend == "file"
        else MidiClient(
            Config(
                request_port=args.request_port,
                response_port=args.response_port,
                timeout=args.timeout,
            )
        )
    )
    try:
        report["capabilities"] = client.request("capabilities")
        report["state_before"] = client.request("state")
        if args.context in ("idle", "playback"):
            if report["state_before"]["playing"] != (args.context == "playback"):
                raise ValueError("Native playing state disagrees with requested benchmark context")
        for index in range(args.samples):
            start = time.perf_counter()
            try:
                state = client.request("state")
                report["samples"].append(
                    {
                        "index": index,
                        "ms": round((time.perf_counter() - start) * 1000, 3),
                        "state": state,
                    }
                )
            except Exception as exc:
                report["errors"].append(
                    {"index": index, "code": getattr(exc, "code", "error"), "message": str(exc)}
                )
                # Stop at the first failure. Never hide an outage with read retries.
                break
        values = sorted(item["ms"] for item in report["samples"])
        if values:
            report["latency_ms"] = {
                "p50": values[math.ceil(len(values) * 0.5) - 1],
                "p95": values[math.ceil(len(values) * 0.95) - 1],
                "min": values[0],
                "max": values[-1],
            }
        report["channels_before"] = client.request("list_channels", {"start": 0, "limit": 8})
        report["arrangement"] = client.request("read_arrangement")
        checkpoint()
        if args.write_test:
            row = client.request("list_channels", {"start": args.channel, "limit": 1})["items"][0]
            if row["index"] != args.channel or row["name"] != args.expected_name:
                raise ValueError("Channel identity disagrees with operator observation")
            before = row["pan"]
            value = before - 0.125 if before > 0.75 else before + 0.125
            report["pan_before"] = before
            report["pan_requested"] = value
            report["status"] = "write_pending"
            checkpoint()
            report["edit"] = client.request(
                "set_channel_pan",
                {
                    "index": args.channel,
                    "expected_name": row["name"],
                    "expected_value": before,
                    "value": value,
                },
            )
            checkpoint()
            report["pan_after"] = client.request(
                "list_channels", {"start": args.channel, "limit": 1}
            )["items"][0]["pan"]
            if abs(report["pan_after"] - value) > 1e-5:
                raise ValueError("Independent pan readback failed; no automatic cleanup")
            report["restore"] = client.request(
                "revert_edit", {"edit_id": report["edit"]["edit_id"]}
            )
            checkpoint()
            report["pan_restored"] = client.request(
                "list_channels", {"start": args.channel, "limit": 1}
            )["items"][0]["pan"]
            if abs(report["pan_restored"] - before) > 1e-5:
                raise ValueError("Independent restore readback failed")
            report["restore_verified"] = True
        report["status"] = "passed" if not report["errors"] else "needs_review"
    except Exception as exc:
        report["status"] = "needs_review"
        report["error"] = {"code": getattr(exc, "code", "error"), "message": str(exc)}
    finally:
        report["connection"] = client.connection_status()
        client.close()
        checkpoint()
    print(
        json.dumps(
            {
                "status": report["status"],
                "samples": len(report["samples"]),
                "latency_ms": report.get("latency_ms"),
                "error": report.get("error"),
                "restore_verified": report.get("restore_verified", False),
            }
        )
    )
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("file", "midi"), required=True)
    parser.add_argument("--ipc-root", type=Path)
    parser.add_argument("--request-port", default="FL MCP Requests")
    parser.add_argument("--response-port", default="FL MCP Responses")
    parser.add_argument("--timeout", type=float, default=3)
    parser.add_argument("--context", choices=("idle", "playback", "modal"), default="idle")
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument(
        "--project-copy",
        type=Path,
        required=True,
        help="Operator-confirmed active project copy; not machine identity proof",
    )
    parser.add_argument("--write-test", action="store_true")
    parser.add_argument("--channel", type=int)
    parser.add_argument("--expected-name")
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(main(parser.parse_args()))
