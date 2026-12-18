"use client";
import { useMemo, useState } from "react";
import type { Profile, ProfileColumn, Quality } from "@/lib/api-types";
import { fmtNumber } from "@/lib/format";
import { GovPill } from "../ui/Pill";

export function QualityScore({ quality, before }: { quality: Quality; before?: number }) {
  const s = quality.score;
  const color = s >= 85 ? "var(--success)" : s >= 65 ? "var(--warning)" : "var(--danger)";
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <div className="card flex flex-wrap items-center gap-4 p-4">
      <svg width="88" height="88" viewBox="0 0 88 88" role="img" aria-label={`Data quality score ${s} out of 100`}>
        <circle cx="44" cy="44" r={r} fill="none" stroke="var(--surface-2)" strokeWidth="8" />
        <circle cx="44" cy="44" r={r} fill="none" stroke={color} strokeWidth="8" strokeDasharray={`${(s / 100) * c} ${c}`} strokeLinecap="round" transform="rotate(-90 44 44)" />
        <text x="44" y="50" textAnchor="middle" fontSize="20" fontWeight="600" fill="var(--text)">
          {s}
        </text>
      </svg>
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          Data Quality Score{" "}
          {before != null && before !== s && (
            <span className="text-success">
              ({before} → {s})
            </span>
          )}
        </p>
        <ul className="mt-1 space-y-0.5 text-sm text-muted">
          {quality.reasons.slice(0, 3).map((r, i) => (
            <li key={i}>
              −{r.penalty} · {r.text}
            </li>
          ))}
          {!quality.reasons.length && <li>No issues found.</li>}
        </ul>
      </div>
    </div>
  );
}

function Spark({ values }: { values: number[] }) {
  if (!values.length) return null;
  const max = Math.max(...values, 1);
  return (
    <svg width="72" height="20" aria-hidden>
      {values.map((v, i) => (
        <rect key={i} x={i * 6} y={20 - (v / max) * 20} width="5" height={(v / max) * 20} fill="var(--primary)" opacity="0.8" />
      ))}
    </svg>
  );
}

type SortKey = "name" | "null_pct" | "distinct" | "outliers";

export function ProfileTable({ profile }: { profile: Profile }) {
  const [table, setTable] = useState(profile.tables[0]?.table ?? "");
  const [sort, setSort] = useState<SortKey>("name");
  const t = profile.tables.find((x) => x.table === table) ?? profile.tables[0];
  const cols = useMemo(() => {
    const arr = [...(t?.columns ?? [])];
    arr.sort((a: ProfileColumn, b: ProfileColumn) => (sort === "name" ? a.name.localeCompare(b.name) : (b[sort] as number) - (a[sort] as number)));
    return arr;
  }, [t, sort]);
  if (!t) return null;
  const th = (k: SortKey, label: string) => (
    <th scope="col" aria-sort={sort === k ? "descending" : "none"} className="px-3 py-2 text-left font-medium">
      <button type="button" onClick={() => setSort(k)} className="hover:text-primary">
        {label}
        {sort === k ? " ↓" : ""}
      </button>
    </th>
  );
  return (
    <div className="card p-3">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <label htmlFor="profile-table" className="text-sm text-muted">
          Table
        </label>
        <select id="profile-table" value={t.table} onChange={(e) => setTable(e.target.value)} className="h-10 rounded-[10px] border border-border bg-surface-2 px-3 text-sm">
          {profile.tables.map((x) => (
            <option key={x.table}>{x.table}</option>
          ))}
        </select>
        <span className="tabular text-sm text-muted">
          {t.row_count.toLocaleString()} rows · {t.column_count} columns · {t.duplicate_rows} duplicate rows
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead className="bg-surface-2">
            <tr>
              {th("name", "Column")}
              <th scope="col" className="px-3 py-2 text-left font-medium">Type</th>
              {th("null_pct", "Nulls")}
              {th("distinct", "Distinct")}
              <th scope="col" className="px-3 py-2 text-left font-medium">Min / max / mean</th>
              {th("outliers", "Outliers")}
              <th scope="col" className="px-3 py-2 text-left font-medium">Distribution / top values</th>
              <th scope="col" className="px-3 py-2 text-left font-medium">Issues</th>
            </tr>
          </thead>
          <tbody>
            {cols.map((c) => (
              <tr key={c.name} className="border-t border-border align-top">
                <th scope="row" className="px-3 py-2 text-left font-mono text-xs font-normal">
                  {c.name} <GovPill action={c.governance} compact />
                </th>
                <td className="px-3 py-2 text-xs text-muted">{c.type.toLowerCase()}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.null_pct}%</td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.distinct.toLocaleString()}</td>
                <td className="tabular px-3 py-2 font-mono text-xs">
                  {c.governance !== "allow" ? <span className="text-muted">hidden</span> : c.min != null ? `${fmtNumber(c.min)} / ${fmtNumber(c.max)}${c.mean != null ? ` / ${fmtNumber(c.mean)}` : ""}` : "—"}
                </td>
                <td className="tabular px-3 py-2 font-mono text-xs">{c.outliers}</td>
                <td className="px-3 py-2 text-xs">
                  {c.histogram.length ? (
                    <Spark values={c.histogram} />
                  ) : (
                    <span className="text-muted">
                      {c.top_values
                        .slice(0, 3)
                        .map((v) => `${v.value} (${v.count})`)
                        .join(", ")}
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-xs text-warning">{c.issues.join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
