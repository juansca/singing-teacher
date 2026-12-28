/** Formato de tiempos, fechas y magnitudes para la interfaz. Lógica pura. */

/** 83.5 → "1:23" (o "1:23.5" con decimales). */
export function formatClock(seconds: number, decimals = 0): string {
  if (!Number.isFinite(seconds)) return "–";
  const sign = seconds < 0 ? "-" : "";
  const factor = Math.pow(10, decimals);
  const total = Math.round(Math.abs(seconds) * factor) / factor;
  const m = Math.floor(total / 60);
  const s = total - m * 60;
  const secs = s.toFixed(decimals).padStart(decimals ? 3 + decimals : 2, "0");
  return `${sign}${m}:${secs}`;
}

/** "83.5", "1:23.5", "1:02:03" o "1:23,5" → segundos; `null` si no se entiende. */
export function parseClock(text: string): number | null {
  const clean = text.trim().replace(",", ".");
  if (!clean) return null;
  const parts = clean.split(":");
  if (parts.length > 3) return null;
  let total = 0;
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i];
    const last = i === parts.length - 1;
    if (!(last ? /^\d+(\.\d+)?$/ : /^\d+$/).test(p)) return null;
    const v = Number(p);
    if (parts.length > 1 && i > 0 && v >= 60) return null;
    total = total * 60 + v;
  }
  return total;
}

/** Las fechas del backend son UTC sin zona horaria. */
export function parseApiDate(iso: string): Date {
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  return new Date(hasZone || !iso.includes("T") ? iso : `${iso}Z`);
}

export function formatDate(iso: string | null | undefined, locale = "es-AR"): string {
  if (!iso) return "–";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return d.toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(iso: string | null | undefined, locale = "es-AR"): string {
  if (!iso) return "–";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return `${d.toLocaleDateString(locale, { day: "numeric", month: "short" })}, ${d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })}`;
}

export function formatTimeOfDay(iso: string | null | undefined, locale = "es-AR"): string {
  if (!iso) return "–";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

const MINUS = "−";

/** 12.4 → "+12", -5 → "−5", 0 → "0". */
export function formatSigned(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return (0).toFixed(digits);
  return `${rounded > 0 ? "+" : MINUS}${Math.abs(rounded).toFixed(digits)}`;
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  const rounded = Number(value.toFixed(digits));
  return `${rounded < 0 ? MINUS : ""}${Math.abs(rounded).toFixed(digits)}`;
}

/** Decimales razonables para cada unidad de medición. */
export function unitDigits(unit: string): number {
  if (unit === "s") return 2;
  if (unit === "dB") return 1;
  return 0;
}

/** Valor con su unidad: (−44.9, "cents") → "−45 cents"; (83, "%") → "83 %". */
export function formatValue(value: number | null | undefined, unit: string, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  const digits = unitDigits(unit);
  return `${signed ? formatSigned(value, digits) : formatNumber(value, digits)} ${unit}`.trim();
}

/** 0.42 → "42 %". */
export function formatShare(fraction: number | null | undefined): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return "–";
  return `${Math.round(fraction * 100)} %`;
}

/** "sostener-mas-suave" → "Sostener mas suave". */
export function humanizeId(id: string): string {
  const text = id.replace(/[-_]+/g, " ").trim();
  return text ? text[0].toUpperCase() + text.slice(1) : id;
}

export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}
