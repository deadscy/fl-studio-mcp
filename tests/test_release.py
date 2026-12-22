import hashlib
import json
import runpy
import struct
import sys
from pathlib import Path

import pytest

verify = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/Verify-Release.py"))[
    "verify"
]


@pytest.fixture
def release(tmp_path):
    names = [
        "requirements-hashed.lock",
        "scripts/Install.ps1",
        "scripts/Verify-Release.py",
        "wheels/example-1-py3-none-any.whl",
    ]
    files = {}
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"test contents, no executable wheel")
        files[name] = {
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    data = {
        "schema": 1,
        "server_version": "test",
        "runtime": {
            "python_minor": "%s.%s" % sys.version_info[:2],
            "platform": sys.platform,
            "bits": struct.calcsize("P") * 8,
        },
        "files": files,
    }
    (tmp_path / "release-manifest.json").write_text(json.dumps(data))
    return tmp_path, data


def test_manifest_accepts_intact_inventory_but_does_not_claim_publisher_signature(release):
    root, _ = release
    result = verify(root)
    assert result["verified"] and not result["publisher_signature_verified"]


@pytest.mark.parametrize("change", ["wheel_bytes", "script_bytes", "unlisted_wheel", "runtime"])
def test_tampered_or_wrong_runtime_release_refused_before_pip(release, change):
    root, data = release
    if change == "runtime":
        data["runtime"]["python_minor"] = "0.0"
        (root / "release-manifest.json").write_text(json.dumps(data))
    elif change == "unlisted_wheel":
        (root / "wheels/extra.whl").write_bytes(b"unlisted")
    else:
        target = (
            "wheels/example-1-py3-none-any.whl"
            if change == "wheel_bytes"
            else "scripts/Install.ps1"
        )
        (root / target).write_bytes(b"modified")
    with pytest.raises(ValueError):
        verify(root)


@pytest.mark.parametrize(
    "name", ["../outside", "C:/outside", "scripts/../../outside", r"..\outside"]
)
def test_release_path_traversal_refused(release, name):
    root, data = release
    data["files"][name] = {"bytes": 0, "sha256": "0" * 64}
    (root / "release-manifest.json").write_text(json.dumps(data))
    with pytest.raises(ValueError):
        verify(root)
