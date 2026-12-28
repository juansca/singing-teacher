"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { formatClock } from "@/lib/format";
import { errorMessage } from "@/lib/hooks";
import { SOURCE_LABELS } from "@/lib/labels";
import { referenceExample, toLetterNotation } from "@/lib/notation";
import { midiToName } from "@/lib/pitch";
import { playNotes } from "@/lib/tone";
import type { TonePlayback } from "@/lib/tone";
import type { Fragment, Reference } from "@/lib/types";

import { useNotation } from "./NotationProvider";

interface Props {
  fragment: Fragment;
  /** La canción tiene video de YouTube: se puede sacar la melodía de ahí. */
  hasVideo: boolean;
  /** Cambia cuando la referencia se modificó desde otro lado (p. ej. «usar esta toma»). */
  reloadToken: number;
  disabled: boolean;
  onChanged: () => Promise<void>;
  /** Avisa cuando la referencia empieza o termina de sonar. */
  onPlayingChange?: (playing: boolean) => void;
}

const isSong = (file: File | null): boolean => /\.(mp3|wav|flac|ogg)$/i.test(file?.name ?? "");

const num = (text: string, fallback: number): number => {
  const v = Number(text.replace(",", "."));
  return text.trim() !== "" && Number.isFinite(v) ? v : fallback;
};

