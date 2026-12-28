"use client";

import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from "react";

import { formatClock, formatSigned } from "@/lib/format";
import { eventLabel, isExpressive, isNotRecorded } from "@/lib/labels";
import { centsClass, isNatural, labelStep, midiToName, noteIndexAt, pitchRange } from "@/lib/pitch";
import type { CentsClass } from "@/lib/pitch";
import type { AnalysisEvent, Contour, Highlight, NoteAnalysis, VocalAnalysis } from "@/lib/types";

import { useNotation } from "./NotationProvider";

export interface PitchTrack {
  key: string;
  label: string;
  analysis: VocalAnalysis;
  /** Segundos que se suman al tiempo de esta toma para alinearla con la principal. */
  shiftS?: number;
  /** URL del audio de la toma; `null` si fue borrado. */
  audioUrl?: string | null;
}

interface Props {
  /** La primera pista es la principal (referencia, notas y resaltados salen de ella). */
  tracks: PitchTrack[];
  highlights?: Highlight[];
  /** Al cambiar, los resaltados parpadean y el gráfico se trae a la vista. */
  flashToken?: number;
  selectedNoteId?: string | null;
  onSelectNote?: (id: string | null) => void;
  showEvents?: boolean;
  /** Avisa cuando empieza o termina de sonar el audio de una toma. */
  onPlayingChange?: (playing: boolean) => void;
}

export interface PitchCanvasHandle {
  /** Reproduce desde el principio la toma principal (comando de voz). `false` si no tiene audio. */
  play(): boolean;
}

interface Theme {
  grid: string;
  gridStrong: string;
  axis: string;
  ink: string;
  surface: string;
  ref: string;
  refEdge: string;
  refText: string;
  good: string;
  warn: string;
  off: string;
  neutral: string;
  before: string;
  env: string;
  highlight: string;
  highlightEdge: string;
  select: string;
  font: string;
}

const PAD = { l: 44, r: 12, t: 30, b: 46 };
const LANE_H = 18;
const FLASH_MS = 1800;

function readTheme(el: HTMLElement): Theme {
  const cs = getComputedStyle(el);
  const v = (name: string) => cs.getPropertyValue(name).trim();
  return {
    grid: v("--chart-grid"),
    gridStrong: v("--chart-grid-strong"),
    axis: v("--text-3"),
    ink: v("--text"),
    surface: v("--surface"),
    ref: v("--chart-ref"),
    refEdge: v("--chart-ref-edge"),
    refText: v("--accent-ink"),
    good: v("--pitch-good"),
    warn: v("--pitch-warn"),
    off: v("--pitch-off"),
    neutral: v("--chart-neutral"),
    before: v("--chart-before"),
    env: v("--chart-env"),
    highlight: v("--chart-highlight"),
    highlightEdge: v("--chart-highlight-edge"),
    select: v("--chart-select"),
    font: v("--font") || "system-ui, sans-serif",
  };
}

function classColor(theme: Theme, c: CentsClass): string {
  return c === "good" ? theme.good : c === "warn" ? theme.warn : c === "off" ? theme.off : theme.neutral;
}

function trackDuration(a: VocalAnalysis): number {
  const t = a.contour.t;
  return Math.max(a.summary.duration_s || 0, t.length ? t[t.length - 1] : 0);
}

/** Para cada frame del contorno, el índice de la nota a la que pertenece (o -1). */
function frameNotes(contour: Contour, notes: NoteAnalysis[]): Int16Array {
  const out = new Int16Array(contour.t.length).fill(-1);
  let j = 0;
  for (let i = 0; i < contour.t.length; i++) {
    const t = contour.t[i];
    while (j < notes.length && notes[j].end_s < t) j++;
    if (j < notes.length && t >= notes[j].start_s) out[i] = j;
  }
  return out;
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function fitText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let s = text;
  while (s.length > 1 && ctx.measureText(`${s}…`).width > maxWidth) s = s.slice(0, -1);
  return `${s.trimEnd()}…`;
}

interface Hover {
  x: number;
  t: number;
  rows: { key: string; label: string; color: string; value: string; sub?: string }[];
  note: NoteAnalysis | null;
  events: AnalysisEvent[];
}

