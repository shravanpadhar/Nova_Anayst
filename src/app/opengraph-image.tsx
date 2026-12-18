import { ImageResponse } from "next/og";

export const alt = "Nova Analyst — the governed AI data analyst";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OG() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center", padding: 80, background: "linear-gradient(135deg, #0B1020 0%, #1A2347 100%)", color: "#E8EBF7" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 20, fontSize: 40, fontWeight: 600 }}>
          <div style={{ width: 64, height: 64, borderRadius: 18, background: "linear-gradient(135deg, #7C5CFF, #22D3EE)" }} />
          Nova Analyst
        </div>
        <div style={{ fontSize: 68, fontWeight: 700, marginTop: 40, lineHeight: 1.1 }}>Ask your data anything.</div>
        <div style={{ fontSize: 44, color: "#A3ACCF", marginTop: 16 }}>Every number traced, every rule enforced.</div>
      </div>
    ),
    size,
  );
}
