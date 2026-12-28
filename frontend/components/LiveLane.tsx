"use client";

import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from "react";

import { foldOctave } from "@/lib/livePitch";
import { centsClass, isNatural, midiToName, noteIndexAt, pitchRange } from "@/lib/pitch";
import type { RefNote } from "@/lib/types";

import { useNotation } from "./NotationProvider";

export interface LiveLaneHandle {
  /** Borra el trazo de la toma anterior. */
  reset(): void;
  /** Suma un punto de la voz: `t` en segundos del fragmento, `midi` o `null` si no hay altura. */
  push(t: number, midi: number | null): void;
}

interface Props {
  /** Melodía de referencia del fragmento (tiempos desde su inicio), si está cargada. */
  notes: RefNote[] | null;
  /** Duración del fragmento en segundos. */
  duration: number;
  /** Segundos de cuenta previa que se muestran a la izquierda del inicio. */
  lead: number;
  /** Se está cantando: el cabezal avanza y el punto de la voz brilla. */
  live: boolean;
}

interface Point {
  t: number;
  midi: number | null;
}

const PAD = { l: 46, r: 14, t: 14, b: 22 };
/** Cola a la derecha del final del fragmento (la grabación se corta un poco después). */
const TAIL_S = 0.8;

/**
 * Carril de notas: la melodía de referencia como barras y la voz dibujándose encima en vivo.
 * El color del trazo dice qué tan cerca estás de la nota (misma escala que el gráfico de la toma).
 */
