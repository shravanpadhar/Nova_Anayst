"use client";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";
import { Responsive, WidthProvider, type Layout } from "react-grid-layout";
import { useState } from "react";
import type { ChartType, DashboardTile, LayoutItem } from "@/lib/api-types";
import { ChartCard } from "../charts/ChartCard";
import { SqlBlock } from "../ask/SqlBlock";

const Grid = WidthProvider(Responsive);
const TYPES: ChartType[] = ["bar", "line", "area", "pie", "scatter", "table"];

function TileMenu({ tile, onChange, onDelete }: { tile: DashboardTile; onChange: (t: DashboardTile) => void; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const [sql, setSql] = useState(false);
  return (
    <div className="no-print relative">
      <button type="button" aria-label={`Options for ${tile.title}`} aria-expanded={open} onClick={() => setOpen((o) => !o)} className="h-9 w-9 rounded-md text-muted hover:bg-surface-2">
        ⋯
      </button>
      {open && (
        <div className="card absolute right-0 z-50 mt-1 w-64 space-y-2 p-3 text-sm" onMouseDown={(e) => e.stopPropagation()}>
          <label className="block text-xs text-muted">
            Title
            <input value={tile.title} onChange={(e) => onChange({ ...tile, title: e.target.value, chart_spec: { ...tile.chart_spec, title: e.target.value } })} className="mt-1 h-9 w-full rounded-[10px] border border-border bg-surface-2 px-2 text-sm text-text" />
          </label>
          {tile.type !== "kpi" && (
            <label className="block text-xs text-muted">
              Chart type
              <select
                value={tile.chart_spec.type}
                onChange={(e) => onChange({ ...tile, type: e.target.value as ChartType, chart_spec: { ...tile.chart_spec, type: e.target.value as ChartType, y: e.target.value === "table" ? Object.keys(tile.chart_spec.data[0] ?? {}) : tile.chart_spec.y } })}
                className="mt-1 h-9 w-full rounded-[10px] border border-border bg-surface-2 px-2 text-sm text-text"
              >
                {TYPES.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
          )}
          <button type="button" className="text-xs text-primary hover:underline" onClick={() => setSql((s) => !s)}>
            {sql ? "Hide SQL" : "View SQL"}
          </button>
          {sql && <SqlBlock sql={tile.sql} />}
          <button type="button" className="block text-xs text-danger hover:underline" onClick={onDelete}>
            Delete tile
          </button>
        </div>
      )}
    </div>
  );
}

export function DashboardGrid({
  tiles,
  layout,
  editable,
  onLayout,
  onTiles,
}: {
  tiles: DashboardTile[];
  layout: LayoutItem[];
  editable: boolean;
  onLayout?: (l: LayoutItem[]) => void;
  onTiles?: (t: DashboardTile[]) => void;
}) {
  const lg = tiles.map((t) => layout.find((l) => l.i === t.id) ?? { i: t.id, x: 0, y: 99, w: t.type === "kpi" ? 3 : 6, h: t.type === "kpi" ? 2 : 5 });
  return (
    <Grid
      className="layout"
      layouts={{ lg, md: lg, sm: lg.map((l) => ({ ...l, x: 0, w: 1 })) }}
      breakpoints={{ lg: 1024, md: 768, sm: 0 }}
      cols={{ lg: 12, md: 12, sm: 1 }}
      rowHeight={56}
      margin={[12, 12]}
      isDraggable={editable}
      isResizable={editable}
      draggableHandle=".tile-handle"
      onLayoutChange={(cur: Layout[], all: { lg?: Layout[] }) => onLayout?.((all.lg ?? cur).map(({ i, x, y, w, h }) => ({ i, x, y, w, h })))}
    >
      {tiles.map((t) => (
        <div key={t.id} className="card flex flex-col overflow-hidden p-3">
          <div className="mb-1 flex items-center gap-1">
            {editable && (
              <span className="tile-handle cursor-move select-none px-1 text-muted" aria-hidden title="Drag to move">
                ⠿
              </span>
            )}
            <span className="sr-only">{t.title}</span>
            <div className="ml-auto">
              {editable && onTiles && (
                <TileMenu
                  tile={t}
                  onChange={(nt) => onTiles(tiles.map((x) => (x.id === t.id ? nt : x)))}
                  onDelete={() => onTiles(tiles.filter((x) => x.id !== t.id))}
                />
              )}
            </div>
          </div>
          <div className="min-h-0 flex-1">
            <ChartCard spec={t.chart_spec} bare height={Math.max(160, ((lg.find((l) => l.i === t.id)?.h ?? 5) - 1) * 68 - 40)} />
          </div>
        </div>
      ))}
    </Grid>
  );
}
