import { notFound } from "next/navigation";
import { CommodityView } from "@/components/CommodityView";
import { allIds, getDetail } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return allIds().map((id) => ({ id }));
}

export default async function CommodityPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!allIds().includes(id)) notFound();
  return <CommodityView d={getDetail(id)} />;
}
