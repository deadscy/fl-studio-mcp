from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import Field

from .delivery import DeliveryAction


def register_delivery_tools(mcp, delivery):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=write)
    def fl_delivery_start(label: str, expected_main_title: str, operator_note: str) -> dict:
        """Prepare a fresh copy for supervised delivery. Visually confirm the saved Song first."""
        return delivery.start(label, expected_main_title, operator_note)

    @mcp.tool(annotations=read)
    def fl_delivery_status(run_id: str) -> dict:
        """Read persisted delivery progress and allowed next actions. Works with FL offline."""
        return delivery.status(run_id)

    @mcp.tool(annotations=write)
    def fl_delivery_step(
        run_id: str,
        expected_revision: Annotated[int, Field(strict=True, ge=1)],
        action: DeliveryAction,
        operator_note: str,
    ) -> dict:
        """Perform one checkpoint action. Observe current FL and report what you checked.

        Open each dialog visually, then stage and submit separately. After WAV handoff,
        verify settings, Start and completion visually before collect_render. Recover inspects
        prior outcomes and never dispatches a UI action. Abandon preserves files and I3 state.
        """
        return delivery.step(run_id, expected_revision, action, operator_note)
