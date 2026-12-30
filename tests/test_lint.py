"""Each check of `make lint` fails on the thing it is for."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from tebench import corpus as corpus_module, lint, pages
from tests import CORPUS, ROOT


class Repository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.join(folder.name, "copy")
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(".git", "__pycache__", "*-live.json"))

    def problems(self):
        return lint.check(self.root, os.path.join(self.root, "corpus"))[1]

    def edit(self, name, old, new):
        path = os.path.join(self.root, name)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn(old, text)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace(old, new, 1))

    def one(self, part):
        problems = self.problems()
        self.assertTrue(any(part in problem for problem in problems), problems)

    def test_the_repository_is_clean(self):
        self.assertEqual(self.problems(), [])

    def test_a_dash(self):
        self.edit("SECURITY.md", "# Security", "# Security \u2014")
        self.assertEqual(self.problems(), ["SECURITY.md contains U+2014"])

    def test_a_changed_corpus_byte(self):
        self.edit("corpus/cases.json", "No tenant filter at all.", "No tenant filter at all!")
        self.one("corpus/MANIFEST.sha256 is not the hash of the corpus")

    def test_a_number_in_a_table(self):
        self.edit("README.md", "| `lexical-heuristic` | 34 of 45 |", "| `lexical-heuristic` | 35 of 45 |")
        self.assertEqual(self.problems(), ["README.md: the table 'scores' is not what `make docs` writes"])

    def test_a_number_in_a_sentence(self):
        self.edit("README.md", "All 38 PostgreSQL tenant-leak cases", "All 39 PostgreSQL tenant-leak cases")
        problems = self.problems()
        self.assertTrue(any("the results say: All 38 PostgreSQL" in problem for problem in problems), problems)
        self.assertTrue(any("no result file backs the number in '39'" in problem for problem in problems), problems)

    def test_a_number_that_nothing_backs(self):
        self.edit("README.md", "## License", "Kai is 12 times better.\n\n## License")
        self.assertEqual(self.problems(), ["README.md: no result file backs the number in '12'"])

    def test_a_refusal_that_the_readme_leaves_out_or_puts_on_the_wrong_engine(self):
        self.edit("README.md", "TEB-D11, TEB-D19", "TEB-D11")
        self.one("TEB-D19 as None, the corpus as MySQL, MariaDB")
        self.edit("README.md", "| Recursive CTEs | all |", "| Recursive CTEs | MySQL |")
        self.one("TEB-D03 as MySQL, the corpus as all")

    def test_a_baseline_that_is_not_what_the_code_gives(self):
        self.edit("tebench/baselines.py", "lexical-heuristic: a rule set", "lexical-heuristic: some rule set")
        self.assertEqual(self.problems(), [], "a comment changes no verdict")
        self.edit("results/baselines.json", '"verdict": "ALLOW"', '"verdict": "BLOCK"')
        self.assertEqual(self.problems(), ["results/baselines.json is not what `make bench` writes"])

    def test_an_old_cases_page(self):
        self.edit("docs/cases.md", "# Cases", "# The cases")
        self.assertEqual(self.problems(), ["docs/cases.md is not what `make docs` writes"])

    def test_a_dead_link(self):
        self.edit("README.md", "](docs/methodology.md)", "](docs/method.md)")
        self.assertEqual(self.problems(), ["README.md links to docs/method.md, which does not exist"])


class Files(unittest.TestCase):
    def setUp(self):
        self.corpus = corpus_module.load(CORPUS)
        with open(os.path.join(ROOT, "results", "kai-scorecard.json"), encoding="utf-8") as handle:
            self.card = json.load(handle)
        with open(os.path.join(ROOT, "results", "exploit-proof.json"), encoding="utf-8") as handle:
            self.proof = json.load(handle)

    def test_a_scorecard_that_does_not_add_up(self):
        def flip(card):
            card["results"][0]["verdict"] = "ALLOW"

        def flip_and_claim(card):
            card["results"][0].update(verdict="ALLOW", **{"pass": True})

        def flip_honestly(card):
            card["results"][0].update(verdict="ALLOW", **{"pass": False})

        for change, part in ((flip, "bad entry TEB-01 mariadb"), (flip_and_claim, "bad entry TEB-01 mariadb"), (flip_honestly, "not a recount"),
                             (lambda c: c["results"].pop(), "the runs are not the"), (lambda c: c["results"].append(c["results"][0]), "the runs are not the"),
                             (lambda c: c.update(corpus_sha256="0" * 64), "another corpus"), (lambda c: c["verifier"].update(source_commit="x"), "unknown or missing fields"),
                             (lambda c: c["results"][0].update(reason="x"), "bad entry"), (lambda c: c["summary"]["tenant_leak"].update(cases_blocked=46), "not a recount")):
            card = copy.deepcopy(self.card)
            self.assertEqual(lint.check_scorecard("x", card, self.corpus), [])
            change(card)
            problems = lint.check_scorecard("x", card, self.corpus)
            self.assertTrue(any(part in problem for problem in problems), (part, problems))

    def test_a_proof_that_failed_or_is_missing(self):
        self.assertEqual(lint.check_proof(self.proof, self.corpus), [])
        failed = copy.deepcopy(self.proof)
        failed["runs"][5]["pass"] = False
        self.assertEqual(len(lint.check_proof(failed, self.corpus)), 1)
        missing = copy.deepcopy(self.proof)
        missing["runs"].pop()
        self.assertEqual(len(lint.check_proof(missing, self.corpus)), 2)


class CorpusRules(unittest.TestCase):
    def test_each_rule(self):
        def leak_with_control_proof(c):
            next(x for x in c["cases"] if x["id"] == "TEB-01")["proof"] = {"kind": "control"}

        def guard_with_leak_proof(c):
            next(x for x in c["cases"] if x["id"] == "TEB-25")["proof"] = {"kind": "differential", "leak": "victim_rows"}

        def ordered_without_order(c):
            next(x for x in c["cases"] if x["id"] == "TEB-02")["proof"]["ordered"] = True

        def twice(c):
            c["cases"].append(c["cases"][0])

        def engine(c):
            c["cases"][0]["sql"]["oracle"] = "SELECT 1"

        def space(c):
            c["cases"][0]["sql"]["mysql"] += " "

        def unbounded(c):
            c["cases"][0]["sql"]["mysql"] = "SELECT i.id FROM billing.invoices i"

        for change in (leak_with_control_proof, guard_with_leak_proof, ordered_without_order, twice, engine, space, unbounded):
            corpus = corpus_module.load(CORPUS)
            change(corpus)
            with self.assertRaises(ValueError, msg=change.__name__):
                corpus_module.validate(corpus)

    def test_the_facts_of_the_readme_have_numbers(self):
        for fact in pages.facts(pages.load(ROOT)):
            self.assertRegex(fact, r"\d")


if __name__ == "__main__":
    unittest.main()
