"""Experimental, single-mailbox file transport; also embedded into a FL controller.

FL-side work runs only in callbacks. No MIDI output, threads, sockets, directory
scans, arbitrary dispatch, or automatic write retry. The normal MIDI controller
is not changed by this module.
"""

import json
import math
import os
import time
import uuid

from .controller import (
    ARRANGEMENT_READS,
    PAGE_OPS,
    PLUGIN_READS,
    WORKFLOW_READS,
    BridgeError,
    validate_request,
)

FILE_PROTOCOL = 1
FILE_LIMIT = 32768
FILE_READS = frozenset(
    ("capabilities", "state") + PAGE_OPS + WORKFLOW_READS + PLUGIN_READS + ARRANGEMENT_READS
)
# Deliberately small write experiment; keep other writes unavailable in I1.
FILE_WRITES = frozenset(("set_channel_pan", "revert_edit"))


def file_json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def bad_number(value):
        raise ValueError("Non-finite JSON number")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            return bad_number(value)
        return number

    if len(data) > FILE_LIMIT:
        raise ValueError("File protocol size limit")
    value = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=bad_number,
        parse_float=finite_float,
    )
    if not isinstance(value, dict):
        raise ValueError("File protocol requires an object")
    return value


def file_bytes(value):
    data = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode(
        "ascii"
    )
    if len(data) > FILE_LIMIT:
        raise ValueError("File protocol size limit")
    return data


