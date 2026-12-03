import { CalibrationChart } from "@/components/CalibrationChart";
import { Chip } from "@/components/ui";
import { ProOnly } from "@/components/ProOnly";
import { TrendRecordSection } from "@/components/TrendRecordSection";
import { allIds, getDetail, getTrackRecord } from "@/lib/data";
import { HORIZON_LABEL, dateShort, pctInt } from "@/lib/format";

export default function TrackRecordPage() {
  const t = getTrackRecord();
  const ok = t.integrity.ok;
  const SOURCES = [["cot", "Fund positioning (CFTC)"], ["eia", "Inventories (EIA)"], ["usda", "Crop condition (USDA)"]] as const;
  const tests = allIds().flatMap((id) => {
    const d = getDetail(id);
    return SOURCES.flatMap(([key, label]) => {
      const b = d.fundamentals?.[key];
      if (!b || b.status !== "ok" || !b.ablation) return [];
      return (["1W", "3M"] as const).map((h) => ({ id, name: d.name, label, h, a: b.ablation![h], used: b.used_in_model?.[h] ?? false }));
    });
  });
  return (
    <>
      <h1 className="h1">Track record</h1>
      <p className="lede">
        Every trend and forecast is saved the day it is made and is never edited or deleted. When its time is up, we
        compare it with what happened and with a simple benchmark. Misses are included.
      </p>

      {t.trends && <TrendRecordSection t={t.trends} />}

      <h2 className="eyebrow">Statistical forecasts</h2>
      <div className="stats">
        <div className="panel tight"><div className="small-label">Forecasts issued</div><div className="stat-n">{t.issued}</div></div>
        <div className="panel tight"><div className="small-label">Already resolved</div><div className="stat-n">{t.resolved}</div></div>
        <div className="panel tight">
          <div className="small-label">Beating the benchmark</div>
          <div className="stat-n">{t.beating} of {t.pairs}</div>
          <div className="small-label">markets × horizons</div>
        </div>
        <div className="panel tight">
          <div className="small-label">History integrity</div>
          <div style={{ fontWeight: 600, margin: "6px 0 2px" }} className={ok ? "up" : "down"}>
            {ok ? "✓ Verified, nothing edited" : "✗ Check failed: the history may have been altered"}
          </div>
          <div className="small-label">
            Last check: {dateShort(t.integrity.checked_on)} · fingerprint {t.integrity.fingerprint}
          </div>
        </div>
      </div>

      <section className="panel block">
        <h2 className="eyebrow">Results by market and horizon</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Market</th><th>Horizon</th><th className="num">Tested</th>
                <th className="num">Right direction</th><th className="num">Benchmark</th><th>Status</th>
              </tr>
            </thead>
            <tbody>
              {t.table.map((r) => (
                <tr key={`${r.market_id}-${r.horizon}`}>
                  <td>{r.market}</td>
                  <td>{HORIZON_LABEL[r.horizon]}</td>
                  <td className="num">{r.tested}</td>
                  <td className="num">{r.hit_rate == null ? "—" : pctInt(r.hit_rate)}</td>
                  <td className="num">{r.hit_rate_base == null ? "—" : pctInt(r.hit_rate_base)}</td>
                  <td><span className={`pill ${r.status.startsWith("Edge") ? "ok" : ""}`}>{r.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
          “Benchmark” = always guessing the more common direction. Backtest numbers; live results appear as forecasts mature.
        </p>
      </section>

      <ProOnly>
        <section className="panel block">
          <h2 className="eyebrow">Extra data tested for the model · {tests.length} comparisons</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Market</th><th>Data</th><th>Horizon</th><th className="num">Forecasts</th>
                  <th className="num">t</th><th className="num">Needed</th><th>In the model?</th>
                </tr>
              </thead>
              <tbody>
                {tests.map((r) => (
                  <tr key={`${r.id}-${r.label}-${r.h}`}>
                    <td>{r.name}</td><td>{r.label}</td><td>{HORIZON_LABEL[r.h]}</td>
                    <td className="num">{r.a.available ? r.a.n : "—"}</td>
                    <td className="num">{r.a.available && r.a.t_stat != null ? r.a.t_stat.toFixed(2) : "—"}</td>
                    <td className="num">{r.a.available && r.a.t_needed != null ? r.a.t_needed.toFixed(2) : "—"}</td>
                    <td><span className={`pill ${r.used ? "ok" : ""}`}>{r.used ? "Yes" : "No, context only"}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
            Each extra data source is tested against the same model without it, on the same dates. It only enters when the
            improvement is large enough to survive having run this many comparisons (t must reach the value in “Needed”).
          </p>
        </section>
      </ProOnly>

      <div className="grid block">
        <section className="panel">
          <h2 className="eyebrow">Are our percentages honest?</h2>
          <p className="muted" style={{ margin: "0 0 12px" }}>When we say 60%, it should happen about 60% of the time.</p>
          <CalibrationChart data={t.calibration} />
        </section>
        <section className="panel">
          <h2 className="eyebrow">Recent forecasts</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Issued</th><th>Market</th><th>Horizon</th><th>Outlook</th><th className="num">Chance of rise</th><th>Result</th></tr>
              </thead>
              <tbody>
                {t.recent.map((r, i) => (
                  <tr key={i}>
                    <td>{dateShort(r.issued)}</td>
                    <td>{r.market}</td>
                    <td>{HORIZON_LABEL[r.horizon]}</td>
                    <td><Chip direction={r.outlook} /></td>
                    <td className="num">{pctInt(r.p_up)}</td>
                    <td>{r.result}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}
