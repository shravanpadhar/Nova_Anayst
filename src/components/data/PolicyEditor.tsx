"use client";
import { useEffect, useState } from "react";
import { ApiError, get, put } from "@/lib/api";
import type { Governance, PolicyColumn } from "@/lib/api-types";
import { Button } from "../ui/Button";
import { ErrorState, Skeleton } from "../ui/States";
import { GovPill } from "../ui/Pill";
import { useToast } from "../ui/Toaster";

export function PolicyEditor({ datasetId, readOnly, onSaved }: { datasetId: string; readOnly: boolean; onSaved?: () => void }) {
  const [cols, setCols] = useState<PolicyColumn[] | null>(null);
  const [version, setVersion] = useState(0);
  const [sql, setSql] = useState<{ max_rows: number; timeout_s: number }>({ max_rows: 5000, timeout_s: 8 });
  const [onlyFlagged, setOnlyFlagged] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  const toast = useToast();

  const load = () => {
    setError(null);
    get<{ version: number; columns: PolicyColumn[]; policy: { sql: { max_rows: number; timeout_s: number } } }>(`/datasets/${datasetId}/policy`)
      .then((r) => {
        setCols(r.columns);
        setVersion(r.version);
        setSql(r.policy.sql);
      })
      .catch(setError);
  };
  useEffect(load, [datasetId]);  

  if (error) return <ErrorState code={error.code} message={error.message} hint={error.hint} onRetry={load} />;
  if (!cols) return <Skeleton className="h-64" />;
  const shown = onlyFlagged ? cols.filter((c) => c.action !== "allow" || c.pii_type) : cols;
  const update = (i: PolicyColumn, patch: Partial<PolicyColumn>) => setCols((cs) => cs!.map((c) => (c.table === i.table && c.column === i.column ? { ...c, ...patch, source: "user" } : c)));

  const save = async () => {
    setSaving(true);
    try {
      const body = {
        columns: cols
          .filter((c) => c.action !== "allow" || c.pii_type)
          .map((c) => ({ table: c.table, column: c.column, action: c.action, reason: c.reason, source: c.source ?? "user", pii_type: c.pii_type, rule: c.rule })),
        sql,
      };
      const r = await put<{ version: number }>(`/datasets/${datasetId}/policy`, body);
      setVersion(r.version);
      toast(`Policy saved (version ${r.version}). Cached answers for the old policy are no longer used.`, "success");
      onSaved?.();
    } catch (e) {
      const err = e as ApiError;
      toast(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="card p-4 text-sm text-muted">
        <p>
          <span className="font-semibold text-text">Governance is enforced in code</span>, not just in the prompt: every query is parsed with sqlglot; blocked columns are rejected (even via{" "}
          <code className="font-mono">SELECT *</code>), masked columns are redacted inside governed views, and DuckDB file/network access is switched off.
        </p>
        <p className="mt-1">
          Policy version {version} · row cap {sql.max_rows.toLocaleString()} · timeout {sql.timeout_s}s
        </p>
        {readOnly && <p className="mt-1 text-warning">The demo policy is fixed so the public demo stays safe. Upload your own data to edit a policy.</p>}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={onlyFlagged} onChange={(e) => setOnlyFlagged(e.target.checked)} className="h-4 w-4" /> Show only flagged / restricted columns
      </label>
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[680px] text-sm">
          <thead className="bg-surface-2">
            <tr>
              <th scope="col" className="px-3 py-2 text-left font-medium">Column</th>
              <th scope="col" className="px-3 py-2 text-left font-medium">Detected</th>
              <th scope="col" className="px-3 py-2 text-left font-medium">Action</th>
              <th scope="col" className="px-3 py-2 text-left font-medium">Reason</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((c) => (
              <tr key={`${c.table}.${c.column}`} className="border-t border-border">
                <th scope="row" className="px-3 py-2 text-left font-mono text-xs font-normal">
                  {c.table}.{c.column} <GovPill action={c.action} compact />
                </th>
                <td className="px-3 py-2 text-xs">
                  {c.pii_type ? (
                    <span title={`Why was this flagged? Rule: ${c.rule}`} className="cursor-help underline decoration-dotted">
                      {c.pii_type.replace("_", " ")}
                    </span>
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </td>
                <td className="px-3 py-2">
                  <label className="sr-only" htmlFor={`act-${c.table}-${c.column}`}>
                    Action for {c.table}.{c.column}
                  </label>
                  <select
                    id={`act-${c.table}-${c.column}`}
                    disabled={readOnly}
                    value={c.action}
                    onChange={(e) => update(c, { action: e.target.value as Governance })}
                    className="h-9 rounded-[10px] border border-border bg-surface-2 px-2 text-sm"
                  >
                    <option value="allow">Allow</option>
                    <option value="mask">◐ Mask</option>
                    <option value="block">🔒 Block</option>
                  </select>
                </td>
                <td className="px-3 py-2">
                  <label className="sr-only" htmlFor={`why-${c.table}-${c.column}`}>
                    Reason for {c.table}.{c.column}
                  </label>
                  <input
                    id={`why-${c.table}-${c.column}`}
                    disabled={readOnly}
                    value={c.reason}
                    onChange={(e) => update(c, { reason: e.target.value })}
                    className="h-9 w-full rounded-[10px] border border-border bg-surface-2 px-2 text-sm"
                  />
                </td>
              </tr>
            ))}
            {!shown.length && (
              <tr>
                <td colSpan={4} className="p-4 text-center text-muted">
                  No personal data was detected.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {!readOnly && (
        <Button onClick={save} disabled={saving}>
          {saving ? "Saving…" : "Save policy (new version)"}
        </Button>
      )}
    </div>
  );
}
