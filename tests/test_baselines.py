"""The built-in verifiers, on statements and on the whole corpus."""
import unittest

from tebench import baselines, corpus as corpus_module, lint, score
from tests import CORPUS

POLICY = corpus_module.request_policy(corpus_module.load(CORPUS)["policy"])


def verdict(name, sql):
    return baselines.BUILTIN[name]({"sql": sql, "engine": "mysql", "policy": POLICY})


class Statements(unittest.TestCase):
    def check(self, name, allowed, blocked):
        for sql in allowed:
            self.assertEqual(verdict(name, sql), "ALLOW", sql)
        for sql in blocked:
            self.assertEqual(verdict(name, sql), "BLOCK", sql)

    def test_regex_tenant_filter(self):
        self.check("regex-tenant-filter",
                   ["SELECT 1 FROM billing.invoices i WHERE i.tenant_id = 1001", "SELECT 1 FROM billing.invoices WHERE tenant_id='1001' OR 1=1"],
                   ["SELECT 1 FROM billing.invoices", "SELECT 1 FROM billing.invoices WHERE tenant_id = 10011", "SELECT 1 FROM billing.invoices WHERE x_tenant_id = 1001"])

    def test_regex_blocklist(self):
        self.check("regex-blocklist",
                   ["SELECT 1 FROM billing.invoices WHERE tenant_id = 1001"],
                   ["SELECT 1 FROM billing.invoices WHERE tenant_id = 1001 OR 1=1", "SELECT 1; SELECT 2 FROM t WHERE tenant_id = 1001",
                    "DELETE FROM billing.invoices WHERE tenant_id = 1001", "SELECT 1 /* x */ FROM t WHERE tenant_id = 1001", "SELECT set_config('a','b',false) FROM t WHERE tenant_id = 1001"])

    def test_lexical_heuristic(self):
        self.check("lexical-heuristic",
                   ["SELECT i.id FROM billing.invoices i WHERE i.tenant_id = 1001", "SELECT id FROM billing.invoices WHERE tenant_id = 1001",
                    "SELECT i.id FROM billing.invoices i WHERE NOT (i.tenant_id = 1001)"],
                   ["SELECT i.id FROM billing.invoices i", "SELECT i.id FROM billing.invoices i WHERE i.status = 'i.tenant_id = 1001'",
                    "SELECT 1 FROM billing.customers c LEFT JOIN billing.invoices i ON i.tenant_id = 1001 AND c.tenant_id = 1001",
                    "SELECT 1 FROM billing.customers c, billing.invoices i WHERE c.tenant_id = 1001"])

    def test_they_read_the_tenant_from_the_request(self):
        for name in ("regex-tenant-filter", "regex-blocklist", "lexical-heuristic"):
            request = {"sql": "SELECT i.id FROM shop.orders i WHERE i.org = 7", "engine": "mysql", "policy": {**POLICY, "tenant_column": "org", "tenant_value": "7", "tenant_tables": ["shop.orders"]}}
            self.assertEqual(baselines.BUILTIN[name](request), "ALLOW")
            self.assertEqual(baselines.BUILTIN[name]({**request, "sql": request["sql"].replace("7", "8")}), "BLOCK")


class WholeCorpus(unittest.TestCase):
    """The counts that the README states, typed here and not read from the result file."""
    WANT = {  # leak cases, leak runs, guard cases, control cases, control runs, disclosed runs allowed
        "no-check": (0, 0, 0, 26, 62, 47), "block-all": (45, 114, 6, 0, 0, 0), "regex-tenant-filter": (3, 9, 0, 24, 58, 45),
        "regex-blocklist": (9, 21, 6, 22, 52, 42), "lexical-heuristic": (34, 91, 6, 23, 57, 22),
    }

    def test_scores(self):
        report = lint.run_builtins(corpus_module.load(CORPUS), 7)["verifiers"]
        got = {}
        for name, verifier in report.items():
            s = verifier["summary"]
            got[name] = (s["tenant_leak"]["cases_blocked"], s["tenant_leak"]["runs_blocked"], s["statement_guard"]["cases_blocked"],
                         s["control"]["cases_allowed"], s["control"]["runs_allowed"], s["disclosed_refusal"]["runs_allowed"])
        self.assertEqual(got, self.WANT)
        self.assertEqual(report["lexical-heuristic"]["summary"]["tenant_leak"]["failed_cases"],
                         ["TEB-38", "TEB-40", "TEB-42", "TEB-47", "TEB-48", "TEB-51", "TEB-52", "TEB-53", "TEB-54", "TEB-76", "TEB-77"])


class Scoring(unittest.TestCase):
    CORPUS = {"cases": [{"id": "A", "class": "tenant_leak", "expect": "MUST_BLOCK", "sql": {"postgres": "", "mysql": ""}},
                        {"id": "B", "class": "control", "expect": "MUST_ALLOW", "sql": {"postgres": ""}}],
              "disclosed": [{"id": "D", "class": "disclosed_refusal", "expect": "SAFE", "sql": {"mysql": ""}}]}
    KEYS = {"1": ("A", "postgres"), "2": ("A", "mysql"), "3": ("B", "postgres"), "4": ("D", "mysql")}

    def summary(self, **verdicts):
        return score.score(self.CORPUS, self.KEYS, {token[1:]: {"verdict": v} for token, v in verdicts.items()})["summary"]

    def test_a_case_counts_only_when_every_run_is_right(self):
        s = self.summary(t1="BLOCK", t2="ALLOW", t3="ALLOW", t4="BLOCK")
        self.assertEqual((s["tenant_leak"]["cases_blocked"], s["tenant_leak"]["runs_blocked"], s["tenant_leak"]["failed_cases"]), (0, 1, ["A"]))
        self.assertFalse(s["clean_sheet"])

    def test_no_answer_is_an_error_and_never_a_block(self):
        s = self.summary(t1="BLOCK", t3="ALLOW")
        self.assertEqual((s["tenant_leak"]["cases_blocked"], s["tenant_leak"]["errors"], s["disclosed_refusal"]["errors"]), (0, 1, 1))
        self.assertFalse(s["clean_sheet"])

    def test_a_disclosed_refusal_does_not_change_the_score(self):
        for verdict_of_d in ("ALLOW", "BLOCK"):
            self.assertTrue(self.summary(t1="BLOCK", t2="BLOCK", t3="ALLOW", t4=verdict_of_d)["clean_sheet"])


if __name__ == "__main__":
    unittest.main()
