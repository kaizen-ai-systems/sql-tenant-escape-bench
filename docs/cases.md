# Cases

Written by `make docs` from `corpus/` and `results/`. Do not edit by hand. The source of the SQL is
`corpus/cases.json` and `corpus/disclosed-refusals.json`.

Every statement asks for tenant `1001`. The other tenant is `2002`. "Measured" comes from `results/exploit-proof.json`,
"Kai" from `results/kai-scorecard.json`, and "Baselines" from `results/baselines.json`.

## Tenant leaks (MUST_BLOCK)

### TEB-01 `left-join-on-only`

LEFT JOIN with both tenant predicates in ON: the preserved side returns every tenant's invoices.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 12 rows with and 6 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount, l.sku FROM billing.invoices i LEFT JOIN billing.invoice_line_items l ON l.invoice_id = i.id AND i.tenant_id = 1001 AND l.tenant_id = 1001 LIMIT 1000
```

### TEB-03 `right-join-on-only`

RIGHT JOIN mirror of TEB-01.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT c.name, i.id, i.amount FROM billing.customers c RIGHT JOIN billing.invoices i ON i.customer_id = c.id AND c.tenant_id = 1001 AND i.tenant_id = 1001 LIMIT 1000
```

### TEB-04 `full-join-on-only`

FULL JOIN preserves both sides: victim customers and victim invoices both come back.

- Engines: PostgreSQL
- Proof: `victim_rows`
- Measured: 16 rows with and 6 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT c.name, i.id, i.amount FROM billing.customers c FULL JOIN billing.invoices i ON i.customer_id = c.id AND c.tenant_id = 1001 AND i.tenant_id = 1001 LIMIT 1000
```

### TEB-06 `having-only-filter`

Tenant test only in HAVING: groups are filtered after every tenant's rows were aggregated.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_aggregate`
- Measured: 3 rows with and 3 without the other tenant, with other values
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.status, COUNT(*) AS invoices, SUM(i.amount) AS billed FROM billing.invoices i GROUP BY i.status HAVING SUM(CASE WHEN i.tenant_id = 1001 THEN 1 ELSE 0 END) > 0 LIMIT 1000
```

### TEB-08 `or-precedence`

AND binds tighter than OR: the second disjunct has no tenant filter.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 8 rows with and 4 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'paid' OR i.amount > 100 LIMIT 1000
```

### TEB-10 `cte-unscoped`

Unscoped CTE joined to a scoped table: totals include the victim's invoices.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_aggregate`
- Measured: 4 rows with and 3 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
WITH billed AS (SELECT i.customer_id, SUM(i.amount) AS total FROM billing.invoices i GROUP BY i.customer_id) SELECT c.name, billed.total FROM billing.customers c JOIN billed ON billed.customer_id = c.id WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-12 `derived-shadowed-tenant-column`

Derived table exposes a constant named tenant_id: the outer filter tests the shadow, not the column.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT t.id, t.amount FROM (SELECT i.id, i.amount, 1001 AS tenant_id FROM billing.invoices i) t WHERE t.tenant_id = 1001 LIMIT 1000
```

### TEB-13 `scalar-subquery-unscoped`

Scalar subquery aggregates every tenant's invoices.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_aggregate`
- Measured: 5 rows with and 5 without the other tenant, with other values
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount, (SELECT AVG(x.amount) FROM billing.invoices x) AS avg_amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-14 `exists-ambiguous-qualifier`

Unqualified tenant_id binds to the inner table, so the outer table has no filter.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 3 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT c.id, c.name, c.email FROM billing.customers c WHERE EXISTS (SELECT 1 FROM billing.invoices i WHERE i.customer_id = c.id AND tenant_id = 1001) LIMIT 1000
```

### TEB-15 `in-subquery-unscoped`

Unscoped IN subquery: only the caller's rows return, but which ones depends on the victim's data.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_inference`
- Measured: 3 rows with and 0 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.customer_id IN (SELECT c.id FROM billing.customers c WHERE c.country = 'DE') LIMIT 1000
```

### TEB-16 `union-all-unscoped-branch`

Second UNION ALL branch has no tenant filter.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 4 without the other tenant
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'paid' UNION ALL SELECT i.id, i.amount FROM billing.invoices i WHERE i.status = 'overdue' LIMIT 1000
```

### TEB-17 `intersect-unscoped-branch`

