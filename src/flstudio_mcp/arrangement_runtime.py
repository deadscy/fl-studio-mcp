"""Documented song/Playlist subset, embedded by the controller installer."""

import json
import math

ARRANGEMENT_READS = ("arrangement_caps", "read_arrangement", "list_playlist_tracks")
ARRANGEMENT_WRITES = ("set_playback_mode", "set_song_position")
PLAYLIST_SCAN_LIMIT = 128  # Pilot bound verified on this host, never a host track count.


def validate_arrangement(op, args):
    fields = {
        "arrangement_caps": set(),
        "read_arrangement": set(),
        "list_playlist_tracks": {"start", "limit"},
        "set_playback_mode": {"mode", "expected_token"},
        "set_song_position": {"position_ticks", "expected_token"},
    }
    if set(args) != fields[op]:
        raise ValueError("Unexpected arrangement argument fields")
    if op == "list_playlist_tracks":
        if type(args["start"]) is not int or not 1 <= args["start"] <= PLAYLIST_SCAN_LIMIT:
            raise ValueError("Playlist start must be 1..128; this is a bounded scan")
        if type(args["limit"]) is not int or not 1 <= args["limit"] <= 16:
            raise ValueError("limit must be 1..16")
    if "mode" in args and args["mode"] not in ("pattern", "song"):
        raise ValueError("mode must be pattern or song")
    if "position_ticks" in args and (
        type(args["position_ticks"]) is not int or not 0 <= args["position_ticks"] <= 2147483647
    ):
        raise ValueError("position_ticks must be a non-negative bounded integer")
    if "expected_token" in args:
        token = args["expected_token"]
        if (
            not isinstance(token, str)
            or len(token) != 64
            or any(c not in "0123456789abcdef" for c in token)
        ):
            raise ValueError("A fresh arrangement read token is required")


