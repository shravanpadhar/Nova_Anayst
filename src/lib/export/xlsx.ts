import type { Report } from "../api-types";
import { safeCell } from "./csv";

export interface Sheet {
  name: string;
  rows: Record<string, unknown>[];
}

/** Multi-sheet Excel workbook in the browser (exceljs, lazy-loaded). */
export async function buildWorkbook(sheets: Sheet[], report?: Report | null, question?: string): Promise<Blob> {
  const ExcelJS = (await import("exceljs")).default;
  const wb = new ExcelJS.Workbook();
  wb.creator = "Nova Analyst";
  if (report) {
    const ws = wb.addWorksheet("Report");
    ws.columns = [{ width: 34 }, { width: 70 }];
    ws.addRow(["Question", question ?? ""]);
    ws.addRow(["Answer", report.headline]);
    ws.addRow([]);
    ws.addRow(["Key number", "Value", "Source step", "Verified"]).font = { bold: true };
    for (const k of report.key_numbers) ws.addRow([k.label, k.value, k.source_step, k.verified ? "yes" : "NO"]);
    ws.addRow([]);
    for (const n of report.governance_notes) ws.addRow(["Governance", n]);
    for (const c of report.caveats) ws.addRow(["Caveat", c]);
  }
  const used = new Set<string>();
  for (const s of sheets) {
    let name = s.name.replace(/[\\/?*[\]:]/g, "_").slice(0, 28) || "Sheet";
    while (used.has(name)) name = `${name.slice(0, 25)}_${used.size}`;
    used.add(name);
    const ws = wb.addWorksheet(name);
    const cols = s.rows[0] ? Object.keys(s.rows[0]) : [];
    ws.columns = cols.map((c) => ({ header: c, key: c, width: Math.min(40, Math.max(10, c.length + 2)) }));
    ws.getRow(1).font = { bold: true };
    for (const r of s.rows) {
      const row: Record<string, unknown> = {};
      for (const c of cols) row[c] = typeof r[c] === "number" ? r[c] : safeCell(r[c]);
      ws.addRow(row);
    }
  }
  const buf = await wb.xlsx.writeBuffer();
  return new Blob([buf], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}
