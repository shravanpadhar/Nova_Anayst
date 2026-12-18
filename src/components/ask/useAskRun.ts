"use client";
import { useCallback, useReducer, useRef } from "react";
import { ApiError } from "@/lib/api";
import type { AgentEvent, ChartSpec, CriticEvent, ErrorEvent, PlanStep, Report, ToolCallEvent, ToolResultEvent, UsageEvent } from "@/lib/api-types";
import { streamAsk } from "@/lib/sse";

export interface StepState {
  seq: number;
  call: ToolCallEvent;
  result?: ToolResultEvent;
}

export interface RunState {
  status: "idle" | "running" | "done" | "failed";
  question: string;
  runId?: string;
  cached?: boolean;
  plan: PlanStep[];
  intent?: string;
  assumptions: string[];
  steps: StepState[];
  node?: string;
  critic?: CriticEvent;
  charts: ChartSpec[];
  report?: Report;
  usage?: UsageEvent;
  error?: ErrorEvent & { requestId?: string };
  notes: string[];
  lastProvider?: string;
}

export const initialRun: RunState = { status: "idle", question: "", plan: [], assumptions: [], steps: [], charts: [], notes: [] };

type Action = { type: "start"; question: string } | { type: "event"; e: AgentEvent } | { type: "fail"; error: RunState["error"] };

export function runReducer(s: RunState, a: Action): RunState {
  if (a.type === "start") return { ...initialRun, status: "running", question: a.question };
  if (a.type === "fail") return { ...s, status: "failed", error: a.error };
  const { event, data } = a.e;
  switch (event) {
    case "run_started":
      return { ...s, runId: data.run_id, cached: data.cached };
    case "plan":
      return { ...s, plan: data.steps, intent: data.intent ?? s.intent, assumptions: data.assumptions ?? s.assumptions };
    case "step_started":
      return { ...s, node: data.node };
    case "status":
      return {
        ...s,
        lastProvider: data.provider ? `${data.provider}:${data.model ?? ""}` : s.lastProvider,
        notes: data.message ? [...s.notes, data.message] : s.notes,
      };
    case "tool_call":
      return { ...s, node: "executor", steps: [...s.steps, { seq: data.seq, call: data }] };
    case "tool_result":
      return { ...s, steps: s.steps.map((st) => (st.seq === data.seq ? { ...st, result: data } : st)) };
    case "critic":
      return { ...s, critic: data };
    case "chart":
      return s.charts.some((c) => c.id === data.spec.id) ? s : { ...s, charts: [...s.charts, data.spec] };
    case "report":
      return { ...s, report: data.report, node: "reporter" };
    case "usage":
      return { ...s, usage: data, lastProvider: data.providers?.[data.providers.length - 1] ?? s.lastProvider };
    case "error":
      return { ...s, error: data };
    case "done":
      return { ...s, status: data.status === "done" ? "done" : "failed", runId: data.run_id || s.runId, node: undefined };
    default:
      return s;
  }
}

export function useAskRun(datasetId: string | null) {
  const [state, dispatch] = useReducer(runReducer, initialRun);
  const abort = useRef<AbortController | null>(null);

  const ask = useCallback(
    async (question: string, opts: { noCache?: boolean } = {}) => {
      if (!datasetId || !question.trim()) return;
      abort.current?.abort();
      const ctrl = new AbortController();
      abort.current = ctrl;
      dispatch({ type: "start", question: question.trim() });
      try {
        await streamAsk(datasetId, question.trim(), (e) => dispatch({ type: "event", e }), ctrl.signal, opts);
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        const e = err instanceof ApiError ? err : new ApiError("NETWORK", "The connection to the analysis stream was lost.");
        dispatch({ type: "fail", error: { code: e.code, message: e.message, hint: e.hint, requestId: e.requestId } });
      }
    },
    [datasetId],
  );

  const stop = useCallback(() => abort.current?.abort(), []);
  return { state, ask, stop };
}
