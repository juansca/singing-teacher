"""Voz local: preparación del texto, endpoints y (si los modelos están descargados) ida y vuelta real."""
from __future__ import annotations

import io

import pytest
import soundfile as sf

from vocalcoach.config import REPO_ROOT
from vocalcoach.voice.engine import LocalVoice
from vocalcoach.voice.text import split_sentences, spoken_text

MODELS = REPO_ROOT / "data" / "models"


def test_texto_para_leer_en_voz_alta():
    t = spoken_text("**¡Bien!** El E4 bajó -29 cents → probá el C#4 y el Bb3 a 5,6 Hz (±50, 100%) 🎵")
    assert "mi" in t and "do sostenido" in t and "si bemol" in t
    assert "menos 29" in t and "5 coma 6 hercios" in t and "por ciento" in t
    assert not any(c in t for c in "*→±%🎵#")
    assert spoken_text("Entró 2 s tarde") == "Entró 2 segundos tarde"


def test_division_en_oraciones():
    s = split_sentences("¡Muy buena toma! El final bajó unos 30 cents. ¿Lo buscaste? Probemos de nuevo.")
    assert s == ["¡Muy buena toma!", "El final bajó unos 30 cents.", "¿Lo buscaste?", "Probemos de nuevo."]
    long = split_sentences("palabra, " * 80)
    assert all(len(x) <= 240 for x in long) and len(long) > 1


def test_sin_modelos_la_api_lo_informa(client):
    st = client.get("/api/voice").json()
    assert st["tts"]["ready"] is False and st["stt"]["ready"] is False
    assert client.post("/api/voice/speak", json={"text": "hola"}).status_code == 503
    assert client.post("/api/voice/sentences", json={"text": "Hola. Chau."}).json() == {"sentences": ["Hola.", "Chau."]}
    assert client.post("/api/voice/speak", json={"text": ""}).status_code == 422


@pytest.mark.skipif(not (MODELS / "piper").exists(), reason="modelos de voz no descargados (python -m vocalcoach.voice.setup)")
def test_ida_y_vuelta_sintesis_y_reconocimiento(settings):
    voice = LocalVoice(settings)
    voice.dir = MODELS
    st = voice.status()
    if not (st["tts"]["ready"] and st["stt"]["ready"]):
        pytest.skip("voz o modelo de reconocimiento configurados no están descargados")
    wav = voice.speak("Hoy quiero trabajar la afinación de esta frase.")
    y, sr = sf.read(io.BytesIO(wav))
    assert sr == 22050 and 1.5 < len(y) / sr < 6
    heard = voice.transcribe(wav)
    assert "afinación" in heard["text"].lower() and not heard["no_speech"]
    silence = io.BytesIO()
    sf.write(silence, [0.0] * 32000, 16000, format="WAV")
    assert voice.transcribe(silence.getvalue())["no_speech"] is True  # el silencio no se "transcribe" como una frase inventada
