"use client";
import { Pill } from "../ui/Pill";
import { StepCard } from "./StepCard";
import type { RunState } from "./useAskRun";

const NODE_LABEL: Record<string, string> = { planner: "Planning…", executor: "Running tools…", critic: "Checking the evidence…", reporter: "Writing the report…" };

export function progressText(s: RunState): string {
  if (s.status !== "running") return "";
  const done = s.steps.filter((x) => x.result).length;
  if (s.node === "executor" || s.steps.length) {
    const cur = s.steps[s.steps.length - 1];
    if (cur && !cur.result) return `Step ${s.steps.length} of ${Math.max(s.plan.length, s.steps.length)}: running ${cur.call.tool.replace("_", " ")}`;
  }
  return NODE_LABEL[s.node ?? "planner"] ?? `${done} steps done`;
}

export function RunTimeline({ state, highlightStep }: { state: RunState; highlightStep?: string | null }) {
  if (state.status === "idle") return null;
  return (
    <section aria-label="How Nova got this answer" className="space-y-3">
      <p aria-live="polite" className="sr-only">
        {progressText(state)}
      </p>
      <div className="card p-3">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold">Plan</span>
          {state.cached && <Pill tone="accent">cached replay</Pill>}
          {state.usage?.mode === "scripted" && <Pill tone="accent">scripted demo</Pill>}
        </div>
        {state.plan.length === 0 ? (
          <p className={`mt-1 text-sm text-muted ${state.status === "running" ? "pulse" : ""}`}>{state.status === "running" ? "Planning…" : "No plan."}</p>
        ) : (
          <ol className="mt-2 space-y-1 text-sm">
            {state.plan.map((p) => (
              <li key={p.id} className="flex gap-2">
                <span className="font-mono text-xs text-muted">{p.id}</span>
                <span>{p.goal}</span>
              </li>
            ))}
          </ol>
        )}
        {state.assumptions.length > 0 && <p className="mt-2 text-xs text-muted">Assumptions: {state.assumptions.join("; ")}</p>}
      </div>
      <ol className="space-y-2">
        {state.steps.map((s) => (
          <StepCard key={s.seq} step={s} highlighted={highlightStep === s.call.step_id} />
        ))}
      </ol>
      {state.critic && (
        <div className="card animate-in p-3">
          <span className="text-sm font-semibold">Critic</span>{" "}
          {state.critic.verdict === "sufficient" ? <Pill tone="success">✓ evidence sufficient</Pill> : <Pill tone="warning">gap found</Pill>}
          {state.critic.gaps.length > 0 && <p className="mt-1 text-sm text-muted">{state.critic.gaps.join(" · ")}</p>}
        </div>
      )}
      {state.status === "running" && <p className="pulse px-1 text-sm text-muted">{progressText(state)}</p>}
      {state.notes.map((n, i) => (
        <p key={i} className="px-1 text-xs text-warning">
          {n}
        </p>
      ))}
    </section>
  );
}
