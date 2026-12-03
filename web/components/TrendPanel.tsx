"use client";
// Tendencia del mercado en 4 plazos: lectura, argumentos y la historia propia de ese commodity.
// Simple: version corta en lenguaje llano. Profesional: cada lectura con su puntaje y todo el contexto.
import { useState } from "react";
import { TrendChip } from "./ui";
import { useView } from "./ViewProvider";
import { TREND_KEYS, TREND_LABEL, dateShort, pctInt } from "@/lib/format";
import type { ContextItem, Detail, TrendDriver, TrendKey } from "@/lib/types";

const VOTE = (v: number) => (v >= 0.25 ? "▲ Supports higher" : v <= -0.25 ? "▼ Supports lower" : "• Neutral");
const VOTE_CLASS = (v: number) => (v >= 0.25 ? "up" : v <= -0.25 ? "down" : "muted");

function Reasons({ title, items, pro }: { title: string; items: TrendDriver[]; pro: boolean }) {
  if (!items.length) return null;
  return (
    <div>
      <b>{title}</b>
      <ul className="reasons">
        {items.map((d) => (
          <li key={d.id}>
            <span className={`vote ${VOTE_CLASS(d.vote)}`}>{VOTE(d.vote)}</span>
            <span>{d.text}{pro && <span className="muted"> ({d.vote >= 0 ? "+" : "−"}{Math.abs(d.vote).toFixed(2)})</span>}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const READ_AS = (v: number) => (v > 0 ? "▲ Usually read as higher" : v < 0 ? "▼ Usually read as lower" : "• Neutral");

function Context({ items }: { items: ContextItem[] }) {
  const groups = [
    { title: "Weather", items: items.filter((x) => x.kind === "climate") },
    { title: "Economy and currency", items: items.filter((x) => x.kind === "macro") },
  ].filter((g) => g.items.length);
  if (!groups.length) return null;
  return (
    <div className="context">
      {groups.map((g) => (
        <div key={g.title}>
          <b>{g.title} (context only)</b>
          <ul className="reasons">
            {g.items.map((c) => (
              <li key={c.id}>
                <span className={`vote ${VOTE_CLASS(c.vote)}`}>{READ_AS(c.vote)}</span>
                <span>{c.text} <span className="muted">({dateShort(c.observed_at)})</span></span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="muted" style={{ fontSize: 13, margin: 0 }}>
        These follow common economic reasoning. In our tests none predicted prices convincingly, so they do not change the trend.
      </p>
    </div>
  );
}

const TAG = (v: number) => (v > 0 ? "▲ Higher" : "▼ Lower");

function Points({ items }: { items: { id: string; vote: number; text: string }[] }) {
  return (
    <ul className="points">
      {items.map((x) => (
        <li key={x.id}>
          <span className={`vote ${VOTE_CLASS(x.vote)}`}>{Math.abs(x.vote) < 0.25 ? "• Neutral" : TAG(x.vote)}</span>
          <span>{x.text}</span>
        </li>
      ))}
    </ul>
  );
}

/** Vista Simple: por que, que mas se mira (solo lo que se aparta de lo normal) y riesgos. */
function PlainReasons({ tech, others, risks }: { tech: TrendDriver[]; others: { id: string; vote: number; text: string }[]; risks: string }) {
  const notable = others.filter((x) => Math.abs(x.vote) >= 0.25);
  return (
    <div className="stack" style={{ gap: 16 }}>
      <div>
        <b>Why</b>
        <Points items={tech} />
      </div>
      <div>
        <b>Other things we watch</b>
        <p className="muted" style={{ margin: "2px 0 0", fontSize: 13 }}>Weather, economy and supply. They do not change the trend.</p>
        {notable.length ? <Points items={notable} /> : (
          <p style={{ margin: "6px 0 0" }}>{others.length ? "Nothing stands out from normal right now." : "No data was available at the last update."}</p>
        )}
      </div>
      <div>
        <b>Main risks</b>
        <p style={{ margin: "4px 0 0" }}>{risks}</p>
      </div>
    </div>
  );
}

export function TrendPanel({ d }: { d: Detail }) {
  const { mode } = useView();
  const [k, setK] = useState<TrendKey>("3M");
  if (!d.trend) return null;
  const t = d.trend[k];
  const c = t.conviction;
  const pro = mode === "pro";
  const tech = t.drivers.filter((x) => x.kind === "technical" && x.text);
  const fund = t.drivers.filter((x) => x.kind === "fundamental" && x.text);
  return (
    <section className="panel block">
      <h2 className="eyebrow">Trend</h2>
      <div className="trend-tabs" role="group" aria-label="Trend horizon">
        {TREND_KEYS.map((key) => (
          <button key={key} type="button" aria-pressed={k === key} onClick={() => setK(key)}>
            <span>{TREND_LABEL[key]}</span>
            <TrendChip state={d.trend![key].state} label={d.trend![key].label} />
          </button>
        ))}
      </div>
      <h3 className="trend-headline">{t.text.headline}</h3>
      <div className="grid" style={{ marginTop: 12 }}>
        {pro ? (
          <div className="stack" style={{ gap: 14 }}>
            <Reasons title="Price action (sets the trend)" items={tech} pro={pro} />
            <Reasons title="Fundamentals (context only)" items={fund} pro={pro} />
            {!fund.length && <p className="muted" style={{ margin: 0 }}>No fundamentals data was available at the last update.</p>}
          </div>
        ) : (
          <PlainReasons tech={tech} others={[...fund, ...(d.context ?? [])]} risks={d.story.risks} />
        )}
        <div className="trend-history">
          <b>What history says: {t.text.verdict}</b>
          <p style={{ margin: "6px 0 10px" }}>{t.text.testing}</p>
          {c.solidity && <div className="kv"><span className="muted">Strength of this evidence</span><b>{c.solidity}</b></div>}
          {pro && (
            <>
              <div className="kv"><span className="muted">Trend score (−1 to +1)</span><b>{t.score.toFixed(2)}</b></div>
              {c.freq !== undefined && c.base !== undefined && (
                <div className="kv"><span className="muted">Followed / usual</span><b>{pctInt(c.freq)} / {pctInt(c.base)}</b></div>
              )}
            </>
          )}
          <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
            The trend describes where the market is now. Past cases do not guarantee what happens next.
          </p>
        </div>
      </div>
      {pro && <Context items={d.context ?? []} />}
    </section>
  );
}
