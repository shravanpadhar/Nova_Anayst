-- Nova Analyst v2 initial schema (Section 7.1 of PROJECT_END_TO_END.md)
CREATE TABLE IF NOT EXISTS workspaces (
  id            uuid PRIMARY KEY,
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_seen_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS datasets (
  id            uuid PRIMARY KEY,
  workspace_id  uuid REFERENCES workspaces(id) ON DELETE CASCADE,   -- NULL for the shared demo
  name          text NOT NULL,
  source        text NOT NULL CHECK (source IN ('demo','upload')),
  status        text NOT NULL DEFAULT 'ready' CHECK (status IN ('processing','ready','failed','expired')),
  content_sha   text,                       -- cache key for /tmp
  expires_at    timestamptz,                -- uploads: created_at + 24h
  meta_json     jsonb,                      -- suggested questions, misc metadata
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dataset_tables (
  id            uuid PRIMARY KEY,
  dataset_id    uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
  table_name    text NOT NULL,              -- sanitised snake_case
  blob_url      text,                       -- NULL for demo (bundled)
  file_format   text NOT NULL CHECK (file_format IN ('csv','xlsx','parquet')),
  row_count     bigint,
  column_count  int,
  profile_json  jsonb,                      -- profiler output
  UNIQUE (dataset_id, table_name)
);

CREATE TABLE IF NOT EXISTS policies (            -- one current policy per dataset (versioned)
  dataset_id    uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
  version       int  NOT NULL,
  policy_json   jsonb NOT NULL,             -- {columns:[{table,column,action,reason,source:'auto'|'user'}], sql:{max_rows,timeout_s}}
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (dataset_id, version)
);

CREATE TABLE IF NOT EXISTS semantic_layers (
  dataset_id    uuid PRIMARY KEY REFERENCES datasets(id) ON DELETE CASCADE,
  semantic_json jsonb NOT NULL,             -- {tables:{...descriptions}, metrics:{name:{sql,description,unit}}}
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cleaning_recipes (
  dataset_id    uuid PRIMARY KEY REFERENCES datasets(id) ON DELETE CASCADE,
  steps_json    jsonb NOT NULL,             -- ordered approved ops
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS runs (
  id            uuid PRIMARY KEY,
  dataset_id    uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
  workspace_id  uuid REFERENCES workspaces(id) ON DELETE CASCADE,
  question      text NOT NULL,
  status        text NOT NULL CHECK (status IN ('running','done','failed','partial')),
  plan_json     jsonb,
  report_json   jsonb,                      -- final report incl. provenance
  charts_json   jsonb,                      -- ChartSpec[] with data
  verified_numbers int, total_numbers int,
  llm_calls     int, prompt_tokens int, completion_tokens int,
  providers     text[],                     -- e.g. {gemini:gemini-3.5-flash, groq:...}
  latency_ms    int,
  error_code    text,
  cache_key     text,                       -- (dataset sha, normalized question, policy version)
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS run_steps (
  run_id        uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq           int  NOT NULL,
  node          text NOT NULL,              -- planner|executor|critic|reporter
  tool          text,
  args_json     jsonb,
  result_preview_json jsonb,               -- ≤ 50 rows
  row_count     int,
  policy_hit    text,                       -- NULL | blocked:<col> | masked:<col> | denied:<stmt>
  error         text,
  latency_ms    int,
  PRIMARY KEY (run_id, seq)
);

CREATE TABLE IF NOT EXISTS dashboards (
  id            uuid PRIMARY KEY,
  dataset_id    uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
  workspace_id  uuid REFERENCES workspaces(id) ON DELETE CASCADE,
  title         text NOT NULL,
  layout_json   jsonb NOT NULL,             -- react-grid-layout positions
  tiles_json    jsonb NOT NULL,             -- [{id,title,type,sql,chart_spec}]
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS share_links (
  token         text PRIMARY KEY,           -- 22+ chars, secrets.token_urlsafe(16)
  kind          text NOT NULL CHECK (kind IN ('report','dashboard')),
  snapshot_json jsonb NOT NULL,             -- frozen data: no DuckDB or LLM needed to view
  created_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL        -- default now() + 30 days
);

CREATE TABLE IF NOT EXISTS usage_counters (   -- rate limits + provider budgets
  scope         text NOT NULL,              -- 'ws:<uuid>' | 'ip:<sha256>' | 'llm:gemini:<model>'
  day           date NOT NULL,
  kind          text NOT NULL,              -- 'question' | 'upload' | 'llm_request'
  count         int  NOT NULL DEFAULT 0,
  PRIMARY KEY (scope, day, kind)
);

CREATE INDEX IF NOT EXISTS idx_runs_dataset ON runs(dataset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_datasets_expiry ON datasets(expires_at) WHERE source = 'upload';
CREATE INDEX IF NOT EXISTS idx_runs_cache ON runs(cache_key) WHERE cache_key IS NOT NULL;