const LiveLane = forwardRef<LiveLaneHandle, Props>(function LiveLane({ notes, duration, lead, live }, ref) {
  const { note: nn } = useNotation();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const points = useRef<Point[]>([]);
  const frame = useRef(0);

  const draw = useCallback(() => {
    const el = wrap.current;
    const cv = canvas.current;
    const ctx = cv?.getContext("2d");
    if (!el || !cv || !ctx) return;
    const dpr = window.devicePixelRatio || 1;
    const w = el.clientWidth;
    const h = el.clientHeight;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr);
      cv.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const cs = getComputedStyle(el);
    const v = (name: string) => cs.getPropertyValue(name).trim();
    const color = { good: v("--pitch-good"), warn: v("--pitch-warn"), off: v("--pitch-off"), neutral: v("--chart-neutral") };

    const ref = notes ?? [];
    const sung = points.current;
    // Con referencia, el carril es el rango de la melodía; sin ella, sigue a la voz.
    const [lo, hi] = pitchRange(ref.length ? ref.map((n) => n.midi) : sung.map((p) => p.midi), ref.length ? 3 : 4, 12);
    const centre = (lo + hi) / 2;
    const t0 = -lead;
    const t1 = duration + TAIL_S;
    const x = (t: number) => PAD.l + ((t - t0) / (t1 - t0)) * (w - PAD.l - PAD.r);
    const y = (midi: number) => PAD.t + ((hi - midi) / (hi - lo)) * (h - PAD.t - PAD.b);
    const row = (h - PAD.t - PAD.b) / (hi - lo);

    // Renglones: uno por semitono, con el nombre en las notas naturales.
    ctx.font = `11px ${v("--font") || "system-ui"}`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "right";
    for (let m = Math.ceil(lo); m <= Math.floor(hi); m++) {
      ctx.strokeStyle = isNatural(m) ? v("--chart-grid-strong") : v("--chart-grid");
      ctx.beginPath();
      ctx.moveTo(PAD.l, y(m));
      ctx.lineTo(w - PAD.r, y(m));
      ctx.stroke();
      if (isNatural(m) && row >= 9) {
        ctx.fillStyle = v("--text-3");
        ctx.fillText(nn(midiToName(m)), PAD.l - 8, y(m));
      }
    }

    // Inicio y fin del fragmento.
    ctx.strokeStyle = v("--chart-grid-strong");
    ctx.setLineDash([3, 4]);
    for (const t of [0, duration]) {
      ctx.beginPath();
      ctx.moveTo(x(t), PAD.t);
      ctx.lineTo(x(t), h - PAD.b);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // Melodía de referencia.
    const barH = Math.max(8, Math.min(18, row * 0.9));
    const now = sung.length ? sung[sung.length - 1].t : null;
    ctx.textAlign = "left";
    ctx.font = `600 11px ${v("--font") || "system-ui"}`;
    for (const n of ref) {
      const active = live && now !== null && now >= n.start_s && now <= n.end_s;
      const bw = Math.max(3, x(n.end_s) - x(n.start_s) - 1);
      ctx.fillStyle = v("--accent");
      ctx.globalAlpha = active ? 0.55 : 0.26;
      ctx.beginPath();
      ctx.roundRect(x(n.start_s), y(n.midi) - barH / 2, bw, barH, barH / 2);
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.strokeStyle = v("--chart-ref-edge");
      ctx.stroke();
      if (bw >= 24) {
        ctx.fillStyle = v("--accent-ink");
        ctx.fillText(nn(midiToName(n.midi)), x(n.start_s) + 2, y(n.midi) - barH / 2 - 8);
      }
    }
    ctx.font = `11px ${v("--font") || "system-ui"}`;

    // La voz: cada tramo se pinta según cuánto se aleja de la nota que toca en ese momento.
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    let prev: { px: number; py: number; i: number } | null = null;
    let last: { px: number; py: number; c: string } | null = null;
    for (const p of sung) {
      if (p.midi === null) {
        prev = null;
        continue;
      }
      const i = noteIndexAt(ref, p.t);
      const shown = foldOctave(p.midi, i >= 0 ? ref[i].midi : centre);
      const c = color[i >= 0 ? centsClass((shown - ref[i].midi) * 100) : "neutral"];
      const px = x(p.t);
      const py = Math.max(PAD.t, Math.min(h - PAD.b, y(shown)));
      // El salto de una nota a la siguiente no se une: no es un desvío, es el cambio de nota.
      if (prev && prev.i === i && Math.abs(py - prev.py) < row * 1.5) {
        ctx.strokeStyle = c;
        ctx.beginPath();
        ctx.moveTo(prev.px, prev.py);
        ctx.lineTo(px, py);
        ctx.stroke();
      }
      prev = { px, py, i };
      last = { px, py, c };
    }
    ctx.lineWidth = 1;

    // Cabezal y punto de la voz.
    if (live && now !== null) {
      ctx.strokeStyle = v("--text-2");
      ctx.beginPath();
      ctx.moveTo(x(now), PAD.t);
      ctx.lineTo(x(now), h - PAD.b);
      ctx.stroke();
      if (last && sung[sung.length - 1].midi !== null) {
        ctx.fillStyle = last.c;
        ctx.globalAlpha = 0.25;
        ctx.beginPath();
        ctx.arc(last.px, last.py, 11, 0, 2 * Math.PI);
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.beginPath();
        ctx.arc(last.px, last.py, 5, 0, 2 * Math.PI);
        ctx.fill();
      }
    }

    // Segundos del fragmento.
    ctx.fillStyle = v("--text-3");
    ctx.textAlign = "center";
    const step = duration > 40 ? 10 : duration > 16 ? 5 : duration > 8 ? 2 : 1;
    for (let t = 0; t <= duration; t += step) ctx.fillText(`${t} s`, x(t), h - PAD.b / 2);
  }, [notes, duration, lead, live, nn]);

  const schedule = useCallback(() => {
    cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(draw);
  }, [draw]);

  useImperativeHandle(
    ref,
    () => ({
      reset: () => {
        points.current = [];
        schedule();
      },
      push: (t, midi) => {
        points.current.push({ t, midi });
        schedule();
      },
    }),
    [schedule],
  );

  useEffect(() => {
    schedule();
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(schedule);
    ro.observe(el);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", schedule);
    return () => {
      ro.disconnect();
      mq.removeEventListener("change", schedule);
      cancelAnimationFrame(frame.current);
    };
  }, [schedule]);

  const described = notes?.length
    ? `Carril de notas: ${notes.length} notas de la melodía de referencia; tu voz se dibuja encima mientras cantás.`
    : "Carril de notas: tu voz se dibuja mientras cantás. Sin melodía de referencia no hay notas para seguir.";
  return (
    <div className={`lane${live ? " live" : ""}`} ref={wrap}>
      <canvas ref={canvas} role="img" aria-label={described} />
      {!notes?.length && !live && <p className="lane-empty">Cargá la melodía de referencia para ver acá las notas a seguir. Igual vas a ver tu voz en vivo.</p>}
    </div>
  );
});

export default LiveLane;
