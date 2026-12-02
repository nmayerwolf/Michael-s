import Link from "next/link";
import { ComingUp, MarketCard } from "@/components/ui";
import { COMING_UP } from "@/lib/content";
import { MarketTable } from "@/components/MarketTable";
import { NewsList } from "@/components/News";
import { ProOnly } from "@/components/ProOnly";
import { getIndex, getNews } from "@/lib/data";

export default function Overview() {
  const { groups, headlines } = getIndex();
  const news = getNews();
  return (
    <>
      <h1 className="h1">Market overview</h1>
      <p className="lede">
        What is happening in agriculture, energy and metals, and how much to trust our outlook. Updated each business day.
      </p>

      <h2 className="eyebrow">Three things that matter today</h2>
      <div className="stack block">
        {headlines.map((h) => (
          <section key={h.title} className="panel tight">
            <div style={{ fontWeight: 600, marginBottom: 4 }}>{h.title}</div>
            <div className="muted">{h.body}</div>
          </section>
        ))}
      </div>

      {groups.map((g) => (
        <section key={g.id} className="block">
          <div className="section-head">
            <h2 className="eyebrow" style={{ margin: 0 }}>{g.name}</h2>
            <Link href={`/${g.id}`}>See all →</Link>
          </div>
          <div className="grid">
            {g.markets.map((m) => <MarketCard key={m.id} m={m} />)}
          </div>
        </section>
      ))}

      <ProOnly>
        <MarketTable markets={groups.flatMap((g) => g.markets)} title="All markets · model detail" />
      </ProOnly>

      <div className="block">
        <NewsList items={news.items.slice(0, 8)} title="Market news" showGroup
          empty="Headlines were not available at the last update." />
      </div>

      <div className="grid">
        <ComingUp items={COMING_UP.overview} />
        <section className="panel">
          <h2 style={{ fontSize: 16, marginBottom: 8 }}>How reliable are these outlooks?</h2>
          <p className="muted" style={{ margin: "0 0 12px" }}>
            Every forecast is saved the day it is made and never edited. We compare it with what actually happened.
          </p>
          <Link href="/track-record" className="link">See our track record →</Link>
        </section>
      </div>
    </>
  );
}
