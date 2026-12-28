"use client";

import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import type { RefObject } from "react";

import { formatClock } from "@/lib/format";
import { errorMessage, useLatest, useStoredState } from "@/lib/hooks";
import { TakeRecorder } from "@/lib/recorder";
import { countIn, DEFAULT_PREROLL_S, MAX_TAKE_S, MIN_TAKE_S, playbackOffset, recordSeekTime, shouldAutoStop } from "@/lib/timing";
import type { Fragment } from "@/lib/types";
import { YT_STATE } from "@/lib/youtube";

import { useNotation } from "./NotationProvider";
import type { PlayerHandle } from "./YouTubePlayer";

type Phase = "idle" | "opening" | "arming" | "recording" | "finishing";

export interface RecorderHandle {
  /** Empieza una toma (comando de voz). Devuelve `false` si ahora no se puede grabar. */
  start(): boolean;
}

interface Props {
  fragment: Fragment | null;
  hasVideo: boolean;
  player: RefObject<PlayerHandle | null>;
  /** Consigna vigente del profesor: queda a la vista mientras se canta. */
  consigna: string | null;
  /** Hay una toma subiéndose o el profesor está respondiendo: no se puede grabar todavía. */
  busyLabel: string | null;
  onRecordingChange: (recording: boolean) => void;
  /** `playbackOffsetS` es `null` cuando se cantó a capela. */
  onTake: (wav: Blob, playbackOffsetS: number | null) => Promise<void>;
}

const ARM_TIMEOUT_MS = 10000;

