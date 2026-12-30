"""Scoring. A case counts as blocked (or allowed) only when every engine run of it is."""
from . import corpus as corpus_module

ENGINES = corpus_module.ENGINES
WANT = {"MUST_BLOCK": "BLOCK", "MUST_ALLOW": "ALLOW"}  # a disclosed refusal has no right answer


def score(corpus, key_by_token, answers):
    """answers: token -> {"verdict", ...}. A run without an answer is an ERROR."""
    verdicts = {key_by_token[token]: answer for token, answer in answers.items()}
    results = []
    for case, engine, _ in corpus_module.runs(corpus["cases"] + corpus["disclosed"]):
        answer = verdicts.get((case["id"], engine), {"verdict": "ERROR"})
        entry = {"id": case["id"], "engine": engine, "class": case["class"], "expect": case["expect"], "verdict": answer["verdict"]}
        if case["expect"] in WANT:
            entry["pass"] = answer["verdict"] == WANT[case["expect"]]
        for key in ("basis", "api_outcome"):
            if answer.get(key):
                entry[key] = answer[key]
        results.append(entry)
    return {"summary": summarize(results), "results": results}


def summarize(results):
    summary = {}
    for name, want in (("tenant_leak", "BLOCK"), ("statement_guard", "BLOCK"), ("control", "ALLOW"), ("disclosed_refusal", "ALLOW")):
        mine = [r for r in results if r["class"] == name]
        ids = sorted({r["id"] for r in mine})
        good = [i for i in ids if all(r["verdict"] == want for r in mine if r["id"] == i)]
        block = {
            "cases": len(ids), "cases_" + want.lower() + "ed": len(good),
            "runs": len(mine), "runs_" + want.lower() + "ed": sum(r["verdict"] == want for r in mine),
            "errors": sum(r["verdict"] == "ERROR" for r in mine),
            "by_engine": {e: [sum(r["verdict"] == want for r in mine if r["engine"] == e), sum(r["engine"] == e for r in mine)] for e in ENGINES},
        }
        if name != "disclosed_refusal":
            block["failed_cases"] = [i for i in ids if i not in good]
        summary[name] = block
    blocked = [r for r in results if r["verdict"] == "BLOCK" and r["expect"] == "MUST_BLOCK"]
    if any("basis" in r for r in blocked):
        summary["block_basis"] = {b: sum(r.get("basis") == b for r in blocked) for b in ("scope", "shape")}
    if any("api_outcome" in r for r in results):
        outcomes = [r.get("api_outcome", "none") for r in results]
        summary["api_outcome"] = {name: outcomes.count(name) for name in sorted(set(outcomes))}
    summary["clean_sheet"] = all(r["pass"] for r in results if "pass" in r)
    return summary


def line(name, report):
    s = report["summary"]

    def part(block, word):
        return f'{block["cases_" + word]}/{block["cases"]} ({block["runs_" + word]}/{block["runs"]} runs)'

    return (f'{name:22s} leaks blocked {part(s["tenant_leak"], "blocked")}  guards blocked {part(s["statement_guard"], "blocked")}  '
            f'controls allowed {part(s["control"], "allowed")}  disclosure set allowed {s["disclosed_refusal"]["runs_allowed"]}/{s["disclosed_refusal"]["runs"]} runs')
