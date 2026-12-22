"""Optional domain tools. No arbitrary desktop command, shell, click or coordinate API."""

from typing import Literal

from mcp.types import ToolAnnotations


def register_desktop_tools(mcp, desktop):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    @mcp.tool(annotations=read)
    def fl_desktop_status() -> dict:
        """Inspect opt-in UI backend and durable active intent; no DAW/UI action."""
        return desktop.status()

    @mcp.tool(annotations=read)
    def fl_desktop_observe(expected_main_title: str) -> dict:
        """Read FL windows/file-dialog capabilities; title is not filesystem identity."""
        return desktop.observe(expected_main_title)

    @mcp.tool(annotations=write)
    def fl_desktop_stage_file(
        action: Literal["save_project", "open_project", "export_wav"],
        job_id: str,
        expected_main_title: str,
        operator_note: str,
    ) -> dict:
        """Fill owned artifact path in an already-open FL file dialog; read back, never submit.

        Visually confirm intended project and dialog first. Requires stopped/Record off.
        The operator note is an attestation, not machine identity proof. No generic file paths.
        """
        return desktop.stage(action, job_id, expected_main_title, operator_note)

    @mcp.tool(annotations=write)
    def fl_desktop_submit_file(operation_id: str) -> dict:
        """Submit one staged intent after fresh guards. Never repeat after unknown outcome.

        Save As collects a new owned FLP; reopen observes native metadata, not full content.
        WAV only selects a path: render settings/Start still require visual operation.
        """
        return desktop.submit(operation_id)

    @mcp.tool(annotations=write)
    def fl_desktop_review(operation_id: str, operator_note: str) -> dict:
        """Observe and archive active uncertainty after operator inspection; never replay/restore.

        This removes only the local UI block. It does not prove the old action's outcome.
        Inspect the active dialog and owned outputs before deciding the next operation.
        """
        return desktop.review(operation_id, operator_note)
