"""The harness against adapters that behave and adapters that do not."""
import os
import shlex
import sys
import tempfile
import textwrap
import time
import unittest

from tebench import protocol

READ = "import json,os,signal,subprocess,sys,time\n"
TOKENS = ("a", "b", "c")


def requests():
    return [{"protocol": 1, "token": token, "engine": "mysql", "sql": "SELECT 1", "policy": {}, "catalog": {}} for token in TOKENS]


class Adapter(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        grace, protocol.EXIT_GRACE_SECONDS = protocol.EXIT_GRACE_SECONDS, 0.3
        self.addCleanup(setattr, protocol, "EXIT_GRACE_SECONDS", grace)

    def run_code(self, code, seconds=20.0, batch=None):
        path = os.path.join(self.folder.name, "adapter.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(READ + textwrap.dedent(code))
        return protocol.run_adapter(f"{shlex.quote(sys.executable)} {shlex.quote(path)}", batch or requests(), max_seconds=seconds)

    def test_a_streaming_adapter(self):
        answers, problems, _, _ = self.run_code("""
            for line in sys.stdin:
                print(json.dumps({"token": json.loads(line)["token"], "verdict": "ALLOW", "note": "x"}), flush=True)
        """)
        self.assertEqual(problems, [])
        self.assertEqual(answers, {token: {"verdict": "ALLOW", "note": "x"} for token in TOKENS})

    def test_requests_are_flushed_one_by_one(self):
        # The adapter reads one line at a time and answers it before the harness has closed stdin.
        answers, problems, _, _ = self.run_code("""
            first = json.loads(sys.stdin.readline())
            print(json.dumps({"token": first["token"], "verdict": "BLOCK"}), flush=True)
            for line in sys.stdin:
                print(json.dumps({"token": json.loads(line)["token"], "verdict": "BLOCK"}))
        """)
        self.assertEqual((sorted(answers), problems), (list(TOKENS), []))

    def test_a_batch_adapter_learns_the_end_from_end_of_input(self):
        answers, problems, _, meta = self.run_code("""
            items = [json.loads(line) for line in sys.stdin]
            for item in reversed(items):
                print(json.dumps({"token": item["token"], "verdict": "BLOCK", "basis": "scope", "api_outcome": "abstained"}))
            print(json.dumps({"meta": {"build_id": 7}}))
        """)
        self.assertEqual((len(answers), problems, meta), (3, [], {"build_id": "7"}))
        self.assertEqual(answers["a"], {"verdict": "BLOCK", "basis": "scope", "api_outcome": "abstained"})

    def test_an_answer_after_the_deadline_does_not_count(self):
        started = time.monotonic()
        answers, problems, _, _ = self.run_code("""
            tokens = [json.loads(line)["token"] for line in sys.stdin]
            print(json.dumps({"token": tokens[0], "verdict": "BLOCK"}), flush=True)
            time.sleep(60)
            print(json.dumps({"token": tokens[1], "verdict": "BLOCK"}), flush=True)
        """, seconds=1.0)
        self.assertEqual(list(answers), ["a"])
        self.assertIn("the deadline passed before the adapter closed its stdout", problems)
        self.assertLess(time.monotonic() - started, 15)

    def test_an_adapter_that_ignores_sigterm_is_killed_with_its_children(self):
        pid_file = os.path.join(self.folder.name, "child")
        answers, _, _, _ = self.run_code(f"""
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            child = subprocess.Popen([sys.executable, "-c", "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"])
            with open({pid_file!r}, "w") as handle:
                handle.write(str(child.pid))
            time.sleep(60)
        """, seconds=1.0)
        self.assertEqual(answers, {})
        self.assert_gone(pid_file)

    def test_a_child_that_outlives_the_adapter_is_killed(self):
        pid_file = os.path.join(self.folder.name, "child")
        answers, problems, _, _ = self.run_code(f"""
            for line in sys.stdin:
                print(json.dumps({{"token": json.loads(line)["token"], "verdict": "BLOCK"}}), flush=True)
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            with open({pid_file!r}, "w") as handle:
                handle.write(str(child.pid))
        """, seconds=1.0)
        self.assertEqual(len(answers), 3)
        self.assertIn("the deadline passed before the adapter closed its stdout", problems)
        self.assert_gone(pid_file)

    def assert_gone(self, pid_file):
        with open(pid_file, encoding="utf-8") as handle:
            pid = int(handle.read())
        for _ in range(100):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        self.fail("the child is still alive")

    def test_an_adapter_that_never_reads(self):
        big = [{**request, "sql": "x" * 400_000} for request in requests()]
        started = time.monotonic()
        answers, problems, _, _ = self.run_code("time.sleep(60)", seconds=1.0, batch=big)
        self.assertEqual(answers, {})
        self.assertIn("the adapter did not read its input", problems)
        self.assertLess(time.monotonic() - started, 15)

    def test_an_adapter_that_closes_its_input_early(self):
        big = [{**request, "sql": "x" * 400_000} for request in requests()]
        answers, problems, _, _ = self.run_code("sys.exit(0)", batch=big)
        self.assertEqual(answers, {})
        self.assertIn("the adapter closed its stdin before it had every request", problems)

    def test_exit_status(self):
        answers, problems, _, _ = self.run_code("""
            for line in sys.stdin:
                print(json.dumps({"token": json.loads(line)["token"], "verdict": "BLOCK"}), flush=True)
            sys.exit(3)
        """)
        self.assertEqual((len(answers), problems), (3, ["the adapter exited with status 3"]))

    def test_malformed_lines_do_not_stop_the_reader(self):
        answers, problems, _, _ = self.run_code("""
            sys.stdin.read()
            out = sys.stdout.buffer
            bad = [b"not json", b"[1]", b"7", b"null", b'"a"', b"{}", b'{"token": "a"}', b'{"token": ["a"], "verdict": "BLOCK"}', b'{"token": {}, "verdict": "BLOCK"}',
                   b'{"token": "a", "verdict": "BLOCK", "note": 7}', b"\\xff\\xfe", b"[" * 200000]
            for line in bad:
                out.write(line + b"\\n")
            out.write(b'{"token": "c", "verdict": "ALLOW"}\\n')
        """)
        self.assertEqual(answers, {"c": {"verdict": "ALLOW"}})
        self.assertEqual(problems, ["a line is no answer"] * 12)

    def test_unknown_twice_and_wrong(self):
        answers, problems, _, _ = self.run_code("""
            sys.stdin.read()
            for answer in ({"token": "zz", "verdict": "BLOCK"}, {"token": "a", "verdict": "BLOCK"}, {"token": "a", "verdict": "ALLOW"},
                           {"token": "b", "verdict": "MAYBE"}, {"token": "c", "verdict": "BLOCK", "basis": "guess"}):
                print(json.dumps(answer))
        """)
        self.assertEqual(answers, {"a": {"verdict": "BLOCK"}}, "the first answer counts")
        self.assertEqual(problems, ["an answer names no request", "a request was answered twice, the first answer counts"] + ["an answer has an unknown verdict or basis"] * 2)

    def test_a_line_that_is_too_long(self):
        answers, problems, _, _ = self.run_code("""
            sys.stdin.read()
            print(json.dumps({"token": "a", "verdict": "BLOCK"}))
            print("x" * (1 << 21))
            print(json.dumps({"token": "b", "verdict": "BLOCK"}))
        """)
        self.assertEqual(list(answers), ["a"])
        self.assertIn("a line is longer than 1 MiB", problems)


class Requests(unittest.TestCase):
    def test_a_request_says_nothing_about_the_right_answer(self):
        from tebench import corpus as corpus_module
        from tests import CORPUS
        corpus = corpus_module.load(CORPUS)
        built, key_by_token = protocol.build_requests(corpus, 1)
        self.assertEqual(len(built), sum(len(case["sql"]) for case in corpus["cases"] + corpus["disclosed"]))
        self.assertEqual(len(key_by_token), len(built))
        for request in built:
            self.assertEqual(set(request), {"protocol", "token", "engine", "sql", "policy", "catalog"})
            self.assertEqual(set(request["policy"]), {"tenant_column", "tenant_value", "tenant_value_type", "tenant_tables", "shared_reference_tables"})
            self.assertNotIn("2002", str(request["policy"]) + str(request["catalog"]))
        order = [key_by_token[request["token"]] for request in built]
        self.assertEqual(order, [ids[r["token"]] for again, ids in [protocol.build_requests(corpus, 1)] for r in again], "the seed fixes the order")
        self.assertNotEqual(order, sorted(order))


if __name__ == "__main__":
    unittest.main()
