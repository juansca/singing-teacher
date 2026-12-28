"""Eventos acústicos: hechos medidos y localizables, sin causas ni juicios.

Los umbrales están acá, juntos y con nombre, para poder revisarlos con docentes.
Un evento NO es un error: ``possibly_expressive`` marca los patrones que suelen ser
decisiones musicales (vibrato, portamento) y el agente decide qué hacer con ellos.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from .notes import SUSTAINED_S
from .schema import Event, NoteAnalysis, PhraseAnalysis

RELIABLE_CONF = 0.5
PITCH_DEV_CENTS = 25.0  # desvío sostenido del centro de la nota
WRONG_NOTE_CENTS = 150.0  # más cerca de otra nota que de la escrita
END_DRIFT_CENTS = 20.0
TAIL_DROP_CENTS = 40.0  # caída rápida en los últimos ~60 ms antes del corte
TENDENCY_DEAD_BAND_CENTS = 10.0  # por debajo de esto una nota no cuenta como "alta" ni "baja"
ONSET_GLIDE_CENTS = 35.0
ONSET_GLIDE_SETTLE_S = 0.08
INSTABILITY_SLOW_CENTS = 15.0
INSTABILITY_FAST_CENTS = 22.0
ENERGY_DROP_DB = -8.0
TIMING_DEV_S = 0.12
PHRASE_TENDENCY_CENTS = 20.0
PROGRESSIVE_DRIFT_CENTS = 30.0


def _signed(v: float) -> str:
    return "0" if round(v) == 0 else f"{v:+.0f}"


def _sev(value: float, lo: float, hi: float) -> float:
    return round(float(np.clip((abs(value) - lo) / (hi - lo), 0.0, 1.0)) * 0.7 + 0.3, 2)


def detect_events(notes: list[NoteAnalysis], phrases: list[PhraseAnalysis]) -> list[Event]:
    events: list[Event] = []

    def add(type_: str, n: Optional[NoteAnalysis], description: str, severity: float, **kw) -> None:
        span = kw.pop("span", None) or (n.start_s, n.end_s)
        events.append(
            Event(
                id=f"e{len(events) + 1}",
                type=type_,  # type: ignore[arg-type]
                note_id=n.id if n else None,
                phrase_id=kw.pop("phrase_id", n.phrase_id if n else None),
                start_s=round(span[0], 2),
                end_s=round(span[1], 2),
                severity=severity,
                confidence=kw.pop("confidence", n.confidence if n else 0.5),
                description=description,
                **kw,
            )
        )

    for n in notes:
        label = n.target_name or n.pitch_name or "?"
        ref = n.deviation_basis == "reference"
        if "fuera_de_la_toma" in n.flags:
            continue
        if "sin_voz" in n.flags or n.core_cents is None:
            if ref:
                add("note_missing", n, f"No se detectó voz en la nota {label} de la referencia.", 0.6, confidence=0.6, evidence={"voiced_coverage": n.voiced_coverage})
            continue
        if n.confidence < RELIABLE_CONF:
            add(
                "low_confidence",
                n,
                f"La medición de la nota {label} es poco confiable; sus valores no deberían usarse para corregir.",
                0.3,
                evidence={"confidence": n.confidence, "voiced_coverage": n.voiced_coverage, "duration_s": n.duration_s, "flags": n.flags},
            )
            continue

        core = n.core_cents
        if ref and abs(core) >= WRONG_NOTE_CENTS:
            add(
                "wrong_note",
                n,
                f"En lugar de {label} se cantó aproximadamente {n.pitch_name} ({core:+.0f} cents).",
                1.0,
                direction="flat" if core < 0 else "sharp",
                evidence={"core_cents": core, "sung": n.pitch_name, "target": n.target_name},
            )
        elif abs(core) >= PITCH_DEV_CENTS:
            basis = "de la referencia" if ref else "del semitono más cercano"
            add(
                "pitch_deviation",
                n,
                f"El centro de la nota {label} quedó {abs(core):.0f} cents {'por debajo' if core < 0 else 'por encima'} {basis}.",
                _sev(core, PITCH_DEV_CENTS, 70),
                direction="flat" if core < 0 else "sharp",
                evidence={"core_cents": core, "onset_cents": n.onset_cents, "end_cents": n.end_cents, "basis": n.deviation_basis},
            )

        vib = n.vibrato
        if vib and vib.present:
            add(
                "vibrato",
                n,
                f"Vibrato en {label}: {vib.rate_hz:.1f} Hz, ±{vib.extent_cents:.0f} cents.",
                0.3,
                possibly_expressive=True,
                evidence={"rate_hz": vib.rate_hz, "extent_cents": vib.extent_cents, "regularity": vib.regularity},
            )

        if n.duration_s >= SUSTAINED_S and n.drift_total_cents is not None and abs(n.drift_total_cents) >= END_DRIFT_CENTS:
            d = n.drift_total_cents
            add(
                "end_drift",
                n,
                f"En {label} la afinación {'bajó' if d < 0 else 'subió'} {abs(d):.0f} cents hacia el final (centro {_signed(core)}, final {_signed(n.end_cents)}).",
                _sev(d, END_DRIFT_CENTS, 60),
                direction="falling" if d < 0 else "rising",
                span=(n.end_s - min(0.4, n.duration_s / 3), n.end_s),
                evidence={
                    "core_cents": core,
                    "end_cents": n.end_cents,
                    "drift_total_cents": d,
                    "drift_cents_per_s": n.drift_cents_per_s,
                    "duration_s": n.duration_s,
                    "energy_end_drop_db": n.energy.end_drop_db if n.energy else None,
                },
            )

        elif (
            n.duration_s >= 0.5
            and n.tail_cents is not None
            and abs(n.tail_cents - core) >= TAIL_DROP_CENTS
            and not (vib and vib.present)
            and (n.energy is None or n.energy.end_drop_db > -15.0)
        ):
            d = n.tail_cents - core
            add(
                "end_drift",
                n,
                f"En {label} la afinación {'bajó' if d < 0 else 'subió'} unos {abs(d):.0f} cents de golpe justo antes del corte.",
                _sev(d, TAIL_DROP_CENTS, 90),
                direction="falling" if d < 0 else "rising",
                span=(max(n.start_s, n.end_s - 0.2), n.end_s),
                evidence={"core_cents": core, "end_cents": n.end_cents, "tail_cents": n.tail_cents, "drift_total_cents": n.drift_total_cents, "duration_s": n.duration_s, "fast": True},
            )

        if n.onset_cents is not None and n.settle_time_s is not None:
            glide = n.onset_cents - core
            if abs(glide) >= ONSET_GLIDE_CENTS and n.settle_time_s >= ONSET_GLIDE_SETTLE_S:
                add(
                    "onset_glide",
                    n,
                    f"El ataque de {label} empezó {abs(glide):.0f} cents {'por debajo' if glide < 0 else 'por encima'} y tardó {n.settle_time_s:.2f} s en llegar a la nota.",
                    _sev(glide, ONSET_GLIDE_CENTS, 120),
                    direction="from_below" if glide < 0 else "from_above",
                    possibly_expressive=True,
                    span=(n.start_s, n.start_s + max(0.15, n.settle_time_s)),
                    evidence={"onset_cents": n.onset_cents, "core_cents": core, "settle_time_s": n.settle_time_s},
                )

        if n.duration_s >= 0.5 and n.stability_cents is not None:
            slow = n.stability_cents >= INSTABILITY_SLOW_CENTS
            fast = (n.fast_variation_cents or 0) >= INSTABILITY_FAST_CENTS and not (vib and vib.present)
            if slow or fast:
                add(
                    "instability",
                    n,
                    f"La altura de {label} varió de forma irregular mientras se sostenía (variación lenta {n.stability_cents:.0f} cents, rápida {n.fast_variation_cents or 0:.0f} cents).",
                    _sev(max(n.stability_cents, (n.fast_variation_cents or 0) * 0.7), INSTABILITY_SLOW_CENTS, 45),
                    evidence={
                        "stability_cents": n.stability_cents,
                        "fast_variation_cents": n.fast_variation_cents,
                        "vibrato_present": bool(vib and vib.present),
                        "duration_s": n.duration_s,
                    },
                )

        if n.duration_s >= SUSTAINED_S and n.energy and n.energy.end_drop_db <= ENERGY_DROP_DB:
            add(
                "energy_decay",
                n,
                f"El nivel de {label} cayó {abs(n.energy.end_drop_db):.0f} dB en el tramo final.",
                _sev(n.energy.end_drop_db, 8, 20),
                possibly_expressive=True,
                span=(n.end_s - min(0.4, n.duration_s / 3), n.end_s),
                evidence={"end_drop_db": n.energy.end_drop_db, "slope_db_per_s": n.energy.slope_db_per_s},
            )

        if n.timing and n.timing.onset_dev_s is not None and abs(n.timing.onset_dev_s) >= TIMING_DEV_S:
            dev = n.timing.onset_dev_s
            add(
                "timing_deviation",
                n,
                f"La nota {label} entró {abs(dev):.2f} s {'tarde' if dev > 0 else 'antes'} respecto de la referencia.",
                _sev(dev, TIMING_DEV_S, 0.4),
                direction="late" if dev > 0 else "early",
                possibly_expressive=True,
                span=(n.start_s, n.start_s + 0.2),
                evidence={"onset_dev_s": round(dev, 3)},
            )

    by_id = {n.id: n for n in notes}
    for p in phrases:
        ns = [by_id[i] for i in p.note_ids if by_id[i].core_cents is not None and by_id[i].confidence >= RELIABLE_CONF]
        ns = [n for n in ns if abs(n.core_cents) < WRONG_NOTE_CENTS]
        if len(ns) < 3:
            continue
        cents = np.array([n.core_cents for n in ns])
        mean, median = float(cents.mean()), float(np.median(cents))
        conf = round(float(np.mean([n.confidence for n in ns])), 2)
        # Tendencia de la frase: la mediana (una sola nota muy corrida no la mueve) y que la
        # mayoría de las notas esté claramente del mismo lado.
        same_side = (np.sign(cents) == np.sign(median)) & (np.abs(cents) >= TENDENCY_DEAD_BAND_CENTS)
        if abs(median) >= PHRASE_TENDENCY_CENTS and same_side.mean() >= 0.7:
            add(
                "phrase_tendency",
                None,
                f"En la frase {p.index + 1} la mayoría de las notas quedaron {'bajas' if median < 0 else 'altas'} (mediana {median:+.0f} cents).",
                _sev(median, PHRASE_TENDENCY_CENTS, 60),
                direction="flat" if median < 0 else "sharp",
                phrase_id=p.id,
                span=(p.start_s, p.end_s),
                confidence=conf,
                evidence={"median_signed_cents": round(median, 1), "mean_signed_cents": round(mean, 1), "notes": len(ns), "notes_on_that_side": int(same_side.sum())},
            )
        if len(ns) >= 4:
            tt = np.array([n.start_s for n in ns])

            def fit(mask: np.ndarray) -> tuple[float, float]:
                slope, intercept = np.polyfit(tt[mask], cents[mask], 1)
                resid = cents[mask] - (slope * tt[mask] + intercept)
                ss_tot = float(((cents[mask] - cents[mask].mean()) ** 2).sum()) + 1e-9
                return float(slope * (tt[mask][-1] - tt[mask][0])), 1.0 - float((resid**2).sum()) / ss_tot

            everything = np.ones(len(ns), dtype=bool)
            change, r2 = fit(everything)
            # Tiene que ser una tendencia de la frase, no el efecto de una sola nota: debe
            # sostenerse (mismo sentido, al menos 20 cents) al quitar cualquier nota.
            robust = True
            for j in range(len(ns)):
                partial, _ = fit(everything & (np.arange(len(ns)) != j))
                if np.sign(partial) != np.sign(change) or abs(partial) < 20.0:
                    robust = False
                    break
            if abs(change) >= PROGRESSIVE_DRIFT_CENTS and r2 >= (0.5 if len(ns) >= 5 else 0.8) and robust:
                add(
                    "progressive_drift",
                    None,
                    f"A lo largo de la frase {p.index + 1} la afinación se fue {'yendo hacia abajo' if change < 0 else 'yendo hacia arriba'} unos {abs(change):.0f} cents.",
                    _sev(change, PROGRESSIVE_DRIFT_CENTS, 80),
                    direction="falling" if change < 0 else "rising",
                    phrase_id=p.id,
                    span=(p.start_s, p.end_s),
                    confidence=conf,
                    evidence={"change_cents": round(change, 1), "r2": round(r2, 2), "notes": len(ns)},
                )
    return events
