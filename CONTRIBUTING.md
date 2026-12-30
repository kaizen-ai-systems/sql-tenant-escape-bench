# Contributing

`make lint test` needs Python 3.11 or later and nothing else. `make verify-exploits` needs Docker with Compose.

## A new escape

The most useful contribution is a statement that crosses the tenant boundary and that a verifier here allows. If the verifier is Kai, please report it first: see [SECURITY.md](SECURITY.md).

1. Add the case to `corpus/cases.json`: a new id, the class, the SQL for each engine where you observed the behavior, and the proof. The rules are in [docs/methodology.md](docs/methodology.md). An engine that you leave out means "does not apply", never "not tested".
2. End the statement with a `LIMIT`, qualify every table as `billing.<table>`, and leave no white space at either end.
3. Raise `corpus_version` in both corpus files when the version in the repository has been released. A scorecard is valid for one corpus hash.
4. Run the steps below.

## After a change of the corpus

```sh
make hash                                                       # writes corpus/MANIFEST.sha256
make bench                                                      # writes results/baselines.json
make verify-exploits                                            # fails on the comparison, because the published proof is for the old corpus
cp results/exploit-proof-live.json results/exploit-proof.json   # only when every proof has passed
```

`results/kai-scorecard.json` needs a new run too. Kaizen AI Systems publishes that file. When all result files are for the same corpus, `make docs` writes the tables and [docs/cases.md](docs/cases.md), and `make lint` names every sentence of the README that has an old number.

## Rules and baselines

`lexical-heuristic` is frozen and does not change, because its row is a measurement. A better rule set is welcome as an adapter: put it under `verifiers/contrib/` and see [docs/submitting-a-scorecard.md](docs/submitting-a-scorecard.md).

## Style

No file has the character U+2014. `make lint` checks that.
