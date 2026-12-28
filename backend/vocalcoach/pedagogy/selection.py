"""Ordenamiento determinístico de intervenciones candidatas según el historial.

Implementa las reglas de la skill ``intervention-selection``: empezar por lo más
simple no probado, seguir los ``follow_ups`` del catálogo según el último veredicto
y no insistir con lo que ya no funcionó.
"""
from __future__ import annotations

from typing import Any, Optional, Protocol

from ..acoustics.compare import Target
from ..acoustics.schema import Event, VocalAnalysis
from .library import Intervention, Library

FOLLOW_UP_KEY = {"mejoró": "improved", "sin_cambio": "unchanged", "empeoró": "worsened"}


class PastIntervention(Protocol):
    catalog_id: str
    event_type: str
    where: str
    status: str
    verdict: str


def where_key(analysis: VocalAnalysis, event: Event) -> tuple[str, str]:
    """Clave estable entre intentos y etiqueta para el alumno de dónde ocurre un evento."""
    if event.note_id:
        n = analysis.note(event.note_id)
        if n is not None:
            key = f"ref:{n.ref_index}" if n.ref_index is not None else f"note:{n.index}"
            return key, f"la nota marcada ({n.target_name or n.pitch_name})"
    p = next((p for p in analysis.phrases if p.id == event.phrase_id), None)
    return (f"phrase:{p.index}" if p else "global"), "la frase marcada"


def build_target(iv: Intervention, analysis: VocalAnalysis, event: Event) -> Optional[Target]:
    """Liga el objetivo genérico del catálogo a la nota o frase concreta del evento."""
    t = iv.target.model_copy()
    if t.scope == "note":
        n = analysis.note(event.note_id) if event.note_id else None
        if n is None:
            return None
        t.ref_index, t.note_index = (n.ref_index, None) if n.ref_index is not None else (None, n.index)
    elif t.scope == "phrase":
        p = next((p for p in analysis.phrases if p.id == event.phrase_id), None)
        if p is None:
            return None
        t.phrase_index = p.index
        notes = [analysis.note(i) for i in p.note_ids]
        if all(n is not None and n.ref_index is not None for n in notes):
            t.ref_indexes = [n.ref_index for n in notes]
        else:
            t.note_indexes = [n.index for n in notes if n is not None]
    return t


def rank_candidates(lib: Library, analysis: VocalAnalysis, event: Event, history: list[PastIntervention]) -> list[dict[str, Any]]:
    key, label = where_key(analysis, event)
    past = [h for h in history if h.where == key and h.event_type == event.type and h.status == "evaluated"]
    verdicts: dict[str, list[str]] = {}
    for h in past:
        verdicts.setdefault(h.catalog_id, []).append(h.verdict)

    preferred: list[str] = []
    last_note = ""
    if past:
        last = past[-1]
        iv_last = lib.interventions.get(last.catalog_id)
        follow = (iv_last.follow_ups if iv_last else {}).get(FOLLOW_UP_KEY.get(last.verdict, ""), [])
        if last.verdict in ("mejoró", "no_medible"):
            preferred = follow or [last.catalog_id]
            last_note = "confirmar la mejora repitiendo" if last.verdict == "mejoró" else "repetir porque no se pudo medir"
        else:
            preferred = follow
            last_note = f"la anterior ('{last.catalog_id}') dio {last.verdict}"

    out = []
    for order, iv in enumerate(lib.interventions_for(event.type, event.direction)):
        v = verdicts.get(iv.id, [])
        excluded = v.count("sin_cambio") >= 2 or "empeoró" in v
        if excluded:
            rank, reason = 9.0, "descartada: ya se probó en este lugar sin resultado" if "empeoró" not in v else "descartada: empeoró el resultado"
        elif iv.id in preferred:
            rank, reason = 0.0 + 0.01 * preferred.index(iv.id), f"sugerida por el resultado anterior ({last_note})"
        elif not v:
            rank, reason = 1.0 + 0.2 * iv.difficulty + 0.01 * order, "todavía no se probó en este lugar"
        elif "mejoró" in v:
            rank, reason = 0.6, "ya dio resultado acá"
        else:
            rank, reason = 3.0, "se probó una vez sin cambio"
        if build_target(iv, analysis, event) is None:
            continue
        out.append(
            {
                "intervention_id": iv.id,
                "skill_id": iv.skill_id,
                "title": iv.title,
                "instruction": iv.instruction.format(where=label),
                "rationale": iv.rationale,
                "principle_refs": iv.principle_refs,
                "cautions": iv.cautions,
                "requires_intent_check": iv.requires_intent_check,
                "difficulty": iv.difficulty,
                "measures": f"{iv.target.metric} ({iv.target.scope})",
                "past_results_here": v,
                "excluded": excluded,
                "why_ranked_here": reason,
                "_rank": rank,
            }
        )
    out.sort(key=lambda c: c["_rank"])
    for c in out:
        del c["_rank"]
    return out
