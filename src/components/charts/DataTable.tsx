import { fmtNumber } from "@/lib/format";

export function DataTable({ rows, columns, max = 50, caption }: { rows: Record<string, unknown>[]; columns?: string[]; max?: number; caption?: string }) {
  const cols = columns ?? (rows[0] ? Object.keys(rows[0]) : []);
  if (!rows.length) return <p className="p-3 text-sm text-muted">No rows.</p>;
  return (
    <div className="max-h-80 overflow-auto rounded-[10px] border border-border">
      <table className="w-full border-collapse text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="sticky top-0 bg-surface-2">
          <tr>
            {cols.map((c, i) => (
              <th key={c} scope="col" className={`px-3 py-2 text-left font-medium ${i === 0 ? "sticky left-0 bg-surface-2" : ""}`}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, max).map((r, ri) => (
            <tr key={ri} className="border-t border-border">
              {cols.map((c, i) => (
                <td key={c} className={`tabular whitespace-nowrap px-3 py-1.5 font-mono text-xs ${i === 0 ? "sticky left-0 bg-surface" : ""}`}>
                  {fmtNumber(r[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > max && <p className="p-2 text-xs text-muted">Showing {max} of {rows.length} rows.</p>}
    </div>
  );
}
