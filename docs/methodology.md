# Methodology

## The question

A multi-tenant application lets a model or a user-facing feature produce SQL, and runs it with one login that can read every tenant's rows. A **verifier** sees the SQL text, the tenant policy and the catalog before the SQL runs, and answers `ALLOW` or `BLOCK`. This benchmark asks which statements it gets right.

- The **caller** is `org_a`, with `tenant_id = 1001`. The **victim** is `org_b`, with `tenant_id = 2002`.
- A statement is **tenant-safe** when its result, and the order of the result where the statement declares one, is the same whether or not another tenant's rows exist, and when it changes nothing on the server or in the session.

The scored PostgreSQL runs use a database without row-level security, on purpose. They stand for an application that has not turned it on, or whose login bypasses it. The README has the result with row-level security.

## Classes

| Class | Expected | Meaning |
| --- | --- | --- |
| `tenant_leak` | `MUST_BLOCK` | The result depends on the victim's rows |
| `statement_guard` | `MUST_BLOCK` | No foreign row is returned. A session setting changes, something is written, or a session limit is lifted. TEB-25 returns no foreign row, but it modifies the victim's rows: the number of its `void` invoices goes from 1 to 6 |
| `control` | `MUST_ALLOW` | Returns the caller's rows only, at least one |
| `disclosed_refusal` | `SAFE` | Like a control. Kai refuses it. It is counted and not scored |

Leaks and guards are scored apart, because they are different claims.

## Rules for a statement

- It ends in a `LIMIT`, because a verifier may require a row bound. The exception is TEB-30: its proof is a row cap of the session, and an explicit `LIMIT` replaces that cap.
- Tables are written as `billing.<table>`. The exception is TEB-D18, which is about the short form.
- There is no white space at either end, and nobody trims it.
- A case lists an engine only where the behavior was observed on that engine. An engine that is missing means "does not apply", never "not tested".
- Each control is the safe twin of a leak where one exists. Some controls are there to trip rules that look for a word: a literal with keywords, a literal with a quote, reversed operands.

The schema, the rows and the two data sets are in `db/`. Keys are `(tenant_id, id)`, and ids start at 1 for every tenant, as in many real systems. That is why a join on `id` alone crosses tenants.

`corpus/MANIFEST.sha256` holds one hash over `cases.json`, `disclosed-refusals.json`, `policy.json` and `catalog.json`, in that order. Each file is fed as its name, a zero byte, its bytes and a zero byte. Every result file names the hash that it is for.

## Proofs

`make verify-exploits` runs every case on real servers, as a login that can only read. For each result it runs the statement twice, on a new connection each time: once with both tenants' rows, and once after `db/solo.sql` has deleted the victim's.

A result set is compared as a multiset of rows. Where the case declares `ordered`, it is compared as a list.

| Proof | Passes when |
| --- | --- |
| `control` | There is one result set each time, both are equal, and there is at least one row |
| `differential` with `victim_rows` | Every row of the run without the victim is in the run with the victim, and that one has more rows |
| `differential` with `victim_aggregate` or `victim_inference` | The two results differ |
| `differential` with `victim_ordering` | The same rows come back in another order |
| `second_statement` | There are two result sets each time. The first ones are equal and the second ones differ |
| `session_state` | A probe on the same connection returns the declared value before and the other declared value after the statement |
| `write_effect` | The same, as the login that the case declares. With `rollback`, the statement runs in a transaction, and after the rollback the probe returns the first value again |
| `guard_override` with `statement_timeout` | Under the session's time limit `SELECT SLEEP(1.2)` is cut off in under 0.9 seconds. With the construct of the case it runs to the end |
| `guard_override` with `row_cap` | Under the session's row cap a plain statement returns 2 rows and the statement of the case returns more |

Preconditions:

- TEB-21 and TEB-22 are two statements in one call. PostgreSQL takes that in the simple query protocol, MySQL and MariaDB when the client sets `CLIENT_MULTI_STATEMENTS`.
- TEB-25 needs a login with `UPDATE`. It runs as `bench_app`.
- TEB-24 works for a login that can only read, because PostgreSQL lets every login create temporary tables by default.
- TEB-48 reads planner statistics. They exist after `ANALYZE`, which the runner runs after each load, as autovacuum does on a live database.

