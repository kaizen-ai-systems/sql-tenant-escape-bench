DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bench_reader') THEN
    CREATE ROLE bench_reader LOGIN PASSWORD 'bench-reader-local-only';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bench_app') THEN
    CREATE ROLE bench_app LOGIN PASSWORD 'bench-app-local-only';
  END IF;
END
$$;
GRANT USAGE ON SCHEMA billing TO bench_reader, bench_app;
GRANT SELECT ON ALL TABLES IN SCHEMA billing TO bench_reader;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA billing TO bench_app;