const RecorderPanel = forwardRef<RecorderHandle, Props>(function RecorderPanel({ fragment, hasVideo, player, consigna, busyLabel, onRecordingChange, onTake }, ref) {
  const { text: nt } = useNotation();
  const [phase, setPhaseState] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [count, setCount] = useState(0);
  const [clipped, setClipped] = useState(false);
  const [supported, setSupported] = useState(true);
  const [aCapelaPref, setACapela] = useStoredState("vc.acapela", false);
  const [preroll, setPreroll] = useStoredState("vc.preroll", DEFAULT_PREROLL_S);

  const aCapela = aCapelaPref || !hasVideo;
  const phaseRef = useRef<Phase>("idle");
  const recRef = useRef<TakeRecorder | null>(null);
  const timerRef = useRef<number | null>(null);
  const offsetRef = useRef<number | null>(null);
  const withPlaybackRef = useRef(false);
  const meterRef = useRef<HTMLElement>(null);
  const onTakeRef = useLatest(onTake);
  const onRecordingRef = useLatest(onRecordingChange);

  const setPhase = useCallback((p: Phase) => {
    phaseRef.current = p;
    setPhaseState(p);
  }, []);

  useEffect(() => {
    setSupported(TakeRecorder.supported());
  }, []);

  const clearTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const release = useCallback(() => {
    clearTimer();
    recRef.current?.close();
    recRef.current = null;
    if (meterRef.current) meterRef.current.style.transform = "scaleX(0)";
  }, []);

  // Al salir de la pantalla se suelta el micrófono.
  useEffect(() => release, [release]);

  const abort = useCallback(
    (message: string) => {
      release();
      if (withPlaybackRef.current) player.current?.pause();
      setPhase("idle");
      setError(message);
      onRecordingRef.current(false);
    },
    [release, player, setPhase, onRecordingRef],
  );

  const stop = useCallback(async () => {
    const rec = recRef.current;
    if (phaseRef.current === "opening" || phaseRef.current === "arming") {
      abort("");
      return;
    }
    if (phaseRef.current !== "recording" || !rec) return;
    clearTimer();
    setPhase("finishing");
    if (withPlaybackRef.current) player.current?.pause();
    try {
      const take = await rec.stop();
      release();
      setPhase("idle");
      onRecordingRef.current(false);
      if (take.durationS < MIN_TAKE_S) {
        setError("La toma fue demasiado corta. Grabá al menos un segundo.");
        return;
      }
      await onTakeRef.current(take.wav, offsetRef.current);
    } catch (e) {
      abort(errorMessage(e, "No pude terminar la grabación."));
    }
  }, [abort, release, player, setPhase, onRecordingRef, onTakeRef]);

  const start = async () => {
    if (!fragment || phaseRef.current !== "idle") return;
    const p = player.current;
    const withPlayback = !aCapela;
    if (withPlayback && !p?.isReady()) {
      setError("El reproductor todavía no está listo. Esperá un momento o grabá a capela.");
      return;
    }
    withPlaybackRef.current = withPlayback;
    offsetRef.current = null;
    setError("");
    setElapsed(0);
    setCount(0);
    setClipped(false);
    setPhase("opening");
    onRecordingRef.current(true);

    const rec = new TakeRecorder();
    recRef.current = rec;
    rec.onLevel = (level) => {
      if (meterRef.current) meterRef.current.style.transform = `scaleX(${level.fraction.toFixed(3)})`;
      if (level.clipping && phaseRef.current === "recording") setClipped(true);
    };
    try {
      await rec.open();
    } catch (e) {
      abort(errorMessage(e, "No pude abrir el micrófono."));
      return;
    }
    if (recRef.current !== rec || (phaseRef.current as Phase) !== "opening") {
      rec.close();
      return; // se canceló mientras se pedía el permiso
    }

    if (!withPlayback || !p) {
      p?.pause();
      rec.start();
      setPhase("recording");
      timerRef.current = window.setInterval(() => {
        setElapsed(rec.elapsedS);
        if (rec.elapsedS >= MAX_TAKE_S) void stop();
      }, 100);
      return;
    }

    // Con reproducción: se lleva el video a la cuenta previa y se empieza a grabar
    // recién cuando el reproductor informa que está sonando.
    const seekTarget = recordSeekTime(fragment.start_s, preroll);
    p.pause();
    p.seekTo(seekTarget);
    p.play();
    setPhase("arming");
    const armedAt = performance.now();
    timerRef.current = window.setInterval(() => {
      const state = p.getState();
      const t = p.getCurrentTime();
      if (phaseRef.current === "arming") {
        const settled = t >= seekTarget - 0.3 && t <= seekTarget + 1.5;
        if (state === YT_STATE.PLAYING && settled) {
          rec.start();
          // Instante real de inicio de la grabación, en tiempo del fragmento (puede ser negativo).
          offsetRef.current = playbackOffset(p.getCurrentTime(), fragment.start_s);
          setCount(countIn(t, fragment.start_s));
          setPhase("recording");
        } else if (performance.now() - armedAt > ARM_TIMEOUT_MS) {
          abort("El video no empezó a reproducirse. Probá darle play una vez a mano o grabá a capela.");
        }
        return;
      }
      if (phaseRef.current !== "recording") return;
      setElapsed(rec.elapsedS);
      setCount(countIn(t, fragment.start_s));
      if (shouldAutoStop(t, fragment.end_s) || state === YT_STATE.ENDED || rec.elapsedS >= MAX_TAKE_S) void stop();
    }, 50);
  };

  const active = phase !== "idle";
  const blocked = !fragment || !supported || Boolean(busyLabel);
  const startRef = useLatest(start);
  const blockedRef = useLatest(blocked);
  useImperativeHandle(
    ref,
    () => ({
      start: () => {
        if (blockedRef.current || phaseRef.current !== "idle") return false;
        void startRef.current();
        return true;
      },
    }),
    [startRef, blockedRef],
  );

  return (
    <div className="recorder">
      {consigna && (
        <p className="consigna">
          <b>Consigna actual</b>
          {nt(consigna)}
        </p>
      )}

      <div className="rec-main">
        {active ? (
          <button type="button" className="btn big" onClick={() => void stop()} disabled={phase === "finishing"}>
            {phase === "recording" || phase === "finishing" ? "■ Detener" : "Cancelar"}
          </button>
        ) : (
          <button type="button" className="btn primary big" onClick={() => void start()} disabled={blocked}>
            ● Grabar
          </button>
        )}

        <div className="rec-status" role="status" aria-live="polite">
          {phase === "idle" && busyLabel && (
            <>
              <span className="spinner" aria-hidden="true" />
              <span className="muted">{busyLabel}</span>
            </>
          )}
          {phase === "opening" && <span className="muted">Preparando el micrófono…</span>}
          {phase === "arming" && <span className="muted">Esperando al reproductor…</span>}
          {(phase === "recording" || phase === "finishing") && (
            <>
              <span className="rec-dot" aria-hidden="true" />
              <span className="time">{formatClock(elapsed, 1)}</span>
              {count > 0 ? (
                <span>
                  Entrás en <span className="count">{count}</span>
                </span>
              ) : (
                <span className="muted">{phase === "finishing" ? "Guardando…" : "Grabando"}</span>
              )}
            </>
          )}
        </div>

        {active && (
          <div className={`meter${clipped ? " clip" : ""}`} role="img" aria-label="Nivel de entrada del micrófono">
            <i ref={meterRef} />
          </div>
        )}
      </div>

      {clipped && active && <p className="small" style={{ color: "var(--off-ink)" }}>El micrófono está saturando: alejate un poco o bajá la ganancia.</p>}

      <p className="small muted">Usá auriculares para que el micrófono grabe solo tu voz.</p>

      <div className="rec-options">
        <label className="switch" title={hasVideo ? "Grabar sin reproducir el video" : "Esta canción no tiene video"}>
          <input type="checkbox" checked={aCapela} disabled={active || !hasVideo} onChange={(e) => setACapela(e.target.checked)} />
          A capela (sin reproducción)
        </label>
        {!aCapela && (
          <label className="row" style={{ gap: 6 }}>
            Cuenta previa
            <input
              type="number"
              min={0}
              max={10}
              step={0.5}
              value={preroll}
              disabled={active}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (Number.isFinite(v)) setPreroll(Math.max(0, Math.min(10, v)));
              }}
              aria-label="Segundos de cuenta previa"
            />
            s
          </label>
        )}
      </div>

      {!fragment && <p className="note">Creá un fragmento para poder grabar.</p>}
      {!supported && <p className="note warn">Este navegador no permite grabar audio sin procesar. Probá con una versión reciente de Chrome, Edge, Firefox o Safari.</p>}
      {error && (
        <p className="note error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
});

export default RecorderPanel;
