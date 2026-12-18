"use client";
import dynamic from "next/dynamic";
import { Component, useRef, useState, type ReactNode } from "react";
import type { ChartSpec } from "@/lib/api-types";
import { downloadUrl } from "@/lib/export/download";
import { Skeleton } from "../ui/States";
import { DataTable } from "./DataTable";
import type { EChartHandle } from "./EChart";
import { KpiCard } from "./KpiCard";

const EChart = dynamic(() => import("./EChart"), { ssr: false, loading: () => <Skeleton className="h-[260px] w-full" /> });

class ChartBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function ChartCard({
  spec,
  height = 280,
  onAddToDashboard,
  bare = false,
}: {
  spec: ChartSpec;
  height?: number;
  onAddToDashboard?: (spec: ChartSpec) => void;
  bare?: boolean;
}) {
  const [showData, setShowData] = useState(false);
  const ref = useRef<EChartHandle>(null);
  if (spec.type === "kpi") return <div className={bare ? "h-full" : "card h-full"}><KpiCard spec={spec} /></div>;
  const tooFew = spec.type !== "table" && spec.data.length < 1;
  const body =
    spec.type === "table" ? (
      <DataTable rows={spec.data} columns={spec.y} caption={spec.title} />
    ) : tooFew ? (
      <p className="p-6 text-center text-sm text-muted">Not enough data to chart.</p>
    ) : showData ? (
      <DataTable rows={spec.data} caption={spec.title} />
    ) : (
      <ChartBoundary
        fallback={
          <div>
            <p className="p-2 text-sm text-warning">Couldn&apos;t draw this chart — here is the data.</p>
            <DataTable rows={spec.data} />
          </div>
        }
      >
        <EChart ref={ref} spec={spec} height={height} />
      </ChartBoundary>
    );
  return (
    <figure className={bare ? "flex h-full flex-col" : "card flex h-full flex-col p-3"}>
      <figcaption className="mb-2 flex items-start justify-between gap-2">
        <span className="text-sm font-semibold">{spec.title}</span>
        <span className="no-print flex shrink-0 gap-1">
          {spec.type !== "table" && (
            <button type="button" className="rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-2" onClick={() => setShowData((s) => !s)} aria-pressed={showData}>
              {showData ? "Chart" : "View data"}
            </button>
          )}
          {spec.type !== "table" && !showData && (
            <button
              type="button"
              className="rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-2"
              onClick={() => {
                const url = ref.current?.toDataURL();
                if (url) downloadUrl(url, `${spec.title.replace(/\W+/g, "_").slice(0, 40)}.png`);
              }}
            >
              PNG
            </button>
          )}
          {onAddToDashboard && (
            <button type="button" className="rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-2" onClick={() => onAddToDashboard(spec)}>
              + Dashboard
            </button>
          )}
        </span>
      </figcaption>
      <div className="min-h-0 flex-1">{body}</div>
    </figure>
  );
}
