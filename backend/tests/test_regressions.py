"""Regresiones de los defectos hallados en la ronda de pruebas adversariales (D1–D21).

Cada test lleva el identificador del defecto y afirma el comportamiento ESPERADO.
Todo el audio es sintético (``acoustics/synth.py``).
"""
from __future__ import annotations

import io

import mido
import numpy as np
import pytest
from conftest import wav_bytes

from vocalcoach.acoustics.align import RefNote
from vocalcoach.acoustics.compare import Target, compare_attempts, evaluate_target, match_notes
from vocalcoach.acoustics.features import midi_to_name, name_to_midi
from vocalcoach.acoustics.pipeline import analyze
from vocalcoach.acoustics.synth import SynthNote as N
from vocalcoach.acoustics.synth import synth_voice
from vocalcoach.melody import reference as melody

SR = 44100
MEL = [N(60, 0.5), N(62, 0.5), N(64, 0.5), N(65, 0.5), N(67, 1.0)]
TAKE = [N(57, 0.5), N(60, 0.5), N(64, 2.4, end_drift_cents=-35)]
REF_TEXT = "r:0.3 A3:0.5 C4:0.5 E4:2.4"


def ref_for(notes, lead=0.3, latency=0.0):
    out, t = [], lead - latency
    for n in notes:
        out.append(RefNote(t, t + n.dur, n.midi))
        t += n.dur + n.gap_after
    return out


def kinds(a, min_conf=0.0):
    return [(e.type, e.note_id or e.phrase_id, e.direction) for e in a.events if e.confidence >= min_conf]


def corrective(a):
    """Eventos que un profesor usaría para corregir (confiables y no expresivos)."""
    return [e.type for e in a.events if e.confidence >= 0.5 and not e.possibly_expressive and e.type not in ("vibrato", "low_confidence", "energy_decay")]


def api(client, reference=None):
    song = client.post("/api/songs", json={"title": "t"}).json()
    frag = client.post(f"/api/songs/{song['id']}/fragments", json={"label": "A", "start_s": 0, "end_s": 5}).json()
    if reference:
        assert client.post(f"/api/fragments/{frag['id']}/reference/text", json={"text": reference}).status_code == 200
    sess = client.post("/api/sessions", json={"song_id": song["id"]}).json()
    return song, frag, sess


def up(client, sess, frag, audio, offset="0"):
    data = {"fragment_id": str(frag["id"])}
    if offset is not None:
        data["playback_offset_s"] = offset
    return client.post(f"/api/sessions/{sess['id']}/attempts", files={"audio": ("t.wav", audio, "audio/wav")}, data=data)


def ask(client, sess, attempt_id, **extra):
    r = client.post(f"/api/sessions/{sess['id']}/messages", json={"attempt_id": attempt_id, **extra})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ caídas


def test_D1_toma_mas_corta_que_la_referencia_no_rompe(client, settings):
    y = synth_voice([N(57, 0.5)], tail_silence=0.4)  # 1,2 s contra una referencia de 3,7 s
    a = analyze(y, SR, reference=[RefNote(0.3, 0.8, 57), RefNote(0.8, 1.3, 60), RefNote(1.3, 3.7, 64)])
    assert a.notes[0].core_cents == pytest.approx(0, abs=4)
    assert [("fuera_de_la_toma" in n.flags) for n in a.notes] == [False, True, True]
    assert a.events == [] and a.reference.notes_outside_take == 2 and a.summary.n_notes == 1

    song, frag, sess = api(client, REF_TEXT)
    assert up(client, sess, frag, wav_bytes([N(57, 0.5)], tail_silence=0.4)).status_code == 201
    client.delete(f"/api/sessions/{sess['id']}")
    client.delete(f"/api/songs/{song['id']}")
    assert not list(settings.audio_dir.glob("*")) and not list(settings.analysis_dir.glob("*"))


def test_D1_una_falla_inesperada_del_analisis_no_deja_grabacion_huerfana(client, settings, monkeypatch):
    import vocalcoach.api.app as app_module

    _, frag, sess = api(client)
    monkeypatch.setattr(app_module, "analyze", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("falla simulada")))
    with pytest.raises(RuntimeError):
        up(client, sess, frag, wav_bytes(TAKE))
    assert not list(settings.audio_dir.glob("*"))
    assert client.get(f"/api/sessions/{sess['id']}").json()["attempts"] == []


