/**
 * Voz por turnos para hablar con el profesor: dictado (STT) y lectura en voz alta (TTS).
 *
 * El reconocimiento de voz se usa SOLO para dictar mensajes; nunca para la toma
 * cantada (esa se graba como PCM crudo, ver `recorder.ts`).
 */
export type VoiceEngine = "local" | "browser" | "none";

export interface ListenOptions {
  /** Contexto para el reconocimiento (p. ej. el título de la canción). */
  hint?: string;
  /** La frase ya empezó (el alumno interrumpió al profesor): no se espera el inicio de la voz. */
  continueSpeech?: boolean;
  /** Nivel del micrófono (0..1) y si se está detectando voz. Solo con el motor local. */
  onLevel?: (fraction: number, speaking: boolean) => void;
}

export interface VoiceProvider {
  readonly sttSupported: boolean;
  readonly ttsSupported: boolean;
  /** Qué motor atiende cada capacidad. */
  readonly sttEngine: VoiceEngine;
  readonly ttsEngine: VoiceEngine;
  /** Escucha una frase y devuelve su transcripción ("" si no se entendió nada). */
  listen(options?: ListenOptions): Promise<string>;
  speak(text: string): Promise<void>;
  /** Corta el dictado y la lectura en curso. */
  cancel(): void;
  /** Deja de hablar ya (y descarta el audio pendiente). */
  cancelSpeech(): void;
  /** Termina la frase en curso y transcribe lo que se haya dicho. */
  stopListening(): void;
  /** Abandona la escucha sin transcribir. */
  cancelListening(): void;
  /**
   * Vigila el micrófono mientras habla el profesor y avisa si el alumno empieza a hablar.
   * Devuelve la función para dejar de vigilar. Sin motor local no hace nada.
   */
  watchForSpeech(onSpeech: () => void, onLevel?: (fraction: number, speaking: boolean) => void): () => void;
  /** Abre el micrófono de voz y lo mantiene abierto (modo conversación). Requiere un gesto del usuario la primera vez. */
  holdMic(): Promise<void>;
  /** Suelta el micrófono de voz. */
  releaseMic(): void;
}

// Tipos mínimos de la Web Speech API (no están en todas las versiones de lib.dom).
interface RecognitionAlternative {
  transcript: string;
}
interface RecognitionResult {
  readonly length: number;
  readonly isFinal: boolean;
  [index: number]: RecognitionAlternative;
}
interface RecognitionEvent {
  readonly results: { readonly length: number; [index: number]: RecognitionResult };
}
interface RecognitionErrorEvent {
  readonly error: string;
}
interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: RecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export class VoiceError extends Error {}

const STT_ERRORS: Record<string, string> = {
  "not-allowed": "Necesito permiso para usar el micrófono y poder dictar.",
  "service-not-allowed": "El dictado por voz no está habilitado en este navegador.",
  "audio-capture": "No encontré ningún micrófono para dictar.",
  network: "El dictado necesita conexión a internet y no pude conectarme.",
  "language-not-supported": "Este navegador no puede dictar en español.",
};

/** Divide un texto en frases cortas: algunos navegadores cortan las locuciones largas. */
export function splitForSpeech(text: string, maxLen = 220): string[] {
  const sentences = text.replace(/\s+/g, " ").trim().match(/[^.!?…]+[.!?…]*/g) ?? [];
  const out: string[] = [];
  for (const raw of sentences) {
    const s = raw.trim();
    if (!s) continue;
    const last = out[out.length - 1];
    if (last !== undefined && last.length + s.length + 1 <= maxLen) out[out.length - 1] = `${last} ${s}`;
    else out.push(s);
  }
  return out;
}

/** Elige la voz en español más cercana al rioplatense que tenga el sistema. */
export function pickSpanishVoice<T extends { lang: string; default?: boolean }>(voices: T[]): T | null {
  const norm = (v: T) => v.lang.replace("_", "-").toLowerCase();
  const order = ["es-ar", "es-uy", "es-419", "es-us", "es-mx", "es-cl", "es-co", "es-es"];
  for (const lang of order) {
    const found = voices.find((v) => norm(v) === lang);
    if (found) return found;
  }
  return voices.find((v) => norm(v).startsWith("es")) ?? null;
}

