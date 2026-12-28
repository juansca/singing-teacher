"""Alineación de una toma con la melodía de referencia.

Supuesto del MVP: el usuario canta junto con la reproducción, así que la toma y la
referencia comparten línea de tiempo salvo una latencia global (audio + sistema)
que se estima acá. No se usa DTW: deformar el tiempo escondería los errores de ritmo.

La alineación informa qué tan bien encajó (``fit_error``, ``homogeneity``): si la toma
no se parece a la referencia (se entró muy tarde, otra melodía, otra tonalidad), las
desviaciones medidas contra ella no son confiables y el resto del sistema lo sabe.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .features import Frames
from .notes import Seg

SEARCH_MIN_S, SEARCH_MAX_S, SEARCH_STEP_S = -0.5, 1.0, 0.02
NON_OCTAVE_PENALTY = 0.3  # semitonos de error equivalentes: cantar con la pista suele ser al unísono u octavas
# El encaje es dudoso cuando hay mucho error Y las ventanas de las notas contienen dos alturas
# (señal de desfase temporal). Notas equivocadas pero sostenidas no lo vuelven dudoso.
MAX_FIT_ERROR = 0.5  # semitonos, descontado el desvío sistemático
MIN_HOMOGENEITY = 0.75  # fracción típica de frames de cada ventana que están en una sola altura


@dataclass
class RefNote:
    start_s: float  # en tiempo de la toma (el llamador ya convirtió desde tiempo de canción)
    end_s: float
    midi: float


@dataclass
class Alignment:
    segs: list[Seg]
    time_offset_s: float
    transposition: int
    onset_dev: list[Optional[float]]
    outside: list[bool]  # notas de la referencia que caen (casi) enteras fuera de lo grabado
    partial: list[bool]  # notas cortadas por el inicio o el final de la grabación
    cost: float
    fit_error: float  # error medio (semitonos, saturado en 2) respecto de la nota, sin el desvío sistemático
    homogeneity: float  # mediana, entre notas, de la fracción de frames de su ventana en una sola altura
    at_search_limit: bool  # la mejor latencia quedó en el borde del rango buscado

    @property
    def reliable(self) -> bool:
        if self.at_search_limit and self.fit_error >= 0.3:
            return False
        # Un transporte que no es de octava solo es creíble si todo lo demás encaja: una melodía
        # por grados conjuntos corrida una nota también "encaja" a una tercera de distancia.
        if self.transposition % 12 and (self.fit_error >= 0.3 or any(self.outside) or self.at_search_limit):
            return False
        return not (self.fit_error >= MAX_FIT_ERROR and self.homogeneity < MIN_HOMOGENEITY)


def reference_signature(ref: list[RefNote]) -> str:
    """Identifica una melodía de referencia sin importar dónde quedó ubicada en la toma."""
    if not ref:
        return ""
    t0 = ref[0].start_s
    key = ";".join(f"{r.start_s - t0:.3f},{r.end_s - t0:.3f},{r.midi:.2f}" for r in ref)
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def _ref_at(ref: list[RefNote], tq: np.ndarray) -> np.ndarray:
    starts = np.array([r.start_s for r in ref])
    ends = np.array([r.end_s for r in ref])
    pitches = np.array([r.midi for r in ref])
    i = np.clip(np.searchsorted(starts, tq, side="right") - 1, 0, len(ref) - 1)
    inside = (tq >= starts[i]) & (tq < ends[i])
    return np.where(inside, pitches[i], np.nan)


def align_reference(fr: Frames, midi: np.ndarray, ref: list[RefNote], sung_onsets: list[float]) -> Alignment:
    voiced = ~np.isnan(midi)
    t_v, m_v = fr.t[voiced], midi[voiced]

    best = (np.inf, 0.0, 0, 2.0)
    for delta in np.arange(SEARCH_MIN_S, SEARCH_MAX_S + 1e-9, SEARCH_STEP_S):
        d = m_v - _ref_at(ref, t_v - delta)
        ok = ~np.isnan(d)
        if ok.sum() < 5:
            continue
        d = d[ok]
        med = float(np.median(d))
        octave = 12 * round(med / 12)
        # Cantar con la pista suele ser en el mismo tono u octavas; otro transporte solo se
        # acepta si la diferencia es claramente mayor a un semitono y encaja mucho mejor.
        candidates = {octave} if abs(med - octave) <= 1.2 else {octave, round(med)}
        for k in candidates:
            err = float(np.mean(np.minimum(np.abs(d - k), 2.0)))
            cost = err + (NON_OCTAVE_PENALTY if k % 12 else 0.0)
            cost += 1.0 * (1.0 - ok.sum() / max(1, len(ok))) + 0.05 * abs(delta - 0.1)
            if cost < best[0]:
                resid = d - k
                unbiased = float(np.mean(np.minimum(np.abs(resid - np.median(resid)), 2.0)))
                best = (cost, float(delta), int(k), unbiased)
    cost, delta, k, err = best

    n_frames = len(fr.t)
    segs: list[Seg] = []
    onset_dev: list[Optional[float]] = []
    outside: list[bool] = []
    partial: list[bool] = []
    homogeneity: list[float] = []
    onsets = np.array(sung_onsets) if sung_onsets else np.array([])
    for i, r in enumerate(ref):
        lo, hi = r.start_s + delta, r.end_s + delta
        prev_end = ref[i - 1].end_s + delta if i else -np.inf
        next_start = ref[i + 1].start_s + delta if i + 1 < len(ref) else np.inf
        lo_ext = max(lo - 0.12, (prev_end + lo) / 2.0)
        hi_ext = min(hi + 0.12, (hi + next_start) / 2.0)
        i0 = int(min(n_frames - 1, np.searchsorted(fr.t, lo_ext)))
        i1 = int(min(n_frames, max(i0 + 1, np.searchsorted(fr.t, hi_ext))))
        # Una nota cuya ventana queda (casi toda) antes del inicio o después del final de
        # la grabación no pudo cantarse en esta toma: no es una nota faltante.
        recorded = max(0.0, min(hi, fr.duration_s) - max(lo, 0.0))
        outside.append(recorded < 0.5 * (hi - lo))
        partial.append(recorded < (hi - lo) - 0.05)
        own = midi[int(np.searchsorted(fr.t, lo)) : int(np.searchsorted(fr.t, hi))]
        own = own[~np.isnan(own)]
        if own.size >= 4:
            homogeneity.append(float(np.mean(np.abs(own - np.median(own)) < 0.6)))
        segs.append(
            Seg(
                i0,
                i1,
                ref_index=i,
                target=r.midi + k,
                prev_target=ref[i - 1].midi + k if i else None,
                next_target=ref[i + 1].midi + k if i + 1 < len(ref) else None,
            )
        )

        dev = None
        if onsets.size and not outside[-1]:
            j = int(np.argmin(np.abs(onsets - lo)))
            tol = min(0.35, 0.5 * (r.end_s - r.start_s), 0.5 * (lo - prev_end + (ref[i - 1].end_s - ref[i - 1].start_s)) if i else 0.35)
            if abs(onsets[j] - lo) <= max(tol, 0.08):
                dev = float(onsets[j] - lo)
        onset_dev.append(dev)
    return Alignment(
        segs=segs, time_offset_s=delta, transposition=k, onset_dev=onset_dev, outside=outside, partial=partial,
        cost=cost, fit_error=err, homogeneity=float(np.median(homogeneity)) if homogeneity else 1.0,
        at_search_limit=delta <= SEARCH_MIN_S + SEARCH_STEP_S / 2 or delta >= SEARCH_MAX_S - SEARCH_STEP_S / 2,
    )
