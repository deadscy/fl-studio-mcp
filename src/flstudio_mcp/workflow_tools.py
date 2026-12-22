"""Typed MCP tools for the bounded stage-D controller operations."""

from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

Index = Annotated[int, Field(strict=True, ge=0)]
Pattern = Annotated[int, Field(strict=True, ge=1)]
Scope = Literal["channel", "mixer", "pattern"]
SoloScope = Literal["channel", "mixer"]
Token = Annotated[str, Field(strict=True, pattern="^[0-9a-f]{64}$")]
Label = Annotated[str, Field(strict=True, min_length=1, max_length=80)]
Step = Annotated[bool, Field(strict=True)]


def register_workflow_tools(mcp, invoke):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=read)
    def fl_read_target(scope: Scope, index: Index) -> dict:
        """Read name/native color/routing or pattern metadata plus a fresh guard token."""
        return invoke("read_target", dict(scope=scope, index=index))

    @mcp.tool(annotations=write)
    def fl_rename_target(scope: Scope, index: Index, name: Label, expected_token: Token) -> dict:
        """Rename a target; committed read-back and guarded receipt restore."""
        return invoke(
            "rename_target",
            dict(scope=scope, index=index, name=name, expected_token=expected_token),
        )

    @mcp.tool(annotations=write)
    def fl_color_target(
        scope: Scope,
        index: Index,
        rgb: Annotated[int, Field(strict=True, ge=0, le=0xFFFFFF)],
        expected_token: Token,
    ) -> dict:
        """Set native RGB integer; each component >=20. Preserve raw color for guarded restore."""
        return invoke(
            "color_target", dict(scope=scope, index=index, rgb=rgb, expected_token=expected_token)
        )

    @mcp.tool(annotations=read)
    def fl_read_solo_bank(scope: SoloScope) -> dict:
        """Read muted_indices, solo_indices and bank token. Maximum 64 targets."""
        return invoke("read_solo_bank", dict(scope=scope))

    @mcp.tool(annotations=write)
    def fl_solo_target(scope: SoloScope, index: Index, expected_token: Token) -> dict:
        """Solo a channel/insert from an unsoloed bank. Revert receipt to restore ALL mutes."""
        return invoke("solo_target", dict(scope=scope, index=index, expected_token=expected_token))

    @mcp.tool(annotations=write)
    def fl_route_channel(
        index: Index, destination: Index, expected_destination_name: Label, expected_token: Token
    ) -> dict:
        """Route global channel to Master/insert with destination name and token guards."""
        return invoke(
            "route_channel",
            dict(
                index=index,
                destination=destination,
                expected_destination_name=expected_destination_name,
                expected_token=expected_token,
            ),
        )

    @mcp.tool(annotations=read)
    def fl_read_mixer_route(source: Index, destination: Index) -> dict:
        """Read active/level and graph token for an insert send; maximum 64 mixer targets."""
        return invoke("read_mixer_route", dict(source=source, destination=destination))

    @mcp.tool(annotations=write)
    def fl_connect_mixer_route(
        source: Index,
        destination: Index,
        level: Annotated[float, Field(strict=True, ge=0, le=1)],
        expected_token: Token,
    ) -> dict:
        """Connect normal send or adjust existing send level; reject cycles. Receipt restore."""
        return invoke(
            "connect_mixer_route",
            dict(
                source=source, destination=destination, level=level, expected_token=expected_token
            ),
        )

    @mcp.tool(annotations=read)
    def fl_read_steps(
        channel: Index,
        pattern: Pattern,
        start: Annotated[int, Field(strict=True, ge=0, le=63)] = 0,
        length: Annotated[int, Field(strict=True, ge=1, le=64)] = 16,
    ) -> dict:
        """Read boolean grid bits in SELECTED pattern; token covers this exact step window."""
        return invoke(
            "read_steps", dict(channel=channel, pattern=pattern, start=start, length=length)
        )

    @mcp.tool(annotations=write)
    def fl_write_steps(
        channel: Index,
        pattern: Pattern,
        start: Annotated[int, Field(strict=True, ge=0, le=63)],
        steps: Annotated[list[Step], Field(min_length=1, max_length=64)],
        expected_token: Token,
    ) -> dict:
        """Write changed grid bits in current pattern/step-mode channel. Guard/restore cover bits.

        No Piano Roll conversion. Other note properties are outside this snapshot; use note tools.
        """
        return invoke(
            "write_steps",
            dict(
                channel=channel,
                pattern=pattern,
                start=start,
                steps=steps,
                expected_token=expected_token,
            ),
        )

    @mcp.tool(annotations=write)
    def fl_select_pattern(index: Pattern, expected_current: Pattern, expected_name: Label) -> dict:
        """Select named pattern while stopped/Record off; return previous index for re-selection."""
        return invoke(
            "select_pattern",
            dict(index=index, expected_current=expected_current, expected_name=expected_name),
        )

    @mcp.tool(annotations=write)
    def fl_create_pattern(index: Pattern, name: Label, expected_token: Token) -> dict:
        """Name an empty unchanged slot. Guarded receipt restores metadata, never deletes notes."""
        return invoke("create_pattern", dict(index=index, name=name, expected_token=expected_token))

    @mcp.tool(annotations=write)
    def fl_clone_pattern(
        source: Pattern, destination: Pattern, source_token: Token, destination_token: Token
    ) -> dict:
        """Request native clone into a default slot (API>=43). Does NOT verify note content.

        Read cloned notes/steps independently. No destructive undo; retain a saved project copy.
        """
        return invoke(
            "clone_pattern",
            dict(
                source=source,
                destination=destination,
                source_token=source_token,
                destination_token=destination_token,
            ),
        )

    @mcp.tool(annotations=write)
    def fl_open_piano(
        channel: Index, pattern: Pattern, expected_channel_name: Label, expected_pattern_name: Label
    ) -> dict:
        """Select named channel/pattern and open Piano Roll via public API. Does not run a script.

        Visually verify editor title before running FL MCP C2; target identity is not proven.
        """
        return invoke(
            "open_piano",
            dict(
                channel=channel,
                pattern=pattern,
                expected_channel_name=expected_channel_name,
                expected_pattern_name=expected_pattern_name,
            ),
        )
