// Titulares de mercado (contexto externo, no son insumo del modelo). Solo titular, medio, hora y enlace.
import type { NewsItem } from "@/lib/types";
import { dateShort } from "@/lib/format";

const GROUP_LABEL: Record<string, string> = { agriculture: "Agriculture", energy: "Energy", metals: "Metals" };

export function NewsList({
  items, title = "Market news", showGroup = false, empty,
}: { items: NewsItem[]; title?: string; showGroup?: boolean; empty?: string }) {
  return (
    <section className="panel">
      <h2 className="eyebrow">{title}</h2>
      {items.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>{empty ?? "No recent headlines for this market."}</p>
      ) : (
        <ul className="news">
          {items.map((n) => (
            <li key={n.url}>
              <a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a>
              <div className="news-meta">
                {showGroup && <span className="news-tag">{n.groups.map((g) => GROUP_LABEL[g] ?? g).join(" · ")}</span>}
                <span>{n.source}</span>
                <span>{dateShort(n.published_at.slice(0, 10))}, {n.published_at.slice(11, 16)} UTC</span>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="muted" style={{ fontSize: 12, margin: "12px 0 0" }}>
        Headlines come from the publishers&apos; public feeds and link to the original articles. They are context only:
        the forecasts do not use them.
      </p>
    </section>
  );
}
