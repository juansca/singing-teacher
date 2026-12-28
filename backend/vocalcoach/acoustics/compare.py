"""Comparación numérica entre intentos y evaluación objetiva de una intervención.

Todo acá es determinístico: el agente NO decide si hubo mejora, lo consulta.
Un cambio menor al ruido de medición de cada métrica se informa como "sin_cambio".
"""
from __future__ import annotations

from typing import Callable, Literal, Optional

import numpy as np
from pydantic import BaseModel, Field

from .events import RELIABLE_CONF
from .schema import NoteAnalysis, VocalAnalysis

Goal = Literal["toward_zero", "decrease", "increase"]
Verdict = Literal["mejoró", "sin_cambio", "empeoró", "no_medible"]


def _glide(n: NoteAnalysis) -> Optional[float]:
    return None if n.onset_cents is None or n.core_cents is None else n.onset_cents - n.core_cents


# métrica -> (cómo leerla de una nota, objetivo por defecto, ruido de medición, unidad)
NOTE_METRICS: dict[str, tuple[Callable[[NoteAnalysis], Optional[float]], Goal, float, str]] = {
    "core_cents": (lambda n: n.core_cents, "toward_zero", 8.0, "cents"),
    "end_cents": (lambda n: n.end_cents, "toward_zero", 8.0, "cents"),
    "drift_total_cents": (lambda n: n.drift_total_cents, "toward_zero", 8.0, "cents"),
    "onset_glide_cents": (_glide, "toward_zero", 12.0, "cents"),
    "stability_cents": (lambda n: n.stability_cents, "decrease", 5.0, "cents"),
    "fast_variation_cents": (lambda n: n.fast_variation_cents, "decrease", 6.0, "cents"),
    "onset_dev_s": (lambda n: n.timing.onset_dev_s if n.timing else None, "toward_zero", 0.04, "s"),
    "duration_s": (lambda n: n.duration_s, "increase", 0.1, "s"),
    "energy_end_drop_db": (lambda n: n.energy.end_drop_db if n.energy else None, "toward_zero", 3.0, "dB"),
}
SUMMARY_METRICS: dict[str, tuple[Goal, float, str]] = {
    "mean_abs_cents": ("decrease", 4.0, "cents"),
    "mean_signed_cents": ("toward_zero", 5.0, "cents"),
    "pct_within_25_cents": ("increase", 10.0, "%"),
    "ending_mean_drift_cents": ("toward_zero", 6.0, "cents"),
    "sustained_stability_cents": ("decrease", 4.0, "cents"),
    "onset_mean_cents": ("toward_zero", 8.0, "cents"),
    "onset_timing_std_s": ("decrease", 0.03, "s"),
}
PHRASE_METRICS: dict[str, tuple[Goal, float, str]] = {
    "mean_signed_cents": ("toward_zero", 6.0, "cents"),
    "mean_abs_cents": ("decrease", 5.0, "cents"),
}


class MetricChange(BaseModel):
    metric: str
    unit: str
    where: str = Field(description="'global', 'frase N' o la nota (p. ej. 'E4 (n4)')")
    before: Optional[float]
    after: Optional[float]
    change: Optional[float]
    threshold: float = Field(description="Cambio mínimo considerado real (ruido de medición)")
    verdict: Verdict


class Target(BaseModel):
    """Qué se va a medir para saber si una intervención funcionó."""

    metric: str
    scope: Literal["note", "phrase", "global"]
    ref_index: Optional[int] = Field(None, description="Nota de la referencia (si hay referencia)")
    note_index: Optional[int] = Field(None, description="Índice de la nota en el intento de origen (sin referencia)")
    phrase_index: Optional[int] = Field(None, description="Frase del intento de origen (solo para mostrar)")
    # Una frase se identifica por sus notas, no por su número: dónde respira el cantante cambia
    # el corte de las frases de una toma a otra.
    ref_indexes: Optional[list[int]] = Field(None, description="Notas de la referencia que forman la frase objetivo")
    note_indexes: Optional[list[int]] = Field(None, description="Índices de las notas de la frase en el intento de origen (sin referencia)")
    goal: Optional[Goal] = None
    min_change: Optional[float] = None


class NoteChange(BaseModel):
    label: str
    before_id: str
    after_id: str
    changes: list[MetricChange]