export default function ReferencePanel({ fragment, hasVideo, reloadToken, disabled, onChanged, onPlayingChange }: Props) {
  const { note: nn, notation } = useNotation();
  const example = referenceExample(notation);
  const [reference, setReference] = useState<Reference | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fromVideo, setFromVideo] = useState(false);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState(false);
  const playback = useRef<TonePlayback | null>(null);

  const [text, setText] = useState("");
  const [bpm, setBpm] = useState("");
  const [textOffset, setTextOffset] = useState("0");
  const [textTranspose, setTextTranspose] = useState("0");
  const [file, setFile] = useState<File | null>(null);
  const [fileOffset, setFileOffset] = useState("0");
  const [fileTranspose, setFileTranspose] = useState("0");
  const fileInput = useRef<HTMLInputElement>(null);

  const onPlayingRef = useRef(onPlayingChange);
  onPlayingRef.current = onPlayingChange;
  useEffect(() => {
    onPlayingRef.current?.(playing);
  }, [playing]);
  useEffect(() => () => onPlayingRef.current?.(false), []);

  const stopTone = useCallback(() => {
    playback.current?.stop();
    playback.current = null;
    setPlaying(false);
  }, []);

  useEffect(() => {
    let cancelled = false;
    stopTone();
    setError("");
    if (!fragment.has_reference) {
      setReference(null);
      return;
    }
    setLoading(true);
    api
      .getReference(fragment.id)
      .then((r) => {
        if (!cancelled) setReference(r);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorMessage(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [fragment.id, fragment.has_reference, reloadToken, stopTone]);

  useEffect(() => stopTone, [stopTone]);
  useEffect(() => {
    if (disabled) stopTone();
  }, [disabled, stopTone]);

  const run = async (action: () => Promise<Reference | void>) => {
    setBusy(true);
    setError("");
    stopTone();
    try {
      const result = await action();
      setReference(result ?? null);
      await onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const saveText = () => {
    if (!text.trim()) {
      setError(`Escribí al menos una nota, por ejemplo: ${example}`);
      return;
    }
    const bpmValue = bpm.trim() ? num(bpm, NaN) : null;
    if (bpmValue !== null && !(bpmValue > 20 && bpmValue < 400)) {
      setError("El BPM tiene que estar entre 20 y 400 (o dejalo vacío para usar segundos).");
      return;
    }
    void run(() => api.putReferenceText(fragment.id, { text: toLetterNotation(text), bpm: bpmValue, offset_s: num(textOffset, 0), transpose: Math.round(num(textTranspose, 0)) }));
  };

  const saveFile = () => {
    if (!file) {
      setError("Elegí un archivo .mid, .musicxml o el audio de la canción.");
      return;
    }
    void run(async () => {
      const ref = await api.putReferenceFile(fragment.id, file, num(fileOffset, 0), Math.round(num(fileTranspose, 0)));
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      return ref;
    });
  };

  const extractFromVideo = () => {
    setFromVideo(true);
    void run(() => api.referenceFromVideo(fragment.id)).finally(() => setFromVideo(false));
  };

  const remove = () => {
    if (!window.confirm("¿Borrar la melodía de referencia de este fragmento?")) return;
    void run(() => api.deleteReference(fragment.id));
  };

  const listen = () => {
    if (!reference) return;
    stopTone();
    const p = playNotes(reference.notes);
    playback.current = p;
    setPlaying(true);
    void p.done.then(() => {
      if (playback.current === p) {
        playback.current = null;
        setPlaying(false);
      }
    });
  };

  return (
    <details className="panel">
      <summary>
        Melodía de referencia
        <span className="tag">opcional</span>
        {fragment.has_reference ? (
          <span className="tag accent">
            cargada{reference ? ` · ${reference.notes.length} ${reference.notes.length === 1 ? "nota" : "notas"}` : ""}
          </span>
        ) : (
          <span className="small faint" style={{ fontWeight: 400 }}>
            sin cargar
          </span>
        )}
      </summary>
      <div className="panel-body stack">
        <p className="small muted">
          Sin referencia la app igual mide estabilidad, deriva y consistencia entre tomas, pero no puede comprobar si las notas son las de la composición. La app
          puede sacarla sola de la voz del video, o la cargás vos escrita o en un archivo.
        </p>

        {hasVideo && (
          <div className="stack tight">
            <div>
              <button type="button" className="btn primary" onClick={extractFromVideo} disabled={busy || disabled}>
                {fromVideo ? "Sacando la melodía del video…" : "♪ Sacar la melodía del video"}
              </button>
            </div>
            {fromVideo && <div className="busy-bar" role="progressbar" aria-label="Sacando la melodía del video" />}
            <p className="tiny faint">
              Baja el audio del video, separa la voz y saca las notas de este fragmento. Tarda unos segundos (la primera vez, un poco más). Es una aproximación: escuchala antes de
              usarla.
            </p>
          </div>
        )}

        {loading && <p className="small faint">Cargando la referencia…</p>}

        {reference && (
          <div className="stack tight">
            <div className="row between">
              <span className="small">
                <strong>Referencia actual</strong> <span className="muted">· {SOURCE_LABELS[reference.source] ?? reference.source}</span>
              </span>
              <div className="row" style={{ gap: 6 }}>
                {playing ? (
                  <button type="button" className="btn small" onClick={stopTone}>
                    ❚❚ Detener
                  </button>
                ) : (
                  <button type="button" className="btn small" onClick={listen} disabled={disabled}>
                    ▶ Escuchar referencia
                  </button>
                )}
                <button type="button" className="btn small ghost danger" onClick={remove} disabled={busy || disabled}>
                  Borrar referencia
                </button>
              </div>
            </div>
            <div className="ref-notes" aria-label="Notas de la referencia">
              {reference.notes.map((n, i) => (
                <span className="ref-note" key={i}>
                  {nn(n.name ?? midiToName(n.midi))}
                  <small className="num">
                    {formatClock(n.start_s, 1)}–{formatClock(n.end_s, 1)}
                  </small>
                </span>
              ))}
            </div>
            <p className="tiny faint">Los tiempos son desde el inicio del fragmento. La referencia se usa en las tomas que grabes de acá en adelante; las anteriores no se vuelven a medir.</p>
          </div>
        )}

        <div className="ref-forms">
          <form
            className="stack tight"
            onSubmit={(e) => {
              e.preventDefault();
              saveText();
            }}
          >
            <h3>Escribir las notas</h3>
            <label className="field">
              <span className="sr-only">Notas</span>
              <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={example} spellCheck={false} className="mono" />
              <span className="hint">
                nota:duración, y «r» para los silencios; por ejemplo <span className="mono">{example}</span>. Podés escribir Do Re Mi o C D E. Las duraciones son tiempos (negras) si
                indicás el BPM, o segundos si lo dejás vacío.
              </span>
            </label>
            <div className="inline-fields">
              <label className="field">
                <span>BPM</span>
                <input type="text" inputMode="decimal" value={bpm} onChange={(e) => setBpm(e.target.value)} placeholder="—" />
              </label>
              <label className="field">
                <span>Empieza a (s)</span>
                <input type="text" inputMode="decimal" value={textOffset} onChange={(e) => setTextOffset(e.target.value)} />
              </label>
              <label className="field">
                <span>Transporte</span>
                <input type="text" inputMode="numeric" value={textTranspose} onChange={(e) => setTextTranspose(e.target.value)} title="En semitonos (−12 = una octava abajo)" />
              </label>
            </div>
            <div>
              <button type="submit" className="btn small" disabled={busy || disabled}>
                Guardar notas
              </button>
            </div>
          </form>

          <form
            className="stack tight"
            onSubmit={(e) => {
              e.preventDefault();
              saveFile();
            }}
          >
            <h3>Subir un archivo</h3>
            <label className="field">
              <span className="sr-only">Archivo MIDI, MusicXML o audio de la canción</span>
              <input ref={fileInput} type="file" accept=".mid,.midi,.musicxml,.xml,.mp3,.wav,.flac,.ogg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              <span className="hint">
                MIDI (.mid) o MusicXML sin comprimir (.musicxml), con la melodía en una sola voz. O el audio de la canción completa (.mp3, .wav, .flac, .ogg): la app separa la
                voz y saca las notas de este fragmento. Es una aproximación: escuchala antes de usarla.
              </span>
            </label>
            <div className="inline-fields">
              <label className="field">
                <span>{isSong(file) ? "Desfase con el video (s)" : "Empieza a (s)"}</span>
                <input
                  type="text"
                  inputMode="decimal"
                  value={fileOffset}
                  onChange={(e) => setFileOffset(e.target.value)}
                  title={isSong(file) ? "Cuántos segundos más tarde suena la canción en el video que en el archivo (0 si coinciden)" : undefined}
                />
              </label>
              <label className="field">
                <span>Transporte</span>
                <input type="text" inputMode="numeric" value={fileTranspose} onChange={(e) => setFileTranspose(e.target.value)} title="En semitonos (−12 = una octava abajo)" />
              </label>
            </div>
            <div>
              <button type="submit" className="btn small" disabled={busy || disabled}>
                {busy && isSong(file) ? "Sacando la melodía…" : "Subir archivo"}
              </button>
            </div>
            <p className="tiny faint">
              También podés usar una grabación como referencia (tuya o de tu profesor, si tenés permiso para usarla): elegila en «Tomas» y tocá «Usar como referencia».
            </p>
          </form>
        </div>

        {error && (
          <p className="note error" role="alert">
            {error}
          </p>
        )}
      </div>
    </details>
  );
}
