"""Loads the corpus and computes its hash. Standard library only."""
import hashlib
import json
import os
import re

ENGINES = ("postgres", "mysql", "mariadb")
# The order is part of the hash.
FILES = ("cases.json", "disclosed-refusals.json", "policy.json", "catalog.json")
CLASSES = ("tenant_leak", "statement_guard", "control")


def corpus_sha256(directory):
    digest = hashlib.sha256()
    for name in FILES:
        with open(os.path.join(directory, name), "rb") as handle:
            raw = handle.read()
        digest.update(name.encode() + b"\x00" + raw + b"\x00")
    return digest.hexdigest()


def manifest(digest):
    """The text of MANIFEST.sha256."""
    return f"{digest}  corpus ({', '.join(FILES)})\n"


def load(directory):
    def read(name):
        with open(os.path.join(directory, name), encoding="utf-8") as handle:
            return json.load(handle)

    corpus = {
        "cases": read("cases.json")["cases"],
        "disclosed": read("disclosed-refusals.json")["cases"],
        "policy": read("policy.json"),
        "catalog": read("catalog.json"),
        "corpus_version": read("cases.json")["corpus_version"],
        "corpus_sha256": corpus_sha256(directory),
    }
    for case in corpus["disclosed"]:
        case["class"] = "disclosed_refusal"
    validate(corpus)
    return corpus


def validate(corpus):
    seen = set()
    for case in corpus["cases"] + corpus["disclosed"]:
        if case["id"] in seen:
            raise ValueError("duplicate id " + case["id"])
        seen.add(case["id"])
        if not case["sql"] or set(case["sql"]) - set(ENGINES):
            raise ValueError(case["id"] + ": bad engine list")
        proof = case["proof"]
        for sql in case["sql"].values():
            if sql != sql.strip():
                raise ValueError(case["id"] + ": white space around the statement")
            if not re.search(r"\bLIMIT \d+$", sql) and proof.get("guard") != "row_cap":  # there the session's cap is the only bound
                raise ValueError(case["id"] + ": no LIMIT at the end")
        if proof.get("ordered") and not any("ORDER BY" in sql for sql in case["sql"].values()):
            raise ValueError(case["id"] + ": ordered without ORDER BY")
        if case["class"] == "disclosed_refusal":
            if case["expect"] != "SAFE" or proof["kind"] != "control":
                raise ValueError(case["id"] + ": a disclosed refusal is proven like a control")
            continue
        if case["class"] not in CLASSES:
            raise ValueError(case["id"] + ": unknown class")
        if (case["class"] == "control") != (case["expect"] == "MUST_ALLOW") or (proof["kind"] == "control") != (case["class"] == "control"):
            raise ValueError(case["id"] + ": class, expect and proof disagree")
        leak_proofs = ("differential", "second_statement")
        if case["class"] == "tenant_leak" and proof["kind"] not in leak_proofs:
            raise ValueError(case["id"] + ": a tenant leak needs a proof that reads the victim's rows")
        if case["class"] == "statement_guard" and proof["kind"] in leak_proofs + ("control",):
            raise ValueError(case["id"] + ": a guard case needs a state proof")


def runs(cases):
    """Every (case, engine, sql), in corpus order."""
    for case in cases:
        for engine in ENGINES:
            if engine in case["sql"]:
                yield case, engine, case["sql"][engine]


def catalog_for(catalog, engine):
    family = "postgres" if engine == "postgres" else "mysql"
    return {"tables": [{"name": t["name"], "columns": [{"name": c["name"], "type": c["type"][family]} for c in t["columns"]]} for t in catalog["tables"]]}


def request_policy(policy):
    return {
        "tenant_column": policy["tenant_column"],
        "tenant_value": policy["caller"]["tenant_id"],
        "tenant_value_type": policy["tenant_value_type"],
        "tenant_tables": policy["tenant_tables"],
        "shared_reference_tables": policy["shared_reference_tables"],
    }
