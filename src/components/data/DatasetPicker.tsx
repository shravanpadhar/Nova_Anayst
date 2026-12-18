"use client";
import type { Dataset } from "@/lib/api-types";
import { Skeleton } from "../ui/States";

export function DatasetPicker({ datasets, value, onChange, loading }: { datasets: Dataset[] | null; value: string | null; onChange: (id: string) => void; loading?: boolean }) {
  if (loading || !datasets) return <Skeleton className="h-11 w-full" />;
  return (
    <div>
      <label htmlFor="dataset-picker" className="mb-1 block text-xs font-medium text-muted">
        Dataset
      </label>
      <select
        id="dataset-picker"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        className="h-11 w-full rounded-[10px] border border-border bg-surface-2 px-3 text-sm"
      >
        {datasets.map((d) => (
          <option key={d.id} value={d.source === "demo" ? "demo" : d.id}>
            {d.name}
            {d.source === "upload" ? " (upload, 24 h)" : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
