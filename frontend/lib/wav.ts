/** Codificación WAV (PCM 16 bits, mono) y medición de nivel. Lógica pura, sin APIs del navegador. */

export const WAV_HEADER_BYTES = 44;

export function totalSamples(chunks: Float32Array[]): number {
  let n = 0;
  for (const c of chunks) n += c.length;
  return n;
}

/** Convierte una muestra en [-1, 1] a entero de 16 bits con saturación. */
export function floatToInt16(sample: number): number {
  if (!Number.isFinite(sample)) return 0;
  const s = Math.max(-1, Math.min(1, sample));
  return Math.round(s < 0 ? s * 0x8000 : s * 0x7fff);
}

/** WAV mono de 16 bits a la frecuencia de muestreo dada, a partir de bloques Float32. */
export function encodeWav(chunks: Float32Array[], sampleRate: number): ArrayBuffer {
  const n = totalSamples(chunks);
  const dataBytes = n * 2;
  const buffer = new ArrayBuffer(WAV_HEADER_BYTES + dataBytes);
  const view = new DataView(buffer);
  const ascii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  const rate = Math.round(sampleRate);
  ascii(0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  view.setUint32(16, 16, true); // tamaño del bloque fmt
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true); // bytes por segundo
  view.setUint16(32, 2, true); // bytes por muestra (block align)
  view.setUint16(34, 16, true); // bits por muestra
  ascii(36, "data");
  view.setUint32(40, dataBytes, true);
  let offset = WAV_HEADER_BYTES;
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i++, offset += 2) view.setInt16(offset, floatToInt16(chunk[i]), true);
  }
  return buffer;
}

export function durationSeconds(chunks: Float32Array[], sampleRate: number): number {
  return sampleRate > 0 ? totalSamples(chunks) / sampleRate : 0;
}

/** Nivel RMS y pico de un bloque, en dBFS (−Infinity para silencio digital). */
export function blockLevel(chunk: Float32Array): { rmsDb: number; peakDb: number } {
  let sum = 0;
  let peak = 0;
  for (let i = 0; i < chunk.length; i++) {
    const v = chunk[i];
    sum += v * v;
    const a = Math.abs(v);
    if (a > peak) peak = a;
  }
  const rms = chunk.length ? Math.sqrt(sum / chunk.length) : 0;
  return { rmsDb: 20 * Math.log10(rms), peakDb: 20 * Math.log10(peak) };
}

/** Mapea dBFS a 0..1 para el vúmetro (piso en −60 dB). */
export function meterFraction(db: number, floorDb = -60): number {
  if (!Number.isFinite(db)) return 0;
  return Math.max(0, Math.min(1, (db - floorDb) / -floorDb));
}
