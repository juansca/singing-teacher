/**
 * Micrófono para VOZ HABLADA (dictado y modo conversación). Usa cancelación de eco,
 * supresión de ruido y ganancia automática: lo contrario del grabador de tomas
 * (`recorder.ts`), que captura el canto sin procesar. Son dos caminos separados.
 */
import { rmsToDb } from "./vad";

export class SpeechMicError extends Error {}

export class SpeechMic {
  /** Recibe cada bloque de ~21 ms con su nivel en dBFS. */
  onFrame: ((samples: Float32Array, levelDb: number) => void) | null = null;

  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private node: AudioWorkletNode | null = null;
  private opening: Promise<void> | null = null;
  private generation = 0;

  static supported(): boolean {
    return typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia) && typeof AudioContext !== "undefined" && typeof AudioWorkletNode !== "undefined";
  }

  get isOpen(): boolean {
    return this.node !== null;
  }

  get sampleRate(): number {
    return this.ctx?.sampleRate ?? 48000;
  }

  open(): Promise<void> {
    if (this.node) return Promise.resolve();
    if (!this.opening) {
      this.opening = this.doOpen().finally(() => {
        this.opening = null;
      });
    }
    return this.opening;
  }

  private async doOpen(): Promise<void> {
    const generation = this.generation;
    if (!SpeechMic.supported()) throw new SpeechMicError("Este navegador no permite usar el micrófono para conversar.");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      if (name === "NotAllowedError" || name === "SecurityError") throw new SpeechMicError("Necesito permiso para usar el micrófono. Habilitalo en el navegador y volvé a intentar.");
      if (name === "NotFoundError" || name === "OverconstrainedError") throw new SpeechMicError("No encontré ningún micrófono conectado.");
      throw new SpeechMicError("No pude abrir el micrófono.");
    }
    try {
      const ctx = new AudioContext({ latencyHint: "interactive" });
      await ctx.audioWorklet.addModule("/speech-worklet.js");
      if (ctx.state === "suspended") await ctx.resume();
      const source = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, "speech-processor", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "explicit", channelInterpretation: "speakers" });
      node.port.onmessage = (event: MessageEvent<{ type: string; samples: Float32Array; rms: number }>) => {
        if (event.data.type === "frame") this.onFrame?.(event.data.samples, rmsToDb(event.data.rms));
      };
      const mute = ctx.createGain();
      mute.gain.value = 0;
      source.connect(node);
      node.connect(mute);
      mute.connect(ctx.destination);
      this.stream = stream;
      this.ctx = ctx;
      this.node = node;
      if (generation !== this.generation) this.close(); // se pidió cerrar mientras se abría
    } catch {
      stream.getTracks().forEach((t) => t.stop());
      throw new SpeechMicError("No pude preparar el micrófono en este navegador.");
    }
  }

  close(): void {
    this.generation++;
    if (this.node) {
      this.node.port.onmessage = null;
      this.node.disconnect();
      this.node = null;
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    if (this.ctx && this.ctx.state !== "closed") void this.ctx.close().catch(() => undefined);
    this.ctx = null;
  }
}
