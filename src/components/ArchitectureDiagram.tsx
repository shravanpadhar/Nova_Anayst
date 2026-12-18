/** Pre-rendered architecture diagram (Section 5.1), as accessible inline SVG. */
export function ArchitectureDiagram({ compact = false }: { compact?: boolean }) {
  const box = (x: number, y: number, w: number, h: number, title: string, sub: string, tone = "var(--primary)") => (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={12} fill="var(--surface)" stroke={tone} strokeWidth={1.5} />
      <text x={x + w / 2} y={y + h / 2 - 4} textAnchor="middle" fontSize={14} fontWeight={600} fill="var(--text)">
        {title}
      </text>
      <text x={x + w / 2} y={y + h / 2 + 14} textAnchor="middle" fontSize={11} fill="var(--muted)">
        {sub}
      </text>
    </g>
  );
  const arrow = (x1: number, y1: number, x2: number, y2: number, dashed = false) => (
    <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--muted)" strokeWidth={1.5} markerEnd="url(#arr)" strokeDasharray={dashed ? "5 4" : undefined} />
  );
  return (
    <svg viewBox="0 0 960 360" className="h-auto w-full" role="img" aria-label="Architecture: browser UI calls a FastAPI function on Vercel, which runs the LangGraph agent, the LLM gateway with Gemini, Groq and OpenRouter fallback, the governance layer and DuckDB, and stores metadata in Neon Postgres and uploads in Vercel Blob.">
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--muted)" />
        </marker>
      </defs>
      {box(10, 140, 150, 80, "Browser", "Next.js UI · voice · BYOK", "var(--accent)")}
      {box(220, 40, 200, 70, "LangGraph agent", "Planner → Executor → Critic → Reporter")}
      {box(220, 145, 200, 70, "Governance", "sqlglot guard · governed views · PII")}
      {box(220, 250, 200, 70, "DuckDB", "in-memory · locked config")}
      {box(480, 40, 200, 70, "LLM gateway", "fallback · retries · budgets")}
      {box(480, 250, 200, 70, "Provenance check", "every number → its query")}
      {box(740, 10, 200, 50, "Gemini", "primary (free tier)", "var(--success)")}
      {box(740, 70, 200, 50, "Groq", "fallback", "var(--warning)")}
      {box(740, 130, 200, 50, "OpenRouter :free", "last resort", "var(--warning)")}
      {box(740, 210, 200, 50, "Neon Postgres", "runs · audit · dashboards", "var(--muted)")}
      {box(740, 280, 200, 50, "Vercel Blob", "uploads, deleted after 24 h", "var(--muted)")}
      {arrow(160, 180, 218, 80)}
      {arrow(320, 110, 320, 143)}
      {arrow(320, 215, 320, 248)}
      {arrow(420, 75, 478, 75)}
      {arrow(680, 60, 738, 35)}
      {arrow(680, 75, 738, 95, true)}
      {arrow(680, 90, 738, 155, true)}
      {arrow(420, 285, 478, 285)}
      {!compact && arrow(160, 200, 738, 235, true)}
      {!compact && arrow(420, 300, 738, 305, true)}
      <rect x={200} y={20} width={500} height={320} rx={16} fill="none" stroke="var(--border)" strokeDasharray="6 6" />
      <text x={210} y={14} fontSize={11} fill="var(--muted)">
        Vercel (one project, Hobby/free) — FastAPI Python function at /api/py
      </text>
    </svg>
  );
}
