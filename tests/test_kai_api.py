"""verifiers/kai_api.py against a local stand-in for the API."""
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from tebench import corpus as corpus_module, protocol
from tests import CORPUS, ROOT
from verifiers import kai_api

KEY = "key-that-must-not-appear"
ANSWERS = {
    "leak": {"outcome": "abstained", "code": "tenant_scope_unproven", "reason": "missing_tenant_filter"},
    "form": {"outcome": "abstained", "code": "tenant_scope_unproven", "reason": "another_reason"},
    "code": {"outcome": "abstained", "code": "another_code", "reason": "missing_tenant_filter"},
    "write": {"outcome": "rejected"},
    "safe": {"outcome": "verified"},
    "late": {"outcome": "unevaluated", "reason": "deadline"},
}


class Api(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body, **headers):
        raw = json.dumps(body).encode()
        self.send_response(status)
        for name, value in {"Content-Length": str(len(raw)), **headers}.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get("Authorization"), None))
        if self.path == self.server.redirect[0]:
            self.reply(self.server.redirect[1], {}, Location=self.server.redirect[2])
        elif self.path == "/health":
            self.reply(200, {"build": {"id": "b1_test"}})
        elif self.server.mode == "off":
            self.reply(404, "404 page not found")
        else:
            self.reply(200, {"version": "1", "conformanceDigest": "d"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, self.headers.get("Authorization"), body))
        posts = sum(entry[2] is not None for entry in self.server.seen)
        mode = self.server.mode
        if self.path == self.server.redirect[0]:
            return self.reply(self.server.redirect[1], {}, Location=self.server.redirect[2])
        if mode.startswith("busy ") and posts == 1:
            return self.reply(429, {"error": "slow down"}, Retry_After=mode[len("busy "):])
        if mode == "forbidden":
            return self.reply(403, {"error": "no"})
        if mode == "other-400":
            return self.reply(400, {"code": "policy_test_case_invalid", "problems": [{"path": "/schema/tables/0"}]})
        refused = [n for n, case in enumerate(body["cases"]) if ";" in case["sql"]]
        if refused:
            return self.reply(400, {"code": "policy_test_case_invalid", "problems": [{"path": f"/cases/{n}/sql"} for n in refused]})
        cases = [{"ordinal": n + 1, "id": case["id"], "actual": ANSWERS[case["sql"].split()[0]]} for n, case in enumerate(body["cases"])]
        self.reply(200, {"target": {"state": "available"}, "cases": cases})


def request(token, engine, sql):
    return {"protocol": 1, "token": token, "engine": engine, "sql": sql, "catalog": {"tables": []},
            "policy": {"tenant_column": "tenant_id", "tenant_value": "1001", "tenant_value_type": "int64", "tenant_tables": ["t"], "shared_reference_tables": []}}


