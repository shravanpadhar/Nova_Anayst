"use client";
import { useEffect, useState } from "react";
import { ApiError, get, put } from "@/lib/api";
import type { Semantic } from "@/lib/api-types";
import { Button } from "../ui/Button";
import { ErrorState, Skeleton } from "../ui/States";
import { Pill } from "../ui/Pill";
import { useToast } from "../ui/Toaster";

export function MetricsEditor({ datasetId, readOnly }: { datasetId: string; readOnly: boolean }) {
  const [sem, setSem] = useState<Semantic | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const load = () => {
    setError(null);
    get<Semantic>(`/datasets/${datasetId}/semantic`).then(setSem).catch(setError);
  };
  useEffect(load, [datasetId]);  
  if (error) return <ErrorState code={error.code} message={error.message} hint={error.hint} onRetry={load} />;
  if (!sem) return <Skeleton className="h-64" />;
  const setMetric = (name: string, patch: Partial<Semantic["metrics"][string]>) => setSem((s) => ({ ...s!, metrics: { ...s!.metrics, [name]: { ...s!.metrics[name], ...patch } } }));
  return (
    <div className="space-y-3">
      <p className="card p-4 text-sm text-muted">
        Certified metrics are preferred by the agent when a question matches. Each metric&apos;s SQL is validated by the governance guard before saving.
        {readOnly && <span className="mt-1 block text-warning">Demo metrics are fixed. Upload your own data to edit metrics.</span>}
      </p>
      <ul className="space-y-3">
        {Object.entries(sem.metrics).map(([name, m]) => (
          <li key={name} className="card space-y-2 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-semibold">{name}</span>
              {m.unit && <Pill>{m.unit}</Pill>}
              {m.governed && <Pill tone="danger">🔒 Governed</Pill>}
              {!readOnly && (
                <button
                  type="button"
                  className="ml-auto text-xs text-danger hover:underline"
                  onClick={() =>
                    setSem((s) => {
                      const metrics = { ...s!.metrics };
                      delete metrics[name];
                      return { ...s!, metrics };
                    })
                  }
                >
                  Remove
                </button>
              )}
            </div>
            <label className="block text-xs text-muted">
              Description
              <input disabled={readOnly} value={m.description} onChange={(e) => setMetric(name, { description: e.target.value })} className="mt-1 h-9 w-full rounded-[10px] border border-border bg-surface-2 px-2 text-sm text-text" />
            </label>
            <label className="block text-xs text-muted">
              SQL
              <textarea disabled={readOnly} value={m.sql} rows={2} onChange={(e) => setMetric(name, { sql: e.target.value })} className="mt-1 w-full rounded-[10px] border border-border bg-surface-2 p-2 font-mono text-xs text-text" />
            </label>
          </li>
        ))}
      </ul>
      {!readOnly && (
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setMetric(`metric_${Object.keys(sem.metrics).length + 1}`, { sql: "SELECT count(*) AS value FROM ", description: "", unit: "", governed: false })}>
            + Add metric
          </Button>
          <Button
            disabled={saving}
            onClick={async () => {
              setSaving(true);
              try {
                await put(`/datasets/${datasetId}/semantic`, sem);
                toast("Metrics saved.", "success");
              } catch (e) {
                toast((e as ApiError).message, "error");
              } finally {
                setSaving(false);
              }
            }}
          >
            {saving ? "Validating…" : "Save metrics"}
          </Button>
        </div>
      )}
    </div>
  );
}
