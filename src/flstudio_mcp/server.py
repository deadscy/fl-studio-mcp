from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from .arrangement_tools import register_arrangement_tools
from .controller import BridgeError
from .plugin_catalog import CatalogKind, CatalogSource
from .plugin_tools import register_plugin_tools
from .song_tools import register_song_tools
from .workflow_tools import register_workflow_tools

Index = Annotated[int, Field(strict=True, ge=0)]
Name = Annotated[str, Field(strict=True)]
Volume = Annotated[float, Field(strict=True, ge=0, le=1)]
Pan = Annotated[float, Field(strict=True, ge=-1, le=1)]
Muted = Annotated[bool, Field(strict=True)]


class PianoNote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pitch: Annotated[int, Field(ge=0, le=127)]
    time_ticks: Annotated[int, Field(ge=0, le=2147483647)]
    length_ticks: Annotated[int, Field(ge=1, le=2147483647)]
    velocity: Volume = 0.8
    pan: Annotated[float, Field(strict=True, ge=0, le=1)] = 0.5
    color: Annotated[int, Field(ge=0, le=15)] = 0
    muted: Muted = False


class PianoChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    note_index: Annotated[int, Field(ge=0, le=511)]
    pitch: Annotated[int | None, Field(ge=0, le=127)] = None
    time_ticks: Annotated[int | None, Field(ge=0, le=2147483647)] = None
    length_ticks: Annotated[int | None, Field(ge=1, le=2147483647)] = None
    velocity: Annotated[float | None, Field(ge=0, le=1)] = None
    pan: Annotated[float | None, Field(ge=0, le=1)] = None
    color: Annotated[int | None, Field(ge=0, le=15)] = None
    muted: bool | None = None


