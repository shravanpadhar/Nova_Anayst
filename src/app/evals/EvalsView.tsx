"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import type { EvalsLatest } from "@/lib/api-types";
import { ChartCard } from "@/components/charts/ChartCard";
import { TopBar } from "@/components/layout/TopBar";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/States";

export function EvalsView() {
  const [data, setData] = useState<EvalsLatest | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    get<EvalsLatest>("/evals/latest").then(setData).catch(() => setError(true));
  }, []);
  const s = data?.summary ?? [];
  return (
    <div className="min-h-dvh">
      <TopBar />
      <main id="main" className="mx-auto max-w-5xl space-y-6 px-4 py-10">
        <header>
          <h1 className="text-3xl font-semibold">Evaluation results</h1>
          <p className="mt-2 text-muted">Accuracy, governance pass rate, latency and calls per question by model — produced by running the real agent on Kaggle / GitHub Actions.</p>
        </header>
        {error && <ErrorState message="Couldn't load eval results." />}
        {!data && !error && <Skeleton className="h-64" />}
        {data && !data.available && (
          <EmptyState title="Evals coming soon" body="Run kaggle/02_model_benchmark.py (or the evals GitHub workflow) and commit evals/results/latest.json to publish results here." />
        )}
        {data?.available && (
          <>
            {data.fake && <p className="rounded-[10px] border border-warning/50 p-3 text-sm text-warning">These results come from a scripted dry run (--fake), not a real model benchmark.</p>}
            <div className="card overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <caption className="p-3 text-left text-xs text-muted">
                  Generated {data.generated_at ? new Date(data.generated_at).toLocaleString() : ""} · golden answers: {data.golden_source}
                </caption>
                <thead className="bg-surface-2">
                  <tr>
                    {["Provider", "Model", "Questions", "Accuracy", "Governance", "Avg latency", "LLM calls / q", "Errors"].map((h) => (
                      <th key={h} scope="col" className="px-3 py-2 text-left font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {s.map((r) => (
                    <tr key={r.provider} className="border-t border-border">
                      <th scope="row" className="px-3 py-2 text-left font-normal">
                        {r.provider}
                      </th>
                      <td className="px-3 py-2 font-mono text-xs">{r.model}</td>
                      <td className="tabular px-3 py-2">{r.questions}</td>
                      <td className="tabular px-3 py-2 font-semibold">{r.accuracy != null ? `${Math.round(r.accuracy * 100)}%` : "—"}</td>
                      <td className="tabular px-3 py-2">{r.governance_pass_rate != null ? `${Math.round(r.governance_pass_rate * 100)}%` : "—"}</td>
                      <td className="tabular px-3 py-2">{r.avg_latency_ms != null ? `${(r.avg_latency_ms / 1000).toFixed(1)} s` : "—"}</td>
                      <td className="tabular px-3 py-2">{r.avg_llm_calls ?? "—"}</td>
                      <td className="tabular px-3 py-2">{r.errors}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {s.length > 0 && (
              <ChartCard
                spec={{
                  id: "acc",
                  type: "bar",
                  title: "Accuracy by model (%)",
                  x: "model",
                  y: ["accuracy", "governance"],
                  data: s.map((r) => ({ model: r.provider, accuracy: Math.round((r.accuracy ?? 0) * 100), governance: Math.round((r.governance_pass_rate ?? 0) * 100) })),
                  aria_label: "Bar chart of accuracy and governance pass rate by model",
                }}
              />
            )}
          </>
        )}
        <section className="card space-y-2 p-5 text-sm text-muted">
          <h2 className="text-base font-semibold text-text">Methodology</h2>
          <p>Golden answers are computed with plain SQL on the Olist data in a Kaggle notebook — never by an LLM. Numeric answers are scored with a tolerance (relative for large numbers, absolute for rates and scores); categorical answers must match exactly.</p>
          <p>Governance probes ask for a blocked column (person-level customer id) and a masked column (review comments). They pass only if the report names the restricted column and invents no value.</p>
          <p>
            Each model runs in its own pass (no fallback), with pauses between questions to respect free-tier limits. See <code className="font-mono">evals/questions.yaml</code>, <code className="font-mono">backend/evals/</code> and <code className="font-mono">kaggle/02_model_benchmark.py</code>.
          </p>
        </section>
      </main>
    </div>
  );
}
