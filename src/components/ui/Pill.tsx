import type { Governance } from "@/lib/api-types";

/** Governance pills always pair colour with an icon and a word (never colour alone). */
export function GovPill({ action, compact = false }: { action: Governance; compact?: boolean }) {
  if (action === "allow") return null;
  const blocked = action === "block";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${
        blocked ? "border-danger/50 text-danger" : "border-warning/50 text-warning"
      }`}
    >
      <span aria-hidden>{blocked ? "🔒" : "◐"}</span>
      {!compact && (blocked ? "Blocked" : "Masked")}
      {compact && <span className="sr-only">{blocked ? "Blocked" : "Masked"}</span>}
    </span>
  );
}

export function Pill({ children, tone = "muted" }: { children: React.ReactNode; tone?: "muted" | "success" | "warning" | "danger" | "accent" }) {
  const t = {
    muted: "border-border text-muted",
    success: "border-success/50 text-success",
    warning: "border-warning/50 text-warning",
    danger: "border-danger/50 text-danger",
    accent: "border-accent/50 text-accent",
  }[tone];
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}
