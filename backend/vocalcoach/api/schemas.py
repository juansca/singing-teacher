"""Contratos de la API HTTP."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Optional

from pydantic import BaseModel, Field, StringConstraints

# Texto obligatorio: se recorta y recién después se valida (un rótulo de solo espacios no vale).
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Tiempos en segundos: finitos y dentro de un día.
Seconds = Annotated[float, Field(ge=0, le=86400, allow_inf_nan=False)]

from ..acoustics.schema import VocalAnalysis


class ProfileIO(BaseModel):
    name: str = ""
    goals: list[str] = Field(default_factory=list)
    teacher_indications: list[str] = Field(default_factory=list)
    preferences: dict[str, Any] = Field(default_factory=dict)


class FragmentIn(BaseModel):
    label: Label
    start_s: Seconds
    end_s: Seconds


class FragmentOut(BaseModel):
    label: str
    start_s: float
    end_s: float
    id: int
    song_id: int
    has_reference: bool
    reference_source: Optional[str] = None
    attempts_count: int = 0


class SongIn(BaseModel):
    title: Label
    youtube_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class SongOut(BaseModel):
    id: int
    title: str
    youtube_url: str
    video_id: str
    created_at: datetime
    fragments: list[FragmentOut]
    sessions_count: int
    last_practiced: Optional[datetime] = None


class RefNoteIO(BaseModel):
    start_s: float = Field(allow_inf_nan=False)
    end_s: float = Field(allow_inf_nan=False)
    midi: float = Field(allow_inf_nan=False)
    name: Optional[str] = None


class ReferenceOut(BaseModel):
    fragment_id: int
    source: str
    notes: list[RefNoteIO]


class ReferenceNotesIn(BaseModel):
    notes: list[RefNoteIO]


class ReferenceTextIn(BaseModel):
    text: str
    bpm: Optional[float] = Field(None, gt=20, lt=400, allow_inf_nan=False)
    offset_s: float = Field(0.0, allow_inf_nan=False)
    transpose: int = 0


class SessionIn(BaseModel):
    song_id: int
    goal: str = ""


class SessionOut(BaseModel):
    id: int
    song_id: int
    song_title: str
    goal: str
    notes: str
    started_at: datetime
    attempts_count: int


class AttemptOut(BaseModel):
    id: int
    session_id: int
    fragment_id: int
    fragment_label: str
    created_at: datetime
    playback_offset_s: Optional[float]
    has_audio: bool
    has_reference: bool
    quality: str
    summary: dict[str, Any]
    event_counts: dict[str, int]


class AttemptDetail(BaseModel):
    attempt: AttemptOut
    analysis: VocalAnalysis


class InterventionOut(BaseModel):
    id: int
    session_id: int
    fragment_id: int
    source_attempt_id: int
    skill_id: str
    catalog_id: str
    event_type: str
    where: str
    instruction: str
    target: dict[str, Any]
    status: str
    verdict: str
    result: dict[str, Any]
    evaluated_attempt_id: Optional[int]
    created_at: datetime


class MessageOut(BaseModel):
    id: int
    session_id: int
    role: str  # user | teacher | event
    content: str
    attempt_id: Optional[int]
    payload: dict[str, Any]
    created_at: datetime


class SessionDetail(BaseModel):
    session: SessionOut
    song: SongOut
    messages: list[MessageOut]
    attempts: list[AttemptOut]
    interventions: list[InterventionOut]


class MessageIn(BaseModel):
    """Mensaje del alumno (``text``) o pedido de feedback sobre un intento (``attempt_id``)."""

    text: str = Field("", max_length=4000)
    attempt_id: Optional[int] = None
    force: bool = Field(False, description="Pedir una devolución nueva aunque el intento ya tenga una")
    spoken: bool = Field(False, description="El alumno está conversando por voz: la respuesta se va a escuchar, así que debe ser breve")


class TeacherTurn(BaseModel):
    user_message: Optional[MessageOut] = None
    message: MessageOut
    interventions: list[InterventionOut]


class Health(BaseModel):
    status: str
    teacher_mode: str
    llm_model: Optional[str]
    engine: dict[str, Any]
    analysis_schema_version: str
    skills: list[str]
