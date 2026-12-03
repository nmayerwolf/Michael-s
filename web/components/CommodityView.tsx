"use client";
// Pagina de commodity: misma plantilla para los 9 mercados, con vista Simple o Profesional.
import Link from "next/link";
import { useMemo, useState } from "react";
import { Chart } from "./Chart";
import { cropOption, inventoryOption, macdOption, positioningOption, priceOption, rsiOption, seasonOption } from "./chartOptions";
import { Change, Chip, ConfidenceBars } from "./ui";
import { TrendPanel } from "./TrendPanel";
import { useView } from "./ViewProvider";
import { PRO_COMING_NEXT } from "@/lib/content";
import { HORIZON_ADJ, HORIZON_LABEL, dateLong, dateShort, level, pct, price } from "@/lib/format";
import type { CotBlock, Detail, EiaBlock, HorizonKey, UsdaBlock } from "@/lib/types";
import { pctInt } from "@/lib/format";

export function CommodityView({ d }: { d: Detail }) {
  const { mode } = useView();
  const [h, setH] = useState<HorizonKey>("3M");
  const [open, setOpen] = useState(false);
  const hz = d.horizons[h];
  const forecast = (
    <>
      <div className="tabs" role="group" aria-label="Forecast horizon">
        {(["1W", "3M"] as const).map((k) => (
          <button key={k} type="button" aria-pressed={h === k} onClick={() => setH(k)}>
            {HORIZON_LABEL[k][0].toUpperCase() + HORIZON_LABEL[k].slice(1)}
          </button>
        ))}
      </div>
      {mode === "simple" ? <Simple d={d} h={h} /> : <Pro d={d} h={h} />}
      <p className="muted" style={{ fontSize: 13, marginTop: 20 }}>
        {hz.forecast.status === "Experimental" ? "Experimental forecast · " : ""}
        Target date {dateLong(hz.forecast.target_date)}
      </p>
    </>
  );
  return (
    <>
      <Link href={`/${d.group}`} className="back">← {d.group[0].toUpperCase() + d.group.slice(1)}</Link>
      <div className="head-row">
        <h1 className="h1">{d.name}</h1>
        <span className="price">{price(d.last_close)}</span>
        <span className="muted">{d.unit}</span>
        <Change value={d.change_pct} />
        <span className="muted" style={{ fontSize: 13 }}>· Closing price, data as of {dateShort(d.last_date)}</span>
      </div>
      <TrendPanel d={d} />
      {mode === "simple" ? (
        // En Simple el pronostico va plegado: manda la tendencia. Direccion y confianza quedan a la vista.
        <details className="fold" onToggle={(e) => setOpen(e.currentTarget.open)}>
          <summary>
            <span className="fold-title">Statistical price forecast · {HORIZON_LABEL[h]}</span>
            <Chip direction={hz.forecast.direction} />
            <span className="muted">Confidence {hz.forecast.confidence.level}{hz.forecast.status === "Experimental" ? " · Experimental" : ""}</span>
            <span className="link fold-more">{open ? "Hide" : "Show details"}</span>
          </summary>
          {open && <div className="fold-body">{forecast}</div>}
        </details>
      ) : (
        <>
          <h2 className="eyebrow">Statistical forecast</h2>
          {forecast}
        </>
      )}
    </>
  );
}

