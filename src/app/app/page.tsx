import type { Metadata } from "next";
import { Suspense } from "react";
import { Workspace } from "@/components/Workspace";

export const metadata: Metadata = { title: "Workspace · Nova Analyst" };

export default function Page() {
  return (
    <Suspense>
      <Workspace />
    </Suspense>
  );
}
