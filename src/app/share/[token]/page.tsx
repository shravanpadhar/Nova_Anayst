import type { Metadata } from "next";
import { ShareView } from "./ShareView";

export const metadata: Metadata = { title: "Shared snapshot · Nova Analyst", robots: { index: false } };

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <ShareView token={token} />;
}