function Simple({ d, h }: { d: Detail; h: HorizonKey }) {
  const hz = d.horizons[h];
  const f = hz.forecast;
  const t = hz.simple;
  const label = HORIZON_LABEL[h];
  const opt = useMemo(() => priceOption(d, hz.fan, false), [d, hz.fan]);
  const up = Math.round(f.p_up * 100);
  const [first, ...rest] = t.banner.split(". ");
  return (
    <>
      <div className="notice" style={{ marginBottom: 20 }}>
        <strong>{first}.</strong>{rest.join(". ")}
      </div>
      <div className="split">
        <div className="main stack">
          <section className="panel">
            <h2 className="eyebrow">The forecast in short</h2>
            <div className="story-item"><b>What could happen next</b><span>{t.happen}</span></div>
            <div className="story-item" style={{ marginBottom: 0 }}>
              <b>How reliable is this</b>
              <span>{t.reliability} <Link href="/track-record" className="link" style={{ fontWeight: 400 }}>See the track record</Link></span>
            </div>
          </section>
          <section className="panel">
            <h2 className="eyebrow">Price and {HORIZON_ADJ[h]} range</h2>
            <p className="muted" style={{ margin: "0 0 8px", fontSize: 13 }}>Shaded area: where price ends up 8 times out of 10</p>
            <Chart option={opt} height={300} label={`${d.name} price and ${label} range`} />
          </section>
        </div>
        <div className="side stack">
          <section className="panel">
            <h2 className="eyebrow">{HORIZON_ADJ[h]} outlook</h2>
            <Chip direction={f.direction} />
            <div style={{ margin: "16px 0 4px", fontWeight: 600 }}>Chance price is higher in {label}</div>
            <div className="meter" role="img" aria-label={`${up}% higher, ${100 - up}% lower`}><i style={{ width: `${up}%` }} /></div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
              <span>{up}% higher</span><span>{100 - up}% lower</span>
            </div>
            <div style={{ marginTop: 12 }}>
              <div className="kv"><span className="muted">Expected change</span><b>{pct(f.exp_return)}</b></div>
              <div className="kv"><span className="muted">Typical range</span><b>{level(f.range80[0], f.last_close)} – {level(f.range80[1], f.last_close)}</b></div>
              <div className="kv"><span className="muted">Confidence</span><ConfidenceBars level={f.confidence.level} /></div>
            </div>
          </section>
          <section className="panel">
            <h2 className="eyebrow">Three possible paths</h2>
            {(["higher", "flat", "lower"] as const).map((k) => {
              const p = t.paths[k];
              return (
                <div className="path" key={k}>
                  <div>
                    <b>{k[0].toUpperCase() + k.slice(1)}</b>
                    <div className="muted" style={{ fontSize: 13 }}>≈ {level(p.price, f.last_close)} ({k === "flat" ? "≈ " : ""}{pct(p.change)})</div>
                  </div>
                  <b style={{ fontSize: 18 }}>{p.prob_pct}%</b>
                </div>
              );
            })}
            <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>{t.paths_note}</p>
          </section>
          <section className="panel">
            <h2 className="eyebrow">What would change our mind</h2>
            <ul className="list">{t.change_mind.map((x) => <li key={x}>{x}</li>)}</ul>
          </section>
        </div>
      </div>
    </>
  );
}

const COMP_LABEL: Record<string, string> = {
  data_freshness: "Data freshness",
  model_agreement: "Model agreement",
  oos_skill: "Out-of-sample skill",
  volatility_regime: "Volatility regime",
};

