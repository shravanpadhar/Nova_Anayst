"use client";
import { useEffect, useState } from "react";
import { ApiError, post, put } from "@/lib/api";
import type { CleaningStep, Quality } from "@/lib/api-types";
import { Button } from "../ui/Button";
import { ErrorState, Skeleton } from "../ui/States";
import { Pill } from "../ui/Pill";
import { SqlBlock } from "../ask/SqlBlock";
import { QualityScore } from "./ProfileTable";

export function CleaningPlan({ datasetId, readOnly, onApplied }: { datasetId: string; readOnly: boolean; onApplied?: () => void }) {
  const [steps, setSteps] = useState<CleaningStep[] | null>(null);
  const [quality, setQuality] = useState<Quality | null>(null);
  const [before, setBefore] = useState<number | undefined>();
  const [picked, setPicked] = useState<Record<string, boolean>>({});
  const [code, setCode] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [by, setBy] = useState("rules");

  const load = () => {
    setError(null);
    setSteps(null);
    post<{ steps: CleaningStep[]; quality: Quality; explained_by: string }>(`/datasets/${datasetId}/clean/suggest`)
      .then((r) => {
        setSteps(r.steps);
        setQuality(r.quality);
        setBy(r.explained_by);
      })
      .catch(setError);
  };
  useEffect(load, [datasetId]);  

  const apply = async () => {
    if (!steps) return;
    setBusy(true);
    try {
      const chosen = steps.filter((s) => picked[s.id]).map(({ id, op, table, column, params, reason }) => ({ id, op, table, column, params, reason }));
      const r = await put<{ quality_before: number; quality: Quality }>(`/datasets/${datasetId}/clean/recipe`, { steps: chosen });
      setBefore(r.quality_before);
      setQuality(r.quality);
      setPicked({});
      onApplied?.();
      load();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  if (error) return <ErrorState code={error.code} message={error.message} hint={error.hint} onRetry={load} />;
  if (!steps || !quality)
    return (
      <div className="space-y-3">
        <Skeleton className="h-24" />
        <Skeleton className="h-40" />
      </div>
    );
  const count = Object.values(picked).filter(Boolean).length;
  return (
    <div className="space-y-4">
      <QualityScore quality={quality} before={before} />
      {readOnly && (
        <p className="rounded-[10px] border border-border p-3 text-sm text-muted">
          The shared demo dataset can&apos;t be changed. You can preview every suggestion here; upload your own file to apply them.
        </p>
      )}
      {steps.length === 0 ? (
        <p className="card p-4 text-sm text-muted">No cleaning steps suggested — the data looks tidy.</p>
      ) : (
        <ul className="space-y-3">
          {steps.map((s) => (
            <li key={s.id} className="card p-4">
              <div className="flex flex-wrap items-start gap-3">
                {!readOnly && (
                  <input
                    id={`pick-${s.id}`}
                    type="checkbox"
                    className="mt-1 h-5 w-5 accent-[var(--primary)]"
                    checked={!!picked[s.id]}
                    onChange={(e) => setPicked((p) => ({ ...p, [s.id]: e.target.checked }))}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <label htmlFor={`pick-${s.id}`} className="flex flex-wrap items-center gap-2 font-semibold">
                    <Pill tone="accent">{s.op.replace("_", " ")}</Pill>
                    <span className="font-mono text-sm">
                      {s.table}
                      {s.column ? `.${s.column}` : ""}
                    </span>
                    <span className="tabular text-xs font-normal text-muted">{s.preview.affected_rows.toLocaleString()} rows affected</span>
                  </label>
                  <p className="mt-1 text-sm text-muted">{s.reason}</p>
                  {s.preview.before.length > 0 && (
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {(["before", "after"] as const).map((k) => (
                        <div key={k}>
                          <p className="text-xs font-medium text-muted">{k === "before" ? "Before" : "After"}</p>
                          <ul className="mt-1 rounded-[10px] bg-surface-2 p-2 font-mono text-xs">
                            {s.preview[k].map((row, i) => (
                              <li key={i} className="truncate">
                                {row.join(" · ")}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  )}
                  <button type="button" className="mt-2 text-xs text-primary hover:underline" aria-expanded={!!code[s.id]} onClick={() => setCode((c) => ({ ...c, [s.id]: !c[s.id] }))}>
                    {code[s.id] ? "Hide pandas code" : "Show pandas code"}
                  </button>
                  {code[s.id] && (
                    <div className="mt-2">
                      <SqlBlock sql={s.pandas_code} />
                    </div>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {!readOnly && steps.length > 0 && (
        <div className="flex items-center gap-3">
          <Button onClick={apply} disabled={busy || count === 0}>
            {busy ? "Applying…" : `Apply ${count || ""} selected`}
          </Button>
          <span className="text-xs text-muted">Explanations by {by === "ai" ? "AI (ranked)" : "rules"}. Steps are re-applied deterministically in DuckDB.</span>
        </div>
      )}
    </div>
  );
}
