"use client";

import { formatClock, formatNumber, formatSigned } from "@/lib/format";
import { DIRECTION_LABELS, eventLabel, FLAG_LABELS, isExpressive, isNotRecorded, QUALITY_LABELS } from "@/lib/labels";
import type { NoteAnalysis, VocalAnalysis } from "@/lib/types";

import { useNotation } from "./NotationProvider";

function Stat({ k, v, sub }: { k: string; v: string; sub?: string }) {
  return (
    <div className="stat">
      <div className="k">{k}</div>
      <div className="v">
        {v} {sub && <small>{sub}</small>}
      </div>
    </div>
  );
}

/** Aviso de calidad en lenguaje llano (vista simple y técnica). */
export function QualityNotice({ analysis }: { analysis: VocalAnalysis }) {
  const { text: nt } = useNotation();
  const q = analysis.quality;
  const doubtfulFit = analysis.reference.fit === "dudosa";
  const lead = q.level === "baja" ? "Esta toma no se pudo medir bien." : q.level === "media" ? "La medición de esta toma es aproximada." : "";
  // Las advertencias siempre se muestran, también en la vista simple: ahí se explica, por ejemplo, un mal calce con la referencia.
  const lines = [lead, ...q.warnings.map((w) => nt(w))].filter(Boolean);
  if (doubtfulFit && q.warnings.length === 0) lines.push("Lo que cantaste no calza bien con la melodía de referencia: tomá los desvíos con cuidado.");
  if (lines.length === 0) return null;
  return (
    <p className="note warn" role="status">
      {lines.join(" ")}
    </p>
  );
}

/** Franja de resumen de la vista técnica. */
export function SummaryStrip({ analysis }: { analysis: VocalAnalysis }) {
  const { text: nt } = useNotation();
  const s = analysis.summary;
  const r = analysis.reference;
  const q = analysis.quality;
  const semis = r.transposition_semitones;
  return (
    <div className="stack tight">
      <div className="stats">
        <Stat k="Notas medidas" v={String(s.n_notes)} sub={`· ${s.reliable_notes} ${s.reliable_notes === 1 ? "confiable" : "confiables"}`} />
        <Stat k="Desvío medio" v={s.mean_abs_cents === null ? "–" : formatNumber(s.mean_abs_cents)} sub={s.mean_abs_cents === null ? undefined : "cents"} />
        <Stat k="A menos de 25 cents" v={s.pct_within_25_cents === null ? "–" : `${Math.round(s.pct_within_25_cents)} %`} />
        <Stat
          k="Transporte"
          v={semis === null || semis === undefined ? "–" : semis === 0 ? "0" : formatSigned(semis)}
          sub={semis ? (Math.abs(semis) === 1 ? "semitono" : "semitonos") : undefined}
        />
        <Stat k="Latencia estimada" v={r.time_offset_s === null || r.time_offset_s === undefined ? "–" : formatSigned(r.time_offset_s * 1000)} sub={r.time_offset_s === null ? undefined : "ms"} />
        <Stat k="Calidad de señal (voz/ruido)" v={QUALITY_LABELS[q.level] ?? q.level} sub={q.snr_db === null ? undefined : `· ${Math.round(q.snr_db)} dB`} />
        {r.fit && (
          <Stat
            k="Calce con la referencia"
            v={r.fit === "buena" ? "Bueno" : "Dudoso"}
            sub={r.fit_error_semitones === null || r.fit_error_semitones === undefined ? undefined : `±${formatNumber(r.fit_error_semitones, 1)} semitonos`}
          />
        )}
      </div>
      {r.note && <p className="tiny faint">{nt(r.note)}</p>}
    </div>
  );
}

function KV({ k, v }: { k: string; v: string }) {
  return (
    <div className="kv">
      <div className="k">{k}</div>
      <div className="v">{v}</div>
    </div>
  );
}

const cents = (v: number | null) => (v === null ? "–" : `${formatSigned(v)} cents`);

