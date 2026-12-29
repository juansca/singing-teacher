"""Melodía de referencia a partir del audio de la canción.

Separa la voz del acompañamiento (Demucs) y le mide la altura (SwiftF0). Es una
dependencia opcional (`make melody`): trae PyTorch y descarga ~80 MB de pesos la
primera vez. El resultado es una aproximación para practicar, no una transcripción
revisada: conviene escucharla con «Escuchar referencia» antes de usarla.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from .reference import ReferenceError

# Contexto a cada lado del fragmento: el separador y el estimador de altura rinden peor en los bordes,
# y la primera nota de una frase cae justo en el borde.
PAD_S = 1.0
# Rango de voz cantada (Do2–Do6): fuera de esto casi siempre es un error de octava o un instrumento.
FMIN, FMAX = 65.0, 1050.0
DOWNLOAD_ATTEMPTS = 3
BETWEEN_SEMITONES = 0.3  # a más de 30 cents del semitono más cercano, la nota está «entre dos»
JOIN_GAP_S = 0.25  # silencio máximo entre dos pedazos de la misma nota
MIN_NOTE_S = 0.06  # más corto que esto es un chasquido del estimador, no una nota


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
            notes.append((start, end, 69 + 12 * math.log2(n.pitch_hz / 440)))
    notes = tidy_notes(notes)
    if not notes:
        raise ReferenceError("No encontré voz cantada en ese tramo del audio.")
    return notes


def tidy_notes(notes: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Pasa las notas medidas (midi con decimales) a semitonos y limpia lo que no es melodía.

    Un cantante no canta sobre la grilla: entra desde abajo, cae al final de la frase y corta la nota en
    cada consonante. Sin esto, una nota sostenida sale en pedazos y una nota algo baja sale como su vecina.
    """
    if not notes:
        return []
    # Cuánto se canta cada nota (sin contar octavas), según las notas que cayeron claramente en un semitono.
    sung = [0.0] * 12
    for start, end, midi in notes:
        if abs(midi - round(midi)) < BETWEEN_SEMITONES:
            sung[round(midi) % 12] += end - start
    out: list[tuple[float, float, float]] = []
    for start, end, midi in notes:
        pitch = round(midi)
        # Una nota entre dos semitonos se redondea casi al azar: se queda con el vecino que más se canta en el tramo.
        if abs(midi - pitch) >= BETWEEN_SEMITONES:
            neighbour = pitch + 1 if midi > pitch else pitch - 1
            if sung[neighbour % 12] > sung[pitch % 12]:
                pitch = neighbour
        if out and out[-1][2] == pitch and start - out[-1][1] <= JOIN_GAP_S:
            out[-1] = (out[-1][0], end, float(pitch))  # la misma nota, cortada por una consonante
        else:
            out.append((start, end, float(pitch)))
    return [n for n in out if n[1] - n[0] >= MIN_NOTE_S]


def notes_from_video(video_id: str, cache_dir: Path, start_s: float, end_s: float) -> list[tuple[float, float, float]]:
    """Como ``notes_from_song`` pero con el audio del video de YouTube, que se baja una vez y queda en ``cache_dir``."""
    try:
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError
    except ImportError as e:
        raise MelodyUnavailable("Para sacar la melodía del video hay que instalar esa parte: corré «make melody» y reiniciá el backend.") from e
    # shortcut: sin ffmpeg solo se puede convertir con afconvert (macOS); en otro sistema, instalar ffmpeg.
    ffmpeg, afconvert = shutil.which("ffmpeg"), shutil.which("afconvert")
    if not (ffmpeg or afconvert):
        raise ReferenceError("Para leer el audio del video hace falta ffmpeg. Instalalo, o subí el archivo de audio de la canción.")
    m4a = cache_dir / f"{video_id}.m4a"
    if not m4a.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        # Con deno o node instalado yt-dlp usa el camino que YouTube soporta; sin ninguno igual prueba.
        opts = {"format": "bestaudio[ext=m4a]", "outtmpl": str(m4a), "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True, "js_runtimes": {"deno": {}, "node": {}}}
        for attempt in range(DOWNLOAD_ATTEMPTS):  # YouTube rechaza descargas cada tanto (403) y al reintentar anda
            try:
                with YoutubeDL(opts) as ydl:
                    ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
                break
            except DownloadError as e:
                if attempt == DOWNLOAD_ATTEMPTS - 1:
                    raise ReferenceError("No pude bajar el audio de ese video. Probá de nuevo en un rato o subí el archivo de audio de la canción.") from e
    with tempfile.NamedTemporaryFile(suffix=".wav") as wav:
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(m4a), wav.name] if ffmpeg else [afconvert, "-f", "WAVE", "-d", "LEI16", str(m4a), wav.name]
        if subprocess.run(cmd, capture_output=True).returncode != 0:
            m4a.unlink(missing_ok=True)  # descarga rota: que el próximo intento la vuelva a bajar
            raise ReferenceError("No pude leer el audio de ese video. Probá de nuevo o subí el archivo de audio de la canción.")
        return notes_from_song(wav.name, start_s, end_s)
