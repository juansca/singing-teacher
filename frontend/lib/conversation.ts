/**
 * Modo conversación (manos libres): escuchando → pensando → hablando → escuchando…
 *
 * El controlador no conoce React ni el DOM: recibe un `VoiceProvider` y callbacks.
 * Reglas que hace cumplir:
 *  - nunca escucha ni habla mientras se canta o suena la canción (bloqueo "singing"/"playback");
 *  - los comandos de voz se resuelven localmente y no se le envían al profesor;
 *  - cualquier error deja el modo andando y vuelve a escuchar.
 */
import { matchCommand } from "./commands.ts";
import type { VoiceCommand } from "./commands.ts";
import type { VoiceProvider } from "./voice.ts";

export type ConversationState = "off" | "starting" | "listening" | "thinking" | "speaking" | "suspended" | "paused";

/**
 * Por qué no se puede escuchar ahora:
 *  - "singing": se está grabando una toma (o su cuenta previa);
 *  - "playback": suena el video, una toma o la referencia;
 *  - "busy": se está subiendo/analizando una toma (el profesor puede hablar, pero no se escucha).
 */
export type ConversationBlock = "singing" | "playback" | "busy" | null;

export const FILLER_THINKING = "Dame un segundo.";
export const FILLER_TAKE = "Dame unos segundos, estoy escuchando tu toma.";
export const FILLER_DELAY_MS = 2500;
/** Una interrupción vale como inicio de frase solo si la escucha arranca enseguida. */
const BARGE_WINDOW_MS = 1500;

export interface ConversationDeps {
  voice: VoiceProvider;
  /** Envía al profesor un mensaje dicho en voz alta. La respuesta se lee con `say()`. */
  send: (text: string) => Promise<void>;
  /** Ejecuta un comando de voz ("record", "play_fragment", "play_take"). */
  onCommand: (command: VoiceCommand) => void;
  onState: (state: ConversationState) => void;
  /** Texto reconocido que se está enviando (para mostrarlo como mensaje del alumno); `null` al terminar. */
  onHeard: (text: string | null) => void;
  onLevel: (fraction: number, speaking: boolean) => void;
  onError: (message: string) => void;
  /** Tono corto de confirmación de un comando. */
  ack: () => void;
  /** Contexto para el reconocimiento (título de la canción). */
  hint: () => string;
  bargeInEnabled: () => boolean;
  fillerDelayMs?: number;
  /** Espera tras un error antes de volver a escuchar. */
  retryDelayMs?: number;
}

const errorText = (e: unknown, fallback: string) => (e instanceof Error && e.message ? e.message : fallback);

export class ConversationController {
  private readonly deps: ConversationDeps;
  private active = false;
  private paused = false;
  private block: ConversationBlock = null;
  private generation = 0;
  private speech: Promise<void> = Promise.resolve();
  private speaking = 0;
  private bargedAt = -Infinity;
  private state: ConversationState = "off";
  private filler: ReturnType<typeof setTimeout> | null = null;
  /** Se envió un mensaje hablado y todavía no llegó la respuesta. */
  private awaitingReply = false;

  constructor(deps: ConversationDeps) {
    this.deps = deps;
  }

  get isActive(): boolean {
    return this.active;
  }

  get currentState(): ConversationState {
    return this.state;
  }

  /** Enciende el modo. Tiene que llamarse desde un gesto del usuario (permiso de micrófono y audio). */
  async start(): Promise<void> {
    if (this.active) return;
    this.active = true;
    this.paused = false;
    this.setState("starting");
    try {
      if (!this.hardBlocked()) await this.deps.voice.holdMic();
    } catch (e) {
      this.active = false;
      this.setState("off");
      throw e;
    }
    if (!this.active) {
      this.deps.voice.releaseMic(); // se apagó mientras se pedía el permiso
      return;
    }
    this.enter();
  }

  /** Pone el estado que corresponde al bloqueo actual y, si se puede, empieza a escuchar. */
  private enter(): void {
    if (this.hardBlocked()) this.setState("suspended");
    else if (this.block === "busy") this.setState(this.speaking ? "speaking" : "thinking");
    else this.kick();
  }

  /** Apaga todo y suelta el micrófono. */
  stop(): void {
    this.active = false;
    this.paused = false;
    this.halt();
    this.setState("off");
  }

  /** Pausa la conversación (comando «pausa»): el micrófono se suelta hasta `resume()`. */
  pause(): void {
    if (!this.active) return;
    this.paused = true;
    this.halt();
    this.setState("paused");
  }

  resume(): void {
    if (!this.active || !this.paused) return;
    this.paused = false;
    this.enter();
  }

  setBlock(block: ConversationBlock): void {
    if (block === this.block) return;
    this.block = block;
    if (!this.active || this.paused) return;
    if (this.hardBlocked()) {
      // Se canta o suena la canción: ni escucha, ni voz, ni transcripción.
      this.halt();
      this.setState("suspended");
    } else if (block === "busy") {
      this.generation++;
      this.deps.voice.cancelListening();
      this.deps.onLevel(0, false);
      if (!this.speaking) this.setState("thinking");
    } else {
      this.kick();
    }
  }

