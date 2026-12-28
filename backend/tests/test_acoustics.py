"""Validación del motor acústico con SEÑALES SINTÉTICAS de parámetros conocidos.

Cada test sintetiza un comportamiento (desvío, deriva, vibrato...) y comprueba que
el motor lo mide dentro de una tolerancia. No reemplaza la validación con voces reales
(ver docs/VALIDATION.md).
"""
from __future__ import annotations

import numpy as np
import pytest

from vocalcoach.acoustics.align import RefNote
from vocalcoach.acoustics.compare import Target, compare_attempts, evaluate_target
from vocalcoach.acoustics.pipeline import analyze, note_series
from vocalcoach.acoustics.synth import SynthNote as N
from vocalcoach.acoustics.synth import synth_voice

SR = 44100
LEAD = 0.3


def ref_for(notes: list[N], latency: float = 0.0, transpose: int = 0) -> list[RefNote]:
    """Referencia exacta de una secuencia sintética (la toma llega ``latency`` s tarde)."""
    out, t = [], LEAD - latency
    for n in notes:
        out.append(RefNote(t, t + n.dur, n.midi + transpose))
        t += n.dur + n.gap_after
    return out


def types(a, note_id=None):
    return {e.type for e in a.events if note_id is None or e.note_id == note_id}


@pytest.mark.parametrize("midi,cents", [(45, 0), (52, 17), (57, -30), (64, 40), (69, -12), (76, 5), (81, -45)])
def test_exactitud_de_frecuencia(midi, cents):
    a = analyze(synth_voice([N(midi, 1.2, offset_cents=cents)]), SR)
    assert len(a.notes) == 1
    measured = (a.notes[0].pitch_midi - midi) * 100
    assert measured == pytest.approx(cents, abs=3.0)


