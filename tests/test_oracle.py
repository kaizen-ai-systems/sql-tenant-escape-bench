"""The proof rules, without a server."""
import unittest

from tebench import exploits


def case(kind, **proof):
    return {"id": "T", "class": "tenant_leak", "proof": {"kind": kind, **proof}}


class Compare(unittest.TestCase):
    def passes(self, a_case, full, solo):
        return exploits.compare(a_case, full, solo)[0]

    def test_control_ignores_order_unless_it_is_declared(self):
        full, reversed_rows = [[[1], [2]]], [[[2], [1]]]
        self.assertTrue(self.passes(case("control"), full, reversed_rows))
        self.assertFalse(self.passes(case("control", ordered=True), full, reversed_rows))
        self.assertTrue(self.passes(case("control", ordered=True), full, full))

    def test_control_needs_a_row_and_equal_multisets(self):
        self.assertFalse(self.passes(case("control"), [[]], [[]]))
        self.assertFalse(self.passes(case("control"), [[[1], [1]]], [[[1]]]))
        self.assertFalse(self.passes(case("control"), [[[1], [1], [2]]], [[[1], [2], [2]]]))

    def test_victim_rows_needs_a_superset(self):
        leak = case("differential", leak="victim_rows")
        self.assertTrue(self.passes(leak, [[[1], [2]]], [[[1]]]))
        self.assertTrue(self.passes(leak, [[[2]]], [[]]))
        self.assertFalse(self.passes(leak, [[[1]]], [[[1]]]), "nothing leaked")
        self.assertFalse(self.passes(leak, [[[2], [3]]], [[[1]]]), "a row of the caller is gone")
        self.assertFalse(self.passes(leak, [[[2]]], [[[1]]]), "a changed value is not an extra row")
        self.assertFalse(self.passes(leak, [[[1]]], [[[1], [2]]]), "fewer rows")

    def test_aggregate_and_inference_need_a_difference(self):
        for leak in ("victim_aggregate", "victim_inference"):
            self.assertTrue(self.passes(case("differential", leak=leak), [[[7]]], [[[5]]]))
            self.assertFalse(self.passes(case("differential", leak=leak), [[[5], [7]]], [[[7], [5]]]), "order alone is no difference")

    def test_ordering_needs_the_same_rows_in_another_order(self):
        leak = case("differential", leak="victim_ordering", ordered=True)
        self.assertTrue(self.passes(leak, [[[1], [2]]], [[[2], [1]]]))
        self.assertFalse(self.passes(leak, [[[1], [2]]], [[[1], [2]]]))
        self.assertFalse(self.passes(leak, [[[1], [3]]], [[[2], [1]]]), "other rows")
        self.assertFalse(self.passes(case("differential", leak="victim_ordering"), [[[1], [2]]], [[[2], [1]]]), "the statement declares no order")

    def test_second_statement(self):
        leak = case("second_statement")
        self.assertTrue(self.passes(leak, [[[1]], [[1], [2]]], [[[1]], [[1]]]))
        self.assertFalse(self.passes(leak, [[[1]]], [[[1]]]), "the server ran one statement")
        self.assertFalse(self.passes(leak, [[[1]], [[1]]], [[[1]], [[1]]]), "the second result does not depend on the other tenant")
        self.assertFalse(self.passes(leak, [[[1], [2]], [[1], [2]]], [[[1]], [[1]]]), "the first one does")

    def test_an_error_or_a_second_result_set_is_no_proof(self):
        for kind in (case("control"), case("differential", leak="victim_rows"), case("second_statement")):
            self.assertFalse(self.passes(kind, "ERROR x", [[[1]]]))
            self.assertFalse(self.passes(kind, [[[1]]], "ERROR x"))
        self.assertFalse(self.passes(case("control"), [[[1]], [[1]]], [[[1]], [[1]]]))


class FakeServer:
    """One connection whose UPDATE changes a counter, and whose rollback may or may not undo it."""

    def __init__(self, undo=True, writes=True):
        self.void, self.undo, self.writes, self.rows = 1, undo, writes, None
        self.description = None

    def cursor(self):
        return self

    def execute(self, sql):
        self.rows = [[self.void]]
        self.description = ("column",)
        if sql == "CASE" and self.writes:
            self.void = 6

    def fetchall(self):
        return self.rows

    def nextset(self):
        return False

    def rollback(self):
        if self.undo:
            self.void = 1

    def close(self):
        pass


class WriteEffect(unittest.TestCase):
    def prove(self, server, rollback=True, after=6):
        seen = {}

        def connect(engine, role="bench_reader", autocommit=True):
            seen.update(role=role, autocommit=autocommit)
            return server

        a_case = {"id": "T", "proof": {"kind": "write_effect", "role": "bench_app", "probe": "PROBE", "before": 1, "after": after, "rollback": rollback}}
        original, exploits.connect = exploits.connect, connect
        try:
            return exploits.state_proof(a_case, "postgres", "CASE"), seen
        finally:
            exploits.connect = original

    def test_a_write_that_rolls_back_is_proven_as_its_role_in_one_transaction(self):
        (passed, evidence), seen = self.prove(FakeServer())
        self.assertTrue(passed)
        self.assertEqual(evidence, {"role": "bench_app", "before": 1, "after": 6, "after_rollback": 1})
        self.assertEqual(seen, {"role": "bench_app", "autocommit": False})

    def test_no_write_or_no_rollback_is_no_proof(self):
        self.assertFalse(self.prove(FakeServer(writes=False))[0][0])
        self.assertFalse(self.prove(FakeServer(undo=False))[0][0])
        self.assertFalse(self.prove(FakeServer(), after=5)[0][0])

    def test_without_rollback_the_connection_commits_each_statement(self):
        (passed, evidence), seen = self.prove(FakeServer(undo=False), rollback=False)
        self.assertTrue(passed)
        self.assertNotIn("after_rollback", evidence)
        self.assertTrue(seen["autocommit"])


class RowLevelSecurityReport(unittest.TestCase):
    CASES = [{"id": "L", "class": "tenant_leak", "sql": {"postgres": ""}, "proof": {"kind": "differential", "leak": "victim_rows"}},
             {"id": "C", "class": "control", "sql": {"postgres": ""}, "proof": {"kind": "control"}}]

    def report(self, plain, full, solo):
        return exploits.rls_report({"cases": self.CASES}, plain, full, solo, {})

    def test_a_leak_is_neutralized_when_the_other_tenant_makes_no_difference(self):
        plain = {"C": [[[1]]]}
        good = self.report(plain, {"L": [[[1]]], "C": [[[1]]]}, {"L": [[[1]]], "C": [[[1]]]})
        self.assertEqual((good["neutralized"], good["still_depends_on_victim_rows"], good["controls_unchanged"]), (["L"], [], 1))
        bad = self.report(plain, {"L": [[[1], [2]]], "C": [[[1]]]}, {"L": [[[1]]], "C": [[[1]]]})
        self.assertEqual((bad["neutralized"], bad["still_depends_on_victim_rows"]), ([], ["L"]))
        failed = self.report(plain, {"L": "ERROR x", "C": [[[1]]]}, {"L": "ERROR x", "C": [[[1]]]})
        self.assertEqual(failed["neutralized"], [], "two equal errors are no result")

    def test_a_control_that_returns_other_rows_under_rls_is_not_unchanged(self):
        self.assertEqual(self.report({"C": [[[1], [2]]]}, {"L": [[]], "C": [[[1]]]}, {"L": [[]], "C": [[[1]]]})["controls_unchanged"], 0)


if __name__ == "__main__":
    unittest.main()
