import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";
import { ErrorState } from "../ui/States";
import { ProvenanceChip, VerifiedBadge } from "./ProvenanceChip";
import { RunTimeline } from "./RunTimeline";
import { initialRun, type RunState } from "./useAskRun";

const run: RunState = {
  ...initialRun,
  status: "running",
  question: "q",
  plan: [{ id: "s1", goal: "Count orders", tool_hint: "run_sql" }],
  steps: [
    {
      seq: 1,
      call: { seq: 1, step_id: "s1", tool: "run_sql", args: {}, sql: "SELECT customer_unique_id FROM customers", thought: "try ids" },
      result: { seq: 1, step_id: "s1", tool: "run_sql", ok: false, row_count: 0, columns: [], preview: [], ms: 2, policy_hit: "blocked:customers.customer_unique_id", error: "blocked", error_code: "POLICY_VIOLATION" },
    },
  ],
};

describe("RunTimeline", () => {
  it("renders the plan, a policy-violation step and progress", () => {
    render(<RunTimeline state={run} />);
    expect(screen.getByText("Count orders")).toBeInTheDocument();
    expect(screen.getByText(/Policy violation/)).toBeInTheDocument();
    expect(screen.getByText(/blocked:customers.customer_unique_id/)).toBeInTheDocument();
  });

  it("is accessible", async () => {
    const { container } = render(<RunTimeline state={{ ...run, status: "done" }} />);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("ProvenanceChip", () => {
  it("links a verified number to its step", () => {
    const onShow = vi.fn();
    render(<ProvenanceChip kn={{ label: "Orders", value: "1,500", raw: 1500, unit: "count", source_step: "s1", verified: true }} onShow={onShow} />);
    fireEvent.click(screen.getByRole("button"));
    expect(onShow).toHaveBeenCalledWith("s1");
    expect(screen.getByText(/s1 · show query/)).toBeInTheDocument();
  });

  it("marks unverified numbers", () => {
    render(<ProvenanceChip kn={{ label: "Rev", value: "9", raw: 9, unit: "", source_step: "s1", verified: false }} onShow={() => {}} />);
    expect(screen.getByText(/not verified/)).toBeInTheDocument();
  });

  it("shows the verified count", () => {
    render(<VerifiedBadge verified={2} total={3} />);
    expect(screen.getByText(/2\/3 numbers verified/)).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("shows code, hint, request id and retry", async () => {
    const retry = vi.fn();
    const { container } = render(<ErrorState code="SQL_TIMEOUT" message="Too slow" hint="Narrow the date range" requestId="abc123" onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("SQL_TIMEOUT");
    expect(screen.getByText(/abc123/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalled();
    expect(await axe(container)).toHaveNoViolations();
  });
});
