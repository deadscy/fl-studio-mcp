"""Source/bundle entry point; same flags as flstudio_mcp desktop."""

import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "src"
if source.is_dir():
    sys.path.insert(0, str(source))

from flstudio_mcp.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
