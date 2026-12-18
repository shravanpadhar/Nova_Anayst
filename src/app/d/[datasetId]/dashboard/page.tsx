import type { Metadata } from "next";
import { DashboardEditor } from "./DashboardEditor";

export const metadata: Metadata = { title: "Dashboard · Nova Analyst" };

export default async function Page({ params }: { params: Promise<{ datasetId: string }> }) {
  const { datasetId } = await params;
  return <DashboardEditor datasetId={datasetId} />;
}
