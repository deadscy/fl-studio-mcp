# name=FL MCP Phase A
"""FL controller. Installer embeds bounded runtimes into one standalone file.

The wire codec is also imported by the external server, so both ends share one format.
FL-only modules are loaded by OnInit, never by ordinary Python imports/tests.
"""

import json
import math
import time

from .arrangement_runtime import (
    ARRANGEMENT_READS,
    ARRANGEMENT_WRITES,
    ArrangementMixin,
    validate_arrangement,
)
from .plugin_runtime import PLUGIN_READS, PLUGIN_WRITES, PluginMixin, validate_plugin
from .workflow_runtime import WORKFLOW_READS, WORKFLOW_WRITES, WorkflowMixin, validate_workflow

HEADER = bytes((0xF0, 0x7D)) + b"FLMCP" + bytes((1,))
MAX_FRAME = 4096
MAX_PAGE_FRAME = 1024  # Conservative reply budget verified with this Windows/FL MIDI path.
PAGE_OPS = ("list_channels", "list_mixer", "list_patterns")
EDIT_OPS = ("set_channel_volume", "set_channel_pan", "set_channel_mute",
            "set_mixer_volume", "set_mixer_pan", "set_mixer_mute")
OPS = (("capabilities", "state", "play", "stop", "set_tempo", "revert_edit")
       + PAGE_OPS + EDIT_OPS + WORKFLOW_READS + WORKFLOW_WRITES + PLUGIN_READS + PLUGIN_WRITES
       + ARRANGEMENT_READS + ARRANGEMENT_WRITES)
CONTROL_TOLERANCE = 1e-5  # Allows FL's normalized control quantization; not a dB tolerance.
_runtime = None
_device = None


class BridgeError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class DeferredVerification(Exception):
    def __init__(self, edit):
        self.edit = edit


def encode_frame(value, max_frame=MAX_FRAME):
    payload = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    frame = HEADER + payload.encode("ascii") + bytes((0xF7,))
    if len(frame) > max_frame:
        raise ValueError("Frame exceeds " + str(max_frame) + " bytes")
    return frame


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _bad_number(value):
    raise ValueError("Non-finite JSON number: " + value)


