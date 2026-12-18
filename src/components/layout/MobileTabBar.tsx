"use client";

export type MobileTab = "ask" | "data" | "dashboard" | "more";

export function MobileTabBar({ active, onChange }: { active: MobileTab; onChange: (t: MobileTab) => void }) {
  const tabs: { id: MobileTab; label: string; icon: string }[] = [
    { id: "ask", label: "Ask", icon: "✦" },
    { id: "data", label: "Data", icon: "▦" },
    { id: "dashboard", label: "Dashboard", icon: "◫" },
    { id: "more", label: "More", icon: "⋯" },
  ];
  return (
    <nav
      aria-label="Workspace sections"
      className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-border bg-surface md:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          onClick={() => onChange(t.id)}
          aria-current={active === t.id ? "page" : undefined}
          className={`flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs ${active === t.id ? "text-primary" : "text-muted"}`}
        >
          <span aria-hidden className="text-base">
            {t.icon}
          </span>
          {t.label}
        </button>
      ))}
    </nav>
  );
}
