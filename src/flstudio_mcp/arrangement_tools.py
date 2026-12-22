"""Typed song controls and assisted output jobs."""

from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

Token = Annotated[str, Field(strict=True, pattern="^[0-9a-f]{64}$")]
JobId = Annotated[str, Field(strict=True, pattern="^[0-9a-f]{32}$")]


def register_arrangement_tools(mcp, invoke, artifacts):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=read)
    def fl_read_arrangement() -> dict:
        """Read song mode/position/length/timebase/selection/title and a fresh control token.

        Title is project metadata, not a filesystem path. No clip inventory is available.
        """
        return invoke("read_arrangement")

    @mcp.tool(annotations=read)
    def fl_list_playlist_tracks(
        start: Annotated[int, Field(strict=True, ge=1, le=128)] = 1,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Bounded scan of Playlist track metadata, native indices1..128, not clips.

        Follow next_start within this pilot bound. total=null; no host track count is guessed.
        """
        return invoke("list_playlist_tracks", dict(start=start, limit=limit))

    @mcp.tool(annotations=write)
    def fl_set_playback_mode(mode: Literal["pattern", "song"], expected_token: Token) -> dict:
        """Set explicit playback mode from fresh arrangement token while stopped/Record off.

        Native toggle runs at most once; read-back before receipt. Restore mode only, not playhead.
        """
        return invoke("set_playback_mode", dict(mode=mode, expected_token=expected_token))

    @mcp.tool(annotations=write)
    def fl_set_song_position(
        position_ticks: Annotated[int, Field(strict=True, ge=0, le=2147483647)],
        expected_token: Token,
    ) -> dict:
        """Seek within Song length in absolute ticks while stopped/Record off; guarded restore."""
        return invoke(
            "set_song_position", dict(position_ticks=position_ticks, expected_token=expected_token)
        )

    def service():
        if artifacts is None:
            raise ValueError("Artifact jobs require configured real FL; unavailable in simulation")
        return artifacts

    @mcp.tool(annotations=write)
    def fl_prepare_project_copy(
        label: Annotated[str, Field(strict=True, pattern="^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")],
    ) -> dict:
        """Reserve an owned unique .flp path and return Save As UI steps; executed=false.

        Does not save or inject UI. Visually verify the intended project and complete Save As.
        """
        return service().prepare_project_copy(label)

    @mcp.tool(annotations=write)
    def fl_collect_project_copy(job_id: JobId) -> dict:
        """Fingerprint the job's saved .flp; confirms bytes, not FL format/content or active path.

        Reopen the copy and verify its content in FL separately. Files are never overwritten.
        """
        return service().collect_project_copy(job_id)

    @mcp.tool(annotations=write)
    def fl_prepare_render(
        project_job_id: JobId,
        sample_rate: Annotated[int, Field(strict=True, ge=8000, le=192000)] = 44100,
        channels: Annotated[int, Field(strict=True, ge=1, le=2)] = 2,
        max_silence_seconds: Annotated[float, Field(strict=True, ge=0, le=600)] = 2.0,
        tail_mode: Literal["cut", "leave", "wrap"] = "cut",
        max_tail_seconds: Annotated[float, Field(strict=True, gt=0, le=60)] = 10.0,
    ) -> dict:
        """Prepare unique WAV export path/UI steps from clean saved Song, no selection.

        Requires collected project copy; verify active source copy visually. Does not render.
        """
        return service().prepare_render(
            project_job_id, sample_rate, channels, max_silence_seconds, tail_mode, max_tail_seconds
        )

    @mcp.tool(annotations=write)
    def fl_prepare_selection_render(
        project_job_id: JobId,
        expected_token: Token,
        selection_duration_seconds: Annotated[float, Field(strict=True, gt=0, le=600)],
        sample_rate: Annotated[int, Field(strict=True, ge=8000, le=192000)] = 44100,
        channels: Annotated[int, Field(strict=True, ge=1, le=2)] = 2,
        max_silence_seconds: Annotated[float, Field(strict=True, ge=0, le=600)] = 2.0,
        tail_mode: Literal["cut", "leave", "wrap"] = "cut",
        max_tail_seconds: Annotated[float, Field(strict=True, gt=0, le=60)] = 10.0,
    ) -> dict:
        """Reserve a WAV path for current positive Song selection; never selects or exports.

        Requires clean saved copy, stopped/Record off and fresh fl_read_arrangement token.
        Duration is the operator's expectation, to verify against FL export Total time/Length.
        Raw selection is recorded without converting units or assuming constant tempo.
        Save As/collect a new source copy after changing selection if FL marks it dirty.
        """
        return service().prepare_render(
            project_job_id, sample_rate, channels, max_silence_seconds, tail_mode, max_tail_seconds,
            render_scope="selection", expected_token=expected_token,
            selection_duration_seconds=selection_duration_seconds,
        )

    @mcp.tool(annotations=write)
    def fl_collect_render(job_id: JobId) -> dict:
        """Inspect job WAV (integer PCM16/24/32, <=600s/512MiB), hash, duration, levels and silence.

        audio_verified checks stated numeric criteria; does not prove which FL project rendered it,
        listening quality, true peak or loudness. Failed criteria return needs-review evidence.
        """
        return service().collect_render(job_id)

    @mcp.tool(annotations=read)
    def fl_audio_analysis_capabilities() -> dict:
        """Probe configured FFmpeg version/hash/loudnorm filter; no MIDI or DAW write.

        No conformance certification. Missing engine returns available=false with setup guidance.
        """
        return service().analyzer.capabilities()

    @mcp.tool(annotations=write)
    def fl_analyze_render(job_id: JobId) -> dict:
        """Measure LUFS, LRA and true peak of an owned collected PCM WAV, <=600s/512MiB.

        Input statistics only; does not normalize or play audio. Stores separate analysis.json.
        Accepts expired collected jobs after rechecking WAV/source hashes, not arbitrary paths.
        Numeric measurements do not approve mastering, listening or FL source identity.
        """
        return service().analyze_render(job_id)
