import type { Metadata } from "next";
import { EvalsView } from "./EvalsView";

export const metadata: Metadata = { title: "Evals · Nova Analyst" };

export default function Page() {
  return <EvalsView />;
}
