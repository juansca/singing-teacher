/**
 * Detección de habla por energía (VAD) para saber cuándo el alumno empieza y termina
 * de hablarle al profesor. Lógica pura: recibe niveles en dB y duraciones.
 */

export interface VadConfig {
  /** Tiempo seguido por encima del umbral para dar por empezada el habla. */
  minSpeechS: number;
  /** Silencio seguido que da por terminada la frase. */
  endSilenceS: number;
  /** Si nadie habla en este tiempo, se abandona la escucha. */
  noSpeechTimeoutS: number;
  /** Duración máxima de una frase. */
  maxUtteranceS: number;
  /** Cuántos dB por encima del ruido de fondo tiene que estar la voz. */
  marginDb: number;
  /** Umbral mínimo absoluto (dBFS), para ambientes muy silenciosos. */
  minThresholdDb: number;
  /** Margen hacia abajo para no cortar entre sílabas. */
  hysteresisDb: number;
}

/** Escucha normal de una frase. */
export const LISTEN_VAD: VadConfig = { minSpeechS: 0.12, endSilenceS: 0.9, noSpeechTimeoutS: 8, maxUtteranceS: 30, marginDb: 10, minThresholdDb: -45, hysteresisDb: 5 };

/** Interrupción mientras habla el profesor: más conservadora (300 ms de voz clara). */
export const BARGE_IN_VAD: VadConfig = { minSpeechS: 0.3, endSilenceS: 0.9, noSpeechTimeoutS: Infinity, maxUtteranceS: 30, marginDb: 16, minThresholdDb: -38, hysteresisDb: 5 };

/** Al empezar a escuchar se mide el ruido de fondo durante este tiempo antes de buscar voz. */
export const CALIBRATION_S = 0.25;
/** Tope del ruido estimado al calibrar: si ya había alguien hablando, no se lo toma como ruido. */
const MAX_CALIBRATED_NOISE_DB = -34;

/** Audio que se conserva antes del inicio detectado, para no perder la primera sílaba. */
export const PREROLL_S = 0.3;

export type VadEvent = "none" | "start" | "end" | "timeout" | "cap";
export type VadState = "waiting" | "speech" | "done";

export class Endpointer {
  state: VadState;
  /** Estimación del ruido de fondo (dBFS). */
  noiseDb = -60;
  private readonly config: VadConfig;
  private waitedS = 0;
  private runS = 0;
  private speechS = 0;
  private silenceS = 0;
  private calibratedS = 0;
  private calibrationSum = 0;

  /** `inSpeech`: la frase ya empezó (interrupción al profesor); se arranca directamente en habla. */
  constructor(config: VadConfig = LISTEN_VAD, options: { inSpeech?: boolean } = {}) {
    this.config = config;
    this.state = options.inSpeech ? "speech" : "waiting";
  }

  get thresholdDb(): number {
    return Math.max(this.config.minThresholdDb, this.noiseDb + this.config.marginDb);
  }

  /** Segundos de audio anteriores al evento "start" que pertenecen a la frase. */
  get onsetS(): number {
    return this.config.minSpeechS + PREROLL_S;
  }

  /** Alimenta un bloque de audio de `dtS` segundos con nivel `levelDb` (dBFS). */
  push(levelDb: number, dtS: number): VadEvent {
    if (this.state === "done" || !(dtS > 0)) return "none";
    const level = Number.isFinite(levelDb) ? levelDb : -120;
    const c = this.config;

    if (this.state === "waiting") {
      this.waitedS += dtS;
      if (this.calibratedS < CALIBRATION_S) {
        // Primeros instantes: se estima el ruido del ambiente (un ventilador constante no es voz).
        this.calibrationSum += Math.max(level, -90) * dtS;
        this.calibratedS += dtS;
        this.noiseDb = Math.min(MAX_CALIBRATED_NOISE_DB, this.calibrationSum / this.calibratedS);
        return "none";
      }
      if (level >= this.thresholdDb) {
        this.runS += dtS;
        if (this.runS >= c.minSpeechS) {
          this.state = "speech";
          this.speechS = this.runS;
          this.silenceS = 0;
          return "start";
        }
      } else {
        this.runS = 0;
        // El piso de ruido baja rápido y sube despacio, así una voz no lo arrastra.
        const rate = level < this.noiseDb ? 0.5 : Math.min(1, dtS * 0.25);
        this.noiseDb += (Math.max(level, -90) - this.noiseDb) * rate;
      }
      if (this.waitedS >= c.noSpeechTimeoutS) {
        this.state = "done";
        return "timeout";
      }
      return "none";
    }

    this.speechS += dtS;
    if (level >= this.thresholdDb - c.hysteresisDb) this.silenceS = 0;
    else this.silenceS += dtS;
    if (this.silenceS >= c.endSilenceS) {
      this.state = "done";
      return "end";
    }
    if (this.speechS >= c.maxUtteranceS) {
      this.state = "done";
      return "cap";
    }
    return "none";
  }
}

/** Nivel RMS (lineal) a dBFS. */
export function rmsToDb(rms: number): number {
  return rms > 0 ? 20 * Math.log10(rms) : -Infinity;
}
