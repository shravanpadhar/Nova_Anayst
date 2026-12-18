import { describe, expect, it } from "vitest";
import { initialRun, runReducer } from "./useAskRun";

describe("runReducer", () => {
  it("builds the run state from a stream of events", () => {
    let s = runReducer(initialRun, { type: "start", question: "q" });
    s = runReducer(s, { type: "event", e: { event: "run_started", data: { run_id: "r1", question: "q", cached: false } } });
    s = runReducer(s, { type: "event", e: { event: "plan", data: { steps: [{ id: "s1", goal: "g", tool_hint: "run_sql" }] } } });
    s = runReducer(s, { type: "event", e: { event: "tool_call", data: { seq: 1, step_id: "s1", tool: "run_sql", args: {}, sql: "SELECT 1" } } });
    s = runReducer(s, {
      type: "event",
      e: { event: "tool_result", data: { seq: 1, step_id: "s1", tool: "run_sql", ok: true, row_count: 1, columns: ["x"], preview: [{ x: 1 }], ms: 3 } },
    });
    s = runReducer(s, { type: "event", e: { event: "done", data: { status: "done", run_id: "r1" } } });
    expect(s.status).toBe("done");
    expect(s.runId).toBe("r1");
    expect(s.steps[0].result?.row_count).toBe(1);
    expect(s.plan).toHaveLength(1);
  });

  it("does not duplicate charts", () => {
    const spec = { id: "c1", type: "bar" as const, title: "t", x: "a", y: ["b"], data: [] };
    let s = runReducer(initialRun, { type: "event", e: { event: "chart", data: { spec } } });
    s = runReducer(s, { type: "event", e: { event: "chart", data: { spec } } });
    expect(s.charts).toHaveLength(1);
  });
});