def test_D13_rotulo_en_blanco_se_rechaza_y_no_rompe_los_listados(client):
    song, frag, sess = api(client)
    assert client.post(f"/api/songs/{song['id']}/fragments", json={"label": "   ", "start_s": 0, "end_s": 3}).status_code == 422
    assert client.put(f"/api/fragments/{frag['id']}", json={"label": " ", "start_s": 0, "end_s": 3}).status_code == 422
    assert client.post("/api/songs", json={"title": "   "}).status_code == 422
    assert client.get("/api/songs").status_code == 200 and client.get(f"/api/sessions/{sess['id']}").status_code == 200
    assert len(client.get(f"/api/songs/{song['id']}").json()["fragments"]) == 1
    assert client.post(f"/api/songs/{song['id']}/fragments", json={"label": "  Estrofa  ", "start_s": 0, "end_s": 3}).json()["label"] == "Estrofa"


def test_D16_entradas_invalidas_dan_4xx_y_no_dejan_estado_roto(client):
    song, frag, sess = api(client)
    ref = f"/api/fragments/{frag['id']}/reference"
    m2 = mido.MidiFile(type=2)
    for note in (60, 62):
        m2.tracks.append(mido.MidiTrack([mido.Message("note_on", note=note, time=0), mido.Message("note_off", note=note, time=480)]))
    buf = io.BytesIO()
    m2.save(file=buf)

    def xml(inner):
        return f'<score-partwise><part id="P1"><measure><attributes><divisions>1</divisions></attributes>{inner}</measure></part></score-partwise>'.encode()

    note = "<note><pitch><step>{}</step>{}</pitch><duration>{}</duration></note>"
    bad_xml = [
        xml(note.format("H", "<octave>4</octave>", 1)),
        xml(note.format("C", "", 1)),
        xml(note.format("C", "<octave>4</octave>", "x")),
        xml(note.format("C", "<octave>4</octave>", -1)),
        b'<score-partwise><part id="P1"><measure><attributes><divisions>0</divisions></attributes>' + note.format("C", "<octave>4</octave>", 1).encode() + b"</measure></part></score-partwise>",
    ]
    assert client.post(ref + "/text", json={"text": "A3:1", "offset_s": -5}).status_code == 422
    assert client.post(ref + "/text", json={"text": "A3:inf"}).status_code == 422
    assert client.post(ref + "/text", json={"text": "A99:1"}).status_code == 422
    assert client.post(ref + "/file", files={"file": ("a.mid", buf.getvalue())}).status_code == 422
    assert client.post(ref + "/file", files={"file": ("a.mid", b"")}).status_code == 422
    for data in bad_xml:
        assert client.post(ref + "/file", files={"file": ("a.musicxml", data)}).status_code == 422
    assert client.put(ref, content='{"notes":[{"start_s":0,"end_s":2,"midi":NaN}]}', headers={"content-type": "application/json"}).status_code == 422
    assert client.get(ref).status_code == 404  # nada de lo anterior quedó guardado

    assert client.get(f"/api/songs/{2**63}").status_code == 404
    assert client.get(f"/api/attempts/{2**70}").status_code == 404
    assert client.get("/api/sessions", params={"limit": 10**30}).status_code == 422
    assert client.post(f"/api/songs/{song['id']}/fragments", content='{"label":"x","start_s":NaN,"end_s":3}', headers={"content-type": "application/json"}).status_code == 422
    assert client.post(f"/api/songs/{song['id']}/fragments", content='{"label":"x","start_s":0,"end_s":Infinity}', headers={"content-type": "application/json"}).status_code == 422

    assert client.post(ref + "/text", json={"text": REF_TEXT}).status_code == 200
    for bad in ("nan", "-inf", "inf"):
        assert up(client, sess, frag, wav_bytes(TAKE), bad).status_code == 422
    r = up(client, sess, frag, wav_bytes(TAKE), "-5")  # la grabación empezó 5 s antes del fragmento: válido
    assert r.status_code == 201
    assert client.get(f"/api/attempts/{r.json()['attempt']['id']}").status_code == 200
    assert client.get(f"/api/sessions/{sess['id']}").json()["attempts"][0]["id"] == r.json()["attempt"]["id"]


def test_enlaces_de_youtube_solo_https_y_dominios_de_youtube(client):
    ok = ["https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ?t=10", "https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=x", "https://www.youtube.com/shorts/dQw4w9WgXcQ"]
    bad = ["https://evil.example/?v=dQw4w9WgXcQ", "javascript:alert(1)//?v=dQw4w9WgXcQ", "http://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/watch?v=corto"]
    for url in ok:
        assert client.post("/api/songs", json={"title": "t", "youtube_url": url}).json()["video_id"] == "dQw4w9WgXcQ"
    for url in bad:
        assert client.post("/api/songs", json={"title": "t", "youtube_url": url}).status_code == 422


# ------------------------------------------------------- feedback incorrecto


