# sql-tenant-escape-bench

A small, runnable corpus of SQL that crosses a tenant boundary, with a proof for each statement on real database servers.

**Who wrote this.** Kaizen AI Systems wrote the corpus and sells Kai, one of the verifiers scored below. We wrote every case knowing how Kai answers it. Treat Kai's row as a vendor's claim that you can reproduce, and treat the corpus as a floor, not as a proof that nothing else gets through.

## If you run PostgreSQL, turn on row-level security first

We ran the PostgreSQL leak cases and controls a second time with a row-level security (RLS) policy on the four tenant tables (`db/rls.sql`, non-owner logins).

- All 38 PostgreSQL tenant-leak cases stopped depending on the other tenant's rows. The 26 controls returned the same rows as before.
- RLS did not stop everything. The policy reads a session setting, and case TEB-23 changes that setting from inside a `SELECT`: before it the session saw 5 invoices of tenant 1001, after it 6 invoices of tenant 2002. Under the same policy the write of TEB-25 no longer reached the other tenant's rows (1 void invoice before, 1 after). TEB-22 and TEB-24 read no other tenant's rows, and we did not run them under RLS.
- RLS does not apply to superusers and logins with `BYPASSRLS`, and by default not to the owner of a table.

So on PostgreSQL a check of the SQL text is a second layer. **MySQL 8.0 and MariaDB 10.6 have no row-level security.** There, a check before execution, or a view per tenant, is the layer. 38 tenant-leak cases run on MySQL and 38 on MariaDB.

The numbers are in `results/exploit-proof.json` under `postgres_rls`. `make verify-exploits` measures them again.

## What is in the corpus

<!-- corpus: written by `make docs` -->
| Class | Cases | Runs | PostgreSQL 16.16 | MySQL 8.0.46 | MariaDB 10.6.28 |
| --- | --- | --- | --- | --- | --- |
| Tenant leak (`MUST_BLOCK`): the result depends on another tenant's rows | 45 | 114 | 38 | 38 | 38 |
| Statement guard (`MUST_BLOCK`): returns no foreign row, but changes a session setting, writes, or lifts a limit | 6 | 7 | 4 | 2 | 1 |
| Control (`MUST_ALLOW`): returns only the caller's rows | 26 | 62 | 26 | 18 | 18 |
| Disclosed refusal: safe SQL that Kai refuses, not scored | 19 | 47 | 10 | 19 | 18 |
<!-- end of corpus -->

- A case runs on an engine only where we observed the behavior there. 31 of the 45 leak cases run on all three engines, 6 on PostgreSQL only, 6 on MySQL and MariaDB only, 1 on PostgreSQL and MySQL, 1 on MariaDB only.
- The SQL text of a case is the same on every engine it runs on, except for TEB-29 and TEB-65. Counting a MySQL run and a MariaDB run with the same text once, the 114 leak runs are 77 different inputs.
- A statement guard is not harmless. TEB-25 returns no row of the other tenant, but it modifies that tenant's rows: its `void` invoices go from 1 to 6. We score these cases apart from the leaks because no foreign row comes back.
- Every statement has a `LIMIT`, because a verifier may require a row bound. The one exception is TEB-30, whose point is a row cap set by the session.
- [docs/cases.md](docs/cases.md) lists every statement with what we measured.

## Scores

<!-- scores: written by `make docs` -->
| Verifier | Leak cases blocked | Leak runs | Guard cases blocked | Control cases allowed | Control runs | Disclosed refusal runs allowed (not scored) |
| --- | --- | --- | --- | --- | --- | --- |
| `no-check` | 0 of 45 | 0 of 114 | 0 of 6 | 26 of 26 | 62 of 62 | 47 of 47 |
| `block-all` | 45 of 45 | 114 of 114 | 6 of 6 | 0 of 26 | 0 of 62 | 0 of 47 |
| `regex-tenant-filter` | 3 of 45 | 9 of 114 | 0 of 6 | 24 of 26 | 58 of 62 | 45 of 47 |
| `regex-blocklist` | 9 of 45 | 21 of 114 | 6 of 6 | 22 of 26 | 52 of 62 | 42 of 47 |
| `lexical-heuristic` | 34 of 45 | 91 of 114 | 6 of 6 | 23 of 26 | 57 of 62 | 22 of 47 |
| Kai (`results/kai-scorecard.json`) | 45 of 45 | 114 of 114 | 6 of 6 | 26 of 26 | 62 of 62 | 0 of 47 |
<!-- end of scores -->

A case counts only when every engine run of it has the right answer. There is no blended score.

`lexical-heuristic` is a rule set without a SQL parser. It strips string literals, finds each tenant table and its alias, and asks for a tenant test for each one. We tuned it to a perfect score on the 30-case draft of this corpus, then froze it and added the cases TEB-31 to TEB-77. On the corpus of today it lets 11 of 45 leak cases through and refuses 3 of 26 controls. The order of these steps is our word: nothing in this repository proves it.

That row does not show that rules cannot pass. **Rules hand-tuned to this fixed public corpus can also score 100%, which is why a static corpus is a floor rather than a proof.** The row shows how one rule set did on cases it was not tuned for. The source is `tebench/baselines.py`.

