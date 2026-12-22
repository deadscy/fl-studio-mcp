"""Composition-plan and durable-checkpoint MCP tools; no automatic DAW execution."""

from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from .song import validate_plan
from .song_models import CheckpointEvidence, Identity, SongPlan

Revision = Annotated[int, Field(strict=True, ge=1, le=256)]


def register_song_tools(mcp, songs):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    write = ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )

    def service():
        if songs is None:
            raise ValueError("Song workflow requires configured real FL; unavailable in simulation")
        return songs

    @mcp.tool(annotations=read)
    def fl_song_validate_plan(plan: SongPlan) -> dict:
        """Validate a bounded 16..32-bar 4/4 plan, voice bindings, notes/steps and sections.

        Pure validation: does not verify host identity or execute anything, including in simulation.
        """
        return validate_plan(plan.model_dump())

    @mcp.tool(annotations=write)
    def fl_song_create(plan: SongPlan) -> dict:
        """Create a checkpoint journal from real stopped FL; does not compose or execute."""
        return service().create(plan.model_dump())

    @mcp.tool(annotations=read)
    def fl_song_list(
        start: Annotated[int, Field(strict=True, ge=0, le=128)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=16)] = 8,
    ) -> dict:
        """Find durable workflow IDs after lost responses/restart; no DAW call.

        Follow next_start. Corrupt journals are reported without hiding other workflows.
        """
        return service().list(start, limit)

    @mcp.tool(annotations=read)
    def fl_song_status(workflow_id: Identity) -> dict:
        """Read plan, revision, verified steps and pending external work without DAW input."""
        return service().status(workflow_id)

    @mcp.tool(annotations=write)
    def fl_song_begin(
        workflow_id: Identity,
        expected_revision: Revision,
        step_id: Annotated[str, Field(strict=True, min_length=1, max_length=32)],
    ) -> dict:
        """Persist one pending attempt BEFORE separate MCP/UI work; returns executed=false.

        Next step only. Never replay a pending write. Piano read labels must use returned format.
        """
        return service().begin(workflow_id, expected_revision, step_id)

    @mcp.tool(annotations=write)
    def fl_song_checkpoint(
        workflow_id: Identity,
        expected_revision: Revision,
        attempt_id: Identity,
        evidence: CheckpointEvidence,
    ) -> dict:
        """Verify current step with live reads and owned Piano/artifact evidence, then journal it.

        UI observation is operator attestation, never machine target proof. Failure retains pending
        attempt and advances revision: read status. Review needs listening=passed to complete;
        not_assessed retains awaiting_listening. Receipts are not a durable undo guarantee.
        """
        return service().checkpoint(
            workflow_id, expected_revision, attempt_id, evidence.model_dump()
        )

    @mcp.tool(annotations=write)
    def fl_song_recover(
        workflow_id: Identity,
        expected_revision: Revision,
        action: Literal["observe", "abandon"] = "observe",
    ) -> dict:
        """Read fresh stopped host state after interruption, retaining unknown pending work.

        Never retries/undoes DAW writes. Observe then supply fresh checkpoint evidence, or abandon
        the journal without deleting files. Project content still needs appropriate reads/UI.
        """
        return service().recover(workflow_id, expected_revision, action)
