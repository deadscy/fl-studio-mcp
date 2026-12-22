"""Strict, bounded 4/4 composition plans. A plan never executes DAW operations."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Count = Annotated[int, Field(strict=True, ge=0, le=4095)]
Label = Annotated[str, Field(strict=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$")]
Role = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]{0,23}$")]
Identity = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")]
Unit = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SongNote(StrictModel):
    pitch: Annotated[int, Field(ge=0, le=127)]
    time_ticks: Annotated[int, Field(ge=0, le=2147483647)]
    length_ticks: Annotated[int, Field(ge=1, le=2147483647)]
    velocity: Unit = 0.8
    pan: Unit = 0.5
    color: Annotated[int, Field(ge=0, le=15)] = 0
    muted: bool = False


class Voice(StrictModel):
    role: Role
    channel: Count
    name: Label
    mixer: Count
    mixer_name: Label
    volume: Unit
    pan: Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)] = 0.0


class Part(StrictModel):
    role: Role
    notes: Annotated[list[SongNote] | None, Field(max_length=512)] = None
    steps: Annotated[list[bool] | None, Field(min_length=1, max_length=64)] = None

    @model_validator(mode="after")
    def one_source(self):
        if (self.notes is None) == (self.steps is None):
            raise ValueError("Each part requires exactly one of notes or steps")
        return self


class SongPattern(StrictModel):
    slot: Annotated[int, Field(ge=1, le=999)]
    name: Label
    bars: Annotated[int, Field(ge=1, le=4)]
    parts: Annotated[list[Part], Field(min_length=1, max_length=5)]


class Section(StrictModel):
    name: Label
    purpose: Literal["intro", "main", "variation", "outro"]
    pattern: Annotated[int, Field(ge=1, le=999)]
    repeats: Annotated[int, Field(ge=1, le=32)] = 1
    playlist_track: Annotated[int, Field(ge=1, le=128)] = 1


class SongPlan(StrictModel):
    label: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")]
    tempo_bpm: Annotated[float, Field(ge=10, le=522, allow_inf_nan=False)]
    ppq: Annotated[int, Field(ge=1, le=9600)] = 96
    voices: Annotated[list[Voice], Field(min_length=1, max_length=5)]
    patterns: Annotated[list[SongPattern], Field(min_length=1, max_length=8)]
    sections: Annotated[list[Section], Field(min_length=4, max_length=8)]

    @model_validator(mode="after")
    def structure(self):
        roles = [v.role for v in self.voices]
        channels = [v.channel for v in self.voices]
        slots = [p.slot for p in self.patterns]
        if len(set(roles)) != len(roles) or len(set(channels)) != len(channels):
            raise ValueError("Voice roles and channel bindings must be unique")
        if len(set(slots)) != len(slots):
            raise ValueError("Pattern slots must be unique")
        for pattern in self.patterns:
            actual = [p.role for p in pattern.parts]
            if sorted(actual) != sorted(roles):
                raise ValueError("Every pattern must specify every voice exactly once")
            for part in pattern.parts:
                if part.steps is not None and len(part.steps) != pattern.bars * 16:
                    raise ValueError("4/4 step length must equal pattern bars * 16")
                if part.notes is not None and any(
                    n.time_ticks + n.length_ticks > pattern.bars * self.ppq * 4 for n in part.notes
                ):
                    raise ValueError("Note extends beyond planned pattern length")
        if any(s.pattern not in slots for s in self.sections):
            raise ValueError("Section references an unknown pattern")
        if set(slots) != {s.pattern for s in self.sections}:
            raise ValueError("Every planned pattern must be used")
        if {s.purpose for s in self.sections} != {"intro", "main", "variation", "outro"}:
            raise ValueError("Plan requires intro, main, variation and outro")
        if not 16 <= self.bars <= 32:
            raise ValueError("G1 pilot supports 16..32 bars in 4/4")
        return self

    @property
    def bars(self):
        patterns = {p.slot: p.bars for p in self.patterns}
        return sum(patterns[s.pattern] * s.repeats for s in self.sections)

    def arrangement(self):
        offset, result = 0, []
        patterns = {p.slot: p for p in self.patterns}
        for section in self.sections:
            length = patterns[section.pattern].bars * section.repeats
            result.append(
                {
                    **section.model_dump(),
                    "start_bar": offset + 1,
                    "end_bar_exclusive": offset + length + 1,
                }
            )
            offset += length
        return result


class CheckpointEvidence(StrictModel):
    ui_observation: Annotated[str, Field(min_length=10, max_length=1000)]
    piano_snapshots: Annotated[dict[Role, Identity], Field(max_length=5)] = Field(
        default_factory=dict
    )
    project_job_id: Identity | None = None
    render_job_id: Identity | None = None
    receipt_ids: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=128)]], Field(max_length=32)
    ] = Field(default_factory=list)
    listening: Literal["not_assessed", "passed", "needs_review"] = "not_assessed"
