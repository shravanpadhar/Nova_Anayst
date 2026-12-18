"use client";
import { useState } from "react";

export function SqlBlock({ sql, highlight = false }: { sql: string; highlight?: boolean }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className={`relative rounded-[10px] bg-surface-2 ${highlight ? "highlight-step" : ""}`}>
      <pre className="max-h-64 overflow-auto p-3 pr-16 font-mono text-xs leading-relaxed whitespace-pre-wrap break-words">
        <code>{sql}</code>
      </pre>
      <button
        type="button"
        className="no-print absolute right-2 top-2 rounded-md border border-border bg-surface px-2 py-1 text-xs text-muted hover:text-text"
        onClick={async () => {
          await navigator.clipboard?.writeText(sql);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}