/** Implementación sobre la Web Speech API del navegador. */
export class WebSpeechVoiceProvider implements VoiceProvider {
  readonly lang: string;
  private recognition: Recognition | null = null;
  private speakToken = 0;

  constructor(lang = "es-AR") {
    this.lang = lang;
  }

  get sttSupported(): boolean {
    return recognitionCtor() !== null;
  }

  get ttsSupported(): boolean {
    return typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
  }

  get sttEngine(): VoiceEngine {
    return this.sttSupported ? "browser" : "none";
  }

  get ttsEngine(): VoiceEngine {
    return this.ttsSupported ? "browser" : "none";
  }

  listen(_options?: ListenOptions): Promise<string> {
    const Ctor = recognitionCtor();
    if (!Ctor) return Promise.reject(new VoiceError("Este navegador no tiene dictado por voz."));
    this.recognition?.abort();
    if (this.ttsSupported) window.speechSynthesis.cancel(); // que no se dicte a sí mismo
    return new Promise<string>((resolve, reject) => {
      const rec = new Ctor();
      this.recognition = rec;
      rec.lang = this.lang;
      rec.continuous = false;
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      let transcript = "";
      let failure: VoiceError | null = null;
      rec.onresult = (e) => {
        const parts: string[] = [];
        for (let i = 0; i < e.results.length; i++) {
          const alt = e.results[i][0];
          if (alt?.transcript) parts.push(alt.transcript.trim());
        }
        transcript = parts.join(" ");
      };
      rec.onerror = (e) => {
        if (e.error === "no-speech" || e.error === "aborted") return;
        failure = new VoiceError(STT_ERRORS[e.error] ?? "No pude usar el dictado por voz.");
      };
      rec.onend = () => {
        if (this.recognition === rec) this.recognition = null;
        if (failure) reject(failure);
        else resolve(transcript);
      };
      try {
        rec.start();
      } catch {
        this.recognition = null;
        reject(new VoiceError("No pude iniciar el dictado por voz."));
      }
    });
  }

  /** Termina el dictado en curso conservando lo ya reconocido. */
  stopListening(): void {
    this.recognition?.stop();
  }

  private voice(): SpeechSynthesisVoice | null {
    return pickSpanishVoice(window.speechSynthesis.getVoices());
  }

  async speak(text: string): Promise<void> {
    if (!this.ttsSupported) return;
    const synth = window.speechSynthesis;
    synth.cancel();
    const token = ++this.speakToken;
    if (synth.getVoices().length === 0) {
      // En algunos navegadores la lista de voces llega de forma asíncrona.
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, 400);
        synth.addEventListener(
          "voiceschanged",
          () => {
            clearTimeout(timer);
            resolve();
          },
          { once: true },
        );
      });
    }
    const voice = this.voice();
    for (const part of splitForSpeech(text)) {
      if (token !== this.speakToken) return;
      await new Promise<void>((resolve) => {
        const u = new SpeechSynthesisUtterance(part);
        u.lang = voice?.lang ?? this.lang;
        if (voice) u.voice = voice;
        u.rate = 1;
        u.onend = () => resolve();
        u.onerror = () => resolve();
        synth.speak(u);
      });
    }
  }

  cancelSpeech(): void {
    this.speakToken++;
    if (this.ttsSupported) window.speechSynthesis.cancel();
  }

  cancelListening(): void {
    this.recognition?.abort();
    this.recognition = null;
  }

  cancel(): void {
    this.cancelSpeech();
    this.cancelListening();
  }

  watchForSpeech(): () => void {
    return () => undefined; // el reconocimiento del navegador no permite vigilar el micrófono
  }

  holdMic(): Promise<void> {
    return Promise.resolve();
  }

  releaseMic(): void {
    /* el navegador maneja su propio micrófono */
  }
}
