import asyncio
import json
import runpy
from pathlib import Path

import pytest

from flstudio_mcp.release import REQUIRED_GATES, check_release, fingerprint, record_listening


@pytest.fixture
def acceptance(tmp_path):
    evidence = tmp_path / "checks.json"
    evidence.write_text('{"fixture":true}', encoding="utf-8")
    wav = tmp_path / "current.wav"
    wav.write_bytes(b"fixture bytes, not live audio")
    manifest = tmp_path / "acceptance.json"
    data = {
        "schema_version": 1,
        "candidate": {"version": "1.0.0rc1", "tool_count": 64,
                      "controller_version": "0.8.0", "protocol_version": 1},
        "gates": {gate: {"status": "passed", "scope": "unit fixture only",
                         "evidence": [{"path": str(evidence), **fingerprint(evidence)}]}
                  for gate in REQUIRED_GATES},
        "render": {"job_id": "a" * 32, "file": {"path": str(wav), **fingerprint(wav)}},
        "listening": {"status": "pending"},
        "known_limits": ["unit fixtures do not establish live acceptance"],
        "open_critical_issues": 0,
    }
    manifest.write_text(json.dumps(data), encoding="utf-8")
    return manifest, data, evidence, wav


def write(manifest, data):
    manifest.write_text(json.dumps(data), encoding="utf-8")


def approve(manifest, data):
    return record_listening(manifest, data["render"]["job_id"],
                            data["render"]["file"]["sha256"], "unit human-approval fixture")


def test_numeric_evidence_cannot_replace_human_listening(acceptance):
    manifest, data, _, _ = acceptance
    before = manifest.read_bytes()
    report = check_release(manifest)
    assert not report["ready_for_1_0"] and report["findings"] == [
        {"gate": "listening", "reason": "current render needs human approval"}]
    assert manifest.read_bytes() == before and report["daw_writes"] == 0
    assert approve(manifest, data)["ready_for_1_0"]
    assert not approve(manifest, data)["changed"]


@pytest.mark.parametrize("field,value", [
    ("job_id", "b" * 32), ("sha256", "0" * 64), ("source", "agent"),
    ("statement", ""), ("status", "not_assessed"),
])
def test_old_or_unbound_listening_does_not_pass(acceptance, field, value):
    manifest, data, _, _ = acceptance
    approve(manifest, data)
    data = json.loads(manifest.read_text())
    data["listening"][field] = value
    write(manifest, data)
    assert not check_release(manifest)["ready_for_1_0"]


@pytest.mark.parametrize("which", ["evidence", "wav"])
def test_tampered_evidence_or_audio_refuses_approval_without_modifying_manifest(acceptance, which):
    manifest, data, evidence, wav = acceptance
    target = evidence if which == "evidence" else wav
    target.write_bytes(target.read_bytes() + b"changed")
    before = manifest.read_bytes()
    with pytest.raises(ValueError, match="changed"):
        approve(manifest, data)
    assert manifest.read_bytes() == before


def test_missing_gate_and_critical_issue_block_promotion(acceptance):
    manifest, data, _, _ = acceptance
    del data["gates"]["piano"]
    data["open_critical_issues"] = 1
    write(manifest, data)
    assert {f["gate"] for f in approve(manifest, data)["findings"]} == {
        "piano", "critical_issues"}


def test_wrong_approval_binding_preserves_manifest(acceptance):
    manifest, _, _, _ = acceptance
    before = manifest.read_bytes()
    with pytest.raises(ValueError, match="does not bind"):
        record_listening(manifest, "b" * 32, "0" * 64, "wrong render")
    assert manifest.read_bytes() == before


def test_public_contract_is_frozen():
    root = Path(__file__).resolve().parents[1]
    capture = runpy.run_path(str(root / "scripts/Capture-Contract.py"))["capture"]
    assert asyncio.run(capture()) == json.loads(
        (root / "docs/contracts/mcp-tools-v1.json").read_text())
