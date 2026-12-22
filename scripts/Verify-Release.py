"""Verify an offline release before invoking pip. Standard library only."""

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path, PurePosixPath


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def verify(root):
    root = Path(root).expanduser().resolve(strict=True)
    manifest = root / "release-manifest.json"
    if manifest.stat().st_size > 1024 * 1024 or manifest.is_symlink():
        raise ValueError("Invalid release manifest")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    expected = {"python_minor": "%s.%s" % sys.version_info[:2],
                "platform": sys.platform, "bits": struct.calcsize("P") * 8}
    if data.get("schema") != 1 or data.get("runtime") != expected:
        raise ValueError("Release targets a different Python minor/platform/architecture")
    files = data.get("files")
    required = {"requirements-hashed.lock", "scripts/Install.ps1", "scripts/Verify-Release.py"}
    if not isinstance(files, dict) or not required <= files.keys() or len(files) > 512:
        raise ValueError("Invalid or incomplete release file list")
    for name, item in files.items():
        relative = PurePosixPath(name)
        if (relative.is_absolute() or ".." in relative.parts or "\\" in name
                or any(not re.fullmatch(r"[A-Za-z0-9_. -]+", p) for p in relative.parts)):
            raise ValueError("Invalid release-relative path")
        path = root.joinpath(*relative.parts)
        if path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError("Release file missing or redirected: " + name)
        if (not isinstance(item, dict) or type(item.get("bytes")) is not int
                or not 0 <= item["bytes"] <= 256 * 1024 * 1024
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                or path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]):
            raise ValueError("Release hash/size mismatch: " + name)
    wheels = {p.relative_to(root).as_posix() for p in (root / "wheels").glob("*.whl")}
    if not wheels or not wheels <= files.keys():
        raise ValueError("Missing or unlisted wheel; installation refused")
    return {"verified": True, "files": len(files), "runtime": expected,
            "server_version": data["server_version"], "publisher_signature_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.root)))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"verified": False, "error": str(exc)}))
        sys.exit(2)
