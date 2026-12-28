"""Señales SINTÉTICAS para pruebas del motor acústico.

No son grabaciones de voz reales: son tonos armónicos con trayectorias de F0
controladas (desvío, deriva, vibrato, ataque desde abajo) para verificar que el
motor mide lo que se sintetizó. Todo lo que salga de acá debe rotularse como sintético.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class SynthNote:
    midi: float
    dur: float
    offset_cents: float = 0.0  # desvío constante
    end_drift_cents: float = 0.0  # cambio de afinación durante drift_portion final
    drift_portion: float = 0.3
    vibrato_hz: float = 0.0
    vibrato_cents: float = 0.0  # semi-amplitud
    scoop_cents: float = 0.0  # ataque desde abajo (negativo) o arriba (positivo)
    scoop_s: float = 0.12
    wobble_cents: float = 0.0  # inestabilidad lenta no periódica
    amp: float = 0.5
    end_fade_db: float = 0.0  # caída de nivel hacia el final
    gap_after: float = 0.0  # silencio posterior


def synth_voice(
    notes: list[SynthNote],
    sr: int = 44100,
    lead_silence: float = 0.3,
    tail_silence: float = 0.3,
    snr_db: Optional[float] = 40.0,
    seed: int = 0,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    f0_parts, amp_parts = [], []

    def silence(d: float) -> None:
        n = int(round(d * sr))
        f0_parts.append(np.full(n, 220.0))
        amp_parts.append(np.zeros(n))

    silence(lead_silence)
    for nt in notes:
        n = int(round(nt.dur * sr))
        tt = np.arange(n) / sr
        cents = np.full(n, nt.offset_cents)
        if nt.end_drift_cents:
            start = nt.dur * (1 - nt.drift_portion)
            ramp = np.clip((tt - start) / (nt.dur - start), 0, 1)
            cents = cents + nt.end_drift_cents * ramp
        if nt.vibrato_cents:
            cents = cents + nt.vibrato_cents * np.sin(2 * np.pi * nt.vibrato_hz * tt)
        if nt.scoop_cents:
            cents = cents + nt.scoop_cents * np.clip(1 - tt / nt.scoop_s, 0, 1)
        if nt.wobble_cents:
            # ruido lento (<3 Hz) no periódico
            k = max(4, int(nt.dur * 6))
            ctrl = rng.normal(0, nt.wobble_cents * 1.4, k)
            cents = cents + np.interp(tt, np.linspace(0, nt.dur, k), ctrl)
        f0_parts.append(440.0 * 2 ** ((nt.midi - 69 + cents / 100.0) / 12.0))
        env = np.ones(n) * nt.amp
        edge = int(0.02 * sr)
        env[:edge] *= np.linspace(0, 1, edge)
        env[-edge:] *= np.linspace(1, 0, edge)
        if nt.end_fade_db:
            start = nt.dur * 0.6
            ramp = np.clip((tt - start) / (nt.dur - start), 0, 1)
            env *= 10 ** (nt.end_fade_db * ramp / 20.0)
        amp_parts.append(env)
        if nt.gap_after:
            silence(nt.gap_after)
    silence(tail_silence)

    f0 = np.concatenate(f0_parts)
    amp = np.concatenate(amp_parts)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    y = np.zeros_like(phase)
    for k in range(1, 13):
        # caída ~1/k con un realce ancho cerca de 2,8 kHz (parecido a una vocal abierta)
        gain = (1.0 / k) * (1.0 + 1.5 * np.exp(-((k * f0 - 2800.0) / 900.0) ** 2))
        y += np.where(k * f0 < sr / 2, gain * np.sin(k * phase), 0.0)
    y = amp * y / 2.5
    if snr_db is not None:
        sig_rms = np.sqrt(np.mean(y[amp > 0] ** 2)) if np.any(amp > 0) else 0.1
        y = y + rng.normal(0, sig_rms / (10 ** (snr_db / 20.0)), y.size)
    return np.clip(y, -1, 1).astype(np.float32)
