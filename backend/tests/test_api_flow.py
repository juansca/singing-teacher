"""Recorrido completo del MVP por la API, con audio sintético y el profesor básico."""
from __future__ import annotations

from conftest import manual_reference, wav_bytes

from vocalcoach.acoustics.synth import SynthNote as N

PHRASE = [N(57, 0.5), N(60, 0.5), N(64, 2.4)]


def take(drift: float = 0.0, **kw) -> bytes:
    notes = [N(57, 0.5), N(60, 0.5), N(64, 2.4, end_drift_cents=drift, **kw)]
    return wav_bytes(notes)


def setup_song(client, with_reference=True):
    song = client.post("/api/songs", json={"title": "Canción de prueba", "youtube_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}).json()
    assert song["video_id"] == "dQw4w9WgXcQ"
    frag = client.post(f"/api/songs/{song['id']}/fragments", json={"label": "Estrofa 1", "start_s": 10, "end_s": 14}).json()
    if with_reference:
        r = client.post(f"/api/fragments/{frag['id']}/reference/text", json={"text": manual_reference(PHRASE)})
        assert r.status_code == 200 and [n["name"] for n in r.json()["notes"]] == ["A3", "C4", "E4"]
    sess = client.post("/api/sessions", json={"song_id": song["id"], "goal": ""}).json()
    return song, frag, sess


def upload(client, sess, frag, audio: bytes, offset=0.0):
    data = {"fragment_id": str(frag["id"])}
    if offset is not None:
        data["playback_offset_s"] = str(offset)
    r = client.post(f"/api/sessions/{sess['id']}/attempts", files={"audio": ("take.wav", audio, "audio/wav")}, data=data)
    assert r.status_code == 201, r.text
    return r.json()


def feedback(client, sess, attempt_id):
    r = client.post(f"/api/sessions/{sess['id']}/messages", json={"attempt_id": attempt_id})
    assert r.status_code == 200, r.text
    return r.json()


def test_ciclo_completo_observacion_intervencion_evaluacion(client):
    song, frag, sess = setup_song(client)

    # 1) primera toma: la nota larga cae al final
    a1 = upload(client, sess, frag, take(drift=-35))
    assert a1["analysis"]["reference"]["available"] and a1["attempt"]["event_counts"] == {"end_drift": 1}
    t1 = feedback(client, sess, a1["attempt"]["id"])
    reply = t1["message"]["payload"]["reply"]
    assert t1["message"]["payload"]["mode"] == "basic"
    assert "bajó" in reply["message"] and reply["next_step"]["type"] == "repeat"
    assert reply["observations"][0]["source"] == "e1" and reply["highlights"][0]["start_s"] > 2.5
    active = [i for i in t1["interventions"] if i["status"] == "active"]
    assert len(active) == 1 and active[0]["skill_id"] == "sustained-notes" and active[0]["target"]["metric"] == "drift_total_cents"

    # 2) segunda toma: la caída casi desaparece -> la intervención se evalúa como mejora
    a2 = upload(client, sess, frag, take(drift=-5))
    t2 = feedback(client, sess, a2["attempt"]["id"])
    ev = t2["message"]["payload"]["evaluation"]
    assert ev["verdict"] == "mejoró" and ev["result"]["before"] < -20
    assert "Mejoró" in t2["message"]["content"]
    assert [i["verdict"] for i in t2["interventions"] if i["status"] == "evaluated"] == ["mejoró"]

    # 3) comparación numérica y persistencia
    cmp = client.get("/api/compare", params={"before": a1["attempt"]["id"], "after": a2["attempt"]["id"]}).json()
    assert cmp["events_resolved"] and not cmp["events_new"]
    detail = client.get(f"/api/sessions/{sess['id']}").json()
    assert [m["role"] for m in detail["messages"]] == ["event", "teacher", "event", "teacher"]
    assert len(detail["attempts"]) == 2
    prog = client.get("/api/progress").json()
    assert prog["attempts_considered"] == 2 and prog["interventions"][0]["improved"] == 1


def test_empeora_y_cambia_de_estrategia(client):
    _, frag, sess = setup_song(client)
    a1 = upload(client, sess, frag, take(drift=-30))
    first = feedback(client, sess, a1["attempt"]["id"])["interventions"][-1]["catalog_id"]
    a2 = upload(client, sess, frag, take(drift=-55))
    t2 = feedback(client, sess, a2["attempt"]["id"])
    assert t2["message"]["payload"]["evaluation"]["verdict"] == "empeoró"
    assert "más lejos" in t2["message"]["content"]
    second = [i for i in t2["interventions"] if i["status"] == "active"][0]["catalog_id"]
    assert second != first  # no insiste con la consigna que empeoró


def test_vibrato_no_se_corrige(client):
    _, frag, sess = setup_song(client)
    a = upload(client, sess, frag, take(vibrato_hz=5.5, vibrato_cents=45))
    t = feedback(client, sess, a["attempt"]["id"])
    assert a["attempt"]["event_counts"] == {"vibrato": 1}
    assert t["message"]["payload"]["reply"]["next_step"]["type"] == "advance"
    assert "vibrato" in t["message"]["content"] and not t["interventions"]


def test_sin_referencia_sigue_funcionando_y_lo_avisa(client):
    _, frag, sess = setup_song(client, with_reference=False)
    a = upload(client, sess, frag, take(drift=-35), offset=None)
    assert not a["analysis"]["reference"]["available"]
    t = feedback(client, sess, a["attempt"]["id"])
    assert "Sin melodía de referencia" in t["message"]["content"]
    assert t["interventions"][0]["target"]["note_index"] == 2


def test_toma_ruidosa_pide_repetir(client):
    _, frag, sess = setup_song(client)
    a = upload(client, sess, frag, wav_bytes(PHRASE, snr_db=0))
    t = feedback(client, sess, a["attempt"]["id"])
    assert t["message"]["payload"]["reply"]["next_step"]["type"] == "rerecord" and not t["interventions"]


def test_referencia_desde_grabacion_y_a_capela(client):
    _, frag, sess = setup_song(client, with_reference=False)
    a = upload(client, sess, frag, wav_bytes(PHRASE))
    r = client.post(f"/api/fragments/{frag['id']}/reference/from-attempt/{a['attempt']['id']}")
    assert [n["name"] for n in r.json()["notes"]] == ["A3", "C4", "E4"]
    # a capela (sin offset), una octava abajo y con otra demora inicial
    low = wav_bytes([N(45, 0.5), N(48, 0.5, offset_cents=-40), N(52, 2.4)], lead_silence=1.0)
    b = upload(client, sess, frag, low, offset=None)
    assert b["analysis"]["reference"]["transposition_semitones"] == -12
    assert abs(b["analysis"]["notes"][1]["core_cents"] + 40) < 6


def test_referencia_desde_el_audio_de_la_cancion(client, monkeypatch):
    from vocalcoach.melody import extract

    _, frag, _ = setup_song(client, with_reference=False)  # fragmento de 10 a 14 s
    windows = []

    def fake(path, start_s, end_s):
        assert path.endswith(".mp3")
        windows.append((start_s, end_s))
        return [(0.2, 0.9, 57.0), (0.9, 1.5, 60.0)]

    monkeypatch.setattr(extract, "notes_from_song", fake)
    url = f"/api/fragments/{frag['id']}/reference/file"
    song = {"file": ("Cancion.MP3", b"audio", "audio/mpeg")}
    # el video tiene 2 s de introducción que el archivo no tiene: se analiza de 8 a 12 s del archivo
    r = client.post(url, files=song, data={"offset_s": "2", "transpose": "-12"})
    assert r.status_code == 200, r.text
    assert windows == [(8.0, 12.0)]
    assert r.json()["source"] == "audio" and [(n["name"], n["start_s"]) for n in r.json()["notes"]] == [("A2", 0.2), ("C3", 0.9)]
    assert client.post(url, files=song, data={"offset_s": "11"}).status_code == 422  # el fragmento caería antes del inicio del archivo

    def missing(*a):
        raise extract.MelodyUnavailable("corré «make melody»")

    monkeypatch.setattr(extract, "notes_from_song", missing)
    r = client.post(url, files=song)
    assert r.status_code == 503 and "make melody" in r.json()["detail"]
    assert client.get(url.removesuffix("/file")).json()["source"] == "audio"  # un intento fallido no pisa la referencia


def test_referencia_desde_el_video(client, monkeypatch, settings):
    from vocalcoach.melody import extract

    _, frag, _ = setup_song(client, with_reference=False)  # fragmento de 10 a 14 s
    calls = []
    monkeypatch.setattr(extract, "notes_from_video", lambda *a: calls.append(a) or [(0.2, 0.9, 57.0)])
    url = f"/api/fragments/{frag['id']}/reference/from-video"
    r = client.post(url)
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "audio" and r.json()["notes"][0]["name"] == "A3"
    (video_id, cache_dir, start, end), = calls
    assert len(video_id) == 11 and cache_dir == settings.data_dir / "songs" and (start, end) == (10.0, 14.0)

    def fails(*a):
        raise extract.ReferenceError("No pude bajar el audio de ese video.")

    monkeypatch.setattr(extract, "notes_from_video", fails)
    assert client.post(url).status_code == 422


def test_mensajes_del_alumno_en_modo_basico(client):
    _, _, sess = setup_song(client)
    t = client.post(f"/api/sessions/{sess['id']}/messages", json={"text": "Hoy quiero trabajar los finales de frase"}).json()
    assert t["user_message"]["role"] == "user"
    assert client.get(f"/api/sessions/{sess['id']}").json()["session"]["goal"].startswith("Hoy quiero")
    client.post(f"/api/sessions/{sess['id']}/messages", json={"text": "Mi profesor me pidió mejorar el apoyo respiratorio"})
    assert client.get("/api/profile").json()["teacher_indications"] == ["Mi profesor me pidió mejorar el apoyo respiratorio"]


def test_privacidad_borrado(client, settings):
    _, frag, sess = setup_song(client)
    a = upload(client, sess, frag, take())["attempt"]["id"]
    assert client.get(f"/api/attempts/{a}/audio").status_code == 200
    assert client.delete(f"/api/attempts/{a}", params={"audio_only": True}).status_code == 204
    assert client.get(f"/api/attempts/{a}/audio").status_code == 404
    assert client.get(f"/api/attempts/{a}").json()["attempt"]["has_audio"] is False  # las métricas quedan
    assert client.delete(f"/api/sessions/{sess['id']}").status_code == 204
    assert client.get(f"/api/attempts/{a}").status_code == 404
    assert not list(settings.analysis_dir.glob("*"))
    assert client.delete("/api/data").status_code == 204 and client.get("/api/songs").json() == []


def test_validaciones(client):
    _, frag, sess = setup_song(client)
    r = client.post(f"/api/sessions/{sess['id']}/attempts", files={"audio": ("x.wav", b"no es audio", "audio/wav")}, data={"fragment_id": str(frag["id"])})
    assert r.status_code == 422
    assert client.post("/api/songs", json={"title": "x", "youtube_url": "https://example.com/nada"}).status_code == 422
    assert client.post(f"/api/fragments/{frag['id']}/reference/text", json={"text": "H9:1"}).status_code == 422
    assert client.get("/api/health").json()["teacher_mode"] == "basic"
