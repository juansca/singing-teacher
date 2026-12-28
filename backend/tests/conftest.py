from __future__ import annotations

import io

import numpy as np
import pytest
import soundfile as sf

from vocalcoach.acoustics.synth import SynthNote, synth_voice


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    """Configuración aislada: datos en un directorio temporal y profesor básico (sin red)."""
    from vocalcoach import config

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TEACHER_MODE", "basic")
    config.get_settings.cache_clear()
    yield config.get_settings()
    config.get_settings.cache_clear()


@pytest.fixture()
def client(settings):
    from fastapi.testclient import TestClient

    from vocalcoach.api.app import app

    return TestClient(app)


def wav_bytes(notes: list[SynthNote], sr: int = 44100, **kw) -> bytes:
    """WAV de una toma SINTÉTICA, como el que sube la interfaz."""
    buf = io.BytesIO()
    sf.write(buf, synth_voice(notes, sr=sr, **kw), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def manual_reference(notes: list[SynthNote], lead: float = 0.3) -> str:
    """Texto de referencia (en segundos) equivalente a una secuencia sintética."""
    from vocalcoach.acoustics.features import midi_to_name

    parts = [f"r:{lead}"]
    for n in notes:
        parts.append(f"{midi_to_name(n.midi)}:{n.dur}")
        if n.gap_after:
            parts.append(f"r:{n.gap_after}")
    return " ".join(parts)