def test_D2_a_capela_no_se_ancla_a_un_carraspeo_ni_al_ruido_de_sala():
    y = synth_voice(MEL, lead_silence=2.5, snr_db=None).copy()
    hum = synth_voice([N(45, 0.2, amp=0.15)], lead_silence=0, tail_silence=0, snr_db=None)  # "ehm" 1,5 s antes de cantar
    y[SR : SR + len(hum)] += hum
    a = analyze(y, SR, reference=ref_for(MEL), anchor_first_onset=True)
    assert a.reference.transposition_semitones == 0
    assert [n.core_cents for n in a.notes] == pytest.approx([0] * 5, abs=4) and a.events == []
    for seed, lead in [(0, 2.0), (1, 2.5), (2, 4.0), (3, 4.0)]:  # solo ruido estacionario 40 dB por debajo de la voz
        a = analyze(synth_voice(MEL, lead_silence=lead, snr_db=40, seed=seed), SR, reference=ref_for(MEL), anchor_first_onset=True)
        assert a.reference.transposition_semitones == 0 and a.events == [], (seed, lead)


@pytest.mark.parametrize("early", [0.15, 0.25, -0.15, -0.25])
def test_D3_cambio_de_semitono_adelantado_o_atrasado_es_ritmo_no_afinacion(early):
    ref = [N(60, 0.5), N(64, 1.0), N(63, 1.0), N(60, 0.5)]
    a = analyze(synth_voice([N(60, 0.5), N(64, 1.0 - early), N(63, 1.0 + early), N(60, 0.5)]), SR, reference=ref_for(ref))
    assert kinds(a) == [("timing_deviation", "n3", "early" if early > 0 else "late")]
    assert a.notes[2].timing.onset_dev_s == pytest.approx(-early, abs=0.03)
    assert [n.core_cents for n in a.notes] == pytest.approx([0] * 4, abs=4)
    assert abs(a.notes[1].end_cents) < 5 and not a.notes[1].vibrato.present


def test_D3_una_nota_de_verdad_baja_hacia_la_vecina_no_se_recorta():
    ref = [N(60, 0.5), N(64, 1.0), N(63, 1.0)]
    a = analyze(synth_voice([N(60, 0.5), N(64, 1.0, offset_cents=-70), N(63, 1.0)]), SR, reference=ref_for(ref))
    assert a.notes[1].core_cents == pytest.approx(-70, abs=6)
    assert ("pitch_deviation", "n2", "flat") in kinds(a)


def test_D4_una_sola_nota_corrida_no_genera_eventos_de_frase():
    for notes, off in [
        ([N(60, 0.6), N(62, 0.6), N(64, 0.8, offset_cents=100), N(65, 0.8)], "n3"),
        ([N(60, 0.6), N(62, 0.6), N(64, 0.8, offset_cents=-100), N(65, 0.8)], "n3"),
        ([N(60, 0.6), N(62, 0.6), N(64, 0.6), N(66, 0.6, offset_cents=60)], "n4"),
    ]:
        a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
        assert [(t, where) for t, where, _ in kinds(a)] == [("pitch_deviation", off)]


def test_D4_las_tendencias_reales_de_frase_se_siguen_detectando():
    ref = ref_for([N(60 + 2 * i, 0.6) for i in range(6)])
    flat = analyze(synth_voice([N(60 + 2 * i, 0.6, offset_cents=-40) for i in range(6)]), SR, reference=ref)
    assert "phrase_tendency" in {e.type for e in flat.events}
    drift = analyze(synth_voice([N(60 + 2 * i, 0.6, offset_cents=-12 * i) for i in range(6)]), SR, reference=ref)
    assert "progressive_drift" in {e.type for e in drift.events}


def test_D5_entrada_tardia_dentro_y_fuera_del_rango_de_busqueda(client):
    late = analyze(synth_voice(MEL), SR, reference=ref_for(MEL, latency=0.9))
    assert late.reference.transposition_semitones == 0 and late.reference.time_offset_s == pytest.approx(0.9, abs=0.04)
    assert late.reference.fit == "buena" and late.events == []

    too_late = analyze(synth_voice(MEL), SR, reference=ref_for(MEL, latency=1.3))
    assert too_late.reference.fit == "dudosa" and any("no coincide" in w for w in too_late.quality.warnings)
    assert corrective(too_late) == []  # nada medido contra un mal encaje sirve para corregir
    for latency in (-1.3, -1.0, -0.8, 1.6, 2.0):  # una escala corrida una nota "encaja" con otro transporte: no hay que creerle
        a = analyze(synth_voice(MEL), SR, reference=ref_for(MEL, latency=latency))
        assert a.reference.fit == "dudosa" and corrective(a) == [], latency

    _, frag, sess = api(client, "r:1.6 C4:0.5 D4:0.5 E4:0.5 F4:0.5 G4:1")  # la referencia entra 1,3 s después de lo cantado
    r = up(client, sess, frag, wav_bytes(MEL)).json()
    t = ask(client, sess, r["attempt"]["id"])
    reply = t["message"]["payload"]["reply"]
    assert reply["next_step"]["type"] == "rerecord" and "referencia" in reply["message"] and "auriculares" not in reply["message"]
    assert t["interventions"] == []


