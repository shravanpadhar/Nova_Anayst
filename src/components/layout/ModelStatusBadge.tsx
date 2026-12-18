"use client";
import { useEffect, useRef, useState } from "react";
import { get } from "@/lib/api";
import type { ModelStatus } from "@/lib/api-types";
import { providerLabel } from "@/lib/format";

/** Header badge: which provider answered last, keyless/BYOK mode, today's quota. */
export function ModelStatusBadge({ lastProvider, refreshKey = 0 }: { lastProvider?: string; refreshKey?: number }) {
  const [status, setStatus] = useState<ModelStatus | null>(null);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    get<ModelStatus>("/models/status").then(setStatus).catch(() => setStatus(null));
  }, [refreshKey]);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);
  const quotaOut = status && status.quota.questions_left <= 0;
  const configured = status?.providers.filter((p) => p.configured) ?? [];
  let label = "Checking AI…";
  let tone = "bg-muted";
  if (status) {
    if (quotaOut) {
      label = "Quota reached";
      tone = "bg-warning";
    } else if (lastProvider) {
      label = providerLabel(lastProvider).split(" · ")[0] + (lastProvider.startsWith("groq") || lastProvider.startsWith("openrouter") ? " (fallback)" : "");
      tone = lastProvider.startsWith("scripted") ? "bg-accent" : "bg-success";
    } else if (status.byok) {
      label = "Your Gemini key";
      tone = "bg-success";
    } else if (status.keyless_demo) {
      label = "Keyless demo";
      tone = "bg-accent";
    } else {
      label = configured[0]?.label ?? "AI ready";
      tone = "bg-success";
    }
  }
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="inline-flex h-9 items-center gap-2 rounded-full border border-border px-3 text-xs font-medium hover:border-primary"
      >
        <span aria-hidden className={`h-2 w-2 rounded-full ${tone}`} />
        {label}
      </button>
      {open && status && (
        <div className="card animate-in absolute right-0 z-40 mt-2 w-72 p-3 text-sm" role="dialog" aria-label="AI provider status">
          <p className="font-semibold">AI providers</p>
          <ul className="mt-2 space-y-1">
            {status.providers.map((p) => (
              <li key={p.name} className="flex items-center justify-between gap-2">
                <span>{p.label}</span>
                <span className={p.configured ? (p.cooling_down.length ? "text-warning" : "text-success") : "text-muted"}>
                  {p.configured ? (p.cooling_down.length ? "cooling down" : "ready") : "not configured"}
                </span>
              </li>
            ))}
            <li className="flex items-center justify-between gap-2">
              <span>Your own key</span>
              <span className={status.byok ? "text-success" : "text-muted"}>{status.byok ? "in use" : "not set"}</span>
            </li>
          </ul>
          <p className="mt-3 text-muted">
            Questions left today: <span className="tabular font-semibold text-text">{status.quota.questions_left}</span> / {status.quota.questions_limit}
          </p>
          {status.keyless_demo && (
            <p className="mt-2 text-xs text-muted">No AI keys on this server: the 6 suggested demo questions run a scripted analysis on live data.</p>
          )}
          <a href="/settings" className="mt-2 inline-block text-primary underline-offset-2 hover:underline">
            Add your own free Gemini key →
          </a>
        </div>
      )}
    </div>
  );
}
