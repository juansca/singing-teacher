"""Segmentación en notas y características derivadas por nota."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from .features import FMAX, FMIN, FPS, Frames, hz_to_midi, midi_to_name
from .schema import NoteBrightness, NoteEnergy, Vibrato

SMOOTH_WIN = 17  # ~190 ms: aplana el vibrato para segmentar y medir deriva
SPLIT_SEMITONES = 0.55  # cambio sostenido que separa dos notas
F0_WINDOW_S = 0.086  # ventana efectiva del estimador de F0 (calibrada con vibratos sintéticos)
LEGATO_GAP_FRAMES = 12  # ~140 ms: hueco sin voz entre dos notas ligadas (el estimador pierde F0 en el salto)
NEIGHBOUR_CENTS = 35.0  # un frame a menos de esto del objetivo de la nota vecina pertenece a la vecina
SPLIT_FRAMES = 6  # ~70 ms
MIN_NOTE_FRAMES = 8  # ~90 ms
MAX_GAP_FRAMES = 4  # huecos sin voz de hasta ~45 ms se interpolan
EDGE_FRAMES = 3  # ~35 ms: media ventana efectiva del estimador de F0
SUSTAINED_S = 0.6


@dataclass
class Seg:
    i0: int
    i1: int  # exclusivo
    ref_index: Optional[int] = None
    target: Optional[float] = None
    prev_target: Optional[float] = None  # objetivo de las notas vecinas de la referencia
    next_target: Optional[float] = None


def fill_short_gaps(midi: np.ndarray, max_gap: int = MAX_GAP_FRAMES) -> np.ndarray:
    out = midi.copy()
    nan = np.isnan(out)
    i, n = 0, len(out)
    while i < n:
        if nan[i]:
            j = i
            while j < n and nan[j]:
                j += 1
            if 0 < i and j < n and j - i <= max_gap and abs(out[j] - out[i - 1]) < 1.0:
                out[i:j] = np.linspace(out[i - 1], out[j], j - i + 2)[1:-1]
            i = j
        else:
            i += 1
    return out


def bridge_legato_gaps(midi: np.ndarray, rms_db: np.ndarray, max_gap: int = LEGATO_GAP_FRAMES) -> np.ndarray:
    """Une dos notas ligadas separadas por un hueco corto sin F0.

    En un salto ligado el estimador pierde la altura durante algunos frames aunque la
    voz no se corta. Si el nivel no cae en el hueco, no es un silencio: se reparte entre
    las dos notas para que el cambio quede en el medio y no se mida la entrada tarde.
    """
    out = midi.copy()
    runs = _runs(~np.isnan(midi))
    for (_, a), (b, _) in zip(runs[:-1], runs[1:]):
        if b - a > max_gap or rms_db[a:b].min() < min(rms_db[a - 1], rms_db[b]) - 12.0:
            continue
        mid = a + (b - a) // 2
        out[a:mid] = out[a - 1]
        out[mid:b] = out[b]
    return out


def erode_voiced_edges(midi: np.ndarray, frames: int = EDGE_FRAMES) -> np.ndarray:
    """Quita los frames de borde de cada tramo con voz (bordes que dan a un silencio).

    La ventana de análisis hace que la voz se detecte ~35 ms antes de que empiece y
    después de que termine; esos frames además mezclan voz y silencio.
    """
    out = midi.copy()
    for a, b in _runs(~np.isnan(midi)):
        if b - a > 2 * frames + MIN_NOTE_FRAMES // 2:
            out[a : a + frames] = np.nan
            out[b - frames : b] = np.nan
    return out


def smooth(x: np.ndarray, win: int) -> np.ndarray:
    win = max(1, min(win, len(x)))
    if win % 2 == 0:
        win -= 1
    if win <= 1:
        return x.copy()
    pad = win // 2
    xp = np.pad(x, pad, mode="edge")
    return np.convolve(xp, np.ones(win) / win, mode="valid")


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    idx = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(int), [0]))))
    return list(zip(idx[::2], idx[1::2]))


def segment_notes(midi: np.ndarray) -> list[Seg]:
    """Notas a partir del contorno de F0 (sin referencia).

    Una nota termina cuando hay silencio o cuando la altura suavizada se aleja de
    forma sostenida de la mediana de la nota. El suavizado evita partir notas con vibrato.
    """
    segs: list[Seg] = []
    for a, b in _runs(~np.isnan(midi)):
        if b - a < MIN_NOTE_FRAMES:
            continue
        raw = midi[a:b]
        sm = smooth(raw, SMOOTH_WIN)
        pieces: list[tuple[int, int]] = []
        start, count = 0, 0
        for i in range(len(sm)):
            level = np.median(sm[start:i]) if i - start >= 3 else sm[start]
            count = count + 1 if abs(sm[i] - level) > SPLIT_SEMITONES else 0
            if count >= SPLIT_FRAMES:
                boundary = _refine_boundary(raw, i - SPLIT_FRAMES + 1, level)
                boundary = max(start + 1, min(boundary, len(sm) - 1))
                pieces.append((start, boundary))
                start, count = boundary, 0
        pieces.append((start, len(sm)))
        segs.extend(_merge_short(raw, _split_plateaus(raw, pieces), a))
    return segs


def _split_plateaus(raw: np.ndarray, pieces: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Separa una nota vecina breve que el suavizado dejó adentro de otra.

    El suavizado (pensado para no partir el vibrato) no ve una nota de menos de ~0,2 s a
    un semitono. En el contorno sin suavizar sí se ve como una meseta sostenida lejos de
    la mediana del tramo; un vibrato no se queda tanto tiempo tan lejos.
    """
    out: list[tuple[int, int]] = []
    for s, e in pieces:
        if e - s < 2 * MIN_NOTE_FRAMES:
            out.append((s, e))
            continue
        x = raw[s:e]
        med = np.array([np.median(x[max(0, i - 2) : i + 3]) for i in range(len(x))])
        cuts = [0]
        dev = med - np.median(x)
        # Si la altura va y viene hacia los dos lados de la mediana es una oscilación amplia
        # (vibrato), no una nota vecina: no se parte.
        ups = [r for r in _runs(dev > 0.3) if r[1] - r[0] >= 3]
        downs = [r for r in _runs(dev < -0.3) if r[1] - r[0] >= 3]
        if ups and downs and len(ups) + len(downs) >= 3:
            out.append((s, e))
            continue
        # Nivel de la nota principal: la altura más frecuente (la mediana queda a mitad de
        # camino cuando la vecina ocupa un tercio del tramo).
        values, counts = np.unique(np.round(med * 4) / 4, return_counts=True)
        main = float(values[np.argmax(counts)])
        for ra, rb in _runs(np.abs(med - main) > 0.6):
            if rb - ra >= MIN_NOTE_FRAMES:
                cuts += [ra, rb]
        cuts.append(len(x))
        cuts = sorted(set(cuts))
        out.extend((s + c0, s + c1) for c0, c1 in zip(cuts[:-1], cuts[1:]))
    return out


