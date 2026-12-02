import { notFound } from "next/navigation";
import { CommodityView } from "@/components/CommodityView";
import { NewsList } from "@/components/News";
import { allIds, getDetail, getNews } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return allIds().map((id) => ({ id }));
}

export default async function CommodityPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!allIds().includes(id)) notFound();
  const d = getDetail(id);
  const news = getNews().items.filter((n) => n.tags.includes(id)).slice(0, 5);
  return (
    <>
      <CommodityView d={d} />
      <div className="block">
        <NewsList items={news} title={`${d.name} news`} />
      </div>
    </>
  );
}
