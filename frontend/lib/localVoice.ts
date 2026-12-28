/**
 * Voz local: síntesis y reconocimiento que corren en el backend de esta computadora
 * (`/api/voice/*`), con respaldo por capacidad en la Web Speech API del navegador.
 */
import { api } from "./api";
import { playBuffer, outputContext, unlockAudio } from "./audioOut";
import { SpeechMic } from "./speechMic";
import { playSentenceQueue } from "./speechQueue";
import type { VoiceStatus } from "./types";
import { BARGE_IN_VAD, Endpointer, LISTEN_VAD } from "./vad";
import { VoiceError, WebSpeechVoiceProvider } from "./voice";
import type { ListenOptions, VoiceEngine, VoiceProvider } from "./voice";
import { durationSeconds, encodeWav, meterFraction } from "./wav";

export interface VoiceSettings {
  /** Voz elegida (`null` = la predeterminada del backend). */
  voice: string | null;
  /** 0.6 – 1.6 */
  speed: number;
  /** Permitir interrumpir al profesor hablándole (conviene apagarlo si se usan parlantes). */
  bargeIn: boolean;
}

export const DEFAULT_VOICE_SETTINGS: VoiceSettings = { voice: null, speed: 1, bargeIn: true };

/** Segundos de audio reciente que se conservan para no perder el inicio de una frase. */
const RING_S = 1.2;
const MIN_UTTERANCE_S = 0.25;

type LevelListener = (fraction: number, speaking: boolean) => void;
type Finish = "end" | "stop" | "timeout" | "cancel";

interface ListenSession {
  endpointer: Endpointer;
  frames: Float32Array[];
  capturing: boolean;
  onLevel?: LevelListener;
  finish: (how: Finish) => void;
  abort: AbortController;
}

interface Watcher {
  endpointer: Endpointer;
  onSpeech: () => void;
  onLevel?: LevelListener;
}

/** "es_AR-daniela-high" → "Daniela (Argentina)". */
export function voiceLabel(id: string): string {
  const m = /^([a-z]{2})_([A-Z]{2})-([^-]+)/.exec(id);
  if (!m) return id;
  const countries: Record<string, string> = { AR: "Argentina", MX: "México", ES: "España", US: "Estados Unidos", CL: "Chile", CO: "Colombia", UY: "Uruguay" };
  const name = m[3].replace(/_/g, " ");
  return `${name[0].toUpperCase()}${name.slice(1)} (${countries[m[2]] ?? m[2]})`;
}

/** Implementación sobre el backend local (Piper + Whisper). */
export class LocalVoiceProvider {
  settings: VoiceSettings = DEFAULT_VOICE_SETTINGS;
  private mic = new SpeechMic();
  private ring: Float32Array[] = [];
  private ringSamples = 0;
  private session: ListenSession | null = null;
  private watcher: Watcher | null = null;
  private held = false;
  private speechAbort: AbortController | null = null;

  constructor() {
    this.mic.onFrame = (samples, levelDb) => this.onFrame(samples, levelDb);
  }

  // ------------------------------------------------------------------ micrófono

  async holdMic(): Promise<void> {
    this.held = true;
    await this.mic.open();
  }

  releaseMic(): void {
    this.held = false;
    this.cancelListening();
    this.watcher = null;
    this.mic.close();
    this.ring = [];
    this.ringSamples = 0;
  }

  private onFrame(samples: Float32Array, levelDb: number): void {
    const sr = this.mic.sampleRate;
    this.ring.push(samples);
    this.ringSamples += samples.length;
    while (this.ring.length > 1 && this.ringSamples - this.ring[0].length >= RING_S * sr) this.ringSamples -= this.ring.shift()!.length;

    const dt = samples.length / sr;
    const fraction = meterFraction(levelDb);
    const s = this.session;
    if (s) {
      const event = s.endpointer.push(levelDb, dt);
      if (event === "start") {
        s.capturing = true;
        s.frames = this.recent(s.endpointer.onsetS); // incluye el pre-roll y este mismo bloque
      } else if (s.capturing) {
        s.frames.push(samples);
      }
      s.onLevel?.(fraction, s.endpointer.state === "speech");
      if (event === "end" || event === "cap") s.finish("end");
      else if (event === "timeout") s.finish("timeout");
    }
    const w = this.watcher;
    if (w) {
      const event = w.endpointer.push(levelDb, dt);
      w.onLevel?.(fraction, event === "start");
      if (event === "start") {
        this.watcher = null;
        w.onSpeech();
      }
    }
  }

  /** Los últimos `seconds` de audio del micrófono. */
  private recent(seconds: number): Float32Array[] {
    const want = seconds * this.mic.sampleRate;
    const out: Float32Array[] = [];
    let n = 0;
    for (let i = this.ring.length - 1; i >= 0 && n < want; i--) {
      out.unshift(this.ring[i]);
      n += this.ring[i].length;
    }
    return out;
  }

  // -------------------------------------------------------------------- escucha