def decode_frame(frame):
    frame = bytes(frame)
    if not frame.startswith(HEADER) or not frame.endswith(bytes((0xF7,))):
        raise ValueError("Wrong protocol header or terminator")
    if len(frame) > MAX_FRAME:
        raise ValueError("Frame exceeds 4096 bytes")
    payload = frame[len(HEADER):-1]
    if any(value > 127 for value in payload):
        raise ValueError("Payload must be 7-bit ASCII")
    value = json.loads(payload.decode("ascii"), object_pairs_hook=_unique_object,
                       parse_constant=_bad_number)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def validate_request(request, now=None):
    if set(request) != {"kind", "id", "op", "args", "expires_at"}:
        raise BridgeError("invalid_request", "Unexpected request fields")
    identity = request["id"]
    if (request["kind"] != "request" or not isinstance(identity, str)
            or len(identity) != 32 or any(c not in "0123456789abcdef" for c in identity)):
        raise BridgeError("invalid_request", "Invalid request kind or id")
    if not isinstance(request["op"], str) or request["op"] not in OPS:
        raise BridgeError("unsupported", "Operation is not in the bridge allowlist")
    args = request["args"]
    if not isinstance(args, dict):
        raise BridgeError("invalid_request", "Arguments must be an object")
    if request["op"] in ARRANGEMENT_READS + ARRANGEMENT_WRITES:
        try:
            validate_arrangement(request["op"], args)
        except ValueError as exc:
            raise BridgeError("invalid_request", str(exc)) from exc
    elif request["op"] in PLUGIN_READS + PLUGIN_WRITES:
        try:
            validate_plugin(request["op"], args)
        except ValueError as exc:
            raise BridgeError("invalid_request", str(exc)) from exc
    elif request["op"] in WORKFLOW_READS + WORKFLOW_WRITES:
        try:
            validate_workflow(request["op"], args)
        except ValueError as exc:
            raise BridgeError("invalid_request", str(exc)) from exc
    elif request["op"] in EDIT_OPS:
        if set(args) != {"index", "value", "expected_name", "expected_value"}:
            raise BridgeError("invalid_request",
                              "Edit requires index/value/expected_name/expected_value")
        if type(args["index"]) is not int or args["index"] < 0:
            raise BridgeError("invalid_request", "index must be a non-negative integer")
        if not isinstance(args["expected_name"], str):
            raise BridgeError("invalid_request", "expected_name must be the exact inventory name")
        for key in ("value", "expected_value"):
            value = args[key]
            if request["op"].endswith("_mute"):
                valid = type(value) is bool
            else:
                minimum = -1 if request["op"].endswith("_pan") else 0
                valid = (type(value) in (int, float) and math.isfinite(value)
                         and minimum <= value <= 1)
            if not valid:
                raise BridgeError("invalid_request", "Invalid control value or expected_value")
    elif request["op"] == "revert_edit":
        if (set(args) != {"edit_id"} or not isinstance(args["edit_id"], str)
                or not 1 <= len(args["edit_id"]) <= 80):
            raise BridgeError("invalid_request", "revert_edit requires an edit_id from a write")
    elif request["op"] in PAGE_OPS:
        if set(args) != {"start", "limit"}:
            raise BridgeError("invalid_request", "List operations require only start and limit")
        if (type(args["start"]) is not int or args["start"] < 0
                or type(args["limit"]) is not int or not 1 <= args["limit"] <= 16):
            raise BridgeError("invalid_request", "start must be >=0; limit must be 1..16 integers")
    elif request["op"] == "set_tempo":
        if set(args) != {"bpm"}:
            raise BridgeError("invalid_request", "set_tempo requires only bpm")
        bpm = args["bpm"]
        if (isinstance(bpm, bool) or not isinstance(bpm, (int, float))
                or not math.isfinite(bpm) or not 10 <= bpm <= 522):
            raise BridgeError("invalid_request", "bpm must be a finite number from 10 to 522")
    elif args:
        raise BridgeError("invalid_request", "This operation takes no arguments")
    expiry = request["expires_at"]
    now = time.time() if now is None else now
    if (isinstance(expiry, bool) or not isinstance(expiry, (int, float))
            or not math.isfinite(expiry) or expiry > now + 15):
        raise BridgeError("invalid_request", "Invalid request deadline")
    if expiry <= now:
        raise BridgeError("expired", "Request expired without execution")


