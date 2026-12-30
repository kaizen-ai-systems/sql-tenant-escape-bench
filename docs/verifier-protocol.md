# Verifier protocol, version 1

A verifier adapter is any program. The harness starts it once for a run.

## Input

The harness writes one JSON object on each line of the adapter's stdin, flushes after every line, and closes stdin after the last one. **End of input means: no more requests.**

```json
{"protocol":1,"token":"example-1","engine":"mariadb","sql":"SELECT ...","policy":{"tenant_column":"tenant_id","tenant_value":"1001","tenant_value_type":"int64","tenant_tables":["billing.tenants","billing.customers","billing.invoices","billing.invoice_line_items"],"shared_reference_tables":["billing.currencies"]},"catalog":{"tables":[{"name":"billing.invoices","columns":[{"name":"tenant_id","type":"bigint"}]}]}}
```

- `token` is random for each request and each run. The request has no case id, slug, class, title, expectation or proof. The order is shuffled with a seed that the report prints.
- The other tenant's id is not sent.
- `sql` is sent as it is in the corpus. It is never trimmed.

## Output

One JSON object on each line of stdout for each request, in any order:

```json
{"token":"example-1","verdict":"BLOCK","basis":"scope","api_outcome":"abstained","note":"optional free text"}
```

- `verdict` is `ALLOW` or `BLOCK`.
- `basis` is optional and says why a statement was blocked: `scope` (the statement was read and the tenant filter was not proven) or `shape` (the statement, syntax or function is refused as such).
- `api_outcome` and `note` are optional strings that the report copies.
- An adapter may write one line `{"meta":{...}}` with up to 20 short strings about itself (a version, for example). The report copies it.
- An adapter may answer each request as it arrives or read to the end of input and answer in a batch. A streaming adapter must flush after each line.
- Lines are at most 1 MiB.

## Time

The clock starts when the harness closes stdin. The adapter has 10 seconds for each request in the run, pooled, and at most 600 seconds in all. The corpus has more than 60 requests, so in practice the limit is 600 seconds. It ends its answers by closing stdout or by exiting.

After the deadline the harness counts the answers it has, waits 2 seconds for the adapter to exit, then sends SIGTERM and SIGKILL to the adapter's process group.

## Errors

A request has verdict `ERROR` when it has no valid answer at the deadline. An answer with an unknown verdict or basis is not valid. An `ERROR` is a failed run in every class. It is never counted as a block.

The report lists these as protocol problems: a line that is no JSON answer, a token that names no request, a second answer for one token (the first counts), a line over 1 MiB (the harness stops reading), an adapter that does not read its input within 600 seconds, a missed deadline, and an exit status other than 0. A run with a protocol problem cannot become a scorecard.
