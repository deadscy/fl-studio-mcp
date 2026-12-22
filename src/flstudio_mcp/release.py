"""Offline RC evidence gate. Verifies bindings and checksums, never operates FL."""

import hashlib
import json
import re
from pathlib import Path

from .piano import strict_json
from .wav_validation import file_fingerprint

REQUIRED_GATES = (
    "tests", "contract", "guard_restore", "piano", "patterns", "arrangement_ui",
    "save_reopen", "render", "analysis", "compatibility", "connection",
    "installation", "preservation",
)
MAX_REPORT = 2 * 1024 * 1024


def read_report(path):
    path = Path(path).absolute()
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Evidence path redirected")
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT + 1)
    return strict_json(raw.decode("utf-8"), MAX_REPORT)


def fingerprint(path):
    return file_fingerprint(Path(path))


def check_release(manifest_path):
    """Audit a manifest's explicit claims. Operator attestations remain attestations."""
    manifest_path = Path(manifest_path).absolute()
    data = read_report(manifest_path)
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not isinstance(data.get("candidate"), dict)
            or not isinstance(data.get("gates"), dict)):
        raise ValueError("Invalid RC manifest")
    candidate = data["candidate"]
    if (not isinstance(candidate.get("version"), str)
            or not re.fullmatch(r"\d+\.\d+\.\d+(?:rc\d+)?", candidate["version"])
            or candidate.get("tool_count") != 64
            or candidate.get("controller_version") != "0.8.0"
            or candidate.get("protocol_version") != 1):
        raise ValueError("Candidate version/tool/controller contract mismatch")
    findings, verified = [], []

    def resolve_file(reference):
        if (not isinstance(reference, dict) or not isinstance(reference.get("path"), str)
                or not isinstance(reference.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", reference["sha256"])
                or type(reference.get("bytes")) is not int):
            raise ValueError("Evidence requires path, byte count and SHA256")
        path = Path(reference["path"])
        if not path.is_absolute():
            path = manifest_path.parent / path
        path = path.absolute()
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Evidence file redirected")
        actual = fingerprint(path)
        if actual != {"sha256": reference["sha256"], "bytes": reference["bytes"]}:
            raise ValueError("Evidence file changed: " + str(path))
        return path

    for gate in REQUIRED_GATES:
        row = data["gates"].get(gate)
        if not isinstance(row, dict) or row.get("status") != "passed":
            findings.append({"gate": gate, "reason": "missing or not passed"})
            continue
        refs = row.get("evidence")
        if (not isinstance(refs, list) or not 1 <= len(refs) <= 64
                or not isinstance(row.get("scope"), str) or not row["scope"].strip()):
            raise ValueError("Gate requires bounded evidence and explicit scope: " + gate)
        verified.extend(str(resolve_file(ref)) for ref in refs)

    render = data.get("render")
    if (not isinstance(render, dict) or not isinstance(render.get("job_id"), str)
            or not re.fullmatch(r"[0-9a-f]{32}", render["job_id"])):
        raise ValueError("Current render job required")
    wav = resolve_file(render.get("file"))
    if wav.suffix.lower() != ".wav":
        raise ValueError("Listening evidence must bind the current WAV")
    listening = data.get("listening", {})
    approved = (isinstance(listening, dict) and listening.get("status") == "approved"
                and listening.get("source") == "human_user"
                and listening.get("job_id") == render["job_id"]
                and listening.get("sha256") == render["file"]["sha256"]
                and isinstance(listening.get("statement"), str)
                and bool(listening["statement"].strip()))
    if not approved:
        findings.append({"gate": "listening", "reason": "current render needs human approval"})
    limits = data.get("known_limits")
    if not isinstance(limits, list) or not limits or any(
            not isinstance(item, str) or not item.strip() for item in limits):
        raise ValueError("Supported scope and operational limits must be explicit")
    if type(data.get("open_critical_issues")) is not int or data["open_critical_issues"] < 0:
        raise ValueError("Open critical issue count required")
    if data["open_critical_issues"]:
        findings.append({"gate": "critical_issues", "reason": "unresolved critical issue"})
    return {
        "schema_version": 1, "candidate": candidate,
        "status": "ready_for_promotion" if not findings else "needs_review",
        "ready_for_1_0": not findings, "findings": findings,
        "verified_evidence_files": sorted(set(verified)), "listening_approved": approved,
        "render_job_id": render["job_id"], "render_sha256": render["file"]["sha256"],
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "known_limits": limits, "daw_writes": 0, "automatic_promotion": False,
        "claim_limit": "Checks local evidence bindings; not a publisher signature or "
                       "independent proof of UI observations, source identity or listening",
    }


def record_listening(manifest_path, job_id, expected_sha256, statement, source="human_user"):
    """Call only after an actual user's approval for this exact rendered file."""
    from filelock import FileLock

    from .storage import atomic_write

    path = Path(manifest_path).absolute()
    if source != "human_user" or not isinstance(statement, str) or not statement.strip():
        raise ValueError("A real human approval statement is required")
    with FileLock(str(path) + ".lock", timeout=1):
        check_release(path)  # Check all evidence and current WAV before writing anything.
        data = read_report(path)
        render = data["render"]
        if job_id != render["job_id"] or expected_sha256 != render["file"]["sha256"]:
            raise ValueError("Approval does not bind the current render")
        previous = data.get("listening", {})
        if previous.get("status") == "approved":
            if previous.get("statement") == statement:
                return {"changed": False, **check_release(path)}
            raise ValueError("Existing listening receipt retained; inspect before replacement")
        data["listening"] = {"status": "approved", "source": source, "job_id": job_id,
                             "sha256": expected_sha256, "statement": statement}
        atomic_write(path, json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False))
        return {"changed": True, **check_release(path)}
