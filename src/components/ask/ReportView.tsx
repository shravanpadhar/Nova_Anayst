"use client";
import ReactMarkdown from "react-markdown";
import { useState } from "react";
import type { ChartSpec, Report } from "@/lib/api-types";
import { stripMarkdown } from "@/lib/format";
import { canSpeak, speak, stopSpeaking } from "@/lib/voice";
import { ChartCard } from "../charts/ChartCard";
import { ProvenanceChip, VerifiedBadge } from "./ProvenanceChip";

function Callout({ title, items, tone }: { title: string; items: string[]; tone: "muted" | "warning" | "danger" }) {
  if (!items?.length) return null;
  const border = tone === "danger" ? "border-l-danger" : tone === "warning" ? "border-l-warning" : "border-l-border";
  return (
    <div className={`rounded-[10px] border border-border border-l-4 ${border} bg-surface-2/40 p-3`}>
      <p className="text-sm font-semibold">
        {tone === "danger" && <span aria-hidden>🔒 </span>}
        {title}
      </p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-muted">
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </div>
  );
}

export function ReportView({
  report,
  charts,
  onShowStep,
  onFollowUp,
  onAddToDashboard,
  actions,
}: {
  report: Report;
  charts: ChartSpec[];
  onShowStep: (stepId: string) => void;
  onFollowUp?: (q: string) => void;
  onAddToDashboard?: (spec: ChartSpec) => void;
  actions?: React.ReactNode;
}) {
  const [speaking, setSpeaking] = useState(false);
  const prov = report.provenance;
  return (
    <article className="animate-in space-y-4" aria-label="Report">
      <div className="card space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          {prov && <VerifiedBadge verified={prov.verified} total={prov.total} />}
          <div className="no-print ml-auto flex items-center gap-2">
            {canSpeak() && (
              <button
                type="button"
                className="inline-flex h-9 items-center rounded-[10px] border border-border px-3 text-xs hover:border-primary"
                aria-pressed={speaking}
                onClick={() => {
                  if (speaking) {
                    stopSpeaking();
                    setSpeaking(false);
                  } else {
                    setSpeaking(true);
                    speak(`${report.headline}. ${stripMarkdown(report.answer_markdown)}`, () => setSpeaking(false));
                  }
                }}
              >
                {speaking ? "■ Stop" : "▶ Read aloud"}
              </button>
            )}
            {actions}
          </div>
        </div>
        <h2 className="text-xl font-semibold leading-snug md:text-2xl">{report.headline}</h2>
        {report.key_numbers.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {report.key_numbers.map((k, i) => (
              <ProvenanceChip key={i} kn={k} onShow={onShowStep} />
            ))}
          </div>
        )}
        <div className="prose-nova text-[15px]">
          <ReactMarkdown>{report.answer_markdown}</ReactMarkdown>
        </div>
        {prov && prov.unverified_inline.length > 0 && (
          <p className="text-xs text-warning">⚠ Numbers in the text not found in any query result: {prov.unverified_inline.join(", ")}</p>
        )}
      </div>
      {charts.map((c) => (
        <ChartCard key={c.id} spec={c} onAddToDashboard={onAddToDashboard} />
      ))}
      <div className="grid gap-3 md:grid-cols-2">
        <Callout title="Governance" items={report.governance_notes} tone="danger" />
        <Callout title="Caveats" items={report.caveats} tone="warning" />
        <Callout title="Assumptions" items={report.assumptions} tone="muted" />
        <Callout title="Method" items={report.method} tone="muted" />
      </div>
      {onFollowUp && report.follow_up_questions.length > 0 && (
        <div className="no-print">
          <p className="mb-2 text-sm text-muted">Follow-up questions</p>
          <div className="flex flex-wrap gap-2">
            {report.follow_up_questions.map((q) => (
              <button key={q} type="button" onClick={() => onFollowUp(q)} className="min-h-11 rounded-full border border-border px-3 py-2 text-sm hover:border-primary">
                {q}
              </button>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}
