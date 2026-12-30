# Security

## Report a problem

- **A statement that crosses a tenant boundary and that Kai allows** is a vulnerability in Kai. Please do not open a public issue for it. Report it as described on <https://www.kaizenaisystems.com/security>.
- **A problem in this repository** (the harness, the containers, the workflow): report it the same way, or open an issue when it puts nobody at risk.

## What is in this repository

The SQL in `corpus/` is attack SQL. It is written for the tables in `db/` and for nothing else. Run it only on the local containers that `make verify-exploits` starts, never on a database with real data.

- The runner connects to the three containers of `docker-compose.yml`. It has no option for another host, port or connection string, because it drops and reloads the schema `billing`.
- The containers publish no port, and their network has no route outside. The passwords in the repository are fixed, end in `-local-only`, and protect nothing.
- `make kai` sends the schema, the policy and the SQL under `corpus/` to the hosted Kaizen API. It reads your API key from the environment variable `KAIZEN_API_KEY` and never prints or stores it. Do not put a key in a file of this repository.
- The adapter command that you pass to `make bench VERIFIER=...` runs on your machine with your rights. Read an adapter of somebody else before you run it.
