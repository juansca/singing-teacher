"""Pipeline: audio -> VocalAnalysis. No depende de la web ni del agente."""
from __future__ import annotations

from typing import Optional

import numpy as np

from .align import Alignment, RefNote, align_reference, reference_signature
from .events import RELIABLE_CONF, WRONG_NOTE_CENTS, detect_events
from .features import FPS, Frames, extract_frames, load_audio, midi_to_name
from .notes import SUSTAINED_S, Seg, bridge_legato_gaps, erode_voiced_edges, fill_short_gaps, measure_note, segment_notes
from .schema import (
    Contour,
    NoteAnalysis,
    NoteSeries,
    NoteTiming,
    PhraseAnalysis,
    ReferenceBar,
    ReferenceInfo,
    SignalQuality,
    Summary,
    VocalAnalysis,
)

ENGINE = {"name": "vocalcoach-acoustics", "version": "0.1.0", "f0": "pYIN+YIN (librosa)", "fps": round(FPS, 2)}
PHRASE_GAP_S = 0.35
POOR_FIT_WARNING = "La toma no coincide bien con la melodía de referencia: ¿entraste muy tarde, cantaste otra parte, o la referencia está en otro tono?"
# Eventos que dependen de que la referencia esté bien alineada.
REFERENCE_EVENTS = {"pitch_deviation", "wrong_note", "note_missing", "phrase_tendency", "progressive_drift", "timing_deviation", "end_drift", "onset_glide", "instability"}
NO_REFERENCE_NOTE = (
    "No hay melodía de referencia: las desviaciones se miden contra el semitono más cercano, "
    "así que no se puede comprobar si las notas son las de la composición. Sí se pueden evaluar "
    "estabilidad, deriva, ataques, dinámica y consistencia entre intentos."
)


def _quality(fr: Frames) -> SignalQuality:
    voiced = fr.voiced
    vf = float(voiced.mean())
    vp = float(fr.voiced_prob[voiced].mean()) if voiced.any() else 0.0
    # La sonoridad baja también con vibrato amplio; solo cuenta como mala señal si además
    # no se pudo comprobar que el fondo esté limpio.
    weak_voicing = voiced.any() and float(np.percentile(fr.voiced_prob[voiced], 75)) < 0.4 and (fr.snr_db is None or fr.snr_db < 20)
    warnings = []
    level = "alta"
    if fr.snr_db is not None and fr.snr_db < 20:
        level = "media"
        warnings.append("Hay ruido o música de fondo en la grabación; conviene usar auriculares.")
    if fr.clipping_fraction > 0.002:
        level = "media"
        warnings.append("La señal satura por momentos: alejate del micrófono o bajá la ganancia.")
    if vf < 0.08 or weak_voicing or (fr.snr_db is not None and fr.snr_db < 10) or fr.clipping_fraction > 0.03:
        level = "baja"
        if vf < 0.08:
            warnings.append("Casi no se detectó voz cantada.")
    return SignalQuality(
        snr_db=round(fr.snr_db, 1) if fr.snr_db is not None else None,
        clipping_fraction=round(fr.clipping_fraction, 4),
        voiced_fraction=round(vf, 2),
        mean_voicing_prob=round(vp, 2),
        level=level,  # type: ignore[arg-type]
        warnings=warnings,
    )


