import { durationSeconds, encodeWav, meterFraction } from "./wav";

export interface RecordedTake {
  wav: Blob;
  durationS: number;
  sampleRate: number;
}

export interface InputLevel {
  /** 0..1 para el vúmetro (RMS). */
  fraction: number;
  peakDb: number;
  /** El pico llegó al límite digital: la toma puede salir saturada. */
  clipping: boolean;
}

export class RecorderError extends Error {}

/**
 * Graba la voz del usuario como PCM crudo con un AudioWorklet y la entrega en WAV
 * mono de 16 bits a la frecuencia de muestreo del AudioContext.
 *
 * Es audio musical: se desactivan cancelación de eco, supresión de ruido y control
 * automático de ganancia. No se usa MediaRecorder (el backend no decodifica webm).
 */
export class TakeRecorder {
  onLevel: ((level: InputLevel) => void) | null = null;
  /** Cada bloque de audio de la toma en curso, apenas llega (para dibujar la voz en vivo). */
  onSamples: ((samples: Float32Array, sampleRate: number) => void) | null = null;

  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private node: AudioWorkletNode | null = null;
  private chunks: Float32Array[] = [];
  private recording = false;
  private stopped: (() => void) | null = null;

  static supported(): boolean {
    return (
      typeof window !== "undefined" &&
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof AudioContext !== "undefined" &&
      typeof AudioWorkletNode !== "undefined"
    );
  }

  get isOpen(): boolean {
    return this.node !== null;
  }

  get isRecording(): boolean {
    return this.recording;
  }

  get sampleRate(): number {
    return this.ctx?.sampleRate ?? 0;
  }

  /** Segundos grabados hasta ahora. */
  get elapsedS(): number {
    return durationSeconds(this.chunks, this.sampleRate);
  }

  /** Pide el micrófono y deja el grafo de audio listo (todavía sin grabar). */
  async open(): Promise<void> {
    if (this.node) return;
    if (!TakeRecorder.supported()) throw new RecorderError("Este navegador no permite grabar audio sin procesar. Probá con una versión reciente de Chrome, Edge, Firefox o Safari.");
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
      });
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      if (name === "NotAllowedError" || name === "SecurityError") throw new RecorderError("Necesito permiso para usar el micrófono. Habilitalo en el navegador y volvé a intentar.");
      if (name === "NotFoundError" || name === "OverconstrainedError") throw new RecorderError("No encontré ningún micrófono conectado.");
      throw new RecorderError("No pude abrir el micrófono.");
    }
    try {
      this.ctx = new AudioContext({ latencyHint: "interactive" });
      await this.ctx.audioWorklet.addModule("/recorder-worklet.js");
      if (this.ctx.state === "suspended") await this.ctx.resume();
      const source = this.ctx.createMediaStreamSource(this.stream);
      const node = new AudioWorkletNode(this.ctx, "recorder-processor", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        channelCount: 1,
        channelCountMode: "explicit",
        channelInterpretation: "speakers",
      });
      node.port.onmessage = (event: MessageEvent) => this.handleMessage(event.data);
      // El nodo debe llegar al destino para que el grafo lo procese; con ganancia 0 no suena nada.
      const mute = this.ctx.createGain();
      mute.gain.value = 0;
      source.connect(node);
      node.connect(mute);
      mute.connect(this.ctx.destination);
      this.node = node;
    } catch (e) {
      this.close();
      throw new RecorderError("No pude preparar la grabación en este navegador.");
    }
  }

  private handleMessage(data: { type: string; samples?: Float32Array; rms?: number; peak?: number }): void {
    if (data.type === "chunk" && data.samples) {
      this.chunks.push(data.samples);
      this.onSamples?.(data.samples, this.sampleRate);
    } else if (data.type === "level") {
      const peak = data.peak ?? 0;
      const peakDb = 20 * Math.log10(peak);
      this.onLevel?.({ fraction: meterFraction(20 * Math.log10(data.rms ?? 0)), peakDb, clipping: peak >= 0.99 });
    } else if (data.type === "stopped") {
      this.stopped?.();
      this.stopped = null;
    }
  }

  /** Empieza a acumular audio desde este instante. */
  start(): void {
    if (!this.node) throw new RecorderError("El micrófono no está listo.");
    this.chunks = [];
    this.recording = true;
    this.node.port.postMessage({ type: "start" });
  }

  /** Termina la toma y devuelve el WAV. No cierra el micrófono (ver `close`). */
  async stop(): Promise<RecordedTake> {
    if (!this.node || !this.recording) throw new RecorderError("No hay una grabación en curso.");
    this.recording = false;
    await new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, 1000);
      this.stopped = () => {
        clearTimeout(timer);
        resolve();
      };
      this.node!.port.postMessage({ type: "stop" });
    });
    const sampleRate = this.sampleRate;
    const chunks = this.chunks;
    this.chunks = [];
    return { wav: new Blob([encodeWav(chunks, sampleRate)], { type: "audio/wav" }), durationS: durationSeconds(chunks, sampleRate), sampleRate };
  }

  /** Suelta el micrófono y el contexto de audio. */
  close(): void {
    this.recording = false;
    this.chunks = [];
    this.stopped = null;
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