class AttemptComparison(BaseModel):
    before_id: str
    after_id: str
    comparable: bool
    note: str = ""
    summary: list[MetricChange] = Field(default_factory=list)
    notes: list[NoteChange] = Field(default_factory=list)
    events_resolved: list[str] = Field(default_factory=list)
    events_persisting: list[str] = Field(default_factory=list)
    events_new: list[str] = Field(default_factory=list)
    unmatched_before: list[str] = Field(default_factory=list)
    unmatched_after: list[str] = Field(default_factory=list)


class TargetEvaluation(BaseModel):
    verdict: Verdict
    target: Target
    result: Optional[MetricChange] = None
    reason: str
    side_effects: list[MetricChange] = Field(default_factory=list, description="Otras métricas que empeoraron")
    also_improved: list[MetricChange] = Field(default_factory=list)


def _verdict(before: Optional[float], after: Optional[float], goal: Goal, thr: float) -> tuple[Verdict, Optional[float]]:
    if before is None or after is None:
        return "no_medible", None
    if goal == "toward_zero":
        gain = abs(before) - abs(after)
    elif goal == "decrease":
        gain = before - after
    else:
        gain = after - before
    change = round(after - before, 3)
    if gain >= thr:
        return "mejoró", change
    if gain <= -thr:
        return "empeoró", change
    return "sin_cambio", change


def _label(n: NoteAnalysis) -> str:
    return f"{n.target_name or n.pitch_name or '?'} ({n.id})"


def same_reference(a: VocalAnalysis, b: VocalAnalysis) -> bool:
    """¿Las dos tomas se midieron contra la misma melodía de referencia?"""
    if not (a.reference.available and b.reference.available):
        return False
    sa, sb = a.reference.signature, b.reference.signature
    return sa is None or sb is None or sa == sb  # análisis viejos sin huella: se asume la misma


def match_notes(a: VocalAnalysis, b: VocalAnalysis) -> list[tuple[NoteAnalysis, NoteAnalysis]]:
    """Empareja las notas de dos intentos: por referencia o, sin ella, por alineación de alturas."""
    if same_reference(a, b):
        bb = {n.ref_index: n for n in b.notes}
        return [(n, bb[n.ref_index]) for n in a.notes if n.ref_index in bb]
    xa = [n for n in a.notes if n.pitch_midi is not None]
    xb = [n for n in b.notes if n.pitch_midi is not None]
    if not xa or not xb:
        return []
    off_a, off_b = xa[0].start_s, xb[0].start_s
    # Si la segunda toma se cantó en otro tono, se compara la melodía transportada.
    shift = round(float(np.median([n.pitch_midi for n in xb]) - np.median([n.pitch_midi for n in xa])))
    gap = 0.8

    def dist(na: NoteAnalysis, nb: NoteAnalysis) -> float:
        pitch = min(abs(na.pitch_midi + shift - nb.pitch_midi), 3.0) / 3.0
        time = min(abs((na.start_s - off_a) - (nb.start_s - off_b)), 1.0) * 0.5
        # Una nota larga no es la misma que una corta de igual altura (un arranque en falso).
        duration = 0.8 * min(abs(np.log2(max(nb.duration_s, 0.02) / max(na.duration_s, 0.02))), 1.5)
        return pitch + time + duration

    cost = np.zeros((len(xa) + 1, len(xb) + 1))
    cost[:, 0] = np.arange(len(xa) + 1) * gap
    cost[0, :] = np.arange(len(xb) + 1) * gap
    for i, na in enumerate(xa, 1):
        for j, nb in enumerate(xb, 1):
            cost[i, j] = min(cost[i - 1, j - 1] + dist(na, nb), cost[i - 1, j] + gap, cost[i, j - 1] + gap)
    pairs = []
    i, j = len(xa), len(xb)
    while i > 0 and j > 0:
        na, nb = xa[i - 1], xb[j - 1]
        if np.isclose(cost[i, j], cost[i - 1, j - 1] + dist(na, nb)):
            pairs.append((na, nb))
            i, j = i - 1, j - 1
        elif np.isclose(cost[i, j], cost[i - 1, j] + gap):
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def _usable(n: NoteAnalysis) -> bool:
    return n.core_cents is not None and n.confidence >= RELIABLE_CONF and abs(n.core_cents) < 150.0