def _phrases(notes: list[NoteAnalysis], fr: Frames) -> list[PhraseAnalysis]:
    groups: list[list[NoteAnalysis]] = []
    for n in notes:
        if "fuera_de_la_toma" in n.flags:
            continue
        if groups and n.start_s - groups[-1][-1].end_s < PHRASE_GAP_S:
            groups[-1].append(n)
        else:
            groups.append([n])
    phrases = []
    for i, g in enumerate(groups):
        pid = f"p{i + 1}"
        for n in g:
            n.phrase_id = pid
        cents = [n.core_cents for n in g if n.core_cents is not None and n.confidence >= RELIABLE_CONF and abs(n.core_cents) < WRONG_NOTE_CENTS]
        i0, i1 = np.searchsorted(fr.t, [g[0].start_s, g[-1].end_s])
        e = fr.rms_db[i0 : max(i1, i0 + 1)] - fr.peak_db
        k = max(1, len(e) // 6)
        phrases.append(
            PhraseAnalysis(
                id=pid,
                index=i,
                start_s=round(g[0].start_s, 2),
                end_s=round(g[-1].end_s, 2),
                note_ids=[n.id for n in g],
                mean_signed_cents=round(float(np.mean(cents)), 1) if cents else None,
                mean_abs_cents=round(float(np.mean(np.abs(cents))), 1) if cents else None,
                energy_start_db=round(float(np.median(e[:k])), 1),
                energy_peak_db=round(float(np.max(e)), 1),
                energy_end_db=round(float(np.median(e[-k:])), 1),
                final_note_id=g[-1].id,
            )
        )
    return phrases


def _summary(notes: list[NoteAnalysis], phrases: list[PhraseAnalysis], fr: Frames, has_ref: bool) -> Summary:
    rel = [n for n in notes if n.core_cents is not None and n.confidence >= RELIABLE_CONF]
    in_take = [n for n in notes if "fuera_de_la_toma" not in n.flags]
    s = Summary(duration_s=round(fr.duration_s, 2), n_notes=len(in_take), n_phrases=len(phrases), reliable_notes=len(rel))
    if not rel:
        return s
    pitches = [n.pitch_midi for n in rel if n.pitch_midi is not None]
    s.pitch_range = [midi_to_name(min(pitches)), midi_to_name(max(pitches))]
    cents = np.array([n.core_cents for n in rel])
    a = np.abs(cents)
    s.mean_signed_cents = round(float(cents.mean()), 1)
    s.mean_abs_cents = round(float(a.mean()), 1)
    s.median_abs_cents = round(float(np.median(a)), 1)
    s.p90_abs_cents = round(float(np.percentile(a, 90)), 1)
    s.pct_within_25_cents = round(float((a <= 25).mean() * 100), 0)
    s.pct_within_50_cents = round(float((a <= 50).mean() * 100), 0)
    if not has_ref:
        s.tuning_offset_cents = s.mean_signed_cents
    glides = [n.onset_cents - n.core_cents for n in rel if n.onset_cents is not None]
    if glides:
        s.onset_mean_cents = round(float(np.mean(glides)), 1)
    sus = [n for n in rel if n.duration_s >= SUSTAINED_S]
    s.sustained_notes = len(sus)
    drifts = [n.drift_total_cents for n in sus if n.drift_total_cents is not None]
    if drifts:
        s.ending_mean_drift_cents = round(float(np.mean(drifts)), 1)
    stab = [n.stability_cents for n in sus if n.stability_cents is not None]
    if stab:
        s.sustained_stability_cents = round(float(np.mean(stab)), 1)
    devs = [n.timing.onset_dev_s for n in rel if n.timing and n.timing.onset_dev_s is not None]
    if len(devs) >= 3:
        s.onset_timing_std_s = round(float(np.std(devs)), 3)
    return s


def _anchor_a_cappella(fr: Frames, midi: np.ndarray, reference: list[RefNote], detected: list[Seg], onsets: list[float]) -> tuple[Alignment, list[RefNote]]:
    """Ubica la referencia en una toma sin reproducción.

    Se prueba anclar la primera nota de la referencia a cada una de las primeras notas
    cantadas que sean creíbles (duración, nivel y sonoridad suficientes) y se queda con
    el mejor encaje: un carraspeo o el ruido de sala antes de cantar no deben fijar el inicio.
    """
    def credible(s: Seg) -> bool:
        level = float(np.mean(fr.rms_db[s.i0 : s.i1]))
        return (s.i1 - s.i0) / FPS >= 0.15 and level >= fr.peak_db - 25.0 and float(np.percentile(fr.voiced_prob[s.i0 : s.i1], 75)) >= 0.5

    candidates = [s for s in detected if credible(s)][:4] or detected[:1]
    best: Optional[tuple[Alignment, list[RefNote]]] = None
    for cand in candidates:
        shift = float(fr.t[cand.i0]) - reference[0].start_s
        shifted = [RefNote(r.start_s + shift, r.end_s + shift, r.midi) for r in reference]
        al = align_reference(fr, midi, shifted, onsets)
        if best is None or al.cost < best[0].cost:
            best = (al, shifted)
    if best is None:
        return align_reference(fr, midi, reference, onsets), reference
    return best


def analyze(
    y: np.ndarray,
    sr: int,
    reference: Optional[list[RefNote]] = None,
    reference_source: Optional[str] = None,
    analysis_id: str = "analysis",
    anchor_first_onset: bool = False,
) -> VocalAnalysis:
    """Analiza una toma. ``reference`` va en tiempo de la toma.

    ``anchor_first_onset``: para tomas sin reproducción (a capela) no hay línea de
    tiempo común, así que la referencia se desplaza hasta la primera nota cantada.
    """
    y = np.asarray(y)
    if y.ndim == 2:  # estéreo: se promedia el eje de canales (el más corto)
        y = y.mean(axis=int(np.argmin(y.shape)))
    fr = extract_frames(y.reshape(-1), sr)
    midi = erode_voiced_edges(bridge_legato_gaps(fill_short_gaps(fr.midi), fr.rms_db))
    detected = segment_notes(midi)
    onsets = [float(fr.t[s.i0]) for s in detected]

    ref_info = ReferenceInfo(available=False, note=NO_REFERENCE_NOTE)
    segs: list[Seg] = detected
    al: Optional[Alignment] = None
    track: list[ReferenceBar] = []
    if reference and np.any(~np.isnan(midi)):
        signature = reference_signature(reference)
        if anchor_first_onset:
            al, reference = _anchor_a_cappella(fr, midi, reference, detected, onsets)
        else:
            al = align_reference(fr, midi, reference, onsets)
        segs = al.segs
        track = [
            ReferenceBar(start_s=round(r.start_s + al.time_offset_s, 3), end_s=round(r.end_s + al.time_offset_s, 3), midi=r.midi + al.transposition, name=midi_to_name(r.midi + al.transposition))
            for r in reference
        ]
        note = "Las desviaciones se miden contra la melodía de referencia, transportada si se cantó en otra octava o tono."
        n_out = 0  # se completa después de medir las notas
        if not al.reliable:
            note += " El encaje con la referencia es dudoso: no uses estas desviaciones para corregir."
        ref_info = ReferenceInfo(
            available=True,
            source=reference_source,
            n_notes=len(reference),
            transposition_semitones=al.transposition,
            time_offset_s=round(al.time_offset_s, 2),
            fit="buena" if al.reliable else "dudosa",
            fit_error_semitones=round(al.fit_error, 2),
            notes_outside_take=n_out,
            signature=signature,
            note=note,
        )

    notes: list[NoteAnalysis] = []
    for i, seg in enumerate(segs):
        if al is not None and al.outside[i]:
            r = reference[seg.ref_index]  # type: ignore[index]
            lo = float(np.clip(r.start_s + al.time_offset_s, 0.0, fr.duration_s))
            hi = float(np.clip(r.end_s + al.time_offset_s, 0.0, fr.duration_s))
            notes.append(
                NoteAnalysis(
                    id=f"n{i + 1}", index=i, phrase_id="", start_s=round(lo, 3), end_s=round(hi, 3), duration_s=round(hi - lo, 3),
                    ref_index=seg.ref_index, target_midi=seg.target, target_name=midi_to_name(seg.target), deviation_basis="reference",
                    voiced_coverage=0.0, confidence=0.0, flags=["fuera_de_la_toma"],
                )
            )
            continue
        m = measure_note(fr, midi, seg)
        if al is not None and al.partial[i] and "sin_voz" in m["flags"]:
            # La grabación cortó esta nota y no hay voz en lo que quedó: no se sabe si se cantó.
            m["flags"] = ["fuera_de_la_toma"]
        if seg.ref_index is not None and al is not None:
            r = reference[seg.ref_index]  # type: ignore[index]
            voiced_s = float(np.sum(~np.isnan(midi[seg.i0 : seg.i1])) / FPS)
            dev = al.onset_dev[i]
            m["timing"] = NoteTiming(
                onset_dev_s=round(dev, 3) if dev is not None else None,
                duration_ratio=round(min(2.0, voiced_s / max(0.05, r.end_s - r.start_s)), 2),
            )
        notes.append(NoteAnalysis(id=f"n{i + 1}", index=i, phrase_id="", **m))
    if ref_info.available:
        ref_info.notes_matched = sum(1 for n in notes if n.core_cents is not None)
        ref_info.notes_outside_take = sum(1 for n in notes if "fuera_de_la_toma" in n.flags)
        if ref_info.notes_outside_take:
            ref_info.note += f" {ref_info.notes_outside_take} nota(s) de la referencia quedaron fuera de lo grabado y no se evalúan."

    phrases = _phrases(notes, fr)
    step = 2
    contour = Contour(
        fps=round(FPS / step, 2),
        t=[round(float(v), 3) for v in fr.t[::step]],
        midi=[None if np.isnan(v) else round(float(v), 2) for v in midi[::step]],
        rms_db=[round(float(v - fr.peak_db), 1) for v in fr.rms_db[::step]],
        voiced_prob=[round(float(v), 2) for v in fr.voiced_prob[::step]],
    )
    quality = _quality(fr)
    events = detect_events(notes, phrases)
    if al is not None and not al.reliable:
        # Con un encaje dudoso, lo medido contra la referencia no alcanza para corregir.
        quality.warnings.append(POOR_FIT_WARNING)
        for e in events:
            if e.type in REFERENCE_EVENTS:
                e.confidence = min(e.confidence, 0.4)
    return VocalAnalysis(
        analysis_id=analysis_id,
        engine=ENGINE,
        quality=quality,
        reference=ref_info,
        summary=_summary(notes, phrases, fr, ref_info.available),
        phrases=phrases,
        notes=notes,
        events=events,
        contour=contour,
        reference_track=track,
    )


def analyze_file(path: str, **kw) -> VocalAnalysis:
    y, sr = load_audio(path)
    return analyze(y, sr, **kw)


def note_series(analysis: VocalAnalysis, note_id: str, max_points: int = 24) -> Optional[NoteSeries]:
    """Serie reducida de una nota a partir del contorno guardado (para el agente)."""
    n = analysis.note(note_id)
    if n is None:
        return None
    c = analysis.contour
    t = np.array(c.t)
    sel = np.flatnonzero((t >= n.start_s) & (t <= n.end_s))
    if sel.size == 0:
        return None
    target = n.target_midi if n.target_midi is not None else (round(n.pitch_midi) if n.pitch_midi is not None else None)
    bins = np.array_split(sel, min(max_points, sel.size))
    ts, cents, energy = [], [], []
    for b in bins:
        vals = [c.midi[i] for i in b if c.midi[i] is not None]
        ts.append(round(float(t[b].mean() - n.start_s), 2))
        cents.append(round((float(np.median(vals)) - target) * 100.0, 0) if vals and target is not None else None)
        energy.append(round(float(np.mean([c.rms_db[i] for i in b])), 1))
    return NoteSeries(note_id=note_id, basis=n.deviation_basis, t_s=ts, cents=cents, energy_db=energy)
