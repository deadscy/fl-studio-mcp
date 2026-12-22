"""Bounded plugin tools; loading plugins and presets remains assisted UI."""

from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

Index = Annotated[int, Field(strict=True, ge=0)]
Slot = Annotated[int, Field(strict=True, ge=-1, le=9)]
Scope = Literal["channel", "mixer"]
Token = Annotated[str, Field(strict=True, pattern="^[0-9a-f]{64}$")]
Parameter = Annotated[int, Field(strict=True, ge=0, lt=65536)]


def register_plugin_tools(mcp, invoke):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=read)
    def fl_read_plugin(scope: Scope, index: Index, slot: Slot = -1) -> dict:
        """Read plugin metadata and token. Channel slot=-1; mixer slot=0..9 (UI slots 1..10).

        valid=false means empty or inaccessible (e.g. built-in Sampler), not a fake plugin.
        """
        return invoke("read_plugin", dict(scope=scope, index=index, slot=slot))

    @mcp.tool(annotations=read)
    def fl_list_plugin_parameters(
        scope: Scope,
        index: Index,
        expected_token: Token,
        slot: Slot = -1,
        start: Index = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Page parameters using metadata token from fl_read_plugin; follow next_start.

        Normalized values 0..1. display may be null; no guessed units or writable ranges.
        Out-of-range host values have value=null, raw_value and writable=false.
        """
        return invoke(
            "list_plugin_params",
            dict(
                scope=scope,
                index=index,
                slot=slot,
                start=start,
                limit=limit,
                expected_token=expected_token,
            ),
        )

    @mcp.tool(annotations=read)
    def fl_read_plugin_parameter(
        scope: Scope, index: Index, parameter: Parameter, slot: Slot = -1
    ) -> dict:
        """Read parameter/token; out-of-range host value is raw_value with writable=false.

        Target positions are not stable IDs. Only normalized values can be written.
        """
        return invoke(
            "read_plugin_param", dict(scope=scope, index=index, slot=slot, parameter=parameter)
        )

    @mcp.tool(annotations=write)
    def fl_set_plugin_parameter(
        scope: Scope,
        index: Index,
        parameter: Parameter,
        value: Annotated[float, Field(strict=True, ge=0, le=1)],
        expected_token: Token,
        slot: Slot = -1,
    ) -> dict:
        """Set normalized parameter while stopped/Record off; read back before issuing receipt.

        Unknown/quantized result is an error, never an automatic retry. Restore via fl_revert_edit.
        Same-type replacement and hidden preset state cannot be proven by public metadata.
        """
        return invoke(
            "set_plugin_param",
            dict(
                scope=scope,
                index=index,
                slot=slot,
                parameter=parameter,
                value=value,
                expected_token=expected_token,
            ),
        )

    @mcp.tool(annotations=write)
    def fl_open_plugin(scope: Scope, index: Index, expected_token: Token, slot: Slot = -1) -> dict:
        """Request native plugin editor using read_plugin token; verify window visually.

        Does not load a plugin, choose a preset or run OS input.
        """
        return invoke(
            "open_plugin", dict(scope=scope, index=index, slot=slot, expected_token=expected_token)
        )

    @mcp.tool(annotations=read)
    def fl_read_audio_levels(index: Index = 0) -> dict:
        """Snapshot mixer left/right peaks. Not captured audio or proof of audible output."""
        return invoke("read_audio_levels", dict(index=index))
