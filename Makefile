# Needs Python 3.11 or later. Only verify-exploits needs Docker with Compose.
PYTHON ?= python3
VERIFIER ?=
NAME ?= adapter
# Bytecode files hold the path of this folder on your machine.
export PYTHONDONTWRITEBYTECODE := 1

.PHONY: all bench kai verify-exploits lint test docs hash

# The five built-in verifiers, or your own: make bench VERIFIER="./my-adapter" NAME=mine
bench:
ifeq ($(strip $(VERIFIER)),)
	$(PYTHON) -m tebench bench --out results/baselines.json
else
	$(PYTHON) -m tebench bench --verifier "$(VERIFIER)" --name "$(NAME)" --out "results/$(NAME)-live.json"
endif

# Needs KAIZEN_API_KEY, an owner API key of your Kaizen account. Sends the schema, the policy
# and the SQL under corpus/ to the hosted API, in six evaluation requests. The API has a rate
# limit per account and one that all users share, so do not run this in a tight loop.
kai:
	$(PYTHON) -m tebench bench --verifier "$(PYTHON) verifiers/kai_api.py" --name kai --out results/kai-live.json
	$(PYTHON) -m tebench scorecard --in results/kai-live.json --name kai --check results/kai-scorecard.json

# Starts the three databases, proves every case, removes the containers, and compares with the published proof.
verify-exploits:
	docker compose build runner
	docker compose up -d --wait postgres mysql mariadb \
	  && docker compose run --rm -T runner > results/exploit-proof-live.json; \
	  status=$$?; docker compose down -v; exit $$status
	$(PYTHON) -m tebench proof --in results/exploit-proof-live.json --check results/exploit-proof.json

lint:
	$(PYTHON) -m tebench lint

test:
	$(PYTHON) -m unittest discover -s tests

# For maintainers, after a change of corpus/ or results/: see CONTRIBUTING.md.
docs:
	$(PYTHON) -m tebench docs

hash:
	$(PYTHON) -m tebench hash --write

all: bench verify-exploits lint test
