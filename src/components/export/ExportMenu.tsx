"use client";
import { useEffect, useRef, useState } from "react";
import type { Report } from "@/lib/api-types";
import { toCsv } from "@/lib/export/csv";
import { downloadBlob, downloadUrl } from "@/lib/export/download";
import { printReport } from "@/lib/export/print";
import { buildWorkbook } from "@/lib/export/xlsx";
import type { StepState } from "../ask/useAskRun";
import { useToast } from "../ui/Toaster";

export function ExportMenu({
  runId,
  datasetId,
  steps,
  report,
  question,
  onShare,
}: {
  runId?: string;
  datasetId: string;
  steps: StepState[];
  report?: Report;
  question?: string;
  onShare?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const toast = useToast();
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);
  const results = steps.filter((s) => s.result?.ok && s.result.preview.length);
  const item = "block w-full rounded-md px-3 py-2 text-left text-sm hover:bg-surface-2 disabled:opacity-50";
  return (
    <div ref={ref} className="relative no-print">
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="inline-flex h-9 items-center rounded-[10px] border border-border px-3 text-xs hover:border-primary">
        Export ▾
      </button>
      {open && (
        <div role="menu" className="card animate-in absolute right-0 z-40 mt-2 w-60 p-1">
          <button
            role="menuitem"
            className={item}
            disabled={!results.length}
            onClick={() => {
              const s = results[results.length - 1].result!;
              downloadBlob(new Blob([toCsv(s.preview, s.columns)], { type: "text/csv" }), `nova_step_${s.step_id}.csv`);
            }}
          >
            CSV (last result)
          </button>
          <button
            role="menuitem"
            className={item}
            disabled={!results.length}
            onClick={async () => {
              const blob = await buildWorkbook(
                results.map((s) => ({ name: `${s.call.step_id} ${s.call.tool}`, rows: s.result!.preview })),
                report,
                question,
              );
              downloadBlob(blob, "nova_report.xlsx");
            }}
          >
            Excel (.xlsx, all results)
          </button>
          <button role="menuitem" className={item} disabled={!runId} onClick={() => runId && downloadUrl(`/api/py/runs/${runId}/export/markdown`, "nova_report.md")}>
            Markdown
          </button>
          <button role="menuitem" className={item} onClick={() => { setOpen(false); setTimeout(printReport, 50); }}>
            PDF (print)
          </button>
          <button role="menuitem" className={item} disabled={!runId} onClick={() => runId && downloadUrl(`/api/py/runs/${runId}/export/notebook`, "nova_run.ipynb")}>
            Jupyter notebook (.ipynb)
          </button>
          <button
            role="menuitem"
            className={item}
            onClick={async () => {
              const res = await fetch(`/api/py/datasets/${datasetId}/export/bi-pack`);
              if (!res.ok) {
                const body = await res.json().catch(() => ({}));
                toast(body?.error?.hint || body?.error?.message || "BI pack export failed.", "error");
                return;
              }
              downloadBlob(await res.blob(), "nova_bi_pack.zip");
            }}
          >
            BI pack (Power BI / Tableau)
          </button>
          {runId && (
            <a role="menuitem" className={item} href={`/api/py/runs/${runId}/audit`} download="nova_audit.json">
              Audit log (JSON)
            </a>
          )}
          {onShare && (
            <button role="menuitem" className={item} disabled={!runId} onClick={onShare}>
              Share read-only link…
            </button>
          )}
        </div>
      )}
    </div>
  );
}
