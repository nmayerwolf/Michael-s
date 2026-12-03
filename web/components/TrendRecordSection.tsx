// Track record de las tendencias: lo que se publico cada dia y lo que paso despues.
import Link from "next/link";
import { TrendChip } from "./ui";
import { TREND_KEYS, TREND_LABEL, dateLong, dateShort, pctInt } from "@/lib/format";
import type { TrendRecord } from "@/lib/types";

const SHORT = { up: "Up", down: "Down", sideways: "Sideways" } as const;

export function TrendRecordSection({ t }: { t: TrendRecord }) {
  return (
    <section className="panel block">
      <h2 className="eyebrow">Trends we have published</h2>
      <p className="muted" style={{ margin: "0 0 12px" }}>
        {t.since ? `Every trend shown on this site has been saved since ${dateLong(t.since)} and is never edited. ` : "No trends have been saved yet. "}
        A result appears once the whole period has passed.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Horizon</th><th className="num">Saved</th><th className="num">Finished</th>
              <th className="num">Separate cases</th><th className="num">Price followed</th><th className="num">Usual</th>
            </tr>
          </thead>
          <tbody>
            {t.rows.map((r) => (
              <tr key={r.horizon}>
                <td>{TREND_LABEL[r.horizon]}</td>
                <td className="num">{r.recorded}</td>
                <td className="num">{r.resolved}</td>
                <td className="num">{r.independent}</td>
                <td className="num">{r.followed == null ? "Too early" : pctInt(r.followed)}</td>
                <td className="num">{r.usual == null ? "—" : pctInt(r.usual)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "10px 0 16px" }}>
        “Price followed”: up trends that ended higher and down trends that ended lower. Trends saved on nearby days overlap, so
        only separate periods are counted. {t.integrity.lines > 0 && (t.integrity.ok
          ? `✓ Verified, nothing edited · fingerprint ${t.integrity.fingerprint}`
          : "✗ Check failed: the history may have been altered")}
      </p>
      {t.latest.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Latest saved</th><th>Date</th>{TREND_KEYS.map((k) => <th key={k}>{TREND_LABEL[k]}</th>)}</tr>
            </thead>
            <tbody>
              {t.latest.map((m) => (
                <tr key={m.market_id}>
                  <td><Link href={`/commodity/${m.market_id}`}>{m.market}</Link></td>
                  <td>{dateShort(m.date)}</td>
                  {TREND_KEYS.map((k) => {
                    const s = m.states[k];
                    return <td key={k}>{s ? <TrendChip state={s} label={SHORT[s]} /> : "—"}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
