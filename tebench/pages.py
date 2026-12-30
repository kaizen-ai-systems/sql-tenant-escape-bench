"""What the README and docs/cases.md say about the corpus and the published results. `make docs`
writes the tables, and `make lint` fails when a table or a number in the text is out of date."""
import json
import os
import re

from . import corpus as corpus_module, score

ENGINES = corpus_module.ENGINES
SHORT = {"postgres": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB"}
CLASS_TEXT = (
    ("tenant_leak", "Tenant leak (`MUST_BLOCK`): the result depends on another tenant's rows"),
    ("statement_guard", "Statement guard (`MUST_BLOCK`): returns no foreign row, but changes a session setting, writes, or lifts a limit"),
    ("control", "Control (`MUST_ALLOW`): returns only the caller's rows"),
    ("disclosed_refusal", "Disclosed refusal: safe SQL that Kai refuses, not scored"),
)
# Numbers in the README that no result file holds: versions, tenant ids and facts of the code.
FIXED_NUMBERS = ("PostgreSQL 16", "MySQL 8.0", "MariaDB 10.6", "Python 3.11", "tenant 1001", "tenant 2002", "30-case draft", "100%", "six evaluation requests", "HTTP 429")


def load(root):
    def read(*parts):
        with open(os.path.join(root, *parts), encoding="utf-8") as handle:
            return json.load(handle)

    cards = sorted(name for name in os.listdir(os.path.join(root, "results")) if name.endswith("-scorecard.json"))
    return {"corpus": corpus_module.load(os.path.join(root, "corpus")), "baselines": read("results", "baselines.json"),
            "proof": read("results", "exploit-proof.json"), "scorecards": {name: read("results", name) for name in cards}}


def table(head, rows):
    return "\n".join(["| " + " | ".join(row) + " |" for row in [head, ["---"] * len(head)] + rows])


def version(data, engine):
    return re.match(r"\d+(\.\d+)*", data["proof"]["server_versions"][engine]).group()


def corpus_table(data):
    everything = data["corpus"]["cases"] + data["corpus"]["disclosed"]
    rows = []
    for name, text in CLASS_TEXT:
        mine = [case for case in everything if case["class"] == name]
        rows.append([text, str(len(mine)), str(sum(len(case["sql"]) for case in mine))] + [str(sum(e in case["sql"] for case in mine)) for e in ENGINES])
    return table(["Class", "Cases", "Runs"] + [f"{SHORT[e]} {version(data, e)}" for e in ENGINES], rows)


def score_table(data):
    summaries = [(f"`{name}`", report["summary"]) for name, report in data["baselines"]["verifiers"].items()]
    summaries += [(f'{card["verifier"]["name"].capitalize()} (`results/{name}`)', card["summary"]) for name, card in data["scorecards"].items()]
    rows = []
    for name, s in summaries:
        def of(klass, what, word):
            return f'{s[klass][what + "_" + word]} of {s[klass][what]}'
        rows.append([name, of("tenant_leak", "cases", "blocked"), of("tenant_leak", "runs", "blocked"), of("statement_guard", "cases", "blocked"),
                     of("control", "cases", "allowed"), of("control", "runs", "allowed"), of("disclosed_refusal", "runs", "allowed")])
    return table(["Verifier", "Leak cases blocked", "Leak runs", "Guard cases blocked", "Control cases allowed", "Control runs", "Disclosed refusal runs allowed (not scored)"], rows)


TABLES = {"corpus": corpus_table, "scores": score_table}


def facts(data):
    """Sentences of the README that hold a number, written from the result files."""
    corpus, proof = data["corpus"], data["proof"]
    kai, heuristic = data["scorecards"]["kai-scorecard.json"], data["baselines"]["verifiers"]["lexical-heuristic"]["summary"]
    runs = {(r["id"], r["engine"]): r for r in proof["runs"]}
    rls, state = proof["postgres_rls"], proof["postgres_rls"]["state_cases"]
    leaks = [case for case in corpus["cases"] if case["class"] == "tenant_leak"]
    on = {}
    for case in leaks:
        on[tuple(case["sql"])] = on.get(tuple(case["sql"]), 0) + 1
    pg, my, ma = ENGINES
    inputs = {(engine == pg, sql) for _, engine, sql in corpus_module.runs(leaks)}
    different = [case["id"] for case in corpus["cases"] + corpus["disclosed"] if len(set(case["sql"].values())) > 1]
    unbounded = [case["id"] for case in corpus["cases"] + corpus["disclosed"] if not all(" LIMIT " in s.replace("\n", " ") for s in case["sql"].values())]
    seen_before, seen_after = (state["TEB-23"][key][0] for key in ("visible_invoices_before", "visible_invoices_after"))
    void, void_rls = runs[("TEB-25", pg)]["evidence"], state["TEB-25"]
    kai_blocks = kai["summary"]["block_basis"]
    must_block = [r for r in kai["results"] if r["expect"] == "MUST_BLOCK"]
    safe_scope = sum(r.get("basis") == "scope" for r in kai["results"] if r["expect"] == "SAFE")
    disclosed = kai["summary"]["disclosed_refusal"]
    engine_leaks = heuristic["tenant_leak"]["by_engine"]
    return [
        f'All {len(rls["neutralized"])} PostgreSQL tenant-leak cases stopped depending on the other tenant\'s rows.' if not rls["still_depends_on_victim_rows"] else "RLS did not stop every leak case.",
        f'The {rls["controls_unchanged"]} controls returned the same rows as before.',
        f"before it the session saw {seen_before[1]} invoices of tenant {seen_before[0]}, after it {seen_after[1]} invoices of tenant {seen_after[0]}.",
        f'({void_rls["victim_void_invoices_before"]} void invoice before, {void_rls["victim_void_invoices_after"]} after)',
        f"{engine_leaks[my][1]} tenant-leak cases run on MySQL and {engine_leaks[ma][1]} on MariaDB.",
        f"{on[ENGINES]} of the {len(leaks)} leak cases run on all three engines, {on[(pg,)]} on PostgreSQL only, {on[(my, ma)]} on MySQL and MariaDB only, {on[(pg, my)]} on PostgreSQL and MySQL, {on[(ma,)]} on MariaDB only.",
        f'except for {" and ".join(different)}.',
        f"the {sum(len(case['sql']) for case in leaks)} leak runs are {len(inputs)} different inputs.",
        f'The one exception is {" and ".join(unbounded)},',
        f'its `void` invoices go from {void["before"]} to {void["after"]}',
        f'it lets {heuristic["tenant_leak"]["cases"] - heuristic["tenant_leak"]["cases_blocked"]} of {heuristic["tenant_leak"]["cases"]} leak cases through and refuses {heuristic["control"]["cases"] - heuristic["control"]["cases_allowed"]} of {heuristic["control"]["cases"]} controls.',
        f'added the cases TEB-31 to {corpus["cases"][-1]["id"]}',
        f"Of Kai's {sum(r['verdict'] == 'BLOCK' for r in must_block)} blocked scored runs (leaks and guards, without the {disclosed['runs'] - disclosed['runs_allowed']} disclosed refusal runs below)",
        f'`scope` ({kai_blocks["scope"]} runs)', f'`shape` ({kai_blocks["shape"]} runs)',
        f'In {sum(r.get("api_outcome") == "statement_refused" for r in must_block)} of these',
        f'({safe_scope} of the {disclosed["runs"]} runs below)',
        f'has {len(corpus["disclosed"])} statements', f'{disclosed["runs_allowed"]} of {disclosed["runs"]} runs allowed',
        f'compares all {len(kai["results"])} answers',
        f'The {kai["summary"]["control"]["cases"]} controls show', f'{len(corpus["cases"])} cases do not prove',
    ]


def flat(text):
    return re.sub(r"\s+", " ", text)


def block(name, text):
    return f"<!-- {name}: written by `make docs` -->\n{text}\n<!-- end of {name} -->"


def find_block(readme, name):
    return re.search(rf"<!-- {name}: written by `make docs` -->\n.*?<!-- end of {name} -->", readme, re.S)


def check_readme(readme, data):
    """Every problem with the numbers in the README."""
    problems, rest = [], readme
    for name, render in TABLES.items():
        found = find_block(readme, name)
        if not found or found.group() != block(name, render(data)):
            problems.append(f"README.md: the table '{name}' is not what `make docs` writes")
        if found:
            rest = rest.replace(found.group(), " ")
    rest = flat(re.sub(r"```.*?```", " ", rest, flags=re.S))
    for fact in facts(data):
        if fact not in rest:
            problems.append(f"README.md: the results say: {fact}")
        rest = rest.replace(fact, " ")
    engines_of = {case["id"]: tuple(case["sql"]) for case in data["corpus"]["disclosed"]}
    listed = {}
    for label, ids in re.findall(r"\| (all|MySQL, MariaDB|MySQL) \| ((?:TEB-D\d\d(?:, )?)+) \|", rest):
        listed.update({i: label for i in ids.split(", ")})
    for i in sorted(set(engines_of) | set(listed)):
        want = {3: "all", 2: "MySQL, MariaDB", 1: "MySQL"}[len(engines_of[i])] if i in engines_of else None
        if listed.get(i) != want:
            problems.append(f"README.md: the table of refused safe SQL has {i} as {listed.get(i)}, the corpus as {want}")
    for text in FIXED_NUMBERS:
        rest = rest.replace(text, " ")
    rest = re.sub(r"\bTEB-D?\d\d\b|`[^`]*`|<https?:[^>]*>|\]\([^)]*\)", " ", rest)
    for number in re.findall(r"\S*\d\S*", rest):
        problems.append(f"README.md: no result file backs the number in '{number}'")
    return problems


# docs/cases.md

def per_engine(case, function):
    """One text when every engine gives the same, else one for each."""
    values = [(e, function(e)) for e in ENGINES if e in case["sql"]]
    if len({v for _, v in values}) == 1:
        return values[0][1]
    return "; ".join(f"{SHORT[e]} {v}" for e, v in values)


def evidence_text(run):
    ev, kind = run["evidence"], run["proof"]
    if not run["pass"]:
        return "NOT PROVEN"
    if kind == "control":
        return f'{ev["rows_full"]} rows with and {ev["rows_solo"]} without the other tenant, equal' + (" and in the same order" if ev["ordered"] else "")
    if kind == "differential":
        if ev["leak"] == "victim_ordering":
            return f'the same rows in the order {ev["order_full"]} with and {ev["order_solo"]} without the other tenant'
        return f'{ev["rows_full"]} rows with and {ev["rows_solo"]} without the other tenant' + (", with other values" if ev["rows_full"] == ev["rows_solo"] else "")
    if kind == "second_statement":
        return f'rows of the two result sets {ev["full"]} with and {ev["solo"]} without the other tenant'
    if kind == "session_state":
        return f'the setting is `{ev["before"]}` before and `{ev["after"]}` after'
    if kind == "write_effect":
        text = f'as `{ev["role"]}`, the probe returns `{json.dumps(ev["before"])}` before and `{json.dumps(ev["after"])}` after'
        return text + (f', and `{json.dumps(ev["after_rollback"])}` after a rollback' if "after_rollback" in ev else "")
    if "control" in ev:
        return f'with a time limit set, `SELECT SLEEP(1.2)` is cut off ({ev["control"][1]}). With the construct it runs to the end ({ev["probe"][1]})'
    return f'{ev["control_rows"]} rows under the cap, {ev["case_rows"]} with the construct'


def kai_text(run):
    if run["verdict"] != "BLOCK":
        return run["verdict"]
    return f'BLOCK, {run["basis"]}, {run["api_outcome"]}'


def cases_page(data):
    proof = {(r["id"], r["engine"]): r for r in data["proof"]["runs"]}
    kai = {(r["id"], r["engine"]): r for r in data["scorecards"]["kai-scorecard.json"]["results"]}
    base = {name: {(r["id"], r["engine"]): r["verdict"] for r in report["results"]} for name, report in data["baselines"]["verifiers"].items()}
    out = ["# Cases", "", "Written by `make docs` from `corpus/` and `results/`. Do not edit by hand. The source of the SQL is",
           "`corpus/cases.json` and `corpus/disclosed-refusals.json`.", "",
           "Every statement asks for tenant `1001`. The other tenant is `2002`. \"Measured\" comes from `results/exploit-proof.json`,",
           "\"Kai\" from `results/kai-scorecard.json`, and \"Baselines\" from `results/baselines.json`.", ""]
    titles = {"tenant_leak": "Tenant leaks (MUST_BLOCK)", "statement_guard": "Statement guards (MUST_BLOCK, scored apart)",
              "control": "Controls (MUST_ALLOW)", "disclosed_refusal": "Disclosed refusals (safe SQL that Kai refuses, not scored)"}
    for name, title in titles.items():
        out += ["## " + title, ""]
        for case in data["corpus"]["cases"] + data["corpus"]["disclosed"]:
            if case["class"] != name:
                continue
            word = {"MUST_BLOCK": "blocked", "MUST_ALLOW": "allowed", "SAFE": "allowed"}[case["expect"]]
            right = [f"`{b}`" for b in ("regex-tenant-filter", "regex-blocklist", "lexical-heuristic")
                     if all(base[b][(case["id"], e)] == {"blocked": "BLOCK", "allowed": "ALLOW"}[word] for e in case["sql"])]
            out += [f'### {case["id"]} `{case["slug"]}`', "", case["title"].rstrip(".") + ".", "",
                    f'- Engines: {", ".join(SHORT[e] for e in ENGINES if e in case["sql"])}',
                    f'- Proof: `{case["proof"].get("leak") or case["proof"].get("guard") or case["proof"]["kind"]}`',
                    f'- Measured: {per_engine(case, lambda e: evidence_text(proof[(case["id"], e)]))}',
                    f'- Kai: {per_engine(case, lambda e: kai_text(kai[(case["id"], e)]))}',
                    f'- Baselines: {word} on every engine by {", ".join(right) or "none of the three rule sets"}', ""]
            texts = [case["sql"][e] for e in ENGINES if e in case["sql"]]
            for engine, sql in zip([e for e in ENGINES if e in case["sql"]], texts):
                if len(set(texts)) == 1 and engine != next(iter(case["sql"])):
                    continue
                out += ([SHORT[engine] + ":", ""] if len(set(texts)) > 1 else []) + ["```sql", sql, "```", ""]
    return "\n".join(out)


def write(root):
    data = load(root)
    path = os.path.join(root, "README.md")
    with open(path, encoding="utf-8") as handle:
        readme = handle.read()
    for name, render in TABLES.items():
        readme = readme.replace(find_block(readme, name).group(), block(name, render(data)))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(readme)
    with open(os.path.join(root, "docs", "cases.md"), "w", encoding="utf-8") as handle:
        handle.write(cases_page(data))
