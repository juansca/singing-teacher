import { midiToHz } from "./pitch";

export interface ToneNote {
  start_s: number;
  end_s: number;
  midi: number;
}

export interface TonePlayback {
  stop(): void;
  /** Se resuelve cuando termina de sonar o se detiene. */
  done: Promise<void>;
}

/** Toca las notas de la referencia con un oscilador, para verificarla de oído. */
export function playNotes(notes: ToneNote[]): TonePlayback {
  if (typeof AudioContext === "undefined" || notes.length === 0) return { stop: () => undefined, done: Promise.resolve() };
  const ctx = new AudioContext();
  const master = ctx.createGain();
  master.gain.value = 0.22;
  master.connect(ctx.destination);
  const lead = Math.min(...notes.map((n) => n.start_s));
  const t0 = ctx.currentTime + 0.08;
  let end = 0;
  for (const n of notes) {
    const start = t0 + (n.start_s - lead);
    const stop = t0 + (n.end_s - lead);
    if (stop <= start) continue;
    const osc = ctx.createOscillator();
    osc.type = "triangle";
    osc.frequency.value = midiToHz(n.midi);
    const gain = ctx.createGain();
    const attack = Math.min(0.02, (stop - start) / 4);
    const release = Math.min(0.05, (stop - start) / 3);
    gain.gain.setValueAtTime(0, start);
    gain.gain.linearRampToValueAtTime(1, start + attack);
    gain.gain.setValueAtTime(1, stop - release);
    gain.gain.linearRampToValueAtTime(0, stop);
    osc.connect(gain);
    gain.connect(master);
    osc.start(start);
    osc.stop(stop + 0.02);
    end = Math.max(end, stop - t0);
  }
  let finish: () => void = () => undefined;
  const done = new Promise<void>((resolve) => {
    finish = resolve;
  });
  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    clearTimeout(timer);
    void ctx.close().catch(() => undefined);
    finish();
  };
  const timer = setTimeout(close, (end + 0.25) * 1000);
  return { stop: close, done };
}
