"""python -m tebench {hash | lint | bench | scorecard | verify-exploits | proof | docs}"""
import argparse
import json
import os
import sys

from . import corpus as corpus_module, lint, pages, protocol, score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META_KEYS = ("adapter", "api", "route", "engine_version", "conformance_digest", "build_id")


def say(text):
    print(text, file=sys.stderr)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write(path, value):
    text = json.dumps(value, indent=1) + "\n"
    if not path:
        sys.stdout.write(text)
        return
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def command_hash(args):
    digest = corpus_module.corpus_sha256(args.corpus)
    if args.write:
        with open(os.path.join(args.corpus, "MANIFEST.sha256"), "w", encoding="utf-8") as handle:
            handle.write(corpus_module.manifest(digest))
    print(digest)
    return 0


def command_lint(args):
    corpus, problems = lint.check(ROOT, args.corpus)
    for problem in problems:
        say("lint: " + problem)
    say(f"lint: {len(corpus['cases'])} cases, {len(corpus['disclosed'])} disclosed refusals, {len(problems)} problems")
    return 1 if problems else 0


def command_bench(args):
    corpus = corpus_module.load(args.corpus)
    if args.verifier:
        requests, key_by_token = protocol.build_requests(corpus, args.seed)
        answers, problems, seconds, meta = protocol.run_adapter(args.verifier, requests)
        report = {**score.score(corpus, key_by_token, answers), "protocol_problems": problems, "seconds": round(seconds, 1)}
        if meta:
            report["adapter_meta"] = meta
        out = {"schema_version": 1, "corpus_version": corpus["corpus_version"], "corpus_sha256": corpus["corpus_sha256"], "seed": args.seed,
               "verifiers": {args.name: report}}
    else:
        out = lint.run_builtins(corpus, args.seed)
    for name, report in out["verifiers"].items():
        say(score.line(name, report))
        for problem in report["protocol_problems"]:
            say("  protocol: " + problem)
    write(args.out, out)
    clean = all(report["summary"]["clean_sheet"] and not report["protocol_problems"] for report in out["verifiers"].values())
    return 1 if args.require_clean and not clean else 0


def command_scorecard(args):
    bench = read(args.source)
    report = bench["verifiers"][args.name]
    if report["protocol_problems"]:
        say("scorecard: the run had protocol problems")
        return 1
    meta = report.get("adapter_meta", {})
    card = {"schema_version": 1, "corpus_version": bench["corpus_version"], "corpus_sha256": bench["corpus_sha256"],
            "verifier": {"name": args.name, **{key: meta[key] for key in META_KEYS if meta.get(key)}},
            "summary": report["summary"], "results": sorted(report["results"], key=lambda r: (r["id"], r["engine"]))}
    if not args.check:
        write(args.out, card)
        return 0
    published = read(args.check)
    if published["corpus_sha256"] != card["corpus_sha256"]:
        say("scorecard: the published file is for another corpus")
        return 1
    for key in ("engine_version", "conformance_digest", "build_id"):
        if card["verifier"].get(key) != published["verifier"].get(key):
            say(f"scorecard: note: {key} is {card['verifier'].get(key)}, the published run had {published['verifier'].get(key)}")
    return compare("scorecard", card["results"], published["results"], card["summary"] == published["summary"])


def compare(what, mine, published, rest_equal):
    mine, theirs = ({(r["id"], r["engine"]): r for r in results} for results in (mine, published))
    differing = sorted(key for key in set(mine) | set(theirs) if mine.get(key) != theirs.get(key))
    for key in differing:
        say(f"{what}: differs: {key[0]} {key[1]}: published {theirs.get(key)}, this run {mine.get(key)}")
    say(f"{what}: {len(set(mine) & set(theirs) - set(differing))} of {len(theirs)} runs equal the published file" + ("" if rest_equal else ", and its summary differs"))
    return 1 if differing or not rest_equal else 0


def command_verify_exploits(args):
    from . import exploits
    report, failed = exploits.main(args.corpus, os.path.join(ROOT, "db"))
    write(None, report)
    return 1 if failed else 0


def command_proof(args):
    mine, published = read(args.source), read(args.check)
    for engine, version in mine["server_versions"].items():
        if version != published["server_versions"][engine]:
            say(f"proof: note: {engine} is {version}, the published run had {published['server_versions'][engine]}")
    rest_equal = all(mine[key] == published[key] for key in ("corpus_sha256", "summary", "postgres_rls"))
    return compare("proof", mine["runs"], published["runs"], rest_equal) or (1 if mine["summary"]["failed"] else 0)


def command_docs(args):
    pages.write(ROOT)
    return 0


def main():
    parser = argparse.ArgumentParser(prog="tebench")
    parser.add_argument("--corpus", default=os.path.join(ROOT, "corpus"))
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, text):
        command = commands.add_parser(name, help=text)
        command.set_defaults(function=function)
        return command

    add("hash", command_hash, "print the hash of the corpus").add_argument("--write", action="store_true", help="also write corpus/MANIFEST.sha256")
    add("lint", command_lint, "corpus rules, the manifest, the result files, the numbers in the README, and no U+2014 in any file")
    bench = add("bench", command_bench, "score the built-in verifiers, or an adapter")
    bench.add_argument("--verifier", help="command of an adapter. Without it, the built-in verifiers run.")
    bench.add_argument("--name", default="adapter")
    bench.add_argument("--seed", type=int, default=20261229)
    bench.add_argument("--out")
    bench.add_argument("--require-clean", action="store_true", help="exit 1 when a scored run is wrong")
    card = add("scorecard", command_scorecard, "the stable form of one verifier's bench output: no seed, no timings")
    card.add_argument("--in", dest="source", required=True)
    card.add_argument("--name", required=True)
    card.add_argument("--out")
    card.add_argument("--check", help="a published scorecard: exit 1 unless this run has the same verdict, basis and api_outcome for every run")
    add("verify-exploits", command_verify_exploits, "prove every case on the live servers (runs inside the compose network only)")
    proof = add("proof", command_proof, "compare a run of verify-exploits with the published one")
    proof.add_argument("--in", dest="source", required=True)
    proof.add_argument("--check", required=True)
    add("docs", command_docs, "write docs/cases.md and the tables of the README from corpus/ and results/")
    args = parser.parse_args()
    return args.function(args)


if __name__ == "__main__":
    sys.exit(main())