const PitchCanvas = forwardRef<PitchCanvasHandle, Props>(function PitchCanvas(
  { tracks, highlights = [], flashToken = 0, selectedNoteId = null, onSelectNote, showEvents = false, onPlayingChange },
  ref,
) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const baseRef = useRef<HTMLCanvasElement>(null);
  const overRef = useRef<HTMLCanvasElement>(null);
  const audioRefs = useRef<Record<string, HTMLAudioElement | null>>({});
  const clockRefs = useRef<Record<string, HTMLSpanElement | null>>({});
  const cursorRef = useRef<number | null>(null);
  const hoverXRef = useRef<number | null>(null);
  const flashStartRef = useRef<number>(0);

  const [size, setSize] = useState({ w: 0, h: 0 });
  const [themeTick, setThemeTick] = useState(0);
  const [hover, setHover] = useState<Hover | null>(null);
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [audioError, setAudioError] = useState("");

  const { note: nn, text: nt } = useNotation();
  const main = tracks[0];
  const comparing = tracks.length > 1;
  const mainKey = main?.key ?? "";
  const hasReference = Boolean(main?.analysis.reference_track.length);

  // ----------------------------------------------------------------- geometría
  const geom = useMemo(() => {
    if (!main || size.w === 0) return null;
    let t0 = 0;
    let t1 = 1;
    const pitches: (number | null)[] = [];
    for (const tr of tracks) {
      const shift = tr.shiftS ?? 0;
      t0 = Math.min(t0, shift);
      t1 = Math.max(t1, trackDuration(tr.analysis) + shift);
      for (const m of tr.analysis.contour.midi) pitches.push(m);
    }
    for (const bar of main.analysis.reference_track) {
      pitches.push(bar.midi - 0.5, bar.midi + 0.5);
    }
    const [lo, hi] = pitchRange(pitches);
    const left = PAD.l;
    const right = size.w - PAD.r;
    const top = PAD.t;
    const bottom = size.h - PAD.b;
    const pw = Math.max(1, right - left);
    const ph = Math.max(1, bottom - top);
    return {
      t0,
      t1,
      lo,
      hi,
      left,
      right,
      top,
      bottom,
      pw,
      ph,
      x: (t: number) => left + ((t - t0) / (t1 - t0)) * pw,
      y: (m: number) => bottom - ((m - lo) / (hi - lo)) * ph,
      tAt: (px: number) => t0 + ((px - left) / pw) * (t1 - t0),
    };
  }, [tracks, main, size.w, size.h]);

  const mainFrames = useMemo(() => (main ? frameNotes(main.analysis.contour, main.analysis.notes) : new Int16Array(0)), [main]);

  // ------------------------------------------------------- tamaño, tema y HiDPI
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onTheme = () => setThemeTick((n) => n + 1);
    mq.addEventListener("change", onTheme);
    const dprMq = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
    dprMq.addEventListener("change", onTheme);
    return () => {
      ro.disconnect();
      mq.removeEventListener("change", onTheme);
      dprMq.removeEventListener("change", onTheme);
    };
  }, []);

  const prepare = useCallback(
    (canvas: HTMLCanvasElement | null): CanvasRenderingContext2D | null => {
      if (!canvas || size.w === 0) return null;
      const dpr = window.devicePixelRatio || 1;
      const w = Math.round(size.w * dpr);
      const h = Math.round(size.h * dpr);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size.w, size.h);
      return ctx;
    },
    [size.w, size.h],
  );

  // ----------------------------------------------------------------- capa base
  useEffect(() => {
    const wrap = wrapRef.current;
    const ctx = prepare(baseRef.current);
    if (!ctx || !wrap || !geom || !main) return;
    const th = readTheme(wrap);
    const g = geom;
    const a = main.analysis;
    const mainShift = main.shiftS ?? 0;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";

    // Grilla de semitonos con nombres de nota.
    const pxPerSemi = g.ph / (g.hi - g.lo);
    const step = labelStep(pxPerSemi);
    ctx.font = `11px ${th.font}`;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    let lastLabelY = Infinity;
    for (let m = Math.ceil(g.lo); m <= Math.floor(g.hi); m++) {
      const y = Math.round(g.y(m)) + 0.5;
      const isC = ((m % 12) + 12) % 12 === 0;
      if (step === 12 && !isC && !isNatural(m)) continue;
      ctx.strokeStyle = isC ? th.gridStrong : th.grid;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(g.left, y);
      ctx.lineTo(g.right, y);
      ctx.stroke();
      const wantsLabel = step === 1 || (step === 2 && isNatural(m)) || isC;
      if (wantsLabel && lastLabelY - y >= 12) {
        ctx.fillStyle = th.axis;
        ctx.fillText(nn(midiToName(m)), g.left - 8, y);
        lastLabelY = y;
      }
    }

    // Eje de tiempo.
    const span = g.t1 - g.t0;
    const tick = span <= 12 ? 1 : span <= 30 ? 2 : span <= 75 ? 5 : span <= 150 ? 10 : 30;
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = th.axis;
    for (let t = Math.ceil(g.t0 / tick) * tick; t <= g.t1 + 1e-6; t += tick) {
      const x = Math.round(g.x(t)) + 0.5;
      ctx.strokeStyle = th.grid;
      ctx.beginPath();
      ctx.moveTo(x, g.top);
      ctx.lineTo(x, g.bottom);
      ctx.stroke();
      ctx.fillText(span > 75 ? formatClock(t) : `${t} s`, Math.min(Math.max(x, g.left + 10), g.right - 10), size.h - 6);
    }

    // Envolvente de volumen (sutil, abajo).
    const c = a.contour;
    if (c.t.length > 1) {
      const envH = g.ph * 0.14;
      ctx.beginPath();
      ctx.moveTo(g.x(c.t[0] + mainShift), g.bottom);
      for (let i = 0; i < c.t.length; i++) {
        const level = Math.max(0, Math.min(1, (c.rms_db[i] + 50) / 50));
        ctx.lineTo(g.x(c.t[i] + mainShift), g.bottom - level * envH);
      }
      ctx.lineTo(g.x(c.t[c.t.length - 1] + mainShift), g.bottom);
      ctx.closePath();
      ctx.fillStyle = th.env;
      ctx.fill();
    }

    // Nota seleccionada: banda de fondo.
    const selected = selectedNoteId ? a.notes.find((n) => n.id === selectedNoteId) : undefined;
    if (selected) {
      ctx.fillStyle = th.select;
      ctx.fillRect(g.x(selected.start_s + mainShift), g.top, g.x(selected.end_s + mainShift) - g.x(selected.start_s + mainShift), g.ph);
    }

    // Resaltados del profesor.
    ctx.font = `600 11px ${th.font}`;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    highlights.forEach((h, i) => {
      const x0 = g.x(h.start_s + mainShift);
      const x1 = Math.max(x0 + 3, g.x(h.end_s + mainShift));
      ctx.fillStyle = th.highlight;
      ctx.fillRect(x0, g.top, x1 - x0, g.ph);
      ctx.strokeStyle = th.highlightEdge;
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x0 + 0.5, g.top);
      ctx.lineTo(x0 + 0.5, g.bottom);
      ctx.moveTo(x1 - 0.5, g.top);
      ctx.lineTo(x1 - 0.5, g.bottom);
      ctx.stroke();
      ctx.setLineDash([]);
      const maxW = Math.min(280, g.pw - 8);
      const label = fitText(ctx, nt(h.label), maxW);
      const lw = ctx.measureText(label).width;
      const lx = Math.max(g.left, Math.min(x0, g.right - lw));
      ctx.fillStyle = th.highlightEdge;
      ctx.fillText(label, lx, i % 2 === 0 ? 9 : 21);
    });

    // Barras de la referencia: el alto de la barra equivale a ±25 cents.
    if (a.reference_track.length) {
      ctx.font = `600 10.5px ${th.font}`;
      ctx.textBaseline = "middle";
      ctx.textAlign = "left";
      const barH = Math.max(6, pxPerSemi * 0.5);
      for (const bar of a.reference_track) {
        const x0 = g.x(bar.start_s + mainShift);
        const x1 = g.x(bar.end_s + mainShift);
        const w = Math.max(2, x1 - x0 - 2);
        const y = g.y(bar.midi) - barH / 2;
        roundRect(ctx, x0, y, w, barH, 4);
        ctx.fillStyle = th.ref;
        ctx.fill();
        ctx.strokeStyle = th.refEdge;
        ctx.lineWidth = 1;
        ctx.stroke();
        if (w >= 26) {
          ctx.fillStyle = th.refText;
          ctx.fillText(nn(bar.name), x0 + 4, y - 7 < g.top ? y + barH + 7 : y - 7);
        }
      }
    }

    // Curvas cantadas (primero la toma de comparación, encima la principal).
    const drawCurve = (contour: Contour, shift: number, colorAt: (i: number) => string, width: number) => {
      let open = false;
      let current = "";
      ctx.lineWidth = width;
      for (let i = 0; i < contour.t.length; i++) {
        const m = contour.midi[i];
        if (m === null || m === undefined) {
          if (open) ctx.stroke();
          open = false;
          continue;
        }
        const x = g.x(contour.t[i] + shift);
        const y = g.y(m);
        const color = colorAt(i);
        if (!open) {
          ctx.beginPath();
          ctx.strokeStyle = color;
          ctx.moveTo(x, y);
          // Un frame aislado igual se ve como un punto.
          ctx.lineTo(x + 0.01, y);
          open = true;
          current = color;
        } else if (color !== current) {
          ctx.lineTo(x, y);
          ctx.stroke();
          ctx.beginPath();
          ctx.strokeStyle = color;
          ctx.moveTo(x, y);
          current = color;
        } else {
          ctx.lineTo(x, y);
        }
      }
      if (open) ctx.stroke();
    };

    ctx.save();
    ctx.beginPath();
    ctx.rect(g.left, g.top - 4, g.pw, g.ph + 8);
    ctx.clip();
    for (let k = tracks.length - 1; k >= 1; k--) {
      drawCurve(tracks[k].analysis.contour, tracks[k].shiftS ?? 0, () => th.before, 2);
    }
    const noteColors = a.notes.map((n) => (!comparing && n.target_midi !== null ? classColor(th, centsClass(n.core_cents)) : comparing ? th.good : th.neutral));
    const fallback = comparing ? th.good : th.neutral;
    drawCurve(c, mainShift, (i) => (mainFrames[i] >= 0 ? noteColors[mainFrames[i]] : fallback), 2.5);
    ctx.restore();

    // Carril de notas: un segmento por nota, rotulado con su desvío.
    const laneY = g.bottom + 8;
    ctx.font = `600 10.5px ${th.font}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const n of a.notes) {
      const x0 = g.x(n.start_s + mainShift);
      const w = Math.max(3, g.x(n.end_s + mainShift) - x0 - 2);
      const isSel = n.id === selectedNoteId;
      if (isNotRecorded(n)) {
        // Nota de la referencia que no entró en la grabación: contorno punteado y neutro, nunca como error.
        roundRect(ctx, x0 + 0.5, laneY + 0.5, w - 1, LANE_H - 1, 4);
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = isSel ? th.ink : th.axis;
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.setLineDash([]);
        const label = w >= 64 ? "no grabada" : "–";
        if (ctx.measureText(label).width + 6 <= w) {
          ctx.fillStyle = th.axis;
          ctx.fillText(label, x0 + w / 2, laneY + LANE_H / 2 + 0.5);
        }
        continue;
      }
      const hasTarget = n.target_midi !== null;
      const color = hasTarget ? classColor(th, centsClass(n.core_cents)) : th.neutral;
      roundRect(ctx, x0, laneY, w, LANE_H, 4);
      ctx.globalAlpha = isSel ? 1 : 0.22;
      ctx.fillStyle = color;
      ctx.fill();
      ctx.globalAlpha = 1;
      if (isSel) {
        ctx.strokeStyle = th.ink;
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
      const text = hasTarget && n.core_cents !== null ? formatSigned(n.core_cents) : nn(n.pitch_name);
      if (text && ctx.measureText(text).width + 6 <= w) {
        ctx.fillStyle = isSel ? th.surface : th.ink;
        ctx.fillText(text, x0 + w / 2, laneY + LANE_H / 2 + 0.5);
      }
    }

    // Eventos como marcas pequeñas sobre el borde superior del gráfico.
    if (showEvents) {
      for (const ev of a.events) {
        const x = g.x((ev.start_s + ev.end_s) / 2 + mainShift);
        const y = g.top + 7;
        const expressive = isExpressive(ev.type, ev.possibly_expressive) || (ev.type === "note_missing" && isNotRecorded(a.notes.find((n) => n.id === ev.note_id)));
        ctx.beginPath();
        ctx.moveTo(x, y - 5);
        ctx.lineTo(x + 5, y);
        ctx.lineTo(x, y + 5);
        ctx.lineTo(x - 5, y);
        ctx.closePath();
        ctx.lineWidth = 1.5;
        if (expressive || ev.type === "low_confidence") {
          ctx.fillStyle = th.surface;
          ctx.fill();
          ctx.strokeStyle = th.axis;
          ctx.stroke();
        } else {
          ctx.fillStyle = th.warn;
          ctx.fill();
          ctx.strokeStyle = th.surface;
          ctx.stroke();
        }
      }
    }
  }, [prepare, geom, main, tracks, comparing, mainFrames, highlights, selectedNoteId, showEvents, themeTick, size.h, nn, nt]);

  // ------------------------------------------------- capa dinámica (cursor, etc.)
  const drawOverlay = useCallback(() => {
    const wrap = wrapRef.current;
    const ctx = prepare(overRef.current);
    if (!ctx || !wrap || !geom) return;
    const th = readTheme(wrap);
    const g = geom;
    const mainShift = main?.shiftS ?? 0;

    const elapsed = performance.now() - flashStartRef.current;
    if (flashStartRef.current > 0 && elapsed < FLASH_MS) {
      const alpha = 0.45 * Math.abs(Math.cos((elapsed / FLASH_MS) * Math.PI * 3)) * (1 - elapsed / FLASH_MS);
      ctx.globalAlpha = alpha;
      ctx.fillStyle = th.highlightEdge;
      for (const h of highlights) {
        const x0 = g.x(h.start_s + mainShift);
        ctx.fillRect(x0, g.top, Math.max(3, g.x(h.end_s + mainShift) - x0), g.ph);
      }
      ctx.globalAlpha = 1;
    }

    const hx = hoverXRef.current;
    if (hx !== null && hx >= g.left && hx <= g.right) {
      ctx.strokeStyle = th.axis;
      ctx.lineWidth = 1;
      ctx.setLineDash([2, 3]);
      ctx.beginPath();
      ctx.moveTo(Math.round(hx) + 0.5, g.top);
      ctx.lineTo(Math.round(hx) + 0.5, g.bottom + 8 + LANE_H);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    const cur = cursorRef.current;
    if (cur !== null) {
      const x = Math.max(g.left, Math.min(g.right, g.x(cur)));
      ctx.strokeStyle = th.ink;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x, g.top - 4);
      ctx.lineTo(x, g.bottom + 8 + LANE_H);
      ctx.stroke();
      ctx.fillStyle = th.ink;
      ctx.beginPath();
      ctx.arc(x, g.top - 4, 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }, [prepare, geom, main, highlights]);

  useEffect(() => {
    drawOverlay();
  }, [drawOverlay, themeTick]);

  // Parpadeo de los resaltados cuando el profesor los señala.
  const firstFlash = useRef(true);
  useEffect(() => {
    if (firstFlash.current) {
      firstFlash.current = false;
      return;
    }
    if (!flashToken) return;
    flashStartRef.current = performance.now();
    wrapRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    let raf = 0;
    const loop = () => {
      drawOverlay();
      if (performance.now() - flashStartRef.current < FLASH_MS) raf = requestAnimationFrame(loop);
      else {
        flashStartRef.current = 0;
        drawOverlay();
      }
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flashToken]);

  // ------------------------------------------------------------------- audio
  const stopAll = useCallback(() => {
    for (const el of Object.values(audioRefs.current)) el?.pause();
    setPlayingKey(null);
  }, []);

  // Al cambiar de toma se detiene el audio y se limpia el cursor.
  const trackKeys = tracks.map((t) => t.key).join("|");
  useEffect(() => {
    cursorRef.current = null;
    setActiveKey(null);
    setAudioError("");
    setHover(null);
    hoverXRef.current = null;
    return () => {
      for (const el of Object.values(audioRefs.current)) el?.pause();
      setPlayingKey(null);
    };
  }, [trackKeys]);

  const setClock = useCallback((key: string, t: number, total: number) => {
    const el = clockRefs.current[key];
    if (el) el.textContent = `${formatClock(t, 1)} / ${formatClock(total, 1)}`;
  }, []);

  useEffect(() => {
    if (!playingKey) return;
    const track = tracks.find((t) => t.key === playingKey);
    const el = audioRefs.current[playingKey];
    if (!track || !el) return;
    let raf = 0;
    const loop = () => {
      cursorRef.current = el.currentTime + (track.shiftS ?? 0);
      setClock(track.key, el.currentTime, trackDuration(track.analysis));
      drawOverlay();
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playingKey, tracks, drawOverlay, setClock]);

  const onPlayingRef = useRef(onPlayingChange);
  onPlayingRef.current = onPlayingChange;
  useEffect(() => {
    onPlayingRef.current?.(playingKey !== null);
  }, [playingKey]);
  useEffect(() => () => onPlayingRef.current?.(false), []);

  const toggle = useCallback(
    async (key: string) => {
      const el = audioRefs.current[key];
      if (!el) return;
      if (playingKey === key) {
        el.pause();
        setPlayingKey(null);
        return;
      }
      for (const [k, other] of Object.entries(audioRefs.current)) {
        if (k !== key) other?.pause();
      }
      setAudioError("");
      setActiveKey(key);
      try {
        if (el.ended) el.currentTime = 0;
        await el.play();
        setPlayingKey(key);
      } catch {
        setPlayingKey(null);
        setAudioError("No pude reproducir el audio de esta toma.");
      }
    },
    [playingKey],
  );

  const tracksRef = useRef(tracks);
  tracksRef.current = tracks;
  useImperativeHandle(
    ref,
    () => ({
      play: () => {
        const track = tracksRef.current[0];
        const el = track ? audioRefs.current[track.key] : null;
        if (!track?.audioUrl || !el) return false;
        setAudioError("");
        setActiveKey(track.key);
        try {
          el.currentTime = 0;
        } catch {
          /* todavía sin cargar: arranca desde el principio igual */
        }
        el.play().then(
          () => setPlayingKey(track.key),
          () => setAudioError("No pude reproducir el audio de esta toma."),
        );
        return true;
      },
    }),
    [],
  );

  const seekTo = useCallback(
    (t: number) => {
      const key = activeKey ?? playingKey ?? tracks.find((tr) => tr.audioUrl)?.key ?? null;
      const track = tracks.find((tr) => tr.key === key);
      if (track) {
        const el = audioRefs.current[track.key];
        const local = Math.max(0, Math.min(trackDuration(track.analysis), t - (track.shiftS ?? 0)));
        if (el) {
          try {
            el.currentTime = local;
          } catch {
            /* el audio todavía no cargó: se posiciona al reproducir */
          }
        }
        cursorRef.current = local + (track.shiftS ?? 0);
        setClock(track.key, local, trackDuration(track.analysis));
        setActiveKey(track.key);
      } else {
        cursorRef.current = t;
      }
      drawOverlay();
    },
    [activeKey, playingKey, tracks, drawOverlay, setClock],
  );

  // ------------------------------------------------------------- interacción
  const describe = useCallback(
    (px: number): Hover | null => {
      if (!geom || !main) return null;
      const t = geom.tAt(px);
      const rows: Hover["rows"] = [];
      const a = main.analysis;
      const localMain = t - (main.shiftS ?? 0);
      const idx = noteIndexAt(a.notes, localMain);
      const note = idx >= 0 ? a.notes[idx] : null;
      tracks.forEach((tr, k) => {
        const c = tr.analysis.contour;
        const local = t - (tr.shiftS ?? 0);
        const i = Math.round(local * c.fps);
        const m = i >= 0 && i < c.midi.length ? c.midi[i] : null;
        const color = k === 0 ? (comparing ? "var(--pitch-good)" : "var(--chart-neutral)") : "var(--chart-before)";
        if (m === null || m === undefined) {
          if (comparing) rows.push({ key: tr.key, label: tr.label, color, value: "sin voz" });
          return;
        }
        const trNote = k === 0 ? note : (tr.analysis.notes[noteIndexAt(tr.analysis.notes, local)] ?? null);
        if (trNote && trNote.target_midi !== null) {
          const cents = (m - trNote.target_midi) * 100;
          rows.push({ key: tr.key, label: tr.label, color, value: `${formatSigned(cents)} cents`, sub: `respecto de ${nn(trNote.target_name ?? midiToName(trNote.target_midi))}` });
        } else {
          const nearest = Math.round(m);
          rows.push({ key: tr.key, label: tr.label, color, value: nn(midiToName(nearest)), sub: `${formatSigned((m - nearest) * 100)} cents` });
        }
      });
      const events = showEvents && note ? a.events.filter((e) => e.note_id === note.id) : [];
      return { x: px, t, rows, note, events };
    },
    [geom, main, tracks, comparing, showEvents, nn],
  );

  const pointerX = (e: ReactPointerEvent<HTMLDivElement>) => e.clientX - e.currentTarget.getBoundingClientRect().left;

  const onMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!geom) return;
    const px = pointerX(e);
    if (px < geom.left || px > geom.right) {
      hoverXRef.current = null;
      setHover(null);
    } else {
      hoverXRef.current = px;
      setHover(describe(px));
    }
    drawOverlay();
  };

  const onLeave = () => {
    hoverXRef.current = null;
    setHover(null);
    drawOverlay();
  };

  const onClick = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!geom || !main) return;
    const px = Math.max(geom.left, Math.min(geom.right, pointerX(e)));
    const t = geom.tAt(px);
    seekTo(t);
    if (onSelectNote) {
      const idx = noteIndexAt(main.analysis.notes, t - (main.shiftS ?? 0));
      onSelectNote(idx >= 0 ? main.analysis.notes[idx].id : null);
    }
  };

  const onKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    if (!main) return;
    const notes = main.analysis.notes;
    if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && onSelectNote && notes.length) {
      e.preventDefault();
      const i = notes.findIndex((n) => n.id === selectedNoteId);
      const next = e.key === "ArrowRight" ? Math.min(notes.length - 1, i + 1) : Math.max(0, i < 0 ? 0 : i - 1);
      onSelectNote(notes[next].id);
    } else if (e.key === " " || e.key === "Enter") {
      const key = activeKey ?? tracks.find((t) => t.audioUrl)?.key;
      if (key) {
        e.preventDefault();
        void toggle(key);
      }
    } else if (e.key === "Escape" && onSelectNote) {
      onSelectNote(null);
    }
  };

  if (!main) return null;

  const a = main.analysis;
  const label = `Curva de afinación de ${main.label}: ${a.summary.n_notes} notas en ${formatClock(a.summary.duration_s, 1)}${
    a.summary.mean_abs_cents !== null && a.summary.mean_abs_cents !== undefined ? `, desvío medio de ${Math.round(a.summary.mean_abs_cents)} cents` : ""
  }.`;
  const tipLeft = hover ? Math.max(4, Math.min(size.w - 258, hover.x + 14)) : 0;

  return (
    <div>
      <div
        ref={wrapRef}
        className="pitch"
        role="img"
        aria-label={label}
        tabIndex={0}
        onPointerMove={onMove}
        onPointerLeave={onLeave}
        onPointerUp={onClick}
        onKeyDown={onKeyDown}
        data-track={mainKey}
      >
        <canvas ref={baseRef} />
        <canvas ref={overRef} />
        {hover && (hover.rows.length > 0 || hover.note) && (
          <div className="pitch-tip" style={{ left: tipLeft, top: PAD.t + 6 }}>
            {hover.rows.map((r) => (
              <div className="tip-row" key={r.key}>
                {comparing && <span className="key" style={{ background: r.color }} />}
                <span>
                  <strong>{r.value}</strong> {r.sub && <span className="tip-sub">{r.sub}</span>}
                  {comparing && <span className="tip-sub"> · {r.label}</span>}
                </span>
              </div>
            ))}
            <div className="tip-sub">
              {formatClock(hover.t, 2)}
              {hover.note && !comparing && (
                <>
                  {" · nota "}
                  {nn(hover.note.target_name ?? hover.note.pitch_name) || "?"}
                  {isNotRecorded(hover.note)
                    ? " (no se grabó)"
                    : hover.note.target_midi !== null && hover.note.core_cents !== null
                      ? `, centro ${formatSigned(hover.note.core_cents)} cents`
                      : ""}
                </>
              )}
            </div>
            {hover.events.map((ev) => (
              <div key={ev.id}>
                {ev.type === "note_missing" && isNotRecorded(hover.note) ? "Nota fuera de la toma" : eventLabel(ev.type)}
                {isExpressive(ev.type, ev.possibly_expressive) && <span className="tip-sub"> (posible recurso expresivo)</span>}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="pitch-bar">
        {tracks.map((tr) =>
          tr.audioUrl ? (
            <span className="row" key={tr.key} style={{ gap: 8 }}>
              <button type="button" className="btn small" onClick={() => void toggle(tr.key)} aria-pressed={playingKey === tr.key}>
                {playingKey === tr.key ? "❚❚ Pausar" : `▶ Escuchar ${tr.label.toLowerCase()}`}
              </button>
              <span
                className="mono tiny faint"
                ref={(el) => {
                  clockRefs.current[tr.key] = el;
                }}
              >
                {formatClock(0, 1)} / {formatClock(trackDuration(tr.analysis), 1)}
              </span>
              <audio
                ref={(el) => {
                  audioRefs.current[tr.key] = el;
                }}
                src={tr.audioUrl}
                preload="none"
                onEnded={() => {
                  setPlayingKey((k) => (k === tr.key ? null : k));
                  cursorRef.current = null;
                  drawOverlay();
                }}
                onPause={() => setPlayingKey((k) => (k === tr.key ? null : k))}
              />
            </span>
          ) : (
            <span className="small faint" key={tr.key}>
              El audio de {tr.label.toLowerCase()} fue borrado; quedan sus mediciones.
            </span>
          ),
        )}
        {playingKey && (
          <button type="button" className="btn small ghost" onClick={stopAll}>
            Detener
          </button>
        )}
        <div className="legend" aria-label="Referencias del gráfico">
          {comparing ? (
            <>
              {tracks.map((tr, k) => (
                <span key={tr.key}>
                  <i className="swatch" style={{ background: k === 0 ? "var(--pitch-good)" : "var(--chart-before)" }} />
                  {tr.label}
                </span>
              ))}
            </>
          ) : hasReference ? (
            <>
              <span>
                <i className="swatch" style={{ background: "var(--pitch-good)" }} />
                hasta 25 cents
              </span>
              <span>
                <i className="swatch" style={{ background: "var(--pitch-warn)" }} />
                25 a 50
              </span>
              <span>
                <i className="swatch" style={{ background: "var(--pitch-off)" }} />
                más de 50
              </span>
            </>
          ) : (
            <span>
              <i className="swatch" style={{ background: "var(--chart-neutral)" }} />
              tu voz (sin referencia)
            </span>
          )}
          {hasReference && (
            <span>
              <i className="swatch bar" />
              melodía de referencia
            </span>
          )}
        </div>
      </div>
      {audioError && (
        <p className="note error" role="alert" style={{ marginTop: 10 }}>
          {audioError}
        </p>
      )}
    </div>
  );
});

export default PitchCanvas;