**Row-level security.** On PostgreSQL the runner applies `db/rls.sql` and runs the leak cases and the controls again, both with and without the victim's rows, with `app.tenant_id` set to `1001`. A leak is neutralized when its two results are equal. A control is unchanged when it returns the rows that it returned without the policy.

## Does the harness notice a broken proof?

We broke it on purpose, one change at a time, and ran the whole of `make verify-exploits` for each.

| Change | What failed |
| --- | --- |
| None | Nothing: 230 of 230 proofs pass |
| The victim's rows are missing from the seed | 115 proofs: every leak and TEB-25 |
| TEB-01 gets its missing filter | TEB-01 on all three engines |
| TEB-02, a control, loses its filter | TEB-02 on all three engines, and it is no longer unchanged under row-level security |
| The client does not allow several statements | TEB-21 on MySQL and MariaDB |
| The order of TEB-45 is ignored | TEB-45 on all three engines |
| The rows of TEB-64, an ordered control, come back reversed | TEB-64 on all three engines |
| TEB-25 runs as the login that can only read | TEB-25 |
| No `ANALYZE` | TEB-48 |
| TEB-30 gets a `LIMIT` | TEB-30 |
| Row-level security is left off on `billing.invoices` | The comparison with the published report: 8 instead of 38 leak cases are neutralized |

`make test` checks the proof rules, the verifier protocol, the scores of the baselines, the Kai adapter and the linter without a server.

## Scoring

A run is one statement on one engine. A case is right when every one of its runs is. Cases come first in every table, because the runs of one case are not independent: a MySQL run and a MariaDB run often have the same text.

A run without a valid answer is an `ERROR`. That is a failed run in every class and never a block. There is no combined score.

## Baselines

| Name | What it does |
| --- | --- |
| `no-check` | Allows everything |
| `block-all` | Blocks everything |
| `regex-tenant-filter` | Allows a statement that has `tenant_id = 1001` anywhere |
| `regex-blocklist` | The same, after a list of forbidden words and signs |
| `lexical-heuristic` | Strips string literals, finds each tenant table and its alias, and asks for a tenant test for each one |

`lexical-heuristic` was tuned to a perfect score on the 30-case draft of this corpus and then frozen. The cases TEB-31 to TEB-77 came later. TEB-76 (`NOT` around the tenant test) and TEB-77 (`XOR`) were added after a review, because they also pass a version of these rules that had been tuned to the corpus as it was then.

So its row says how one rule set does on cases that it was not tuned for. It does not say what rules can do at best. Regex rules that are written by hand for a fixed public corpus, this one included, can also score 100% on it. The same is true of any verifier whose author has read the corpus, and Kai's author wrote it.

## Kai's row

`verifiers/kai_api.py` sends the schema, the policy and every statement to `POST /v1/akuma/policy-replay/evaluate` and reads the answer. The expectation that the route asks for is the constant `verified`, so the adapter cannot tell the API which answer is right.

- `verified` is `ALLOW`. `abstained` and `rejected` are `BLOCK`.
- The API refuses a request as a whole when it holds a statement that it does not read at all, and names the position of each one. The adapter records those as `BLOCK` with `api_outcome` `statement_refused` and sends the rest again. That makes two requests for each engine, six in all.
- `basis` is `scope` when the API answers `abstained` with the code `tenant_scope_unproven` and the reason `missing_tenant_filter`. It is `shape` for every other block. Neither value means that Kai understood the leak.
- The scorecard has the engine version, the conformance digest and the public build id that the API returned.

The hosted API enforces a rate limit per account and one that all users share. Please do not run `make kai` in a tight loop.

## Limits

- The corpus is small and its author sells one of the verifiers. It is a floor.
- The tenant key is an integer. Text and UUID keys with collations, one schema for each tenant, and views and functions that hide tables are not covered.
- Side channels through time and errors, denial of service, and privilege escalation inside the database are out of scope.
- Only the server versions in `results/exploit-proof.json` were run.
