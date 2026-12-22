"""Check the Windows Python runtime before creating or modifying a venv."""

import json
import struct
import sys

supported = (sys.platform == "win32" and (3, 10) <= sys.version_info[:2] < (3, 13)
             and struct.calcsize("P") == 8)
print(json.dumps({"supported": supported, "python": sys.version,
                  "platform": sys.platform, "bits": struct.calcsize("P") * 8}))
sys.exit(0 if supported else 2)
