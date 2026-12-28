import type { AttemptOut, Highlight, Intervention, Message } from "./types";

/**
 * Orden de lectura del hilo. El backend guarda el mensaje del alumno con la misma
 * marca de tiempo que la respuesta del profesor (y un id posterior), así que ante
 * un empate la pregunta va antes que la respuesta.
 */
export function orderMessages(messages: Message[]): Message[] {
  const rank = (m: Message) => (m.role === "user" ? 0 : m.role === "event" ? 1 : 2);
  return [...messages].sort((a, b) => {
    if (a.created_at !== b.created_at) return a.created_at < b.created_at ? -1 : 1;
    if (rank(a) !== rank(b) && (a.role === "user" || b.role === "user")) return rank(a) - rank(b);
    return a.id - b.id;
  });
}

/** Número de toma (1, 2, 3…) dentro de la sesión; 0 si no está. */
export function takeNumber(attempts: AttemptOut[], attemptId: number): number {
  return attempts.findIndex((a) => a.id === attemptId) + 1;
}

/** La consigna vigente de la sesión, si hay. */
export function activeIntervention(interventions: Intervention[]): Intervention | null {
  for (let i = interventions.length - 1; i >= 0; i--) {
    if (interventions[i].status === "active") return interventions[i];
  }
  return null;
}

/** Resaltados del profesor que apuntan a una toma (sin duplicados). */
export function highlightsFor(messages: Message[], attemptId: number): Highlight[] {
  const seen = new Set<string>();
  const out: Highlight[] = [];
  for (const m of messages) {
    if (m.role !== "teacher") continue;
    for (const h of m.payload?.reply?.highlights ?? []) {
      if (h.attempt_id !== attemptId) continue;
      const key = `${h.start_s}|${h.end_s}|${h.label}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(h);
    }
  }
  return out;
}

/** La devolución del profesor sobre una toma (la última, si hubiera varias). */
export function feedbackFor(messages: Message[], attemptId: number): Message | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === "teacher" && messages[i].attempt_id === attemptId) return messages[i];
  }
  return null;
}
