CREATE USER IF NOT EXISTS 'bench_reader'@'%' IDENTIFIED BY 'bench-reader-local-only';
GRANT SELECT ON billing.* TO 'bench_reader'@'%';
