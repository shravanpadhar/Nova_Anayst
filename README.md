# Nova Analyst: the governed AI data analyst

**Ask your data anything. Every number traced, every rule enforced.**

Upload a CSV, XLSX or Parquet file, or use the built-in Olist e-commerce demo, and ask questions in plain English or by voice. Nova plans an investigation, runs governed DuckDB SQL and statistics tools, checks its own work, and writes a report. Every key number links back to the query and result that produced it.

> Live demo: _add your Vercel URL here_ · Built entirely on free tiers (₹0 budget).

## Features

- **Agent with a visible trace.** A LangGraph planner, executor, critic and reporter, streamed live over SSE. Each run is capped at 6 tool calls, 2 critic loops and 10 LLM calls.
- **Provenance.** Key numbers are chips that jump to their step and SQL. A code check (not an LLM) verifies each number against the raw results, within 0.5 %.
- **Governance enforced in code.** PII is detected automatically. A sqlglot AST guard rejects blocked columns, including through `SELECT *`, `t.*` and subqueries. Masked columns are redacted inside governed views. DuckDB external access is disabled and its config is locked.
- **Profile and explained cleaning.** A Data Quality Score with reasons. Suggested fixes show before/after previews and the equivalent pandas code.
- **One-click dashboards.** 6–8 tiles built from governed queries. Drag, resize, retitle or change the chart type, and share read-only snapshot links.
- **Exports.** CSV, Excel, Markdown, PDF (print), a Jupyter notebook that reproduces the run, an audit log, and a BI pack for Power BI and Tableau.
- **Free-tier resilience.** Gemini, then Groq, then OpenRouter `:free`, with circuit breakers and budgets. Cached replay of demo answers, an optional bring-your-own-key (BYOK) Gemini key, and a keyless scripted demo mode, so the public demo keeps working with zero API keys.
- **Voice and accessibility.** Web Speech input and read-aloud. Keyboard-first and screen-reader friendly, with axe checks in CI, dark and light themes, and a reduced-motion setting.
- **Evals.** Golden answers are computed with SQL, never by an LLM. Numeric answers are scored with a tolerance, and governance probes are scored separately. Results are shown on `/evals`.

## Architecture

```mermaid
flowchart LR
  B[Browser: Next.js UI] -->|same-origin /api/py| F[FastAPI on Vercel]
  F --> A[LangGraph agent]
  A --> G[LLM gateway]
  G --> GM[Gemini] & GQ[Groq] & OR[OpenRouter :free]
  A --> T[Fixed tool registry]
  T --> SG[sqlglot guard] --> D[(DuckDB: governed views)]
  A --> P[Provenance check]
  F --> N[(Neon Postgres)]
  B -->|client upload| BL[(Vercel Blob, 24 h)]
```

The agent loop is planner → executor (one tool call per turn) → deterministic observe → critic (with a code backstop for requested charts) → replan, or reporter → provenance. See [docs/architecture.md](docs/architecture.md).

## Tech stack (all free)

| Layer | Choice |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, Tailwind CSS 4, ECharts, react-grid-layout, exceljs |
| Backend | FastAPI as a Vercel Python Function, mounted at `/api/py` |
| Agent | LangGraph state machine and pydantic schemas |
| LLMs | Gemini free tier, then Groq free tier, then OpenRouter `:free` (all hosted; nothing runs locally) |
| SQL | DuckDB in-process, sqlglot guard, numpy-only statistics |
| Storage | Neon Postgres (free) and Vercel Blob (free) |
| CI | GitHub Actions: ruff, pytest, eslint, tsc, vitest, next build, gitleaks, Playwright |

## Local setup (Windows, macOS or Linux)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
npm install
copy .env.example .env.local   # add keys; leave them empty to use the keyless demo
npm run dev:all                # Next.js :3000 + FastAPI :8000
```

Open http://localhost:3000. With no API keys, the six suggested demo questions run in **scripted demo mode**. They still run real governed SQL on the data and go through the same provenance check. Add `GEMINI_API_KEY` and/or `GROQ_API_KEY` to `.env.local` for free-form questions.

To upload files locally without Vercel Blob, set `ALLOW_LOCAL_UPLOADS=1` in `.env.local` (local development only).

### Demo data

Until you add the real Olist export, the backend generates a small **synthetic** Olist-shaped dataset, and the UI labels it as synthetic. To use the real data, run `kaggle/01_prepare_demo_data.py` in a Kaggle notebook with the *olistbr/brazilian-ecommerce* dataset attached. Then unzip `nova_demo.zip` into `data/demo/`.

### Tests

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m ruff check backend tests
npm test
npm run typecheck
npm run build
```

Tests never call real AI APIs: they use FakeLLM and respx. Playwright E2E runs only in GitHub Actions.

### Evals

```powershell
.venv\Scripts\python -m backend.evals.run --fake --out evals/results/fake.json   # dry run, no API calls
```

For a real benchmark, use `kaggle/02_model_benchmark.py` or the manual **Evals** workflow. Then commit `evals/results/latest.json`.

### MCP server

```json
{ "mcpServers": { "nova-analyst": { "command": "C:/path/to/repo/.venv/Scripts/python.exe",
  "args": ["-m", "backend.mcp_server"], "cwd": "C:/path/to/repo" } } }
```

It exposes `list_tables`, `get_schema` and `run_sql` on the demo data. All three are governed by the same guard.

## Deploy (Vercel Hobby)

1. Import the repo into Vercel (Next.js is detected automatically).
2. Under Storage, create a **Neon** database and a **Blob** store, then connect both.
3. Add the env vars from `.env.example`.
4. Run `vercel env pull .env.local`, then `python -m backend.db.migrate`.
5. Smoke test: `/api/py/health`, then a demo question, an upload, a dashboard, a share link and `/evals`.

## Honest limits

- Free AI tiers have small per-minute and per-day limits. Nova falls back between providers, replays cached answers, and supports BYOK.
- Free providers may use prompts for training, so don't upload confidential data. Masked and blocked columns are never sent to the AI.
- Uploads are limited to 25 MB per file and are deleted after 24 hours.
- Forecasts use Holt's linear trend, and the UI labels them as such.
- The BI pack is CSV files plus a data dictionary and metric definitions. Native `.pbix` and `.twbx` files require paid tools.

## Credits

Demo data: [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), licensed CC BY-NC-SA 4.0. Code: MIT © Shravan Padhar.
