"use client";

import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import type { RefObject } from "react";

import { api } from "@/lib/api";
import { formatClock, parseClock } from "@/lib/format";
import { errorMessage } from "@/lib/hooks";
import type { Fragment, Song } from "@/lib/types";

import type { PlayerHandle } from "./YouTubePlayer";

interface Props {
  song: Song;
  selectedId: number | null;
  onSelect: (id: number | null) => void;
  player: RefObject<PlayerHandle | null>;
  /** Mientras se graba no se puede tocar el reproductor ni editar. */
  disabled: boolean;
  onChanged: () => Promise<void>;
}

type Mode = "view" | "new" | "edit";

export interface FragmentHandle {
  /** Reproduce el fragmento elegido (comando de voz). Devuelve `false` si no se puede. */
  preview(): boolean;
}

const FragmentPanel = forwardRef<FragmentHandle, Props>(function FragmentPanel({ song, selectedId, onSelect, player, disabled, onChanged }, ref) {
  const hasVideo = Boolean(song.video_id);
  const fragments = song.fragments;
  const selected = fragments.find((f) => f.id === selectedId) ?? null;

  const [mode, setMode] = useState<Mode>("view");
  const [label, setLabel] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [previewing, setPreviewing] = useState(false);
  const previewTimer = useRef<number | null>(null);

  const editing = mode !== "view" || fragments.length === 0;

  const openForm = useCallback(
    (next: Mode, f: Fragment | null) => {
      setError("");
      setMode(next);
      if (next === "edit" && f) {
        setLabel(f.label);
        setStart(formatClock(f.start_s, 1));
        setEnd(formatClock(f.end_s, 1));
      } else {
        setLabel(`Fragmento ${fragments.length + 1}`);
        const now = hasVideo ? (player.current?.getCurrentTime() ?? 0) : 0;
        setStart(formatClock(now, 1));
        setEnd(formatClock(now + (hasVideo ? 15 : 30), 1));
      }
    },
    [fragments.length, hasVideo, player],
  );

  // Canción nueva sin fragmentos: se abre el formulario directamente.
  useEffect(() => {
    if (fragments.length === 0 && mode === "view") openForm("new", null);
  }, [fragments.length, mode, openForm]);

  const stopPreview = useCallback(
    (pause: boolean) => {
      if (previewTimer.current !== null) {
        window.clearInterval(previewTimer.current);
        previewTimer.current = null;
      }
      if (pause) player.current?.pause();
      setPreviewing(false);
    },
    [player],
  );

  useEffect(() => () => stopPreview(false), [stopPreview]);
  useEffect(() => {
    if (disabled) stopPreview(false);
  }, [disabled, stopPreview]);

  const preview = (startS: number, endS: number): boolean => {
    const p = player.current;
    if (!p?.isReady()) {
      setError("El reproductor todavía no está listo.");
      return false;
    }
    stopPreview(false);
    setError("");
    p.seekTo(startS);
    p.play();
    setPreviewing(true);
    const began = performance.now();
    previewTimer.current = window.setInterval(() => {
      const t = p.getCurrentTime();
      // Los primeros instantes el reproductor todavía puede informar la posición anterior.
      if (performance.now() - began > 600 && (t >= endS || t < startS - 1)) stopPreview(t >= endS);
    }, 100);
    return true;
  };
  const previewRef = useRef(preview);
  previewRef.current = preview;
  const stateRef = useRef({ selected, disabled, hasVideo });
  stateRef.current = { selected, disabled, hasVideo };
  useImperativeHandle(
    ref,
    () => ({
      preview: () => {
        const { selected: f, disabled: off, hasVideo: video } = stateRef.current;
        if (!f || off || !video) return false;
        return previewRef.current(f.start_s, f.end_s);
      },
    }),
    [],
  );

  const formTimes = (): { startS: number; endS: number } | null => {
    const startS = parseClock(start);
    const endS = parseClock(end);
    if (startS === null || endS === null) {
      setError("Escribí los tiempos como minutos:segundos (por ejemplo 1:23.5) o en segundos.");
      return null;
    }
    if (endS <= startS) {
      setError("El fragmento tiene que terminar después de empezar.");
      return null;
    }
    return { startS, endS };
  };

  const mark = (which: "start" | "end") => {
    const p = player.current;
    if (!p?.isReady()) {
      setError("El reproductor todavía no está listo.");
      return;
    }
    const text = formatClock(p.getCurrentTime(), 1);
    if (which === "start") setStart(text);
    else setEnd(text);
    setError("");
  };

  const save = async () => {
    const times = formTimes();
    if (!times) return;
    if (!label.trim()) {
      setError("Ponele un nombre al fragmento.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const body = { label: label.trim(), start_s: times.startS, end_s: times.endS };
      const saved = mode === "edit" && selected ? await api.updateFragment(selected.id, body) : await api.createFragment(song.id, body);
      await onChanged();
      onSelect(saved.id);
      setMode("view");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!selected) return;
    const takes = selected.attempts_count;
    const question = takes > 0 ? `¿Borrar el fragmento «${selected.label}» y sus ${takes} ${takes === 1 ? "toma" : "tomas"}?` : `¿Borrar el fragmento «${selected.label}»?`;
    if (!window.confirm(question)) return;
    setBusy(true);
    setError("");
    try {
      await api.deleteFragment(selected.id);
      const rest = fragments.filter((f) => f.id !== selected.id);
      onSelect(rest.length ? rest[0].id : null);
      await onChanged();
      setMode("view");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <div className="row between">
        <h3>Fragmento</h3>
        {!editing && (
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="btn small ghost" disabled={disabled || !selected} onClick={() => openForm("edit", selected)}>
              Editar
            </button>
            <button type="button" className="btn small ghost" disabled={disabled} onClick={() => openForm("new", null)}>
              + Nuevo
            </button>
          </div>
        )}
      </div>

      {!editing ? (
        <>
          <label className="field">
            <span className="sr-only">Fragmento a practicar</span>
            <select value={selectedId ?? ""} disabled={disabled} onChange={(e) => onSelect(Number(e.target.value))}>
              {fragments.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.label} · {formatClock(f.start_s)}–{formatClock(f.end_s)}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <p className="small muted">
              De {formatClock(selected.start_s, 1)} a {formatClock(selected.end_s, 1)} ({(selected.end_s - selected.start_s).toFixed(1)} s) ·{" "}
              {selected.has_reference ? "con melodía de referencia" : "sin melodía de referencia"}
            </p>
          )}
          {hasVideo && selected && (
            <div className="row">
              {previewing ? (
                <button type="button" className="btn small" onClick={() => stopPreview(true)}>
                  ❚❚ Detener
                </button>
              ) : (
                <button type="button" className="btn small" disabled={disabled} onClick={() => preview(selected.start_s, selected.end_s)}>
                  ▶ Escuchar fragmento
                </button>
              )}
            </div>
          )}
        </>
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          {fragments.length === 0 && (
            <p className="small muted">
              {hasVideo
                ? "Marcá qué parte de la canción querés practicar: reproducí el video y tocá «Marcar inicio» y «Marcar fin»."
                : "Poné un nombre a la parte que vas a practicar. Sin video, los tiempos son solo orientativos."}
            </p>
          )}
          <label className="field">
            <span>Nombre</span>
            <input type="text" value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)} placeholder="Estrofa 1" />
          </label>
          <div className="frag-times">
            <label className="field">
              <span>Inicio</span>
              <input type="text" inputMode="decimal" value={start} onChange={(e) => setStart(e.target.value)} placeholder="0:43.0" />
            </label>
            <label className="field">
              <span>Fin</span>
              <input type="text" inputMode="decimal" value={end} onChange={(e) => setEnd(e.target.value)} placeholder="0:58.0" />
            </label>
            {hasVideo && (
              <>
                <button type="button" className="btn small" onClick={() => mark("start")}>
                  Marcar inicio
                </button>
                <button type="button" className="btn small" onClick={() => mark("end")}>
                  Marcar fin
                </button>
              </>
            )}
          </div>
          <div className="row">
            <button type="submit" className="btn primary small" disabled={busy}>
              Guardar
            </button>
            {hasVideo &&
              (previewing ? (
                <button type="button" className="btn small" onClick={() => stopPreview(true)}>
                  ❚❚ Detener
                </button>
              ) : (
                <button
                  type="button"
                  className="btn small"
                  onClick={() => {
                    const t = formTimes();
                    if (t) preview(t.startS, t.endS);
                  }}
                >
                  ▶ Escuchar fragmento
                </button>
              ))}
            {fragments.length > 0 && (
              <button type="button" className="btn small ghost" onClick={() => setMode("view")} disabled={busy}>
                Cancelar
              </button>
            )}
            {mode === "edit" && selected && (
              <button type="button" className="btn small ghost danger" onClick={() => void remove()} disabled={busy} style={{ marginLeft: "auto" }}>
                Borrar
              </button>
            )}
          </div>
        </form>
      )}

      {error && (
        <p className="note error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
});

export default FragmentPanel;
