"""Extracción real de la melodía desde el audio de una canción (lenta; necesita `make melody` y macOS).

La «canción» es SINTÉTICA: una voz de `say` sobre acordes y percusión generados. Demucs manda un tono
sintético al stem de instrumentos, así que hace falta una voz de verdad y no sirve `synth_voice`.
"""
from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

pytest.importorskip("demucs")
pytest.importorskip("swift_f0")
pytestmark = pytest.mark.skipif(shutil.which("say") is None, reason="necesita el comando `say` de macOS")

SR = 44100
VOICE_AT, START = 20.0, 17.0  # la voz entra 3 s después del inicio del fragmento


def test_melodia_de_la_voz_y_no_del_acompanamiento(tmp_path):
    from swift_f0 import SwiftF0, segment_notes

    from vocalcoach.melody import extract

    voice_path = tmp_path / "voz.wav"
    subprocess.run(["say", "-r", "100", "-o", voice_path, f"--data-format=LEI16@{SR}", "La la la, cantando una melodia larga para probar el extractor, la la la la la."], check=True)
    voice, _ = sf.read(voice_path, dtype="float32")
    song = np.zeros(int((VOICE_AT + 10) * SR) + len(voice), dtype=np.float32)
    song[int(VOICE_AT * SR) : int(VOICE_AT * SR) + len(voice)] = voice
    end = VOICE_AT + len(voice) / SR + 1
    t = np.arange(len(song)) / SR
    chord = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (130.8, 164.8, 196.0, 392.0)) / 4  # Do mayor, onda cuadrada
    drums = np.random.default_rng(0).standard_normal(len(t)) * (t % 0.5 < 0.05)
    backing = 0.5 * chord + 0.3 * drums
    mix = 0.5 * song / np.abs(song).max() + 0.5 * backing / np.abs(backing).max()
    sf.write(tmp_path / "cancion.wav", np.stack([mix, mix], axis=1), SR)

    notes = extract.notes_from_song(str(tmp_path / "cancion.wav"), START, end)

    def grid(notes):  # semitono que suena cada 10 ms del fragmento (nan = silencio)
        out = np.full(int((end - START) * 100), np.nan)
        for start, stop, midi in notes:
            out[int(start * 100) : int(stop * 100)] = midi
        return out

    clean = segment_notes(SwiftF0().detect(song[int(START * SR) : int(end * SR)], SR, extract.FMIN, extract.FMAX))
    expected = grid([(n.start, n.end, round(69 + 12 * np.log2(n.pitch_hz / 440))) for n in clean])
    got = grid(notes)
    sung = ~np.isnan(expected)
    assert notes[0][0] > VOICE_AT - START - 0.2, "inventa melodía donde solo hay acompañamiento"
    assert (~np.isnan(got[sung])).mean() > 0.85, "se pierde demasiada voz"
    assert (np.abs(got[sung] - expected[sung]) <= 1).mean() > 0.85, "las notas no coinciden con las de la voz sola"
    assert all(0 <= a < b <= end - START for a, b, _ in notes)

    with pytest.raises(extract.ReferenceError):  # el archivo termina antes del fragmento
        extract.notes_from_song(str(tmp_path / "cancion.wav"), 500, 510)