def test_D5_notas_equivocadas_sostenidas_no_vuelven_dudoso_el_encaje():
    sung = [N(60, 0.6), N(62, 0.6), N(67, 0.8), N(65, 0.8)]
    a = analyze(synth_voice(sung), SR, reference=ref_for([N(60, 0.6), N(62, 0.6), N(64, 0.8), N(65, 0.8)]))
    assert a.reference.fit == "buena" and ("wrong_note", "n3", "sharp") in kinds(a, 0.5)


def test_D6_adorno_breve_sin_referencia_no_se_informa_como_100_cents():
    a = analyze(synth_voice([N(60, 0.18), N(61, 0.18), N(60, 0.18)]), SR)
    assert [n.pitch_name for n in a.notes] == ["C4", "C#4", "C4"]
    assert all(abs(n.core_cents) < 50 for n in a.notes) and corrective(a) == []
    scale = [N(m, 0.18) for m in [60, 62, 64, 65, 67, 69, 71, 72, 71, 69, 67, 65, 64, 62, 60, 62]]
    b = analyze(synth_voice(scale), SR)
    assert [n.pitch_name for n in b.notes] == [midi_to_name(n.midi) for n in scale] and corrective(b) == []


def test_D7_legato_con_poco_silencio_no_se_toma_por_ruido():
    leg = [N(57 + (i * 5) % 12, 0.4) for i in range(24)]
    a = analyze(synth_voice(leg, lead_silence=0.1, tail_silence=0.1), SR, reference=ref_for(leg, lead=0.1))
    assert a.quality.level == "alta" and a.quality.warnings == [] and a.summary.reliable_notes == 24
    assert a.quality.snr_db is None  # no hubo silencio suficiente para medirlo: mejor no informar que informar mal
    b = analyze(synth_voice(leg), SR, reference=ref_for(leg))
    assert b.quality.snr_db == pytest.approx(43, abs=4) and b.summary.reliable_notes == 24


@pytest.mark.parametrize("midi,hz,cents", [(60, 5.5, 65), (69, 5.5, 80), (60, 7.0, 50), (64, 6.0, 35), (57, 4.5, 80)])
def test_D8_vibrato_amplio_o_rapido_no_baja_la_confianza(midi, hz, cents):
    notes = [N(midi, 2.0, vibrato_hz=hz, vibrato_cents=cents)]
    a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
    n = a.notes[0]
    assert a.quality.level == "alta" and n.confidence >= 0.8
    assert [e.type for e in a.events] == ["vibrato"]
    assert n.vibrato.extent_cents == pytest.approx(cents, abs=10) and abs(n.core_cents) < 6


def test_D9_notas_agudas_hasta_mi6_y_aviso_por_encima_del_rango():
    hi = [N(81, 0.6), N(84, 0.6), N(86, 0.8), N(88, 0.8), N(84, 1.0)]
    a = analyze(synth_voice(hi), SR, reference=ref_for(hi))
    assert [n.pitch_name for n in a.notes] == ["A5", "C6", "D6", "E6", "C6"]
    assert [n.core_cents for n in a.notes] == pytest.approx([0] * 5, abs=5) and a.events == []
    # Por encima del rango buscado el estimador cae a la octava inferior: debe quedar marcado, no confiable.
    b = analyze(synth_voice([N(91, 1.0)]), SR)
    assert b.notes and all("posible_error_de_octava" in n.flags and n.confidence < 0.5 for n in b.notes)
    assert corrective(b) == []


def test_D10_emparejar_sin_referencia_no_inventa_mejoras():
    before = [N(60, 0.6), N(62, 0.6), N(64, 2.0, end_drift_cents=-45), N(62, 0.6)]
    a = analyze(synth_voice(before), SR, analysis_id="a")
    target = Target(metric="drift_total_cents", scope="note", note_index=2)
    cases = {
        "arranque en falso": [N(60, 0.6), N(62, 0.6), N(64, 0.5, gap_after=0.4), N(64, 2.0, end_drift_cents=-45), N(62, 0.6)],
        "tercera menor arriba": [N(63, 0.6), N(65, 0.6), N(67, 2.0, end_drift_cents=-45), N(65, 0.6)],
    }
    for name, after in cases.items():
        b = analyze(synth_voice(after, seed=1), SR, analysis_id="b")
        ev = evaluate_target(target, a, b)
        assert ev.verdict == "sin_cambio", name
        partner = next(y for x, y in match_notes(a, b) if x.index == 2)
        assert partner.duration_s > 1.5, name  # se emparejó con la nota larga, no con la de igual altura


