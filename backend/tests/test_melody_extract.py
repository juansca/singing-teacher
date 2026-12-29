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


def test_la_descarga_del_video_se_reintenta_y_queda_guardada(tmp_path, monkeypatch):
    yt_dlp = pytest.importorskip("yt_dlp")
    from vocalcoach.melody import extract

    downloads = []

    class FakeYDL:
        def __init__(self, opts):
            self.target = opts["outtmpl"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def download(self, urls):
            downloads.append(urls[0])
            if len(downloads) < 3:
                raise yt_dlp.utils.DownloadError("HTTP Error 403: Forbidden")
            open(self.target, "wb").write(b"m4a")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(extract.shutil, "which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None)
    monkeypatch.setattr(extract.subprocess, "run", lambda cmd, **kw: type("R", (), {"returncode": 0})())
    monkeypatch.setattr(extract, "notes_from_song", lambda path, a, b: [(a, b, 60.0)])

    assert extract.notes_from_video("abcdefghijk", tmp_path, 1.0, 2.0) == [(1.0, 2.0, 60.0)]
    assert len(downloads) == 3 and downloads[0].endswith("v=abcdefghijk")
    extract.notes_from_video("abcdefghijk", tmp_path, 1.0, 2.0)
    assert len(downloads) == 3  # la segunda vez usa el audio guardado

    def always_403(self, urls):
        raise yt_dlp.utils.DownloadError("HTTP Error 403: Forbidden")

    monkeypatch.setattr(FakeYDL, "download", always_403)
    with pytest.raises(extract.ReferenceError, match="No pude bajar"):
        extract.notes_from_video("zzzzzzzzzzz", tmp_path, 1.0, 2.0)


def test_tidy_notes_une_pedazos_y_decide_las_notas_dudosas():
    from vocalcoach.melody.extract import tidy_notes

    measured = [
        (0.0, 0.5, 57.0), (0.6, 1.0, 57.2),  # La cortado por una consonante -> una sola nota
        (1.1, 1.5, 59.1), (1.6, 2.0, 64.0),
        (3.6, 4.2, 51.4),  # entre Re# y Mi: Mi se canta en el tramo y Re# no -> Mi
        (4.3, 4.34, 45.0),  # chasquido de 40 ms
        (4.5, 5.0, 53.1),  # Fa bien afinado: se conserva
        (5.2, 5.6, 60.6),  # entre Do y Do#, pero ninguno se canta más que el otro: queda el redondeo
        (6.0, 6.5, 57.0),  # el mismo La después de un silencio largo: nota aparte
    ]
    tidy = [(round(s, 1), round(e, 1), m) for s, e, m in tidy_notes(measured)]
    assert tidy == [(0.0, 1.0, 57.0), (1.1, 1.5, 59.0), (1.6, 2.0, 64.0), (3.6, 4.2, 52.0), (4.5, 5.0, 53.0), (5.2, 5.6, 61.0), (6.0, 6.5, 57.0)]
    assert tidy_notes([]) == []
