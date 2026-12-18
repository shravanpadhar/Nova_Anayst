export function fmtNumber(v: unknown, digits = 2): string {
  if (typeof v === "number") {
    if (Number.isInteger(v)) return v.toLocaleString("en-US");
    return v.toLocaleString("en-US", { maximumFractionDigits: digits });
  }
  if (v === null || v === undefined) return "—";
  return String(v);
}

export function compact(v: number): string {
  return Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(v);
}

export function providerLabel(tag?: string): string {
  if (!tag) return "—";
  const [p, ...rest] = tag.split(":");
  const model = rest.join(":");
  const names: Record<string, string> = {
    gemini: "Gemini",
    "gemini-byok": "Your Gemini key",
    groq: "Groq",
    openrouter: "OpenRouter",
    scripted: "Scripted demo",
    fake: "Fake",
  };
  return `${names[p] ?? p}${model && p !== "scripted" ? ` · ${model}` : ""}`;
}

export function stripMarkdown(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, "")
    .replace(/[*_`#>]/g, "")
    .replace(/\[(.*?)\]\(.*?\)/g, "$1")
    .replace(/\n{2,}/g, ". ")
    .trim();
}
