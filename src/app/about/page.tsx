import type { Metadata } from "next";
import { ArchitectureDiagram } from "@/components/ArchitectureDiagram";
import { TopBar } from "@/components/layout/TopBar";

export const metadata: Metadata = { title: "How it works · Nova Analyst" };

const STACK = [
  ["Frontend", "Next.js (App Router) + TypeScript + Tailwind CSS, Apache ECharts, react-grid-layout, exceljs"],
  ["Backend", "Python FastAPI as a Vercel Python Function at /api/py (same origin, no CORS)"],
  ["Agent", "LangGraph state machine: Planner → Executor ⇄ deterministic observe → Critic → Reporter"],
  ["LLM access", "One httpx client against OpenAI-compatible endpoints: Gemini → Groq → OpenRouter :free, with bring-your-own-key"],
  ["SQL engine", "DuckDB in-process, per request, external access disabled and config locked after loading"],
  ["SQL guard", "sqlglot AST checks: read-only, known tables, blocked columns (incl. SELECT *), no file/URL functions, row cap"],
  ["Storage", "Neon Postgres (metadata, runs, audit, dashboards, share links) + Vercel Blob (uploads, 24 h)"],
  ["Evals", "Golden answers computed with SQL on Kaggle, numeric tolerance scoring, governance probes"],
];

export default function About() {
  return (
    <div className="min-h-dvh">
      <TopBar />
      <main id="main" className="mx-auto max-w-5xl space-y-10 px-4 py-10">
        <header>
          <h1 className="text-3xl font-semibold">How Nova Analyst works</h1>
          <p className="mt-2 text-muted">A governed AI data analyst that runs entirely on free tiers — and is honest about its limits.</p>
        </header>
        <section aria-labelledby="arch">
          <h2 id="arch" className="mb-3 text-xl font-semibold">
            Architecture
          </h2>
          <div className="card p-4">
            <ArchitectureDiagram />
          </div>
        </section>
        <section aria-labelledby="loop" className="grid gap-4 md:grid-cols-2">
          <h2 id="loop" className="text-xl font-semibold md:col-span-2">
            The agent loop
          </h2>
          {[
            ["Planner", "Reads a compact schema card (with governance tags) and certified metrics; writes 2-5 steps, each one tool call."],
            ["Executor", "Makes exactly one tool call per turn: governed SQL, a certified metric, trend, forecast, anomalies, correlation, group comparison or a chart."],
            ["Observe (code)", "Deterministic Python summaries replace an LLM 'observer' — ≤ 20 rows go to the model, full rows stay on the server."],
            ["Critic", "Checks coverage, plausibility, governance disclosure and that requested charts exist. A code backstop forces a chart if one was asked for."],
            ["Reporter", "Writes the answer using only numbers from the observations, each citing its step."],
            ["Provenance", "Code (not an LLM) checks every key number against the cited result within 0.5 % — unverified numbers turn amber."],
          ].map(([t, d]) => (
            <div key={t} className="card p-4">
              <h3 className="font-semibold">{t}</h3>
              <p className="mt-1 text-sm text-muted">{d}</p>
            </div>
          ))}
          <p className="text-sm text-muted md:col-span-2">Caps: 6 tool calls, 2 critic loops and 10 LLM calls per question.</p>
        </section>
        <section aria-labelledby="gov">
          <h2 id="gov" className="mb-3 text-xl font-semibold">
            Governance — defence in depth
          </h2>
          <ol className="card list-decimal space-y-2 p-5 pl-10 text-sm">
            <li>The schema card tells the model which columns are blocked or masked (sample values are never sent for them).</li>
            <li>sqlglot parses every query and rejects DDL/DML, multiple statements, file/URL table functions, unknown tables and any reference to a blocked column — including via SELECT * and t.*.</li>
            <li>DuckDB only exposes governed views: masked columns are already [REDACTED], blocked columns don&apos;t exist; raw tables live in a schema the guard forbids.</li>
            <li>After loading, external file/network access is disabled and configuration is locked, so SQL can&apos;t read files or URLs.</li>
            <li>No model output is ever executed as code: tools are a fixed allow-list with validated arguments.</li>
          </ol>
        </section>
        <section aria-labelledby="stack">
          <h2 id="stack" className="mb-3 text-xl font-semibold">
            Tech stack
          </h2>
          <dl className="card divide-y divide-border">
            {STACK.map(([k, v]) => (
              <div key={k} className="grid gap-1 p-3 sm:grid-cols-[160px_1fr]">
                <dt className="font-semibold">{k}</dt>
                <dd className="text-sm text-muted">{v}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section aria-labelledby="limits">
          <h2 id="limits" className="mb-3 text-xl font-semibold">
            Honest limits
          </h2>
          <ul className="card list-disc space-y-1 p-5 pl-10 text-sm text-muted">
            <li>Free AI tiers have small per-minute and per-day limits. Nova falls back between providers, replays cached demo answers, and lets you add your own free Gemini key.</li>
            <li>Free-tier providers may use prompts to improve their models — don&apos;t upload confidential data.</li>
            <li>Uploads are limited to 25 MB per file (≈ 2 M rows) and are deleted after 24 hours.</li>
            <li>Forecasts are simple statistical models (Holt linear trend), clearly labelled as such.</li>
            <li>The BI pack is CSV + data dictionary + metric definitions — native .pbix/.twbx files need paid tools.</li>
          </ul>
        </section>
      </main>
    </div>
  );
}