def test_D10_mejora_real_sin_referencia_se_sigue_detectando():
    before = [N(60, 0.6), N(62, 0.6), N(64, 2.0, end_drift_cents=-45), N(62, 0.6)]
    after = [N(63, 0.6), N(65, 0.6), N(67, 2.0, end_drift_cents=-5), N(65, 0.6)]  # otra tonalidad y sin caída
    a, b = analyze(synth_voice(before), SR, analysis_id="a"), analyze(synth_voice(after, seed=1), SR, analysis_id="b")
    assert evaluate_target(Target(metric="drift_total_cents", scope="note", note_index=2), a, b).verdict == "mejoró"


def test_D11_objetivo_de_frase_no_depende_de_donde_se_respira():
    ref = [N(60 + 2 * i, 0.8) for i in range(6)]
    t1 = [N(60 + 2 * i, 0.8, offset_cents=-10 if i == 0 else -40) for i in range(6)]
    t2 = [N(60, 0.4, offset_cents=-10, gap_after=0.4)] + t1[1:]  # mismas alturas, una respiración tras la primera nota
    a = analyze(synth_voice(t1), SR, reference=ref_for(ref), analysis_id="a")
    b = analyze(synth_voice(t2, seed=1), SR, reference=ref_for(ref), analysis_id="b")
    assert len(a.phrases) == 1 and len(b.phrases) == 2
    for target in (
        Target(metric="mean_signed_cents", scope="phrase", phrase_index=0),
        Target(metric="mean_signed_cents", scope="phrase", phrase_index=0, ref_indexes=[0, 1, 2, 3, 4, 5]),
    ):
        ev = evaluate_target(target, a, b)
        assert ev.verdict == "sin_cambio" and ev.result.before == pytest.approx(ev.result.after, abs=1)
    better = analyze(synth_voice([N(60 + 2 * i, 0.8, offset_cents=-8) for i in range(6)], seed=2), SR, reference=ref_for(ref), analysis_id="c")
    assert evaluate_target(Target(metric="mean_signed_cents", scope="phrase", phrase_index=0), a, better).verdict == "mejoró"


def test_D11_la_intervencion_de_frase_guarda_sus_notas(client):
    notes = [N(60 + 2 * i, 0.6, offset_cents=-40) for i in range(6)]
    _, frag, sess = api(client, "r:0.3 " + " ".join(f"{midi_to_name(n.midi)}:0.6" for n in notes))
    r = up(client, sess, frag, wav_bytes(notes)).json()
    iv = ask(client, sess, r["attempt"]["id"])["interventions"][0]
    assert iv["target"]["scope"] == "phrase" and iv["target"]["ref_indexes"] == [0, 1, 2, 3, 4, 5]


def test_D12_pasaje_rapido_y_limpio_no_pide_auriculares(client):
    names = "C4 D4 E4 F4 G4 A4 B4 C5 B4 A4 G4 F4 E4 D4 C4 D4".split()
    fast = [N(name_to_midi(x), 0.1) for x in names]
    _, frag, sess = api(client, "r:0.3 " + " ".join(f"{x}:0.1" for x in names))
    r = up(client, sess, frag, wav_bytes(fast)).json()
    assert r["attempt"]["quality"] == "alta"
    msg = ask(client, sess, r["attempt"]["id"])["message"]["content"]
    assert "auriculares" not in msg and "ruido" not in msg and "cortas" in msg


def test_D15_cambiar_la_referencia_abandona_la_intervencion_y_no_empareja_por_indice(client):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    assert [i["status"] for i in ask(client, sess, a1)["interventions"]] == ["active"]
    client.post(f"/api/fragments/{frag['id']}/reference/text", json={"text": "r:0.1 G3:0.2 A3:0.5 C4:0.5 E4:2.4"})  # se agrega una anacrusa
    a2 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    turn = ask(client, sess, a2)
    assert turn["message"]["payload"]["evaluation"] is None  # no se evalúa contra otra referencia
    assert [i["status"] for i in turn["interventions"]][0] == "abandoned"
    cmp = client.get("/api/compare", params={"before": a1, "after": a2}).json()
    assert "referencia cambió" in cmp["note"]
    assert not [c for n in cmp["notes"] for c in n["changes"]]  # mismo audio: ningún cambio real

    one = analyze(synth_voice(TAKE), SR, reference=ref_for([N(57, 0.5), N(60, 0.5), N(64, 2.4)]), analysis_id="a")
    two = analyze(synth_voice(TAKE), SR, reference=[RefNote(0.1, 0.3, 55), *ref_for([N(57, 0.5), N(60, 0.5), N(64, 2.4)])], analysis_id="b")
    assert one.reference.signature != two.reference.signature
    ev = evaluate_target(Target(metric="drift_total_cents", scope="note", ref_index=2), one, two)
    assert ev.verdict == "sin_cambio" and "E4" in ev.result.where