  async listen(options: ListenOptions = {}): Promise<string> {
    this.cancelListening();
    await this.mic.open();
    const abort = new AbortController();
    this.transcribing = abort;
    const session: ListenSession = {
      endpointer: new Endpointer(LISTEN_VAD, { inSpeech: options.continueSpeech }),
      // Si el alumno interrumpió al profesor, la frase ya empezó: se parte del audio reciente.
      frames: options.continueSpeech ? this.recent(BARGE_IN_VAD.minSpeechS + 0.5) : [],
      capturing: Boolean(options.continueSpeech),
      onLevel: options.onLevel,
      abort,
      finish: () => undefined,
    };
    const how = await new Promise<Finish>((resolve) => {
      session.finish = (result) => {
        if (this.session === session) this.session = null;
        resolve(result);
      };
      this.session = session;
    });
    const frames = session.frames;
    options.onLevel?.(0, false);
    if (!this.held) this.mic.close();
    if (how === "cancel" || how === "timeout") return "";
    const sr = this.mic.sampleRate;
    if (durationSeconds(frames, sr) < MIN_UTTERANCE_S) return "";
    try {
      const result = await api.voiceTranscribe(new Blob([encodeWav(frames, sr)], { type: "audio/wav" }), options.hint ?? "", abort.signal);
      return result.no_speech ? "" : result.text.trim();
    } catch (e) {
      if (abort.signal.aborted) return "";
      throw new VoiceError(e instanceof Error && e.message ? e.message : "No pude transcribir lo que dijiste.");
    } finally {
      if (this.transcribing === abort) this.transcribing = null;
    }
  }

  /** Cancelación de la escucha o de la transcripción en curso. */
  private transcribing: AbortController | null = null;

  stopListening(): void {
    const s = this.session;
    if (s) s.finish(s.capturing ? "stop" : "cancel");
  }

  cancelListening(): void {
    this.transcribing?.abort(); // corta también una transcripción en curso
    this.transcribing = null;
    this.session?.finish("cancel");
  }

  watchForSpeech(onSpeech: () => void, onLevel?: LevelListener): () => void {
    const watcher: Watcher = { endpointer: new Endpointer(BARGE_IN_VAD), onSpeech, onLevel };
    this.watcher = watcher;
    void this.mic.open().catch(() => undefined);
    return () => {
      if (this.watcher === watcher) this.watcher = null;
      onLevel?.(0, false);
    };
  }

  // ----------------------------------------------------------------------- habla

  async speak(text: string): Promise<void> {
    this.cancelSpeech();
    const clean = text.trim();
    if (!clean) return;
    const abort = new AbortController();
    this.speechAbort = abort;
    const { voice, speed } = this.settings;
    try {
      await unlockAudio();
      const sentences = await api.voiceSentences(clean, abort.signal);
      await playSentenceQueue(
        sentences,
        {
          load: async (sentence, signal) => outputContext().decodeAudioData(await api.voiceSpeak({ text: sentence, voice, speed }, signal)),
          play: (buffer, signal) => playBuffer(buffer, signal),
        },
        abort.signal,
      );
    } catch (e) {
      if (abort.signal.aborted) return;
      throw new VoiceError(e instanceof Error && e.message ? e.message : "No pude leer la respuesta en voz alta.");
    } finally {
      if (this.speechAbort === abort) this.speechAbort = null;
    }
  }

  cancelSpeech(): void {
    this.speechAbort?.abort();
    this.speechAbort = null;
  }
}

/**
 * Elige motor por capacidad: local si está listo, si no el del navegador, si no nada.
 * Es el `VoiceProvider` que usa la interfaz.
 */
export class HybridVoiceProvider implements VoiceProvider {
  readonly local = new LocalVoiceProvider();
  readonly browser = new WebSpeechVoiceProvider("es-AR");
  private status: VoiceStatus | null = null;

  setStatus(status: VoiceStatus | null): void {
    this.status = status;
  }

  setSettings(settings: VoiceSettings): void {
    this.local.settings = settings;
  }

  get ttsEngine(): VoiceEngine {
    if (this.status?.tts.ready) return "local";
    return this.browser.ttsSupported ? "browser" : "none";
  }

  get sttEngine(): VoiceEngine {
    if (this.status?.stt.ready && SpeechMic.supported()) return "local";
    return this.browser.sttSupported ? "browser" : "none";
  }

  get ttsSupported(): boolean {
    return this.ttsEngine !== "none";
  }

  get sttSupported(): boolean {
    return this.sttEngine !== "none";
  }

  listen(options?: ListenOptions): Promise<string> {
    if (this.sttEngine === "local") return this.local.listen(options);
    if (this.sttEngine === "browser") return this.browser.listen(options);
    return Promise.reject(new VoiceError("No hay dictado por voz disponible."));
  }

  speak(text: string): Promise<void> {
    if (this.ttsEngine === "local") return this.local.speak(text);
    if (this.ttsEngine === "browser") return this.browser.speak(text);
    return Promise.resolve();
  }

  cancelSpeech(): void {
    this.local.cancelSpeech();
    this.browser.cancelSpeech();
  }

  stopListening(): void {
    if (this.sttEngine === "local") this.local.stopListening();
    else this.browser.stopListening();
  }

  cancelListening(): void {
    this.local.cancelListening();
    this.browser.cancelListening();
  }

  cancel(): void {
    this.cancelSpeech();
    this.cancelListening();
  }

  watchForSpeech(onSpeech: () => void, onLevel?: (fraction: number, speaking: boolean) => void): () => void {
    return this.sttEngine === "local" ? this.local.watchForSpeech(onSpeech, onLevel) : () => undefined;
  }

  async holdMic(): Promise<void> {
    await unlockAudio();
    if (this.sttEngine === "local") await this.local.holdMic();
  }

  releaseMic(): void {
    this.local.releaseMic();
  }
}
