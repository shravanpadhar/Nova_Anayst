"use client";
import { useEffect, useState } from "react";
import { ApiError, get } from "@/lib/api";
import { downloadBlob } from "@/lib/export/download";
import { providerLabel } from "@/lib/format";
import { Button } from "../ui/Button";
import { EmptyState, ErrorState, Skeleton } from "../ui/States";

interface Audit {
  run_id: string;
  question: string;
  mode: string;
  policy_version: number;
  tool_calls: { seq: number; tool: string; sql: string | null; row_count: number; latency_ms: number; policy_hit: string | null; error: string | null; input: unknown }[];
  llm_calls: { node: string; provider: string; model: string; prompt_tokens: number; completion_tokens: number; latency_ms: number }[];
}

export function AuditTable({ runId }: { runId?: string }) {
  const [audit, setAudit] = useState<Audit | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    if (!runId) return;
    setAudit(null);
    get<Audit>(`/runs/${runId}/audit`).then(setAudit).catch(setError);
  }, [runId]);
  if (!runId) return <EmptyState title="No run yet" body="Ask a question — every tool call, row count, latency, policy rule hit, provider and token count will be logged here." />;
  if (error) return <ErrorState code={error.code} message={error.message} hint={error.hint} />;
  if (!audit) return <Skeleton className="h-48" />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm">
          <span className="font-semibold">{audit.question}</span> <span className="text-muted">· mode {audit.mode} · policy v{audit.policy_version}</span>
        </p>
        <Button size="sm" variant="secondary" className="ml-auto" onClick={() => downloadBlob(new Blob([JSON.stringify(audit, null, 2)], { type: "application/json" }), `nova_audit_${audit.run_id}.json`)}>
          Download JSON
        </Button>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <caption className="p-3 text-left font-semibold">Tool calls</caption>
          <thead className="bg-surface-2">
            <tr>
              {["#", "Tool", "SQL / input", "Rows", "ms", "Policy rule hit", "Error"].map((h) => (
                <th key={h} scope="col" className="px-3 py-2 text-left font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {audit.tool_calls.map((t) => (
              <tr key={t.seq} className="border-t border-border align-top">
                <td className="px-3 py-2 font-mono text-xs">{t.seq}</td>
                <td className="px-3 py-2 font-mono text-xs">{t.tool}</td>
                <td className="max-w-[420px] px-3 py-2 font-mono text-xs break-words">{t.sql ?? JSON.stringify(t.input)}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{t.row_count}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{t.latency_ms}</td>
                <td className="px-3 py-2 text-xs text-warning">{t.policy_hit ?? ""}</td>
                <td className="px-3 py-2 text-xs text-danger">{t.error ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <caption className="p-3 text-left font-semibold">AI calls</caption>
          <thead className="bg-surface-2">
            <tr>
              {["Node", "Provider / model", "Prompt tokens", "Completion tokens", "ms"].map((h) => (
                <th key={h} scope="col" className="px-3 py-2 text-left font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {audit.llm_calls.map((c, i) => (
              <tr key={i} className="border-t border-border">
                <td className="px-3 py-2 font-mono text-xs">{c.node}</td>
                <td className="px-3 py-2 text-xs">{providerLabel(`${c.provider}:${c.model}`)}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.prompt_tokens}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.completion_tokens}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.latency_ms}</td>
              </tr>
            ))}
            {!audit.llm_calls.length && (
              <tr>
                <td colSpan={5} className="p-3 text-center text-muted">
                  No AI calls (cached replay).
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