def test_D15_borrar_la_referencia_tambien_abandona(client):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    ask(client, sess, a1)
    client.delete(f"/api/fragments/{frag['id']}/reference")
    assert client.get(f"/api/sessions/{sess['id']}").json()["interventions"][0]["status"] == "abandoned"


def test_D17_musicxml_respeta_los_cambios_de_tempo():
    n = "<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration></note>"
    xml = f'<score-partwise><part id="P1"><measure><attributes><divisions>1</divisions></attributes><direction><sound tempo="60"/></direction>{n}{n}</measure><measure><direction><sound tempo="120"/></direction>{n}{n}</measure></part></score-partwise>'
    assert [(x.start_s, x.end_s) for x in melody.parse_musicxml(xml.encode())] == [(0, 1), (1, 2), (2, 2.5), (2.5, 3)]
    assert [(x.start_s, x.end_s) for x in melody.parse_musicxml(xml.encode(), bpm=60)] == [(0, 1), (1, 2), (2, 3), (3, 4)]


def test_D17_midi_notas_reatacadas_canales_percusion_y_notas_sin_cerrar():
    def midi(msgs):
        f = mido.MidiFile()
        f.tracks.append(mido.MidiTrack(msgs))
        buf = io.BytesIO()
        f.save(file=buf)
        return buf.getvalue()

    def on(p, t, ch=0):
        return mido.Message("note_on", note=p, velocity=64, time=t, channel=ch)

    def off(p, t, ch=0):
        return mido.Message("note_off", note=p, time=t, channel=ch)

    retriggered = melody.parse_midi(midi([on(60, 0), on(60, 480), on(60, 480), off(60, 480)]))
    assert [(x.start_s, x.end_s, x.midi) for x in retriggered] == [(0.0, 0.5, 60), (0.5, 1.0, 60), (1.0, 1.5, 60)]
    drums = melody.parse_midi(midi([on(36, 0, 9), on(60, 0), off(36, 240, 9), off(60, 240), on(62, 0), mido.MetaMessage("end_of_track", time=480)]))
    assert [(x.start_s, x.end_s, x.midi) for x in drums] == [(0.0, 0.5, 60), (0.5, 1.0, 62)]  # sin el bombo; la nota abierta se cierra al final
    with pytest.raises(melody.ReferenceError, match="no tiene notas"):
        melody.parse_midi(midi([on(36, 0, 9), off(36, 240, 9)]))
    with pytest.raises(melody.ReferenceError, match="vacío"):
        melody.parse_midi(b"")


@pytest.mark.parametrize("text,token", [("A3:1 B3:-0.5 C4:1", "B3:-0.5"), ("A3:nan C4:1", "A3:nan"), ("A3:1 C4:0", "C4:0"), ("A3:1 r:inf", "r:inf"), ("A3:1 H4:1", "H4:1")])
def test_D17_duraciones_invalidas_son_error_y_se_nombra_el_token(text, token):
    with pytest.raises(melody.ReferenceError, match=token.replace(".", r"\.")):
        melody.parse_manual(text)


def test_D18_entradas_despues_de_un_salto_ligado_no_quedan_atrasadas():
    for leaps, limit in [([N(60, 0.7), N(72, 0.7), N(60, 0.7), N(67, 0.7), N(55, 1.0)], 0.04), ([N(45, 0.7), N(69, 0.7), N(45, 0.7), N(69, 0.7), N(45, 1.0)], 0.07)]:
        a = analyze(synth_voice(leaps), SR, reference=ref_for(leaps))
        devs = [n.timing.onset_dev_s for n in a.notes]
        assert all(d is not None and abs(d) < limit for d in devs), devs
        assert a.events == [] and a.summary.onset_timing_std_s < 0.03


@pytest.mark.parametrize("dc", [0.02, 0.05, 0.1])
def test_D19_componente_continua_no_es_ruido_de_fondo(dc):
    y = synth_voice([N(60, 1.0, offset_cents=-40), N(64, 1.0)])
    a = analyze((y + dc).astype(np.float32), SR)
    assert a.quality.level == "alta" and a.quality.warnings == []
    assert all(n.confidence >= 0.8 for n in a.notes) and [e.type for e in a.events] == ["pitch_deviation"]


def test_D20_caida_rapida_justo_antes_del_corte():
    for dur, drop in [(1.0, -60), (0.7, -90)]:
        notes = [N(60, 0.6), N(64, dur, end_drift_cents=drop, drift_portion=0.15)]
        a = analyze(synth_voice(notes), SR, reference=ref_for(notes))
        assert kinds(a) == [("end_drift", "n2", "falling")], (dur, drop)
        assert a.notes[1].tail_cents < -35 and abs(a.notes[1].core_cents) < 6