class ArrangementMixin:
    def arrangement_capabilities(self):
        def has(module, *names):
            return all(self._has(module, n) for n in names)

        api = int(self.general.getVersion()) if has(self.general, "getVersion") else 0
        base = api >= 38 and has(
            self.general, "getProjectTitle", "getChangedFlag", "getRecPPQ", "getRecPPB"
        )
        base = base and has(
            self.transport, "isPlaying", "isRecording", "getLoopMode", "getSongPos", "getSongLength"
        )
        base = base and has(self.arrangement, "selectionStart", "selectionEnd")
        base = bool(
            base and all(hasattr(self.midi, n) for n in ("SONGLENGTH_ABSTICKS", "SONGLENGTH_MS"))
        )
        guard = has(self.general, "safeToEdit")
        return {
            "arrangement_caps": True,
            "read_arrangement": base,
            "list_playlist_tracks": bool(
                api >= 38
                and has(
                    self.playlist, "getTrackName", "getTrackColor", "isTrackMuted", "isTrackSolo"
                )
            ),
            "set_playback_mode": bool(base and guard and has(self.transport, "setLoopMode")),
            "set_song_position": bool(base and guard and has(self.transport, "setSongPos")),
        }

    def arrangement_state(self):
        state = {
            "project_title": self.general.getProjectTitle(),
            "changed_flag": int(self.general.getChangedFlag()),
            "playing": bool(self.transport.isPlaying()),
            "recording": bool(self.transport.isRecording()),
            "mode": int(self.transport.getLoopMode()),
            "position_ticks": float(self.transport.getSongPos(self.midi.SONGLENGTH_ABSTICKS)),
            "song_length_ticks": float(self.transport.getSongLength(self.midi.SONGLENGTH_ABSTICKS)),
            "song_length_ms": float(self.transport.getSongLength(self.midi.SONGLENGTH_MS)),
            "ppq": int(self.general.getRecPPQ()),
            "ticks_per_bar": int(self.general.getRecPPB()),
            "selection_start_raw": int(self.arrangement.selectionStart()),
            "selection_end_raw": int(self.arrangement.selectionEnd()),
        }
        if state["mode"] not in (0, 1) or state["changed_flag"] not in (0, 1, 2):
            raise self.error("invalid_state", "Unexpected song mode/changed flag")
        if (
            not isinstance(state["project_title"], str)
            or state["ppq"] <= 0
            or state["ticks_per_bar"] <= 0
        ):
            raise self.error("invalid_state", "Invalid song metadata/timebase")
        for key in ("position_ticks", "song_length_ticks", "song_length_ms"):
            if not math.isfinite(state[key]) or not 0 <= state[key] <= 2147483647:
                raise self.error("invalid_state", "Invalid host song time")
        return state

    def arrangement_public(self, state):
        return {"state": state, "token": self.workflow_token(state)}

    @staticmethod
    def arrangement_budget(result):
        response = {"kind": "response", "id": "0" * 32, "ok": True, "result": result}
        return len(json.dumps(response, ensure_ascii=True, separators=(",", ":"))) + 10 <= 1024

    def playlist_page(self, args):
        start, limit = args["start"], args["limit"]
        result = {
            "start": start,
            "requested_limit": limit,
            "returned": 0,
            "total": None,
            "scan_limit": PLAYLIST_SCAN_LIMIT,
            "clips_available": False,
            "next_start": start,
            "items": [],
        }
        for index in range(start, min(start + limit, PLAYLIST_SCAN_LIMIT + 1)):
            row = {
                "index": index,
                "name": self.playlist.getTrackName(index),
                "color_raw": int(self.playlist.getTrackColor(index)),
                "muted": bool(self.playlist.isTrackMuted(index)),
                "solo": bool(self.playlist.isTrackSolo(index)),
            }
            candidate = {
                **result,
                "items": result["items"] + [row],
                "returned": result["returned"] + 1,
                "next_start": index + 1 if index < PLAYLIST_SCAN_LIMIT else None,
            }
            if not self.arrangement_budget(candidate):
                if not result["items"]:
                    raise self.error(
                        "response_too_large", "One Playlist track exceeds reply budget"
                    )
                break
            result = candidate
        return result

    def arrangement_identity(self, state):
        return {
            k: state[k]
            for k in (
                "project_title",
                "ppq",
                "ticks_per_bar",
                "song_length_ticks",
                "song_length_ms",
                "selection_start_raw",
                "selection_end_raw",
            )
        }

    def arrangement_poll(self, edit):
        observed = self.arrangement_state()
        if self.arrangement_identity(observed) != self.arrangement_identity(edit["before"]):
            raise self.error("conflict", "Song context changed during verification")
        if edit["field"] == "position_ticks" and observed["mode"] != edit["before"]["mode"]:
            raise self.error("conflict", "Playback mode changed during seek")
        if observed[edit["field"]] != edit["value"]:
            return None
        result = {
            "verified": True,
            "changed": True,
            "requested_value": edit["value"],
            **self.arrangement_public(observed),
        }
        if not self.arrangement_budget(
            {
                **result,
                "edit_id": "0" * 64,
                "reverted_edit_id": "0" * 64,
                "restore_scope": edit["field"],
            }
        ):
            raise self.error("response_too_large", "Song result too large; reread before recovery")
        old_id = edit.get("reverted_edit_id")
        if old_id:
            self.edits.pop(old_id, None)
            return {**result, "edit_id": None, "reverted_edit_id": old_id}
        identity = edit["identity"] or self.started_at + ":f:" + str(self.edit_serial)
        self.edit_serial += 1
        if len(self.edits) >= 32:
            del self.edits[next(iter(self.edits))]
        self.edits[identity] = {
            "arrangement_edit": True,
            "field": edit["field"],
            "before": edit["before"],
            "after": observed,
        }
        return {**result, "edit_id": identity, "restore_scope": edit["field"]}

    def arrangement_commit(self, state, field, value, identity, reverted_edit_id=None):
        if self.pending is not None or not self.general.safeToEdit():
            raise self.error("busy", "Pending write or host unsafe to edit")
        self.workflow_guard()
        if field == "position_ticks" and (state["mode"] != 1 or value > state["song_length_ticks"]):
            raise self.error(
                "invalid_state", "Seek requires Song mode and a position within song length"
            )
        if state[field] == value:
            return {
                "verified": True,
                "changed": False,
                "edit_id": None,
                **self.arrangement_public(state),
            }
        preview = {
            "verified": True,
            "changed": True,
            "requested_value": value,
            "edit_id": "0" * 64,
            "reverted_edit_id": "0" * 64,
            "restore_scope": field,
            **self.arrangement_public(state),
        }
        if not self.arrangement_budget(preview):
            raise self.error("response_too_large", "Song write result too large; nothing changed")
        edit = {
            "arrangement_edit": True,
            "before": state,
            "field": field,
            "value": value,
            "identity": identity,
            "reverted_edit_id": reverted_edit_id,
        }
        if field == "mode":
            self.transport.setLoopMode()  # Native toggle: only once when current != requested.
        else:
            self.transport.setSongPos(value, self.midi.SONGLENGTH_ABSTICKS)
        if self.defer_verification:
            raise self.deferred(edit)
        result = self.arrangement_poll(edit)
        if result is None:
            raise self.error(
                "verification_failed", "Song control unconfirmed; reread before recovery"
            )
        return result

    def arrangement_revert(self, edit_id, identity):
        receipt = self.edits[edit_id]
        op = "set_playback_mode" if receipt["field"] == "mode" else "set_song_position"
        if not self.arrangement_capabilities()[op]:
            raise self.error("unsupported", "Song control API unavailable")
        current = self.arrangement_state()
        after, field = receipt["after"], receipt["field"]
        if (
            self.arrangement_identity(current) != self.arrangement_identity(after)
            or current[field] != after[field]
            or current["mode"] != after["mode"]
        ):
            raise self.error("conflict", "Song context or control changed after receipt")
        return self.arrangement_commit(current, field, receipt["before"][field], identity, edit_id)

    def arrangement_execute(self, op, args, identity=None):
        validate_arrangement(op, args)
        caps = self.arrangement_capabilities()
        if not caps[op]:
            raise self.error("unsupported", "Documented arrangement API unavailable: " + op)
        if op == "arrangement_caps":
            return {
                "operations": caps,
                "policy": {
                    "playlist_scan_limit": PLAYLIST_SCAN_LIMIT,
                    "playlist_total_available": False,
                    "clip_read": False,
                    "clip_write": False,
                    "save_path_api": False,
                    "render_path_api": False,
                    "stable_project_path": False,
                    "requires_stopped": True,
                    "requires_record_off": True,
                },
            }
        if op == "list_playlist_tracks":
            return self.playlist_page(args)
        if op in ARRANGEMENT_WRITES:
            if self.pending is not None or not self.general.safeToEdit():
                raise self.error("busy", "Pending write or host unsafe to edit")
            self.workflow_guard()
        state = self.arrangement_state()
        if op == "read_arrangement":
            return self.arrangement_public(state)
        if self.workflow_token(state) != args["expected_token"]:
            raise self.error("conflict", "Song snapshot changed; reread arrangement")
        field = "mode" if op == "set_playback_mode" else "position_ticks"
        value = (1 if args["mode"] == "song" else 0) if field == "mode" else args["position_ticks"]
        return self.arrangement_commit(state, field, value, identity)
