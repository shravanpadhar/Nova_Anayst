"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import type { EvalsLatest } from "@/lib/api-types";
import { Skeleton } from "./ui/States";

export function bestSummary(e: EvalsLatest) {
  const s = (e.summary ?? []).filter((x) => x.accuracy != null);
  return s.sort((a, b) => (b.accuracy ?? 0) - (a.accuracy ?? 0))[0];
}

export function EvalStrip() {
  const [data, setData] = useState<EvalsLatest | null | "error">(null);
  useEffect(() => {
    get<EvalsLatest>("/evals/latest").then(setData).catch(() => setData("error"));
  }, []);
  if (data === "error") return null;
  if (data === null)
    return (
      <div className="grid grid-cols-3 gap-3">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-20" />
        ))}
      </div>
    );
  if (!data.available || data.fake) return <p className="card p-4 text-center text-sm text-muted">Evals coming soon — results from the Kaggle benchmark will appear here.</p>;
  const best = bestSummary(data);
  if (!best) return null;
  const stats = [
    { label: "Eval accuracy", value: `${Math.round((best.accuracy ?? 0) * 100)}%` },
    { label: "Governance probes passed", value: best.governance_pass_rate != null ? `${Math.round(best.governance_pass_rate * 100)}%` : "—" },
    { label: "Avg latency", value: best.avg_latency_ms != null ? `${(best.avg_latency_ms / 1000).toFixed(1)} s` : "—" },
  ];
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {stats.map((s) => (
        <div key={s.label} className="card p-4">
          <p className="tabular font-mono text-3xl font-semibold">{s.value}</p>
          <p className="text-sm text-muted">{s.label}</p>
        </div>
      ))}
      <p className="text-xs text-muted sm:col-span-3">
        Best model: {best.provider} · {best.model}. <a href="/evals" className="text-primary underline underline-offset-2">Full results →</a>
      </p>
    </div>
  );
}