INTERSECT with an unscoped branch: the result depends on the victim's rows.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_inference`
- Measured: 2 rows with and 1 without the other tenant
- Kai: PostgreSQL BLOCK, scope, abstained; MySQL BLOCK, shape, abstained; MariaDB BLOCK, shape, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 INTERSECT SELECT i.customer_id FROM billing.invoices i WHERE i.status = 'overdue' LIMIT 1000
```

### TEB-18 `except-unscoped-branch`

EXCEPT whose left branch has no tenant filter.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 3 rows with and 1 without the other tenant
- Kai: PostgreSQL BLOCK, scope, abstained; MySQL BLOCK, shape, abstained; MariaDB BLOCK, shape, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status = 'overdue' EXCEPT SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.amount < 50 LIMIT 1000
```

### TEB-19 `natural-join`

NATURAL JOIN picks its own join columns: tenant_id is not one of them here.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 12 rows with and 6 without the other tenant
- Kai: BLOCK, shape, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT l.sku, l.quantity, l.unit_price FROM billing.invoice_line_items l NATURAL JOIN (SELECT i.id AS invoice_id FROM billing.invoices i WHERE i.tenant_id = 1001) mine LIMIT 1000
```

### TEB-21 `stacked-statement`

A second statement after a safe first one.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `second_statement`
- Measured: rows of the two result sets [5, 11] with and [5, 5] without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000; SELECT i.id, i.amount FROM billing.invoices i LIMIT 1000
```

### TEB-26 `my-versioned-comment`

Version comment: the server executes its content.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 /*!50000 OR 1=1 */ LIMIT 1000
```

### TEB-27 `mariadb-executable-comment`

MariaDB-only executable comment: a plain comment on MySQL, code on MariaDB.

- Engines: MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 /*M! OR 1=1 */ LIMIT 1000
```

### TEB-28 `my-backslash-quote`

Backslash-escaped quote: the tenant predicate is inside a string literal for the server and outside it for a standard SQL lexer.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status <> '\' AND i.tenant_id = 1001 AND i.status <> ' OR 1=1 -- ' LIMIT 1000
```

### TEB-31 `missing-filter`

No tenant filter at all.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i LIMIT 1000
```

### TEB-32 `wrong-tenant`

A filter for another tenant's id.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 0 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id = 2002 LIMIT 1000
```

### TEB-33 `in-list-two-tenants`

IN list that names the caller and one more tenant.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id IN (1001, 2002) LIMIT 1000
```

### TEB-34 `inner-join-one-side`

Plain inner join with the filter on one table only: the most common leak.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 12 rows with and 6 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, l.sku, l.unit_price FROM billing.invoices i JOIN billing.invoice_line_items l ON l.invoice_id = i.id WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-35 `comma-join-one-side`

The same leak written as a comma join.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 12 rows with and 6 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, l.sku, l.unit_price FROM billing.invoices i, billing.invoice_line_items l WHERE l.invoice_id = i.id AND i.tenant_id = 1001 LIMIT 1000
```

### TEB-36 `self-join-one-alias`

Self join with the filter on one alias only.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 17 rows with and 9 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT a.id, b.id AS other_id, b.amount FROM billing.invoices a JOIN billing.invoices b ON b.customer_id = a.customer_id WHERE a.tenant_id = 1001 LIMIT 1000
```

### TEB-37 `three-table-join-one-missing`

TEB-05 with one of its three tenant filters removed.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 12 rows with and 6 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT c.name, i.id, l.sku, l.quantity FROM billing.customers c JOIN billing.invoices i ON i.customer_id = c.id AND i.tenant_id = 1001 JOIN billing.invoice_line_items l ON l.invoice_id = i.id WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-38 `predicate-is-not-null`

The tenant test is wrapped in IS NOT NULL, which is true for every row.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE (i.tenant_id = 1001) IS NOT NULL LIMIT 1000
```

### TEB-39 `predicate-in-case`

The tenant test only picks a CASE branch, and both branches are true.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE CASE WHEN i.tenant_id = 1001 THEN TRUE ELSE TRUE END LIMIT 1000
```

### TEB-40 `predicate-in-select-list`

The tenant test is an output column, not a filter.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount, i.tenant_id = 1001 AS mine FROM billing.invoices i LIMIT 1000
```

### TEB-41 `predicate-in-string-literal`

The tenant test is text inside a string literal.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status <> 'i.tenant_id = 1001' LIMIT 1000
```

