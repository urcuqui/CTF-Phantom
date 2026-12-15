import type { Rate } from "@/types/api";

/** Missing values are unknown, never zero. */
export const UNKNOWN = "—";

export function isKnown<T>(value: T | null | undefined): value is T {
  return value !== null && value !== undefined;
}

export function pct(value: number | null | undefined, digits = 1): string {
  if (!isKnown(value) || Number.isNaN(value)) return UNKNOWN;
  return `${(value * 100).toFixed(digits)}%`;
}

export function fmtCI(ci: [number, number] | null | undefined): string {
  if (!ci) return UNKNOWN;
  return `[${pct(ci[0])}, ${pct(ci[1])}]`;
}

export function fmtRate(rate: Rate | null | undefined): string {
  if (!rate) return UNKNOWN;
  if (rate.n === 0 || !isKnown(rate.rate)) return `${rate.k}/${rate.n} (undefined: empty denominator)`;
  return `${rate.k}/${rate.n} = ${pct(rate.rate)} ${fmtCI(rate.ci95)}`;
}

export function fmtNumber(value: number | null | undefined, digits = 0): string {
  if (!isKnown(value) || Number.isNaN(value)) return UNKNOWN;
  return value.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function fmtDuration(seconds: number | null | undefined): string {
  if (!isKnown(seconds)) return UNKNOWN;
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const m = Math.floor(seconds / 60);
  return `${m} min ${Math.round(seconds - m * 60)} s`;
}

export function fmtBytes(bytes: number | null | undefined): string {
  if (!isKnown(bytes)) return UNKNOWN;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MiB`;
}

export function fmtBool(value: boolean | null | undefined, yes = "yes", no = "no"): string {
  if (!isKnown(value)) return UNKNOWN;
  return value ? yes : no;
}

export function fmtP(p: number | null | undefined): string {
  if (!isKnown(p)) return UNKNOWN;
  return p < 0.001 ? "< 0.001" : p.toFixed(3);
}

export function fmtTimestamp(value: string | null | undefined): string {
  if (!value) return UNKNOWN;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toISOString().replace("T", " ").replace(/\.\d+Z$/, "Z").replace(/:\d\dZ$/, " UTC").replace("Z", " UTC");
}

export function humanize(value: string | null | undefined): string {
  if (!value) return UNKNOWN;
  return value.replace(/_/g, " ");
}

export function shortHash(value: string | null | undefined, n = 12): string {
  if (!value) return UNKNOWN;
  return value.length > n ? `${value.slice(0, n)}…` : value;
}

/** Text form of any JSON value; artifacts are always shown as text, never as markup. */
export function jsonText(value: unknown): string {
  if (value === undefined) return UNKNOWN;
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}