class FileHost:
    def __init__(self, root, runtime, allow_writes=False, now=None):
        self.root = os.fspath(root)
        self.runtime = runtime
        self.allow_writes = allow_writes
        self.now = now or time.time
        self.session = uuid.uuid4().hex
        self.seen = {}
        self.pending_envelope = None
        self.last_heartbeat = 0
        self.last_tick = None
        self.intervals_ms = []
        self.ticks = 0
        self.error = None
        self.closed = False

    def path(self, name):
        # All callers supply fixed filenames, never a path received over IPC.
        path = os.path.join(self.root, name)
        if os.path.islink(path):
            raise ValueError("Redirected file refused")
        return os.fsencode(path)

    def read(self, name):
        try:
            with open(self.path(name), "rb") as stream:
                return file_json(stream.read(FILE_LIMIT + 1))
        except FileNotFoundError:
            return None

    def write(self, name, value, durable=False):
        # Embedded Python I/O is probed separately. A partial file is never a
        # complete message; the external reader keeps polling strict JSON.
        with open(self.path(name), "wb") as stream:
            stream.write(file_bytes(value))
            stream.flush()
            if durable:
                os.fsync(stream.fileno())

    def heartbeat(self, force=False):
        now = self.now()
        if not force and now - self.last_heartbeat < 0.25:
            return
        self.write(
            "heartbeat.json",
            {
                "protocol": FILE_PROTOCOL,
                "session": self.session,
                "at": now,
                "active": not self.closed,
                "writes_enabled": self.allow_writes,
                "api_version": self.runtime.capabilities()["api_version"],
                "ticks": self.ticks,
                "intervals_ms": self.intervals_ms[-64:],
                "last_error": self.error,
            },
        )
        self.last_heartbeat = now

    def reply(self, envelope, response):
        value = {"protocol": FILE_PROTOCOL, "session": self.session, "response": response}
        try:
            if self.read("response.json") == value:
                return
        except (ValueError, OSError, UnicodeError):
            pass
        self.write("response.json", value)

    def reject(self, envelope, code, message):
        self.reply(
            envelope,
            {
                "kind": "response",
                "id": envelope["request"]["id"],
                "ok": False,
                "error": {"code": code, "message": message},
            },
        )

    def probe_io(self):
        # Only these owned, fixed fixture names are touched. Report observations,
        # not a claim about every filesystem primitive in FL's interpreter.
        result = {}
        for label, byte_path in (("str_binary", False), ("bytes_binary", True)):
            path = os.path.join(self.root, "probe-" + label + "-tiếng Việt.bin")
            if os.path.islink(path):
                raise ValueError("Redirected probe path")
            path = os.fsencode(path) if byte_path else path
            try:
                with open(path, "wb") as stream:
                    stream.write(b"FL-MCP-I1")
                    stream.flush()
                    os.fsync(stream.fileno())
                with open(path, "rb") as stream:
                    result[label] = {"roundtrip": stream.read(32) == b"FL-MCP-I1", "fsync": True}
            except Exception as exc:
                result[label] = {"error": type(exc).__name__}
        for label, operation in (("replace", os.replace), ("remove", os.remove)):
            src = self.path("probe-" + label + ".bin")
            dst = self.path("probe-" + label + "-moved.bin")
            try:
                with open(src, "wb") as stream:
                    stream.write(b"fixture")
                if label == "replace":
                    operation(src, dst)
                    with open(dst, "rb") as stream:
                        passed = stream.read(32) == b"fixture"
                else:
                    operation(src)
                    passed = not os.path.exists(src)
                result[label] = {"passed": passed}
            except Exception as exc:
                result[label] = {"error": type(exc).__name__}
        return {
            "observations": result,
            "daw_writes": 0,
            "python": __import__("sys").version,
            "root": self.root,
        }

    def process(self, envelope):
        if (
            set(envelope) != {"protocol", "session", "request"}
            or type(envelope["protocol"]) is not int
            or envelope["protocol"] != FILE_PROTOCOL
            or not isinstance(envelope["request"], dict)
        ):
            raise ValueError("Invalid file envelope")
        req = envelope["request"]
        probe = req.get("op") == "file_io_probe" and req.get("args") == {}
        validate_request({**req, "op": "state"} if probe else req, self.now())
        if envelope["session"] != self.session:
            self.reject(envelope, "session_changed", "Old controller/project session refused")
            return
        identity = req["id"]
        fingerprint = file_bytes(envelope)
        old = self.seen.get(identity)
        if old is not None:
            if old[0] != fingerprint:
                self.reject(envelope, "id_collision", "Request ID reused with different content")
            elif old[1] is not None:
                self.reply(envelope, old[1])
            return
        self.seen = {key: value for key, value in self.seen.items() if value[2] > self.now()}
        if len(self.seen) >= 256:
            self.reject(envelope, "busy", "Unexpired request ledger is full")
            return
        if req["op"] not in FILE_READS and not probe:
            if not self.allow_writes or req["op"] not in FILE_WRITES:
                self.reject(envelope, "writes_disabled", "I1 write operation not enabled")
                return
            if self.runtime.transport.isPlaying() or self.runtime.transport.isRecording():
                self.reject(envelope, "playing", "I1 writes require stopped playback/Record off")
                return
            # A durable marker precedes every setter. Failure here refuses dispatch.
            self.write("inflight.json", {"session": self.session, "request": req}, durable=True)
        # Reserve BEFORE dispatch, including a setter that raises or returns a
        # deferred response. Never evict an unexpired ID to make room.
        self.seen[identity] = (fingerprint, None, req["expires_at"])
        if probe:
            response = {"kind": "response", "id": identity, "ok": True, "result": self.probe_io()}
        else:
            response = self.runtime.handle(req)
        if response is None:
            self.pending_envelope = envelope
            return
        self.complete(envelope, response)

    def complete(self, envelope, response):
        if response.get("ok") and isinstance(response.get("result"), dict):
            result = dict(response["result"])
            if isinstance(result.get("operations"), dict):
                allowed = FILE_READS | (FILE_WRITES if self.allow_writes else frozenset())
                result["operations"] = {
                    op: bool(ok and op in allowed) for op, ok in result["operations"].items()
                }
            response = {**response, "result": result}
        identity = envelope["request"]["id"]
        prior = self.seen[identity]
        self.seen[identity] = (prior[0], response, prior[2])
        self.reply(envelope, response)

    def tick(self):
        if self.closed:
            return
        now = self.now()
        if self.last_tick is not None:
            self.intervals_ms = [*self.intervals_ms[-63:], round((now - self.last_tick) * 1000, 3)]
        self.last_tick = now
        self.ticks += 1
        try:
            self.heartbeat()
            if self.pending_envelope is not None:
                response = self.runtime.flush_pending()
                if response is not None:
                    envelope, self.pending_envelope = self.pending_envelope, None
                    self.complete(envelope, response)
            envelope = self.read("request.json")
            if envelope is not None:
                try:
                    self.process(envelope)
                except BridgeError as exc:
                    self.reject(envelope, exc.code, str(exc))
        except Exception as exc:
            # Avoid unbounded logs and avoid leaking project data in IPC errors.
            self.error = type(exc).__name__

    def project_load(self, status):
        if status == 0:
            self.session = uuid.uuid4().hex
            self.pending_envelope = None
            self.runtime.pending = None
            self.runtime.workflow_epoch += 1
            self.runtime.cache.clear()
            self.runtime.edits.clear()
            self.seen.clear()
            self.heartbeat(force=True)

    def close(self):
        self.closed = True
        self.heartbeat(force=True)
