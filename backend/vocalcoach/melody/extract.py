"""Melodía de referencia a partir del audio de la canción.

Separa la voz del acompañamiento (Demucs) y le mide la altura (SwiftF0). Es una
dependencia opcional (`make melody`): trae PyTorch y descarga ~80 MB de pesos la
primera vez. El resultado es una aproximación para practicar, no una transcripción
revisada: conviene escucharla con «Escuchar referencia» antes de usarla.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .reference import ReferenceError

# Contexto a cada lado del fragmento: el separador y el estimador de altura rinden peor en los bordes,
# y la primera nota de una frase cae justo en el borde.
PAD_S = 1.0
# Rango de voz cantada (Do2–Do6): fuera de esto casi siempre es un error de octava o un instrumento.
FMIN, FMAX = 65.0, 1050.0


class MelodyUnavailable(Exception):
    """Falta instalar la dependencia opcional."""


@lru_cache(maxsize=1)
def _models():
    try:
        import torch
        from demucs.api import Separator
        from swift_f0 import SwiftF0
    except ImportError as e:
        raise MelodyUnavailable("Para sacar la melodía del audio de una canción hay que instalar esa parte: corré «make melody» y reiniciá el backend.") from e
    return Separator("htdemucs", device="mps" if torch.backends.mps.is_available() else "cpu"), SwiftF0()


def separate_vocals(path: str, start_s: float, end_s: float) -> tuple[np.ndarray, int, float]:
    """Voz sola (mono) de ``[start_s, end_s]`` del archivo, con contexto a los lados.

    Devuelve la señal, su frecuencia de muestreo y cuántos segundos de contexto quedaron antes de ``start_s``.
    """
    import sphn
    import torch
    from demucs.audio import convert_audio

    separator, _ = _models()
    lead = min(PAD_S, start_s)
    try:
        data, sr = sphn.read(path, start_sec=start_s - lead, duration_sec=end_s - start_s + lead + PAD_S)
    except Exception:  # sphn lanza errores distintos según el formato, el daño del archivo o si el tramo cae fuera
        data, sr = np.zeros((1, 0), dtype=np.float32), 1
    if data.shape[-1] < (lead + 0.5) * sr:
        raise ReferenceError(
            "No pude leer ese tramo del audio. Fijate que el archivo sea la canción completa (mp3, wav, flac u ogg) "
            "y, si empieza en otro momento que el video, ajustá «Desfase con el video»."
        )
    # shortcut: el stem trae coros y dobles junto con la voz principal; si la melodía salta a las armonías,
    # sumar un modelo «karaoke» (python-audio-separator) después de este paso.
    wav = convert_audio(torch.from_numpy(data), int(sr), separator.samplerate, separator.audio_channels)
    _, stems = separator.separate_tensor(wav)
    return stems["vocals"].mean(0).cpu().numpy(), separator.samplerate, lead


def notes_from_song(path: str, start_s: float, end_s: float) -> list[tuple[float, float, float]]:
    """Notas ``(inicio, fin, midi)`` de la voz en ``[start_s, end_s]`` del archivo, en segundos desde ``start_s``."""
    from swift_f0 import segment_notes

    vocals, sr, lead = separate_vocals(path, start_s, end_s)
    _, detector = _models()
    length = end_s - start_s
    notes = []
    for n in segment_notes(detector.detect(vocals, sr, FMIN, FMAX)):
        start, end = max(0.0, n.start - lead), min(length, n.end - lead)
        if end > start:
            notes.append((start, end, float(round(69 + 12 * math.log2(n.pitch_hz / 440)))))
    if not notes:
        raise ReferenceError("No encontré voz cantada en ese tramo del audio.")
    return notes