  /** Lee un texto del profesor (respuesta o muletilla). Se encola detrás de lo que esté sonando. */
  say(text: string): Promise<void> {
    if (!this.canSpeak() || !text.trim()) return Promise.resolve();
    const next = this.speech.then(() => this.speakNow(text));
    this.speech = next.catch(() => undefined);
    return this.speech;
  }

  // ---------------------------------------------------------------- internos

  private hardBlocked(): boolean {
    return this.block === "singing" || this.block === "playback";
  }

  private canSpeak(): boolean {
    return this.active && !this.paused && !this.hardBlocked();
  }

  private canListen(): boolean {
    return this.active && !this.paused && this.block === null;
  }

  private setState(state: ConversationState): void {
    if (state === this.state) return;
    this.state = state;
    this.deps.onState(state);
  }

  private clearFiller(): void {
    if (this.filler !== null) clearTimeout(this.filler);
    this.filler = null;
  }

  /** Corta escucha y voz, descarta lo pendiente y suelta el micrófono. */
  private halt(): void {
    this.generation++;
    this.clearFiller();
    this.awaitingReply = false;
    this.speech = Promise.resolve();
    this.deps.voice.cancel();
    this.deps.voice.releaseMic();
    this.deps.onHeard(null);
    this.deps.onLevel(0, false);
  }

  private kick(): void {
    if (!this.canListen()) return;
    const generation = ++this.generation;
    void this.loop(generation);
  }

  private async speakNow(text: string): Promise<void> {
    if (!this.canSpeak()) return;
    const { voice } = this.deps;
    voice.cancelListening(); // por si se estaba escuchando (respuesta a un mensaje escrito)
    this.speaking++;
    this.setState("speaking");
    let stopWatching: () => void = () => undefined;
    if (this.deps.bargeInEnabled()) {
      stopWatching = voice.watchForSpeech(() => {
        // El alumno empezó a hablar encima del profesor: se calla y eso es el inicio de su frase.
        this.bargedAt = Date.now();
        voice.cancelSpeech();
      }, this.deps.onLevel);
    }
    try {
      await voice.speak(text);
    } catch (e) {
      this.deps.onError(errorText(e, "No pude leer la respuesta en voz alta."));
    } finally {
      stopWatching();
      this.speaking--;
      // Terminó una muletilla y la respuesta todavía no llegó: se vuelve a "pensando".
      if (this.active && !this.paused && !this.hardBlocked() && this.speaking === 0 && (this.block === "busy" || this.awaitingReply)) this.setState("thinking");
    }
  }

  private async loop(generation: number): Promise<void> {
    const { voice } = this.deps;
    const current = () => generation === this.generation && this.canListen();
    const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));
    while (current()) {
      // Mientras el profesor habla no se abre una escucha nueva (la interrupción la detecta el vigía).
      let pending: Promise<void>;
      do {
        pending = this.speech;
        await pending;
      } while (pending !== this.speech);
      if (!current()) return;

      this.setState("listening");
      let text = "";
      try {
        if (!voice.sttSupported) throw new Error("No hay reconocimiento de voz disponible.");
        const continueSpeech = Date.now() - this.bargedAt < BARGE_WINDOW_MS;
        this.bargedAt = -Infinity;
        await voice.holdMic();
        if (!current()) return;
        text = await voice.listen({ hint: this.deps.hint(), continueSpeech, onLevel: this.deps.onLevel });
      } catch (e) {
        if (!current()) return;
        this.deps.onError(errorText(e, "No pude escucharte."));
        await wait(this.deps.retryDelayMs ?? 1500);
        continue;
      }
      if (!current()) return;
      if (!text) continue; // silencio o ruido: se sigue escuchando sin molestar

      const command = matchCommand(text);
      if (command) {
        this.deps.ack();
        if (command === "pause") {
          this.pause();
          return;
        }
        if (command !== "stop_talking") this.deps.onCommand(command); // «basta»: la voz ya se cortó al interrumpir
        await wait(0);
        continue;
      }

      this.setState("thinking");
      this.deps.onHeard(text);
      this.clearFiller();
      this.filler = setTimeout(() => {
        this.filler = null;
        if (generation === this.generation) void this.say(FILLER_THINKING);
      }, this.deps.fillerDelayMs ?? FILLER_DELAY_MS);
      this.awaitingReply = true;
      try {
        await this.deps.send(text);
      } catch (e) {
        if (generation === this.generation) this.deps.onError(errorText(e, "No pude enviarle tu mensaje al profesor."));
      } finally {
        this.awaitingReply = false;
        this.clearFiller();
        if (generation === this.generation) this.deps.onHeard(null);
      }
    }
  }
}
