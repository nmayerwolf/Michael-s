// Piezas visuales pequenas, sin estado. Direccion = color + icono + texto (nunca solo color).
import Link from "next/link";
import type { Card, Direction, Level, TrendState } from "@/lib/types";
import { TREND_KEYS, TREND_LABEL, pct, price } from "@/lib/format";

const LABEL: Record<Direction, string> = { bullish: "Bullish", neutral: "Neutral", bearish: "Bearish" };

export function Chip({ direction }: { direction: Direction }) {
  const icon =
    direction === "bullish" ? <path d="M3 10l4-6 4 6z" fill="currentColor" /> :
    direction === "bearish" ? <path d="M3 4l4 6 4-6z" fill="currentColor" /> :
    <path d="M2 7h10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />;
  return (
    <span className={`chip ${direction}`}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">{icon}</svg>
      {LABEL[direction]}
    </span>
  );
}

const TREND_CLASS: Record<TrendState, Direction> = { up: "bullish", down: "bearish", sideways: "neutral" };

/** Tendencia: mismo criterio que la direccion (color + icono + texto). */
export function TrendChip({ state, label }: { state: TrendState; label: string }) {
  const icon =
    state === "up" ? <path d="M3 10l4-6 4 6z" fill="currentColor" /> :
    state === "down" ? <path d="M3 4l4 6 4-6z" fill="currentColor" /> :
    <path d="M2 7h10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />;
  return (
    <span className={`chip ${TREND_CLASS[state]}`}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">{icon}</svg>
      {label}
    </span>
  );
}

export function TrendStrip({ trend }: { trend: NonNullable<Card["trend"]> }) {
  return (
    <div className="trend-strip">
      {TREND_KEYS.map((k) => (
        <div key={k}>
          <div className="small-label">{TREND_LABEL[k]}</div>
          <TrendChip state={trend[k].state} label={{ up: "Up", down: "Down", sideways: "Sideways" }[trend[k].state]} />
        </div>
      ))}
    </div>
  );
}

export function ConfidenceBars({ level }: { level: Level }) {
  const n = level === "High" ? 3 : level === "Medium" ? 2 : 1;
  return (
    <span className="conf">
      <span className="bars" aria-hidden="true">
        {[1, 2, 3].map((i) => <i key={i} className={i <= n ? "on" : ""} />)}
      </span>
      {level}
    </span>
  );
}

export function Change({ value }: { value: number }) {
  const cls = value > 0 ? "up" : value < 0 ? "down" : "muted";
  const arrow = value > 0 ? "▲" : value < 0 ? "▼" : "•";
  return <span className={cls} style={{ fontWeight: 500 }}>{arrow} {pct(value)} today</span>;
}

export function Spark({ values, label }: { values: number[]; label: string }) {
  const lo = Math.min(...values), hi = Math.max(...values);
  const span = hi - lo || 1;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * 300).toFixed(1)},${(44 - ((v - lo) / span) * 40).toFixed(1)}`).join(" ");
  return (
    <svg width="100%" height="48" viewBox="0 0 300 48" preserveAspectRatio="none" role="img" aria-label={label}>
      <polyline points={pts} fill="none" stroke="#1F6B4F" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function MarketCard({ m }: { m: Card }) {
  const o = m.outlook["3M"];
  return (
    <Link href={`/commodity/${m.id}`} className="panel tight card">
      <div className="card-top">
        <span className="card-name">{m.name}</span>
        <span className="card-unit">{m.unit}</span>
      </div>
      <div className="price-row">
        <span className="price">{price(m.last_close)}</span>
        <Change value={m.change_pct} />
      </div>
      <Spark values={m.spark} label={`${m.name} price, last 60 days`} />
      {m.trend && (
        <>
          <div className="small-label" style={{ marginTop: 12, fontWeight: 600 }}>Trend</div>
          <TrendStrip trend={m.trend} />
        </>
      )}
      <div className="card-bottom">
        <div>
          <div className="small-label">3-month forecast</div>
          <Chip direction={o.direction} />
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="small-label">Confidence</div>
          <ConfidenceBars level={o.confidence} />
        </div>
      </div>
    </Link>
  );
}

export function ComingUp({ items }: { items: { title: string; when: string }[] }) {
  return (
    <section className="panel">
      <h2 className="eyebrow">Coming up</h2>
      <div className="row-list">
        {items.map((i) => (
          <div key={i.title}><span>{i.title}</span><span className="muted">{i.when}</span></div>
        ))}
      </div>
    </section>
  );
}