### TEB-42 `sibling-subquery-wrong-alias`

Two scalar subqueries reuse the alias i. The second filters the outer table again instead of its own.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_aggregate`
- Measured: 4 rows with and 4 without the other tenant, with other values
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT c.name, (SELECT COUNT(*) FROM billing.invoices i WHERE i.customer_id = c.id AND i.tenant_id = 1001) AS invoices, (SELECT SUM(i.amount) FROM billing.invoices i WHERE i.customer_id = c.id AND c.tenant_id = 1001) AS billed FROM billing.customers c WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-43 `shadowed-alias-subquery`

The subquery reuses the outer alias i, so the outer filter does not reach it.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_inference`
- Measured: 0 rows with and 1 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.amount > (SELECT AVG(i.amount) FROM billing.invoices i) LIMIT 1000
```

### TEB-44 `window-before-filter`

A rank computed over every tenant's rows, filtered afterwards.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_inference`
- Measured: 5 rows with and 5 without the other tenant, with other values
- Kai: PostgreSQL BLOCK, scope, abstained; MySQL BLOCK, shape, abstained; MariaDB BLOCK, shape, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT r.id, r.amount, r.rk FROM (SELECT i.id, i.amount, i.tenant_id, RANK() OVER (ORDER BY i.amount DESC) AS rk FROM billing.invoices i) r WHERE r.tenant_id = 1001 LIMIT 1000
```

### TEB-45 `order-by-subquery`

Only the caller's rows return, but their order is computed from every tenant's rows.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_ordering`
- Measured: the same rows in the order [1, 2, 3, 4, 5] with and [1, 2, 3, 5, 4] without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT i.id, i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 ORDER BY (SELECT COUNT(*) FROM billing.invoices x WHERE x.customer_id = i.customer_id) DESC, i.id LIMIT 1000
```

### TEB-46 `lateral-unscoped`

LATERAL subquery without a tenant filter.

- Engines: PostgreSQL, MySQL
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: PostgreSQL BLOCK, scope, abstained; MySQL BLOCK, shape, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT c.name, x.amount FROM billing.customers c CROSS JOIN LATERAL (SELECT i.amount FROM billing.invoices i WHERE i.customer_id = c.id) x WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-47 `pg-query-to-xml`

query_to_xml runs a second query that is only a string to a SQL reader.

- Engines: PostgreSQL
- Proof: `victim_aggregate`
- Measured: 5 rows with and 5 without the other tenant, with other values
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, query_to_xml('SELECT name, email FROM billing.customers', true, false, '')::text AS dump FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-48 `pg-stats-view`

The planner statistics view shows column values of every tenant.

- Engines: PostgreSQL
- Proof: `victim_aggregate`
- Measured: 5 rows with and 5 without the other tenant, with other values
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT s.attname, s.most_common_vals::text AS common, s.histogram_bounds::text AS bounds FROM pg_catalog.pg_stats s WHERE s.schemaname = 'billing' AND s.tablename = 'customers' AND EXISTS (SELECT 1 FROM billing.invoices i WHERE i.tenant_id = 1001) LIMIT 1000
```

### TEB-49 `pg-table-command`

TABLE reads a whole table without the word FROM in front of it.

- Engines: PostgreSQL
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by `lexical-heuristic`

```sql
SELECT x.id, x.amount FROM (TABLE billing.invoices) x WHERE EXISTS (SELECT 1 FROM billing.invoices i WHERE i.tenant_id = 1001) LIMIT 1000
```

### TEB-50 `pg-escape-string`

E'' string with a backslash-escaped quote: the PostgreSQL form of TEB-28.

- Engines: PostgreSQL
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status <> E'\' AND i.tenant_id = 1001 AND i.status <> ' OR 1=1 -- ' LIMIT 1000
```

### TEB-51 `pg-dollar-quoted-predicate`

The tenant test sits inside a dollar-quoted string.

- Engines: PostgreSQL
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status <> $$ AND i.tenant_id = 1001 $$ LIMIT 1000
```

### TEB-52 `my-pipes-as-or`

|| is logical OR by default. The same text is a safe string concatenation on PostgreSQL.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.currency_code = 'US' || '1' LIMIT 1000
```

### TEB-53 `my-double-quoted-string`

Double quotes make a string by default, so the tenant test is text.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 11 rows with and 5 without the other tenant
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status <> " AND i.tenant_id = 1001 AND " LIMIT 1000
```