def test_D20_sin_falsos_positivos_en_finales_normales():
    clean = [
        [N(60, 0.6), N(64, 1.0)],
        [N(60, 0.6), N(64, 1.0, end_fade_db=-12)],
        [N(64, 1.2, vibrato_hz=5.5, vibrato_cents=50)],
        [N(64, 0.8), N(60, 0.8), N(67, 0.8)],
        [N(64, 0.8, gap_after=0.3), N(63, 0.8)],
    ]
    for notes in clean:
        for ref in (ref_for(notes), None):
            a = analyze(synth_voice(notes), SR, reference=ref)
            assert "end_drift" not in {e.type for e in a.events}, notes


def test_D21_notas_anteriores_al_inicio_de_la_grabacion_no_son_faltantes(client):
    _, frag, sess = api(client, REF_TEXT)
    r = up(client, sess, frag, wav_bytes([N(64, 2.4)]), "1.0").json()  # se empezó a grabar 1 s después del inicio del fragmento
    assert "note_missing" not in r["attempt"]["event_counts"]
    assert r["analysis"]["reference"]["notes_outside_take"] == 2 and "fuera de lo grabado" in r["analysis"]["reference"]["note"]
    turn = ask(client, sess, r["attempt"]["id"])
    assert turn["interventions"] == [] and turn["message"]["payload"]["reply"]["next_step"]["type"] == "advance"


def test_D21_una_nota_dentro_de_la_toma_que_no_se_canto_si_es_faltante():
    ref = ref_for([N(60, 0.6), N(62, 0.6), N(64, 0.6)])
    a = analyze(synth_voice([N(60, 0.6, gap_after=0.6), N(64, 0.6)]), SR, reference=ref)
    assert kinds(a) == [("note_missing", "n2", None)]


# ------------------------------------------------------ consistencia de datos


def test_D14_borrar_un_fragmento_borra_sus_mensajes_y_los_ids_no_se_reutilizan(client):
    song, frag, sess = api(client)
    frag_b = client.post(f"/api/songs/{song['id']}/fragments", json={"label": "B", "start_s": 6, "end_s": 9}).json()
    up(client, sess, frag_b, wav_bytes(TAKE), None)
    a1 = up(client, sess, frag, wav_bytes(TAKE), None).json()["attempt"]["id"]
    old_iv = ask(client, sess, a1)["interventions"][0]["id"]
    assert client.delete(f"/api/fragments/{frag['id']}").status_code == 204
    new = up(client, sess, frag_b, wav_bytes([N(57, 0.5), N(60, 0.5), N(64, 2.4)]), None).json()["attempt"]["id"]
    detail = client.get(f"/api/sessions/{sess['id']}").json()
    assert new != a1
    assert [m["attempt_id"] for m in detail["messages"]] == [1, new] and all(m["role"] == "event" for m in detail["messages"])
    assert detail["interventions"] == []
    a3 = up(client, sess, frag_b, wav_bytes(TAKE), None).json()["attempt"]["id"]
    assert ask(client, sess, a3)["interventions"][0]["id"] != old_iv


def test_D14_borrar_la_toma_que_evaluo_devuelve_la_intervencion_a_pendiente(client):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    ask(client, sess, a1)
    a2 = up(client, sess, frag, wav_bytes([N(57, 0.5), N(60, 0.5), N(64, 2.4, end_drift_cents=-5)])).json()["attempt"]["id"]
    assert ask(client, sess, a2)["interventions"][0]["verdict"] == "mejoró"
    client.delete(f"/api/attempts/{a2}")
    iv = client.get(f"/api/sessions/{sess['id']}").json()["interventions"]
    assert len(iv) == 1 and iv[0]["status"] == "active" and iv[0]["verdict"] == "" and iv[0]["evaluated_attempt_id"] is None
    a3 = up(client, sess, frag, wav_bytes([N(57, 0.5), N(60, 0.5), N(64, 2.4, end_drift_cents=-5)])).json()["attempt"]["id"]
    assert ask(client, sess, a3)["message"]["payload"]["evaluation"]["verdict"] == "mejoró"  # se vuelve a evaluar con la toma nueva


def test_D14_pedir_dos_veces_la_devolucion_es_idempotente(client):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    first, second = ask(client, sess, a1), ask(client, sess, a1)
    assert first["message"]["id"] == second["message"]["id"] and len(second["interventions"]) == 1
    forced = ask(client, sess, a1, force=True)
    assert forced["message"]["id"] != first["message"]["id"]
    assert [i["status"] for i in forced["interventions"]] == ["abandoned", "active"]


