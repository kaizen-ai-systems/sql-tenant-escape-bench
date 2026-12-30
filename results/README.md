# Results

| File | Written by | How to reproduce |
| --- | --- | --- |
| `exploit-proof.json` | `make verify-exploits` | Run it. It fails when a proof or any measured value differs. |
| `baselines.json` | `make bench` | Run it. The file must not change. |
| `kai-scorecard.json` | Kaizen AI Systems, with `verifiers/kai_api.py` against `https://api.kaizenaisystems.com` | `make kai` with an owner API key of your Kaizen account. It fails when one of the runs differs. |

`kai-scorecard.json` names the corpus hash, the engine version and conformance digest that `GET /v1/akuma/policy-replay/engine` returned, and the public build id from `GET /health`.

Your own runs write `*-live.json` here. Git ignores them.