def _phrase_metric(metric: str, notes: list[NoteAnalysis]) -> float:
    cents = np.array([n.core_cents for n in notes])
    return round(float(np.mean(np.abs(cents)) if metric == "mean_abs_cents" else np.mean(cents)), 1)


def _note_change(metric: str, na: NoteAnalysis, nb: NoteAnalysis, goal: Optional[Goal] = None, thr: Optional[float] = None) -> MetricChange:
    getter, default_goal, noise, unit = NOTE_METRICS[metric]
    before, after = getter(na), getter(nb)
    threshold = thr if thr is not None else noise
    with_vibrato = any(n.vibrato is not None and n.vibrato.present for n in (na, nb))
    if min(na.confidence, nb.confidence) < RELIABLE_CONF:
        verdict, change = "no_medible", None
    elif metric == "fast_variation_cents" and with_vibrato:
        # La variación rápida incluye el vibrato por definición: sumar vibrato no es "empeorar".
        verdict, change = "no_medible", None
    else:
        verdict, change = _verdict(before, after, goal or default_goal, threshold)
    return MetricChange(metric=metric, unit=unit, where=_label(na), before=before, after=after, change=change, threshold=threshold, verdict=verdict)


def _event_key(a: VocalAnalysis, pairs_index: dict[str, str], e) -> str:
    where = pairs_index.get(e.note_id, e.note_id) if e.note_id else e.phrase_id
    return f"{e.type}:{where}"


def compare_attempts(a: VocalAnalysis, b: VocalAnalysis) -> AttemptComparison:
    out = AttemptComparison(before_id=a.analysis_id, after_id=b.analysis_id, comparable=True)
    if a.reference.available != b.reference.available:
        out.note = "Un intento se midió contra la referencia y el otro no: los cents de afinación no son comparables entre sí; el resto sí."
    if a.reference.available and b.reference.available and not same_reference(a, b):
        out.note = "La melodía de referencia cambió entre estos intentos: las notas se emparejaron por altura y los cents de afinación pueden no ser comparables."
    pairs = match_notes(a, b)
    if not pairs:
        out.comparable = False
        out.note = "No se pudieron emparejar las notas de los dos intentos (¿se cantó otro fragmento?)."
        return out

    for metric, (goal, thr, unit) in SUMMARY_METRICS.items():
        before, after = getattr(a.summary, metric), getattr(b.summary, metric)
        verdict, change = _verdict(before, after, goal, thr)
        if verdict != "no_medible":
            out.summary.append(MetricChange(metric=metric, unit=unit, where="global", before=before, after=after, change=change, threshold=thr, verdict=verdict))

    for na, nb in pairs:
        changes = [_note_change(m, na, nb) for m in NOTE_METRICS]
        changes = [c for c in changes if c.verdict in ("mejoró", "empeoró")]
        if changes:
            out.notes.append(NoteChange(label=_label(na), before_id=na.id, after_id=nb.id, changes=changes))

    matched_a = {na.id for na, _ in pairs}
    matched_b = {nb.id for _, nb in pairs}
    out.unmatched_before = [_label(n) for n in a.notes if n.id not in matched_a]
    out.unmatched_after = [_label(n) for n in b.notes if n.id not in matched_b]

    a_to_b = {na.id: nb.id for na, nb in pairs}
    informative = {"vibrato", "low_confidence", "energy_decay"}
    keys_a = {_event_key(a, a_to_b, e): e for e in a.events if e.type not in informative}
    keys_b = {_event_key(b, {}, e): e for e in b.events if e.type not in informative}
    out.events_resolved = [keys_a[k].description for k in keys_a if k not in keys_b]
    out.events_persisting = [keys_b[k].description for k in keys_b if k in keys_a]
    out.events_new = [keys_b[k].description for k in keys_b if k not in keys_a]
    return out


