"use client";

import { formatTimeOfDay } from "@/lib/format";
import { centsClass } from "@/lib/pitch";
import type { AttemptOut } from "@/lib/types";

interface Props {
  attempts: AttemptOut[];
  selectedId: number | null;
  disabled: boolean;
  onSelect: (id: number) => void;
  onCompare: (otherId: number) => void;
  onUseAsReference: (id: number) => void;
  onDeleteAudio: (id: number) => void;
  onDelete: (id: number) => void;
}

const DOT: Record<string, string> = { good: "ok", warn: "warn", off: "off", neutral: "" };

export default function TakesStrip({ attempts, selectedId, disabled, onSelect, onCompare, onUseAsReference, onDeleteAudio, onDelete }: Props) {
  const selected = attempts.find((a) => a.id === selectedId) ?? null;
  const others = selected ? attempts.filter((a) => a.id !== selected.id && a.fragment_id === selected.fragment_id) : [];
  const number = (id: number) => attempts.findIndex((a) => a.id === id) + 1;
  const multiFragment = new Set(attempts.map((a) => a.fragment_id)).size > 1;

  if (attempts.length === 0) {
    return (
      <div className="empty">
        <strong>Todavía no hay tomas</strong>
        Poné la canción, cantá el fragmento y acá vas a ver cada intento.
      </div>
    );
  }

  return (
    <div>
      <div className="takes" role="group" aria-label="Tomas de la sesión">
        {attempts.map((a, i) => {
          const mean = a.has_reference ? a.summary.mean_abs_cents : null;
          const hasMean = mean !== null && mean !== undefined;
          return (
            <button type="button" key={a.id} className="take" aria-pressed={a.id === selectedId} onClick={() => onSelect(a.id)}>
              <b>Toma {i + 1}</b>
              <span className="faint num">{formatTimeOfDay(a.created_at)}</span>
              {multiFragment && <span className="faint">{a.fragment_label}</span>}
              {a.quality === "baja" ? (
                <span className="faint">señal baja</span>
              ) : hasMean ? (
                <span className="row num" style={{ gap: 5 }} title="Desvío medio respecto de la referencia">
                  <i className={`dot ${DOT[centsClass(mean)]}`} aria-hidden="true" />±{Math.round(mean)} cents
                </span>
              ) : (
                <span className="faint">sin ref.</span>
              )}
            </button>
          );
        })}
      </div>

      {selected && (
        <div className="take-actions">
          <span className="small muted">Toma {number(selected.id)}:</span>
          <select
            value=""
            disabled={disabled || others.length === 0}
            onChange={(e) => {
              if (e.target.value) onCompare(Number(e.target.value));
            }}
            aria-label="Comparar con otra toma"
            title={others.length === 0 ? "Grabá otra toma de este fragmento para comparar" : undefined}
          >
            <option value="">Comparar con…</option>
            {others.map((o) => (
              <option key={o.id} value={o.id}>
                Toma {number(o.id)} ({formatTimeOfDay(o.created_at)})
              </option>
            ))}
          </select>
          <button type="button" className="btn small ghost" disabled={disabled} onClick={() => onUseAsReference(selected.id)} title="Solo con grabaciones que tengas derecho a usar (tuyas o de tu profesor)">
            Usar como referencia
          </button>
          <span className="grow" />
          {selected.has_audio && (
            <button type="button" className="btn small ghost" disabled={disabled} onClick={() => onDeleteAudio(selected.id)} title="Borra la grabación y conserva las mediciones">
              Borrar audio
            </button>
          )}
          <button type="button" className="btn small ghost danger" disabled={disabled} onClick={() => onDelete(selected.id)}>
            Borrar toma
          </button>
        </div>
      )}
    </div>
  );
}
