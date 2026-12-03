const MINUS = "−";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function price(x: number, decimals = 2): string {
  return x.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

/** Precio de niveles/rangos: sin decimales si el nivel es alto (>= 500). */
export function level(x: number, ref: number): string {
  return price(x, ref >= 500 ? 0 : 2);
}

export function pct(x: number, signed = true, decimals = 1): string {
  const s = (Math.abs(x) * 100).toFixed(decimals);
  if (!signed) return `${s}%`;
  return x < 0 ? `${MINUS}${s}%` : `+${s}%`;
}

export function pctInt(p: number): string {
  return `${Math.round(p * 100)}%`;
}

/** "2026-12-01" -> "Dec 1" (sin zonas horarias). */
export function dateShort(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}`;
}

/** "2026-12-02T09:14:05Z" -> "Dec 2, 2026, 09:14 UTC" (siempre UTC: no depende del navegador). */
export function dateTimeUtc(iso: string): string {
  return `${dateLong(iso.slice(0, 10))}, ${iso.slice(11, 16)} UTC`;
}

/** "2026-12-01" -> "Dec ’26" (ejes de series de varios años). */
export function dateMonthYear(iso: string): string {
  const [y, m] = iso.split("-").map(Number);
  return `${MONTHS[m - 1]} ’${String(y).slice(2)}`;
}

export function dateLong(iso: string): string {
  return `${dateShort(iso)}, ${iso.slice(0, 4)}`;
}

export const TREND_KEYS = ["1W", "3M", "6M", "12M"] as const;
export const TREND_LABEL = { "1W": "Now", "3M": "3 months", "6M": "6 months", "12M": "12 months" } as const;

export const HORIZON_LABEL = { "1W": "1 week", "3M": "3 months" } as const;
/** Forma adjetiva: "3-month outlook". */
export const HORIZON_ADJ = { "1W": "1-week", "3M": "3-month" } as const;