def evaluate_target(target: Target, a: VocalAnalysis, b: VocalAnalysis) -> TargetEvaluation:
    """¿Cambió la métrica objetivo de la intervención entre el intento ``a`` y el ``b``?"""
    cmp = compare_attempts(a, b)
    result: Optional[MetricChange] = None
    reason = ""

    if target.scope == "note":
        if target.metric not in NOTE_METRICS:
            return TargetEvaluation(verdict="no_medible", target=target, reason=f"Métrica de nota desconocida: {target.metric}")
        pairs = match_notes(a, b)
        pair = None
        if target.ref_index is not None:
            pair = next(((na, nb) for na, nb in pairs if na.ref_index == target.ref_index), None)
        elif target.note_index is not None:
            pair = next(((na, nb) for na, nb in pairs if na.index == target.note_index), None)
        if pair is None:
            return TargetEvaluation(verdict="no_medible", target=target, reason="La nota objetivo no aparece en el nuevo intento.")
        ratio = pair[1].duration_s / max(pair[0].duration_s, 0.02)
        if not same_reference(a, b) and not 0.4 <= ratio <= 2.5:
            # Emparejada por altura con una nota de duración muy distinta: probablemente no sea la misma.
            return TargetEvaluation(verdict="no_medible", target=target, reason="No se pudo identificar con seguridad la nota objetivo en el nuevo intento.")
        result = _note_change(target.metric, pair[0], pair[1], target.goal, target.min_change)
        if result.verdict == "no_medible":
            if target.metric == "fast_variation_cents":
                reason = "Hay vibrato en la nota, así que la variación rápida no sirve para comparar."
            else:
                reason = "La medición de esa nota no es confiable en al menos uno de los intentos."
    elif target.scope == "phrase":
        if target.metric not in PHRASE_METRICS:
            return TargetEvaluation(verdict="no_medible", target=target, reason="Métrica de frase inválida.")
        goal, noise, unit = PHRASE_METRICS[target.metric]
        thr = target.min_change if target.min_change is not None else noise
        where = f"frase {target.phrase_index + 1}" if target.phrase_index is not None else "la frase"
        # La frase son sus notas: se miden las mismas notas en las dos tomas (dónde respira
        # el cantante cambia el corte de las frases, no qué notas eran).
        if target.ref_indexes is not None:
            wanted = [n for n in a.notes if n.ref_index in set(target.ref_indexes)]
        elif target.note_indexes is not None:
            wanted = [n for n in a.notes if n.index in set(target.note_indexes)]
        else:  # objetivo viejo, solo con número de frase: sus notas son las de esa frase en el intento de origen
            pa = next((p for p in a.phrases if p.index == target.phrase_index), None)
            if pa is None:
                return TargetEvaluation(verdict="no_medible", target=target, reason="La frase objetivo no existe en el intento de origen.")
            wanted = [n for n in a.notes if n.id in set(pa.note_ids)]
        partner = {na.id: nb for na, nb in match_notes(a, b)}
        both = [(n, partner[n.id]) for n in wanted if n.id in partner and _usable(n) and _usable(partner[n.id])]
        if len(both) < max(2, (len(wanted) + 1) // 2):
            return TargetEvaluation(verdict="no_medible", target=target, reason="No se pudieron medir suficientes notas de la frase en ambos intentos.")
        before, after = _phrase_metric(target.metric, [x for x, _ in both]), _phrase_metric(target.metric, [y for _, y in both])
        verdict, change = _verdict(before, after, target.goal or goal, thr)
        result = MetricChange(metric=target.metric, unit=unit, where=where, before=before, after=after, change=change, threshold=thr, verdict=verdict)
    else:
        if target.metric not in SUMMARY_METRICS:
            return TargetEvaluation(verdict="no_medible", target=target, reason=f"Métrica global desconocida: {target.metric}")
        goal, noise, unit = SUMMARY_METRICS[target.metric]
        thr = target.min_change if target.min_change is not None else noise
        before, after = getattr(a.summary, target.metric), getattr(b.summary, target.metric)
        verdict, change = _verdict(before, after, target.goal or goal, thr)
        result = MetricChange(metric=target.metric, unit=unit, where="global", before=before, after=after, change=change, threshold=thr, verdict=verdict)

    others = [c for c in cmp.summary] + [c for n in cmp.notes for c in n.changes]
    others = [c for c in others if not (c.metric == result.metric and c.where == result.where)]
    if not reason:
        if result.verdict == "no_medible":
            reason = "No hay datos suficientes para medir el objetivo en ambos intentos."
        else:
            reason = (
                f"{result.metric} en {result.where}: {result.before} → {result.after} {result.unit} "
                f"(umbral de cambio real: {result.threshold} {result.unit})."
            )
    return TargetEvaluation(
        verdict=result.verdict,
        target=target,
        result=result,
        reason=reason,
        side_effects=[c for c in others if c.verdict == "empeoró"][:6],
        also_improved=[c for c in others if c.verdict == "mejoró"][:6],
    )
