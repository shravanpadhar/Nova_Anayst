import Link from "next/link";
import { ArchitectureDiagram } from "@/components/ArchitectureDiagram";
import { EvalStrip } from "@/components/EvalStrip";
import { TopBar } from "@/components/layout/TopBar";

const DEMO_Q = "What is the average review score by payment type?";

const FEATURES = [
  { icon: "🧭", title: "Agent with a visible trace", body: "Plans an investigation, runs one governed tool call at a time, critiques its own evidence and writes a report — every step streamed live." },
  { icon: "🔗", title: "Every number traced", body: "Key numbers are chips that jump to the exact SQL and result cell that produced them. A code check flags anything it can't verify." },
  { icon: "🔒", title: "Governance enforced in code", body: "PII auto-detected, blocked columns rejected by an SQL parser (even via SELECT *), masked columns redacted, file and network access off." },
  { icon: "🧹", title: "Profile & explained cleaning", body: "Data Quality Score with reasons, suggested fixes with before/after previews and the equivalent pandas code." },
  { icon: "📊", title: "One-click dashboards", body: "6-8 KPI and chart tiles from governed queries. Drag, resize, retitle, and share a read-only snapshot link." },
  { icon: "📦", title: "Exports for every tool", body: "CSV, Excel, Markdown, PDF, a Jupyter notebook that reproduces the run, and a BI pack for Power BI / Tableau." },
];

const STEPS = [
  { n: "1", t: "Ask", d: "Type or speak a question about the demo or your own CSV." },
  { n: "2", t: "Plan & query", d: "The agent writes governed DuckDB SQL and statistics tool calls." },
  { n: "3", t: "Check", d: "A critic checks coverage; a code check verifies every number." },
  { n: "4", t: "Report", d: "Answer, charts, provenance, caveats — export or share it." },
];

export default function Landing() {
  return (
    <div className="min-h-dvh">
      <TopBar />
      <main id="main">
        <section className="mx-auto max-w-6xl px-4 pb-12 pt-14 md:pt-20">
          <p className="mb-3 inline-flex rounded-full border border-border px-3 py-1 text-xs text-muted">The governed AI data analyst · free & open source</p>
          <h1 className="max-w-4xl text-4xl font-semibold leading-tight tracking-tight md:text-6xl">
            Ask your data anything.{" "}
            <span className="bg-gradient-to-r from-primary to-accent bg-clip-text text-transparent">Every number traced, every rule enforced.</span>
          </h1>
          <p className="mt-5 max-w-2xl text-lg text-muted">
            Upload a spreadsheet (or use the built-in Olist e-commerce demo) and ask in plain English or by voice. Nova plans, runs governed SQL, checks its own work and shows you exactly how each number was computed.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href={`/app?ds=demo&q=${encodeURIComponent(DEMO_Q)}`} className="inline-flex h-12 items-center rounded-[10px] bg-primary px-6 font-medium text-primary-fg hover:opacity-90">
              Try the demo →
            </Link>
            <Link href="/about" className="inline-flex h-12 items-center rounded-[10px] border border-border px-6 font-medium hover:border-primary">
              How it works
            </Link>
            <a href="https://github.com/shravanpadhar/Nova_Anayst" className="inline-flex h-12 items-center rounded-[10px] px-4 text-muted hover:text-text" rel="noopener">
              GitHub ↗
            </a>
          </div>
          <div className="card mt-12 overflow-hidden p-4 md:p-6" role="group" aria-label="Example report preview">
            <div className="grid gap-4 md:grid-cols-[1fr_1.3fr]">
              <ol className="space-y-2 text-sm">
                {[
                  ["s1", "Run SQL", "payments ⋈ reviews → avg score by payment type", "4 rows · 38 ms"],
                  ["s2", "Make chart", "bar: avg_review_score by payment_type", "chart ready"],
                  ["✓", "Critic", "evidence sufficient", ""],
                ].map(([id, tool, what, meta]) => (
                  <li key={id} className="rounded-[10px] border border-border p-3">
                    <span className="mr-2 rounded bg-surface-2 px-1.5 font-mono text-xs">{id}</span>
                    <span className="font-semibold">{tool}</span>
                    <p className="text-muted">{what}</p>
                    {meta && <p className="text-xs text-muted">{meta}</p>}
                  </li>
                ))}
              </ol>
              <div>
                <span className="rounded-full border border-success/60 px-2.5 py-1 text-xs font-semibold text-success">✓ 3/3 numbers verified</span>
                <p className="mt-3 text-xl font-semibold">Voucher orders have the highest average review score; debit cards the lowest.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {["Avg score — voucher", "Avg score — debit_card", "Reviews — voucher"].map((l) => (
                    <span key={l} className="rounded-[10px] border border-border px-3 py-2 text-xs">
                      <span className="block text-muted">{l}</span>
                      <span className="text-success">✓ s1 · show query</span>
                    </span>
                  ))}
                </div>
                <p className="mt-3 text-sm text-muted">🔒 Review comment text is masked and never sent to the AI.</p>
              </div>
            </div>
          </div>
        </section>

        <section aria-labelledby="features" className="mx-auto max-w-6xl px-4 py-12">
          <h2 id="features" className="text-2xl font-semibold">
            What makes it different
          </h2>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div key={f.title} className="card p-5">
                <p className="text-2xl" aria-hidden>
                  {f.icon}
                </p>
                <h3 className="mt-2 font-semibold">{f.title}</h3>
                <p className="mt-1 text-sm text-muted">{f.body}</p>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="how" className="mx-auto max-w-6xl px-4 py-12">
          <h2 id="how" className="text-2xl font-semibold">
            How it works
          </h2>
          <ol className="mt-6 grid gap-4 md:grid-cols-4">
            {STEPS.map((s) => (
              <li key={s.n} className="card p-5">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary font-semibold text-primary-fg">{s.n}</span>
                <h3 className="mt-3 font-semibold">{s.t}</h3>
                <p className="mt-1 text-sm text-muted">{s.d}</p>
              </li>
            ))}
          </ol>
          <div className="card mt-6 p-4">
            <ArchitectureDiagram compact />
          </div>
        </section>

        <section aria-labelledby="evals" className="mx-auto max-w-6xl px-4 py-12">
          <h2 id="evals" className="mb-4 text-2xl font-semibold">
            Measured, not vibes
          </h2>
          <EvalStrip />
        </section>

        <footer className="mx-auto max-w-6xl border-t border-border px-4 py-8 text-sm text-muted">
          <p>
            Privacy: uploads are deleted after 24 hours; masked and blocked columns are never sent to the AI. Free AI providers may use prompts to improve their models — don&apos;t upload confidential data.
          </p>
          <p className="mt-2">
            Demo data: Olist Brazilian E-Commerce dataset (CC BY-NC-SA 4.0). Built by Shravan ·{" "}
            <a className="text-primary underline underline-offset-2" href="https://github.com/shravanpadhar/Nova_Anayst" rel="noopener">
              GitHub
            </a>{" "}
            ·{" "}
            <a className="text-primary underline underline-offset-2" href="https://www.linkedin.com/" rel="noopener">
              LinkedIn
            </a>
          </p>
        </footer>
      </main>
    </div>
  );
}