def _refine_boundary(raw: np.ndarray, b: int, old_level: float) -> int:
    """Ubica el cambio de nota en el contorno sin suavizar (cruce del punto medio)."""
    hi = min(len(raw), b + 22)
    if hi - (b + 8) < 3:
        return b
    new_level = float(np.median(raw[b + 8 : hi]))
    mid = (old_level + new_level) / 2.0
    side = np.sign(new_level - old_level)
    for i in range(max(1, b - 10), min(len(raw) - 1, b + 10)):
        if (raw[i] - mid) * side > 0 and (raw[i + 1] - mid) * side > 0:
            return i
    return b


def _merge_short(raw: np.ndarray, pieces: list[tuple[int, int]], offset: int) -> list[Seg]:
    """Tramos muy cortos: se unen a un vecino de la misma altura o se descartan (transiciones)."""
    out: list[tuple[int, int]] = []
    for s, e in pieces:
        if e - s >= MIN_NOTE_FRAMES:
            if out and out[-1][1] == s and abs(np.median(raw[out[-1][0] : out[-1][1]]) - np.median(raw[s:e])) < 0.5:
                out[-1] = (out[-1][0], e)
            else:
                out.append((s, e))
        elif out and out[-1][1] == s and abs(np.median(raw[s:e]) - np.median(raw[out[-1][0] : out[-1][1]])) < SPLIT_SEMITONES:
            out[-1] = (out[-1][0], e)
    return [Seg(offset + s, offset + e) for s, e in out]


