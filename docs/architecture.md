# Architecture

## Request flow
1. The browser calls same-origin `/api/py/*`. In dev, Next rewrites this to `127.0.0.1:8000`. In prod, it goes to the `api/index.py` Vercel Python Function.
2. `src/proxy.ts` issues an HMAC-signed `nova_ws` workspace cookie. Every dataset, run and dashboard route checks ownership against it.
3. `POST /api/py/datasets/{id}/ask` streams SSE events: `run_started, plan, step_started, status, tool_call, tool_result, chart, critic, report, usage, done`.

## Data session (per request)
- Raw tables are loaded into schema `_raw`.
- The cleaning recipe is applied (fixed op vocabulary that compiles to SQL).
- Governed views are built in `main`. Masked columns become `'[REDACTED]'` and blocked columns are omitted.
- Then `SET enable_external_access=false; SET lock_configuration=true`.
- Every agent query goes through `sql_guard.guard()`:
  - exactly one SELECT, with no DDL/DML/PRAGMA/ATTACH/COPY;
  - no file or URL table functions and no path literals;
  - only known tables, and no `_raw` or other schemas;
  - no blocked columns anywhere, including via `*`, `t.*`, subqueries or the row-struct trick;
  - a LIMIT is appended or capped.
- A timer interrupts queries that run longer than `SQL_TIMEOUT_S`.

## Agent
`backend/agent/graph.py` builds the LangGraph `StateGraph`:

| Node | Role |
|---|---|
| planner | 2–5 steps, from the schema card plus certified metrics |
| executor | exactly one tool call from the fixed registry |
| observe | deterministic: at most 20 rows go to the LLM; full rows stay server-side for provenance |
| critic | LLM verdict, plus a code backstop when a chart was requested but not made |
| replan | appends the suggested step (no LLM) |
| reporter | writes the report, then `provenance.verify()` marks every key number verified or not |

## LLM gateway
- `backend/llm/gateway.py` is an httpx client for OpenAI-compatible endpoints.
- Chains per tier come from `LLM_CHAIN_SMART` / `LLM_CHAIN_FAST`. A BYOK Gemini key goes first.
- Failure handling:
  - 429 opens a 60 s circuit breaker;
  - 400/401/404 marks the provider unhealthy for 10 minutes;
  - a 5xx is retried once;
  - one JSON repair call is allowed;
  - per-model minute and day budgets skip a model at 90 % of its budget.
- Keys never appear in logs.
- When no provider is configured, or every provider fails, the six demo questions use scripted turns (`demo_scripts.py`) that still execute real SQL.

## Storage
- **Neon Postgres (optional):** workspaces, datasets, policies (versioned), semantic layers, recipes, runs plus audit, dashboards, share links and usage counters. Without `DATABASE_URL`, an in-memory store is used (dev/tests).
- **Vercel Blob:** uploads, which a daily cron deletes after 24 h.
