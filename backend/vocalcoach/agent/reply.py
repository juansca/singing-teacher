"""Respuesta estructurada del profesor y control de que esté respaldada por datos."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from ..acoustics.schema import VocalAnalysis


class Highlight(BaseModel):
    attempt_id: int
    start_s: float
    end_s: float
    label: str


class Observation(BaseModel):
    source: str = Field(description="Id del evento (e3) o nota (n4) que la respalda; 'comparison', 'evaluation', 'summary' o 'history' si viene de otra herramienta")
    attempt_id: int
    statement: str


class Hypothesis(BaseModel):
    statement: str
    alternatives: list[str]


class NextStep(BaseModel):
    type: Literal["repeat", "modified", "advance", "rerecord", "talk", "none"]
    instruction: str
    will_measure: str


class TeacherReply(BaseModel):
    message: str = Field(description="Lo que se le dice al alumno: natural, breve, en segunda persona")
    highlights: list[Highlight]
    observations: list[Observation]
    hypotheses: list[Hypothesis]
    principle: str
    next_step: NextStep
    skills_used: list[str]


def reply_schema() -> dict[str, Any]:
    """JSON Schema de TeacherReply para salida estructurada (sin $ref y con additionalProperties: false)."""

    def obj(props: dict[str, Any]) -> dict[str, Any]:
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    s = {"type": "string"}
    return obj(
        {
            "message": s,
            "highlights": {"type": "array", "items": obj({"attempt_id": {"type": "integer"}, "start_s": {"type": "number"}, "end_s": {"type": "number"}, "label": s})},
            "observations": {"type": "array", "items": obj({"source": s, "attempt_id": {"type": "integer"}, "statement": s})},
            "hypotheses": {"type": "array", "items": obj({"statement": s, "alternatives": {"type": "array", "items": s}})},
            "principle": s,
            "next_step": obj({"type": {"type": "string", "enum": ["repeat", "modified", "advance", "rerecord", "talk", "none"]}, "instruction": s, "will_measure": s}),
            "skills_used": {"type": "array", "items": s},
        }
    )


NON_ATTEMPT_SOURCES = {"comparison", "evaluation", "summary", "history", "profile"}


def check_grounding(reply: TeacherReply, analyses: dict[int, VocalAnalysis]) -> list[str]:
    """Verifica que cada observación apunte a un dato existente. Devuelve advertencias.

    Las observaciones sin respaldo se eliminan de la respuesta (quedan en el log);
    los resaltados fuera de rango también.
    """
    warnings: list[str] = []
    kept_obs = []
    for o in reply.observations:
        if o.source in NON_ATTEMPT_SOURCES:
            kept_obs.append(o)
            continue
        a = analyses.get(o.attempt_id)
        ids = ({e.id for e in a.events} | {n.id for n in a.notes} | {p.id for p in a.phrases}) if a else set()
        if o.source in ids:
            kept_obs.append(o)
        else:
            warnings.append(f"Observación sin respaldo (fuente '{o.source}' no existe en el intento {o.attempt_id}): {o.statement}")
    reply.observations = kept_obs
    kept_hl = []
    for h in reply.highlights:
        a = analyses.get(h.attempt_id)
        if a and 0 <= h.start_s < h.end_s <= a.summary.duration_s + 0.5:
            kept_hl.append(h)
        else:
            warnings.append(f"Resaltado inválido descartado: intento {h.attempt_id}, {h.start_s}-{h.end_s} s")
    reply.highlights = kept_hl
    if reply.next_step.type in ("repeat", "modified") and not reply.observations:
        warnings.append("Se propone una corrección sin observaciones que la respalden.")
    return warnings
