"use client";

import { formatValue } from "@/lib/format";
import { isSignedMetric, metricLabel, VERDICT_ICONS, verdictClass, verdictLabel } from "@/lib/labels";
import type { MetricChange, Verdict } from "@/lib/types";

import { useNotation } from "./NotationProvider";

/** Veredicto con ícono y texto: el color nunca es la única señal. */
export function VerdictBadge({ verdict }: { verdict: string }) {
  return (
    <span className={`badge ${verdictClass(verdict)}`}>
      <span aria-hidden="true">{VERDICT_ICONS[verdict as Verdict] ?? "·"}</span>
      {verdictLabel(verdict)}
    </span>
  );
}

/** "−45 cents → −30 cents" */
export function BeforeAfter({ change }: { change: MetricChange }) {
  const signed = isSignedMetric(change.metric);
  return (
    <span className="num nowrap">
      {formatValue(change.before, change.unit, signed)}
      <span className="arrow" aria-label="pasó a">
        →
      </span>
      {formatValue(change.after, change.unit, signed)}
    </span>
  );
}

export function MetricChangeTable({ changes, showWhere = false }: { changes: MetricChange[]; showWhere?: boolean }) {
  const { text: nt } = useNotation();
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Medición</th>
            {showWhere && <th>Dónde</th>}
            <th className="num">Antes → después</th>
            <th>Resultado</th>
          </tr>
        </thead>
        <tbody>
          {changes.map((c, i) => (
            <tr key={`${c.metric}-${c.where}-${i}`}>
              <td>{metricLabel(c.metric)}</td>
              {showWhere && <td className="muted">{nt(c.where)}</td>}
              <td className="num">
                <BeforeAfter change={c} />
              </td>
              <td>
                <VerdictBadge verdict={c.verdict} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
