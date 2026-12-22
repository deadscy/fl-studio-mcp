"""Bounded stage-D operations. Embedded into the standalone FL controller at install.

Only documented FL modules are used. No OS input, files, threads or dynamic API dispatch.
Guard tokens correlate host snapshots; they are not authentication or stable object IDs.
"""

import hashlib
import json
import math

WORKFLOW_READS = ("read_target", "read_solo_bank", "read_steps", "read_mixer_route")
WORKFLOW_WRITES = (
    "rename_target",
    "color_target",
    "solo_target",
    "route_channel",
    "write_steps",
    "connect_mixer_route",
    "select_pattern",
    "create_pattern",
    "clone_pattern",
    "open_piano",
)


def validate_workflow(op, args):
    fields = {
        "read_target": {"scope", "index"},
        "read_solo_bank": {"scope"},
        "read_steps": {"channel", "pattern", "start", "length"},
        "read_mixer_route": {"source", "destination"},
        "rename_target": {"scope", "index", "name", "expected_token"},
        "color_target": {"scope", "index", "rgb", "expected_token"},
        "solo_target": {"scope", "index", "expected_token"},
        "route_channel": {"index", "destination", "expected_token", "expected_destination_name"},
        "write_steps": {"channel", "pattern", "start", "steps", "expected_token"},
        "connect_mixer_route": {"source", "destination", "level", "expected_token"},
        "select_pattern": {"index", "expected_current", "expected_name"},
        "create_pattern": {"index", "name", "expected_token"},
        "clone_pattern": {"source", "destination", "source_token", "destination_token"},
        "open_piano": {"channel", "pattern", "expected_channel_name", "expected_pattern_name"},
    }
    if set(args) != fields[op]:
        raise ValueError("Unexpected stage-D argument fields")
    for key in (
        "index",
        "channel",
        "start",
        "source",
        "destination",
        "expected_current",
        "pattern",
    ):
        if key in args and (type(args[key]) is not int or args[key] < 0):
            raise ValueError(key + " must be a non-negative integer")
    if "scope" in args:
        scopes = (
            ("channel", "mixer")
            if op in ("solo_target", "read_solo_bank")
            else ("channel", "mixer", "pattern")
        )
        if args["scope"] not in scopes:
            raise ValueError("Unsupported target scope")
    for key in ("expected_token", "source_token", "destination_token"):
        if key in args and (
            not isinstance(args[key], str)
            or len(args[key]) != 64
            or any(c not in "0123456789abcdef" for c in args[key])
        ):
            raise ValueError("A fresh 64-character token from the matching read is required")
    for key in (
        "name",
        "expected_name",
        "expected_channel_name",
        "expected_pattern_name",
        "expected_destination_name",
    ):
        if key in args and (
            not isinstance(args[key], str)
            or not 1 <= len(args[key]) <= 80
            or any(ord(c) < 32 for c in args[key])
        ):
            raise ValueError("Names must be 1..80 printable characters")
    if "rgb" in args and (type(args["rgb"]) is not int or not 0 <= args["rgb"] <= 0xFFFFFF):
        raise ValueError("rgb must be an integer 0..0xFFFFFF")
    if "rgb" in args and any(((args["rgb"] >> shift) & 255) < 20 for shift in (0, 8, 16)):
        raise ValueError("Stage-D palette requires each RGB component >=20")
    if "level" in args and (
        type(args["level"]) not in (int, float)
        or not math.isfinite(args["level"])
        or not 0 <= args["level"] <= 1
    ):
        raise ValueError("level must be a finite normalized number 0..1")
    if op in ("read_steps", "write_steps"):
        length = (
            args.get("length")
            if op == "read_steps"
            else len(args["steps"])
            if isinstance(args["steps"], list)
            else 0
        )
        if type(length) is not int or not 1 <= length <= 64 or args["start"] + length > 64:
            raise ValueError("Step window must be within 0..63 with length 1..64")
        if op == "write_steps" and any(type(value) is not bool for value in args["steps"]):
            raise ValueError("Step values must be booleans")


