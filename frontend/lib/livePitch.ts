/**
 * Altura en vivo mientras se canta, para el carril de notas. Lógica pura.
 *
 * Es una guía visual, no la medición: la toma se analiza después en el backend.
 */

const FMIN = 65; // Do2
const FMAX = 1050; // Do6
const WINDOW = 1024;
/** Por debajo de este RMS (≈ −46 dBFS) se considera silencio. */
const SILENCE_RMS = 0.005;
/** Umbral de YIN: cuánto más chico, más exigente con que el sonido sea periódico. */
const THRESHOLD = 0.15;

/** Frecuencia fundamental (Hz) de un bloque de audio, o `null` si es silencio o no tiene altura clara (YIN). */
export function detectPitch(samples: Float32Array, sampleRate: number): number | null {
  const minLag = Math.floor(sampleRate / FMAX);
  const maxLag = Math.ceil(sampleRate / FMIN);
  if (samples.length < WINDOW + maxLag) return null;

  let energy = 0;
  for (let i = 0; i < WINDOW; i++) energy += samples[i] * samples[i];
  if (Math.sqrt(energy / WINDOW) < SILENCE_RMS) return null;

  // Diferencia normalizada por su media acumulada: el primer valle bajo el umbral es el período.
  const d = new Float32Array(maxLag + 1);
  let running = 0;
  let best = -1;
  for (let lag = 1; lag <= maxLag; lag++) {
    let sum = 0;
    for (let i = 0; i < WINDOW; i++) {
      const diff = samples[i] - samples[i + lag];
      sum += diff * diff;
    }
    running += sum;
    d[lag] = running > 0 ? (sum * lag) / running : 1;
    if (best < 0 && lag > minLag && d[lag - 1] < THRESHOLD && d[lag] >= d[lag - 1]) {
      best = lag - 1;
      break;
    }
  }
  if (best <= minLag) return null;

  // Interpolación parabólica entre los vecinos del valle.
  const a = d[best - 1];
  const b = d[best];
  const c = d[best + 1];
  const denom = a - 2 * b + c;
  const period = best + (denom !== 0 ? (0.5 * (a - c)) / denom : 0);
  return sampleRate / period;
}

export function hzToMidi(hz: number): number {
  return 69 + 12 * Math.log2(hz / 440);
}

/** Lleva `midi` a la octava más cercana a `target`: cantar una octava arriba o abajo no es un error. */
export function foldOctave(midi: number, target: number): number {
  return midi - 12 * Math.round((midi - target) / 12);
}