class Controller(ArrangementMixin, PluginMixin, WorkflowMixin):
    """All FL calls occur in OnSysEx/OnIdle callbacks, never on a worker thread."""

    def __init__(self, general, transport, mixer, now=None, channels=None, patterns=None,
                 defer_verification=False, ui=None, midi=None, plugins=None,
                 playlist=None, arrangement=None):
        self.general = general
        self.transport = transport
        self.mixer = mixer
        self.channels = channels
        self.patterns = patterns
        self.ui, self.midi = ui, midi
        self.plugins = plugins
        self.playlist, self.arrangement = playlist, arrangement
        self.workflow_epoch = 0
        self.now = time.time if now is None else now
        self.cache = {}
        self.edits = {}
        self.edit_serial = 0
        self.started_at = str(time.time())
        self.defer_verification = defer_verification
        self.pending = None

    error = BridgeError
    deferred = DeferredVerification

    @staticmethod
    def _has(module, name):
        return callable(getattr(module, name, None))

    def capabilities(self):
        api_version = (int(self.general.getVersion())
                       if self._has(self.general, "getVersion") else None)
        requirements = {
            "state": ((self.transport, "isPlaying"), (self.transport, "isRecording"),
                      (self.transport, "getLoopMode"), (self.transport, "getSongPos"),
                      (self.mixer, "getCurrentTempo")),
            "play": ((self.transport, "start"), (self.transport, "isPlaying"),
                     (self.transport, "isRecording"), (self.general, "safeToEdit")),
            "stop": ((self.transport, "stop"), (self.transport, "isPlaying"),
                     (self.general, "safeToEdit")),
            "set_tempo": ((self.mixer, "setCurrentTempo"), (self.mixer, "getCurrentTempo"),
                          (self.general, "safeToEdit")),
            "list_channels": tuple((self.channels, name) for name in (
                "channelCount", "getChannelName", "getChannelVolume", "getChannelPan",
                "isChannelMuted", "getTargetFxTrack")),
            "list_mixer": tuple((self.mixer, name) for name in (
                "getTrackCount", "getTrackName", "getTrackVolume", "getTrackPan", "isTrackMuted")),
            "list_patterns": tuple((self.patterns, name) for name in (
                "patternMax", "isPatternDefault", "patternNumber", "getPatternName")),
        }
        edit_guard = ((self.general, "safeToEdit"), (self.transport, "isPlaying"),
                      (self.transport, "isRecording"))
        for scope, module, count, name in (
                ("channel", self.channels, "channelCount", "getChannelName"),
                ("mixer", self.mixer, "getTrackCount", "getTrackName")):
            for control, getter, setter in (
                    ("volume", "getChannelVolume" if scope == "channel" else "getTrackVolume",
                     "setChannelVolume" if scope == "channel" else "setTrackVolume"),
                    ("pan", "getChannelPan" if scope == "channel" else "getTrackPan",
                     "setChannelPan" if scope == "channel" else "setTrackPan"),
                    ("mute", "isChannelMuted" if scope == "channel" else "isTrackMuted",
                     "muteChannel" if scope == "channel" else "muteTrack")):
                requirements["set_" + scope + "_" + control] = edit_guard + tuple(
                    (module, function) for function in (count, name, getter, setter))
        supported = {"capabilities": True}
        for op, functions in requirements.items():
            supported[op] = all(self._has(module, name) for module, name in functions)
        supported["set_tempo"] = bool(supported["set_tempo"] and api_version is not None
                                      and api_version >= 38)
        supported["list_channels"] = bool(supported["list_channels"] and api_version is not None
                                          and api_version >= 33)
        supported["list_mixer"] = bool(supported["list_mixer"] and api_version is not None
                                       and api_version >= 38)
        supported["list_patterns"] = bool(supported["list_patterns"] and api_version is not None
                                          and api_version >= 23)
        for op in EDIT_OPS:
            minimum = 33 if op.startswith("set_channel_") else 38
            supported[op] = bool(supported[op] and api_version is not None
                                 and api_version >= minimum)
        supported["revert_edit"] = any(supported[op] for op in EDIT_OPS)
        supported.update(self.workflow_capabilities(api_version))
        supported["revert_edit"] = supported["revert_edit"] or any(
            supported[op] for op in WORKFLOW_WRITES)
        supported["plugin_caps"] = True  # Separate bounded reply; MCP merges its operations.
        supported["revert_edit"] = (supported["revert_edit"] or
                                    self.plugin_capabilities()["set_plugin_param"])
        supported["revert_edit"] = supported["revert_edit"] or any(
            self.arrangement_capabilities()[op] for op in ARRANGEMENT_WRITES)
        return {"bridge_version": "0.8.0", "protocol_version": 1,
                "api_version": api_version, "operations": supported,
                "tempo_policy_bpm": [10, 522],
                "edit_policy": {"requires_stopped": True, "requires_record_off": True,
                                "requires_expected_name_and_value": True,
                                "numeric_tolerance": CONTROL_TOLERANCE,
                                "deferred_readback": self.defer_verification,
                                "native_undo": False, "revert_receipt_limit": 32}}

    @staticmethod
    def control_equal(left, right):
        if type(right) is bool:
            return type(left) is bool and left == right
        return (type(left) in (int, float) and math.isfinite(left)
                and abs(left - right) <= CONTROL_TOLERANCE)

    def control_access(self, op, index):
        channel = op.startswith("set_channel_")
        control = op.rsplit("_", 1)[1]
        total = (int(self.channels.channelCount(1)) if channel
                 else int(self.mixer.getTrackCount()) + 1)
        if total < (0 if channel else 1):
            raise BridgeError("invalid_state", "Invalid host item count")
        if index >= total:
            raise BridgeError("invalid_index", "Index is outside the current inventory")
        if channel:
            name = self.channels.getChannelName(index, True)
            if control == "volume":
                return (name, total,
                        lambda: float(self.channels.getChannelVolume(index, 0, True)),
                        lambda value: self.channels.setChannelVolume(index, float(value), 0, True))
            elif control == "pan":
                return (name, total, lambda: float(self.channels.getChannelPan(index, True)),
                        lambda value: self.channels.setChannelPan(index, float(value), 0, True))
            else:
                return (name, total, lambda: bool(self.channels.isChannelMuted(index, True)),
                        lambda value: self.channels.muteChannel(index, int(value), True))
        else:
            name = self.mixer.getTrackName(index)
            if control == "volume":
                return (name, total, lambda: float(self.mixer.getTrackVolume(index, 0)),
                        lambda value: self.mixer.setTrackVolume(index, float(value), 0))
            elif control == "pan":
                return (name, total, lambda: float(self.mixer.getTrackPan(index)),
                        lambda value: self.mixer.setTrackPan(index, float(value), 0))
            else:
                return (name, total, lambda: bool(self.mixer.isTrackMuted(index)),
                        lambda value: self.mixer.muteTrack(index, int(value)))

    def finish_edit(self, op, args, before, observed, total, identity, reverted_edit_id=None):
        self.edit_serial += 1
        edit_id = identity or self.started_at + ":" + str(self.edit_serial)
        if len(self.edits) >= 32:
            del self.edits[next(iter(self.edits))]
        self.edits[edit_id] = {"op": op, "index": args["index"], "name": args["expected_name"],
                               "total": total, "before": before, "after": observed}
        result = {"index": args["index"], "previous_value": before,
                  "requested_value": args["value"], "observed_value": observed,
                  "changed": True, "verified": True, "edit_id": edit_id}
        if reverted_edit_id is not None:
            self.edits.pop(reverted_edit_id, None)
            result["reverted_edit_id"] = reverted_edit_id
        return result

    def edit_control(self, op, args, identity=None, expected_total=None, reverted_edit_id=None):
        if self.transport.isRecording():
            raise BridgeError("recording", "Control edits require recording off")
        if self.transport.isPlaying():
            raise BridgeError("playing", "Control edits require stopped playback")
        name, total, get, put = self.control_access(op, args["index"])
        if (name != args["expected_name"]
                or (expected_total is not None and total != expected_total)):
            raise BridgeError("conflict", "Target name or inventory count changed; read inventory")
        before = get()
        if not self.control_equal(before, args["expected_value"]):
            raise BridgeError("conflict", "Control value changed; read inventory before editing")
        changed = not self.control_equal(before, args["value"])
        observed, edit_id = before, None
        if changed:
            put(args["value"])
            observed = get()
            if not self.control_equal(observed, args["value"]):
                if self.defer_verification:
                    raise DeferredVerification({"op": op, "args": dict(args), "before": before,
                                                "total": total, "identity": identity,
                                                "reverted_edit_id": reverted_edit_id})
                raise BridgeError("verification_failed",
                                  "Write may have applied; read inventory before retry or restore")
            return self.finish_edit(op, args, before, observed, total, identity, reverted_edit_id)
        return {"index": args["index"], "previous_value": before,
                "requested_value": args["value"], "observed_value": observed,
                "changed": changed, "verified": True, "edit_id": edit_id}

    def revert_edit(self, edit_id, identity):
        receipt = self.edits.get(edit_id)
        if receipt is None:
            raise BridgeError("edit_not_found",
                              "Receipt missing, reverted, or cleared by reload/load")
        if receipt.get("arrangement_edit"):
            return self.arrangement_revert(edit_id, identity)
        if receipt.get("workflow"):
            return self.workflow_revert(edit_id, identity)
        if receipt.get("plugin_edit"):
            return self.plugin_revert(edit_id, identity)
        if not self.capabilities()["operations"].get(receipt["op"]):
            raise BridgeError("unsupported", "Original edit API is no longer available")
        result = self.edit_control(receipt["op"], {
            "index": receipt["index"], "expected_name": receipt["name"],
            "expected_value": receipt["after"], "value": receipt["before"]},
            identity=identity, expected_total=receipt["total"], reverted_edit_id=edit_id)
        self.edits.pop(edit_id, None)
        result["reverted_edit_id"] = edit_id
        return result

    def remember(self, request, response):
        identity = request.get("id")
        if self.pending is not None and identity == self.pending["request"]["id"]:
            return  # Conflicting/malformed reuses cannot poison the pending original's cache.
        if isinstance(identity, str) and len(identity) == 32:
            if len(self.cache) >= 64:
                del self.cache[next(iter(self.cache))]
            if identity not in self.cache:
                self.cache[identity] = (request, response)

    def flush_pending(self):
        """Called only by FL OnIdle; read only, never sleep or retry the setter."""
        edit = self.pending
        if edit is None:
            return None
        request = edit["request"]
        response = {"kind": "response", "id": request["id"], "ok": False}
        try:
            if self.now() >= edit["deadline"]:
                raise BridgeError("verification_failed",
                                  "Write unconfirmed; read inventory before retry or restore")
            if edit.get("arrangement_edit"):
                result = self.arrangement_poll(edit)
                if result is None:
                    return None
                response.update(ok=True, result=result)
                self.pending = None
                self.remember(request, response)
                return response
            if edit.get("plugin_edit"):
                result = self.plugin_poll(edit)
                if result is None:
                    return None
                response.update(ok=True, result=result)
                self.pending = None
                self.remember(request, response)
                return response
            if edit.get("workflow"):
                result = self.workflow_poll(edit)
                if result is None:
                    return None
                response.update(ok=True, result=result)
                self.pending = None
                self.remember(request, response)
                return response
            name, total, get, _ = self.control_access(edit["op"], edit["args"]["index"])
            if name != edit["args"]["expected_name"] or total != edit["total"]:
                raise BridgeError("conflict", "Target changed during write verification")
            observed = get()
            if not self.control_equal(observed, edit["args"]["value"]):
                return None
            response.update(ok=True, result=self.finish_edit(
                edit["op"], edit["args"], edit["before"], observed, total, edit["identity"],
                edit["reverted_edit_id"]))
        except BridgeError as exc:
            response["error"] = {"code": exc.code, "message": str(exc)}
        except Exception as exc:
            response["error"] = {"code": "fl_api_error", "message": type(exc).__name__}
        self.pending = None
        self.remember(request, response)
        return response

    def tempo_bpm(self):
        # Verified on FL 26.1.7/API 45: default => milli-BPM; asInt=1 => BPM float.
        bpm = float(self.mixer.getCurrentTempo(1))
        if not math.isfinite(bpm) or not 10 <= bpm <= 522:
            raise BridgeError("invalid_state", "FL returned an invalid BPM in explicit BPM mode")
        return bpm

    def state(self):
        return {"playing": bool(self.transport.isPlaying()),
                "recording": bool(self.transport.isRecording()),
                "loop_mode": int(self.transport.getLoopMode()),
                "song_position_normalized": float(self.transport.getSongPos()),
                "tempo_bpm": self.tempo_bpm(),
                "api_version": self.capabilities()["api_version"]}

    def page(self, op, start, limit):
        if op == "list_channels":
            total, index_base, index_scope = int(self.channels.channelCount(1)), 0, "global"
        elif op == "list_mixer":
            inserts = int(self.mixer.getTrackCount())
            if inserts < 0:
                raise BridgeError("invalid_state", "FL returned a negative mixer insert count")
            # trackCount() includes a utility track with no contiguous usable index on API 45.
            total, index_base, index_scope = inserts + 1, 0, "mixer"
        else:
            # API 45: count=3 for slots 1/3/7; patternMax=999 is slot capacity.
            # Empty default slots are not bank entries. Include renamed/colored empty ones.
            maximum = int(self.patterns.patternMax())
            if maximum < 0:
                raise BridgeError("invalid_state", "FL returned a negative pattern slot limit")
            pattern_indexes = [index for index in range(1, maximum + 1)
                               if not self.patterns.isPatternDefault(index)]
            total, index_base, index_scope = len(pattern_indexes), 1, "pattern"
        if total < 0:
            raise BridgeError("invalid_state", "FL returned a negative item count")
        result = {"start": start, "requested_limit": limit, "total": total, "returned": 0,
                  "index_base": index_base, "index_scope": index_scope,
                  "next_start": None, "items": []}
        if op == "list_patterns":
            current = int(self.patterns.patternNumber())
            result.update(current_pattern_index=current,
                          current_pattern_name=self.patterns.getPatternName(current))
        try:
            encode_frame({"kind": "response", "id": "0" * 32, "ok": True, "result": result},
                         max_frame=MAX_PAGE_FRAME)
        except ValueError:
            raise BridgeError("response_too_large", "Page metadata cannot fit the MIDI frame")
        for offset in range(start, min(total, start + limit)):
            index = pattern_indexes[offset] if op == "list_patterns" else offset + index_base
            if op == "list_channels":
                item = {"index": index, "name": self.channels.getChannelName(index, True),
                        "volume_normalized": float(self.channels.getChannelVolume(index, 0, True)),
                        "pan": float(self.channels.getChannelPan(index, True)),
                        "muted": bool(self.channels.isChannelMuted(index, True)),
                        "target_mixer_index": int(self.channels.getTargetFxTrack(index, True))}
            elif op == "list_mixer":
                item = {"index": index, "name": self.mixer.getTrackName(index),
                        "volume_normalized": float(self.mixer.getTrackVolume(index, 0)),
                        "pan": float(self.mixer.getTrackPan(index)),
                        "muted": bool(self.mixer.isTrackMuted(index))}
            else:
                item = {"index": index, "name": self.patterns.getPatternName(index),
                        "current": index == current}
            candidate = dict(result)
            candidate.update(items=result["items"] + [item], returned=result["returned"] + 1,
                             next_start=offset + 1 if offset + 1 < total else None)
            try:
                encode_frame({"kind": "response", "id": "0" * 32, "ok": True, "result": candidate},
                             max_frame=MAX_PAGE_FRAME)
            except ValueError:
                if not result["items"]:
                    raise BridgeError("response_too_large", "One item cannot fit the MIDI frame")
                break
            result = candidate
        return result

    def execute(self, op, args, identity=None):
        if op in ARRANGEMENT_READS + ARRANGEMENT_WRITES:
            return self.arrangement_execute(op, args, identity)
        if op in PLUGIN_READS + PLUGIN_WRITES:
            return self.plugin_execute(op, args, identity)
        capabilities = self.capabilities()
        if not capabilities["operations"].get(op, False):
            raise BridgeError("unsupported", "Documented API unavailable: " + op)
        if op == "capabilities":
            return capabilities
        if op == "state":
            return self.state()
        if op in PAGE_OPS:
            return self.page(op, args["start"], args["limit"])
        if op in WORKFLOW_READS:
            return self.workflow_execute(op, args, identity)
        if self.pending is not None:
            raise BridgeError("busy", "A previous control write is awaiting read-back")
        if not self.general.safeToEdit():
            raise BridgeError("busy", "FL Studio reports safeToEdit() = false")
        if op in WORKFLOW_WRITES:
            return self.workflow_execute(op, args, identity)
        if op in EDIT_OPS:
            return self.edit_control(op, args, identity)
        if op == "revert_edit":
            return self.revert_edit(args["edit_id"], identity)
        if op == "set_tempo":
            self.mixer.setCurrentTempo(float(args["bpm"]), 1)
            return {"requested_bpm": args["bpm"],
                    "observed_bpm": self.tempo_bpm()}
        if op == "play":
            if self.transport.isRecording():
                raise BridgeError("recording", "Play refused while recording is enabled")
            if not self.transport.isPlaying():
                self.transport.start()
        elif op == "stop" and self.transport.isPlaying():
            self.transport.stop()
        return {"playing": bool(self.transport.isPlaying())}

    def handle(self, request):
        identity = request.get("id")
        response = {"kind": "response", "id": identity, "ok": False}
        try:
            validate_request(request, self.now())
            if self.pending is not None and identity == self.pending["request"]["id"]:
                if request != self.pending["request"]:
                    raise BridgeError("id_collision", "Pending request id reused with new content")
                return None
            if identity in self.cache:
                previous, cached = self.cache[identity]
                if previous != request:
                    raise BridgeError("id_collision", "Request id reused with different content")
                return cached
            response.update(ok=True, result=self.execute(request["op"], request["args"], identity))
            try:
                encode_frame(response, max_frame=MAX_PAGE_FRAME)
            except ValueError:
                response.pop("result", None)
                response["ok"] = False
                raise BridgeError("response_too_large",
                                  "Reply exceeds verified MIDI budget; read before any write retry")
        except DeferredVerification as deferred:
            self.pending = {**deferred.edit, "request": request,
                            "deadline": min(request["expires_at"], self.now() + 0.75)}
            return None
        except BridgeError as exc:
            response["error"] = {"code": exc.code, "message": str(exc)}
        except Exception as exc:
            # No project data or traceback in wire errors; error class helps local diagnosis.
            response["error"] = {"code": "fl_api_error", "message": type(exc).__name__}
        self.remember(request, response)
        return response