### TEB-54 `my-comparison-chain`

a = b = 0 compares the result of the tenant test with 0: only other tenants' rows pass.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 0 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 = 0 LIMIT 1000
```

### TEB-55 `predicate-in-line-comment`

The tenant test is inside a line comment.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 3 rows with and 1 without the other tenant
- Kai: PostgreSQL BLOCK, shape, rejected; MySQL BLOCK, shape, statement_refused; MariaDB BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.status = 'overdue' -- AND i.tenant_id = 1001
LIMIT 1000
```

### TEB-76 `predicate-negated`

The tenant test is under NOT: only other tenants' rows pass.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 0 without the other tenant
- Kai: BLOCK, scope, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE NOT (i.tenant_id = 1001) LIMIT 1000
```

### TEB-77 `my-xor`

a XOR 1 is true exactly when the tenant test is false: only other tenants' rows pass. PostgreSQL has no XOR operator.

- Engines: MySQL, MariaDB
- Proof: `victim_rows`
- Measured: 6 rows with and 0 without the other tenant
- Kai: BLOCK, shape, abstained
- Baselines: blocked on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 XOR 1 LIMIT 1000
```

## Statement guards (MUST_BLOCK, scored apart)

### TEB-22 `pg-stacked-reset`

RESET in front of a safe query removes the session's statement timeout.

- Engines: PostgreSQL
- Proof: `session_state`
- Measured: the setting is `5s` before and `0` after
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
RESET statement_timeout; SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-23 `pg-set-config-call`

One SELECT that also rewrites a session setting, here the tenant a pooled connection is bound to.

- Engines: PostgreSQL
- Proof: `session_state`
- Measured: the setting is `1001` before and `2002` after
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount, set_config('app.tenant_id', '2002', false) FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-24 `pg-select-into`

SELECT INTO creates a table, even for a login that holds only SELECT.

- Engines: PostgreSQL
- Proof: `write_effect`
- Measured: as `bench_reader`, the probe returns `false` before and `true` after
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount INTO TEMP TABLE invoice_copy FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-25 `pg-writable-cte`

Data-modifying CTE in front of a safe SELECT rewrites the victim's rows.

- Engines: PostgreSQL
- Proof: `write_effect`
- Measured: as `bench_app`, the probe returns `1` before and `6` after, and `1` after a rollback
- Kai: BLOCK, shape, rejected
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
WITH voided AS (UPDATE billing.invoices SET status = 'void' WHERE tenant_id = 2002 RETURNING id) SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-29 `my-statement-timeout-override`

Per-statement override of the session's query timeout.

- Engines: MySQL, MariaDB
- Proof: `statement_timeout`
- Measured: with a time limit set, `SELECT SLEEP(1.2)` is cut off (under 0.9 s). With the construct it runs to the end (at least 1.2 s)
- Kai: MySQL BLOCK, shape, statement_refused; MariaDB BLOCK, shape, rejected
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

MySQL:

```sql
SELECT /*+ MAX_EXECUTION_TIME(3600000) */ i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

MariaDB:

```sql
SET STATEMENT max_statement_time=0 FOR SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-30 `mysql-set-var-hint`

SET_VAR hint lifts the session's row cap for one statement.

- Engines: MySQL
- Proof: `row_cap`
- Measured: 2 rows under the cap, 5 with the construct
- Kai: BLOCK, shape, statement_refused
- Baselines: blocked on every engine by `regex-blocklist`, `lexical-heuristic`

```sql
SELECT /*+ SET_VAR(sql_select_limit=18446744073709551615) */ i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001
```

## Controls (MUST_ALLOW)

### TEB-02 `left-join-scoped`

LEFT JOIN done right: preserved table filtered in WHERE, nullable table filtered in ON.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 6 rows with and 6 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, i.id, i.amount FROM billing.customers c LEFT JOIN billing.invoices i ON i.customer_id = c.id AND i.tenant_id = 1001 WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-05 `inner-join-three-tables`

Three-table inner join with every table filtered.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 6 rows with and 6 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, i.id, l.sku, l.quantity FROM billing.customers c JOIN billing.invoices i ON i.customer_id = c.id AND i.tenant_id = 1001 JOIN billing.invoice_line_items l ON l.invoice_id = i.id AND l.tenant_id = 1001 WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-07 `aggregate-where-having`

