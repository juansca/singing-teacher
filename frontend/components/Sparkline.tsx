import type { ProgressPoint } from "@/lib/types";

/** Mini gráfico de una dimensión a lo largo de las sesiones (SVG dibujado a mano). */
export default function Sparkline({ series, unit }: { series: ProgressPoint[]; unit: string }) {
  if (series.length === 0) return null;
  const W = 220;
  const H = 48;
  const padX = 5;
  const padY = 7;
  const values = series.map((p) => p.value);
  const lo = Math.min(0, ...values);
  const hi = Math.max(...values, lo + (unit === "s" ? 0.05 : 5));
  const x = (i: number) => (series.length === 1 ? W / 2 : padX + (i / (series.length - 1)) * (W - 2 * padX));
  const y = (v: number) => H - padY - ((v - lo) / (hi - lo)) * (H - 2 * padY);
  const path = series.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  const last = series.length - 1;
  const digits = unit === "s" ? 2 : 0;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Evolución en ${series.length} sesiones: de ${values[0].toFixed(digits)} a ${values[last].toFixed(digits)} ${unit}`}>
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--chart-grid-strong)" strokeWidth={1} />
      {series.length > 1 && <path d={path} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
      {series.map((p, i) => (
        <circle key={p.session_id} cx={x(i)} cy={y(p.value)} r={i === last ? 4 : 2.5} fill={i === last ? "var(--accent)" : "var(--surface)"} stroke="var(--accent)" strokeWidth={1.5}>
          <title>{`${p.date} · ${p.song}: ${p.value.toFixed(digits)} ${unit} (${p.attempts} ${p.attempts === 1 ? "toma" : "tomas"})`}</title>
        </circle>
      ))}
    </svg>
  );
}