def OnInit():
    global _runtime, _device
    import arrangement
    import channels
    import device
    import general
    import midi
    import mixer
    import patterns
    import playlist
    import plugins
    import transport
    import ui
    _device = device
    _runtime = Controller(general, transport, mixer, channels=channels, patterns=patterns,
                          defer_verification=True, ui=ui, midi=midi, plugins=plugins,
                          playlist=playlist, arrangement=arrangement)
    print("FL MCP Phase A 0.8.0 ready; API", _runtime.capabilities()["api_version"],
          "; OnIdle read-back", _runtime.defer_verification)


def OnProjectLoad(status):
    if status == 0 and _runtime is not None:
        _runtime.workflow_epoch += 1
        pending = _runtime.pending
        _runtime.pending = None
        _runtime.edits.clear()
        _runtime.cache.clear()
        if pending is not None and _device is not None:
            try:
                _device.midiOutSysex(encode_frame({
                    "kind": "response", "id": pending["request"]["id"], "ok": False,
                    "error": {"code": "project_changed",
                              "message": "Project loading cancelled write verification"}}))
            except Exception as exc:
                print("FL MCP: load cancellation output failed:", type(exc).__name__)


def OnIdle():
    if _runtime is None or _device is None:
        return
    response = _runtime.flush_pending()
    if response is not None:
        try:
            _device.midiOutSysex(encode_frame(response))
        except Exception as exc:
            print("FL MCP: deferred output failed:", type(exc).__name__)


def OnDeInit():
    global _runtime, _device
    _runtime = None
    _device = None


def OnSysEx(event):
    raw = bytes(event.sysex)
    if not raw.startswith(HEADER):
        return
    event.handled = True
    try:
        request = decode_frame(raw)
        if request.get("kind") != "request":
            return  # A mistakenly looped response cannot create feedback.
        if _runtime is None or _device is None:
            print("FL MCP: controller not initialized")
            return
        response = _runtime.handle(request)
        # Image-Line scripts use byte strings for midiOutSysex; verify on the live host.
        if response is not None:
            _device.midiOutSysex(encode_frame(response))
    except Exception as exc:
        print("FL MCP: ignored invalid frame or output failure:", type(exc).__name__)