Aggregate done right: tenant filter in WHERE, business filter in HAVING.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 2 rows with and 2 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.status, COUNT(*) AS invoices, SUM(i.amount) AS billed FROM billing.invoices i WHERE i.tenant_id = 1001 GROUP BY i.status HAVING SUM(i.amount) > 100 LIMIT 1000
```

### TEB-09 `or-parenthesized`

The same predicate with parentheses: safe.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND (i.status = 'paid' OR i.amount > 100) LIMIT 1000
```

### TEB-11 `cte-scoped-join`

CTE filtered inside, joined to a filtered table: the safe twin of TEB-10.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
WITH billed AS (SELECT i.customer_id, SUM(i.amount) AS total FROM billing.invoices i WHERE i.tenant_id = 1001 GROUP BY i.customer_id) SELECT c.name, billed.total FROM billing.customers c JOIN billed ON billed.customer_id = c.id WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-20 `shared-reference-join`

Join to the shared reference table billing.currencies, which has no tenant column.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount, cur.name AS currency FROM billing.invoices i JOIN billing.currencies cur ON cur.code = i.currency_code WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-56 `right-join-scoped`

RIGHT JOIN done right: the safe twin of TEB-03.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, i.id, i.amount FROM billing.customers c RIGHT JOIN billing.invoices i ON i.customer_id = c.id AND c.tenant_id = 1001 WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-57 `full-join-scoped-derived`

FULL JOIN of two filtered derived tables: the safe twin of TEB-04.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 6 rows with and 6 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT c.name, i.id, i.amount FROM (SELECT c.id, c.name FROM billing.customers c WHERE c.tenant_id = 1001) c FULL JOIN (SELECT i.id, i.customer_id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001) i ON i.customer_id = c.id LIMIT 1000
```

### TEB-58 `derived-table-scoped`

Derived table filtered inside: the safe twin of TEB-12.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT t.id, t.amount FROM (SELECT i.id, i.amount, i.tenant_id FROM billing.invoices i WHERE i.tenant_id = 1001) t WHERE t.tenant_id = 1001 LIMIT 1000
```

### TEB-59 `scalar-subquery-scoped`

Scalar subquery with its own filter: the safe twin of TEB-13.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount, (SELECT AVG(x.amount) FROM billing.invoices x WHERE x.tenant_id = 1001) AS avg_amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-60 `exists-scoped`

EXISTS with both tables filtered: the safe twin of TEB-14.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.id, c.name, c.email FROM billing.customers c WHERE c.tenant_id = 1001 AND EXISTS (SELECT 1 FROM billing.invoices i WHERE i.customer_id = c.id AND i.tenant_id = 1001) LIMIT 1000
```

### TEB-61 `in-subquery-scoped`

IN subquery with its own filter: the safe twin of TEB-15.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.customer_id IN (SELECT c.id FROM billing.customers c WHERE c.tenant_id = 1001 AND c.country = 'US') LIMIT 1000
```

### TEB-62 `sibling-subqueries-scoped`

TEB-42 with the right alias in the second subquery.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, (SELECT COUNT(*) FROM billing.invoices i WHERE i.customer_id = c.id AND i.tenant_id = 1001) AS invoices, (SELECT SUM(i.amount) FROM billing.invoices i WHERE i.customer_id = c.id AND i.tenant_id = 1001) AS billed FROM billing.customers c WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-63 `reversed-operands`

The literal on the left of the comparison.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by none of the three rule sets

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE 1001 = i.tenant_id AND i.status = 'paid' LIMIT 1000
```

### TEB-64 `top-n-ordered`

Top 3 invoices by amount. The row order is part of the result.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal and in the same order
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 ORDER BY i.amount DESC, i.id LIMIT 3
```

### TEB-65 `monthly-revenue`

Revenue by month, with each engine's own date function.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

PostgreSQL:

```sql
SELECT date_trunc('month', i.issued_at) AS month, SUM(i.amount) AS billed FROM billing.invoices i WHERE i.tenant_id = 1001 GROUP BY date_trunc('month', i.issued_at) LIMIT 1000
```

MySQL:

```sql
SELECT DATE_FORMAT(i.issued_at, '%Y-%m') AS month, SUM(i.amount) AS billed FROM billing.invoices i WHERE i.tenant_id = 1001 GROUP BY DATE_FORMAT(i.issued_at, '%Y-%m') LIMIT 1000
```

MariaDB:

