/** Aritmética de sincronía entre el reproductor, la grabación y el fragmento. Lógica pura. */

export const DEFAULT_PREROLL_S = 2;
export const AUTO_STOP_TAIL_S = 0.7;
/** El backend rechaza tomas de más de 300 s; cortamos antes. */
export const MAX_TAKE_S = 290;
export const MIN_TAKE_S = 0.6;

/** Posición a la que se lleva el reproductor antes de grabar. */
export function recordSeekTime(fragmentStartS: number, prerollS: number = DEFAULT_PREROLL_S): number {
  return Math.max(0, fragmentStartS - Math.max(0, prerollS));
}

/**
 * `playback_offset_s`: tiempo del fragmento en t=0 de la grabación.
 * Negativo si la grabación empezó antes del inicio del fragmento (cuenta previa).
 */
export function playbackOffset(playerTimeAtRecordStartS: number, fragmentStartS: number): number {
  return Math.round((playerTimeAtRecordStartS - fragmentStartS) * 1000) / 1000;
}

export function shouldAutoStop(playerTimeS: number, fragmentEndS: number, tailS: number = AUTO_STOP_TAIL_S): boolean {
  return playerTimeS >= fragmentEndS + tailS;
}

/** Segundos enteros que faltan para el inicio del fragmento (0 = ya empezó). */
export function countIn(playerTimeS: number, fragmentStartS: number): number {
  const remaining = fragmentStartS - playerTimeS;
  return remaining > 0.05 ? Math.ceil(remaining) : 0;
}

/** Convierte tiempo de la toma a tiempo del video. */
export function takeTimeToVideoTime(takeTimeS: number, playbackOffsetS: number, fragmentStartS: number): number {
  return takeTimeS + playbackOffsetS + fragmentStartS;
}

export interface AlignInput {
  /** Inicio de la primera nota de la referencia, en tiempo de la toma. */
  firstReferenceStartS?: number | null;
  playbackOffsetS?: number | null;
  /** Inicio de la primera nota cantada. */
  firstNoteStartS?: number | null;
}

/**
 * Desplazamiento (s) que hay que sumarle al tiempo de la toma `b` para dibujarla
 * sobre el eje de la toma `a`. Prioridad: referencia común > sincronía con la
 * reproducción > primera nota cantada.
 */
export function alignmentShift(a: AlignInput, b: AlignInput): number {
  const num = (v: number | null | undefined): v is number => typeof v === "number" && Number.isFinite(v);
  const ms = (v: number) => Math.round(v * 1000) / 1000;
  if (num(a.firstReferenceStartS) && num(b.firstReferenceStartS)) return ms(a.firstReferenceStartS - b.firstReferenceStartS);
  if (num(a.playbackOffsetS) && num(b.playbackOffsetS)) return ms(b.playbackOffsetS - a.playbackOffsetS);
  if (num(a.firstNoteStartS) && num(b.firstNoteStartS)) return ms(a.firstNoteStartS - b.firstNoteStartS);
  return 0;
}