/** Inspector de la nota seleccionada (vista técnica). */
export function NoteInspector({ analysis, note, onSelect }: { analysis: VocalAnalysis; note: NoteAnalysis | null; onSelect: (id: string | null) => void }) {
  const { note: nn } = useNotation();
  const notes = analysis.notes;
  if (notes.length === 0) return <p className="small muted">No se detectaron notas en esta toma.</p>;
  const index = note ? notes.findIndex((n) => n.id === note.id) : -1;
  const go = (delta: number) => {
    const next = index < 0 ? 0 : Math.max(0, Math.min(notes.length - 1, index + delta));
    onSelect(notes[next].id);
  };
  return (
    <div className="stack">
      <div className="row between">
        <h3>
          {note ? `Nota ${index + 1} de ${notes.length}` : "Inspector de nota"}
          {note && <span className="faint" style={{ textTransform: "none", letterSpacing: 0 }}> · {formatClock(note.start_s, 2)}–{formatClock(note.end_s, 2)}</span>}
        </h3>
        <div className="row" style={{ gap: 6 }}>
          <button type="button" className="btn small" onClick={() => go(-1)} disabled={index === 0} aria-label="Nota anterior">
            ←
          </button>
          <button type="button" className="btn small" onClick={() => go(1)} disabled={index === notes.length - 1} aria-label="Nota siguiente">
            →
          </button>
        </div>
      </div>
      {!note ? (
        <p className="small muted">Tocá una nota en el gráfico (o usá las flechas) para ver sus mediciones.</p>
      ) : isNotRecorded(note) ? (
        <div className="stack tight">
          <div className="inspector">
            <KV k="Objetivo" v={nn(note.target_name) || "–"} />
            <KV k="Cantada" v="no se grabó" />
          </div>
          <p className="note">Esta nota de la referencia quedó fuera de la grabación (la toma empezó después o terminó antes). No cuenta como error.</p>
        </div>
      ) : (
        <>
          <div className="inspector">
            <KV k="Objetivo" v={nn(note.target_name) || "sin referencia"} />
            <KV k="Cantada" v={note.pitch_name ? `${nn(note.pitch_name)}${note.pitch_hz ? ` · ${formatNumber(note.pitch_hz, 1)} Hz` : ""}` : "–"} />
            <KV k="Ataque" v={cents(note.onset_cents)} />
            <KV k="Centro" v={cents(note.core_cents)} />
            <KV k="Final" v={cents(note.end_cents)} />
            <KV k="Deriva centro→final" v={note.drift_total_cents === null ? "–" : `${formatSigned(note.drift_total_cents)} cents${note.drift_cents_per_s === null ? "" : ` (${formatSigned(note.drift_cents_per_s, 1)}/s)`}`} />
            <KV k="Estabilidad" v={note.stability_cents === null ? "–" : `±${formatNumber(note.stability_cents, 1)} cents`} />
            <KV
              k="Vibrato"
              v={
                note.vibrato?.present
                  ? `${formatNumber(note.vibrato.rate_hz, 1)} Hz · ±${formatNumber(note.vibrato.extent_cents)} cents`
                  : "no se detectó"
              }
            />
            <KV k="Volumen al final" v={note.energy ? `${formatSigned(note.energy.end_drop_db, 1)} dB` : "–"} />
            <KV
              k="Entrada"
              v={
                note.timing?.onset_dev_s === null || note.timing?.onset_dev_s === undefined
                  ? "–"
                  : `${formatSigned(note.timing.onset_dev_s * 1000)} ms${Math.abs(note.timing.onset_dev_s) < 0.005 ? "" : note.timing.onset_dev_s > 0 ? " (tarde)" : " (antes)"}`
              }
            />
            <KV k="Duración" v={`${formatNumber(note.duration_s, 2)} s`} />
            <KV k="Confianza" v={`${Math.round(note.confidence * 100)} %`} />
          </div>
          {note.deviation_basis === "nearest_semitone" && <p className="tiny faint">Sin referencia, los cents se miden contra el semitono más cercano a lo que cantaste.</p>}
          {note.vibrato?.present && <p className="tiny faint">El vibrato es un posible recurso expresivo, no un error.</p>}
          {note.flags.filter((f) => FLAG_LABELS[f]).map((f) => (
            <p className="tiny faint" key={f}>
              {FLAG_LABELS[f]}.
            </p>
          ))}
        </>
      )}
    </div>
  );
}

/** Lista de eventos acústicos de la toma (vista técnica). */
export function EventList({ analysis, onSelectNote }: { analysis: VocalAnalysis; onSelectNote: (id: string | null) => void }) {
  const { text: nt } = useNotation();
  if (analysis.events.length === 0) return <p className="small muted">No se detectaron eventos en esta toma.</p>;
  return (
    <ul className="event-list">
      {analysis.events.map((ev) => {
        const expressive = isExpressive(ev.type, ev.possibly_expressive);
        const notRecorded = ev.type === "note_missing" && isNotRecorded(analysis.notes.find((n) => n.id === ev.note_id));
        return (
          <li key={ev.id}>
            <button type="button" onClick={() => onSelectNote(ev.note_id)} disabled={!ev.note_id} title={ev.note_id ? "Ver la nota en el gráfico" : undefined}>
              <span className="ev-name">{notRecorded ? "Nota fuera de la toma" : eventLabel(ev.type)}</span>
              {ev.direction && <span className="faint">{DIRECTION_LABELS[ev.direction] ?? ev.direction}</span>}
              <span className="faint num">
                {formatClock(ev.start_s, 1)}–{formatClock(ev.end_s, 1)}
              </span>
              {expressive && <span className="tag">posible recurso expresivo</span>}
              {notRecorded && <span className="tag">no se grabó, no es un error</span>}
              <span className="ev-desc">{nt(ev.description)}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