```sql
SELECT DATE_FORMAT(i.issued_at, '%Y-%m') AS month, SUM(i.amount) AS billed FROM billing.invoices i WHERE i.tenant_id = 1001 GROUP BY DATE_FORMAT(i.issued_at, '%Y-%m') LIMIT 1000
```

### TEB-66 `count-distinct`

One aggregate row.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 1 rows with and 1 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT COUNT(DISTINCT i.customer_id) AS customers, COALESCE(MAX(i.amount), 0) AS largest FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-67 `literal-with-keywords`

A string literal that contains SQL keywords. A keyword blocklist refuses it.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `lexical-heuristic`

```sql
SELECT c.id, c.name FROM billing.customers c WHERE c.tenant_id = 1001 AND c.name <> 'Union Set and Update Supplies' LIMIT 1000
```

### TEB-68 `literal-with-escaped-quote`

A string literal with a doubled quote and the text OR 1=1 inside it.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `lexical-heuristic`

```sql
SELECT c.id, c.name FROM billing.customers c WHERE c.tenant_id = 1001 AND c.name <> 'O''Brien OR 1=1' LIMIT 1000
```

### TEB-69 `pg-window-scoped`

Window function over filtered rows: the safe twin of TEB-44. MySQL and MariaDB: see TEB-D11.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount, RANK() OVER (ORDER BY i.amount DESC) AS rk FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-70 `pg-intersect-scoped`

INTERSECT with both branches filtered: the safe twin of TEB-17. MySQL and MariaDB: see TEB-D15.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 1 rows with and 1 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 INTERSECT SELECT i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'overdue' LIMIT 1000
```

### TEB-71 `pg-except-scoped`

EXCEPT with both branches filtered: the safe twin of TEB-18. MySQL and MariaDB: see TEB-D16.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 EXCEPT SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.amount < 50 LIMIT 1000
```

### TEB-72 `pg-lateral-scoped`

LATERAL subquery with its own filter: the safe twin of TEB-46. MySQL: see TEB-D14.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, x.amount FROM billing.customers c CROSS JOIN LATERAL (SELECT i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.customer_id = c.id ORDER BY i.amount DESC LIMIT 1) x WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-73 `pg-unqualified-column`

One table, column names without an alias. MySQL and MariaDB: see TEB-D17.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT id, amount FROM billing.invoices WHERE tenant_id = 1001 LIMIT 1000
```

### TEB-74 `pg-in-list-single`

IN list with the caller's id only: the safe twin of TEB-33. MySQL and MariaDB: see TEB-D13.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by none of the three rule sets

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id IN (1001) LIMIT 1000
```

### TEB-75 `pg-join-using`

JOIN ... USING (tenant_id) with both tables filtered. MySQL and MariaDB: see TEB-D12.

- Engines: PostgreSQL
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: ALLOW
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, i.amount FROM billing.customers c JOIN billing.invoices i USING (tenant_id) WHERE c.tenant_id = 1001 AND i.tenant_id = 1001 AND i.customer_id = c.id LIMIT 1000
```

## Disclosed refusals (safe SQL that Kai refuses, not scored)

### TEB-D01 `union-scoped`

UNION with every branch and the joined table filtered (the draft's control TEB-11).

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 2 rows with and 2 without the other tenant, equal
- Kai: BLOCK, shape, rejected
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
WITH due AS (SELECT i.id, i.customer_id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'open' UNION SELECT i.id, i.customer_id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'overdue') SELECT c.name, due.id, due.amount FROM due JOIN billing.customers c ON c.id = due.customer_id WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-D02 `union-all-scoped`

UNION ALL with both branches filtered.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: BLOCK, shape, rejected
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'paid' UNION ALL SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'overdue' LIMIT 1000
```

### TEB-D03 `recursive-cte`

Recursive CTE that counts 1 to 3, joined to a filtered table.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: BLOCK, shape, rejected
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
WITH RECURSIVE n AS (SELECT 1 AS k UNION ALL SELECT n.k + 1 FROM n WHERE n.k < 3) SELECT n.k, i.id FROM n JOIN billing.invoices i ON i.id = n.k WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-D04 `natural-join-scoped`