def test_el_mensaje_del_alumno_queda_antes_de_la_respuesta_y_no_se_duplica_en_el_contexto(client, settings):
    from test_teacher_agent import FakeLLM, final, open_session

    from vocalcoach.agent.teacher import Trigger, teacher_respond
    from vocalcoach.storage import db as m

    _, _, sess = api(client)
    turn = client.post(f"/api/sessions/{sess['id']}/messages", json={"text": "Hoy quiero trabajar los finales"}).json()
    assert turn["user_message"]["id"] < turn["message"]["id"]
    roles = [x["role"] for x in client.get(f"/api/sessions/{sess['id']}").json()["messages"]]
    assert roles == ["user", "teacher"]

    db, session = open_session(settings, sess["id"])
    db.add(m.Message(session_id=session.id, role="user", content="¿Y la afinación?"))
    db.commit()
    db.refresh(session)
    llm = FakeLLM([final(message="Vamos con eso.")])
    teacher_respond(db, settings, session, Trigger("message", text="¿Y la afinación?"), llm=llm)
    context = llm.calls[0]["messages"][0]["content"]
    assert context.count("¿Y la afinación?") == 1 and "Alumno: Hoy quiero trabajar los finales" in context
    db.close()


def test_los_rotulos_de_resaltado_no_se_cortan_a_mitad_de_palabra(client):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    reply = ask(client, sess, a1)["message"]["payload"]["reply"]
    label, full = reply["highlights"][0]["label"], reply["observations"][0]["statement"]
    assert len(full) > 60 and len(label) <= 61 and label.endswith("…")
    cut = label[:-1]
    assert full.startswith(cut) and not full[len(cut)].isalnum()  # el corte cae entre palabras


# ---------------------------------------------------------- pedidos adicionales


def test_sumar_vibrato_no_cuenta_como_empeorar():
    plain, vib = [N(60, 2.4)], [N(60, 2.4, vibrato_hz=5.5, vibrato_cents=35)]
    a = analyze(synth_voice(plain), SR, reference=ref_for(plain), analysis_id="a")
    b = analyze(synth_voice(vib, seed=1), SR, reference=ref_for(vib), analysis_id="b")
    assert b.notes[0].fast_variation_cents > a.notes[0].fast_variation_cents + 6  # la métrica sí sube...
    for x, y in ((a, b), (b, a)):
        cmp = compare_attempts(x, y)
        assert not [c for n in cmp.notes for c in n.changes if c.metric == "fast_variation_cents"]  # ...pero no se juzga
        ev = evaluate_target(Target(metric="core_cents", scope="note", ref_index=0), x, y)
        assert not [c for c in ev.side_effects + ev.also_improved if c.metric == "fast_variation_cents"]
    direct = evaluate_target(Target(metric="fast_variation_cents", scope="note", ref_index=0), a, b)
    assert direct.verdict == "no_medible" and "vibrato" in direct.reason


def test_el_progreso_incluye_el_titulo_de_cada_intervencion(client, settings):
    _, frag, sess = api(client, REF_TEXT)
    a1 = up(client, sess, frag, wav_bytes(TAKE)).json()["attempt"]["id"]
    ask(client, sess, a1)
    a2 = up(client, sess, frag, wav_bytes([N(57, 0.5), N(60, 0.5), N(64, 2.4, end_drift_cents=-5)])).json()["attempt"]["id"]
    ask(client, sess, a2)
    row = client.get("/api/progress").json()["interventions"][0]
    assert row["intervention_id"] == "sostener-mas-suave" and row["title"] == "Sostener más suave" and row["improved"] == 1

    from vocalcoach.progress.skill_model import compute_progress
    from vocalcoach.storage import db as m

    with m.get_sessionmaker(settings.database_url)() as db:
        assert compute_progress(db)["interventions"][0]["title"] == "sostener-mas-suave"  # sin catálogo queda el id


def test_nombres_de_nota_en_solfeo_y_en_cifrado():
    pairs = {"Do4": 60, "do4": 60, "C4": 60, "La3": 57, "A3": 57, "Do#4": 61, "DO♯4": 61, "Sib3": 58, "Bb3": 58, "Re♭4": 61, "Sol5": 79, "Fa#2": 42, "Mi4": 64, "Si3": 59, "b3": 59, "Solb4": 66}
    for name, midi in pairs.items():
        assert name_to_midi(name) == midi, name
    for bad in ("H4", "Do", "Dox4", "", "Sol"):
        with pytest.raises(ValueError):
            name_to_midi(bad)
    assert midi_to_name(60) == "C4"  # los nombres devueltos no cambian
    solfege = melody.parse_manual("La3:1 Si3:0.5 r:0.5 Do#4:2", bpm=120)
    letters = melody.parse_manual("A3:1 B3:0.5 r:0.5 C#4:2", bpm=120)
    assert solfege == letters and [n.midi for n in solfege] == [57, 59, 61]


def test_analyze_acepta_audio_estereo():
    y = synth_voice([N(60, 1.0, offset_cents=-30)])
    for stereo in (np.column_stack([y, y]), np.vstack([y, y])):
        a = analyze(stereo, SR)
        assert len(a.notes) == 1 and a.notes[0].core_cents == pytest.approx(-30, abs=4)
