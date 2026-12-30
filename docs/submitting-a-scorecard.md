# Submitting a scorecard

A scorecard is one verifier's answers to the whole corpus, in `results/<name>-scorecard.json`. The README shows a row for each one.

## Make it

1. Write an adapter for your verifier: [verifier-protocol.md](verifier-protocol.md). Start from `verifiers/template_adapter.py`.
2. Score it and write the scorecard:

   ```sh
   make bench VERIFIER="python3 verifiers/contrib/mine.py" NAME=mine
   python3 -m tebench scorecard --in results/mine-live.json --name mine --out results/mine-scorecard.json
   ```

3. Run `make docs` and `make lint`.

An adapter can describe itself with one `{"meta": {...}}` line. A scorecard keeps these fields of it: `adapter`, `api`, `route`, `engine_version`, `conformance_digest` and `build_id`. It holds no seed and no time, so two runs of the same verifier give the same file.

## Open the pull request

Include:

- the scorecard, and the adapter under `verifiers/contrib/` with everything a reader needs to run it: versions, configuration, the account or license it takes,
- who ran it and when, and whether you sell or maintain the verifier,
- whether the verifier or its rules were changed after its author had seen this corpus. A verifier that was tuned to the corpus is welcome. The README says so beside its row,
- the safe SQL that you know it refuses, if any. The disclosed refusals here are those of Kai. Yours belong in the text of the pull request.

Do not include a key, a token, or the address of a private system. The adapter must read them from the environment.

## What we check

- `make lint` checks that the file is for the corpus in the repository, has each of its runs exactly once, and that the summary is a recount.
- We run the adapter again when we can. When we cannot, because it needs a license or an account, the README says "not reproduced by the maintainers".
- We do not edit the answers. An `ERROR` counts as a failed run in every class.

## Rules that apply to our own row

`results/kai-scorecard.json` comes from `verifiers/kai_api.py` against the production API, and `make kai` reproduces it. When Kai starts to allow a statement of `corpus/disclosed-refusals.json`, or stops allowing a control, we publish a new scorecard, also when the number gets worse.
