/** Salida de audio de la voz del profesor y de los tonos de aviso (un solo AudioContext). */

let ctx: AudioContext | null = null;

export function outputContext(): AudioContext {
  if (!ctx || ctx.state === "closed") ctx = new AudioContext();
  return ctx;
}

/** Hay que llamarla desde un gesto del usuario (clic) para que el navegador permita reproducir después. */
export async function unlockAudio(): Promise<void> {
  if (typeof AudioContext === "undefined") return;
  const c = outputContext();
  if (c.state === "suspended") await c.resume().catch(() => undefined);
}

/** Reproduce un buffer y se resuelve al terminar o al cancelar (corta en el acto). */
export function playBuffer(buffer: AudioBuffer, signal: AbortSignal): Promise<void> {
  return new Promise<void>((resolve) => {
    if (signal.aborted) {
      resolve();
      return;
    }
    const c = outputContext();
    const source = c.createBufferSource();
    source.buffer = buffer;
    source.connect(c.destination);
    const stop = () => {
      try {
        source.stop();
      } catch {
        /* ya había terminado */
      }
      source.disconnect();
      resolve();
    };
    signal.addEventListener("abort", stop, { once: true });
    source.onended = () => {
      signal.removeEventListener("abort", stop);
      source.disconnect();
      resolve();
    };
    if (c.state === "suspended") void c.resume().catch(() => undefined);
    source.start();
  });
}

/** Tono corto de confirmación de un comando de voz (dos notas ascendentes). */
export function playAckTone(): void {
  if (typeof AudioContext === "undefined") return;
  const c = outputContext();
  if (c.state === "suspended") void c.resume().catch(() => undefined);
  const t0 = c.currentTime + 0.01;
  const gain = c.createGain();
  gain.connect(c.destination);
  gain.gain.setValueAtTime(0, t0);
  gain.gain.linearRampToValueAtTime(0.14, t0 + 0.015);
  gain.gain.setValueAtTime(0.14, t0 + 0.15);
  gain.gain.linearRampToValueAtTime(0, t0 + 0.2);
  const osc = c.createOscillator();
  osc.type = "sine";
  osc.frequency.setValueAtTime(660, t0);
  osc.frequency.setValueAtTime(880, t0 + 0.09);
  osc.connect(gain);
  osc.start(t0);
  osc.stop(t0 + 0.22);
  osc.onended = () => {
    osc.disconnect();
    gain.disconnect();
  };
}