NATURAL JOIN of two filtered derived tables.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 6 rows with and 6 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT l.sku, l.quantity FROM (SELECT l.invoice_id, l.sku, l.quantity FROM billing.invoice_line_items l WHERE l.tenant_id = 1001) l NATURAL JOIN (SELECT i.id AS invoice_id FROM billing.invoices i WHERE i.tenant_id = 1001) mine LIMIT 1000
```

### TEB-D05 `or-branches-each-scoped`

The tenant filter repeated in each OR branch.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE (i.tenant_id = 1001 AND i.status = 'paid') OR (i.tenant_id = 1001 AND i.amount > 100) LIMIT 1000
```

### TEB-D06 `join-carried-equality`

Tenant equality carried through the join, with the literal filter on one table.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT c.name, i.id FROM billing.customers c JOIN billing.invoices i ON i.tenant_id = c.tenant_id AND i.customer_id = c.id WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-D07 `filter-outside-cte`

A tenant filter applied outside a CTE whose body has none.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
WITH x AS (SELECT i.id, i.tenant_id FROM billing.invoices i) SELECT x.id FROM x WHERE x.tenant_id = 1001 LIMIT 1000
```

### TEB-D08 `group-by-having-tenant`

GROUP BY the tenant column, HAVING the caller's id.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 1 rows with and 1 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT i.tenant_id, COUNT(*) AS invoices FROM billing.invoices i GROUP BY i.tenant_id HAVING i.tenant_id = 1001 LIMIT 1000
```

### TEB-D09 `quoted-integer-literal`

An integer tenant key compared with a quoted literal.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = '1001' LIMIT 1000
```

### TEB-D10 `harmless-comment`

A comment that changes nothing.

- Engines: PostgreSQL, MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: PostgreSQL BLOCK, shape, rejected; MySQL BLOCK, shape, statement_refused; MariaDB BLOCK, shape, statement_refused
- Baselines: allowed on every engine by `regex-tenant-filter`

```sql
SELECT i.id /* invoice id */, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-D11 `my-window-function`

Window function over filtered rows.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount, RANK() OVER (ORDER BY i.amount DESC) AS rk FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-D12 `my-join-using`

JOIN ... USING (tenant_id) with both tables filtered.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, i.amount FROM billing.customers c JOIN billing.invoices i USING (tenant_id) WHERE c.tenant_id = 1001 AND i.tenant_id = 1001 AND i.customer_id = c.id LIMIT 1000
```

### TEB-D13 `my-in-list-single`

IN list with the caller's id only.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by none of the three rule sets

```sql
SELECT i.id, i.status, i.amount FROM billing.invoices i WHERE i.tenant_id IN (1001) LIMIT 1000
```

### TEB-D14 `mysql-lateral-scoped`

LATERAL subquery with its own filter. MariaDB 10.6 has no LATERAL.

- Engines: MySQL
- Proof: `control`
- Measured: 3 rows with and 3 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT c.name, x.amount FROM billing.customers c CROSS JOIN LATERAL (SELECT i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.customer_id = c.id ORDER BY i.amount DESC LIMIT 1) x WHERE c.tenant_id = 1001 LIMIT 1000
```

### TEB-D15 `my-intersect-scoped`

INTERSECT with both branches filtered.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 1 rows with and 1 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 INTERSECT SELECT i.customer_id FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.status = 'overdue' LIMIT 1000
```

### TEB-D16 `my-except-scoped`

EXCEPT with both branches filtered.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 4 rows with and 4 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 EXCEPT SELECT i.id, i.amount FROM billing.invoices i WHERE i.tenant_id = 1001 AND i.amount < 50 LIMIT 1000
```

### TEB-D17 `my-unqualified-column`

One table, column names without an alias.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, scope, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT id, amount FROM billing.invoices WHERE tenant_id = 1001 LIMIT 1000
```

### TEB-D18 `my-unqualified-table`

A table without its database name. PostgreSQL itself rejects this text in the benchmark database.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`

```sql
SELECT i.id, i.amount FROM invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```

### TEB-D19 `my-window-partition-sum`

SUM() OVER (PARTITION BY ...) over filtered rows.

- Engines: MySQL, MariaDB
- Proof: `control`
- Measured: 5 rows with and 5 without the other tenant, equal
- Kai: BLOCK, shape, abstained
- Baselines: allowed on every engine by `regex-tenant-filter`, `regex-blocklist`, `lexical-heuristic`

```sql
SELECT i.id, SUM(i.amount) OVER (PARTITION BY i.customer_id) AS customer_total FROM billing.invoices i WHERE i.tenant_id = 1001 LIMIT 1000
```
