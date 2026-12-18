"use client";
import { useState } from "react";
import type { TableInfo } from "@/lib/api-types";
import { GovPill } from "../ui/Pill";

export function SchemaTree({ tables }: { tables: TableInfo[] }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  return (
    <div>
      <p className="mb-2 text-xs font-medium text-muted">Tables</p>
      <ul className="space-y-1">
        {tables.map((t) => {
          const restricted = t.columns.filter((c) => c.governance !== "allow").length;
          return (
            <li key={t.name}>
              <button
                type="button"
                aria-expanded={!!open[t.name]}
                onClick={() => setOpen((o) => ({ ...o, [t.name]: !o[t.name] }))}
                className="flex min-h-9 w-full items-center gap-2 rounded-md px-2 py-1 text-left text-sm hover:bg-surface-2"
              >
                <span aria-hidden className="text-xs text-muted">
                  {open[t.name] ? "▾" : "▸"}
                </span>
                <span className="font-mono">{t.name}</span>
                {restricted > 0 && <span className="text-xs text-warning" title={`${restricted} restricted columns`}>◐{restricted}</span>}
                <span className="tabular ml-auto text-xs text-muted">{t.row_count?.toLocaleString() ?? ""}</span>
              </button>
              {open[t.name] && (
                <ul className="mb-1 ml-6 space-y-0.5 border-l border-border pl-2">
                  {t.columns.map((c) => (
                    <li key={c.name} className="flex items-center gap-2 py-0.5 text-xs" title={c.reason || undefined}>
                      <span className={`font-mono ${c.governance === "block" ? "text-muted line-through" : ""}`}>{c.name}</span>
                      <span className="text-muted">{c.type.toLowerCase()}</span>
                      <span className="ml-auto">
                        <GovPill action={c.governance} compact />
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
