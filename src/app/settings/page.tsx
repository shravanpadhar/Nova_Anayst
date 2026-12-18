import type { Metadata } from "next";
import { SettingsView } from "./SettingsView";

export const metadata: Metadata = { title: "Settings · Nova Analyst" };

export default function Page() {
  return <SettingsView />;
}
