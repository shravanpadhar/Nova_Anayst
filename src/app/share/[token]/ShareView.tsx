"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, get } from "@/lib/api";
import type { ChartSpec, DashboardTile, LayoutItem, Report, RunStep } from "@/lib/api-types";
import { ReportView } from "@/components/ask/ReportView";
import { SqlBlock } from "@/components/ask/SqlBlock";
import { DashboardGrid } from "@/components/dashboard/DashboardGrid";
import { TopBar } from "@/components/layout/TopBar";
import { ErrorState, Skeleton } from "@/components/ui/States";

type Snap =
  | { kind: "report"; snapshot: { question: string; report: Report; charts: ChartSpec[]; steps: RunStep[]; dataset_name?: string; created_at?: string } }
  | { kind: "dashboard"; snapshot: { title: string; tiles: DashboardTile[]; layout: LayoutItem[]; dataset_name?: string } };

export function ShareView({ token }: { token: string }) {
  const [data, setData] = useState<(Snap & { expires_at: string }) | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [step, setStep] = useState<string | null>(null);
  useEffect(() => {
    get<Snap & { expires_at: string }>(`/share/${encodeURIComponent(token)}`).then(setData).catch(setError);
  }, [token]);
  return (
    <div className="min-h-dvh">
      <TopBar />
      <main id="main" className="mx-auto max-w-6xl space-y-4 px-4 py-8">
        <p className="rounded-[10px] border border-border p-3 text-xs text-muted">
          Read-only snapshot{data ? ` · expires ${new Date(data.expires_at).toLocaleDateString()}` : ""}. Made with{" "}
          <Link href="/" className="text-primary hover:underline">
            Nova Analyst
          </Link>
          .
        </p>
        {error && <ErrorState title="Link unavailable" code={error.code} message={error.message} hint={error.hint} />}
        {!data && !error && <Skeleton className="h-96" />}
        {data?.kind === "report" && (
          <>
            <p className="text-sm text-muted">
              Q: {data.snapshot.question} {data.snapshot.dataset_name && `· ${data.snapshot.dataset_name}`}
            </p>
            <ReportView report={data.snapshot.report} charts={data.snapshot.charts} onShowStep={setStep} />
            <section aria-label="Steps" className="space-y-2">
              <h2 className="text-lg font-semibold">How it was computed</h2>
              {data.snapshot.steps.map((s) => (
                <div key={s.seq} id={`step-${s.step_id}`} className={`card p-3 ${step === s.step_id ? "highlight-step" : ""}`}>
                  <p className="text-sm">
                    <span className="mr-2 rounded bg-surface-2 px-1.5 font-mono text-xs">{s.step_id}</span>
                    <span className="font-semibold">{s.tool}</span> <span className="text-xs text-muted">{s.row_count} rows</span>
                  </p>
                  {s.thought && <p className="text-sm text-muted">{s.thought}</p>}
                  {s.sql && (
                    <div className="mt-2">
                      <SqlBlock sql={s.sql} />
                    </div>
                  )}
                </div>
              ))}
            </section>
          </>
        )}
        {data?.kind === "dashboard" && (
          <>
            <h1 className="text-2xl font-semibold">{data.snapshot.title}</h1>
            <DashboardGrid tiles={data.snapshot.tiles} layout={data.snapshot.layout} editable={false} />
          </>
        )}
      </main>
    </div>
  );
}
