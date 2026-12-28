"use client";

import { formatTimeOfDay } from "@/lib/format";
import { metricLabel } from "@/lib/labels";
import type { Message } from "@/lib/types";

import { useNotation } from "./NotationProvider";
import { BeforeAfter, VerdictBadge } from "./Verdict";

interface Props {
  message: Message;
  /** Número de la toma sobre la que habla (0 si no es sobre una toma). */
  takeNumber: number;
  technical: boolean;
  /** Si se pasa, el mensaje es clickeable y muestra sus resaltados en el gráfico. */
  onPick?: () => void;
}

export default function TeacherMessage({ message, takeNumber, technical, onPick }: Props) {
  const { text: nt } = useNotation();
  const payload = message.payload ?? {};
  const reply = payload.reply;
  const evaluation = payload.evaluation ?? null;
  const instruction = reply?.next_step?.instruction?.trim() ?? "";
  const willMeasure = reply?.next_step?.will_measure?.trim() ?? "";
  const highlights = reply?.highlights?.length ?? 0;
  const hasDetails =
    technical &&
    Boolean(reply) &&
    Boolean(
      reply!.observations.length ||
        reply!.hypotheses.length ||
        reply!.principle ||
        reply!.skills_used.length ||
        payload.tools?.length ||
        payload.grounding_warnings?.length ||
        evaluation?.side_effects?.length ||
        evaluation?.also_improved?.length,
    );

  return (
    <article
      className={`msg-teacher${onPick ? " clickable" : ""}`}
      onClick={
        onPick
          ? (e) => {
              // Los clics dentro del detalle técnico o en controles no cambian la toma seleccionada.
              if ((e.target as HTMLElement).closest("details, button, a")) return;
              onPick();
            }
          : undefined
      }
    >
      <div className="who">
        <b>Profesor</b>
        {takeNumber > 0 && <span>sobre la toma {takeNumber}</span>}
        <span className="num">{formatTimeOfDay(message.created_at)}</span>
        {payload.mode === "basic" && (
          <span className="tag" title="Respuesta generada sin el modelo conversacional">
            modo básico
          </span>
        )}
      </div>

      {evaluation && (
        <div className="verdict">
          <VerdictBadge verdict={evaluation.verdict} />
          {evaluation.result ? (
            <span>
              {metricLabel(evaluation.result.metric)}
              {evaluation.result.where && evaluation.result.where !== "global" ? ` en ${nt(evaluation.result.where)}` : ""}: <BeforeAfter change={evaluation.result} />
            </span>
          ) : (
            <span>{nt(evaluation.reason)}</span>
          )}
        </div>
      )}

      <p className="text">{nt(message.content)}</p>

      {/* En la vista simple la consigna ya está en el texto y queda fija junto al grabador ("Consigna actual"). */}
      {technical && instruction && (
        <div className="next-step">
          <b>Para el próximo intento</b>
          {nt(instruction)}
          {willMeasure && <small>Voy a medir: {nt(willMeasure)}</small>}
        </div>
      )}

      {onPick && highlights > 0 && (
        <button type="button" className="btn small ghost" style={{ alignSelf: "flex-start" }} onClick={onPick}>
          Ver en el gráfico
        </button>
      )}

      {payload.fallback_note && <p className="tiny faint">{payload.fallback_note}</p>}

      {hasDetails && reply && (
        <details className="msg-details">
          <summary>En qué se basó</summary>
          {reply.observations.length > 0 && (
            <>
              <h4>Observaciones</h4>
              <ul>
                {reply.observations.map((o, i) => (
                  <li key={i}>
                    <code>{o.source}</code> {nt(o.statement)}
                  </li>
                ))}
              </ul>
            </>
          )}
          {evaluation && (evaluation.also_improved?.length > 0 || evaluation.side_effects?.length > 0) && (
            <>
              <h4>Otros cambios medidos</h4>
              <ul>
                {(evaluation.also_improved ?? []).map((c, i) => (
                  <li key={`up${i}`}>
                    Mejoró · {metricLabel(c.metric)} ({nt(c.where)}): <BeforeAfter change={c} />
                  </li>
                ))}
                {(evaluation.side_effects ?? []).map((c, i) => (
                  <li key={`down${i}`}>
                    Empeoró · {metricLabel(c.metric)} ({nt(c.where)}): <BeforeAfter change={c} />
                  </li>
                ))}
              </ul>
            </>
          )}
          {reply.hypotheses.length > 0 && (
            <>
              <h4>Hipótesis</h4>
              <ul>
                {reply.hypotheses.map((h, i) => (
                  <li key={i}>
                    {nt(h.statement)}
                    {h.alternatives.length > 0 && <div className="faint">Otras explicaciones posibles: {nt(h.alternatives.join(" "))}</div>}
                  </li>
                ))}
              </ul>
            </>
          )}
          {reply.principle && (
            <>
              <h4>Principio</h4>
              <p>{nt(reply.principle)}</p>
            </>
          )}
          {reply.skills_used.length > 0 && (
            <>
              <h4>Habilidades usadas</h4>
              <p>
                {reply.skills_used.map((s) => (
                  <code key={s} style={{ marginRight: 6 }}>
                    {s}
                  </code>
                ))}
              </p>
            </>
          )}
          {(payload.tools?.length ?? 0) > 0 && (
            <>
              <h4>Herramientas consultadas</h4>
              <ul>
                {payload.tools!.map((t, i) => (
                  <li key={i}>
                    <code>{t.tool}</code>
                    {t.error && " (falló)"}
                  </li>
                ))}
              </ul>
            </>
          )}
          {(payload.grounding_warnings?.length ?? 0) > 0 && (
            <>
              <h4>Advertencias de respaldo</h4>
              <ul>
                {payload.grounding_warnings!.map((w, i) => (
                  <li key={i}>{nt(w)}</li>
                ))}
              </ul>
            </>
          )}
        </details>
      )}
    </article>
  );
}
