"""Public plugin API, embedded by installer. No files, OS input or arbitrary dispatch."""

import json
import math

PLUGIN_READS = (
    "plugin_caps",
    "read_plugin",
    "list_plugin_params",
    "read_plugin_param",
    "read_audio_levels",
)
PLUGIN_WRITES = ("set_plugin_param", "open_plugin")
PLUGIN_TOLERANCE = 1e-5


def validate_plugin(op, args):
    ref = {"scope", "index", "slot"}
    fields = {
        "plugin_caps": set(),
        "read_audio_levels": {"index"},
        "read_plugin": ref,
        "list_plugin_params": ref | {"start", "limit", "expected_token"},
        "read_plugin_param": ref | {"parameter"},
        "set_plugin_param": ref | {"parameter", "value", "expected_token"},
        "open_plugin": ref | {"expected_token"},
    }
    if set(args) != fields[op]:
        raise ValueError("Unexpected plugin argument fields")
    for key in ("index", "parameter", "start", "limit"):
        if key in args and (type(args[key]) is not int or args[key] < 0):
            raise ValueError(key + " must be a non-negative integer")
    if "scope" in args:
        if args["scope"] not in ("channel", "mixer") or type(args["slot"]) is not int:
            raise ValueError("Use channel or mixer scope with integer slot")
        if not (args["slot"] == -1 if args["scope"] == "channel" else 0 <= args["slot"] < 10):
            raise ValueError("Channel slot must be -1; mixer slot must be 0..9")
    if "limit" in args and not 1 <= args["limit"] <= 16:
        raise ValueError("limit must be 1..16")
    if "parameter" in args and args["parameter"] >= 65536:
        raise ValueError("parameter must be below 65536")
    if "expected_token" in args:
        value = args["expected_token"]
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)
        ):
            raise ValueError("A fresh matching read token is required")
    if "value" in args and (
        type(args["value"]) not in (int, float)
        or not math.isfinite(args["value"])
        or not 0 <= args["value"] <= 1
    ):
        raise ValueError("value must be a finite normalized number 0..1")