function Pro({ d, h }: { d: Detail; h: HorizonKey }) {
  const hz = d.horizons[h];
  const f = hz.forecast;
  const bt = hz.backtest;
  const label = HORIZON_LABEL[h];
  const opt = useMemo(() => priceOption(d, hz.fan, true), [d, hz.fan]);
  const rsi = useMemo(() => rsiOption(d), [d]);
  const macd = useMemo(() => macdOption(d), [d]);
  const season = useMemo(() => seasonOption(d), [d]);
  const lastRsi = d.series.rsi14[d.series.rsi14.length - 1];
  const dp = (x: number | undefined, f2 = 1) => (x === undefined ? "—" : `${(x * 100).toFixed(f2)}%`);
  return (
    <div className="stack">
      <section className="panel">
        <h2 className="eyebrow">Price, moving averages and {HORIZON_ADJ[h]} forecast fan</h2>
        <div className="legend">
          <span style={{ ["--sw" as string]: "#17201C" }}>Close</span>
          <span style={{ ["--sw" as string]: "#1F6B4F" }}>SMA 50</span>
          <span style={{ ["--sw" as string]: "#8A6D1F" }}>SMA 200</span>
          <span style={{ ["--sw" as string]: "rgba(31,107,79,0.3)" }}>50% and 80% range</span>
        </div>
        <Chart option={opt} height={340} label={`${d.name} price with moving averages and forecast fan`} />
        {d.price_adjustment && (
          <p className="muted" style={{ fontSize: 12, margin: "6px 0 0" }}>
            Past prices are adjusted so that contract rollovers do not look like market moves ({d.price_adjustment.rolls} since
            the series began). The latest price is the actual quote.
          </p>
        )}
      </section>
      <div className="grid">
        <section className="panel">
          <h2 className="eyebrow">RSI (14){lastRsi != null ? ` · ${Math.round(lastRsi)}` : ""}</h2>
          <Chart option={rsi} height={150} label="RSI 14" />
        </section>
        <section className="panel">
          <h2 className="eyebrow">MACD histogram (12, 26, 9)</h2>
          <Chart option={macd} height={150} label="MACD histogram" />
        </section>
      </div>

      <div className="grid">
        <section className="panel">
          <h2 className="eyebrow">Forecast distribution · {HORIZON_ADJ[h]}</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Quantile</th><th className="num">Return</th><th className="num">Price</th></tr></thead>
              <tbody>
                {["5", "10", "25", "50", "75", "90", "95"].map((q) => (
                  <tr key={q}>
                    <td>{q}%</td>
                    <td className="num">{pct(f.quantiles[q].return)}</td>
                    <td className="num">{level(f.quantiles[q].price, f.last_close)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ marginTop: 12 }}>
            <div className="kv"><span className="muted">P(return &gt; 0)</span><b>{Math.round(f.p_up * 100)}%</b></div>
            <div className="kv"><span className="muted">Direction (dead band ±{f.dead_band_pct.toFixed(1)}%)</span><Chip direction={f.direction} /></div>
            <div className="kv"><span className="muted">P(touch {level(f.touch.level, f.last_close)} before expiry)</span><b>{Math.round(f.touch.prob * 100)}%</b></div>
          </div>
          <p className="muted" style={{ fontSize: 13, margin: "8px 0 0" }}>
            Direction probability and touch probability are different questions and are stored separately.
          </p>
        </section>
        <section className="panel">
          <h2 className="eyebrow">Confidence · {f.confidence.level} ({f.confidence.score} / 100)</h2>
          <div className="row-list">
            {Object.entries(f.confidence.components).map(([k, v]) => (
              <div key={k}>
                <span>{COMP_LABEL[k] ?? k}</span>
                <b>{v.toFixed(1)}{k === "oos_skill" && f.confidence.capped_by_skill_gate ? " · capped" : ""}</b>
              </div>
            ))}
          </div>
          {f.confidence.capped_by_skill_gate && (
            <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
              Capped at Low until the skill gate is passed (see backtest below).
            </p>
          )}
          <h3 style={{ fontSize: 14, margin: "16px 0 6px" }}>What would invalidate it</h3>
          <ul className="list">{f.invalidation.map((r) => <li key={r.id}>{r.text}</li>)}</ul>
        </section>
      </div>

      <section className="panel">
        <h2 className="eyebrow">Model by model · {HORIZON_ADJ[h]}</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Model</th><th className="num">Expected return</th><th className="num">P(up)</th><th className="num">Ensemble weight</th></tr></thead>
            <tbody>
              {f.models.map((m) => (
                <tr key={m.id} style={m.id === "ensemble" ? { fontWeight: 600 } : undefined}>
                  <td>{m.name}</td>
                  <td className="num">{pct(m.exp_return)}</td>
                  <td className="num">{Math.round(m.p_up * 100)}%</td>
                  <td className="num">{m.weight ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
          Top drivers in the ridge model: {f.ridge_drivers.map((r) => `${r.label} (${r.sign})`).join(", ")}.
        </p>
      </section>

      <Positioning d={d} h={h} />
      {d.fundamentals?.eia && <Inventories d={d} h={h} e={d.fundamentals.eia} />}
      {d.fundamentals?.usda && <CropCondition d={d} h={h} u={d.fundamentals.usda} />}

      <section className="panel">
        <h2 className="eyebrow">Backtest · walk-forward, non-overlapping</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Metric ({h})</th><th className="num">Ensemble</th><th className="num">Benchmark</th></tr></thead>
            <tbody>
              <tr><td>Forecasts tested</td><td className="num">{bt.n}</td><td className="num">{bt.n}</td></tr>
              <tr><td>Direction hit rate</td><td className="num">{dp(bt.hit_rate, 0)}</td><td className="num">{dp(bt.hit_rate_base, 0)} (base rate)</td></tr>
              <tr><td>Brier score</td><td className="num">{bt.brier?.toFixed(3) ?? "—"}</td><td className="num">{bt.brier_base?.toFixed(3) ?? "—"}</td></tr>
              <tr><td>Skill vs benchmark</td><td className="num">{bt.brier_skill === undefined ? "—" : pct(bt.brier_skill)}</td><td className="num">—</td></tr>
              <tr><td>80% range coverage</td><td className="num">{dp(bt.coverage80, 0)}</td><td className="num">—</td></tr>
            </tbody>
          </table>
        </div>
        <p style={{ margin: "10px 0 0", fontWeight: 600 }}>
          {bt.gate.passed
            ? "Skill gate passed."
            : "Skill gate not passed → forecast shown as “Experimental”, confidence Low."}
        </p>
        {!bt.gate.passed && (
          <ul className="list" style={{ fontSize: 13 }}>{bt.gate.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        )}
      </section>

      <section className="panel">
        <h2 className="eyebrow">Seasonality · average weekly return by week of year</h2>
        <p className="muted" style={{ margin: "0 0 8px", fontSize: 13 }}>
          Based on all available years. Averages hide wide year-to-year dispersion.
        </p>
        <Chart option={season} height={200} label="Average weekly return by week of year" />
      </section>

      <section className="coming">
        <b style={{ color: "var(--ink)" }}>Coming next</b>
        <ul>{PRO_COMING_NEXT.map((x) => <li key={x}>{x}</li>)}</ul>
      </section>
    </div>
  );
}

function Positioning({ d, h }: { d: Detail; h: HorizonKey }) {
  const c: CotBlock = d.fundamentals?.cot ?? { status: "unavailable" };
  const opt = useMemo(() => (c.history ? positioningOption(c.history) : null), [c.history]);
  if (c.status !== "ok" || !opt || !c.history) {
    return (
      <section className="panel">
        <h2 className="eyebrow">Fund positioning (CFTC)</h2>
        <p className="muted" style={{ margin: 0 }}>
          Fund positioning data was not available at the last update. Forecasts use prices only.
        </p>
      </section>
    );
  }
  const ab = c.ablation?.[h];
  const used = c.used_in_model?.[h] ?? false;
  const signed = (x: number | null | undefined) => (x == null ? "—" : pct(x));
  return (
    <section className="panel">
      <h2 className="eyebrow">Fund positioning (CFTC)</h2>
      <p className="muted" style={{ margin: "0 0 8px", fontSize: 13 }}>
        Net position of funds (managed money) as a share of open interest, weekly.
      </p>
      <Chart option={opt} height={190} label={`${d.name} fund net position, last 3 years`} />
      <div style={{ marginTop: 12 }}>
        <div className="kv"><span className="muted">Net position</span><b>{signed(c.mm_net_oi)}</b></div>
        <div className="kv"><span className="muted">Versus its 3-year range</span><b>{c.mm_rank3y == null ? "—" : `${pctInt(c.mm_rank3y)} percentile`}</b></div>
        <div className="kv"><span className="muted">Change over 4 weeks</span><b>{signed(c.mm_chg4w)}</b></div>
        <div className="kv"><span className="muted">Positions as of</span><b>{dateShort(c.observed_at!)}</b></div>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "8px 0 0" }}>
        {c.sentence} Reports describe Tuesday and are published days later, so the model only treats them as known
        from {dateShort(c.known_at!)}.
      </p>
      <h3 style={{ fontSize: 14, margin: "16px 0 6px" }}>
        Is it in the {HORIZON_ADJ[h]} model? <span className={used ? "up" : ""}>{used ? "Yes" : "No, context only"}</span>
      </h3>
      {ab?.available ? (
        <>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Same dates and method</th><th className="num">Without</th><th className="num">With</th></tr></thead>
              <tbody>
                <tr><td>Brier score ({ab.n} forecasts)</td><td className="num">{ab.brier_without?.toFixed(4)}</td><td className="num">{ab.brier_with?.toFixed(4)}</td></tr>
                <tr><td>RMSE</td><td className="num">{ab.rmse_without?.toFixed(4)}</td><td className="num">{ab.rmse_with?.toFixed(4)}</td></tr>
              </tbody>
            </table>
          </div>
          <p style={{ margin: "10px 0 0", fontWeight: 600 }}>
            {used
              ? "Positioning improved out-of-sample accuracy convincingly, so it is part of this model."
              : "Positioning did not improve out-of-sample accuracy convincingly, so it is shown as context only."}
          </p>
          {!used && ab.reasons && (
            <ul className="list" style={{ fontSize: 13 }}>{ab.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </>
      ) : (
        <p className="muted" style={{ margin: 0 }}>Not enough positioning history to test it.</p>
      )}
    </section>
  );
}

function Inventories({ d, h, e }: { d: Detail; h: HorizonKey; e: EiaBlock }) {
  const opt = useMemo(() => (e.history ? inventoryOption(e.history) : null), [e.history]);
  const title = e.kind === "gas" ? "Natural gas storage (EIA)" : "US crude oil inventories (EIA)";
  if (e.status !== "ok" || !opt || !e.history) {
    return (
      <section className="panel">
        <h2 className="eyebrow">{title}</h2>
        <p className="muted" style={{ margin: 0 }}>
          Inventory data was not available at the last update. Forecasts do not use it.
        </p>
      </section>
    );
  }
  const ab = e.ablation?.[h];
  const used = e.used_in_model?.[h] ?? false;
  return (
    <section className="panel">
      <h2 className="eyebrow">{title}</h2>
      <p className="muted" style={{ margin: "0 0 8px", fontSize: 13 }}>
        Weekly stocks compared with the average of the same week over the previous five years.
      </p>
      <Chart option={opt} height={190} label={`${d.name} inventories versus the 5-year average`} />
      <div style={{ marginTop: 12 }}>
        <div className="kv"><span className="muted">Versus 5-year average</span><b>{e.dev == null ? "—" : pct(e.dev)}</b></div>
        <div className="kv"><span className="muted">Week ending</span><b>{dateShort(e.observed_at!)}</b></div>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "8px 0 0" }}>
        {e.sentence} Weekly reports come out a few days after the week ends, so the model only treats them as
        known from {dateShort(e.known_at!)}.
      </p>
      <h3 style={{ fontSize: 14, margin: "16px 0 6px" }}>
        Is it in the {HORIZON_ADJ[h]} model? <span className={used ? "up" : ""}>{used ? "Yes" : "No, context only"}</span>
      </h3>
      {ab?.available ? (
        <>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Same dates and method</th><th className="num">Without</th><th className="num">With</th></tr></thead>
              <tbody>
                <tr><td>Brier score ({ab.n} forecasts)</td><td className="num">{ab.brier_without?.toFixed(4)}</td><td className="num">{ab.brier_with?.toFixed(4)}</td></tr>
                <tr><td>RMSE</td><td className="num">{ab.rmse_without?.toFixed(4)}</td><td className="num">{ab.rmse_with?.toFixed(4)}</td></tr>
              </tbody>
            </table>
          </div>
          <p style={{ margin: "10px 0 0", fontWeight: 600 }}>
            {used
              ? "Inventories improved out-of-sample accuracy convincingly, so they are part of this model."
              : "Inventories did not improve out-of-sample accuracy convincingly, so they are shown as context only."}
          </p>
          {!used && ab.reasons && (
            <ul className="list" style={{ fontSize: 13 }}>{ab.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </>
      ) : (
        <p className="muted" style={{ margin: 0 }}>Not enough inventory history to test it.</p>
      )}
    </section>
  );
}

function CropCondition({ d, h, u }: { d: Detail; h: HorizonKey; u: UsdaBlock }) {
  const opt = useMemo(() => (u.history ? cropOption(u.history) : null), [u.history]);
  const title = "US crop condition (USDA)";
  if (u.status !== "ok" || !opt || !u.history) {
    return (
      <section className="panel">
        <h2 className="eyebrow">{title}</h2>
        <p className="muted" style={{ margin: 0 }}>
          Crop condition data was not available at the last update. Forecasts do not use it.
        </p>
      </section>
    );
  }
  const ab = u.ablation?.[h];
  const used = u.used_in_model?.[h] ?? false;
  return (
    <section className="panel">
      <h2 className="eyebrow">{title}</h2>
      <p className="muted" style={{ margin: "0 0 8px", fontSize: 13 }}>
        Share of the national crop rated good or excellent, weekly during the growing season.
      </p>
      <Chart option={opt} height={190} label={`${d.name} share of crop rated good or excellent`} />
      <div style={{ marginTop: 12 }}>
        <div className="kv"><span className="muted">Rated good or excellent</span><b>{u.ge == null ? "—" : pctInt(u.ge)}</b></div>
        <div className="kv"><span className="muted">Week ending</span><b>{dateShort(u.observed_at!)}</b></div>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "8px 0 0" }}>
        {u.fresh
          ? `The report comes out the Monday after the week ends, so the model only treats it as known from ${dateShort(u.known_at!)}.`
          : "The crop is out of season: the last report is old, so it is not used for today's forecast."}
      </p>
      <h3 style={{ fontSize: 14, margin: "16px 0 6px" }}>
        Is it in the {HORIZON_ADJ[h]} model? <span className={used ? "up" : ""}>{used ? "Yes" : "No, context only"}</span>
      </h3>
      {ab?.available ? (
        <>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Same dates and method</th><th className="num">Without</th><th className="num">With</th></tr></thead>
              <tbody>
                <tr><td>Brier score ({ab.n} forecasts, in season)</td><td className="num">{ab.brier_without?.toFixed(4)}</td><td className="num">{ab.brier_with?.toFixed(4)}</td></tr>
                <tr><td>RMSE</td><td className="num">{ab.rmse_without?.toFixed(4)}</td><td className="num">{ab.rmse_with?.toFixed(4)}</td></tr>
              </tbody>
            </table>
          </div>
          <p style={{ margin: "10px 0 0", fontWeight: 600 }}>
            {used
              ? "Crop condition improved out-of-sample accuracy convincingly, so it is part of this model in season."
              : "Crop condition did not improve out-of-sample accuracy convincingly, so it is shown as context only."}
          </p>
          {!used && ab.reasons && (
            <ul className="list" style={{ fontSize: 13 }}>{ab.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </>
      ) : (
        <p className="muted" style={{ margin: 0 }}>Not enough crop condition history to test it.</p>
      )}
    </section>
  );
}
