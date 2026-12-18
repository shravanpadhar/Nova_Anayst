import type { ChartSpec } from "@/lib/api-types";
import { compact, fmtNumber } from "@/lib/format";

export function KpiCard({ spec }: { spec: ChartSpec }) {
  const col = spec.y[0];
  const v = spec.data[0]?.[col];
  const full = fmtNumber(v);
  // Large values are shown compactly (e.g. 207K) so tiles never clip; the exact value stays in the tooltip/label.
  const shown = typeof v === "number" && Math.abs(v) >= 100_000 ? compact(v) : full;
  const unit = spec.unit && spec.unit !== "count" ? spec.unit : "";
  return (
    <div className="flex h-full min-w-0 flex-col justify-center gap-1 p-4" role="group" aria-label={`${spec.title}: ${full}${unit ? ` ${unit}` : ""}`}>
      <p className="truncate text-sm text-muted">{spec.title}</p>
      <p className="tabular flex flex-wrap items-baseline gap-x-1 font-mono text-2xl font-semibold xl:text-3xl" title={full}>
        <span className="min-w-0 break-all">{shown}</span>
        {unit && <span className="text-base font-normal text-muted">{unit}</span>}
      </p>
    </div>
  );
}
