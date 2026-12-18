"use client";
import { useState } from "react";
import { DataTable } from "../charts/DataTable";
import { Pill } from "../ui/Pill";
import { SqlBlock } from "./SqlBlock";
import type { StepState } from "./useAskRun";

const TOOL_LABEL: Record<string, string> = {
  run_sql: "Run SQL",
  get_schema: "Check schema",
  get_metric: "Certified metric",
  list_tables: "List tables",
  describe_column: "Describe column",
  correlate: "Correlation",
  trend: "Trend",
  forecast: "Forecast",
  detect_anomalies: "Anomalies",
  compare_groups: "Compare groups",
  make_chart: "Make chart",
};

export function policyTone(hit?: string | null): "danger" | "warning" | null {
  if (!hit) return null;
  return hit.includes("blocked") || hit.startsWith("denied") || hit.startsWith("governed") ? "danger" : "warning";
}

export function StepCard({ step, highlighted }: { step: StepState; highlighted?: boolean }) {
  const [open, setOpen] = useState(false);
  const r = step.result;
  const tone = policyTone(r?.policy_hit);
  const sql = step.call.sql || (r?.sql ?? null);
  return (
    <li id={`step-${step.call.step_id}`} className={`card animate-in p-3 ${highlighted ? "highlight-step" : ""}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md bg-surface-2 px-1.5 py-0.5 font-mono text-xs">{step.call.step_id}</span>
        <span className="text-sm font-semibold">{TOOL_LABEL[step.call.tool] ?? step.call.tool}</span>
        {!r && <span className="pulse text-xs text-muted">running…</span>}
        {r && r.ok && step.call.tool !== "make_chart" && (
          <span className="tabular text-xs text-muted">
            {r.row_count.toLocaleString()} rows · {r.ms} ms
          </span>
        )}
        {r && !r.ok && <Pill tone="danger">✕ {r.error_code === "POLICY_VIOLATION" ? "Policy violation" : "Error"}</Pill>}
        {tone && r?.policy_hit && (
          <Pill tone={tone}>
            <span aria-hidden>{tone === "danger" ? "🔒" : "◐"}</span> {r.policy_hit.split(",")[0]}
          </Pill>
        )}
      </div>
      {step.call.thought && <p className="mt-1 text-sm text-muted">{step.call.thought}</p>}
      {r?.error && <p className="mt-1 text-sm text-danger">{r.error}</p>}
      {(sql || (r && r.preview.length > 0)) && (
        <div className="mt-2">
          <button type="button" className="text-xs text-primary hover:underline" aria-expanded={open || highlighted} onClick={() => setOpen((o) => !o)}>
            {open || highlighted ? "Hide details" : sql ? "Show SQL & rows" : "Show rows"}
          </button>
          {(open || highlighted) && (
            <div className="mt-2 space-y-2">
              {sql && <SqlBlock sql={sql} highlight={highlighted} />}
              {r && r.preview.length > 0 && <DataTable rows={r.preview} columns={r.columns} max={20} caption={`Results of step ${step.call.step_id}`} />}
            </div>
          )}
        </div>
      )}
    </li>
  );
}