class WorkflowMixin:
    def workflow_capabilities(self, api):
        c, m, p, u, midi_module = self.channels, self.mixer, self.patterns, self.ui, self.midi

        def has(module, *names):
            return all(self._has(module, name) for name in names)

        target = bool(
            api is not None
            and api >= 38
            and has(c, "channelCount", "getChannelName", "getChannelColor", "getTargetFxTrack")
            and has(m, "getTrackCount", "getTrackName", "getTrackColor")
            and has(
                p,
                "patternMax",
                "getPatternName",
                "getPatternColor",
                "isPatternDefault",
                "getPatternLength",
                "patternNumber",
            )
        )
        guard = has(self.general, "safeToEdit") and has(self.transport, "isPlaying", "isRecording")
        solo = target and has(c, "isChannelMuted", "isChannelSolo", "soloChannel", "muteChannel")
        solo = solo and has(m, "isTrackMuted", "isTrackSolo", "soloTrack", "muteTrack")
        steps = target and has(c, "getGridBit", "isGridBitAssigned")
        route = target and has(m, "getRouteSendActive", "getRouteToLevel")
        return {
            "read_target": target,
            "rename_target": target
            and guard
            and has(c, "setChannelName")
            and has(m, "setTrackName")
            and has(p, "setPatternName"),
            "color_target": target
            and guard
            and has(c, "setChannelColor")
            and has(m, "setTrackColor")
            and has(p, "setPatternColor"),
            "read_solo_bank": solo,
            "solo_target": solo and guard,
            "route_channel": target and guard and has(c, "setTargetFxTrack"),
            "read_steps": steps,
            "write_steps": steps and guard and has(c, "setGridBit"),
            "read_mixer_route": route,
            "connect_mixer_route": route
            and guard
            and has(m, "setRouteTo", "setRouteToLevel", "afterRoutingChanged"),
            "select_pattern": target and guard and has(p, "jumpToPattern"),
            "create_pattern": target and guard and has(p, "setPatternName"),
            "clone_pattern": bool(target and guard and api >= 43 and has(p, "clonePattern")),
            "open_piano": target
            and guard
            and has(c, "selectOneChannel", "getRecEventId", "channelNumber")
            and has(p, "jumpToPattern")
            and has(
                u,
                "openEventEditor",
                "showWindow",
                "setFocused",
                "getVisible",
                "getFocusedFormCaption",
                "getFocusedFormID",
            )
            and all(
                hasattr(midi_module, n) for n in ("REC_Chan_PianoRoll", "EE_PR", "widPianoRoll")
            ),
        }

    def workflow_guard(self):
        if self.transport.isRecording():
            raise self.error("recording", "Stage-D edits require Record off")
        if self.transport.isPlaying():
            raise self.error("playing", "Stage-D edits require stopped playback")

    def workflow_token(self, value):
        data = json.dumps(
            [self.started_at, self.workflow_epoch, value],
            ensure_ascii=True,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("ascii")
        return hashlib.sha256(data).hexdigest()

    def workflow_count(self, scope):
        count = (
            int(self.channels.channelCount(1))
            if scope == "channel"
            else int(self.mixer.getTrackCount()) + 1
            if scope == "mixer"
            else int(self.patterns.patternMax())
        )
        if not 0 <= count <= 10000:
            raise self.error("invalid_state", "Invalid host target count")
        return count

    def workflow_target(self, scope, index):
        count = self.workflow_count(scope)
        if not (1 <= index <= count if scope == "pattern" else 0 <= index < count):
            raise self.error("invalid_index", "Target is outside the current inventory")
        if scope == "channel":
            name, color = (
                self.channels.getChannelName(index, True),
                int(self.channels.getChannelColor(index, True)),
            )
        elif scope == "mixer":
            name, color = self.mixer.getTrackName(index), int(self.mixer.getTrackColor(index))
        else:
            name, color = (
                self.patterns.getPatternName(index),
                int(self.patterns.getPatternColor(index)),
            )
        state = {
            "scope": scope,
            "index": index,
            "count": count,
            "name": name,
            "color_raw": color,
            "color_rgb": color & 0xFFFFFF,
        }
        if scope == "channel":
            route = int(self.channels.getTargetFxTrack(index, True))
            mixer_count = self.workflow_count("mixer")
            if not 0 <= route < mixer_count:
                raise self.error("invalid_state", "Channel has an unsupported mixer destination")
            state.update(
                target_mixer_index=route,
                mixer_count=mixer_count,
                target_mixer_name=self.mixer.getTrackName(route),
            )
        if scope == "pattern":
            state.update(
                default=bool(self.patterns.isPatternDefault(index)),
                length_raw=int(self.patterns.getPatternLength(index)),
            )
        return state

    def workflow_solo(self, scope):
        count = self.workflow_count(scope)
        if count > 64:
            raise self.error("unsupported", "Solo snapshots limited to 64 targets")
        if scope == "channel":
            rows = [
                [
                    self.channels.getChannelName(i, True),
                    bool(self.channels.isChannelMuted(i, True)),
                    bool(self.channels.isChannelSolo(i, True)),
                ]
                for i in range(count)
            ]
        else:
            rows = [
                [
                    self.mixer.getTrackName(i),
                    bool(self.mixer.isTrackMuted(i)),
                    bool(self.mixer.isTrackSolo(i)),
                ]
                for i in range(count)
            ]
        return {"scope": scope, "bank": rows}

    def workflow_steps(self, args):
        channel, pattern = args["channel"], args["pattern"]
        target = self.workflow_target("channel", channel)
        pat = self.workflow_target("pattern", pattern)
        pat.pop("default")  # Grid verification covers bits, not other channels' note content.
        if int(self.patterns.patternNumber()) != pattern:
            raise self.error("conflict", "Step operations require the requested pattern selected")
        length = args.get("length", len(args.get("steps", [])))
        return {
            "channel": target,
            "pattern": pat,
            "start": args["start"],
            "assigned": bool(self.channels.isGridBitAssigned(channel, True)),
            "steps": [
                bool(self.channels.getGridBit(channel, i, True))
                for i in range(args["start"], args["start"] + length)
            ],
        }

    def workflow_route(self, source, destination):
        left = self.workflow_target("mixer", source)
        right = self.workflow_target("mixer", destination)
        count = left["count"]
        if source == destination or source == 0:
            raise self.error("invalid_index", "Routes require an insert source and distinct target")
        if count > 64:
            raise self.error("unsupported", "Routing graph validation limited to 64 mixer targets")
        edges = [
            [i, j]
            for i in range(1, count)
            for j in range(count)
            if i != j and self.mixer.getRouteSendActive(i, j)
        ]
        active = [source, destination] in edges
        # API 45 raises Index out of range for the level of an inactive/unallocated send.
        level = float(self.mixer.getRouteToLevel(source, destination)) if active else None
        if level is not None and (not math.isfinite(level) or not 0 <= level <= 1):
            raise self.error("invalid_state", "Invalid normalized send level")
        return {
            "source": left,
            "destination": right,
            "edges": edges,
            "active": active,
            "level": round(level, 6) if level is not None else None,
        }

    def workflow_snapshot(self, spec):
        kind = spec["kind"]
        if kind == "target":
            return self.workflow_target(spec["scope"], spec["index"])
        if kind == "solo":
            return self.workflow_solo(spec["scope"])
        if kind == "steps":
            return self.workflow_steps(spec)
        return self.workflow_route(spec["source"], spec["destination"])

    def workflow_public(self, spec, state):
        token = self.workflow_token(state)
        if spec["kind"] == "solo":
            return {
                "scope": state["scope"],
                "count": len(state["bank"]),
                "token": token,
                "muted_indices": [i for i, row in enumerate(state["bank"]) if row[1]],
                "solo_indices": [i for i, row in enumerate(state["bank"]) if row[2]],
            }
        if spec["kind"] == "route":
            return {k: v for k, v in {**state, "token": token}.items() if k != "edges"}
        return {"token": token, "state": state}

    def workflow_put_name(self, scope, index, value):
        if scope == "channel":
            self.channels.setChannelName(index, value, True)
        elif scope == "mixer":
            self.mixer.setTrackName(index, value)
        else:
            self.patterns.setPatternName(index, value)

    def workflow_put_color(self, scope, index, raw):
        if scope == "channel":
            self.channels.setChannelColor(index, raw, True)
        elif scope == "mixer":
            self.mixer.setTrackColor(index, raw)
        else:
            self.patterns.setPatternColor(index, raw)

    def workflow_put_solo(self, scope, index, value):
        if scope == "channel":
            self.channels.soloChannel(index, int(value), True)
        else:
            self.mixer.soloTrack(index, int(value))

    def workflow_apply(self, action):
        kind = action["kind"]
        if kind == "name":
            self.workflow_put_name(action["scope"], action["index"], action["value"])
        elif kind == "color":
            self.workflow_put_color(action["scope"], action["index"], action["value"])
        elif kind == "channel_route":
            self.channels.setTargetFxTrack(action["index"], action["value"], True)
        elif kind == "steps":
            for offset, value in action["changes"]:
                self.channels.setGridBit(action["channel"], offset, int(value), True)
        elif kind == "solo":
            self.workflow_put_solo(action["scope"], action["index"], True)
        elif kind == "unsolo":
            self.workflow_put_solo(action["scope"], action["index"], False)
            for i, row in enumerate(action["bank"]):
                if action["scope"] == "channel":
                    self.channels.muteChannel(i, int(row[1]), True)
                else:
                    self.mixer.muteTrack(i, int(row[1]))
        elif kind == "route":
            source, dest = action["source"], action["destination"]
            if action["enable"]:
                self.mixer.setRouteTo(source, dest, 1, True)
            if action["level"] is not None:
                self.mixer.setRouteToLevel(source, dest, action["level"])
            if action.get("disable"):
                self.mixer.setRouteTo(source, dest, 0, True)
            self.mixer.afterRoutingChanged()

    def workflow_matches(self, edit, after):
        if edit.get("solo_index") is not None:
            before = edit["before"]
            return (
                len(after["bank"]) == len(before["bank"])
                and [row[0] for row in after["bank"]] == [row[0] for row in before["bank"]]
                and after["bank"][edit["solo_index"]][2] is True
            )
        return after == edit["desired"]

    def workflow_finish(self, edit, after):
        identity = edit["identity"] or self.started_at + ":d:" + str(self.edit_serial)
        self.edit_serial += 1
        if edit.get("reverted_edit_id"):
            self.edits.pop(edit["reverted_edit_id"], None)
            return {
                "verified": True,
                "changed": True,
                "edit_id": None,
                "reverted_edit_id": edit["reverted_edit_id"],
                **self.workflow_public(edit["spec"], after),
            }
        if len(self.edits) >= 32:
            del self.edits[next(iter(self.edits))]
        self.edits[identity] = {
            "workflow": True,
            "spec": edit["spec"],
            "before": edit["before"],
            "after": after,
            "undo": edit["undo"],
            "op": edit["op"],
        }
        return {
            "verified": True,
            "changed": True,
            "edit_id": identity,
            **self.workflow_public(edit["spec"], after),
        }

    def workflow_poll(self, edit):
        after = self.workflow_snapshot(edit["spec"])
        if not self.workflow_matches(edit, after):
            return None
        return self.workflow_finish(edit, after)

    def workflow_commit(self, edit, action):
        # No mutation if even a conservative result envelope cannot fit the MIDI transport.
        for state in (edit["before"], edit.get("desired", edit["before"])):
            preview = {
                **self.workflow_public(edit["spec"], state),
                "verified": True,
                "changed": True,
                "edit_id": None,
                "reverted_edit_id": "0" * 64,
            }
            envelope = {"kind": "response", "id": "0" * 32, "ok": True, "result": preview}
            if len(json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))) + 10 > 1024:
                raise self.error("response_too_large", "Stage-D result too large; nothing changed")
        self.workflow_apply(action)
        if self.defer_verification:
            raise self.deferred({**edit, "workflow": True})
        result = self.workflow_poll(edit)
        if result is None:
            raise self.error("verification_failed", "Write outcome unknown; read before recovery")
        return result

    def workflow_revert(self, edit_id, identity):
        self.workflow_guard()
        receipt = self.edits[edit_id]
        if not self.capabilities()["operations"].get(receipt["op"]):
            raise self.error("unsupported", "Original stage-D API is no longer available")
        before = self.workflow_snapshot(receipt["spec"])
        if before != receipt["after"]:
            raise self.error("conflict", "Stage-D target changed after receipt; nothing restored")
        edit = {
            "identity": identity,
            "op": receipt["op"],
            "spec": receipt["spec"],
            "before": before,
            "desired": receipt["before"],
            "reverted_edit_id": edit_id,
            "undo": None,
        }
        return self.workflow_commit(edit, receipt["undo"])

    def workflow_execute(self, op, args, identity):
        validate_workflow(op, args)
        if op in WORKFLOW_READS:
            if op == "read_target":
                spec = {"kind": "target", **args}
            elif op == "read_solo_bank":
                spec = {"kind": "solo", **args}
            elif op == "read_steps":
                spec = {"kind": "steps", **args}
            else:
                spec = {"kind": "route", **args}
            return self.workflow_public(spec, self.workflow_snapshot(spec))
        self.workflow_guard()
        if op in ("select_pattern", "open_piano", "clone_pattern"):
            return self.workflow_structural(op, args)
        if op == "write_steps":
            spec = {
                "kind": "steps",
                "channel": args["channel"],
                "pattern": args["pattern"],
                "start": args["start"],
                "length": len(args["steps"]),
            }
        elif op == "connect_mixer_route":
            spec = {"kind": "route", "source": args["source"], "destination": args["destination"]}
        elif op == "solo_target":
            spec = {"kind": "solo", "scope": args["scope"]}
        else:
            spec = {
                "kind": "target",
                "scope": args.get("scope", "channel" if op == "route_channel" else "pattern"),
                "index": args["index"],
            }
        before = self.workflow_snapshot(spec)
        if self.workflow_token(before) != args["expected_token"]:
            raise self.error("conflict", "Stale stage-D token; read the matching target again")
        desired = json.loads(json.dumps(before))
        edit = {"identity": identity, "op": op, "spec": spec, "before": before}
        if op in ("rename_target", "create_pattern"):
            if op == "create_pattern" and not before["default"]:
                raise self.error("conflict", "Create requires an empty unchanged pattern slot")
            action = {
                "kind": "name",
                "scope": spec["scope"],
                "index": args["index"],
                "value": args["name"],
            }
            undo = {**action, "value": "" if before.get("default") else before["name"]}
            desired["name"] = args["name"]
            if spec["scope"] == "pattern":
                desired["default"] = False
        elif op == "color_target":
            raw = args["rgb"] | 0xFF000000
            raw -= 0x100000000
            action = {"kind": "color", "scope": spec["scope"], "index": args["index"], "value": raw}
            undo = {**action, "value": before["color_raw"]}
            desired.update(color_rgb=args["rgb"], color_raw=raw)
            if spec["scope"] == "pattern":
                desired["default"] = False
        elif op == "route_channel":
            dest = self.workflow_target("mixer", args["destination"])
            if dest["name"] != args["expected_destination_name"]:
                raise self.error("conflict", "Destination mixer name changed")
            action = {"kind": "channel_route", "index": args["index"], "value": args["destination"]}
            undo = {**action, "value": before["target_mixer_index"]}
            desired["target_mixer_index"] = args["destination"]
            desired["target_mixer_name"] = dest["name"]
        elif op == "write_steps":
            if not before["assigned"]:
                raise self.error("unsupported", "Channel is not in step mode; use Piano Roll tools")
            action = {
                "kind": "steps",
                "channel": args["channel"],
                "changes": [
                    [args["start"] + i, value]
                    for i, value in enumerate(args["steps"])
                    if value != before["steps"][i]
                ],
            }
            undo = {
                **action,
                "changes": [
                    [offset, before["steps"][offset - args["start"]]]
                    for offset, _ in action["changes"]
                ],
            }
            desired["steps"] = args["steps"]
            # Changing beyond the current raw length would also mutate pattern length.
            if args["start"] + len(args["steps"]) > before["pattern"]["length_raw"]:
                raise self.error("unsupported", "Step window exceeds current native pattern length")
        elif op == "solo_target":
            index = args["index"]
            if index >= len(before["bank"]) or (args["scope"] == "mixer" and index == 0):
                raise self.error("invalid_index", "Solo needs a valid channel or mixer insert")
            if any(row[2] for row in before["bank"]):
                raise self.error("conflict", "An existing solo session must be restored first")
            action = {"kind": "solo", "scope": args["scope"], "index": index}
            undo = {**action, "kind": "unsolo", "bank": before["bank"]}
            edit["solo_index"] = index
        else:
            source, dest = args["source"], args["destination"]
            frontier, reached = [dest], set()
            while frontier:
                node = frontier.pop()
                if node == source:
                    raise self.error("conflict", "Route would create a feedback cycle")
                if node not in reached:
                    reached.add(node)
                    frontier.extend(j for i, j in before["edges"] if i == node)
            action = {
                "kind": "route",
                "source": source,
                "destination": dest,
                "enable": not before["active"],
                "level": args["level"],
            }
            undo = {
                **action,
                "enable": False,
                "disable": not before["active"],
                "level": before["level"],
            }
            desired.update(active=True, level=round(args["level"], 6))
            if not before["active"]:
                desired["edges"] = sorted(before["edges"] + [[source, dest]])
        if desired == before and op != "solo_target":
            return {
                "verified": True,
                "changed": False,
                "edit_id": None,
                **self.workflow_public(spec, before),
            }
        edit.update(desired=desired, undo=undo)
        return self.workflow_commit(edit, action)

    def workflow_structural(self, op, args):
        if op == "clone_pattern":
            source = self.workflow_target("pattern", args["source"])
            dest = self.workflow_target("pattern", args["destination"])
            if (
                self.workflow_token(source) != args["source_token"]
                or self.workflow_token(dest) != args["destination_token"]
                or source["index"] == dest["index"]
                or source["default"]
                or not dest["default"]
            ):
                raise self.error(
                    "conflict", "Clone requires a fresh source and distinct default destination"
                )
            self.patterns.clonePattern(args["source"], args["destination"])
            observed = self.workflow_target("pattern", args["destination"])
            return {
                "changed": True,
                "edit_id": None,
                "content_verified": False,
                "verification_scope": "native_clone_requested_metadata_only",
                "destination": observed,
                "next": "Read notes/steps independently. "
                "No automatic destructive clone undo; use the saved project copy for rollback.",
            }
        pattern = args["index"] if op == "select_pattern" else args["pattern"]
        state = self.workflow_target("pattern", pattern)
        expected = (
            args["expected_name"] if op == "select_pattern" else args["expected_pattern_name"]
        )
        if state["name"] != expected:
            raise self.error("conflict", "Pattern name changed")
        previous = int(self.patterns.patternNumber())
        if op == "select_pattern" and previous != args["expected_current"]:
            raise self.error("conflict", "Current pattern changed")
        if op == "open_piano":
            channel = self.workflow_target("channel", args["channel"])
            if channel["name"] != args["expected_channel_name"]:
                raise self.error("conflict", "Channel name changed")
        self.patterns.jumpToPattern(pattern)
        if int(self.patterns.patternNumber()) != pattern:
            raise self.error("verification_failed", "Pattern selection unconfirmed; inspect FL")
        result = {
            "previous_pattern": previous,
            "current_pattern": pattern,
            "selection_verified": True,
        }
        if op == "open_piano":
            self.channels.selectOneChannel(args["channel"], True)
            self.ui.openEventEditor(
                self.channels.getRecEventId(args["channel"], True) + self.midi.REC_Chan_PianoRoll,
                self.midi.EE_PR,
                0,
            )
            # openEventEditor can toggle an already open editor closed on FL 26.1.
            self.ui.showWindow(self.midi.widPianoRoll)
            self.ui.setFocused(self.midi.widPianoRoll)
            result.update(
                selected_channel=int(self.channels.channelNumber()),
                piano_visible=bool(self.ui.getVisible(self.midi.widPianoRoll)),
                focused_caption=self.ui.getFocusedFormCaption(),
                focused_form=int(self.ui.getFocusedFormID()),
                script_executed=False,
                target_machine_verified=False,
                next="Visually verify Piano Roll title. Run Tools > FL MCP C2, then collect.",
            )
        return result
