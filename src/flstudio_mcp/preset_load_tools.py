from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import Field

LoadId = Annotated[str, Field(strict=True, pattern="^[0-9a-f]{32}$")]
Note = Annotated[str, Field(strict=True, min_length=1, max_length=400)]


def register_preset_load_tools(mcp, loader):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    journal = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False,
    )

    @mcp.tool(annotations=journal)
    def fl_prepare_plugin_load(
        project_job_id: LoadId,
        relative_path: Annotated[str, Field(strict=True, min_length=1, max_length=1024)],
        operator_note: Note,
        mixer_index: Annotated[int, Field(strict=True, ge=0)] | None = None,
        slot: Annotated[int, Field(strict=True, ge=0, le=9)] | None = None,
    ) -> dict:
        """Prepare assisted loading on a visually confirmed collected FL project copy.

        Use the exact relative_path from fl_search_plugins. Generators append a new channel.
        For effects, visually confirm an empty Mixer slot (API slot 0 means UI Slot 1).
        Record that observation in operator_note. This call writes the intent, not the DAW.
        """
        return loader.prepare(project_job_id, relative_path, operator_note, mixer_index, slot)

    @mcp.tool(annotations=read)
    def fl_plugin_load_status(load_id: LoadId | None = None) -> dict:
        """Read the active preset load or an individual journal entry. Works with FL offline."""
        return loader.status(load_id)

    @mcp.tool(annotations=journal)
    def fl_verify_plugin_load(load_id: LoadId, operator_note: Note) -> dict:
        """Read FL after one UI action and journal the observed target and plugin name.

        This never performs or repeats UI input. Matching plugin metadata does not verify
        hidden preset state. For an unknown outcome, inspect FL before any further action.
        """
        return loader.verify(load_id, operator_note)

    @mcp.tool(annotations=journal)
    def fl_abandon_plugin_load(load_id: LoadId, operator_note: Note) -> dict:
        """Close an unresolved load journal after inspection without performing undo or UI input."""
        return loader.abandon(load_id, operator_note)
