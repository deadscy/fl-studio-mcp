"""Run the explicit I1 experimental transport CLI from a source checkout or bundle."""

import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "src"
if source.is_dir():
    sys.path.insert(0, str(source))

from flstudio_mcp.file_experiment import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
