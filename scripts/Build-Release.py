"""Build an offline bundle for this Windows Python minor; no user FL files are included."""

import argparse
import email
import hashlib
import json
import os
import runpy
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path


def run(args):
    root = Path(__file__).resolve().parents[1]
    output = args.output.expanduser().absolute()
    output.mkdir(parents=True, exist_ok=False)
    wheels = output / "wheels"
    wheels.mkdir()
    cache = (
        ["--no-index", "--find-links", str(args.wheel_cache.resolve())] if args.wheel_cache else []
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "download",
            *cache,
            "--only-binary=:all:",
            "--dest",
            str(wheels),
            "-r",
            str(root / "requirements.lock"),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            *cache,
            "--no-deps",
            "--wheel-dir",
            str(wheels),
            str(root),
        ],
        check=True,
    )
    pinned = {}
    server_version = None
    for wheel in sorted(wheels.glob("*.whl")):
        with zipfile.ZipFile(wheel) as archive:
            names = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            if len(names) != 1:
                raise ValueError("Ambiguous wheel metadata: " + wheel.name)
            info = email.message_from_bytes(archive.read(names[0]))
        key = info["Name"].lower().replace("_", "-")
        if key in pinned:
            raise ValueError("Duplicate package wheels: " + key)
        pinned[key] = (info["Version"], hashlib.sha256(wheel.read_bytes()).hexdigest())
        if key == "flstudio-mcp-phase-a":
            server_version = info["Version"]
    if server_version is None:
        raise ValueError("Project wheel missing")
    (output / "requirements-hashed.lock").write_text(
        "# Generated from wheels verified by release-manifest.json\n"
        + "\n".join(
            f"{name}=={version} --hash=sha256:{digest}"
            for name, (version, digest) in sorted(pinned.items())
        )
        + "\n",
        encoding="utf-8",
    )
    (output / "scripts").mkdir()
    for path in (root / "scripts").iterdir():
        if path.is_file() and path.suffix in {".py", ".ps1"}:
            shutil.copyfile(path, output / "scripts" / path.name)
    shutil.copytree(root / "docs", output / "docs")
    shutil.copyfile(root / "README.md", output / "README.md")
    if (root / "CHANGELOG.md").is_file():
        shutil.copyfile(root / "CHANGELOG.md", output / "CHANGELOG.md")
    runtime = {
        "python_minor": "%s.%s" % sys.version_info[:2],
        "platform": sys.platform,
        "bits": struct.calcsize("P") * 8,
    }
    paths = sorted(p for p in output.rglob("*") if p.is_file())
    manifest = {
        "schema": 1,
        "server_version": server_version,
        "runtime": runtime,
        "source_requirements_sha256": hashlib.sha256(
            (root / "requirements.lock").read_bytes()
        ).hexdigest(),
        "files": {
            p.relative_to(output).as_posix(): {
                "bytes": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
            for p in paths
        },
        "publisher_signature_verified": False,
    }
    with (output / "release-manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    verified = runpy.run_path(str(output / "scripts/Verify-Release.py"))["verify"](output)
    archive = output.with_name(output.name + ".zip")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as stream:
        for path in sorted(p for p in output.rglob("*") if p.is_file()):
            stream.write(path, output.name + "/" + path.relative_to(output).as_posix())
    receipt = {
        "bundle": str(output),
        "archive": str(archive),
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "packages": len(pinned),
        **verified,
    }
    with output.with_name(output.name + ".receipt.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory only")
    parser.add_argument(
        "--wheel-cache", type=Path, help="Offline cache including pinned build tools"
    )
    run(parser.parse_args())