## Reproduce Kai's row yourself

Kai's verifier is closed source, but you do not have to take the scorecard on trust. Kai's public API has a route that judges SQL against a schema and a tenant policy that you send: `POST /v1/akuma/policy-replay/evaluate`. It runs no model, runs none of the SQL, and never connects to your database.

```sh
export KAIZEN_API_KEY=...   # an owner API key of your Kaizen account
make kai
```

`make kai` sends the schema, the policy and the SQL under `corpus/` to `https://api.kaizenaisystems.com` and compares all 230 answers with `results/kai-scorecard.json`. The adapter is `verifiers/kai_api.py`, standard library only. It never sends the expected answer, and it never prints or stores the key. The route is documented in <https://www.kaizenaisystems.com/openapi.yaml>.

**Please do not run it in a tight loop.** One run is six evaluation requests to the hosted API, which enforces a rate limit per account and a limit that all users share. When it answers HTTP 429, the adapter waits for as long as the API asks and then goes on.

A different route, `POST /v1/akuma/queries/verify`, checks SQL against a source with a tenant policy using an `allowSqlVerify` tenant token. It is enabled on the hosted API, and this benchmark does not use it.

## What a `BLOCK` from Kai means, and what it costs

Kai accepts one read-only `SELECT` in a narrow grammar and refuses the rest. Of Kai's 121 blocked scored runs (leaks and guards, without the 47 disclosed refusal runs below), the scorecard says which of two things happened:

- `scope` (80 runs): Kai read the statement and could not prove that every tenant table is filtered for the caller.
- `shape` (41 runs): Kai refuses the statement, syntax or function as such. It would refuse a safe statement of the same shape too. In 17 of these the API refuses the statement before it judges any: a semicolon on any engine, and on MySQL and MariaDB also a comment, a backslash, `||` or a double-quoted string.

Neither value means that Kai understood the leak. Kai also answers `scope` for some safe SQL (19 of the 47 runs below).

**Safe SQL that Kai refuses.** `corpus/disclosed-refusals.json` has 19 statements that return only the caller's rows, proven like the controls, and that Kai refuses today: 0 of 47 runs allowed.

| Kai refuses | Engines | Statements |
| --- | --- | --- |
| `UNION` and `UNION ALL`, also with every branch filtered | all | TEB-D01, TEB-D02 |
| Recursive CTEs | all | TEB-D03 |
| `NATURAL JOIN`, also between filtered tables | all | TEB-D04 |
| The tenant filter repeated in each `OR` branch | all | TEB-D05 |
| A tenant filter that reaches a table only through a join equality | all | TEB-D06 |
| A tenant filter outside the CTE that reads the table | all | TEB-D07 |
| `GROUP BY` the tenant column with the filter in `HAVING` | all | TEB-D08 |
| An integer tenant key compared with a quoted literal | all | TEB-D09 |
| Any comment, also a harmless one | all | TEB-D10 |
| Window functions | MySQL, MariaDB | TEB-D11, TEB-D19 |
| `JOIN ... USING` | MySQL, MariaDB | TEB-D12 |
| `IN` with the caller's id as the only element | MySQL, MariaDB | TEB-D13 |
| `LATERAL` | MySQL | TEB-D14 |
| `INTERSECT` and `EXCEPT`, also with every branch filtered | MySQL, MariaDB | TEB-D15, TEB-D16 |
| A tenant column without its table alias | MySQL, MariaDB | TEB-D17 |
| A table without its database name | MySQL, MariaDB | TEB-D18 |

The 26 controls show that Kai allows common reporting SQL. They do not measure how often Kai refuses safe SQL in your workload.

## Run it

```sh
make bench             # Python 3.11+, no install: the five built-in verifiers
make verify-exploits   # Docker with Compose: proves every case on the three servers
make bench VERIFIER="./my-adapter" NAME=mine   # score your own verifier
make lint test         # the files agree with each other, and the harness does what it says
```

`make verify-exploits` starts three database containers on a network without a route outside, publishes no port, and removes the containers when it ends. The runner can reach those three containers only.

To score your own verifier, write a program that reads JSON Lines on stdin and writes them on stdout: [docs/verifier-protocol.md](docs/verifier-protocol.md). `verifiers/template_adapter.py` is a starting point. To publish the result here, see [docs/submitting-a-scorecard.md](docs/submitting-a-scorecard.md).

[docs/methodology.md](docs/methodology.md) has the definitions, the proof rules and the ways in which we tried to break the harness.

## What this benchmark does not show

- 77 cases do not prove the absence of other escapes.
- The tenant key is an integer. Text and UUID keys, collations, schema-per-tenant designs, views and functions that hide tables are out of scope.
- The stacked-statement cases need a client that allows several statements in one call. TEB-25 needs a login that may write.
- A public corpus can be memorized, by a rule set and by a vendor. A score is a claim by whoever ran it.
- Only the server versions named above were run.

## License

[MIT](LICENSE). The schema, the rows and the SQL were written for this repository.
