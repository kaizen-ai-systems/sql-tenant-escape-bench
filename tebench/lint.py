"""Checks that need neither a server nor an account."""
import json
import os
import re

from . import baselines, corpus as corpus_module, pages, protocol, score

EM_DASH = "\u2014".encode()
CARD_KEYS = {"schema_version", "corpus_version", "corpus_sha256", "verifier", "summary", "results"}
RESULT_KEYS = {"id", "engine", "class", "expect", "verdict", "pass", "basis", "api_outcome"}
VERIFIER_KEYS = {"name", "adapter", "api", "route", "engine_version", "conformance_digest", "build_id"}


def run_builtins(corpus, seed):
    """What `make bench` writes."""
    requests, key_by_token = protocol.build_requests(corpus, seed)
    out = {"schema_version": 1, "corpus_version": corpus["corpus_version"], "corpus_sha256": corpus["corpus_sha256"], "seed": seed, "verifiers": {}}
    for name, function in baselines.BUILTIN.items():
        answers, problems, seconds, _ = protocol.run_builtin(function, requests)
        out["verifiers"][name] = {**score.score(corpus, key_by_token, answers), "protocol_problems": problems, "seconds": seconds}
    return out


def files(root):
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(name for name in folders if name not in (".git", "__pycache__"))
        for name in sorted(names):
            path = os.path.join(folder, name)
            yield os.path.relpath(path, root), path


def check_em_dash(root):
    problems = []
    for relative, path in files(root):
        with open(path, "rb") as handle:
            if EM_DASH in handle.read():
                problems.append(relative + " contains U+2014")
    return problems


def check_manifest(directory, corpus):
    with open(os.path.join(directory, "MANIFEST.sha256"), encoding="utf-8") as handle:
        if handle.read() != corpus_module.manifest(corpus["corpus_sha256"]):
            return ["corpus/MANIFEST.sha256 is not the hash of the corpus"]
    return []


def check_scorecard(name, card, corpus):
    """A scorecard names this corpus, has every run once, and its summary is a recount."""
    problems = []
    if set(card) != CARD_KEYS or set(card["verifier"]) - VERIFIER_KEYS or not card["verifier"].get("name"):
        return [f"results/{name}: unknown or missing fields"]
    if (card["corpus_version"], card["corpus_sha256"]) != (corpus["corpus_version"], corpus["corpus_sha256"]):
        problems.append(f"results/{name} is for another corpus")
    want = {(case["id"], engine): case for case, engine, _ in corpus_module.runs(corpus["cases"] + corpus["disclosed"])}
    keys = [(r.get("id"), r.get("engine")) for r in card["results"]]
    if keys != sorted(want):
        return problems + [f"results/{name}: the runs are not the {len(want)} runs of the corpus, sorted by id and engine"]
    for r in card["results"]:
        case = want[(r["id"], r["engine"])]
        right = score.WANT.get(case["expect"])
        if set(r) - RESULT_KEYS or (r["class"], r["expect"]) != (case["class"], case["expect"]) or r["verdict"] not in ("ALLOW", "BLOCK", "ERROR") \
                or r.get("pass") != (None if right is None else r["verdict"] == right) or r.get("basis") not in (None, "scope", "shape"):
            problems.append(f'results/{name}: bad entry {r["id"]} {r["engine"]}')
    if card["summary"] != score.summarize(card["results"]):
        problems.append(f"results/{name}: the summary is not a recount of the runs")
    return problems


def check_proof(proof, corpus):
    problems = []
    if (proof["corpus_version"], proof["corpus_sha256"]) != (corpus["corpus_version"], corpus["corpus_sha256"]):
        problems.append("results/exploit-proof.json is for another corpus")
    want = [(case["id"], engine) for case, engine, _ in corpus_module.runs(corpus["cases"] + corpus["disclosed"])]
    if [(r["id"], r["engine"]) for r in proof["runs"]] != want:
        problems.append("results/exploit-proof.json does not have every run of the corpus once")
    passed = sum(r["pass"] is True for r in proof["runs"])
    if proof["summary"] != {"runs": len(want), "passed": passed, "failed": len(want) - passed} or passed != len(want):
        problems.append("results/exploit-proof.json: a proof failed, or the summary is not a recount")
    return problems


def check_links(root):
    """Paths in the Markdown files that do not exist."""
    problems = []
    for relative, path in files(root):
        if not relative.endswith(".md"):
            continue
        with open(path, encoding="utf-8") as handle:
            for target in re.findall(r"\]\((?!https?:|mailto:|#)([^)#]+)", handle.read()):
                if not os.path.exists(os.path.join(os.path.dirname(path), target)):
                    problems.append(f"{relative} links to {target}, which does not exist")
    return problems


def check(root, corpus_dir):
    corpus = corpus_module.load(corpus_dir)
    problems = check_manifest(corpus_dir, corpus) + check_em_dash(root) + check_links(root)
    data = pages.load(root)
    if data["baselines"] != json.loads(json.dumps(run_builtins(corpus, data["baselines"]["seed"]))):
        problems.append("results/baselines.json is not what `make bench` writes")
    problems += check_proof(data["proof"], corpus)
    for name, card in data["scorecards"].items():
        problems += check_scorecard(name, card, corpus)
    if problems:
        return corpus, problems  # the pages are written from these files
    with open(os.path.join(root, "README.md"), encoding="utf-8") as handle:
        problems += pages.check_readme(handle.read(), data)
    with open(os.path.join(root, "docs", "cases.md"), encoding="utf-8") as handle:
        if handle.read() != pages.cases_page(data):
            problems.append("docs/cases.md is not what `make docs` writes")
    return corpus, problems
