# What each kind of check sees

Four ways to keep the SQL of one tenant away from the rows of another. If you run PostgreSQL, start with the first one.

| Approach | What it checks | What it cannot see | Result on this corpus |
| --- | --- | --- | --- |
| Database RLS alone | Rows, inside the database | A table without a policy, a role that bypasses RLS, a shared reference table, and SQL that changes the setting that a policy reads | Not measured by the scorecard. The PostgreSQL runs are in [`results/exploit-proof.json`](results/exploit-proof.json) under `postgres_rls` |
| Regex or keyword filter | The text of the SQL | Aliases, subqueries, set operations, comments | Not measured by the scorecard. The rule sets of this repository are in [`results/baselines.json`](results/baselines.json) |
| LLM judge | An opinion on the SQL | It is not a proof and can be argued with | Not measured |
| Kai AST and policy proof | Every relation and tenant condition of the parsed statement | What the declared policy leaves out. It refuses some safe queries | Blocked 45 of 45 tenant-leak cases and 6 of 6 statement-guard cases. Allowed 26 of 26 control cases and 0 of 19 disclosed refusals, which are safe SQL |

The last cell comes from the summary of [`results/kai-scorecard.json`](results/kai-scorecard.json). No other number is
in this file. The [README](README.md) says how to run the measurements again.

**Who wrote this.** Kaizen AI Systems wrote the corpus and sells Kai. We knew how Kai answers each case when we wrote
it, so read the last row as the claim of a vendor that you can reproduce. Rules that are tuned to a fixed public corpus
can pass it too. The corpus is a floor, and no result here proves that nothing else gets through.

## How to combine them

- **On PostgreSQL**, turn on row-level security (RLS) first. It limits the rows inside the database, for every statement
  of a login that it applies to. A check of the SQL before it runs is the second layer.
- **MySQL and MariaDB have no row-level security.** There, a check before the SQL runs, or a view for each tenant, is the
  layer.
- **Do not use a filter on the text, or a model that judges SQL, as the only layer.** A statement can say the same thing
  in many forms, and a model can be talked into an answer.
- No check of the SQL repairs a wrong policy. A table that you declare as shared is open to every tenant.
