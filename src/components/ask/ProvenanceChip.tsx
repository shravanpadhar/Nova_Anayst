"use client";
import type { KeyNumber } from "@/lib/api-types";

/** A key number that links back to the step + SQL that produced it. Unverified numbers are amber. */
export function ProvenanceChip({ kn, onShow }: { kn: KeyNumber; onShow: (stepId: string) => void }) {
  const step = kn.matched_step || kn.source_step;
  return (
    <button
      type="button"
      onClick={() => step && onShow(step)}
      title={kn.verified ? `Verified in step ${step} — click to see the query` : "Not verified: this number wasn't found in any query result"}
      className={`group inline-flex min-h-11 flex-col items-start rounded-[10px] border px-3 py-2 text-left transition-colors hover:bg-surface-2 ${
        kn.verified ? "border-border" : "border-warning/70"
      }`}
    >
      <span className="text-xs text-muted">{kn.label}</span>
      <span className="tabular font-mono text-lg font-semibold">{kn.value}</span>
      <span className={`text-xs ${kn.verified ? "text-success" : "text-warning"}`}>
        {kn.verified ? `✓ ${step} · show query` : "⚠ not verified"}
      </span>
    </button>
  );
}

export function VerifiedBadge({ verified, total }: { verified: number; total: number }) {
  if (!total) return null;
  const all = verified === total;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold ${all ? "border-success/60 text-success" : "border-warning/60 text-warning"}`}
      title="Each key number was checked against the raw query results"
    >
      {all ? "✓" : "⚠"} {verified}/{total} numbers verified
    </span>
  );
}
