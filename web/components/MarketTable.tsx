// Tabla tecnica de la vista Profesional (resumen de todos los mercados de un grupo).
import Link from "next/link";
import type { Card } from "@/lib/types";
import { Chip, Change } from "@/components/ui";
import { level, pct, pctInt, price } from "@/lib/format";

function Range({ r, ref0 }: { r: [number, number]; ref0: number }) {
  return <>{level(r[0], ref0)} – {level(r[1], ref0)}</>;
}

export function MarketTable({ markets, title = "Model detail" }: { markets: Card[]; title?: string }) {
  return (
    <section className="panel block">
      <h2 className="eyebrow">{title}</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Market</th>
              <th className="num">Last close</th>
              <th className="num">Day</th>
              <th className="num">1W P(up)</th>
              <th className="num">1W 80% range</th>
              <th className="num">3M P(up)</th>
              <th className="num">3M exp. return</th>
              <th className="num">3M 80% range</th>
              <th>3M outlook</th>
              <th>Backtest</th>
            </tr>
          </thead>
          <tbody>
            {markets.map((m) => {
              const p3 = m.pro?.["3M"];
              const p1 = m.pro?.["1W"];
              return (
                <tr key={m.id}>
                  <td><Link href={`/commodity/${m.id}`}>{m.name}</Link></td>
                  <td className="num">{price(m.last_close)}</td>
                  <td className="num"><Change value={m.change_pct} /></td>
                  <td className="num">{pctInt(m.outlook["1W"].p_up)}</td>
                  <td className="num">{p1 ? <Range r={p1.range80} ref0={m.last_close} /> : "—"}</td>
                  <td className="num">{pctInt(m.outlook["3M"].p_up)}</td>
                  <td className="num">{p3 ? pct(p3.exp_return) : "—"}</td>
                  <td className="num">{p3 ? <Range r={p3.range80} ref0={m.last_close} /> : "—"}</td>
                  <td><Chip direction={m.outlook["3M"].direction} /></td>
                  <td>
                    {p3 ? (p3.gate_passed ? "Edge shown" : p3.n_tested < 30 ? "Too early" : "No proven edge") : "—"}
                    {p3 && <span className="muted"> · {p3.n_tested} tests</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
        P(up) is the model&apos;s probability that the price ends higher. The 80% range is where the price should land
        about 8 times in 10. Backtests are walk-forward on non-overlapping samples.
      </p>
    </section>
  );
}
