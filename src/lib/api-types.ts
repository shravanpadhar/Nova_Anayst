// Types mirroring the FastAPI responses and SSE events (backend/agent/events.py).
// Run `npm run gen:api-types` with the backend up to regenerate the full OpenAPI types into api-types.generated.ts.

export type Governance = "allow" | "mask" | "block";

export interface ColumnInfo {
  name: string;
  type: string;
  governance: Governance;
  reason?: string;
}
export interface TableInfo {
  name: string;
  row_count: number | null;
  columns: ColumnInfo[];
}
export interface Dataset {
  id: string;
  name: string;
  source: "demo" | "upload";
  status: "processing" | "ready" | "failed" | "expired";
  expires_at?: string | null;
  created_at?: string | null;
  synthetic?: boolean;
  suggested_questions: string[];
  tables: TableInfo[];
  policy_version?: number;
}

export interface PlanStep {
  id: string;
  goal: string;
  tool_hint: string;
}
export interface KeyNumber {
  label: string;
  value: string;
  raw: number | null;
  unit: string;
  source_step: string;
  verified: boolean;
  matched_step?: string;
}
export interface Report {
  headline: string;
  answer_markdown: string;
  key_numbers: KeyNumber[];
  method: string[];
  assumptions: string[];
  caveats: string[];
  governance_notes: string[];
  follow_up_questions: string[];
  provenance?: { verified: number; total: number; unverified_inline: string[] };
}
export type ChartType = "bar" | "line" | "area" | "scatter" | "pie" | "donut" | "histogram" | "table" | "kpi";
export interface ChartSpec {
  id: string;
  type: ChartType;
  title: string;
  x: string | null;
  y: string[];
  series?: string | null;
  data: Record<string, unknown>[];
  unit?: string | null;
  source_step?: string | null;
  sql?: string | null;
  aria_label?: string;
}

export interface ToolCallEvent {
  seq: number;
  step_id: string;
  tool: string;
  args: Record<string, unknown>;
  sql?: string | null;
  thought?: string;
}
export interface ToolResultEvent {
  seq: number;
  step_id: string;
  tool: string;
  ok: boolean;
  row_count: number;
  columns: string[];
  preview: Record<string, unknown>[];
  ms: number;
  policy_hit?: string | null;
  error?: string | null;
  error_code?: string | null;
  sql?: string | null;
  result?: unknown;
}
export interface CriticEvent {
  verdict: "sufficient" | "gap";
  gaps: string[];
}
export interface UsageEvent {
  llm_calls: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  providers: string[];
  cached?: boolean;
  mode?: "live" | "scripted" | "cached";
  latency_ms?: number;
}
export interface ErrorEvent {
  code: string;
  message: string;
  hint?: string;
}

export type AgentEvent =
  | { event: "run_started"; data: { run_id: string; question: string; cached: boolean } }
  | { event: "plan"; data: { steps: PlanStep[]; intent?: string; assumptions?: string[]; needs_chart?: boolean; revised?: boolean } }
  | { event: "step_started"; data: { seq: number; node: string } }
  | { event: "tool_call"; data: ToolCallEvent }
  | { event: "tool_result"; data: ToolResultEvent }
  | { event: "critic"; data: CriticEvent }
  | { event: "chart"; data: { spec: ChartSpec } }
  | { event: "report"; data: { report: Report } }
  | { event: "usage"; data: UsageEvent }
  | { event: "status"; data: { node: string; provider?: string; model?: string; message?: string } }
  | { event: "error"; data: ErrorEvent }
  | { event: "done"; data: { status: string; run_id: string } };

export interface RunStep {
  seq: number;
  step_id: string;
  tool: string;
  thought?: string;
  sql?: string | null;
  row_count: number;
  columns?: string[];
  preview?: Record<string, unknown>[];
  policy_hit?: string | null;
  error?: string | null;
  ms?: number;
}

export interface ProfileColumn {
  name: string;
  type: string;
  governance: Governance;
  null_count: number;
  null_pct: number;
  distinct: number;
  min: unknown;
  max: unknown;
  mean: number | null;
  top_values: { value: string; count: number }[];
  outliers: number;
  histogram: number[];
  issues: string[];
}
export interface ProfileTable {
  table: string;
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  columns: ProfileColumn[];
}
export interface Quality {
  score: number;
  reasons: { penalty: number; text: string }[];
}
export interface Profile {
  tables: ProfileTable[];
  quality: Quality;
}

export interface CleaningStep {
  id: string;
  op: string;
  table: string;
  column?: string | null;
  params: Record<string, unknown>;
  reason: string;
  priority: number;
  pandas_code: string;
  preview: { columns: string[]; before: string[][]; after: string[][]; affected_rows: number };
}

export interface PolicyColumn {
  table: string;
  column: string;
  type: string;
  action: Governance;
  reason: string;
  pii_type: string | null;
  rule: string | null;
  source: string | null;
}

export interface Metric {
  sql: string;
  description: string;
  unit: string;
  governed: boolean;
}
export interface Semantic {
  tables: Record<string, string>;
  metrics: Record<string, Metric>;
}

export interface DashboardTile {
  id: string;
  title: string;
  type: ChartType;
  sql: string;
  chart_spec: ChartSpec;
}
export interface LayoutItem {
  i: string;
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface Dashboard {
  id: string;
  dataset_id: string;
  title: string;
  tiles: DashboardTile[];
  layout: LayoutItem[];
  source?: string;
}

export interface ModelStatus {
  providers: { name: string; label: string; configured: boolean; models: string[]; cooling_down: string[]; last_error: unknown }[];
  byok: boolean;
  keyless_demo: boolean;
  quota: { questions_left: number; questions_limit: number; reset_at: string };
}

export interface EvalSummary {
  provider: string;
  model: string;
  questions: number;
  accuracy: number | null;
  governance_pass_rate: number | null;
  avg_latency_ms: number | null;
  avg_llm_calls: number | null;
  avg_tokens: number | null;
  errors: number;
}
export interface EvalsLatest {
  available: boolean;
  generated_at?: string;
  golden_source?: string;
  fake?: boolean;
  summary?: EvalSummary[];
  results?: { provider: string; id: string; question: string; kind: string; correct: boolean; latency_ms: number; headline: string; error: string | null }[];
}