def detect_vibrato(c: np.ndarray) -> Vibrato:
    """Oscilación periódica de 4–8,5 Hz en el contorno (en cents) de una nota."""
    skip = int(0.1 * FPS)
    x = c[skip:]
    n = len(x)
    if n < int(0.45 * FPS):
        return Vibrato(present=False)
    tt = np.arange(n)
    x = x - np.polyval(np.polyfit(tt, x, 2), tt)
    spec = np.abs(np.fft.rfft(x * np.hanning(n), 4096)) ** 2
    f = np.fft.rfftfreq(4096, 1.0 / FPS)
    band = (f >= 4.0) & (f <= 8.5)
    rate = float(f[band][np.argmax(spec[band])])
    half = max(1.0, 2.0 * FPS / n)
    peak = spec[(f >= rate - half) & (f <= rate + half)].sum()
    total = spec[(f > 0.3) & (f <= 20.0)].sum() + 1e-12
    regularity = float(min(1.0, peak / total))
    # Estimación gruesa para decidir si hay vibrato; la extensión informada se calcula aparte.
    extent = float(np.sqrt(2.0) * np.std(x) * np.sqrt(regularity) / max(0.3, np.sinc(rate * F0_WINDOW_S)))
    cycles = n / FPS * rate
    present = extent >= 15.0 and regularity >= 0.55 and cycles >= 3.0
    if present:
        extent = _vibrato_extent(x, rate)
    return Vibrato(
        present=present,
        rate_hz=round(rate, 2) if present else None,
        extent_cents=round(extent, 1) if present else None,
        regularity=round(regularity, 2),
    )


def _vibrato_extent(x: np.ndarray, rate: float) -> float:
    """Semi-amplitud del vibrato, compensando lo que el estimador de F0 le quita.

    Se usa el semi-rango entre percentiles (robusto a que el contorno salga "cuadrado"
    con vibratos anchos). El estimador promedia F0 dentro de su ventana y atenúa la
    oscilación según su frecuencia (factor sinc); con vibratos anchos y rápidos atenúa
    menos, y eso se corrige con un factor empírico. Calibrado con vibratos sintéticos.
    """
    half = float(np.percentile(x, 95) - np.percentile(x, 5)) / 2.0
    linear = half / max(0.3, float(np.sinc(rate * F0_WINDOW_S)))
    extent = linear
    for _ in range(4):
        extent = linear / (1.0 + 0.0011 * max(0.0, extent * rate - 380.0))
    return extent


def _interp_nan(x: np.ndarray) -> np.ndarray:
    nan = np.isnan(x)
    if not nan.any():
        return x
    idx = np.arange(len(x))
    out = x.copy()
    out[nan] = np.interp(idx[nan], idx[~nan], x[~nan])
    return out


def _slope(y: np.ndarray) -> float:
    if len(y) < 3:
        return 0.0
    return float(np.polyfit(np.arange(len(y)) / FPS, y, 1)[0])


def _r(v: Optional[float], nd: int = 1) -> Optional[float]:
    return None if v is None or not np.isfinite(v) else round(float(v), nd)


