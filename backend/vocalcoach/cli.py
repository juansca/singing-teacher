"""Analiza un archivo de audio desde la terminal.

    python -m vocalcoach.cli toma.wav
    python -m vocalcoach.cli toma.wav --reference "A3:1 C4:1 E4:2" --bpm 90
    python -m vocalcoach.cli toma.wav --json > analisis.json
"""
from __future__ import annotations

import argparse
import json

from .acoustics.align import RefNote
from .acoustics.pipeline import analyze_file
from .melody.reference import parse_manual


def main() -> None:
    ap = argparse.ArgumentParser(description="Análisis acústico de una grabación de canto (WAV/FLAC/AIFF).")
    ap.add_argument("audio")
    ap.add_argument("--reference", help='Melodía de referencia, p. ej. "A3:1 B3:0.5 r:0.5 C#4:2"')
    ap.add_argument("--bpm", type=float, help="Si se indica, las duraciones de --reference son tiempos; si no, segundos")
    ap.add_argument("--json", action="store_true", help="Imprime la representación que recibe el LLM")
    args = ap.parse_args()

    ref = [RefNote(n.start_s, n.end_s, n.midi) for n in parse_manual(args.reference, args.bpm)] if args.reference else None
    a = analyze_file(args.audio, reference=ref, reference_source="manual" if ref else None, anchor_first_onset=True)
    if args.json:
        print(json.dumps(a.llm_overview(), ensure_ascii=False, indent=1))
        return
    q, s = a.quality, a.summary
    print(f"Duración {s.duration_s} s · calidad {q.level} · {s.n_notes} notas ({s.reliable_notes} confiables) · {s.n_phrases} frases")
    for w in q.warnings:
        print(f"  ! {w}")
    print(a.reference.note)
    print(f"\n{'nota':5} {'t (s)':>11} {'obj.':>5} {'cant.':>5} {'ataque':>7} {'centro':>7} {'final':>7} {'estab.':>7} {'vibrato':>12} {'conf.':>6}")
    for n in a.notes:
        vib = f"{n.vibrato.rate_hz:.1f}Hz ±{n.vibrato.extent_cents:.0f}" if n.vibrato and n.vibrato.present else "-"
        f = lambda v: "-" if v is None else f"{v:+.0f}"  # noqa: E731
        print(f"{n.id:5} {n.start_s:5.2f}-{n.end_s:5.2f} {n.target_name or '-':>5} {n.pitch_name or '-':>5} {f(n.onset_cents):>7} {f(n.core_cents):>7} {f(n.end_cents):>7} {f(n.stability_cents):>7} {vib:>12} {n.confidence:>6.2f}")
    print("\nEventos:" if a.events else "\nSin eventos.")
    for e in a.events:
        tag = " (posible recurso expresivo)" if e.possibly_expressive else ""
        print(f"  [{e.start_s:5.2f}-{e.end_s:5.2f}] {e.description}{tag}")


if __name__ == "__main__":
    main()
