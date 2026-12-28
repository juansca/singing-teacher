/** Utilidades de altura (MIDI, nombres de nota, cents). Lógica pura. */

const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

export function midiToName(midi: number): string {
  const m = Math.round(midi);
  return `${NAMES[((m % 12) + 12) % 12]}${Math.floor(m / 12) - 1}`;
}

export function isNatural(midi: number): boolean {
  return !NAMES[((Math.round(midi) % 12) + 12) % 12].includes("#");
}

export function midiToHz(midi: number): number {
  return 440 * Math.pow(2, (midi - 69) / 12);
}

export type CentsClass = "good" | "warn" | "off" | "neutral";

export const GOOD_CENTS = 25;
export const WARN_CENTS = 50;

/** Clasifica un desvío: ≤25 bien, ≤50 atención, >50 lejos; sin dato = neutro. */
export function centsClass(cents: number | null | undefined): CentsClass {
  if (cents === null || cents === undefined || !Number.isFinite(cents)) return "neutral";
  const a = Math.abs(cents);
  if (a <= GOOD_CENTS) return "good";
  if (a <= WARN_CENTS) return "warn";
  return "off";
}

/** Rango vertical [min, max] en MIDI con margen y un mínimo de semitonos visibles. */
export function pitchRange(values: Iterable<number | null | undefined>, pad = 1.5, minSpan = 7): [number, number] {
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of values) {
    if (v === null || v === undefined || !Number.isFinite(v)) continue;
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (lo === Infinity) return [55, 67];
  lo -= pad;
  hi += pad;
  const span = hi - lo;
  if (span < minSpan) {
    const extra = (minSpan - span) / 2;
    lo -= extra;
    hi += extra;
  }
  return [lo, hi];
}

/** Cada cuántos semitonos conviene rotular el eje según el alto disponible por semitono. */
export function labelStep(pxPerSemitone: number): 1 | 2 | 12 {
  if (pxPerSemitone >= 13) return 1;
  if (pxPerSemitone >= 6) return 2;
  return 12;
}

/** Índice de la nota (ordenadas por inicio) que contiene el instante `t`, o -1. */
export function noteIndexAt(notes: { start_s: number; end_s: number }[], t: number): number {
  for (let i = 0; i < notes.length; i++) {
    if (t >= notes[i].start_s && t <= notes[i].end_s) return i;
    if (notes[i].start_s > t) break;
  }
  return -1;
}