class PluginMixin:
    def plugin_capabilities(self):
        api = int(self.general.getVersion()) if self._has(self.general, "getVersion") else 0
        p = self.plugins
        base = api >= 38 and all(
            self._has(p, n) for n in ("isValid", "getPluginName", "getParamCount")
        )
        base = base and all(self._has(self.channels, n) for n in ("channelCount", "getChannelName"))
        base = base and all(self._has(self.mixer, n) for n in ("getTrackCount", "getTrackName"))
        params = base and all(self._has(p, n) for n in ("getParamName", "getParamValue"))
        guard = all(self._has(self.transport, n) for n in ("isPlaying", "isRecording"))
        guard = guard and self._has(self.general, "safeToEdit")
        return {
            "plugin_caps": True,
            "read_plugin": bool(base),
            "list_plugin_params": bool(params),
            "read_plugin_param": bool(params),
            "set_plugin_param": bool(params and guard and self._has(p, "setParamValue")),
            "open_plugin": bool(
                base
                and guard
                and self._has(self.channels, "showEditor")
                and self._has(self.channels, "focusEditor")
                and self._has(self.mixer, "focusEditor")
            ),
            "read_audio_levels": bool(
                api >= 38
                and self._has(self.mixer, "getTrackCount")
                and self._has(self.mixer, "getTrackName")
                and self._has(self.mixer, "getTrackPeaks")
                and hasattr(self.midi, "PEAK_L")
                and hasattr(self.midi, "PEAK_R")
            ),
        }

    def plugin_info(self, args):
        scope, index, slot = args["scope"], args["index"], args["slot"]
        count = self.workflow_count(scope)
        if not 0 <= index < count:
            raise self.error("invalid_index", "Plugin target is outside current inventory")
        name = (
            self.channels.getChannelName(index, True)
            if scope == "channel"
            else self.mixer.getTrackName(index)
        )
        valid = bool(self.plugins.isValid(index, slot, True))
        info = {
            "scope": scope,
            "index": index,
            "slot": slot,
            "target_name": name,
            "target_count": count,
            "valid": valid,
        }
        if valid:
            total = int(self.plugins.getParamCount(index, slot, True))
            if not 0 <= total <= 65536:
                raise self.error("invalid_state", "Plugin parameter count outside supported bound")
            info.update(
                name=self.plugins.getPluginName(index, slot, 0, True),
                user_name=self.plugins.getPluginName(index, slot, 1, True),
                parameter_count=total,
            )
            if scope == "mixer" and self._has(self.mixer, "getTrackPluginId"):
                info["native_id"] = int(self.mixer.getTrackPluginId(index, slot))
        return info

    def plugin_required(self, args):
        info = self.plugin_info(args)
        if not info["valid"]:
            raise self.error("plugin_unavailable", "Slot empty or plugin inaccessible to MIDI API")
        return info

    def plugin_parameter(self, args, allow_non_normalized=False):
        info = self.plugin_required(args)
        parameter, index, slot = args["parameter"], info["index"], info["slot"]
        if not 0 <= parameter < info["parameter_count"]:
            raise self.error("invalid_index", "Parameter outside current plugin inventory")
        value = float(self.plugins.getParamValue(parameter, index, slot, True))
        if not math.isfinite(value):
            raise self.error("invalid_state", "Host returned a non-finite parameter value")
        normalized = 0 <= value <= 1
        if not normalized and not allow_non_normalized:
            raise self.error(
                "invalid_state",
                "Host parameter %d value %r outside 0..1; write refused" % (parameter, value),
            )
        state = {
            "plugin": info,
            "parameter": parameter,
            "name": self.plugins.getParamName(parameter, index, slot, True),
            "value": value if normalized else None,
        }
        if not normalized:
            state.update(raw_value=value, writable=False, reason="host_value_outside_0_1")
        return state

    def plugin_display(self, args):
        if not self._has(self.plugins, "getParamValueString"):
            return None
        try:
            value = self.plugins.getParamValueString(
                args["parameter"], args["index"], args["slot"], True
            )
            return value if isinstance(value, str) else None
        except Exception:
            return None  # Explicitly optional in Image-Line's public API.

    def plugin_public(self, state):
        return {"state": state, "token": self.workflow_token(state)}

    def plugin_budget(self, result):
        envelope = {"kind": "response", "id": "0" * 32, "ok": True, "result": result}
        return len(json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))) + 10 <= 1024

    def plugin_page(self, args):
        info = self.plugin_required(args)
        if self.workflow_token(info) != args["expected_token"]:
            raise self.error("conflict", "Plugin metadata changed; reread plugin")
        total, start, limit = info["parameter_count"], args["start"], args["limit"]
        if start > total:
            raise self.error("invalid_index", "Parameter page starts beyond inventory")
        result = {
            "plugin_token": args["expected_token"],
            "total": total,
            "start": start,
            "requested_limit": limit,
            "returned": 0,
            "next_start": start if start < total else None,
            "items": [],
        }
        for parameter in range(start, min(start + limit, total)):
            query = {**args, "parameter": parameter}
            state = self.plugin_parameter(query, allow_non_normalized=True)
            if state["plugin"] != info:
                raise self.error("conflict", "Plugin changed during parameter page")
            row = {
                "index": parameter,
                "name": state["name"],
                "value": state["value"],
                "display": self.plugin_display(query),
            }
            if "raw_value" in state:
                row.update({k: state[k] for k in ("raw_value", "writable", "reason")})
            candidate = {
                **result,
                "returned": len(result["items"]) + 1,
                "items": result["items"] + [row],
                "next_start": parameter + 1 if parameter + 1 < total else None,
            }
            if not self.plugin_budget(candidate):
                if not result["items"]:
                    raise self.error("response_too_large", "One parameter cannot fit MIDI reply")
                break
            result = candidate
        if self.plugin_info(args) != info:
            raise self.error("conflict", "Plugin changed during parameter page")
        return result

    def plugin_finish(self, edit, observed):
        receipt_id = edit.get("reverted_edit_id")
        result = {
            "verified": True,
            "changed": True,
            "requested_value": edit["value"],
            **self.plugin_public(observed),
        }
        if receipt_id:
            self.edits.pop(receipt_id, None)
            return {**result, "edit_id": None, "reverted_edit_id": receipt_id}
        identity = edit["identity"] or self.started_at + ":e:" + str(self.edit_serial)
        self.edit_serial += 1
        if len(self.edits) >= 32:
            del self.edits[next(iter(self.edits))]
        self.edits[identity] = {
            "plugin_edit": True,
            "args": edit["args"],
            "before": edit["before"],
            "after": observed,
        }
        return {**result, "edit_id": identity}

    def plugin_poll(self, edit):
        observed = self.plugin_parameter(edit["args"])
        if {k: v for k, v in observed.items() if k != "value"} != {
            k: v for k, v in edit["before"].items() if k != "value"
        }:
            raise self.error("conflict", "Plugin/parameter identity changed during verification")
        if abs(observed["value"] - edit["value"]) > PLUGIN_TOLERANCE:
            return None
        result = {
            "verified": True,
            "changed": True,
            "requested_value": edit["value"],
            "edit_id": "0" * 64,
            "reverted_edit_id": "0" * 64,
            **self.plugin_public(observed),
        }
        if not self.plugin_budget(result):
            raise self.error("response_too_large", "Write result too large; read before recovery")
        return self.plugin_finish(edit, observed)

    def plugin_commit(self, args, before, value, identity, reverted_edit_id=None):
        self.workflow_guard()
        if abs(before["value"] - value) <= PLUGIN_TOLERANCE:
            return {
                "verified": True,
                "changed": False,
                "edit_id": None,
                "requested_value": value,
                **self.plugin_public(before),
            }
        for state in (before, {**before, "value": value}):
            preview = {
                "verified": True,
                "changed": True,
                "requested_value": value,
                "edit_id": "0" * 64,
                "reverted_edit_id": "0" * 64,
                **self.plugin_public(state),
            }
            if not self.plugin_budget(preview):
                raise self.error("response_too_large", "Plugin result too large; nothing changed")
        edit = {
            "plugin_edit": True,
            "args": args,
            "before": before,
            "value": value,
            "identity": identity,
            "reverted_edit_id": reverted_edit_id,
        }
        self.plugins.setParamValue(
            float(value), args["parameter"], args["index"], args["slot"], 0, True
        )
        if self.defer_verification:
            raise self.deferred(edit)
        observed = self.plugin_poll(edit)
        if observed is None:
            raise self.error(
                "verification_failed", "Plugin write unconfirmed; read before recovery"
            )
        return observed

    def plugin_revert(self, edit_id, identity):
        receipt = self.edits[edit_id]
        if not self.plugin_capabilities()["set_plugin_param"]:
            raise self.error("unsupported", "Plugin setter API unavailable")
        before = self.plugin_parameter(receipt["args"])
        if before != receipt["after"]:
            raise self.error("conflict", "Plugin or parameter changed after receipt")
        return self.plugin_commit(
            receipt["args"], before, receipt["before"]["value"], identity, edit_id
        )

    def plugin_execute(self, op, args, identity=None):
        validate_plugin(op, args)
        caps = self.plugin_capabilities()
        if not caps[op]:
            raise self.error("unsupported", "Public plugin API unavailable: " + op)
        if op == "plugin_caps":
            return {
                "operations": {**caps, "arrangement_caps": True},
                "policy": {
                    "normalized_range": [0, 1],
                    "tolerance": PLUGIN_TOLERANCE,
                    "requires_stopped": True,
                    "requires_record_off": True,
                    "stable_instance_identity": False,
                    "load_plugin": False,
                    "load_preset": False,
                    "native_undo": False,
                },
            }
        if op == "read_plugin":
            return self.plugin_public(self.plugin_info(args))
        if op == "list_plugin_params":
            return self.plugin_page(args)
        if op == "read_plugin_param":
            state = self.plugin_parameter(args, allow_non_normalized=True)
            return {**self.plugin_public(state), "display": self.plugin_display(args)}
        if op == "read_audio_levels":
            index = args["index"]
            if not 0 <= index <= int(self.mixer.getTrackCount()):
                raise self.error("invalid_index", "Mixer track outside runtime inventory")
            left = float(self.mixer.getTrackPeaks(index, self.midi.PEAK_L))
            right = float(self.mixer.getTrackPeaks(index, self.midi.PEAK_R))
            if any(not math.isfinite(v) or v < 0 for v in (left, right)):
                raise self.error("invalid_state", "Invalid host peak value")
            return {
                "index": index,
                "name": self.mixer.getTrackName(index),
                "left": left,
                "right": right,
                "source": "fl_mixer_peak_snapshot",
                "audio_capture": False,
            }
        if self.pending is not None:
            raise self.error("busy", "Previous control write awaiting verification")
        if not self.general.safeToEdit():
            raise self.error("busy", "FL reports safeToEdit() = false")
        self.workflow_guard()
        state = self.plugin_required(args) if op == "open_plugin" else self.plugin_parameter(args)
        if self.workflow_token(state) != args["expected_token"]:
            raise self.error("conflict", "Plugin/parameter changed; reread before write")
        if op == "set_plugin_param":
            return self.plugin_commit(args, state, args["value"], identity)
        if args["scope"] == "channel":
            self.channels.showEditor(args["index"], 1, True)
            self.channels.focusEditor(args["index"], True)
        else:
            self.mixer.focusEditor(args["index"], args["slot"])
        return {
            "open_requested": True,
            "target_machine_verified": False,
            "next": "Verify plugin window visually; no preset or parameter changed.",
        }
