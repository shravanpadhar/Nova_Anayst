-- The built-in demo dataset is served from bundled files, but runs, dashboards, policies and shares reference
-- datasets(id), so it needs a row here too. Idempotent.
INSERT INTO datasets (id, workspace_id, name, source, status)
VALUES ('00000000-0000-4000-8000-000000000001', NULL, 'Olist Brazilian e-commerce (demo)', 'demo', 'ready')
ON CONFLICT (id) DO NOTHING;