def create_server(
    client, piano=None, artifacts=None, songs=None, instructions_prefix="", desktop=None,
    delivery=None, catalog=None, preset_loader=None,
):
    if desktop is not None:
        instructions_prefix += (
            "Optional I3 desktop tools are enabled for owned artifact file dialogs only. "
            "Open the intended dialog visually; stage reads back the filename and never submits. "
            "Submit exactly once, and observe/review unknown outcomes without replay. "
            "WAV filename handoff does not start render or verify its settings. "
            "Window titles do not prove active project paths or musical content. "
        )
    if delivery is not None:
        instructions_prefix += (
            "I4 delivery coordinates an owned project copy, reopen, and whole-song WAV. "
            "Use the current delivery revision and do one supervised step at a time. "
            "Use delivery recovery after interruption. It observes without replay. "
        )
    if catalog is not None:
        instructions_prefix += (
            "Use fl_search_plugins to find candidate presets from the configured FL Plugin "
            "database, even when FL is closed. Search only reads catalog entries. "
            "After loading through FL's UI, use fl_read_plugin to verify the target. "
        )
    if preset_loader is not None:
        instructions_prefix += (
            "For supervised preset loads use the I6 tools on a collected project copy. "
            "Inspect the exact preset and destination before UI input. Use verification "
            "to observe the result and never replay a previous UI action on uncertainty. "
        )
    mcp = FastMCP(
        "FL Studio MCP",
        instructions=(instructions_prefix +
            "Uses documented MIDI scripting. Call fl_capabilities first. "
            "If FL is unavailable, fl_connection_status reads local diagnostics without MIDI. "
            "fl_reconnect releases this server's handles and reads capabilities/state only; "
            "it never retries writes or clears unknown outcomes. "
            "Use fl_disconnect to release this server's ports before FL shutdown or handoff. "
            "Timeouts on writes have an unknown outcome; read state before retrying. "
            "Read channels, mixer and patterns using paginated tools and follow next_start. "
            "Control edits require stopped playback/record off and exact expected name/value from "
            "inventory. Use edit_id with fl_revert_edit for a guarded property restore. "
            "Piano Roll tools use an ASSISTED UI script, not MIDI: prepare does not execute. "
            "Visually confirm project/pattern/channel, stopped/Record off; run FL MCP C2 from "
            "Piano Roll Tools. Use collect in file mode; exact dialog JSON with accept_result "
            "only in dialog fallback. "
            "Call fl_piano_status for mode/limits. File result mode supports 512 notes and "
            "fl_piano_collect_result; run the independent verification script before a receipt "
            "is issued. No automatic trigger or machine target verification. "
            "Stage D requires matching read_target/read_steps/read_solo_bank/read_mixer_route "
            "tokens before writes. Revert verified edits via fl_revert_edit. Clone confirms "
            "metadata only, not content; read notes/steps independently. fl_open_piano opens "
            "the named target but does not run a script; visually verify the editor. "
            "Plugin parameters use normalized values and fresh tokens, stopped/Record off. "
            "Read back before receipt restore; no automatic retry after unknown outcome. "
            "Plugin/preset loading requires assisted UI. "
            "Call fl_audio_analysis_capabilities before fl_analyze_render for LUFS/true peak. "
            "Analysis is read-only on an owned collected WAV and stores a separate report. "
            "Render tail_mode cut/leave/wrap is an assisted UI request. Selection render requires "
            "a fresh arrangement token and operator duration verified in export UI; raw units "
            "are not converted. None of these settings or loop quality is machine verified. "
            "Stage F reads song/Playlist metadata, never claims clip inventory. Song control "
            "writes need fresh arrangement tokens. Save As/export are assisted UI jobs: prepare "
            "does not execute. Verify source path visually and collect owned outputs. "
            "Stage G1 composition plans and journals never execute or retry DAW writes. Begin a "
            "step before external work; checkpoint via fresh native/owned evidence. Pending work "
            "after interruption has an unknown outcome; recover observes, never replays. Listening "
            "review is an explicit operator attestation. No recording or arbitrary Python."
        ),
    )
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )

    def invoke(op, args=None):
        try:
            return client.request(op, args)
        except BridgeError as exc:
            # Raising makes the SDK emit an MCP tool error (isError=true).
            raise ValueError(f"{exc.code}: {exc}") from exc

    @mcp.tool(annotations=read)
    def fl_connection_status() -> dict:
        """Local connection/unknown-write diagnostics, also available with FL offline."""
        return client.connection_status()

    @mcp.tool(annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    ))
    def fl_reconnect() -> dict:
        """Reopen this server's MIDI handles; read FL capabilities/state. Never replay writes."""
        return client.reconnect()

    @mcp.tool(annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    ))
    def fl_disconnect() -> dict:
        """Release only this server's MIDI handles/lease; no DAW write, uncertainty retained."""
        return client.disconnect()

    @mcp.tool(annotations=read)
    def fl_capabilities() -> dict:
        """Read live bridge/API versions and supported operations. Requires FL running."""
        result = invoke("capabilities")
        if result["operations"].get("plugin_caps"):
            extension = invoke("plugin_caps")
            result = {
                **result,
                "operations": {**result["operations"], **extension["operations"]},
                "plugin_policy": extension["policy"],
            }
        if result["operations"].get("arrangement_caps"):
            extension = invoke("arrangement_caps")
            result = {
                **result,
                "operations": {**result["operations"], **extension["operations"]},
                "arrangement_policy": extension["policy"],
            }
        return result

    @mcp.tool(annotations=read)
    def fl_read_state() -> dict:
        """Read live playing/recording, pattern(0)/song(1), normalized position and tempo."""
        return invoke("state")

    @mcp.tool(annotations=read)
    def fl_list_channels(
        start: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Read channels using global zero-based indexes; start is a zero-based page offset."""
        return invoke("list_channels", {"start": start, "limit": limit})

    @mcp.tool(annotations=read)
    def fl_list_mixer(
        start: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Read Master(0) and actual mixer inserts, excluding utility tracks; follow next_start."""
        return invoke("list_mixer", {"start": start, "limit": limit})

    @mcp.tool(annotations=read)
    def fl_list_patterns(
        start: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Read non-default patterns (API >=23); start is an offset, FL slot indexes may skip."""
        return invoke("list_patterns", {"start": start, "limit": limit})

    @mcp.tool(annotations=write)
    def fl_transport(action: Literal["play", "stop"]) -> dict:
        """Start or stop playback; play is refused while recording is enabled."""
        return invoke(action)

    @mcp.tool(annotations=write)
    def fl_set_tempo(bpm: Annotated[float, Field(strict=True, ge=10, le=522)]) -> dict:
        """Set BPM only if live API >=38 supports mixer.setCurrentTempo; read back BPM."""
        return invoke("set_tempo", {"bpm": bpm})

    def edit(op, index, value, expected_name, expected_value):
        return invoke(
            op,
            {
                "index": index,
                "value": value,
                "expected_name": expected_name,
                "expected_value": expected_value,
            },
        )

    @mcp.tool(annotations=write)
    def fl_set_channel_volume(
        index: Index, value: Volume, expected_name: Name, expected_value: Volume
    ) -> dict:
        """Set global channel volume 0..1; compare expected name/value, then verify read-back."""
        return edit("set_channel_volume", index, value, expected_name, expected_value)

    @mcp.tool(annotations=write)
    def fl_set_channel_pan(
        index: Index, value: Pan, expected_name: Name, expected_value: Pan
    ) -> dict:
        """Set global channel pan -1..1; compare expected name/value, then verify read-back."""
        return edit("set_channel_pan", index, value, expected_name, expected_value)

    @mcp.tool(annotations=write)
    def fl_set_channel_mute(
        index: Index, value: Muted, expected_name: Name, expected_value: Muted
    ) -> dict:
        """Set global channel mute explicitly (boolean); compare expected name/value and verify."""
        return edit("set_channel_mute", index, value, expected_name, expected_value)

    @mcp.tool(annotations=write)
    def fl_set_mixer_volume(
        index: Index, value: Volume, expected_name: Name, expected_value: Volume
    ) -> dict:
        """Set Master(0)/insert volume 0..1; compare expected name/value and verify read-back."""
        return edit("set_mixer_volume", index, value, expected_name, expected_value)

    @mcp.tool(annotations=write)
    def fl_set_mixer_pan(
        index: Index, value: Pan, expected_name: Name, expected_value: Pan
    ) -> dict:
        """Set Master(0)/insert pan -1..1; compare expected name/value and verify read-back."""
        return edit("set_mixer_pan", index, value, expected_name, expected_value)

    @mcp.tool(annotations=write)
    def fl_set_mixer_mute(
        index: Index, value: Muted, expected_name: Name, expected_value: Muted
    ) -> dict:
        """Set Master(0)/insert mute explicitly; compare expected name/value and verify."""
        return edit("set_mixer_mute", index, value, expected_name, expected_value)

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
        )
    )
    def fl_revert_edit(
        edit_id: Annotated[str, Field(strict=True, min_length=1, max_length=80)],
    ) -> dict:
        """Restore one MCP control edit if name/count/value match. Volatile receipt, not FL undo."""
        return invoke("revert_edit", {"edit_id": edit_id})

    register_workflow_tools(mcp, invoke)
    register_plugin_tools(mcp, invoke)
    register_arrangement_tools(mcp, invoke, artifacts)

    def piano_service():
        if piano is None:
            raise ValueError("Piano bridge unavailable in simulation/unconfigured server")
        return piano

    assisted = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=read)
    def fl_piano_status() -> dict:
        """Describe assisted Piano Roll limits, installation and pending job. No FL score read."""
        return piano_service().status()

    @mcp.tool(annotations=assisted)
    def fl_piano_prepare_read(
        target_label: Annotated[str, Field(strict=True, min_length=1, max_length=200)],
    ) -> dict:
        """Prepare a bounded read script. Label project/pattern/channel; UI run still required."""
        return piano_service().prepare("read", target_label=target_label)

    @mcp.tool(annotations=assisted)
    def fl_piano_prepare_append(
        snapshot_id: Annotated[str, Field(strict=True)],
        notes: Annotated[list[PianoNote], Field(min_length=1, max_length=512)],
    ) -> dict:
        """Prepare guarded append from an accepted UI snapshot; integer ticks use snapshot PPQ.

        Pitch 0..127, velocity/pan 0..1. No write until script runs and its confirmation passes.
        """
        return piano_service().prepare(
            "append", snapshot_id=snapshot_id, notes=[note.model_dump() for note in notes]
        )

    @mcp.tool(annotations=assisted)
    def fl_piano_prepare_restore(edit_id: Annotated[str, Field(strict=True)]) -> dict:
        """Prepare guarded reversal of an accepted append/edit/delete; committed read required."""
        return piano_service().prepare("restore", edit_id=edit_id)

    @mcp.tool(annotations=assisted)
    def fl_piano_prepare_edit(
        snapshot_id: Annotated[str, Field(strict=True)],
        changes: Annotated[list[PianoChange], Field(min_length=1, max_length=512)],
    ) -> dict:
        """Prepare edits to canonical snapshot note indexes; only supplied properties change.

        Pitch/time/length/velocity/pan/color/muted. UI confirmation and committed read required.
        """
        return piano_service().prepare(
            "edit",
            snapshot_id=snapshot_id,
            changes=[item.model_dump(exclude_unset=True) for item in changes],
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
        )
    )
    def fl_piano_prepare_delete(
        snapshot_id: Annotated[str, Field(strict=True)],
        note_indices: Annotated[list[Index], Field(min_length=1, max_length=512)],
    ) -> dict:
        """Prepare deletion of snapshot-local note indexes; guarded restore after verify."""
        return piano_service().prepare("delete", snapshot_id=snapshot_id, note_indices=note_indices)

    @mcp.tool(annotations=assisted)
    def fl_piano_collect_result(job_id: Annotated[str, Field(strict=True)]) -> dict:
        """Collect the owned FL result file. Awaiting_verification requires a second UI script run.

        Returns receipt only after committed score matches. Never automatically retries DAW writes.
        """
        return piano_service().collect(job_id)

    @mcp.tool(annotations=assisted)
    def fl_piano_accept_result(
        job_id: Annotated[str, Field(strict=True)],
        result_json: Annotated[str, Field(strict=True, max_length=16000)],
    ) -> dict:
        """Dialog fallback only: accept exact JSON observed in FL, never invented expected data.

        After a write returns awaiting_verification with a new ID: run that read script and
        accept its observed JSON before receiving a receipt. File mode must use collect instead.
        """
        return piano_service().accept(job_id, result_json)

    @mcp.tool(annotations=assisted)
    def fl_piano_cancel(job_id: Annotated[str, Field(strict=True)]) -> dict:
        """Retire pending script. Does not undo a script already run; read score before retrying."""
        return piano_service().cancel(job_id)

    register_song_tools(mcp, songs)
    if catalog is not None:
        @mcp.tool(annotations=read)
        def fl_search_plugins(
            query: Annotated[str, Field(strict=True, max_length=200)] = "",
            kind: CatalogKind = "all",
            group: Annotated[str, Field(strict=True, max_length=160)] = "",
            source: CatalogSource = "all",
            start: Index = 0,
            limit: Annotated[int, Field(strict=True, ge=1, le=50)] = 20,
        ) -> dict:
            """Search FL Plugin database presets by name, folder, vendor or format.

            Use kind to separate instruments and effects, group for a folder name, and
            source=favorite for curated entries. Follow next_start to continue. Each path
            is a catalog entry, not live proof of installation or a request to load.
            """
            return catalog.search(query, kind=kind, group=group, source=source,
                                  start=start, limit=limit)

    if desktop is not None:
        from .desktop_tools import register_desktop_tools

        register_desktop_tools(mcp, desktop)

    if delivery is not None:
        from .delivery_tools import register_delivery_tools

        register_delivery_tools(mcp, delivery)
    if preset_loader is not None:
        from .preset_load_tools import register_preset_load_tools

        register_preset_load_tools(mcp, preset_loader)
    return mcp
