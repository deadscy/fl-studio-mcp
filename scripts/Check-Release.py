"""Read-only acceptance audit; no MIDI, DAW writes or automatic promotion."""

import argparse
import json
import sys
from pathlib import Path

from flstudio_mcp.release import check_release

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, help="New report path, never overwrites")
    args = parser.parse_args()
    try:
        report = check_release(args.manifest)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2)
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["ready_for_1_0"] else 2)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "needs_review", "error": str(exc)}))
        sys.exit(2)
