import { describe, expect, it } from "vitest";
import { safeCell, toCsv } from "./csv";
import { validateFiles } from "@/components/data/UploadDropzone";

describe("csv export", () => {
  it("guards against formula injection", () => {
    expect(safeCell("=HYPERLINK(1)").startsWith("'")).toBe(true);
    expect(safeCell("@SUM(A1)").startsWith("'")).toBe(true);
  });
  it("quotes commas and quotes", () => {
    expect(toCsv([{ a: 'x,"y"', b: 1 }])).toContain('"x,""y"""');
  });
});

describe("upload validation", () => {
  const f = (name: string, size: number) => new File([new Uint8Array(size)], name);
  it("rejects bad types, too many and too large files", () => {
    expect(validateFiles([f("a.exe", 10)])).toMatch(/only CSV/);
    expect(validateFiles(Array.from({ length: 6 }, (_, i) => f(`${i}.csv`, 1)))).toMatch(/At most/);
    expect(validateFiles([f("a.csv", 2 * 1024 * 1024)], 1)).toMatch(/limit is 1 MB/);
    expect(validateFiles([f("a.csv", 10)])).toBeNull();
  });
});
