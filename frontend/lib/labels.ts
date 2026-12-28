import type { EventType, Verdict } from "./types";

export const EVENT_LABELS: Record<EventType, string> = {
  pitch_deviation: "Nota desafinada",
  wrong_note: "Otra nota",
  end_drift: "Cambio de afinación al final",
  onset_glide: "Llegada deslizada",
  instability: "Altura inestable",
  vibrato: "Vibrato",
  energy_decay: "Caída de volumen al final",
  timing_deviation: "Entrada fuera de tiempo",
  note_missing: "Nota sin cantar",
  low_confidence: "Medición poco confiable",
  phrase_tendency: "Tendencia de la frase",
  progressive_drift: "Deriva progresiva",
};

/** Patrones que suelen ser recursos expresivos: nunca se muestran como errores. */
export const EXPRESSIVE_EVENTS: ReadonlySet<string> = new Set(["vibrato", "onset_glide", "energy_decay", "timing_deviation"]);

export function eventLabel(type: string): string {
  return (EVENT_LABELS as Record<string, string>)[type] ?? type;
}

export function isExpressive(type: string, flag?: boolean): boolean {
  return Boolean(flag) || EXPRESSIVE_EVENTS.has(type);
}

export const METRIC_LABELS: Record<string, string> = {
  core_cents: "Centro de la nota",
  end_cents: "Final de la nota",
  drift_total_cents: "Caída centro→final",
  onset_glide_cents: "Ataque vs. centro",
  stability_cents: "Estabilidad",
  fast_variation_cents: "Variación rápida",
  onset_dev_s: "Entrada",
  duration_s: "Duración",
  energy_end_drop_db: "Volumen al final",
  mean_abs_cents: "Desvío medio",
  mean_signed_cents: "Tendencia (signo)",
  pct_within_25_cents: "% a menos de 25 cents",
  ending_mean_drift_cents: "Deriva en finales",
  sustained_stability_cents: "Estabilidad en notas largas",
  onset_mean_cents: "Ataques",
  onset_timing_std_s: "Regularidad de entradas",
};

/** Magnitudes que nunca son negativas: se muestran sin signo. */
const UNSIGNED_METRICS: ReadonlySet<string> = new Set([
  "mean_abs_cents",
  "pct_within_25_cents",
  "stability_cents",
  "fast_variation_cents",
  "sustained_stability_cents",
  "onset_timing_std_s",
  "duration_s",
]);

export function isSignedMetric(metric: string): boolean {
  return !UNSIGNED_METRICS.has(metric);
}

export function metricLabel(metric: string): string {
  return METRIC_LABELS[metric] ?? metric;
}

export const VERDICT_LABELS: Record<Verdict, string> = {
  mejoró: "Mejoró",
  sin_cambio: "Sin cambio",
  empeoró: "Empeoró",
  no_medible: "No medible",
};

export const VERDICT_ICONS: Record<Verdict, string> = {
  mejoró: "↑",
  sin_cambio: "=",
  empeoró: "↓",
  no_medible: "?",
};

export function verdictLabel(v: string): string {
  return (VERDICT_LABELS as Record<string, string>)[v] ?? v;
}

/** Clase CSS del veredicto (el color nunca es la única señal: siempre va con texto). */
export function verdictClass(v: string): "good" | "bad" | "flat" | "muted" {
  if (v === "mejoró") return "good";
  if (v === "empeoró") return "bad";
  if (v === "sin_cambio") return "flat";
  return "muted";
}

/** La nota de la referencia quedó fuera de la grabación: no es un error del cantante. */
export const FLAG_NOT_RECORDED = "fuera_de_la_toma";
export const FLAG_OUT_OF_RANGE = "fuera_de_rango";

export const FLAG_LABELS: Record<string, string> = {
  [FLAG_NOT_RECORDED]: "No se grabó: quedó fuera de la toma",
  [FLAG_OUT_OF_RANGE]: "Fuera de rango",
};

export function isNotRecorded(note: { flags?: string[] } | null | undefined): boolean {
  return Boolean(note?.flags?.includes(FLAG_NOT_RECORDED));
}

export const QUALITY_LABELS: Record<string, string> = { alta: "Alta", media: "Media", baja: "Baja" };

export const SOURCE_LABELS: Record<string, string> = {
  manual: "notas escritas a mano",
  midi: "archivo MIDI",
  musicxml: "archivo MusicXML",
  grabación: "una grabación tuya",
  audio: "sacada del audio de la canción",
};

export const DIRECTION_LABELS: Record<string, string> = {
  flat: "por debajo",
  sharp: "por encima",
  falling: "bajando",
  rising: "subiendo",
  early: "antes de tiempo",
  late: "tarde",
  from_below: "desde abajo",
  from_above: "desde arriba",
};

export const TREND_LABELS: Record<string, string> = {
  mejorando: "Mejorando",
  empeorando: "Empeorando",
  estable: "Estable",
  "datos insuficientes": "Todavía hay pocos datos",
};
