"""Modelo de habilidades del alumno a lo largo del tiempo.

Está desacoplado del diagnóstico: solo lee los resúmenes guardados de cada intento
y los resultados de las intervenciones. No interpreta audio ni decide correcciones.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..storage.db import Attempt, Intervention, PracticeSession, Song

# dimensión -> (métrica del resumen, usar valor absoluto, requiere referencia, etiqueta, unidad)
DIMENSIONS: dict[str, tuple[str, bool, bool, str, str]] = {
    "afinacion": ("mean_abs_cents", False, True, "Afinación (desvío medio)", "cents"),
    "finales": ("ending_mean_drift_cents", True, False, "Finales de notas largas (deriva)", "cents"),
    "estabilidad": ("sustained_stability_cents", False, False, "Estabilidad en notas largas", "cents"),
    "ataques": ("onset_mean_cents", True, False, "Ataques (distancia al centro de la nota)", "cents"),
    "ritmo": ("onset_timing_std_s", False, True, "Regularidad de las entradas", "s"),
}
MIN_CHANGE = {"cents": 4.0, "s": 0.02}
PROBLEM_EVENTS = ["pitch_deviation", "wrong_note", "end_drift", "instability", "phrase_tendency", "progressive_drift", "note_missing"]


def _trend(values: list[float], unit: str) -> str:
    """Compara la primera mitad de las sesiones con la segunda (en todas, menos es mejor)."""
    if len(values) < 2:
        return "datos insuficientes"
    half = len(values) // 2
    before, after = median(values[:half]), median(values[-half:])
    if before - after >= MIN_CHANGE[unit]:
        return "mejorando"
    if after - before >= MIN_CHANGE[unit]:
        return "empeorando"
    return "estable"


def compute_progress(db: Session, song_id: Optional[int] = None, lib: Any = None) -> dict[str, Any]:
    q = select(Attempt, PracticeSession, Song).join(PracticeSession, Attempt.session_id == PracticeSession.id).join(Song, PracticeSession.song_id == Song.id).order_by(Attempt.id)
    if song_id is not None:
        q = q.where(Song.id == song_id)
    rows = [r for r in db.execute(q).all() if r[0].quality != "baja" and r[0].summary]

    dims: dict[str, Any] = {}
    for key, (metric, absolute, needs_ref, label, unit) in DIMENSIONS.items():
        per_session: dict[int, list[float]] = defaultdict(list)
        meta: dict[int, tuple[str, str]] = {}
        for a, s, song in rows:
            v = a.summary.get(metric)
            if v is None or (needs_ref and not a.has_reference):
                continue
            per_session[s.id].append(abs(v) if absolute else v)
            meta[s.id] = (s.started_at.date().isoformat(), song.title)
        series = [
            {"session_id": sid, "date": meta[sid][0], "song": meta[sid][1], "value": round(median(vals), 3), "attempts": len(vals)}
            for sid, vals in sorted(per_session.items())
        ]
        dims[key] = {
            "label": label,
            "unit": unit,
            "lower_is_better": True,
            "series": series,
            "trend": _trend([p["value"] for p in series], unit),
            "sessions": len(series),
        }

    # dificultades recurrentes: en qué proporción de los intentos aparece cada evento, por canción
    by_song: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    totals: dict[str, int] = defaultdict(int)
    for a, _s, song in rows:
        totals[song.title] += 1
        for ev in PROBLEM_EVENTS:
            if a.event_counts.get(ev):
                by_song[song.title][ev] += 1
    recurring = []
    for ev in PROBLEM_EVENTS:
        songs = {t: round(by_song[t][ev] / totals[t], 2) for t in totals if by_song[t].get(ev)}
        n = sum(by_song[t].get(ev, 0) for t in totals)
        if not n:
            continue
        frequent_in = [t for t, f in songs.items() if f >= 0.4]
        scope = "sin patrón claro"
        if len(totals) >= 2 and len(frequent_in) >= 2:
            scope = "general (aparece en varias canciones)"
        elif len(totals) >= 2 and len(frequent_in) == 1:
            scope = f"específica de '{frequent_in[0]}'"
        elif len(totals) == 1:
            scope = "solo hay datos de una canción"
        recurring.append({"event": ev, "attempts_with_event": n, "share_of_attempts": round(n / max(1, len(rows)), 2), "by_song": songs, "scope": scope})
    recurring.sort(key=lambda r: -r["share_of_attempts"])

    iq = select(Intervention).where(Intervention.status == "evaluated")
    if song_id is not None:
        iq = iq.join(PracticeSession, Intervention.session_id == PracticeSession.id).where(PracticeSession.song_id == song_id)
    eff: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for iv in db.execute(iq).scalars():
        eff[iv.catalog_id][iv.verdict] += 1
        eff[iv.catalog_id]["total"] += 1
    interventions = [
        {
            "intervention_id": k,
            # título del catálogo; si la intervención ya no existe en el catálogo, queda el id
            "title": lib.interventions[k].title if lib is not None and k in lib.interventions else k,
            "times": v["total"],
            "improved": v.get("mejoró", 0),
            "unchanged": v.get("sin_cambio", 0),
            "worsened": v.get("empeoró", 0),
        }
        for k, v in sorted(eff.items(), key=lambda kv: -kv[1].get("mejoró", 0))
    ]
    return {
        "attempts_considered": len(rows),
        "sessions": len({s.id for _a, s, _ in rows}),
        "dimensions": dims,
        "recurring_difficulties": recurring,
        "interventions": interventions,
        "note": "Tendencias calculadas sobre medianas por sesión; con pocas sesiones son orientativas.",
    }
