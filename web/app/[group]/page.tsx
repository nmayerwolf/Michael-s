// Plantilla unica de categoria: Agriculture / Energy / Metals.
import Link from "next/link";
import { notFound } from "next/navigation";
import { ComingUp, MarketCard } from "@/components/ui";
import { COMING_NEXT, COMING_UP, MOVERS } from "@/lib/content";
import { MarketTable } from "@/components/MarketTable";
import { NewsList } from "@/components/News";
import { ProOnly } from "@/components/ProOnly";
import { getIndex, getNews } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return getIndex().groups.map((g) => ({ group: g.id }));
}

export default async function GroupPage({ params }: { params: Promise<{ group: string }> }) {
  const { group } = await params;
  const g = getIndex().groups.find((x) => x.id === group);
  if (!g) notFound();
  const news = getNews().items.filter((n) => n.groups.includes(g.id)).slice(0, 6);
  return (
    <>
      <Link href="/" className="back">← Overview</Link>
      <h1 className="h1">{g.name}</h1>
      <p className="lede">{g.blurb}</p>
      <div className="grid block">
        {g.markets.map((m) => <MarketCard key={m.id} m={m} />)}
      </div>
      <ProOnly>
        <MarketTable markets={g.markets} title={`${g.name} · model detail`} />
      </ProOnly>
      <div className="block">
        <NewsList items={news} title={`${g.name} news`} empty="No recent headlines for this group." />
      </div>
      <div className="grid">
        <section className="panel">
          <h2 className="eyebrow">What usually moves these prices</h2>
          <div className="stack" style={{ gap: 10 }}>
            {MOVERS[g.id].map((x) => (
              <div key={x.title}><b>{x.title}</b> <span className="muted">— {x.text}</span></div>
            ))}
          </div>
        </section>
        <div className="stack">
          <ComingUp items={COMING_UP[g.id]} />
          <section className="coming">
            <b style={{ color: "var(--ink)" }}>Coming next</b>
            <ul>{COMING_NEXT[g.id].map((x) => <li key={x}>{x}</li>)}</ul>
          </section>
        </div>
      </div>
    </>
  );
}