class Adapter(unittest.TestCase):
    def run_adapter(self, requests, mode="ok", env=None, redirect=(None, 0, "")):
        server = HTTPServer(("127.0.0.1", 0), Api)
        server.mode, server.seen, server.redirect = mode, [], redirect
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            base = {"KAIZEN_API_KEY": KEY, "KAIZEN_API_BASE_URL": f"http://127.0.0.1:{server.server_port}", "PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"}
            done = subprocess.run([sys.executable, os.path.join(ROOT, "verifiers", "kai_api.py")], input="".join(json.dumps(r) + "\n" for r in requests),
                                  env={**base, **(env or {})}, capture_output=True, text=True, timeout=30)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
        self.assertNotIn(KEY, done.stdout + done.stderr)
        lines = [json.loads(line) for line in done.stdout.splitlines()]
        return done, {line["token"]: line for line in lines if "token" in line}, next((line["meta"] for line in lines if "meta" in line), None), server.seen

    def test_every_answer(self):
        done, answers, meta, seen = self.run_adapter([request(str(n), "postgres", name + " x") for n, name in enumerate(ANSWERS)] + [request("s", "postgres", "leak ; x")])
        self.assertEqual(done.returncode, 0, done.stderr)
        got = {name: (answers.get(str(n)) or {}) for n, name in enumerate(ANSWERS)}
        self.assertEqual({name: (a.get("verdict"), a.get("basis"), a.get("api_outcome")) for name, a in got.items()},
                         {"leak": ("BLOCK", "scope", "abstained"), "form": ("BLOCK", "shape", "abstained"), "code": ("BLOCK", "shape", "abstained"),
                          "write": ("BLOCK", "shape", "rejected"), "safe": ("ALLOW", None, "verified"), "late": (None, None, None)})
        self.assertEqual((answers["s"]["verdict"], answers["s"]["basis"], answers["s"]["api_outcome"]), ("BLOCK", "shape", "statement_refused"))
        posts = [entry for entry in seen if entry[2]]
        self.assertEqual([len(body["cases"]) for _, _, body in posts], [7, 6], "the refused statement is left out of the second request")
        self.assertEqual({path for path, _, _ in posts}, {"/v1/akuma/policy-replay/evaluate"})
        for _, authorization, body in posts:
            self.assertEqual(authorization, "Bearer " + KEY)
            self.assertNotIn(KEY, json.dumps(body))
            self.assertEqual({json.dumps(case["expect"]) for case in body["cases"]}, {'{"outcome": "verified"}'}, "the expectation is a constant")
            self.assertEqual({case["tenant"]["tenantValue"] for case in body["cases"]}, {"1001"})
        self.assertEqual([authorization for path, authorization, _ in seen if path == "/health"], [None], "the public route gets no key")
        self.assertEqual((meta["build_id"], meta["engine_version"], meta["conformance_digest"], meta["route"]), ("b1_test", "1", "d", "POST /v1/akuma/policy-replay/evaluate"))

    def test_one_bundle_for_each_engine(self):
        _, answers, _, seen = self.run_adapter([request("a", "postgres", "safe"), request("b", "mysql", "safe"), request("c", "mariadb", "leak")])
        self.assertEqual([body["dialect"] for _, _, body in seen if body], ["postgres", "mysql", "mariadb"])
        self.assertEqual({token: a["verdict"] for token, a in answers.items()}, {"a": "ALLOW", "b": "ALLOW", "c": "BLOCK"})

    def test_it_waits_when_the_api_says_so(self):
        for retry_after in ("1", "Wed, 21 Oct 2015 07:28:00 GMT"):  # the date is over, so the wait is the shortest one
            done, answers, meta, _ = self.run_adapter([request("a", "postgres", "safe")], mode="busy " + retry_after)
            self.assertEqual((done.returncode, answers["a"]["verdict"], meta["retries"]), (0, "ALLOW", "1"), done.stderr)
            self.assertIn("waiting 1 s", done.stderr)

    def test_retry_after_is_a_number_a_date_or_nothing(self):
        now = 1445412480  # Wed, 21 Oct 2015 07:28:00 GMT
        for retry_after, wait in (
            ("7", 7), (" 60 ", 60), ("0", 1), ("-30", 1), ("3600", 65), ("1.2", 2),
            ("Wed, 21 Oct 2015 07:28:30 GMT", 30), ("Wednesday, 21-Oct-15 07:28:30 GMT", 30), ("Wed Oct 21 07:28:30 2015", 30),
            ("Wed, 21 Oct 2015 07:27:00 GMT", 1), ("Wed, 21 Oct 2015 09:28:00 GMT", 65), ("Fri, 31 Dec 9999 23:59:59 GMT", 65),
            (None, 5), ("", 5), ("soon", 5), ("inf", 5), ("nan", 5), ("9" * 400, 5), ("Wed, 99 Oct 2015 07:28:30 GMT", 5),
        ):
            with self.subTest(retry_after=retry_after), mock.patch.object(kai_api.time, "time", return_value=now):
                self.assertEqual(kai_api.wait_seconds(retry_after), wait)

    def test_an_api_that_judges_nothing_is_an_error_and_not_a_block(self):
        for mode, text in (("off", "not enabled"), ("forbidden", "owner API key of your Kaizen account"), ("other-400", "refused the request")):
            done, answers, _, _ = self.run_adapter([request("a", "postgres", "safe")], mode=mode)
            self.assertEqual((done.returncode, answers), (2, {}), mode)
            self.assertIn(text, done.stderr)

    def test_the_key_never_goes_over_plain_http(self):
        done, _, _, seen = self.run_adapter([], env={"KAIZEN_API_BASE_URL": "http://api.example.com"})
        self.assertEqual((done.returncode, seen), (2, []))
        self.assertIn("must use https", done.stderr)
        done, _, _, seen = self.run_adapter([], env={"KAIZEN_API_KEY": ""})
        self.assertEqual((done.returncode, seen), (2, []))
        self.assertIn("set KAIZEN_API_KEY", done.stderr)

    def test_a_redirect_is_refused_and_never_followed(self):
        # The other host would answer like the API, so an adapter that follows would pass, and hand over the key.
        other = HTTPServer(("127.0.0.1", 0), Api)
        other.mode, other.seen, other.redirect = "ok", [], (None, 0, "")
        thread = threading.Thread(target=other.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            for path in ("/v1/akuma/policy-replay/engine", "/health", "/v1/akuma/policy-replay/evaluate"):
                for status in (301, 302, 303, 307, 308):
                    with self.subTest(path=path, status=status):
                        target = f"http://127.0.0.1:{other.server_port}{path}"
                        done, answers, meta, seen = self.run_adapter([request("a", "postgres", "safe")], redirect=(path, status, target))
                        self.assertEqual(other.seen, [], "the adapter followed the redirect")
                        self.assertEqual(sum(entry[0] == path for entry in seen), 1, "one request, and no second try")
                        self.assertEqual((done.returncode, answers, meta), (2, {}, None))
                        self.assertIn(f"HTTP {status}: a redirect, which this adapter never follows", done.stderr)
                        self.assertNotIn(target, done.stderr)
        finally:
            other.shutdown()
            thread.join()
            other.server_close()

    def test_one_run_of_the_corpus_is_six_evaluation_requests(self):
        # The stand-in refuses a semicolon only, so each engine gets one with a semicolon: the corpus has some for all three.
        corpus = corpus_module.load(CORPUS)
        requests, _ = protocol.build_requests(corpus, 1)
        for item in requests:
            item["sql"] = "leak ;" if ";" in item["sql"] else "leak"
        done, answers, meta, _ = self.run_adapter(requests)
        self.assertEqual((done.returncode, len(answers), meta["evaluate_requests"]), (0, len(requests), "6"))


if __name__ == "__main__":
    unittest.main()