def measure_note(fr: Frames, midi: np.ndarray, seg: Seg) -> dict:
    """Características derivadas de una nota. Devuelve campos de ``NoteAnalysis``."""
    window = midi[seg.i0 : seg.i1]
    valid = ~np.isnan(window)
    total = max(1, seg.i1 - seg.i0)
    coverage = float(valid.sum() / total)
    basis = "reference" if seg.target is not None else "nearest_semitone"
    out: dict = {
        "start_s": float(fr.t[seg.i0]),
        "end_s": float(fr.t[min(seg.i1, len(fr.t) - 1)]),
        "ref_index": seg.ref_index,
        "target_midi": seg.target,
        "target_name": midi_to_name(seg.target) if seg.target is not None else None,
        "deviation_basis": basis,
        "voiced_coverage": round(coverage, 2),
        "confidence": 0.0,
        "flags": [],
    }
    out["duration_s"] = round(out["end_s"] - out["start_s"], 3)
    if valid.sum() < 4:
        out["flags"].append("sin_voz")
        return out

    idx = np.flatnonzero(valid)
    a, b = int(idx[0]), int(idx[-1]) + 1
    # En legato, los bordes de la ventana pueden traer frames de la nota vecina:
    # se recortan para no medirlos como ataque o final de esta nota.
    own = float(np.nanmedian(window))
    far = np.abs(window - own) > 1.2
    if seg.i0 + a > 0 and not np.isnan(midi[seg.i0 + a - 1]):
        while b - a > 4 and (far[a] or np.isnan(window[a])):
            a += 1
    if seg.i0 + b < len(midi) and not np.isnan(midi[seg.i0 + b]):
        while b - a > 4 and (far[b - 1] or np.isnan(window[b - 1])):
            b -= 1
    if seg.target is not None:
        # Con referencia se sabe qué nota hay al lado: los frames del borde que están
        # sobre la altura de la vecina (p. ej. a un semitono) son un cambio de nota
        # adelantado o atrasado, no un final caído ni un ataque deslizado de esta nota.
        def on_neighbour(v: float, nb: Optional[float]) -> bool:
            if np.isnan(v):
                return True
            return nb is not None and abs(v - nb) * 100 < NEIGHBOUR_CENTS and abs(v - nb) < abs(v - seg.target)

        budget = (b - a) // 2
        while b - a > 4 and budget > 0 and seg.prev_target is not None and on_neighbour(window[a], seg.prev_target):
            a, budget = a + 1, budget - 1
        budget = (b - a) // 2
        while b - a > 4 and budget > 0 and seg.next_target is not None and on_neighbour(window[b - 1], seg.next_target):
            b, budget = b - 1, budget - 1
    out["start_s"] = float(fr.t[seg.i0 + a])
    out["end_s"] = float(fr.t[min(seg.i0 + b, len(fr.t) - 1)])
    out["duration_s"] = round(out["end_s"] - out["start_s"], 3)
    med = float(np.nanmedian(window[a:b]))
    target = seg.target if seg.target is not None else float(round(med))
    c = _interp_nan((window[a:b] - target) * 100.0)
    n = len(c)
    dur = n / FPS

    vib = detect_vibrato(c)
    period = int(round(FPS / vib.rate_hz)) if vib.present and vib.rate_hz else 0
    sm = smooth(c, period if period else SMOOTH_WIN)

    def level(x: np.ndarray) -> float:
        """Altura representativa: mediana o, con vibrato, el centro de la oscilación ajustada."""
        if period and len(x) >= period:
            w = 2 * np.pi * vib.rate_hz * np.arange(len(x)) / FPS
            basis_fn = np.column_stack([np.ones(len(x)), np.sin(w), np.cos(w)])
            return float(np.linalg.lstsq(basis_fn, x, rcond=None)[0][0])
        return float(np.median(x))

    na = min(int(0.15 * FPS), n // 4) if n >= 12 else 0
    # Tramo final: corto para captar una caída rápida; con vibrato, al menos un ciclo.
    nr = (min(max(int(0.25 * FPS), period), n // 3) if period else min(int(0.15 * FPS), n // 4)) if n >= 12 else 0
    core = c[na : n - nr] if n - nr > na else c
    core_cents = level(core)
    if seg.target is None:
        # Sin referencia el objetivo es el semitono más cercano AL CENTRO de la nota, así
        # la desviación nunca supera 50 cents aunque el tramo incluya un adorno breve.
        shift = float(round(core_cents / 100.0))
        if shift:
            target, c, sm, core, core_cents = target + shift, c - 100.0 * shift, sm - 100.0 * shift, core - 100.0 * shift, core_cents - 100.0 * shift
    centre = target + core_cents / 100.0
    out.update(
        pitch_midi=round(centre, 3),
        pitch_hz=round(440.0 * 2 ** ((centre - 69) / 12), 2),
        pitch_name=midi_to_name(centre),
    )
    out["core_cents"] = _r(core_cents)
    if na:
        # Con vibrato, el ataque se mide sobre el contorno suavizado para no confundir
        # media oscilación con un deslizamiento.
        attack_src = sm if period else c
        out["onset_cents"] = _r(float(np.median(attack_src[:na])))
        steady = np.abs((sm if period else smooth(c, 5)) - core_cents) < 25.0
        settle = next((j for j in range(n - 5) if steady[j : j + 6].all()), None)
        out["settle_time_s"] = _r(settle / FPS if settle is not None else dur, 2)
    if nr:
        end_cents = level(c[n - nr :])
        out["end_cents"] = _r(end_cents)
        out["drift_total_cents"] = _r(end_cents - core_cents)
        # Solo si después viene un silencio: en legato los últimos frames ya son la transición.
        ends_in_silence = seg.i0 + b >= len(midi) or np.isnan(midi[seg.i0 + b])
        if not period and n >= 30 and ends_in_silence:
            out["tail_cents"] = _r(float(np.median(c[-5:])))
    if dur >= 0.4:
        body = sm[na:]
        out["drift_cents_per_s"] = _r(_slope(body))
        mid = sm[na : n - nr] if n - nr - na >= 6 else body
        tt = np.arange(len(mid))
        out["stability_cents"] = _r(float(np.std(mid - np.polyval(np.polyfit(tt, mid, 1), tt))))
        out["fast_variation_cents"] = _r(float(np.std(core - sm[na : na + len(core)])))
    out["vibrato"] = vib if dur >= 0.45 else None

    e = fr.rms_db[seg.i0 + a : seg.i0 + b] - fr.peak_db
    cen = fr.centroid_hz[seg.i0 + a : seg.i0 + b]
    out["energy"] = NoteEnergy(
        mean_db=round(float(np.mean(e)), 1),
        slope_db_per_s=round(_slope(e[na:]), 1),
        end_drop_db=round(float(np.median(e[n - nr :]) - np.median(e[na : n - nr])), 1) if nr and n - nr > na else 0.0,
    )
    out["brightness"] = NoteBrightness(
        centroid_hz=round(float(np.median(cen)), 0),
        centroid_slope_hz_per_s=round(_slope(cen[na:]), 0),
        hf_ratio=round(float(np.median(fr.hf_ratio[seg.i0 + a : seg.i0 + b])), 3),
    )

    # Confianza. La probabilidad de sonoridad de pYIN baja cuando F0 se mueve dentro de
    # su ventana, así que un vibrato amplio la hunde aunque la señal sea limpia: se usa
    # un percentil alto y, si la oscilación es regular, no se la toma como mala señal.
    probs = fr.voiced_prob[seg.i0 + a : seg.i0 + b]
    probs = probs[~np.isnan(window[a:b])]
    vp_f = float(np.clip(np.percentile(probs, 75) / 0.8, 0, 1)) if probs.size else 0.0
    if vib.present and (vib.regularity or 0) >= 0.6:
        vp_f = max(vp_f, 0.9)
    snr_f = 1.0 if fr.snr_db is None or fr.snr_db >= 25 else float(np.clip((fr.snr_db - 5) / 20.0, 0.2, 1.0))
    dur_f = float(np.clip(dur / 0.25, 0.4, 1.0))
    confidence = vp_f * min(1.0, coverage / 0.8) * dur_f * snr_f
    if dur < 0.2:
        out["flags"].append("nota_muy_corta")
    # Límites del estimador: cerca de los extremos del rango buscado, o cuando casi no hay
    # energía en el F0 detectado (señal de que la nota real está una octava más arriba),
    # la altura medida no es confiable.
    if centre > hz_to_midi(np.array(FMAX)) - 1.0 or centre < hz_to_midi(np.array(FMIN)) + 0.5:
        out["flags"].append("fuera_de_rango")
        confidence = min(confidence, 0.3)
    if fr.odd_even_db is not None:
        oe = fr.odd_even_db[seg.i0 + a : seg.i0 + b]
        if np.isfinite(oe).any() and float(np.nanmedian(oe)) < -25.0:
            out["flags"].append("posible_error_de_octava")
            confidence = min(confidence, 0.3)
    out["confidence"] = round(float(confidence), 2)
    return out
