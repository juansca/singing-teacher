"""Mediciones directas por frame: F0, sonoridad, energía y espectro."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

SR = 22050
HOP = 256
FRAME = 2048
FPS = SR / HOP
FMIN = 65.0  # ~C2
FMAX = 1500.0  # ~F#6
MIN_SILENCE_FRAMES = 13  # ~150 ms: un tramo sin voz más corto es una transición, no silencio
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_name(midi: float) -> str:
    m = int(round(midi))
    return f"{NOTE_NAMES[m % 12]}{m // 12 - 1}"


_NOTE_RE = re.compile(r"^(do|re|mi|fa|sol|la|si|[a-g])([#b♯♭]*)(-?\d+)$", re.IGNORECASE)
_SEMITONES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11, "do": 0, "re": 2, "mi": 4, "fa": 5, "sol": 7, "la": 9, "si": 11}


def name_to_midi(name: str) -> int:
    """Nombre de nota -> MIDI. Acepta cifrado (``C#4``, ``Bb3``) y solfeo (``Do#4``, ``Sib3``).

    La octava es la científica en los dos casos: Do4 = C4 = 60 (el do central).
    """
    m = _NOTE_RE.match(name.strip())
    if not m:
        raise ValueError(f"nombre de nota inválido: {name!r}")
    acc = sum(1 if ch in "#♯" else -1 for ch in m.group(2))
    return (int(m.group(3)) + 1) * 12 + _SEMITONES[m.group(1).lower()] + acc


def hz_to_midi(hz: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return 69.0 + 12.0 * np.log2(hz / 440.0)


@dataclass
class Frames:
    t: np.ndarray
    midi: np.ndarray  # NaN donde no hay voz
    voiced_prob: np.ndarray
    rms_db: np.ndarray
    centroid_hz: np.ndarray
    hf_ratio: np.ndarray
    duration_s: float
    snr_db: Optional[float]
    clipping_fraction: float
    peak_db: float  # nivel alto de referencia (p95 de frames con voz)
    # Energía en f0 y 3·f0 respecto de 2·f0 y 4·f0 (dB). Muy negativo = el F0 detectado
    # probablemente sea la octava inferior de la nota real.
    odd_even_db: Optional[np.ndarray] = None

    @property
    def voiced(self) -> np.ndarray:
        return ~np.isnan(self.midi)


def load_audio(path: str) -> tuple[np.ndarray, int]:
    """Lee un archivo de audio (WAV/FLAC/OGG) y lo devuelve mono a SR."""
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return y, SR


def extract_frames(y: np.ndarray, sr: int = SR) -> Frames:
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    y = np.asarray(y, dtype=np.float32)
    if y.size < FRAME:
        y = np.pad(y, (0, FRAME - y.size))
    clipping = float(np.mean(np.abs(y) >= 0.985))
    # Sin componente continua ni subgraves: un offset de la placa de audio no es "ruido de fondo".
    y = y - float(np.mean(y))
    if y.size > 64:
        y = sosfiltfilt(butter(2, 40.0, btype="highpass", fs=SR, output="sos"), y).astype(np.float32)

    # pYIN decide sonoridad y octava (robusto); su salida está cuantizada a 10 cents.
    f0_pyin, voiced_flag, voiced_prob = librosa.pyin(
        y, fmin=FMIN, fmax=FMAX, sr=SR, frame_length=FRAME, hop_length=HOP, fill_na=np.nan
    )
    # YIN da una estimación continua (interpolación parabólica): se usa para afinar
    # el valor cuando coincide con pYIN, así la resolución no queda limitada a 10 cents.
    f0_yin = librosa.yin(y, fmin=FMIN, fmax=FMAX, sr=SR, frame_length=FRAME, hop_length=HOP)
    midi_pyin = hz_to_midi(f0_pyin)
    midi_yin = hz_to_midi(f0_yin)
    agree = np.abs(midi_yin - midi_pyin) < 0.5
    midi = np.where(agree, midi_yin, midi_pyin)

    spec = np.abs(librosa.stft(y, n_fft=FRAME, hop_length=HOP)) ** 2
    freqs = librosa.fft_frequencies(sr=SR, n_fft=FRAME)
    total = spec.sum(axis=0) + 1e-12
    centroid = (spec * freqs[:, None]).sum(axis=0) / total
    hf_ratio = spec[freqs >= 2000.0].sum(axis=0) / total
    rms = librosa.feature.rms(y=y, frame_length=FRAME, hop_length=HOP)[0]
    rms_db = 20.0 * np.log10(rms + 1e-9)

    n = min(len(midi), len(rms_db), spec.shape[1])
    midi, voiced_flag, voiced_prob = midi[:n], voiced_flag[:n], voiced_prob[:n]
    rms_db, centroid, hf_ratio = rms_db[:n], centroid[:n], hf_ratio[:n]

    # Puerta de energía: lo que está muy por debajo del nivel de canto no se trata como voz
    # (pYIN a veces marca como sonoro el ruido de sala).
    voiced = voiced_flag & ~np.isnan(midi)
    level = float(np.percentile(rms_db[voiced], 95)) if voiced.any() else float(rms_db.max())
    voiced &= rms_db > level - 38.0
    midi = np.where(voiced, midi, np.nan)

    snr = None
    peak_db = float(rms_db.max())
    if voiced.any():
        peak_db = float(np.percentile(rms_db[voiced], 95))
        # El piso de ruido se mide solo en silencios de verdad: los frames sin voz entre dos
        # notas ligadas son transiciones a todo volumen y lo falsearían.
        silent = np.zeros(n, dtype=bool)
        edges = np.flatnonzero(np.diff(np.concatenate(([0], (~voiced).astype(int), [0]))))
        for a, b in zip(edges[::2], edges[1::2]):
            if b - a >= MIN_SILENCE_FRAMES:
                silent[a + 4 : b - 4] = True
        if silent.sum() >= 10:
            snr = float(np.median(rms_db[voiced]) - np.percentile(rms_db[silent], 20))

    # Indicador de error de octava: energía en los armónicos impares del F0 detectado.
    hz = 440.0 * 2 ** ((np.nan_to_num(midi, nan=69.0) - 69) / 12)
    cols = np.arange(n)

    def band(k: int) -> np.ndarray:
        b = np.clip(np.round(k * hz / (SR / FRAME)).astype(int), 1, spec.shape[0] - 2)
        return np.maximum.reduce([spec[b - 1, cols], spec[b, cols], spec[b + 1, cols]])

    odd_even = 10.0 * np.log10((band(1) + band(3) + 1e-12) / (band(2) + band(4) + 1e-12))
    odd_even = np.where(voiced, odd_even, np.nan)

    return Frames(
        t=librosa.frames_to_time(np.arange(n), sr=SR, hop_length=HOP),
        midi=midi,
        voiced_prob=np.nan_to_num(voiced_prob, nan=0.0),
        rms_db=rms_db,
        centroid_hz=centroid,
        hf_ratio=hf_ratio,
        duration_s=float(len(y) / SR),
        snr_db=snr,
        clipping_fraction=clipping,
        peak_db=peak_db,
        odd_even_db=odd_even,
    )
