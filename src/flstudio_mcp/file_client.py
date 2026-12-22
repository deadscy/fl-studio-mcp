"""Explicit opt-in client for the I1 file-transport experiment. Never opens MIDI."""

import copy
import logging
import math
import os
import threading
import time
import uuid
from pathlib import Path

from filelock import FileLock, Timeout

from .controller import BridgeError, validate_request
from .file_runtime import FILE_PROTOCOL, FILE_READS, FILE_WRITES, file_bytes, file_json
from .storage import atomic_write

LOG = logging.getLogger(__name__)
FILE_REJECTED = {
    "invalid_request",
    "expired",
    "recording",
    "playing",
    "edit_not_found",
    "busy",
    "id_collision",
    "writes_disabled",
    "session_changed",
}


def checked_root(root):
    raw = Path(root).expanduser().absolute()
    if raw.resolve() != raw or raw.is_symlink() or not raw.is_dir():
        raise ValueError("File IPC requires an existing, explicit, unredirected local directory")
    if str(raw).startswith(("\\\\", "//")):
        raise ValueError("Network file IPC is outside the I1 experiment")
    return raw


class FileClient:
    def __init__(self, root, timeout=3.0, allow_writes=False):
        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or not 0.1 <= timeout <= 10
        ):
            raise ValueError("File timeout must be 0.1..10 seconds")
        self.root = checked_root(root)
        self.timeout = timeout
        self.allow_writes = allow_writes
        self._lease = FileLock(str(self.root / ".client.lock"))
        self._mutex = threading.RLock()
        self._session = None
        self._last_request = None
        self._last_write = None
        self._last_success_at = None

    def path(self, name):
        path = self.root / name
        if path.resolve() != path or path.is_symlink():
            raise ValueError("Redirected file IPC path refused")
        return path

    def read(self, name):
        try:
            with self.path(name).open("rb") as stream:
                return file_json(stream.read(32769))
        except FileNotFoundError:
            return None

    def heartbeat(self):
        value = None
        for attempt in range(3):
            try:
                value = self.read("heartbeat.json")
                if value is not None:
                    break
            except (ValueError, OSError, UnicodeError, RecursionError):
                pass
            if attempt < 2:
                time.sleep(0.01)
        if not isinstance(value, dict):
            raise BridgeError("bridge_not_ready", "File controller has not published a heartbeat")
        session, at = value.get("session"), value.get("at")
        valid = (
            type(value.get("protocol")) is int
            and value["protocol"] == FILE_PROTOCOL
            and isinstance(session, str)
            and len(session) == 32
            and all(c in "0123456789abcdef" for c in session)
            and type(at) in (int, float)
            and math.isfinite(at)
            and -0.5 <= time.time() - at <= 2
            and value.get("active") is True
            and type(value.get("writes_enabled")) is bool
        )
        if not valid:
            raise BridgeError(
                "bridge_not_ready", "File controller heartbeat is stale/invalid/stopped"
            )
        return value

    def _open(self):
        if not self._lease.is_locked:
            try:
                self._lease.acquire(timeout=0)
            except Timeout as exc:
                raise BridgeError("bridge_in_use", "Another client owns this file mailbox") from exc

    def close(self):
        with self._mutex:
            self._lease.release()

    def connection_status(self):
        with self._mutex:
            try:
                pending = self.read("pending-write.json")
            except (ValueError, OSError, UnicodeError, RecursionError):
                pending = {"outcome": "unknown", "error": "unreadable_pending_marker"}
            return copy.deepcopy(
                {
                    "backend": "file_experimental",
                    "server_pid": os.getpid(),
                    "ipc_root": str(self.root),
                    "session": self._session,
                    "ports_open": False,
                    "lease_owned": self._lease.is_locked,
                    "writes_enabled_by_client": self.allow_writes,
                    "last_request": self._last_request,
                    "last_write": self._last_write,
                    "last_success_at": self._last_success_at,
                    "pending_write": pending,
                    "automatic_retry": False,
                    "live_verified_now": False,
                }
            )

    def disconnect(self):
        self.close()
        return {"disconnected": True, "daw_writes": 0, "connection": self.connection_status()}

    def reconnect(self):
        with self._mutex:
            self.close()
            self._session = None
            result = {"available": False, "daw_writes": 0, "automatic_retry": False}
            try:
                result["capabilities"] = self.request("capabilities")
                result["state"] = self.request("state")
                result["available"] = True
            except BridgeError as exc:
                self.close()
                result["error"] = {"code": exc.code, "message": str(exc)}
            result["connection"] = self.connection_status()
            return result

    def _record(self, request, start, sent, outcome, code=None):
        item = {
            "id": request["id"],
            "op": request["op"],
            "outcome": outcome,
            "send_attempted": sent,
            "error_code": code,
            "elapsed_ms": round((time.monotonic() - start) * 1000, 3),
        }
        self._last_request = item
        if request["op"] in FILE_WRITES:
            self._last_write = item
        LOG.info(
            "file op=%s id=%s outcome=%s code=%s elapsed_ms=%s",
            request["op"],
            request["id"],
            outcome,
            code,
            item["elapsed_ms"],
        )

    def review_pending(self, request_id, channel, expected_name, expected_pan, note):
        """Explicit operator acknowledgement after fresh native reads; never a DAW write.

        This does not prove which project is open or whether the old setter ran.
        It archives uncertainty and removes only the matching local write block.
        """
        if (
            not isinstance(request_id, str)
            or len(request_id) != 32
            or any(c not in "0123456789abcdef" for c in request_id)
            or not isinstance(note, str)
            or not 1 <= len(note.strip()) <= 400
            or type(channel) is not int
            or channel < 0
            or not isinstance(expected_name, str)
            or type(expected_pan) not in (int, float)
            or not math.isfinite(expected_pan)
            or not -1 <= expected_pan <= 1
        ):
            raise ValueError("Review requires channel/name/pan and an explicit operator note")
        with self._mutex:
            self._open()
            pending = self.read("pending-write.json")
            if not pending or pending.get("request", {}).get("id") != request_id:
                raise BridgeError("conflict", "Pending request ID does not match")
            before = self.request("state")
            observed = self.request("list_channels", {"start": channel, "limit": 1})
            after = self.request("state")
            items = observed.get("items", [])
            if (
                before.get("playing")
                or before.get("recording")
                or after.get("playing")
                or after.get("recording")
                or not items
                or items[0].get("index") != channel
                or items[0].get("name") != expected_name
                or abs(items[0]["pan"] - expected_pan) > 1e-5
            ):
                raise BridgeError(
                    "conflict", "Review observation differs; pending marker preserved"
                )
            report = {
                "pending": pending,
                "observed": observed,
                "state": after,
                "reviewed_at": time.time(),
                "operator_note": note,
                "source_identity_machine_verified": False,
                "daw_writes": 0,
                "replayed": False,
                "session": self._session,
            }
            destination = self.path("review-" + request_id + ".json")
            with destination.open("xb") as stream:
                stream.write(file_bytes(report))
                stream.flush()
                os.fsync(stream.fileno())
            self.path("pending-write.json").unlink()
            return {
                "reviewed": True,
                "archive": str(destination),
                "daw_writes": 0,
                "replayed": False,
                "source_identity_machine_verified": False,
            }

    def request(self, op, args=None):
        with self._mutex:
            req = {
                "kind": "request",
                "id": uuid.uuid4().hex,
                "op": op,
                "args": {} if args is None else args,
                "expires_at": time.time() + self.timeout,
            }
            probe = op == "file_io_probe" and req["args"] == {}
            validate_request({**req, "op": "state"} if probe else req)
            if (
                op not in FILE_READS
                and not probe
                and (not self.allow_writes or op not in FILE_WRITES)
            ):
                raise BridgeError(
                    "writes_disabled", "I1 only permits opt-in channel pan and restore"
                )
            start, sent = time.monotonic(), False
            writing = op in FILE_WRITES
            marker_owned = False
            try:
                self._open()
                beat = self.heartbeat()
                if self._session is not None and beat["session"] != self._session:
                    raise BridgeError(
                        "session_changed", "Controller/project changed; reconnect reads only"
                    )
                self._session = beat["session"]
                if writing:
                    if not beat["writes_enabled"]:
                        raise BridgeError("writes_disabled", "Controller write gate is disabled")
                    marker = self.path("pending-write.json")
                    # Exclusive creation survives a client crash. Do not clear a
                    # prior unknown outcome on startup, reconnect or a new write.
                    try:
                        with marker.open("xb") as stream:
                            stream.write(
                                file_bytes(
                                    {"request": req, "session": self._session, "outcome": "unknown"}
                                )
                            )
                            stream.flush()
                            os.fsync(stream.fileno())
                    except FileExistsError as exc:
                        raise BridgeError(
                            "needs_review", "Prior write outcome requires manual review"
                        ) from exc
                    marker_owned = True
                if time.monotonic() - start >= self.timeout:
                    raise BridgeError("timeout", "Deadline elapsed before publishing request")
                sent = True  # A filesystem call may fail after making the request visible.
                # Fixed bounded mailbox; partial JSON is ignored by the host.
                # Do not rename/unlink a file FL may have open on Windows.
                # Publish once; any I/O failure after this remains unknown.
                with self.path("request.json").open("wb") as stream:
                    stream.write(
                        file_bytes(
                            {"protocol": FILE_PROTOCOL, "session": self._session, "request": req}
                        )
                    )
                    stream.flush()
                    os.fsync(stream.fileno())
                while time.monotonic() - start < self.timeout:
                    # A reply from the prior controller session is not current
                    # success, even if it was written just before project reload.
                    current = self.heartbeat()
                    if current["session"] != self._session:
                        raise BridgeError(
                            "session_changed", "Controller/project changed while waiting"
                        )
                    try:
                        response = self.read("response.json")
                    except (ValueError, OSError, UnicodeError, RecursionError):
                        response = None  # Host may still be writing this bounded file.
                    if isinstance(response, dict):
                        raw = response.get("response")
                        if (
                            type(response.get("protocol")) is int
                            and response["protocol"] == FILE_PROTOCOL
                            and response.get("session") == self._session
                            and isinstance(raw, dict)
                            and raw.get("id") == req["id"]
                            and raw.get("kind") == "response"
                        ):
                            if raw.get("ok") is False:
                                error = raw.get("error")
                                if (
                                    not isinstance(error, dict)
                                    or not isinstance(error.get("code"), str)
                                    or not isinstance(error.get("message"), str)
                                ):
                                    raise BridgeError("invalid_response", "Invalid error schema")
                                raise BridgeError(error["code"], error["message"])
                            if raw.get("ok") is not True or not isinstance(raw.get("result"), dict):
                                raise BridgeError("invalid_response", "Invalid result schema")
                            if writing:
                                atomic_write(
                                    self.path("last-write.json"),
                                    file_bytes(
                                        {"request": req, "response": raw, "session": self._session}
                                    ),
                                )
                                self.path("pending-write.json").unlink()
                            self._last_success_at = time.time()
                            self._record(req, start, sent, "response_received")
                            return raw["result"]
                    time.sleep(0.01)
                raise BridgeError("timeout", "No file reply; write outcome unknown; do not retry")
            except Exception as exc:
                code = exc.code if isinstance(exc, BridgeError) else "file_io_error"
                rejected = code in FILE_REJECTED and code != "session_changed"
                # Session change is only known rejected before publishing; FL may
                # have applied a write before a reload while we awaited its reply.
                outcome = (
                    "not_sent"
                    if not sent
                    else "rejected"
                    if rejected
                    else "unknown"
                    if writing
                    else "read_failed"
                )
                if marker_owned and (not sent or rejected):
                    try:
                        self.path("pending-write.json").unlink(missing_ok=True)
                    except OSError:
                        # Retaining a local block is safer than masking the
                        # original failure or retaining the owner lease.
                        LOG.exception("Could not clear rejected/not-sent write marker")
                self._record(req, start, sent, outcome, code)
                self.close()
                if isinstance(exc, BridgeError):
                    raise
                raise BridgeError(
                    "file_io_error", "File I/O failed; inspect local diagnostics"
                ) from exc
