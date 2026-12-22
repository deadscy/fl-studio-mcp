import copy
import hashlib
import logging
import os
import threading
import time
import uuid

import mido
from filelock import FileLock, Timeout

from .config import Config
from .controller import (
    ARRANGEMENT_READS,
    PAGE_OPS,
    PLUGIN_READS,
    WORKFLOW_READS,
    BridgeError,
    decode_frame,
    encode_frame,
    validate_request,
)

LOG = logging.getLogger(__name__)
READS = {"capabilities", "state", *PAGE_OPS, *WORKFLOW_READS, *PLUGIN_READS, *ARRANGEMENT_READS}
# These controller errors occur before a setter is dispatched. Everything else is
# conservatively unknown after sending a write, including malformed/error replies.
REJECTED = {"invalid_request", "expired", "recording", "playing", "edit_not_found", "busy",
            "id_collision"}
# In particular, arrangement verification can return conflict AFTER its setter.
# Do not infer "nothing changed" from a generic conflict/unsupported/index error.


def backend():
    # Do not allow MIDO_BACKEND to silently select a different driver.
    return mido.Backend("mido.backends.rtmidi")


def list_ports():
    midi = backend()
    return {"inputs": midi.get_input_names(), "outputs": midi.get_output_names()}


class MidiClient:
    def __init__(self, config: Config, midi_backend=None):
        self.config = config
        self.midi = midi_backend if midi_backend is not None else backend()
        self._mutex = threading.RLock()
        self._input = None
        self._output = None
        self._last_request = None
        self._last_write = None
        self._uncertain_writes = []
        self._uncertain_total = 0
        self._last_success_at = None
        # All servers consuming the same response port must share a lock, regardless of log dir.
        from os import environ
        from pathlib import Path
        lock_dir = Path(environ.get("LOCALAPPDATA", str(Path.home()))) / "FLStudioMCPPhaseA"
        lock_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(config.response_port.encode("utf-8")).hexdigest()[:24]
        self._lease = FileLock(str(lock_dir / (digest + ".lock")))

    def _open(self):
        if self._input is not None:
            return
        inputs = self.midi.get_input_names()
        outputs = self.midi.get_output_names()
        if self.config.request_port not in outputs or self.config.response_port not in inputs:
            raise BridgeError("port_missing", "Exact MIDI port names not found; run ports/doctor")
        try:
            self._lease.acquire(timeout=0)
        except Timeout as exc:
            raise BridgeError("bridge_in_use",
                              "Another MCP process owns this response port") from exc
        try:
            self._input = self.midi.open_input(self.config.response_port)
            self._output = self.midi.open_output(self.config.request_port)
        except Exception:
            self._close()
            raise

    def _close(self):
        for port in (self._input, self._output):
            if port is not None:
                try:
                    port.close()
                except Exception:
                    LOG.warning("MIDI close failed", exc_info=True)
        self._input = self._output = None
        self._lease.release()

    def close(self):
        with self._mutex:
            self._close()

    def connection_status(self):
        """Local observations only: holding ports does not prove FL is alive."""
        with self._mutex:
            return copy.deepcopy({
                "backend": "midi", "ports_open": self._input is not None,
                "server_pid": os.getpid(),
                "lease_owned": self._lease.is_locked,
                "request_port": self.config.request_port,
                "response_port": self.config.response_port,
                "timeout_seconds": self.config.timeout,
                "last_success_at": self._last_success_at,
                "last_request": self._last_request, "last_write": self._last_write,
                "uncertain_writes": self._uncertain_writes,
                "uncertain_total": self._uncertain_total,
                "uncertainty_scope": "this server process; last 16 unknown writes retained",
                "live_verified_now": False, "automatic_retry": False,
            })

    def reconnect(self):
        """Release this client's handles and perform two read-only handshakes."""
        with self._mutex:
            self._close()
            result = {"available": False, "daw_writes": 0, "automatic_retry": False}
            try:
                result["capabilities"] = self.request("capabilities")
                result["state"] = self.request("state")
                result["available"] = True
            except BridgeError as exc:
                self._close()
                result["error"] = {"code": exc.code, "message": str(exc)}
            result["connection"] = self.connection_status()
            return result

    def disconnect(self):
        """Explicitly release only this process's connection; retain unknown-write diagnostics."""
        with self._mutex:
            self._close()
            return {"disconnected": True, "daw_writes": 0,
                    "connection": self.connection_status()}

    def _record(self, identity, op, start, sent, outcome, error=None):
        item = {"id": identity, "op": op, "send_attempted": sent, "outcome": outcome,
                "elapsed_ms": round((time.monotonic() - start) * 1000, 3),
                "error_code": error}
        self._last_request = item
        if op not in READS:
            self._last_write = item
            if outcome == "unknown":
                self._uncertain_total += 1
                self._uncertain_writes = [*self._uncertain_writes[-15:], item]

    def request(self, op, args=None):
        with self._mutex:
            identity = uuid.uuid4().hex
            request = {"kind": "request", "id": identity, "op": op, "args": args or {},
                       "expires_at": time.time() + self.config.timeout}
            validate_request(request)
            frame = encode_frame(request)
            start = time.monotonic()
            sent = False
            try:
                self._open()
                deadline = start + self.config.timeout
                if time.monotonic() >= deadline:
                    raise BridgeError("timeout", "Deadline elapsed opening MIDI; request not sent")
                # A prior timed-out response is never accepted as a current result.
                sent = True  # send() can fail after the driver has accepted a frame.
                self._output.send(mido.Message("sysex", data=frame[1:-1]))
                while time.monotonic() < deadline:
                    for message in self._input.iter_pending():
                        if time.monotonic() >= deadline:
                            break
                        if message.type != "sysex":
                            continue
                        try:
                            response = decode_frame(message.bytes())
                        except (ValueError, TypeError, RecursionError):
                            LOG.warning("Ignored malformed MIDI frame")
                            continue
                        if response.get("kind") != "response" or response.get("id") != identity:
                            continue
                        if response.get("ok") is False:
                            error = response.get("error")
                            if (not isinstance(error, dict)
                                    or not isinstance(error.get("code"), str)
                                    or not isinstance(error.get("message"), str)):
                                raise BridgeError("invalid_response", "Invalid bridge error schema")
                            raise BridgeError(error["code"], error["message"])
                        if response.get("ok") is not True or not isinstance(
                                response.get("result"), dict):
                            raise BridgeError("invalid_response", "Invalid bridge response schema")
                        LOG.info("op=%s id=%s outcome=ok elapsed_ms=%.1f", op, identity,
                                 (time.monotonic() - start) * 1000)
                        self._last_success_at = time.time()
                        self._record(identity, op, start, sent, "response_received")
                        return response["result"]
                    time.sleep(0.01)
                raise BridgeError("timeout", "No FL response. Outcome unknown for writes; "
                                  "read state before retrying. Check MIDI mapping/Script output.")
            except BridgeError as exc:
                outcome = ("not_sent" if not sent else "rejected" if exc.code in REJECTED
                           else "unknown" if op not in READS else "read_failed")
                self._record(identity, op, start, sent, outcome, exc.code)
                if exc.code in {"timeout", "invalid_response"}:
                    self._close()
                LOG.warning("op=%s id=%s outcome=%s", op, identity, exc.code)
                raise
            except Exception as exc:
                self._close()
                self._record(identity, op, start, sent,
                             "unknown" if sent and op not in READS else "read_failed" if sent
                             else "not_sent", "midi_io_error")
                LOG.exception("MIDI I/O failed op=%s id=%s", op, identity)
                raise BridgeError("midi_io_error", "MIDI I/O failed; run doctor") from exc