def test_error_de_afinacion_conocido_contra_referencia():
    notes = [N(60, 0.8), N(62, 0.8, offset_cents=-35), N(64, 0.8, offset_cents=42), N(65, 0.8)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    cents = [n.core_cents for n in a.notes]
    assert cents == pytest.approx([0, -35, 42, 0], abs=4.0)
    devs = [e for e in a.events if e.type == "pitch_deviation"]
    assert [(e.note_id, e.direction) for e in devs] == [("n2", "flat"), ("n3", "sharp")]
    assert a.summary.pct_within_25_cents == 50


def test_nota_sostenida_estable_no_genera_eventos():
    a = analyze(synth_voice([N(62, 3.0)]), SR)
    n = a.notes[0]
    assert n.duration_s == pytest.approx(3.0, abs=0.06)
    assert abs(n.drift_total_cents) < 4 and n.stability_cents < 4
    assert a.events == []


def test_deriva_progresiva_al_final():
    notes = [N(64, 2.4, offset_cents=-4, end_drift_cents=-33, end_fade_db=-10)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    n = a.notes[0]
    assert n.core_cents == pytest.approx(-4, abs=4)
    # el tramo final medido promedia la rampa, por eso queda algo por encima de -37
    assert -40 <= n.end_cents <= -24
    ev = next(e for e in a.events if e.type == "end_drift")
    assert ev.direction == "falling" and ev.note_id == "n1"
    assert ev.evidence["energy_end_drop_db"] < -5
    assert "pitch_deviation" not in types(a)  # el centro estaba afinado


def test_duracion_de_notas_y_silencios():
    notes = [N(57, 0.5), N(60, 0.25), N(64, 1.0, gap_after=0.8), N(62, 0.4), N(59, 1.5)]
    a = analyze(synth_voice(notes), SR)
    assert [n.pitch_name for n in a.notes] == ["A3", "C4", "E4", "D4", "B3"]
    assert [n.duration_s for n in a.notes] == pytest.approx([0.5, 0.25, 1.0, 0.4, 1.5], abs=0.06)
    assert a.summary.n_phrases == 2
    gap_start, gap_end = a.notes[2].end_s, a.notes[3].start_s
    assert gap_end - gap_start == pytest.approx(0.8, abs=0.08)
    t, midi = np.array(a.contour.t), a.contour.midi
    silent = [m for tt, m in zip(t, midi) if gap_start + 0.1 < tt < gap_end - 0.1]
    assert all(m is None for m in silent)


def test_vibrato_no_es_error():
    notes = [N(62, 2.5, vibrato_hz=5.6, vibrato_cents=50)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    n = a.notes[0]
    assert n.vibrato.present
    assert n.vibrato.rate_hz == pytest.approx(5.6, abs=0.2)
    assert n.vibrato.extent_cents == pytest.approx(50, abs=8)
    assert abs(n.core_cents) < 5
    assert types(a) == {"vibrato"}
    assert all(e.possibly_expressive for e in a.events)


def test_inestabilidad_no_periodica():
    a = analyze(synth_voice([N(60, 2.5, wobble_cents=30)], seed=3), SR)
    assert "instability" in types(a)
    assert not a.notes[0].vibrato.present


def test_ataque_desde_abajo_se_marca_como_posible_recurso():
    notes = [N(60, 0.6, gap_after=0.4), N(64, 1.0, scoop_cents=-90)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    ev = next(e for e in a.events if e.type == "onset_glide")
    assert ev.note_id == "n2" and ev.direction == "from_below" and ev.possibly_expressive
    assert abs(a.notes[1].core_cents) < 5


def test_transicion_legato_no_es_ataque_deslizado():
    notes = [N(64, 0.6), N(60, 1.0), N(67, 1.0)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    assert "onset_glide" not in types(a)


def test_octava_abajo_y_latencia():
    notes = [N(48, 0.6), N(50, 0.6, offset_cents=-30), N(52, 1.2)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes, latency=0.22, transpose=12))
    assert a.reference.transposition_semitones == -12
    assert a.reference.time_offset_s == pytest.approx(0.22, abs=0.04)
    assert [n.core_cents for n in a.notes] == pytest.approx([0, -30, 0], abs=4)
    assert [n.target_name for n in a.notes] == ["C3", "D3", "E3"]


def test_problema_ritmico_sin_problema_de_afinacion():
    sung = [N(60, 0.5), N(62, 0.5, gap_after=0.25), N(64, 0.5), N(65, 1.0)]
    ref = ref_for([N(60, 0.5), N(62, 0.5), N(64, 0.75), N(65, 1.0)])  # la 3.ª entra 0,25 s tarde
    a = analyze(synth_voice(sung), SR, reference=ref)
    late = [e for e in a.events if e.type == "timing_deviation"]
    assert [(e.note_id, e.direction) for e in late] == [("n3", "late")]
    assert a.notes[2].timing.onset_dev_s == pytest.approx(0.25, abs=0.06)
    assert "pitch_deviation" not in types(a) and "wrong_note" not in types(a)


def test_nota_equivocada_no_es_desafinacion():
    sung = [N(60, 0.6), N(62, 0.6), N(67, 0.8)]
    ref = ref_for([N(60, 0.6), N(62, 0.6), N(65, 0.8)])
    a = analyze(synth_voice(sung), SR, reference=ref)
    assert types(a, "n3") == {"wrong_note"}


def test_robustez_frente_a_ruido():
    notes = [N(57, 1.0, offset_cents=-30), N(62, 1.0), N(66, 1.0, offset_cents=25)]
    a = analyze(synth_voice(notes, snr_db=15), SR, reference=ref_for(notes))
    assert [n.core_cents for n in a.notes] == pytest.approx([-30, 0, 25], abs=8)
    assert a.quality.level == "media" and a.quality.warnings


def test_robustez_frente_a_acompanamiento_residual():
    notes = [N(57, 1.0, offset_cents=-30), N(62, 1.0), N(66, 1.0, offset_cents=25)]
    y = synth_voice(notes)
    tt = np.arange(y.size) / SR
    bleed = sum(np.sin(2 * np.pi * f * tt) for f in (110.0, 164.8, 277.2))  # acorde filtrado por los auriculares
    y = y + 0.1 * np.sqrt(np.mean(y**2)) * bleed / 3 * 3
    a = analyze(y.astype(np.float32), SR, reference=ref_for(notes))
    assert [n.core_cents for n in a.notes] == pytest.approx([-30, 0, 25], abs=10)


def test_baja_confianza_no_produce_correcciones():
    notes = [N(60, 0.5, offset_cents=-40), N(64, 0.5, offset_cents=40)]
    a = analyze(synth_voice(notes, snr_db=0), SR, reference=ref_for(notes))
    assert a.quality.level == "baja"
    assert not ({"pitch_deviation", "end_drift", "instability"} & types(a))
    assert all(n.confidence < 0.5 for n in a.notes)


def test_sin_referencia_se_declara():
    a = analyze(synth_voice([N(60, 1.0), N(64, 1.0)]), SR)
    assert not a.reference.available and "No hay melodía de referencia" in a.reference.note
    assert all(n.deviation_basis == "nearest_semitone" and n.target_midi is None for n in a.notes)


def test_silencio_total():
    a = analyze(np.zeros(SR * 2, dtype=np.float32), SR, reference=[RefNote(0.5, 1.0, 60)])
    assert a.notes == [] or all(n.core_cents is None for n in a.notes)
    assert a.quality.level == "baja"


def test_representacion_para_llm_es_compacta():
    notes = [N(57 + (i * 5) % 9, 0.5, offset_cents=(-1) ** i * 10) for i in range(24)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    overview = a.llm_overview()
    assert "contour" not in overview
    import json

    assert len(json.dumps(overview)) < 6000  # ~12 s de canto en menos de ~2k tokens
    s = note_series(a, "n3")
    assert s and len(s.cents) <= 24


# --- comparación entre intentos ------------------------------------------------


def _attempts(before: list[N], after: list[N], with_ref: bool = True):
    ra = ref_for(before) if with_ref else None
    rb = ref_for(after) if with_ref else None
    return (
        analyze(synth_voice(before), SR, reference=ra, analysis_id="a"),
        analyze(synth_voice(after, seed=1), SR, reference=rb, analysis_id="b"),
    )


def test_mejora_real_tras_intervencion():
    before = [N(60, 0.6), N(64, 2.4, end_drift_cents=-35)]
    after = [N(60, 0.6), N(64, 2.4, end_drift_cents=-6)]
    a, b = _attempts(before, after)
    ev = evaluate_target(Target(metric="drift_total_cents", scope="note", ref_index=1), a, b)
    assert ev.verdict == "mejoró" and ev.result.before < -20 and abs(ev.result.after) < 12
    cmp = compare_attempts(a, b)
    assert any("bajó" in d for d in cmp.events_resolved) and not cmp.events_new


def test_empeora_tras_correccion_y_efecto_colateral():
    before = [N(60, 0.6), N(64, 2.4, end_drift_cents=-25)]
    after = [N(60, 0.6, offset_cents=45), N(64, 2.4, end_drift_cents=-50)]
    a, b = _attempts(before, after)
    ev = evaluate_target(Target(metric="drift_total_cents", scope="note", ref_index=1), a, b)
    assert ev.verdict == "empeoró"
    assert any(c.metric == "core_cents" and "n1" in c.where for c in ev.side_effects)


def test_cambio_menor_al_ruido_es_sin_cambio():
    before = [N(60, 0.6), N(64, 2.0, offset_cents=-30)]
    after = [N(60, 0.6), N(64, 2.0, offset_cents=-26)]
    a, b = _attempts(before, after)
    assert evaluate_target(Target(metric="core_cents", scope="note", ref_index=1), a, b).verdict == "sin_cambio"


def test_comparacion_sin_referencia_empareja_por_altura():
    before = [N(60, 0.6), N(62, 0.6), N(64, 2.0, wobble_cents=30)]
    after = [N(60, 0.6), N(62, 0.6), N(64, 2.0)]
    a, b = _attempts(before, after, with_ref=False)
    ev = evaluate_target(Target(metric="stability_cents", scope="note", note_index=2), a, b)
    assert ev.verdict == "mejoró"


def test_objetivo_no_medible_si_la_nota_no_se_canto():
    before = [N(60, 0.6), N(64, 2.0, offset_cents=-30)]
    a = analyze(synth_voice(before), SR, reference=ref_for(before), analysis_id="a")
    only_first = synth_voice([N(60, 0.6)], tail_silence=2.5)
    b = analyze(only_first, SR, reference=ref_for(before), analysis_id="b")
    assert evaluate_target(Target(metric="core_cents", scope="note", ref_index=1), a, b).verdict == "no_medible"
